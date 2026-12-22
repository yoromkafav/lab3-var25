import os, sqlite3, time, secrets
from pathlib import Path
from typing import Optional
from collections import defaultdict, deque
from fastapi import FastAPI, Request, Response, HTTPException, Depends
from fastapi.responses import JSONResponse, FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
import auth

BASE_DIR = Path(__file__).resolve().parent
DB = os.getenv('DB_PATH', '/tmp/konditerskaya.db' if os.getenv('VERCEL') else str(BASE_DIR/'konditerskaya.db'))
app = FastAPI(
    title='Кондитерская «Сладкий дом»', version='1.1.0',
    description="""[Вход на сайте](/login) · [Каталог](/)

Для входа в Swagger нажмите **Authorize**, укажите электронную почту в поле
**Username** и пароль в **Password**. Выполните **GET /api/v1/account**,
чтобы проверить роль. Для выхода из Swagger нажмите **Authorize → Logout**.

Если вы уже вошли на сайте в этом браузере, Swagger также принимает сеанс сайта.
Данные из Authorize имеют приоритет. Чтобы полностью выйти, завершите оба входа."""
)
app.mount('/static', StaticFiles(directory=str(BASE_DIR/'static')), name='static')
basic = HTTPBasic(auto_error=False, scheme_name="Login",
                  description="Username — электронная почта. Password — пароль из отчёта.")
# Cookie сайта не требует ручного ввода в Swagger.
def db():
    connection = sqlite3.connect(DB)
    connection.row_factory = sqlite3.Row
    return connection


with db() as connection:
    connection.executescript((BASE_DIR/'sql/01_schema.sql').read_text(encoding='utf-8'))
    auth.initialize(connection)
    if not connection.execute('SELECT 1 FROM categories').fetchone():
        connection.executescript((BASE_DIR/'sql/02_seed.sql').read_text(encoding='utf-8'))

limits=defaultdict(deque)
@app.middleware('http')
async def rate(request,call):
 q=limits[request.client.host if request.client else '?'];n=time.time()
 while q and q[0]<n-60:q.popleft()
 if len(q)>=60:return JSONResponse(status_code=429,content={'error':{'code':'TOO_MANY_REQUESTS','message':'Лимит 60 запросов в минуту'}})
 q.append(n)
 response = await call(request)
 if request.url.path.startswith('/api/'):
  response.headers['Cache-Control'] = 'no-store'
 return response


def actor(request: Request, credentials: Optional[HTTPBasicCredentials] = Depends(basic)):
    if credentials:
        with db() as c:
            return auth.authenticate(c, credentials.username, credentials.password)
    token = request.cookies.get(auth.COOKIE)
    if not token:
        raise HTTPException(401, 'UNAUTHORIZED')
    user = obj("""SELECT accounts.* FROM sessions JOIN accounts ON accounts.id=sessions.account_id
                  WHERE sessions.digest=? AND sessions.expires>? AND accounts.is_blocked=0
                  AND accounts.email_confirmed=1""", (auth.session_key(token), int(time.time())))
    if not user:
        raise HTTPException(401, 'UNAUTHORIZED')
    return user


def need(a,roles):
 if not a:raise HTTPException(401,'UNAUTHORIZED')
 if a['role'] not in roles:raise HTTPException(403,{'code':'FORBIDDEN','message':'Недостаточно прав'})
def rows(sql,args=()):
 with db() as c:return [dict(r) for r in c.execute(sql,args)]
def obj(sql,args=()):
 with db() as c:r=c.execute(sql,args).fetchone();return dict(r) if r else None
def run(sql,args=()):
 with db() as c:q=c.execute(sql,args);c.commit();return q.lastrowid
@app.post('/api/v1/auth/register',status_code=201)
def register(x: auth.Registration):
    email, name = x.email.lower().strip(), x.fullName.strip()
    if '@' not in email or len(x.password) < 8 or not name:
        raise HTTPException(400,'VALIDATION_ERROR')
    try:
        run("INSERT INTO accounts(id,email,password_hash,full_name,role) VALUES(?,?,?,?,?)",
            (secrets.token_hex(16), email, auth.hash_password(x.password), name, 'USER'))
    except sqlite3.IntegrityError:
        raise HTTPException(409,'EMAIL_ALREADY_EXISTS')
    return {'data': {'email': email}}


@app.post('/api/v1/auth/confirm-email')
def confirm(x:dict):run('update accounts set email_confirmed=1 where email=?',(x.get('email','').lower(),));return {'data':{'confirmed':True}}
@app.post('/api/v1/auth/login', summary='Войти на сайте')
def login(x: auth.Login, request: Request, response: Response):
    with db() as c:
        user = auth.authenticate(c, x.email, x.password)
        auth.begin_session(c, request, response, user['id'])
    return {'data': {'accountId': user['id'], 'role': user['role'],
                     'email': user['email'], 'fullName': user['full_name']}}


@app.post('/api/v1/auth/logout', summary='Завершить сеанс сайта')
def logout(request: Request, response: Response):
    token = request.cookies.get(auth.COOKIE, '')
    run('DELETE FROM sessions WHERE digest=?', (auth.session_key(token),))
    response.delete_cookie(auth.COOKIE)
    return {'data': {'loggedOut': True}}


@app.get('/api/v1/account', summary='Показать мой профиль и роль')
def account(a=Depends(actor)):
    need(a, ('USER','OPERATOR','ADMIN'))
    profile = {k: a[k] for k in ('id','email','full_name','role','email_confirmed','is_blocked')}
    return {'data': {**profile, 'is_logged_in': 1}}


@app.get('/api/v1/order-statuses')
def order_statuses():return {'data':['NEW','CONFIRMED','IN_PRODUCTION','READY','COMPLETED','CANCELLED']}
@app.get('/api/v1/item-statuses')
def item_statuses():return {'data':[{'code':x,'readiness':n} for x,n in [('QUEUED',0),('PREPARING',25),('BAKING',50),('DECORATING',75),('DONE',100)]]}
@app.get('/api/v1/categories')
def categories():return {'data':rows('select * from categories')}
@app.get('/api/v1/categories/{i}')
def category(i:int):
 r=obj('select * from categories where id=?',(i,));
 if not r:raise HTTPException(404,'NOT_FOUND')
 return {'data':r}
@app.post('/api/v1/categories')
def category_add(x:dict,a=Depends(actor)):
 need(a,('ADMIN',));i=run('insert into categories(name,description) values(?,?)',(x['name'],x.get('description')));return {'data':obj('select * from categories where id=?',(i,))}
@app.patch('/api/v1/categories/{i}')
def category_edit(i:int,x:dict,a=Depends(actor)):
 need(a,('ADMIN',));run('update categories set name=coalesce(?,name),description=coalesce(?,description) where id=?',(x.get('name'),x.get('description'),i));return {'data':obj('select * from categories where id=?',(i,))}
@app.delete('/api/v1/categories/{i}')
def category_del(i:int,a=Depends(actor)):
 need(a,('ADMIN',));run('delete from categories where id=?',(i,));return {'data':True}
@app.get('/api/v1/products')
def products():return {'data':rows('select * from products')}
@app.get('/api/v1/products/{i}')
def product(i:int):
 r=obj('select * from products where id=?',(i,));
 if not r:raise HTTPException(404,'NOT_FOUND')
 return {'data':r}
@app.post('/api/v1/products')
def product_add(x:dict,a=Depends(actor)):
 need(a,('ADMIN',));i=run('insert into products(category_id,name,description,price,weight_grams) values(?,?,?,?,?)',(x['categoryId'],x['name'],x.get('description'),x['price'],x['weightGrams']));return {'data':obj('select * from products where id=?',(i,))}
@app.patch('/api/v1/products/{i}')
def product_edit(i:int,x:dict,a=Depends(actor)):
 need(a,('ADMIN',));run('update products set name=coalesce(?,name),price=coalesce(?,price),is_available=coalesce(?,is_available) where id=?',(x.get('name'),x.get('price'),x.get('isAvailable'),i));return {'data':obj('select * from products where id=?',(i,))}
@app.delete('/api/v1/products/{i}')
def product_del(i:int,a=Depends(actor)):need(a,('ADMIN',));run('delete from products where id=?',(i,));return {'data':True}
@app.get('/api/v1/orders')
def orders(a=Depends(actor)):
 need(a,('USER','OPERATOR','ADMIN'));return {'data':rows('select * from orders where account_id=?',(a['id'],) if a['role']=='USER' else ()) if a['role']=='USER' else rows('select * from orders')}
@app.post('/api/v1/orders')
def order_add(x:dict,a=Depends(actor)):
 need(a,('OPERATOR','ADMIN'));i=run('insert into orders(account_id,pickup_date,comment) values(?,?,?)',(x['accountId'],x['pickupDate'],x.get('comment')));return {'data':obj('select * from orders where id=?',(i,))}
@app.get('/api/v1/orders/{i}')
def order_get(i:int,a=Depends(actor)):
 need(a,('USER','OPERATOR','ADMIN'));r=obj('select * from orders where id=?',(i,))
 if not r or (a['role']=='USER' and r['account_id']!=a['id']):raise HTTPException(404,'NOT_FOUND')
 its=rows('select * from items where order_id=?',(i,));r['items']=its;r['total']=sum(z['quantity']*z['unit_price'] for z in its);r['readiness']=round(sum({'QUEUED':0,'PREPARING':25,'BAKING':50,'DECORATING':75,'DONE':100}.get(z['status_code'],0) for z in its)/len(its)) if its and r['status_code']=='IN_PRODUCTION' else None;return {'data':r}
@app.get('/factorize/{n}')
def factorize(n:int):
 if n<1:raise HTTPException(400,'Число должно быть натуральным')
 original=n; factors=[]; d=2
 while d*d<=n:
  count=0
  while n%d==0:n//=d;count+=1
  if count:factors.append({'prime':d,'power':count})
  d+=1
 if n>1:factors.append({'prime':n,'power':1})
 return {'number':original,'factors':factors,'is_prime':original>1 and len(factors)==1 and factors[0]['power']==1}
@app.get('/login', include_in_schema=False)
@app.get('/', include_in_schema=False)
def root():
    return FileResponse(str(BASE_DIR/'static'/'index.html'), headers={'Cache-Control': 'no-cache'})
