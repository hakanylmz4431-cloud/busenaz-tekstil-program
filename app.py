import os, secrets, csv, io, logging
from datetime import date, datetime, timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_file, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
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
    return wrapper
def money(x): return f'{float(x or 0):,.2f} ₺'
@app.context_processor
def common(): return {'money':money,'today':date.today().isoformat()}
@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        with db() as s:
            u=s.execute(text('SELECT * FROM users WHERE username=:u'),{'u':request.form.get('username','')}).mappings().first()
        if u and check_password_hash(u['password_hash'],request.form.get('password','')):
            session.clear(); session['uid']=u['id']; session['username']=u['username']
            return redirect(request.args.get('next') or url_for('home'))
        flash('Kullanıcı adı veya şifre hatalı.','error')
    return render_template('login.html')
@app.route('/logout')
def logout(): session.clear(); return redirect(url_for('login'))
@app.route('/')
@login_required
def home():
    with db() as s:
        stats={'orders':s.execute(text('select count(*) from orders')).scalar(),
        'total':s.execute(text('select coalesce(sum(total),0) from orders')).scalar(),
        'paid':s.execute(text('select coalesce(sum(amount),0) from payments')).scalar(),
        'customers':s.execute(text('select count(*) from customers')).scalar(),
        'products':s.execute(text('select count(*) from products')).scalar()}
        stats['balance']=float(stats['total'])-float(stats['paid'])
        upcoming=s.execute(text("""select o.*,c.company from orders o left join customers c on c.id=o.customer_id where due_date between :a and :b order by due_date"""),{'a':date.today().isoformat(),'b':(date.today()+timedelta(days=14)).isoformat()}).mappings().all()
        latest=s.execute(text('select o.*,c.company from orders o left join customers c on c.id=o.customer_id order by o.id desc limit 10')).mappings().all()
    return render_template('home.html',stats=stats,upcoming=upcoming,latest=latest)
@app.route('/customers',methods=['GET','POST'])
@login_required
def customers():
    with db() as s:
        if request.method=='POST':
            f=request.form
            try:s.execute(text("""insert into customers(code,company,contact,phone,city,address,tax_office,tax_no,note,created_at) values(:code,:company,:contact,:phone,:city,:address,:tax_office,:tax_no,:note,:at)"""),dict(code=f['code'],company=f['company'],contact=f.get('contact'),phone=f.get('phone'),city=f.get('city'),address=f.get('address'),tax_office=f.get('tax_office'),tax_no=f.get('tax_no'),note=f.get('note'),at=datetime.now().isoformat()));s.commit();flash('Müşteri kaydedildi.','ok')
            except IntegrityError:s.rollback();flash('Müşteri kodu mevcut.','error')
            return redirect(url_for('customers'))
        rows=s.execute(text('select * from customers order by company')).mappings().all()
    return render_template('customers.html',rows=rows)
@app.route('/customers/<int:id>',methods=['GET','POST'])
@login_required
def customer_edit(id):
    with db() as s:
        if request.method=='POST':
            f=request.form;s.execute(text('update customers set code=:code,company=:company,contact=:contact,phone=:phone,city=:city,address=:address,tax_office=:tax_office,tax_no=:tax_no,note=:note where id=:id'),dict(**f,id=id));s.commit();flash('Müşteri güncellendi.','ok');return redirect(url_for('customers'))
        r=s.execute(text('select * from customers where id=:id'),{'id':id}).mappings().first()
    if not r:abort(404)
    return render_template('customer_edit.html',r=r)
@app.route('/customers/delete/<int:id>',methods=['POST'])
@login_required
def customer_delete(id):
    with db() as s:
        try:s.execute(text('delete from customers where id=:id'),{'id':id});s.commit();flash('Müşteri silindi.','ok')
        except IntegrityError:s.rollback();flash('Siparişi bulunan müşteri silinemez.','error')
    return redirect(url_for('customers'))
@app.route('/products',methods=['GET','POST'])
@login_required
def products():
    with db() as s:
        if request.method=='POST':
            f=request.form
            try:s.execute(text('insert into products(code,model,brand,color,sizes,group_name,price,description) values(:code,:model,:brand,:color,:sizes,:group_name,:price,:description)'),dict(code=f['code'],model=f.get('model'),brand=f.get('brand'),color=f.get('color'),sizes=f.get('sizes'),group_name=f.get('group_name'),price=float(f.get('price') or 0),description=f.get('description')));s.commit();flash('Ürün kaydedildi.','ok')
            except IntegrityError:s.rollback();flash('Ürün kodu mevcut.','error')
            return redirect(url_for('products'))
        rows=s.execute(text('select * from products order by code')).mappings().all()
    return render_template('products.html',rows=rows)
@app.route('/products/<int:id>',methods=['GET','POST'])
@login_required
def product_edit(id):
    with db() as s:
        if request.method=='POST':
            f=request.form;s.execute(text('update products set code=:code,model=:model,brand=:brand,color=:color,sizes=:sizes,group_name=:group_name,price=:price,description=:description where id=:id'),dict(**f,price=float(f.get('price') or 0),id=id));s.commit();flash('Ürün güncellendi.','ok');return redirect(url_for('products'))
        r=s.execute(text('select * from products where id=:id'),{'id':id}).mappings().first()
    if not r:abort(404)
    return render_template('product_edit.html',r=r)
@app.route('/products/delete/<int:id>',methods=['POST'])
@login_required
def product_delete(id):
    with db() as s:s.execute(text('delete from products where id=:id'),{'id':id});s.commit()
    flash('Ürün silindi.','ok');return redirect(url_for('products'))
@app.route('/api/product/<code>')
@login_required
def product_api(code):
    with db() as s:r=s.execute(text('select * from products where code=:c'),{'c':code}).mappings().first()
    return dict(r) if r else {}
@app.route('/orders')
@login_required
def orders():
    with db() as s:rows=s.execute(text('select o.*,c.company from orders o left join customers c on c.id=o.customer_id order by o.id desc')).mappings().all()
    return render_template('orders.html',rows=rows)
def save_order(order_id=None):
    f=request.form; codes=f.getlist('product_code[]');models=f.getlist('model[]');colors=f.getlist('color[]');sizes=f.getlist('size[]');qtys=f.getlist('qty[]');prices=f.getlist('price[]')
    items=[];subtotal=0
    for i,code in enumerate(codes):
        if not code.strip():continue
        q=int(qtys[i] or 0);p=float(prices[i] or 0)
        if q<=0:continue
        amount=q*p;items.append((code,models[i],colors[i],sizes[i],q,p,amount));subtotal+=amount
    vat=subtotal*float(f.get('vat_rate') or 0)/100;total=subtotal+vat
    with db() as s:
        if order_id:
            s.execute(text('update orders set order_date=:d,customer_id=:c,brand=:b,due_date=:due,note=:n,subtotal=:sub,vat=:vat,total=:total,status=:st where id=:id'),dict(d=f['order_date'],c=f['customer_id'],b=f.get('brand'),due=f.get('due_date'),n=f.get('note'),sub=subtotal,vat=vat,total=total,st=f.get('status','Bekliyor'),id=order_id))
            s.execute(text('delete from order_items where order_id=:id'),{'id':order_id});oid=order_id
        else:
            no='BS-'+datetime.now().strftime('%y%m%d-%H%M%S')
            oid=s.execute(text('insert into orders(order_no,order_date,customer_id,brand,due_date,note,subtotal,vat,total,status,created_at) values(:no,:d,:c,:b,:due,:n,:sub,:vat,:total,:st,:at)'),dict(no=no,d=f['order_date'],c=f['customer_id'],b=f.get('brand'),due=f.get('due_date'),n=f.get('note'),sub=subtotal,vat=vat,total=total,st=f.get('status','Bekliyor'),at=datetime.now().isoformat())).lastrowid
        for it in items:s.execute(text('insert into order_items(order_id,product_code,model,color,size,qty,price,amount) values(:oid,:code,:model,:color,:size,:qty,:price,:amount)'),dict(oid=oid,code=it[0],model=it[1],color=it[2],size=it[3],qty=it[4],price=it[5],amount=it[6]))
        s.commit()
    return oid
@app.route('/orders/new',methods=['GET','POST'])
@login_required
def order_new():
    if request.method=='POST':
        try:oid=save_order();flash('Sipariş oluşturuldu.','ok');return redirect(url_for('order_detail',id=oid))
        except Exception as e:logging.exception(e);flash('Sipariş kaydedilemedi. Alanları kontrol edin.','error')
    with db() as s:cs=s.execute(text('select * from customers order by company')).mappings().all();ps=s.execute(text('select * from products order by code')).mappings().all()
    return render_template('order_form.html',o=None,items=[],cs=cs,ps=ps)
@app.route('/orders/<int:id>',methods=['GET'])
@login_required
def order_detail(id):
    with db() as s:
        o=s.execute(text('select o.*,c.company,c.phone,c.address from orders o left join customers c on c.id=o.customer_id where o.id=:id'),{'id':id}).mappings().first()
        if not o:abort(404)
        items=s.execute(text('select * from order_items where order_id=:id'),{'id':id}).mappings().all()
        pays=s.execute(text('select * from payments where order_id=:id order by pay_date'),{'id':id}).mappings().all()
        paid=s.execute(text('select coalesce(sum(amount),0) from payments where order_id=:id'),{'id':id}).scalar()
    return render_template('order_detail.html',o=o,items=items,pays=pays,paid=paid)
@app.route('/orders/edit/<int:id>',methods=['GET','POST'])
@login_required
def order_edit(id):
    with db() as s:
        o=s.execute(text('select * from orders where id=:id'),{'id':id}).mappings().first()
        if not o:abort(404)
        if request.method=='POST':
            oid=save_order(id);flash('Sipariş güncellendi.','ok');return redirect(url_for('order_detail',id=oid))
        items=s.execute(text('select * from order_items where order_id=:id'),{'id':id}).mappings().all()
        cs=s.execute(text('select * from customers order by company')).mappings().all();ps=s.execute(text('select * from products order by code')).mappings().all()
    return render_template('order_form.html',o=o,items=items,cs=cs,ps=ps)
@app.route('/orders/delete/<int:id>',methods=['POST'])
@login_required
def order_delete(id):
    with db() as s:s.execute(text('delete from order_items where order_id=:id'),{'id':id});s.execute(text('delete from orders where id=:id'),{'id':id});s.commit()
    flash('Sipariş silindi.','ok');return redirect(url_for('orders'))
@app.route('/payments',methods=['GET','POST'])
@login_required
def payments():
    with db() as s:
        cs=s.execute(text('select * from customers order by company')).mappings().all();os=s.execute(text('select o.*,c.company from orders o join customers c on c.id=o.customer_id order by o.id desc')).mappings().all()
        if request.method=='POST':
            f=request.form;amount=float(f.get('amount') or 0)
            if amount<=0:flash('Tutar sıfırdan büyük olmalı.','error')
            else:s.execute(text('insert into payments(customer_id,order_id,pay_date,method,amount,note) values(:c,:o,:d,:m,:a,:n)'),dict(c=f['customer_id'],o=int(f['order_id']) if f.get('order_id') else None,d=f['pay_date'],m=f['method'],a=amount,n=f.get('note')));s.commit();flash('Tahsilat kaydedildi.','ok')
            return redirect(url_for('payments'))
        rows=s.execute(text('select p.*,c.company,o.order_no from payments p left join customers c on c.id=p.customer_id left join orders o on o.id=p.order_id order by p.id desc')).mappings().all()
    return render_template('payments.html',cs=cs,os=os,rows=rows)
@app.route('/ledger/<int:id>')
@login_required
def ledger(id):
    with db() as s:
        c=s.execute(text('select * from customers where id=:id'),{'id':id}).mappings().first()
        if not c:abort(404)
        orders=s.execute(text('select * from orders where customer_id=:id order by order_date'),{'id':id}).mappings().all()
        payments=s.execute(text('select * from payments where customer_id=:id order by pay_date'),{'id':id}).mappings().all()
        total=s.execute(text('select coalesce(sum(total),0) from orders where customer_id=:id'),{'id':id}).scalar()
        paid=s.execute(text('select coalesce(sum(amount),0) from payments where customer_id=:id'),{'id':id}).scalar()
    return render_template('ledger.html',c=c,orders=orders,payments=payments,total=total,paid=paid)
@app.route('/reports')
@login_required
def reports():
    start=request.args.get('start','');end=request.args.get('end','')
    q='select o.*,c.company from orders o left join customers c on c.id=o.customer_id where 1=1';params={}
    if start:q+=' and order_date>=:start';params['start']=start
    if end:q+=' and order_date<=:end';params['end']=end
    q+=' order by order_date desc'
    with db() as s:rows=s.execute(text(q),params).mappings().all()
    return render_template('reports.html',rows=rows,start=start,end=end,total=sum(float(x['total'] or 0) for x in rows))
@app.route('/reports/csv')
@login_required
def csv_report():
    with db() as s:rows=s.execute(text('select o.order_no,o.order_date,c.company,o.brand,o.due_date,o.subtotal,o.vat,o.total,o.status from orders o left join customers c on c.id=o.customer_id order by o.order_date desc')).all()
    out=io.StringIO();w=csv.writer(out);w.writerow(['Sipariş No','Tarih','Müşteri','Marka','Termin','Ara Toplam','KDV','Genel Toplam','Durum']);w.writerows(rows)
    return send_file(io.BytesIO(out.getvalue().encode('utf-8-sig')),mimetype='text/csv',as_attachment=True,download_name='busenaz_siparis_raporu.csv')
@app.route('/print/<int:id>')
@login_required
def print_order(id):
    with db() as s:o=s.execute(text('select o.*,c.company,c.contact,c.phone,c.address from orders o left join customers c on c.id=o.customer_id where o.id=:id'),{'id':id}).mappings().first();items=s.execute(text('select * from order_items where order_id=:id'),{'id':id}).mappings().all();paid=s.execute(text('select coalesce(sum(amount),0) from payments where order_id=:id'),{'id':id}).scalar()
    return render_template('print_order.html',o=o,items=items,paid=paid)
@app.route('/backup')
@login_required
def backup_page():
    return render_template('backup.html',path=DATABASE_URL)
@app.route('/settings',methods=['GET','POST'])
@login_required
def settings():
    if request.method=='POST':
        old=request.form['old'];new=request.form['new']
        with db() as s:u=s.execute(text('select * from users where id=:id'),{'id':session['uid']}).mappings().first()
        if check_password_hash(u['password_hash'],old) and len(new)>=10:
            with db() as s:s.execute(text('update users set password_hash=:p where id=:id'),{'p':generate_password_hash(new),'id':session['uid']});s.commit()
            flash('Şifre değiştirildi.','ok')
        else:flash('Mevcut şifre yanlış veya yeni şifre en az 10 karakter olmalı.','error')
    return render_template('settings.html')
@app.errorhandler(Exception)
def errors(e):
    logging.exception(e)
    if isinstance(e,404):return render_template('error.html',msg='Sayfa bulunamadı.'),404
    return render_template('error.html',msg='Beklenmeyen hata. İşlem kaydedilememiş olabilir.'),500
if __name__=='__main__':app.run(host='0.0.0.0',port=int(os.getenv('PORT',5000)),debug=False)
