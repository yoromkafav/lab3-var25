import os,sqlite3,time,hashlib,secrets
from pathlib import Path
from typing import Optional
from collections import defaultdict,deque
from fastapi import FastAPI,Request,HTTPException,Header,Depends
from fastapi.responses import JSONResponse,FileResponse
BASE_DIR=Path(__file__).resolve().parent
DB=os.getenv('DB_PATH','/tmp/konditerskaya.db' if os.getenv('VERCEL') else str(BASE_DIR/'konditerskaya.db')); app=FastAPI(title='Кондитерская API',version='1.0.0')
def db():
 c=sqlite3.connect(DB);c.row_factory=sqlite3.Row;return c
with db() as c:
 c.executescript('''CREATE TABLE IF NOT EXISTS accounts(id TEXT PRIMARY KEY,email TEXT UNIQUE,password_hash TEXT,full_name TEXT,role TEXT,email_confirmed INT DEFAULT 0,is_logged_in INT DEFAULT 0,is_blocked INT DEFAULT 0);CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY,name TEXT UNIQUE,description TEXT);CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY,category_id INTEGER REFERENCES categories,name TEXT,description TEXT,price REAL,weight_grams INT,is_available INT DEFAULT 1);CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY,account_id TEXT REFERENCES accounts,status_code TEXT DEFAULT 'NEW',pickup_date TEXT,comment TEXT);CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY,order_id INTEGER REFERENCES orders ON DELETE CASCADE,product_id INTEGER,quantity INT,unit_price REAL,status_code TEXT DEFAULT 'QUEUED',UNIQUE(order_id,product_id));''')
 if not c.execute("select 1 from accounts where email='admin@konditerskaya.local'").fetchone():c.execute('insert into accounts values(?,?,?,?,?,?,0,0)',('admin','admin@konditerskaya.local',hashlib.sha256(b'Admin12345!').hexdigest(),'Администратор','ADMIN',1))
 if not c.execute('select 1 from categories').fetchone():
  c.executemany('insert into categories(name,description) values(?,?)',[('Торты','Торты на заказ'),('Пирожные','Порционные десерты')]);c.execute('insert into products(category_id,name,description,price,weight_grams) values(1,?,?,?,?)',('Торт «Медовик»','Мёд, сметанный крем',21,1000))
limits=defaultdict(deque)
@app.middleware('http')
async def rate(request,call):
 q=limits[request.client.host if request.client else '?'];n=time.time()
 while q and q[0]<n-60:q.popleft()
 if len(q)>=60:return JSONResponse(status_code=429,content={'error':{'code':'TOO_MANY_REQUESTS','message':'Лимит 60 запросов в минуту'}})
 q.append(n);return await call(request)
def actor(x_user_id:Optional[str]=Header(None)):
 if not x_user_id:return None
 with db() as c:r=c.execute('select * from accounts where id=? and is_logged_in=1 and is_blocked=0',(x_user_id,)).fetchone()
 if not r:raise HTTPException(401,'UNAUTHORIZED')
 return dict(r)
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
def register(x:dict):
 email=x.get('email','').lower().strip();pw=x.get('password','');name=x.get('fullName','').strip()
 if '@' not in email or len(pw)<8 or not name:raise HTTPException(400,'VALIDATION_ERROR')
 try:run('insert into accounts(id,email,password_hash,full_name,role) values(?,?,?,?,?)',(secrets.token_hex(16),email,hashlib.sha256(pw.encode()).hexdigest(),name,'USER'))
 except sqlite3.IntegrityError:raise HTTPException(409,'EMAIL_ALREADY_EXISTS')
 return {'data':{'email':email}}
@app.post('/api/v1/auth/confirm-email')
def confirm(x:dict):run('update accounts set email_confirmed=1 where email=?',(x.get('email','').lower(),));return {'data':{'confirmed':True}}
@app.post('/api/v1/auth/login')
def login(x:dict):
 a=obj('select * from accounts where email=?',(x.get('email','').lower(),))
 if not a or a['password_hash']!=hashlib.sha256(x.get('password','').encode()).hexdigest() or not a['email_confirmed'] or a['is_blocked']:raise HTTPException(401,'INVALID_CREDENTIALS')
 run('update accounts set is_logged_in=1 where id=?',(a['id'],));return {'data':{'accountId':a['id'],'role':a['role'],'email':a['email']}}
@app.post('/api/v1/auth/logout')
def logout(a=Header(None,alias='X-User-Id')):
 if not a:raise HTTPException(401,'UNAUTHORIZED')
 run('update accounts set is_logged_in=0 where id=?',(a,));return {'data':{'loggedOut':True}}
@app.get('/api/v1/account')
def account(a=Depends(actor)):
 need(a,('USER','OPERATOR','ADMIN'));return {'data':{k:v for k,v in a.items() if k!='password_hash'}}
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
@app.get('/')
def root():return FileResponse(str(BASE_DIR/'static'/'index.html'))
