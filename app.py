"""MISBAR — self-contained hackathon MVP. Run: python app.py"""
import os
import json
import uuid
import sqlite3
import threading
import secrets
from datetime import datetime, timezone, timedelta
from collections import Counter
from flask import Flask, render_template, request, jsonify, g, session, redirect, url_for, abort, flash
from pathlib import Path
from werkzeug.security import generate_password_hash, check_password_hash
from urllib.request import urlopen
from dotenv import load_dotenv

# Load .env from this project's directory, independent of where the terminal starts.
# Existing environment variables take priority (useful for secure cloud deployment).
load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env", override=False)

from persuasion import generate, status, fallback, diagnostic_status

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.getenv('MISBAR_DB') or os.path.join(BASE, 'misbar.sqlite3')
app = Flask(__name__)
app.secret_key = os.getenv("MISBAR_SESSION_SECRET") or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
app.config["SESSION_COOKIE_SECURE"] = os.getenv("MISBAR_HTTPS", "0") == "1"

def _judging_credentials_visible():
    """Expose demo login hint only when explicitly opted-in and it matches the actual admin password."""
    return (os.getenv("MISBAR_PUBLISHED_DEMO") == "1"
            and os.getenv("MISBAR_ADMIN_PASSWORD") == "2027")

def _local_demo_login():
    """Only allow the published demo password on loopback (local presentation)."""
    return request.host.split(":", 1)[0] in ("127.0.0.1", "localhost")


def _demo_store_origin():
    return os.getenv('VOLT_PUBLIC_URL','http://127.0.0.1:5057').rstrip('/')

def _supported_demo():
    return _local_demo_login() or os.getenv('MISBAR_PUBLISHED_DEMO') == '1'

def _public_store_ready_url():
    return _demo_store_origin() + '/misbar-ready'

def misbar_is_admin():
    return bool(session.get("misbar_admin")) and (
        _local_demo_login() or bool(os.getenv("MISBAR_ADMIN_PASSWORD"))
    )

@app.before_request
def protect_private_misbar_routes():
    protected = request.path in ("/dashboard", "/connect", "/api/analytics", "/api/demo/scenario", "/api/demo/reset", "/api/platform/stores")
    if protected and not misbar_is_admin():
        if request.path.startswith("/api/"):
            return jsonify(error="admin_auth_required"), 403
        return redirect(url_for("misbar_admin_login", next="/dashboard"))

@app.route("/admin/login", methods=["GET", "POST"])
def misbar_admin_login():
    if request.method == "POST":
        supplied = request.form.get("password", "")
        # The judging/demo password is intentionally displayed on the login page
        # ONLY for local access. On deployed hosts, use a strong environment secret.
        expected = "2027" if _local_demo_login() else os.getenv("MISBAR_ADMIN_PASSWORD", "")
        if expected and secrets.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
            session.clear()
            session["misbar_admin"] = True
            return redirect("/dashboard")
        error = "كلمة مرور مسؤول مِسبار غير صحيحة أو لم تُضبط بعد."
    else:
        error = ""
    return render_template("admin_login.html", error=error, show_demo_password=(_local_demo_login() or _judging_credentials_visible()))

@app.post("/admin/logout")
def misbar_admin_logout():
    session.clear()
    return redirect("/")
app.json.ensure_ascii = False
app.config['JSON_AS_ASCII'] = False
app.config['MAX_CONTENT_LENGTH'] = 12000

PRODUCTS = [
    {'id':'p1','name':'سماعات Aura Pro','category':'الصوتيات','price':349,'old_price':429,'image':'headphones.svg','badge':'الأكثر طلبًا','rating':4.9,'color':'#e3e9f7','desc':'عزل ضوضاء نشط وصوت متوازن مع عمر بطارية يصل إلى 35 ساعة.','specs':['عزل ضوضاء نشط','بطارية 35 ساعة','اتصال Bluetooth 5.3']},
    {'id':'p2','name':'سماعات Nova Lite','category':'الصوتيات','price':229,'old_price':289,'image':'earbuds.svg','badge':'قيمة ممتازة','rating':4.7,'color':'#e5f4ef','desc':'سماعات خفيفة للمكالمات والتنقل مع علبة شحن أنيقة.','specs':['عزل ضوضاء للمكالمات','بطارية 24 ساعة','مقاومة رذاذ الماء']},
    {'id':'p3','name':'ساعة Pulse X','category':'الأجهزة الذكية','price':499,'old_price':579,'image':'watch.svg','badge':'جديد','rating':4.8,'color':'#ede8f9','desc':'شاشة نابضة بالحياة، تتبع نشاط يومي وتخصيص كامل للواجهة.','specs':['شاشة AMOLED','تتبع النشاط','بطارية 7 أيام']},
    {'id':'p4','name':'كاميرا Frame Mini','category':'التصوير','price':899,'old_price':1049,'image':'camera.svg','badge':'اختيار المبدعين','rating':4.9,'color':'#f6eae3','desc':'كاميرا صغيرة لأجمل اللقطات اليومية مع وضوح مذهل.','specs':['مستشعر 24MP','تصوير 4K','تثبيت الصورة']},
    {'id':'p5','name':'مكبر صوت Echo One','category':'الصوتيات','price':279,'old_price':329,'image':'speaker.svg','badge':'مميز','rating':4.6,'color':'#e5eff5','desc':'صوت غني في تصميم محمول مناسب لكل جلسة.','specs':['صوت محيطي','بطارية 18 ساعة','مقاومة الماء IPX7']},
    {'id':'p6','name':'شاحن Volt Duo','category':'الإكسسوارات','price':149,'old_price':199,'image':'charger.svg','badge':'عرض خاص','rating':4.8,'color':'#eaf4e9','desc':'شحن سريع موثوق لأجهزتك في المكتب والسفر.','specs':['قدرة 65 واط','منفذا USB-C','حماية من الحرارة']},
]
P_LOOKUP = {p['id']: p for p in PRODUCTS}
EVENT_NAMES = {'product_view':'مشاهدة منتج','repeat_product':'تكرار مشاهدة المنتج','compare':'مقارنة منتجات','shipping_view':'الاطلاع على الشحن','returns_view':'الاطلاع على الاسترجاع','price_focus':'تفحص السعر','add_cart':'إضافة للسلة','cart_open':'فتح السلة','checkout_start':'بدء الدفع','checkout_complete':'إكمال طلب','page_exit':'مؤشر مغادرة','assist_click':'التفاعل مع المساعدة','assist_dismiss':'إغلاق المساعدة','demo_trigger':'تشغيل تجربة توضيحية'}
REASONS = {
 'comparison': {'label':'الحيرة بين المنتجات','suggestion':'مقارنة سريعة تساعدك تختار الأنسب لاحتياجك','title':'محتار بين أكثر من خيار؟','body':'جهزنا لك مقارنة بسيطة بين الخيارات حتى يكون القرار أوضح، بدون استعجال.','button':'قارن المنتجات','icon':'⇄'},
 'shipping': {'label':'استفسار عن الشحن','suggestion':'عرض تفاصيل الشحن والتوصيل بوضوح','title':'عندك سؤال عن التوصيل؟','body':'الشحن التجريبي مجاني للطلبات فوق 500 ر.س، والتوصيل المتوقع من 2 إلى 5 أيام عمل.','button':'تفاصيل الشحن','icon':'↗'},
 'trust': {'label':'الحاجة لمزيد من الثقة','suggestion':'توضيح سياسة الاسترجاع والضمان','title':'تسوّق وأنت مطمئن','body':'تقدر تتعرف على سياسة الاسترجاع خلال 14 يومًا والضمان المذكور لكل منتج.','button':'سياسة الاسترجاع','icon':'✓'},
 'price': {'label':'الاهتمام بالسعر','suggestion':'توضيح القيمة ومميزات المنتج دون خصم تلقائي','title':'خلّنا نوضح لك قيمة اختيارك','body':'شوف مواصفات المنتج ومميزاته قبل قرار الشراء. نساعدك تختار ما يناسبك بدون ضغط.','button':'عرض المزايا','icon':'◇'},
 'cart': {'label':'تردد قبل إتمام الطلب','suggestion':'مراجعة الملخص والتكاليف قبل الدفع','title':'تبغى تتأكد قبل الطلب؟','body':'راجع المنتجات والتكلفة النهائية وموعد التوصيل قبل تأكيد الطلب.','button':'مراجعة السلة','icon':'▣'}
}
RULES = {'compare':('comparison',4),'shipping_view':('shipping',3),'returns_view':('trust',3),'price_focus':('price',2),'repeat_product':('price',2),'cart_open':('cart',1),'page_exit':('cart',3)}
lock = threading.Lock()

def connect():
    conn=sqlite3.connect(DB, timeout=15)
    conn.row_factory=sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL')
    return conn

def init_db():
    with connect() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS sessions (
          id TEXT PRIMARY KEY, created_at TEXT NOT NULL, last_seen TEXT NOT NULL,
          is_demo INTEGER DEFAULT 0, converted INTEGER DEFAULT 0, total REAL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS events (
          id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
          kind TEXT NOT NULL, product_id TEXT, meta TEXT DEFAULT '{}',
          created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS interventions (
          id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
          reason TEXT NOT NULL, confidence INTEGER NOT NULL,
          action TEXT NOT NULL, created_at TEXT NOT NULL, clicked INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS orders (
          id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
          amount REAL NOT NULL, items TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_events_session ON events(session_id);
        CREATE INDEX IF NOT EXISTS idx_events_created ON events(created_at);
        CREATE INDEX IF NOT EXISTS idx_intervention_session ON interventions(session_id);
        ''')

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')

def clean_session(value):
    if not isinstance(value,str) or len(value)>80 or len(value)<8 or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in value):
        return None
    return value

def record(db,sid,kind,pid=None,meta=None, demo=0,at=None):
    stamp=at or now()
    db.execute('INSERT OR IGNORE INTO sessions(id, created_at, last_seen, is_demo) VALUES(?,?,?,?)',(sid,stamp,stamp,demo))
    db.execute('UPDATE sessions SET last_seen=? WHERE id=?',(stamp,sid))
    db.execute('INSERT INTO events(session_id,kind,product_id,meta,created_at) VALUES(?,?,?,?,?)',(sid,kind,pid,json.dumps(meta or {},ensure_ascii=False),stamp))

def infer(db,sid):
    rows=db.execute('SELECT kind,product_id FROM events WHERE session_id=? ORDER BY id',(sid,)).fetchall()
    scores=Counter(); signals=Counter(r['kind'] for r in rows)
    for r in rows:
        if r['kind'] in RULES:
            reason,points=RULES[r['kind']];scores[reason]+=points
    if signals['shipping_view']>=2: scores['shipping']+=2
    if signals['returns_view']>=2: scores['trust']+=2
    if signals['price_focus']>=2: scores['price']+=2
    if signals['compare']>=2: scores['comparison']+=2
    if signals['checkout_start']>=1: scores['cart']+=1
    if not scores: return None
    reason,score=scores.most_common(1)[0]
    confidence=min(93,54+score*6)
    return {'reason':reason,'score':score,'confidence':confidence,**REASONS[reason], 'signals':dict(signals)}

@app.route('/')
def home(): return render_template('home.html', page='home')

@app.route('/shop')
def shop(): return render_template('shop.html',page='shop',products=PRODUCTS)

@app.route('/dashboard')
def dashboard(): return render_template('dashboard.html',page='dashboard')

@app.route('/api/products')
def products_api(): return jsonify(PRODUCTS)

@app.post('/api/track')
def track():
    d=request.get_json(silent=True) or {}
    sid=clean_session(d.get('session_id'))
    kind=d.get('kind','')
    if not sid or kind not in EVENT_NAMES:return jsonify(error='Invalid event'),400
    pid=d.get('product_id') if d.get('product_id') in P_LOOKUP else None
    meta=d.get('meta') if isinstance(d.get('meta'),dict) else {}
    meta={str(k)[:40]:str(v)[:100] for k,v in list(meta.items())[:8]}
    with lock, connect() as db:
        record(db,sid,kind,pid,meta)
        result=infer(db,sid)
        intervention=None
        if result and result['score']>=3 and kind not in ('assist_click','checkout_complete'):
            last=db.execute('SELECT reason, created_at FROM interventions WHERE session_id=? ORDER BY id DESC LIMIT 1',(sid,)).fetchone()
            recent=False
            if last:
                age=(datetime.now(timezone.utc)-datetime.fromisoformat(last['created_at'])).total_seconds()
                recent=age<50
            if not recent:
                db.execute('INSERT INTO interventions(session_id,reason,confidence,action,created_at) VALUES(?,?,?,?,?)',(sid,result['reason'],result['confidence'],result['suggestion'],now()))
                intervention={k:result[k] for k in ('reason','label','title','body','button','icon','confidence')}
    if intervention:
        chosen = P_LOOKUP.get(pid) or P_LOOKUP.get('p1')
        alternative = P_LOOKUP.get('p2') if chosen['id'] != 'p2' else P_LOOKUP.get('p1')
        message = generate(intervention['reason'],chosen,alternative,result['signals'])
        intervention.update({'title':message['headline'],'body':message['message'],'button':message['cta'],'mode':message['mode']})
        if 'notice' in message: intervention['notice']=message['notice']
        with lock, connect() as db:
            db.execute('UPDATE interventions SET action=? WHERE id=(SELECT id FROM interventions WHERE session_id=? ORDER BY id DESC LIMIT 1)',(message['mode']+': '+message['headline'],sid))
    return jsonify(ok=True,inference=result,intervention=intervention,ai_mode=status()['mode'])

@app.get('/api/ai/status')
def ai_status(): return jsonify(status())

@app.get('/api/ai/diagnostics')
def ai_diagnostics(): return jsonify(diagnostic_status())

@app.post('/api/assist/dismiss')
def assist_dismiss():
    d=request.get_json(silent=True) or {}
    sid=clean_session(d.get('session_id'))
    if not sid:return jsonify(error='Invalid session'),400
    with lock, connect() as db: record(db,sid,'assist_dismiss')
    return jsonify(ok=True)

@app.post('/api/assist')
def assist():
    d=request.get_json(silent=True) or {}
    sid=clean_session(d.get('session_id'))
    if not sid:return jsonify(error='Invalid session'),400
    with lock, connect() as db:
        item=db.execute('SELECT id FROM interventions WHERE session_id=? ORDER BY id DESC LIMIT 1',(sid,)).fetchone()
        if item:db.execute('UPDATE interventions SET clicked=1 WHERE id=?',(item['id'],))
        record(db,sid,'assist_click',meta={'action':'open'})
    return jsonify(ok=True)

@app.post('/api/checkout')
def checkout():
    d=request.get_json(silent=True) or {}
    sid=clean_session(d.get('session_id'))
    cart=d.get('items')
    if not sid or not isinstance(cart,list) or not cart or len(cart)>30:return jsonify(error='طلب غير صالح'),400
    valid=[];total=0
    for item in cart:
        if not isinstance(item,dict) or item.get('id') not in P_LOOKUP:return jsonify(error='منتج غير صالح'),400
        try:qty=int(item.get('qty',1))
        except (ValueError,TypeError):return jsonify(error='كمية غير صالحة'),400
        if not 1<=qty<=20:return jsonify(error='كمية غير صالحة'),400
        product=P_LOOKUP[item['id']];total+=qty*product['price'];valid.append({'id':product['id'],'qty':qty,'name':product['name'],'price':product['price']})
    with lock, connect() as db:
        db.execute('INSERT OR IGNORE INTO sessions(id,created_at,last_seen) VALUES(?,?,?)',(sid,now(),now()))
        cur=db.execute('INSERT INTO orders(session_id,amount,items,created_at) VALUES(?,?,?,?)',(sid,total,json.dumps(valid,ensure_ascii=False),now()))
        db.execute('UPDATE sessions SET converted=1,total=total+?,last_seen=? WHERE id=?',(total,now(),sid))
        record(db,sid,'checkout_complete',meta={'amount':total,'order_id':cur.lastrowid})
        order_id=cur.lastrowid
    return jsonify(ok=True,order_id=f'MB-{order_id:05}',total=total)

@app.get('/api/platform/stores')
def platform_stores():
    """Admin platform overview: metadata only, never another store's visitor statistics."""
    with connect() as db:
        rows=db.execute('SELECT site_id,origin,activated FROM connected_sites ORDER BY created DESC').fetchall()
    stores=[{'id':r['site_id'],'name':'ڤولت موبايل (متجر الاختبار)' if r['site_id']=='misbar-lab-store' else 'متجر متصل',
             'url':r['origin'],'active':bool(r['activated']),'mode':'تكامل اختبار مصرح به'} for r in rows]
    return jsonify(ok=True,registered=len(stores),connected=sum(x['active'] for x in stores),stores=stores,
        note='حالات الربط فقط؛ نتائج وسلوك زوار كل متجر متاحة لمالكه ولا تظهر لإدارة مِسبار.')

@app.get('/api/analytics')
def analytics():
    include_demo=request.args.get('demo','1')!='0'
    filterclause='' if include_demo else 'WHERE s.is_demo=0'
    with connect() as db:
        sess=db.execute(f'SELECT s.* FROM sessions s {filterclause} ORDER BY s.last_seen DESC').fetchall()
        ids=[r['id'] for r in sess]
        if not ids:
            return jsonify(stats={'visitors':0,'hesitant':0,'interventions':0,'orders':0,'revenue':0,'assisted_orders':0,'conversion':0},reasons=[],trend=[],sessions=[],timeline=[],demo_enabled=include_demo)
        qmarks=','.join('?' for _ in ids)
        ev=db.execute(f'SELECT * FROM events WHERE session_id IN ({qmarks}) ORDER BY id DESC LIMIT 150',(ids)).fetchall()
        ints=db.execute(f'SELECT * FROM interventions WHERE session_id IN ({qmarks}) ORDER BY id DESC',ids).fetchall()
        orders=db.execute(f'SELECT * FROM orders WHERE session_id IN ({qmarks})',ids).fetchall()
        reasons=Counter(x['reason'] for x in ints)
        ever_hesitant={i['session_id'] for i in ints}
        assist_sids={i['session_id'] for i in ints if i['clicked']}
        unique_assisted_orders={o['session_id'] for o in orders if o['session_id'] in assist_sids}
        counts=Counter(e['session_id'] for e in ev)
        last_reason={}
        for i in ints:
            if i['session_id'] not in last_reason:last_reason[i['session_id']]=i['reason']
        stats={'visitors':len(sess),'hesitant':len(ever_hesitant),'interventions':len(ints),'orders':len(orders),'revenue':round(sum(o['amount'] for o in orders),2),'assisted_orders':len(unique_assisted_orders),'conversion':round(len({o['session_id'] for o in orders})/len(sess)*100,1)}
        sess_out=[{'id':s['id'][:8].upper(),'demo':bool(s['is_demo']),'converted':bool(s['converted']),'total':s['total'],'last_seen':s['last_seen'],'events':counts[s['id']],'reason':REASONS[last_reason[s['id']]]['label'] if s['id'] in last_reason else 'لم يُرصد تردد'} for s in sess[:16]]
        timeline=[]
        for e in ev[:30]:
            kind=e['kind']; timeline.append({'event':EVENT_NAMES.get(kind,kind),'session':e['session_id'][:8].upper(),'time':e['created_at'],'product':P_LOOKUP.get(e['product_id'],{}).get('name',''),'demo':next((bool(s['is_demo']) for s in sess if s['id']==e['session_id']),False)})
        start=datetime.now(timezone.utc).date()
        daily=[]
        for offset in range(6,-1,-1):
            day=(start-timedelta(days=offset)).isoformat()
            day_visits=len({s['id'] for s in sess if s['created_at'][:10]==day})
            day_orders=sum(1 for o in orders if o['created_at'][:10]==day)
            daily.append({'date':day,'visits':day_visits,'orders':day_orders})
        reasons_out=[{'key':key,'label':REASONS[key]['label'],'value':num} for key,num in reasons.most_common()]
    return jsonify(stats=stats,reasons=reasons_out,trend=daily,sessions=sess_out,timeline=timeline,demo_enabled=include_demo,ai_mode=status()['mode'])

@app.post('/api/demo/scenario')
def demo_scenario():
    """Workshop-only documented normal / edge / failure scenario with stored demo events."""
    d=request.get_json(silent=True) or {}
    scenario=d.get('scenario')
    scenarios={
      'normal': {'label':'عادي: مقارنة منتجين', 'events':['product_view','compare','compare'], 'expected':'comparison'},
      'edge': {'label':'حدّي: مؤشرات متعارضة', 'events':['product_view','compare','shipping_view','returns_view','price_focus','compare'], 'expected':None},
      'failure': {'label':'فشل: إشارات غير كافية', 'events':['product_view'], 'expected':None}
    }
    if scenario not in scenarios:return jsonify(error='سيناريو غير معروف'),400
    cfg=scenarios[scenario]
    sid='demo-'+uuid.uuid4().hex[:18]
    with lock, connect() as db:
        for kind in cfg['events']:
            record(db,sid,kind,'p1',{'scenario':scenario},demo=1)
        result=infer(db,sid)
        if result:
            db.execute('INSERT INTO interventions(session_id,reason,confidence,action,created_at) VALUES(?,?,?,?,?)', (sid,result['reason'],result['confidence'],'workshop:'+scenario,now()))
    if scenario=='failure':
        passed=result is None
        return jsonify(ok=True,passed=passed,scenario_label=cfg['label'],explanation='لم نخمن سبب التردد؛ لم تظهر رسالة إقناع تلقائية بسبب نقص الأدلة.',intervention=None,inference=result)
    if scenario=='edge' and result:
        # Multiple plausible intents: deliberately avoid pretending certainty.
        response=fallback('cart')
        response['headline']='تحتاج مساعدة في اختيارك؟'
        response['message']='هل يهمك أن نوضح المقارنة أم الشحن أو الاسترجاع أولًا؟'
        response['cta']='راجع السلة'
        response['mode']='rules'
        explanation='تم التعامل مع إشارات متعارضة برسالة محايدة؛ السبب المرجح ليس يقينًا.'
    else:
        response=generate(result['reason'],P_LOOKUP['p1'],P_LOOKUP['p2'],result['signals']) if result else fallback('cart',error=True)
        explanation='رُصدت مقارنة متكررة، وأُنتجت رسالة مرتبطة بالمنتجين.'
    info={'reason':result['reason'] if result else 'cart','label':result['label'] if result else 'غير محدد', 'title':response['headline'], 'body':response['message'], 'button':response['cta'], 'mode':response['mode']}
    return jsonify(ok=True,passed=bool(result),scenario_label=cfg['label'],explanation=explanation,inference=result,intervention=info)

@app.post('/api/demo/reset')
def demo_reset():
    with lock, connect() as db:
        demos=[r['id'] for r in db.execute('SELECT id FROM sessions WHERE is_demo=1')]
        for sid in demos:
            db.execute('DELETE FROM events WHERE session_id=?',(sid,))
            db.execute('DELETE FROM interventions WHERE session_id=?',(sid,))
            db.execute('DELETE FROM orders WHERE session_id=?',(sid,))
            db.execute('DELETE FROM sessions WHERE id=?',(sid,))
        seed_demo(db)
    return jsonify(ok=True)

def seed_demo(db):
    """Clearly marked simulated traffic for presentation; never misrepresented as real."""
    patterns=[
        (['product_view','compare','compare','assist_click','checkout_complete'],'comparison',349),
        (['product_view','shipping_view','shipping_view','assist_click','checkout_complete'],'shipping',499),
        (['product_view','returns_view','returns_view'],'trust',0),
        (['product_view','price_focus','repeat_product','assist_click'],'price',0),
        (['product_view','compare','compare'],'comparison',0),
        (['product_view','shipping_view','shipping_view'],'shipping',0),
        (['product_view','price_focus','price_focus'],'price',0),
        (['product_view','cart_open','page_exit'],'cart',0),
        (['product_view'],'',0),(['product_view','add_cart'],'',0),
        (['product_view','returns_view','returns_view','assist_click','checkout_complete'],'trust',899),
        (['product_view','compare','compare','assist_click'],'comparison',0),
    ]
    for index,(events,reason,amount) in enumerate(patterns):
        sid=f'demo-{index:03d}-misbar'
        at=(datetime.now(timezone.utc)-timedelta(days=index%5,hours=index%6,minutes=index*3)).isoformat(timespec='seconds')
        for j,kind in enumerate(events):
            stamp=(datetime.fromisoformat(at)+timedelta(minutes=j)).isoformat(timespec='seconds')
            record(db,sid,kind,PRODUCTS[index%len(PRODUCTS)]['id'],demo=1,at=stamp)
        if reason:
            first=(datetime.fromisoformat(at)+timedelta(minutes=2)).isoformat(timespec='seconds')
            db.execute('INSERT INTO interventions(session_id,reason,confidence,action,created_at,clicked) VALUES(?,?,?,?,?,?)',(sid,reason,78,REASONS[reason]['suggestion'],first,int('assist_click' in events)))
        if amount:
            db.execute('INSERT INTO orders(session_id,amount,items,created_at) VALUES(?,?,?,?)',(sid,amount,'[]',at))
            db.execute('UPDATE sessions SET converted=1,total=? WHERE id=?',(amount,sid))

init_db()
from integration import attach as attach_integration
attach_integration(app, DB)
with lock, connect() as db:
    if db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0]==0: seed_demo(db)

# Merchant portal: independent login from MISBAR operator. No access to other merchants' analytics.
# Demo-only pairing code is visible only on localhost. A real store requires platform authorization.
from functools import wraps
from urllib.error import URLError
from integration import DEMO_SITE, DEMO_URLS, db_connect as bridge_db_connect

# Never use a shared/public demo code as a proof of ownership.

def merchant_db():
    return connect()

def merchant_identity():
    uid=session.get('merchant_id')
    if not isinstance(uid,int):return None
    with merchant_db() as db:
        return db.execute('SELECT id,name,email FROM merchant_accounts WHERE id=?',(uid,)).fetchone()

def merchant_only(fn):
    @wraps(fn)
    def wrapped(*a,**k):
        if not merchant_identity():return redirect('/merchant/login')
        return fn(*a,**k)
    return wrapped

def merchant_csrf():
    if 'merchant_csrf' not in session:session['merchant_csrf']=secrets.token_urlsafe(30)
    return session['merchant_csrf']

def valid_merchant_post():
    token=request.form.get('csrf','')
    return bool(token) and secrets.compare_digest(token,session.get('merchant_csrf',''))

with merchant_db() as _mdb:
    _mdb.executescript('''
    CREATE TABLE IF NOT EXISTS merchant_accounts (id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,email TEXT NOT NULL UNIQUE,password_hash TEXT NOT NULL,created TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS merchant_sites (site_id TEXT PRIMARY KEY,
        merchant_id INTEGER NOT NULL REFERENCES merchant_accounts(id),linked TEXT NOT NULL);
    ''')

@app.get('/access')
def access_choice():
    return render_template('portal_access.html')

@app.route('/merchant/register',methods=['GET','POST'])
def merchant_register():
    if merchant_identity():return redirect('/merchant/dashboard')
    error=''
    if request.method=='POST':
        name=request.form.get('name','').strip()[:80]
        email=request.form.get('email','').strip().lower()[:140]
        password=request.form.get('password','')
        if len(name)<2 or '@' not in email or len(password)<8:
            error='اكتبي اسمًا صحيحًا وبريدًا إلكترونيًا وكلمة مرور لا تقل عن 8 أحرف.'
        else:
            try:
                with merchant_db() as db:
                    cur=db.execute('INSERT INTO merchant_accounts(name,email,password_hash,created) VALUES(?,?,?,?)',(name,email,generate_password_hash(password),now()))
                    uid=cur.lastrowid
                session.clear();session['merchant_id']=uid
                return redirect('/merchant/dashboard')
            except sqlite3.IntegrityError:
                error='هذا البريد مسجل بالفعل. استخدمي تسجيل الدخول.'
    return render_template('portal_auth.html',register=True,error=error)

@app.route('/merchant/login',methods=['GET','POST'])
def merchant_login():
    if merchant_identity():return redirect('/merchant/dashboard')
    error=''
    if request.method=='POST':
        email=request.form.get('email','').strip().lower()
        supplied=request.form.get('password','')
        with merchant_db() as db:
            account=db.execute('SELECT id,password_hash FROM merchant_accounts WHERE email=?',(email,)).fetchone()
        if account and check_password_hash(account['password_hash'],supplied):
            session.clear();session['merchant_id']=account['id']
            return redirect('/merchant/dashboard')
        error='البريد أو كلمة المرور غير صحيحة.'
    return render_template('portal_auth.html',register=False,error=error)

@app.post('/merchant/logout')
@merchant_only
def merchant_logout():
    if not valid_merchant_post():abort(403)
    session.clear();return redirect('/access')

def merchant_site():
    with merchant_db() as db:
        return db.execute('SELECT site_id FROM merchant_sites WHERE merchant_id=?',(session['merchant_id'],)).fetchone()

@app.get('/merchant/dashboard')
@merchant_only
def merchant_dashboard():
    owner=merchant_identity(); claimed=merchant_site()
    active=False;url=_demo_store_origin();stats=None
    if claimed:
        with bridge_db_connect() as db:
            row=db.execute('SELECT activated,origin FROM connected_sites WHERE site_id=?',(claimed['site_id'],)).fetchone()
            if row: active=bool(row['activated']);url=row['origin']
    return render_template('merchant_dashboard.html',user=owner,claimed=claimed,active=active,
           store_url=url,csrf=merchant_csrf(),demo=_supported_demo(),error=request.args.get('error',''),connected=request.args.get('connected')=='1')

@app.post('/merchant/claim')
@merchant_only
def merchant_claim():
    if not valid_merchant_post():abort(403)
    if not _supported_demo():return redirect('/merchant/dashboard?error=ربط ڤولت التجريبي غير مفعل في هذه البيئة')
    origin=request.form.get('store_url','').strip().rstrip('/')
    claim=request.form.get('claim_code','')
    if origin not in (DEMO_URLS | {_demo_store_origin()}):
        return redirect('/merchant/dashboard?error=رابط متجر غير مدعوم؛ استخدمي عنوان ڤولت المسجّل')
    # Reject an already claimed store BEFORE consuming its one-time code.
    with merchant_db() as db:
        prior=db.execute('SELECT merchant_id FROM merchant_sites WHERE site_id=?',(DEMO_SITE,)).fetchone()
    if prior and prior['merchant_id']!=session['merchant_id']:
        return redirect('/merchant/dashboard?error=هذا المتجر مرتبط بحساب تاجر آخر')
    if not isinstance(claim,str) or not 20<=len(claim)<=128:
        return redirect('/merchant/dashboard?error=أنشئي رمزًا مؤقتًا من لوحة مالك ڤولت أولًا')
    # Check the approved store BEFORE consuming the one-time proof.
    # A failed readiness check must never burn a valid ownership token.
    try:
        with urlopen(_public_store_ready_url(), timeout=5) as resp:
            ready=json.load(resp)
        if ready.get('site') != DEMO_SITE or ready.get('ready') is not True:
            raise ValueError('store not ready')
    except Exception:
        return redirect('/merchant/dashboard?error=متجر ڤولت غير متاح حاليًا. شغّلي خادمه وأعيدي المحاولة بنفس الرمز قبل انتهاء صلاحيته')

    # Verify a time-limited, one-use owner-issued proof over the allowlisted server endpoint.
    from urllib.request import Request
    from integration import lab_key
    payload=json.dumps({'site':DEMO_SITE,'code':claim}).encode('utf-8')
    req=Request(_demo_store_origin()+'/api/misbar/verify-ownership',data=payload,
          headers={'Content-Type':'application/json','X-Misbar-Lab-Key':lab_key()},method='POST')
    try:
        with urlopen(req,timeout=5) as upstream:
            proof=json.load(upstream)
        if proof.get('verified') is not True or proof.get('site')!=DEMO_SITE:
            raise ValueError('verification failed')
    except Exception:
        return redirect('/merchant/dashboard?error=لم يُقبل رمز الملكية؛ أنشئي رمزًا جديدًا من حساب مالك ڤولت وتأكدي أن مفتاح الاتصال متطابق في الخادمين')

    # One-step verified claim + activation. Do not mix other merchants' data.
    # The site has a unique primary key: competing merchant claims cannot override it.
    with merchant_db() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('INSERT OR IGNORE INTO merchant_sites(site_id,merchant_id,linked) VALUES(?,?,?)',
                   (DEMO_SITE,session['merchant_id'],now()))
        row=db.execute('SELECT merchant_id FROM merchant_sites WHERE site_id=?',(DEMO_SITE,)).fetchone()
        if not row or row['merchant_id'] != session['merchant_id']:
            db.rollback()
            return redirect('/merchant/dashboard?error=المتجر مرتبط بحساب تاجر آخر')
        db.execute('UPDATE connected_sites SET activated=1 WHERE site_id=?',(DEMO_SITE,))
    return redirect('/merchant/dashboard?connected=1')

@app.post('/merchant/activation')
@merchant_only
def merchant_activation():
    if not valid_merchant_post():abort(403)
    site=merchant_site()
    if not site:return redirect('/merchant/dashboard?error=يجب ربط متجرك أولًا')
    action=request.form.get('action')
    if action not in ('activate','deactivate'):abort(400)
    # Demonstration has a single allowlisted store; never fetch arbitrary user URLs.
    if action=='activate':
        try:
            with urlopen(_public_store_ready_url(),timeout=8) as resp:
                ready=json.load(resp)
            if ready.get('site')!=DEMO_SITE or ready.get('ready') is not True:raise ValueError('wrong store')
        except Exception:
            return redirect('/merchant/dashboard?error=تعذّر الوصول إلى متجر ڤولت. تأكدي أنه منشور وجاهز ثم أعيدي التفعيل')
    with bridge_db_connect() as db:
        db.execute('UPDATE connected_sites SET activated=? WHERE site_id=?',(int(action=='activate'),site['site_id']))
    return redirect('/merchant/dashboard')



# V17: Owner-initiated reset for a controlled judging rehearsal ONLY.
# Never exposed to arbitrary merchants and never enabled on public hosts by default.
@app.post('/api/internal/demo/reset-volt-link')
def reset_volt_demo_link():
    from integration import authorized_owner_server
    if not authorized_owner_server():
        return jsonify(error='unauthorized'), 403
    if not (_local_demo_login() or os.getenv('MISBAR_ENABLE_DEMO_RESET') == '1'):
        return jsonify(error='demo reset disabled on this host'), 403
    payload=request.get_json(silent=True) or {}
    if payload.get('site') != DEMO_SITE or payload.get('confirmation') != 'RESET_VOLT_DEMO_LINK':
        return jsonify(error='invalid reset request'), 400
    # Single DB transaction: remove association and disable demo bridge together.
    # Keep merchant accounts, Nova statistics, Volt orders, and behavioral history.
    with merchant_db() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('DELETE FROM merchant_sites WHERE site_id=?', (DEMO_SITE,))
        db.execute('UPDATE connected_sites SET activated=0 WHERE site_id=?', (DEMO_SITE,))
    return jsonify(ok=True, site=DEMO_SITE, activated=False, linked=False,
                   note='تمت إعادة ضبط ربط ڤولت التجريبي دون حذف الحسابات والإحصاءات')


# Additional, independently verified external stores. Volt's controlled demo stays intact.
from external_stores import bp as external_bp, init as init_external_stores, configure as configure_external_stores
configure_external_stores(connect)
init_external_stores()
app.register_blueprint(external_bp)

if __name__=='__main__':
    print(f'\nMISBAR | مركز التاجر — افتحي: http://127.0.0.1:{os.getenv("PORT","5000")}/dashboard#store-connection\n')
    app.run(debug=os.getenv('MISBAR_DEBUG')=='1',host='127.0.0.1',port=int(os.getenv('PORT','5000')))
