"""VOLT MOBILE: independent, role-based ecommerce integration laboratory.
Local demo only; no payment processing, email verification, or production admin security.
"""
import os, re, json, time, sqlite3, secrets, hashlib
from pathlib import Path
from functools import wraps
from urllib.request import urlopen, Request
from urllib.error import URLError
from flask import Flask, render_template, jsonify, request, redirect, url_for, session, flash, abort, g
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config.update(SECRET_KEY=os.environ.get('VOLT_SECRET_KEY') or secrets.token_hex(32),
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                  MAX_CONTENT_LENGTH=16*1024)
BASE=Path(__file__).resolve().parent
DB=Path(os.getenv('VOLT_DB_PATH',str(BASE/'volt_demo.sqlite3')))
API=os.getenv('MISBAR_API_BASE','http://127.0.0.1:5056').rstrip('/')
OWNER_CODE=os.getenv('VOLT_OWNER_INVITE_CODE','MISBAR-OWNER-DEMO')
LAB_KEY_FILE=BASE.parent/'.misbar_lab_key'
def misbar_call(path, method='GET', data=None, timeout=2.5):
 if os.getenv('MISBAR_LAB_KEY'):
  secret=os.environ['MISBAR_LAB_KEY']
 else:
  if not LAB_KEY_FILE.exists():raise RuntimeError('شغّلي منصة مِسبار أولًا لتوليد صلاحية الربط المحلية')
  secret=LAB_KEY_FILE.read_text(encoding='ascii').strip()
 if not secret:raise RuntimeError('missing bridge capability')
 payload=json.dumps(data).encode('utf-8') if data is not None else None
 headers={'X-Misbar-Lab-Key':secret}
 if payload is not None:headers['Content-Type']='application/json'
 req=Request(API+path,data=payload,headers=headers,method=method)
 with urlopen(req,timeout=timeout) as response:return json.load(response)

CATALOG={
 'nova':{'id':'nova','name':'Nova X5','price':1299,'desc':'شاشة 6.5 بوصة وذاكرة 128GB وبطارية 5000mAh','specs':['شاشة 6.5 بوصة','128GB','بطارية 5000mAh'],'shade':'#61bad1'},
 'aura':{'id':'aura','name':'Aura 12 Pro','price':2299,'desc':'شاشة OLED 6.7 بوصة وذاكرة 256GB وكاميرا 50MP','specs':['شاشة OLED 6.7','256GB','كاميرا 50MP'],'shade':'#979ce1'},
 'orbit':{'id':'orbit','name':'Orbit Air','price':1699,'desc':'شاشة 6.6 بوصة وذاكرة 256GB وبطارية 4800mAh','specs':['شاشة 6.6 بوصة','256GB','بطارية 4800mAh'],'shade':'#84cead'},
 'pixel':{'id':'pixel','name':'Pixelia S','price':1899,'desc':'شاشة AMOLED وذاكرة 128GB وكاميرا 64MP','specs':['شاشة AMOLED','128GB','كاميرا 64MP'],'shade':'#e1a39a'}
}

def db():
    conn=sqlite3.connect(DB,timeout=8)
    conn.row_factory=sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    return conn

def init_db():
    DB.parent.mkdir(parents=True,exist_ok=True)
    with db() as c:
        c.executescript('''
         CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('customer','owner')),created REAL NOT NULL);
         CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT,customer_id INTEGER NOT NULL REFERENCES accounts(id),items TEXT NOT NULL,total INTEGER NOT NULL,status TEXT NOT NULL DEFAULT 'demo',created REAL NOT NULL);
         CREATE INDEX IF NOT EXISTS idx_orders_owner ON orders(created);
         CREATE TABLE IF NOT EXISTS pairing_challenges(id INTEGER PRIMARY KEY CHECK(id=1),token_hash TEXT NOT NULL,expires_at REAL NOT NULL,used INTEGER NOT NULL DEFAULT 0);
        ''')
init_db()

def _local_demo():
    return os.getenv('VOLT_DEMO_NO_LOGIN', '1') == '1' or request.host.split(':',1)[0] in ('localhost','127.0.0.1')

@app.before_request
def user_context():
    g.user=None
    uid=session.get('uid')
    if not isinstance(uid,int) and _local_demo():
        # The hackathon companion store opens directly in its demo-owner view.
        with db() as c:
            row=c.execute("SELECT id FROM accounts WHERE email='demo-owner@volt.local'").fetchone()
            if row:
                uid=row['id']
            else:
                cur=c.execute(
                    'INSERT INTO accounts(name,email,password_hash,role,created) VALUES(?,?,?,?,?)',
                    ('مالك متجر التجربة','demo-owner@volt.local',generate_password_hash(secrets.token_urlsafe(32)),'owner',time.time())
                )
                uid=cur.lastrowid
        session['uid']=uid
    if isinstance(uid,int):
        with db() as c:g.user=c.execute('SELECT id,name,email,role FROM accounts WHERE id=?',(uid,)).fetchone()
    if 'csrf' not in session:session['csrf']=secrets.token_urlsafe(32)

@app.context_processor
def common():return {'shop_user':g.get('user'), 'csrf_token':session.get('csrf')}

@app.after_request
def safety_headers(resp):
    resp.headers['X-Content-Type-Options']='nosniff'
    resp.headers['X-Frame-Options']='DENY'
    resp.headers['Referrer-Policy']='strict-origin-when-cross-origin'
    resp.headers['Cache-Control']='no-store'
    return resp

def csrf_check():
    token=request.form.get('csrf') or request.headers.get('X-CSRF-Token','')
    if not token or not secrets.compare_digest(str(token),str(session.get('csrf',''))):abort(403)

def requires(role=None):
    def decorator(fn):
        @wraps(fn)
        def wrapped(*args,**kwargs):
            if not g.user:return redirect(url_for('login'))
            if role and g.user['role']!=role:abort(403)
            return fn(*args,**kwargs)
        return wrapped
    return decorator

@app.get('/')
def shop():return render_template('store.html',api_base=API)

@app.get('/product/<product_id>')
def product(product_id):
    if product_id not in CATALOG:abort(404)
    return render_template('store.html',api_base=API,current_product=CATALOG[product_id])

@app.route('/register',methods=['GET','POST'])
def register():
    return redirect(url_for('owner_panel'))
    if g.user:return redirect(url_for('owner_panel') if g.user['role']=='owner' else url_for('shop'))
    if request.method=='POST':
        csrf_check()
        name=(request.form.get('name') or '').strip()[:80]
        email=(request.form.get('email') or '').strip().lower()[:150]
        password=request.form.get('password') or ''
        role=request.form.get('role')
        if role not in ('customer','owner'):abort(400)
        if not 2<=len(name)<=80 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or not 10<=len(password)<=128:
            flash('الاسم والبريد وكلمة المرور (10 أحرف على الأقل) مطلوبة.','error')
        elif role=='owner' and request.host.split(':')[0] not in ('localhost','127.0.0.1') and (not os.getenv('VOLT_OWNER_INVITE_CODE') or len(os.environ['VOLT_OWNER_INVITE_CODE'])<16):
            flash('إنشاء حساب المالك غير متاح حتى يضبط المشرف رمز دعوة خاصًا قويًا.','error')
        elif role=='owner' and not secrets.compare_digest(request.form.get('owner_code','').encode('utf-8'),OWNER_CODE.encode('utf-8')):
            flash('رمز دعوة مالك المتجر غير صحيح.','error')
        else:
            try:
                with db() as c:
                    cur=c.execute('INSERT INTO accounts(name,email,password_hash,role,created) VALUES(?,?,?,?,?)', (name,email,generate_password_hash(password),role,time.time()))
                    uid=cur.lastrowid
                session.clear();session['uid']=uid;session['csrf']=secrets.token_urlsafe(32)
                return redirect(url_for('owner_panel') if role=='owner' else url_for('shop'))
            except sqlite3.IntegrityError:flash('هذا البريد مسجل مسبقًا.','error')
    return render_template('auth.html',mode='register',owner_demo_code=OWNER_CODE if request.host.split(':')[0] in ('localhost','127.0.0.1') else None)

@app.route('/login',methods=['GET','POST'])
def login():
    return redirect(url_for('owner_panel'))
    if g.user:return redirect(url_for('owner_panel') if g.user['role']=='owner' else url_for('shop'))
    if request.method=='POST':
        csrf_check()
        email=(request.form.get('email') or '').strip().lower()[:150]
        password=request.form.get('password') or ''
        with db() as c:account=c.execute('SELECT * FROM accounts WHERE email=?',(email,)).fetchone()
        if account and check_password_hash(account['password_hash'],password):
            session.clear();session['uid']=account['id'];session['csrf']=secrets.token_urlsafe(32)
            return redirect(url_for('owner_panel') if account['role']=='owner' else url_for('shop'))
        flash('البريد أو كلمة المرور غير صحيحة.','error')
    return render_template('auth.html',mode='login')

@app.post('/logout')
def logout():
    return redirect(url_for('owner_panel'))
    csrf_check();session.clear();return redirect(url_for('shop'))

@app.get('/owner')
@requires('owner')
def owner_panel():return render_template('owner.html',misbar_url=API)

@app.get('/api/owner/summary')
@requires('owner')
def owner_summary():
    with db() as c:
        total=c.execute('SELECT COUNT(*) FROM orders').fetchone()[0]
        total_value=c.execute('SELECT COALESCE(SUM(total),0) FROM orders').fetchone()[0]
        recent=[dict(r) for r in c.execute('SELECT orders.id,accounts.name,orders.total,orders.created FROM orders JOIN accounts ON accounts.id=orders.customer_id ORDER BY orders.id DESC LIMIT 10')]
    bridge={'active':False,'total':0,'by_reason':{},'recent':[],'browser_p95_ms':None,'browser_samples':0}
    status='مِسبار غير متصل أو لم يبدأ تشغيل خادمه'
    try:
        bridge=misbar_call('/api/connect/metrics',timeout=1.5)
        status='مِسبار مفعل' if bridge.get('active') else 'مِسبار غير مفعل'
    except (OSError,ValueError):pass
    return jsonify(ok=True,store='ڤولت موبايل',bridge=bridge,connection_status=status,orders_demo=total,orders_demo_value=total_value,recent_orders=recent,disclaimer='هذه الطلبات محاكاة، وليست مبيعات حقيقية ولا دليلًا على تحويل سببه مِسبار.')

@app.post('/api/owner/misbar-activation')
@requires('owner')
def owner_misbar_activation():
    return jsonify(error='يتم الربط والتفعيل حصريًا من حساب التاجر في مِسبار؛ وتظهر النتائج هنا داخل لوحة مالك ڤولت'),403

@app.post('/api/orders/demo')
def demo_order():
    csrf_check()
    data=request.get_json(silent=True) or {}
    items=data.get('items')
    if not isinstance(items,list) or not 1<=len(items)<=20 or not all(type(x)==str and x in CATALOG for x in items):return jsonify(error='سلة غير صالحة'),400
    total=sum(CATALOG[x]['price'] for x in items)
    with db() as c:
        guest=c.execute("SELECT id FROM accounts WHERE email='demo-customer@volt.local'").fetchone()
        if guest:
            customer_id=guest['id']
        else:
            cur_guest=c.execute(
                'INSERT INTO accounts(name,email,password_hash,role,created) VALUES(?,?,?,?,?)',
                ('زائر المتجر التجريبي','demo-customer@volt.local',generate_password_hash(secrets.token_urlsafe(32)),'customer',time.time())
            )
            customer_id=cur_guest.lastrowid
        cur=c.execute('INSERT INTO orders(customer_id,items,total,created) VALUES(?,?,?,?)',(customer_id,json.dumps(items),total,time.time()))
    return jsonify(ok=True,order_id=cur.lastrowid,total=total,simulation=True)

@app.get('/my-orders')
@requires('customer')
def my_orders():
    with db() as c:orders=[dict(row) for row in c.execute('SELECT id,items,total,created FROM orders WHERE customer_id=? ORDER BY id DESC',(g.user['id'],))]
    return render_template('orders.html',orders=orders)

# The link proves control of an authenticated owner account, not mere knowledge of a store URL.
# A challenge lasts 10 minutes, is single-use, and is validated server-to-server.
@app.post('/api/owner/misbar-pairing-code')
@requires('owner')
def create_pairing_code():
    csrf_check()
    token=secrets.token_urlsafe(24)
    token_hash=hashlib.sha256(token.encode('utf-8')).hexdigest()
    with db() as c:
        c.execute('INSERT OR REPLACE INTO pairing_challenges(id,token_hash,expires_at,used) VALUES(1,?,?,0)',(token_hash,time.time()+600))
    resp=jsonify(ok=True,code=token,valid_for_seconds=600)
    resp.headers['Cache-Control']='no-store'
    return resp

@app.post('/api/misbar/verify-ownership')
def verify_ownership_for_misbar():
    # Only the MISBAR service with its private inter-service key can consume a challenge.
    provided=request.headers.get('X-Misbar-Lab-Key','')
    try:
        expected=os.getenv('MISBAR_LAB_KEY') or LAB_KEY_FILE.read_text(encoding='ascii').strip()
    except FileNotFoundError:
        expected=''
    if not provided or not expected or not secrets.compare_digest(provided.encode('utf-8'),expected.encode('utf-8')):
        return jsonify(error='forbidden'),403
    data=request.get_json(silent=True) or {}
    code=data.get('code')
    if data.get('site')!='misbar-lab-store' or not isinstance(code,str) or len(code)>128:
        return jsonify(ok=False,verified=False),400
    candidate=hashlib.sha256(code.encode('utf-8')).hexdigest()
    with db() as c:
        row=c.execute('SELECT token_hash,expires_at,used FROM pairing_challenges WHERE id=1').fetchone()
        if not row or row['used'] or time.time()>row['expires_at'] or not secrets.compare_digest(candidate,row['token_hash']):
            return jsonify(ok=False,verified=False),403
        updated=c.execute('UPDATE pairing_challenges SET used=1 WHERE id=1 AND used=0 AND expires_at>? AND token_hash=?', (time.time(),candidate))
        if updated.rowcount != 1:
            return jsonify(ok=False,verified=False),403
    return jsonify(ok=True,verified=True,site='misbar-lab-store')


@app.post('/api/owner/demo-reset-link')
@requires('owner')
def owner_demo_reset_link():
    # Only an authenticated Volt owner can request a fresh demonstration.
    csrf_check()
    # Never accidentally permit resets on Render or on an actual customer store.
    if request.host.split(':', 1)[0] not in ('127.0.0.1', 'localhost') and os.getenv('VOLT_ENABLE_DEMO_RESET') != '1':
        return jsonify(error='إعادة الضبط مغلقة على الخادم المنشور'), 403
    data=request.get_json(silent=True) or {}
    if data.get('confirmation') != 'RESET_VOLT_DEMO_LINK':
        return jsonify(error='تأكيد غير صحيح'), 400
    try:
        outcome=misbar_call('/api/internal/demo/reset-volt-link', method='POST',
            data={'site':'misbar-lab-store','confirmation':'RESET_VOLT_DEMO_LINK'},timeout=6)
    except Exception:
        return jsonify(error='تعذر الاتصال بمِسبار. شغّلي الخادمين وحاولي مجددًا.'), 502
    if not outcome.get('ok') or outcome.get('linked') is not False:
        return jsonify(error='لم ينجح التحقق من إعادة الضبط'), 502
    # Invalidate any previously generated ownership challenge.
    with db() as c:
        c.execute('DELETE FROM pairing_challenges WHERE id=1')
    return jsonify(ok=True, message='تم فصل ڤولت التجريبي وإرجاعه إلى حالة قبل الربط. أنشئي رمزًا جديدًا للتصوير.')


@app.get('/misbar-ready')
def misbar_ready():return jsonify(ready=True,site='misbar-lab-store',integration='preinstalled_demo_widget')

if __name__=='__main__':
    app.run(host='127.0.0.1',port=int(os.getenv('DEMO_STORE_PORT','5057')),debug=False)
