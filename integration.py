"""Isolated two-app integration laboratory. Demo-store activation is controlled,
not an arbitrary third-party installation. No secrets shipped to the browser.
"""
import os, json, sqlite3, time, secrets, re
from urllib.parse import urlsplit
from urllib.request import urlopen, Request
from urllib.error import URLError
from pathlib import Path
from flask import abort
from urllib.parse import quote
from flask import Blueprint, request, jsonify, render_template, make_response, redirect

bp=Blueprint('integration',__name__)
DB_PATH=None
DEMO_SITE='misbar-lab-store'
DEMO_URLS={'http://127.0.0.1:5057','http://localhost:5057'} | ({os.environ['VOLT_PUBLIC_URL'].rstrip('/')} if os.getenv('VOLT_PUBLIC_URL') else set())
MAX_REQUEST_SIZE=6000
# Local test-only capability: shared between the two trusted Python servers, never shipped to a browser.
LAB_KEY_FILE=Path(__file__).resolve().parent/'.misbar_lab_key'
def lab_key():
 if os.getenv('MISBAR_LAB_KEY'):
  return os.environ['MISBAR_LAB_KEY']
 if not LAB_KEY_FILE.exists():
  try:
   with LAB_KEY_FILE.open('x',encoding='ascii') as f:f.write(secrets.token_urlsafe(40))
  except FileExistsError:pass
 return LAB_KEY_FILE.read_text(encoding='ascii').strip()
def authorized_owner_server():
 provided=request.headers.get('X-Misbar-Lab-Key','')
 return bool(provided) and secrets.compare_digest(provided,lab_key())


CATALOG={
 'nova': {'name':'هاتف Nova X5','category':'phones','price':1299,'specs':['شاشة 6.5 بوصة','ذاكرة 128GB','بطارية 5000mAh']},
 'aura': {'name':'هاتف Aura 12 Pro','category':'phones','price':2299,'specs':['شاشة OLED مقاس 6.7 بوصة','ذاكرة 256GB','كاميرا 50MP']},
 'orbit':{'name':'هاتف Orbit Air','category':'phones','price':1699,'specs':['شاشة 6.6 بوصة','ذاكرة 256GB','بطارية 4800mAh']},
 'pixel':{'name':'هاتف Pixelia S','category':'phones','price':1899,'specs':['شاشة AMOLED','ذاكرة 128GB','كاميرا 64MP']},
}
POLICIES={'shipping':'في متجر الاختبار: توصيل افتراضي خلال 2–5 أيام عمل، وشحن مجاني للطلبات التي تتجاوز 2500 ريال.',
          'returns':'في متجر الاختبار: طلب استرجاع افتراضي خلال 14 يومًا وفق شروط الصفحة. لا توجد معاملات حقيقية.'}


def attach(app, db_path):
 lab_key()
 global DB_PATH
 DB_PATH=db_path
 with sqlite3.connect(DB_PATH) as db:
  db.executescript('''
   CREATE TABLE IF NOT EXISTS connected_sites (site_id TEXT PRIMARY KEY, origin TEXT NOT NULL, activated INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL);
   CREATE TABLE IF NOT EXISTS bridge_events (id INTEGER PRIMARY KEY AUTOINCREMENT,site_id TEXT NOT NULL, session_id TEXT NOT NULL,kind TEXT NOT NULL,reason TEXT NOT NULL,product_ids TEXT NOT NULL,latency_ms REAL NOT NULL,created REAL NOT NULL);
   CREATE INDEX IF NOT EXISTS idx_bridge_event_site ON bridge_events(site_id,created);
   CREATE TABLE IF NOT EXISTS bridge_timings (id INTEGER PRIMARY KEY AUTOINCREMENT,site_id TEXT NOT NULL,session_id TEXT NOT NULL,elapsed_ms REAL NOT NULL,created REAL NOT NULL);
   CREATE INDEX IF NOT EXISTS idx_bridge_timing_site ON bridge_timings(site_id,created);
   CREATE TABLE IF NOT EXISTS bridge_activity (id INTEGER PRIMARY KEY AUTOINCREMENT,site_id TEXT NOT NULL,session_id TEXT NOT NULL,kind TEXT NOT NULL,product_id TEXT,created REAL NOT NULL);
   CREATE INDEX IF NOT EXISTS idx_bridge_activity_site ON bridge_activity(site_id,created);
  ''')
  db.execute('INSERT OR IGNORE INTO connected_sites(site_id,origin,activated,created) VALUES(?,?,?,?)', (DEMO_SITE,os.getenv('VOLT_PUBLIC_URL','http://127.0.0.1:5057').rstrip('/'),0,time.time()))
 app.register_blueprint(bp)


def db_connect():
 conn=sqlite3.connect(DB_PATH,timeout=5)
 conn.row_factory=sqlite3.Row
 return conn


def site_record(site_id):
 if site_id!=DEMO_SITE:return None
 with db_connect() as db:
  return db.execute('SELECT * FROM connected_sites WHERE site_id=?',(site_id,)).fetchone()


def is_local_origin(origin):
 return bool(origin) and origin in DEMO_URLS

@bp.after_request
def allow_demo_origin(response):
 origin=request.headers.get('Origin','')
 if is_local_origin(origin) and request.path.startswith('/api/bridge/'):
  response.headers['Access-Control-Allow-Origin']=origin
  response.headers['Access-Control-Allow-Methods']='GET, POST, OPTIONS'
  response.headers['Access-Control-Allow-Headers']='Content-Type'
  response.headers['Vary']='Origin'
 response.headers['Cache-Control']='no-store'
 return response

@bp.route('/api/bridge/<path:extra>',methods=['OPTIONS'])
def preflight(extra):return ('',204)

@bp.get('/connect')
def connect_page():return redirect('/dashboard#store-connection',code=302)

@bp.get('/api/connect/status')
def activation_status():
 row=site_record(DEMO_SITE)
 return jsonify(ok=True,kind='controlled_demo',note='لا تتضمن حالة متاجر العملاء؛ حالة ڤولت خاصة بمالكها')

@bp.post('/api/connect/demo')
def legacy_activation():
 return jsonify(error='التفعيل يتم حصريًا من حساب مالك المتجر، وليس لوحة مِسبار'),403

@bp.post('/api/connect/owner')
def owner_activation():
 if not authorized_owner_server():return jsonify(error='forbidden'),403
 if request.content_length and request.content_length>MAX_REQUEST_SIZE:return jsonify(error='large request'),413
 data=request.get_json(silent=True) or {}
 if data.get('site')!=DEMO_SITE:return jsonify(error='unknown store'),404
 action=data.get('action')
 if action not in ('activate','deactivate'):return jsonify(error='invalid action'),400
 if action=='activate':
  # Probe only trusted local demo store; we DO NOT fetch arbitrary URLs.
  try:
   with urlopen(os.getenv('VOLT_PUBLIC_URL','http://127.0.0.1:5057').rstrip('/')+'/misbar-ready',timeout=8) as upstream:probe=json.load(upstream)
   if probe.get('site')!=DEMO_SITE or probe.get('ready') is not True:
    return jsonify(error='لم ينجح التحقق من جاهزية متجر ڤولت'),409
  except Exception:
   return jsonify(error='متجر ڤولت غير متاح على 5057'),409
 with db_connect() as db:
  db.execute('UPDATE connected_sites SET activated=? WHERE site_id=?',(int(action=='activate'),DEMO_SITE))
 return jsonify(ok=True,activated=action=='activate',site=DEMO_SITE,scope='authorized_demo_owner_only')

@bp.get('/api/connect/owner-status')
def owner_only_status():
 if not authorized_owner_server():return jsonify(error='forbidden'),403
 row=site_record(DEMO_SITE)
 return jsonify(ok=True,activated=bool(row['activated']),site=DEMO_SITE,kind='controlled_demo')

@bp.get('/api/bridge/status')
def bridge_status():
 if not is_local_origin(request.headers.get('Origin','')):
  return jsonify(error='origin not allowed'),403
 row=site_record(request.args.get('site',''))
 if row is None:return jsonify(error='unknown site'),404
 return jsonify(ok=True,active=bool(row['activated']),site=row['site_id'])

MESSAGES={
 'comparison': ('لاحظت أنك تستكشف هاتفين ✨','جهزت لك مقارنة مباشرة بالمواصفات والأسعار المسجلة لكليهما، حتى تختار الأنسب لاحتياجك بدون استعجال.','افتح المقارنة المفصلة'),
 'price': ('تراجع سعر هذا الهاتف؟','إذا تحب، أساعدك تفهم المواصفات التي تحصل عليها مقابل السعر، ونشوف خيارات قريبة بهدوء.','مراجعة المواصفات'),
 'shipping': ('عندك سؤال عن الشحن؟', POLICIES['shipping'],'سياسة الشحن'),
 'returns': ('تحب تتأكد من الاسترجاع؟',POLICIES['returns'],'سياسة الاسترجاع'),
 'product': ('تبحث عن تفاصيل أكثر؟','أقدر أوضح لك المواصفات أو نقارن هذا الجوال بخيار آخر؛ اختر ما يناسب استخدامك.','استعراض المواصفات'),
 'cart': ('تراجع مشترياتك؟','راجع المنتجات والتكلفة الإجمالية قبل إتمام الطلب التجريبي.','عرض السلة'),
 'repeat':('رجعت لهذا الجوال مرة ثانية؟','هل تريد مراجعة مميزاته أو مقارنته بجوال آخر لتختار ما يناسبك؟','عرض التفاصيل'),
 'price_repeat':('تراجع سعر هذا الهاتف مرة أخرى؟','أقدر أوضح لك ما تحصل عليه مقابل السعر، أو أعرض خيارًا آخر من نفس الفئة للمقارنة.','راجع المواصفات'),
 'specs':('تراجع تفاصيل الهاتف؟','مهم تعرف الفرق بين الشاشة والبطارية والكاميرا والذاكرة قبل الاختيار. يمكنني مساعدتك في فهمها.','استعراض الهواتف'),
 'manual':('كيف أقدر أساعدك؟','يمكنني توضيح السعر والمواصفات أو الشحن والاسترجاع ومقارنة الهواتف، حسب ما تحتاج.','استعراض الهواتف')
}
EVENT_REASONS={'price_dwell':'price','product_engaged':'product','compare_products':'comparison','shipping_return':'shipping','returns_return':'returns','cart_review':'cart','shipping_open':'shipping','returns_open':'returns','shipping_dwell':'shipping','returns_dwell':'returns','repeat_product':'repeat','manual_help':'manual','price_revisit':'price_repeat','shipping_read':'shipping','returns_read':'returns','specs_review':'specs'}
_seen={}


# Aggregate, pseudonymous behavior events for the owner dashboard.
# Only an allowlist of event categories/product IDs is accepted. No PII or field content.
ACTIVITY_KINDS={'product_view','product_engaged','price_dwell','shipping_open','returns_open','shipping_dwell','returns_dwell','shipping_return','returns_return','compare_products','repeat_product','cart_add','cart_review','checkout_demo','assist_shown','assist_click','dismiss','price_revisit','shipping_read','returns_read','specs_review'}

@bp.post('/api/bridge/activity')
def bridge_activity():
 origin=request.headers.get('Origin','')
 if not is_local_origin(origin):return jsonify(error='origin not allowed'),403
 if request.content_length and request.content_length>MAX_REQUEST_SIZE:return jsonify(error='large request'),413
 data=request.get_json(silent=True) or {}
 if data.get('site')!=DEMO_SITE or not site_record(DEMO_SITE)['activated']:return jsonify(error='site not active'),403
 sid=data.get('session');kind=data.get('kind');pid=data.get('product')
 if not isinstance(sid,str) or not re.fullmatch('[a-zA-Z0-9_-]{10,55}',sid):return jsonify(error='invalid session'),400
 if kind not in ACTIVITY_KINDS:return jsonify(error='invalid activity'),400
 if pid is not None and pid not in CATALOG:return jsonify(error='invalid product'),400
 with db_connect() as db:
  # Throttle repeated identical activity events to avoid noise from pointer movements.
  if kind not in ('assist_click','dismiss','checkout_demo'):
   old=db.execute('SELECT created FROM bridge_activity WHERE site_id=? AND session_id=? AND kind=? AND COALESCE(product_id,'')=? ORDER BY id DESC LIMIT 1',(DEMO_SITE,sid,kind,pid or '')).fetchone()
   if old and time.time()-old['created']<2:return jsonify(ok=True,duplicate=True)
  db.execute('INSERT INTO bridge_activity(site_id,session_id,kind,product_id,created) VALUES(?,?,?,?,?)',(DEMO_SITE,sid,kind,pid,time.time()))
 return jsonify(ok=True)

@bp.post('/api/bridge/event')
def bridge_event():
 origin=request.headers.get('Origin','')
 if not is_local_origin(origin):return jsonify(error='origin not allowed'),403
 if request.content_length and request.content_length>MAX_REQUEST_SIZE:return jsonify(error='large request'),413
 data=request.get_json(silent=True) or {}
 site=data.get('site');session=data.get('session');kind=data.get('kind')
 if site!=DEMO_SITE or not site_record(site)['activated']:return jsonify(error='site not activated'),403
 if not isinstance(session,str) or not re.fullmatch('[a-zA-Z0-9_-]{10,55}',session):return jsonify(error='invalid session'),400
 if kind not in EVENT_REASONS:return jsonify(error='invalid kind'),400
 product_ids=data.get('products',[])
 if not isinstance(product_ids,list) or len(product_ids)>3 or any(p not in CATALOG for p in product_ids):return jsonify(error='invalid products'),400
 reason=EVENT_REASONS[kind]
 if reason=='comparison':
  if len(set(product_ids))<2 or len({CATALOG[p]['category'] for p in product_ids})!=1:return jsonify(error='not comparable'),400
 if reason in ('price','price_repeat') and len(product_ids)!=1:return jsonify(error='missing product'),400
 # Session-level server cooldown, stops trivial repeated popups and event inflation.
 key=(site,session,reason)
 current=time.monotonic()
 with db_connect() as db:
  previous=db.execute('SELECT created FROM bridge_events WHERE site_id=? AND session_id=? AND reason=? ORDER BY id DESC LIMIT 1',(site,session,reason)).fetchone()
  if previous and time.time()-previous['created']<25:return jsonify(ok=True,show=False,duplicate=True)
  start=time.perf_counter()
  title,body,cta=MESSAGES[reason]
  response={'ok':True,'show':True,'reason':reason,'title':title,'body':body,'cta':cta,'source':'verified_demo_catalog','product_ids':product_ids,'products':[{'name':CATALOG[p]['name'],'price':CATALOG[p]['price'],'specs':CATALOG[p]['specs']} for p in product_ids]}
  latency=(time.perf_counter()-start)*1000
  db.execute('INSERT INTO bridge_events(site_id,session_id,kind,reason,product_ids,latency_ms,created) VALUES(?,?,?,?,?,?,?)',(site,session,kind,reason,json.dumps(product_ids),latency,time.time()))
 return jsonify(response)

@bp.post('/api/bridge/ai')
def bridge_ai():
 # Optional Gemini enhancement. Instant factual response is already visible before this call.
 origin=request.headers.get('Origin','')
 if not is_local_origin(origin):return jsonify(error='origin not allowed'),403
 if request.content_length and request.content_length>MAX_REQUEST_SIZE:return jsonify(error='large request'),413
 data=request.get_json(silent=True) or {}
 session=data.get('session');reason=data.get('reason');ids=data.get('products',[])
 if data.get('site')!=DEMO_SITE or not site_record(DEMO_SITE)['activated']:return jsonify(error='site not active'),403
 if not isinstance(session,str) or not re.fullmatch('[a-zA-Z0-9_-]{10,55}',session):return jsonify(error='invalid session'),400
 if reason not in MESSAGES or not isinstance(ids,list) or len(ids)>3 or any(p not in CATALOG for p in ids):return jsonify(error='invalid context'),400
 with db_connect() as db:
  if not db.execute('SELECT 1 FROM bridge_events WHERE site_id=? AND session_id=? AND reason=? ORDER BY id DESC LIMIT 1',(DEMO_SITE,session,reason)).fetchone():return jsonify(error='no matching event'),400
 key=os.getenv('GEMINI_API_KEY','').strip()
 if not key:return jsonify(ok=True,mode='rules',enhanced=False)
 model=os.getenv('GEMINI_MODEL','gemini-2.5-flash').strip()
 if not re.fullmatch(r'[a-zA-Z0-9._-]{3,70}',model):return jsonify(ok=True,mode='rules',enhanced=False)
 specs=[{'name':CATALOG[p]['name'],'specs':CATALOG[p]['specs']} for p in ids]
 prompt=('أنت مساعد قرار شراء اختياري. اكتب جملة عربية واحدة ودودة قصيرة (بين 25 و120 حرفاً) '
         'تسأل المتسوق إن كان يريد توضيحاً مناسباً لسياق اهتمامه. '
         'لا تجزم أنه متردد، لا تضغط عليه، لا تذكر أي أرقام أو مزاعم أو خصومات أو ضمانات، '
         'لا تختلق مواصفات ولا وعوداً ولا تستخدم أسلوب الإلحاح. '
         'أخرج الجملة فقط بلا شرح أو تنسيق. '
         'السبب المحتمل: '+reason+'؛ بيانات المنتجات الموثقة: '+json.dumps(specs,ensure_ascii=False))
 try:
  url='https://generativelanguage.googleapis.com/v1beta/models/'+quote(model)+':generateContent?key='+quote(key)
  payload={'contents':[{'parts':[{'text':prompt}]}],'generationConfig':{'temperature':0.3,'maxOutputTokens':100}}
  req=Request(url,data=json.dumps(payload).encode('utf-8'),headers={'Content-Type':'application/json'},method='POST')
  with urlopen(req,timeout=2.1) as res:result=json.load(res)
  message=result['candidates'][0]['content']['parts'][0]['text'].strip().strip('"')
  disallowed=('خصم','تخفيض','مجاني','ضمان','أضمن','مضمون','أكيد','اشترِ الآن','فرصة أخيرة','عرض محدود')
  if not 20<=len(message)<=170 or any(ch.isdigit() for ch in message) or any(w in message for w in disallowed):
   return jsonify(ok=True,mode='rules',enhanced=False)
  return jsonify(ok=True,mode='gemini',enhanced=True,message=message)
 except Exception:
  return jsonify(ok=True,mode='rules',enhanced=False)

@bp.post('/api/bridge/timing')
def browser_timing():
 origin=request.headers.get('Origin','')
 if not is_local_origin(origin):return jsonify(error='origin not allowed'),403
 data=request.get_json(silent=True) or {}
 if data.get('site')!=DEMO_SITE or not site_record(DEMO_SITE)['activated']:return jsonify(error='site not active'),403
 sid=data.get('session');elapsed=data.get('elapsed_ms')
 if not isinstance(sid,str) or not re.fullmatch('[a-zA-Z0-9_-]{10,55}',sid):return jsonify(error='invalid session'),400
 if not isinstance(elapsed,(int,float)) or isinstance(elapsed,bool) or not 0<=elapsed<=60000:return jsonify(error='invalid timing'),400
 with db_connect() as db:
  if not db.execute('SELECT 1 FROM bridge_events WHERE site_id=? AND session_id=?',(DEMO_SITE,sid)).fetchone():return jsonify(error='no event'),400
  db.execute('INSERT INTO bridge_timings(site_id,session_id,elapsed_ms,created) VALUES(?,?,?,?)',(DEMO_SITE,sid,float(elapsed),time.time()))
 return jsonify(ok=True)

@bp.get('/api/connect/metrics')
def connect_metrics():
 if not authorized_owner_server():return jsonify(error='forbidden'),403
 with db_connect() as db:
  rows=db.execute('SELECT reason,latency_ms,created FROM bridge_events WHERE site_id=? ORDER BY id DESC LIMIT 300',(DEMO_SITE,)).fetchall()
  count=db.execute('SELECT COUNT(*) FROM bridge_events WHERE site_id=?',(DEMO_SITE,)).fetchone()[0]
  times=sorted(float(r[0]) for r in db.execute('SELECT elapsed_ms FROM bridge_timings WHERE site_id=? ORDER BY id DESC LIMIT 300',(DEMO_SITE,)).fetchall())
  p95=round(times[max(0,int((len(times)-1)*.95))],1) if times else None
  active=bool(db.execute('SELECT activated FROM connected_sites WHERE site_id=?',(DEMO_SITE,)).fetchone()[0])
  activity=db.execute('SELECT kind,product_id,created FROM bridge_activity WHERE site_id=? ORDER BY id DESC LIMIT 400',(DEMO_SITE,)).fetchall()
  activity_total=db.execute('SELECT COUNT(*) FROM bridge_activity WHERE site_id=?',(DEMO_SITE,)).fetchone()[0]
  unique_sessions=db.execute('SELECT COUNT(DISTINCT session_id) FROM bridge_activity WHERE site_id=?',(DEMO_SITE,)).fetchone()[0]
  activity_by_kind={k:sum(x['kind']==k for x in activity) for k in ACTIVITY_KINDS}
 return jsonify(ok=True,activity_total=activity_total,unique_sessions=unique_sessions,activity_by_kind=activity_by_kind,activity_recent=[{'kind':r['kind'],'product':r['product_id'],'created':r['created']} for r in activity[:12]],total=count,active=active,by_reason={k:sum(x['reason']==k for x in rows) for k in MESSAGES},recent=[{'reason':r['reason'],'created':r['created']} for r in rows[:8]],browser_p95_ms=p95,browser_samples=len(times),latency_ms_max_observed=round(max((r['latency_ms'] for r in rows),default=0),2),scope='server decision only, not total end-to-end latency',source='real demo store events only')
