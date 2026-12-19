import os, secrets, csv, io, logging
from datetime import date, datetime, timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_file, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from werkzeug.exceptions import HTTPException, NotFound
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

BASE=os.path.dirname(os.path.abspath(__file__))
DATABASE_URL=os.getenv('DATABASE_URL','sqlite:///'+os.path.join(BASE,'busenaz.db'))
if DATABASE_URL.startswith('postgres://'): DATABASE_URL=DATABASE_URL.replace('postgres://','postgresql://',1)
engine=create_engine(DATABASE_URL, pool_pre_ping=True, connect_args={'check_same_thread':False} if DATABASE_URL.startswith('sqlite') else {})
DB=sessionmaker(bind=engine)
app=Flask(__name__)
app.secret_key=os.getenv('SECRET_KEY',secrets.token_hex(32))
app.config['MAX_CONTENT_LENGTH']=16*1024*1024
logging.basicConfig(filename=os.path.join(BASE,'app.log'),level=logging.ERROR)

def init_db():
    with engine.begin() as c:
        c.execute(text("""CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username VARCHAR(100) UNIQUE NOT NULL, password_hash TEXT NOT NULL, role VARCHAR(20) DEFAULT 'admin')"""))
        c.execute(text("""CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, code VARCHAR(60) UNIQUE, company VARCHAR(250) NOT NULL, contact VARCHAR(150), phone VARCHAR(80), city VARCHAR(100), address TEXT, tax_office VARCHAR(120), tax_no VARCHAR(100), note TEXT, created_at TEXT)"""))
        c.execute(text("""CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, code VARCHAR(80) UNIQUE NOT NULL, model VARCHAR(250), brand VARCHAR(120), color VARCHAR(100), sizes VARCHAR(150), group_name VARCHAR(150), price NUMERIC DEFAULT 0, description TEXT)"""))
        c.execute(text("""CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, order_no VARCHAR(80) UNIQUE, order_date TEXT, customer_id INTEGER, brand VARCHAR(120), due_date TEXT, note TEXT, subtotal NUMERIC DEFAULT 0, vat NUMERIC DEFAULT 0, total NUMERIC DEFAULT 0, status VARCHAR(40) DEFAULT 'Bekliyor', created_at TEXT, FOREIGN KEY(customer_id) REFERENCES customers(id))"""))
        c.execute(text("""CREATE TABLE IF NOT EXISTS order_items(id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL, product_code VARCHAR(80), model VARCHAR(250), color VARCHAR(100), size VARCHAR(100), qty INTEGER, price NUMERIC, amount NUMERIC, FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE)"""))
        c.execute(text("""CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY, customer_id INTEGER, order_id INTEGER, pay_date TEXT, method VARCHAR(80), amount NUMERIC, note TEXT, FOREIGN KEY(customer_id) REFERENCES customers(id), FOREIGN KEY(order_id) REFERENCES orders(id))"""))
        if c.execute(text('SELECT count(*) FROM users')).scalar()==0:
            user=os.getenv('ADMIN_USER','BUSENAZ'); pw=os.getenv('ADMIN_PASSWORD','3744')
            if not pw: pw=secrets.token_urlsafe(14); print('İlk yönetici şifresi:',pw)
            c.execute(text('INSERT INTO users(username,password_hash) VALUES(:u,:p)'),{'u':user,'p':generate_password_hash(pw)})
init_db()
def db(): return DB()
def login_required(fn):
    @wraps(fn)
    def wrapper(*a,**k):
        if not session.get('uid'): return redirect(url_for('login',next=request.path))
        return fn(*a,**k)
