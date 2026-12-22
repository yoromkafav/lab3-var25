"""Учётные записи, пароли и сеансы браузера."""
import hashlib
import secrets
import time

from fastapi import HTTPException
from pydantic import BaseModel, Field

from demo_accounts import DEMO_ACCOUNTS

COOKIE = 'sweet_session'
LIFETIME = 8 * 60 * 60


class Login(BaseModel):
    email: str = Field(..., max_length=254, example="user@konditerskaya.local")
    password: str = Field(..., min_length=1, max_length=256, example="пароль из отчёта")


class Registration(Login):
    fullName: str = Field(..., min_length=1, max_length=100)


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 600000)
    return f'pbkdf2${salt}${digest.hex()}'


def initialize(connection):
    for uid, email, name, role, encoded in DEMO_ACCOUNTS:
        connection.execute("""INSERT OR IGNORE INTO accounts
            (id,email,full_name,role,password_hash,email_confirmed)
            VALUES (?,?,?,?,?,1)""", (uid, email, name, role, encoded))
        # Заменяем старый учебный пароль только у исходного администратора.
        if role == 'ADMIN':
            connection.execute("""UPDATE accounts SET password_hash=?, is_logged_in=0
                WHERE id=? AND email=? AND role='ADMIN' AND length(password_hash)=64""",
                (encoded, uid, email))


def authenticate(connection, email, password):
    user = connection.execute("SELECT * FROM accounts WHERE email=?",
                              (email.strip().lower(),)).fetchone()
    if user is None or user['is_blocked'] or not user['email_confirmed']:
        raise HTTPException(401, "INVALID_CREDENTIALS")
    stored = user['password_hash']
    legacy = len(stored) == 64
    if legacy:
        candidate = hashlib.sha256(password.encode()).hexdigest()
    else:
        candidate = hash_password(password, stored.split('$')[1])
    if not secrets.compare_digest(stored, candidate):
        raise HTTPException(401, "INVALID_CREDENTIALS")
    if legacy:
        connection.execute("UPDATE accounts SET password_hash=? WHERE id=?",
                           (hash_password(password), user['id']))
    return dict(user)


def session_key(token):
    return hashlib.sha256(token.encode()).hexdigest()


def begin_session(connection, request, response, uid):
    token = secrets.token_urlsafe(32)
    old = request.cookies.get(COOKIE, '')
    now = int(time.time())
    connection.execute('DELETE FROM sessions WHERE expires<=? OR digest=?',
                       (now, session_key(old)))
    connection.execute('INSERT INTO sessions VALUES (?,?,?)',
                       (session_key(token), uid, now + LIFETIME))
    response.set_cookie(COOKIE, token, max_age=LIFETIME, httponly=True,
                        samesite='lax', secure=request.url.scheme == 'https'
                        or request.url.hostname not in ('localhost','127.0.0.1','::1'))
