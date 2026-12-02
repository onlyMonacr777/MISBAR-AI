"""Multi-tenant, consent-based installation for external merchant-owned domains.

Security invariants: email OTP and DNS TXT required; no arbitrary URL fetches;
unique origin; scripts report only anonymous allowlisted signals; no payment/form data.
"""
import os, re, json, secrets, sqlite3, hashlib, hmac, smtplib, ssl, time, uuid, ipaddress
from datetime import datetime, timezone
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from email.message import EmailMessage
from functools import wraps
import dns.resolver
from flask import Blueprint, request, session, redirect, render_template, jsonify, Response, abort

bp=Blueprint('external',__name__)
EVENTS={'product_view','repeat_product','price_dwell','price_revisit','specs_review','shipping_open','shipping_dwell','returns_open','returns_dwell','compare_products','cart_review','cart_add','assist_shown','assist_click','dismiss','manual_help'}
SIGNALS={'price_dwell':'price','price_revisit':'price','repeat_product':'repeat','specs_review':'product','shipping_open':'shipping','shipping_dwell':'shipping','returns_open':'returns','returns_dwell':'returns','compare_products':'comparison','cart_review':'cart','manual_help':'manual'}
LABELS={
'price':('تراجع السعر؟','أقدر أوضح لك مواصفات المنتج المعروضة ومساعدتك في مقارنة البدائل، من دون أي ضغط.'),
'repeat':('رجعت لهذا المنتج؟','إذا رغبت، نستعرض تفاصيل المنتج أو نقارنه بخيار آخر من المتجر.'),
'product':('تحتاج تفاصيل أكثر؟','خلّنا نستعرض المعلومات المتوفرة عن هذا المنتج قبل اتخاذ القرار.'),
'shipping':('تريد معرفة الشحن؟','راجع معلومات الشحن المنشورة في المتجر؛ تختلف المدة والتكلفة باختلاف الطلب.'),
'returns':('عندك سؤال عن الاسترجاع؟','راجع شروط الاسترجاع الموجودة في المتجر قبل إتمام الشراء.'),
'comparison':('محتار بين منتجين؟','نقدر نقارن المعلومات والأسعار الظاهرة للمنتجين لتحديد الفروق الفعلية.'),
'cart':('قبل إتمام الطلب','راجع المنتجات والتكاليف وسياسة الشحن في سلة الشراء.'),
'manual':('كيف يمكنني مساعدتك؟','أستطيع مساعدتك في مراجعة معلومات المنتجات وأسعارها أو الشحن والاسترجاع.')}

_db_connect = None
def configure(db_connect):
 global _db_connect
 _db_connect = db_connect

def _db():
 if _db_connect is None: raise RuntimeError('external_stores.configure must run before database access')
 return _db_connect()

def init():
 with _db() as db:
  db.executescript('''
  CREATE TABLE IF NOT EXISTS external_email_proofs (merchant_id INTEGER PRIMARY KEY,hash TEXT NOT NULL,salt TEXT NOT NULL,expires INTEGER NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,verified_until INTEGER NOT NULL DEFAULT 0,last_sent INTEGER NOT NULL DEFAULT 0);
  CREATE TABLE IF NOT EXISTS external_sites (id TEXT PRIMARY KEY,merchant_id INTEGER NOT NULL,origin TEXT NOT NULL UNIQUE,domain TEXT NOT NULL UNIQUE,challenge TEXT NOT NULL,dns_verified INTEGER NOT NULL DEFAULT 0,installed INTEGER NOT NULL DEFAULT 0,active INTEGER NOT NULL DEFAULT 0,created INTEGER NOT NULL,last_ping INTEGER NOT NULL DEFAULT 0);
  CREATE INDEX IF NOT EXISTS ext_owner ON external_sites(merchant_id);
  CREATE TABLE IF NOT EXISTS external_events (id INTEGER PRIMARY KEY AUTOINCREMENT,site_id TEXT NOT NULL,session_id TEXT NOT NULL,kind TEXT NOT NULL,reason TEXT NOT NULL,product_id TEXT,created INTEGER NOT NULL);
  CREATE INDEX IF NOT EXISTS ext_events_site ON external_events(site_id,created);
  ''')

def _uid():
 v=session.get('merchant_id')
 return v if isinstance(v,int) else None

def _csrf():
 from app import merchant_csrf
 return merchant_csrf()

def _check():
 from app import valid_merchant_post
 if not _uid(): abort(401)
 if not valid_merchant_post():abort(403)

def _canonical(value):
 try:
  u=urlsplit(value.strip())
  if u.scheme!='https' or not u.hostname or u.username or u.password or u.query or u.fragment or u.path not in ('','/') or u.port not in (None,443):return None
  host=u.hostname.encode('idna').decode('ascii').lower().strip('.')
  if len(host)>253 or '.' not in host or not re.fullmatch(r'[a-z0-9.-]+',host):return None
  if any(not p or len(p)>63 or p.startswith('-') or p.endswith('-') for p in host.split('.')):return None
  if host.endswith(('.localhost','.local','.internal','.test','.example','.invalid','.onion')) or host in ('localhost','127.0.0.1'):return None
  try:
   ipaddress.ip_address(host)
   return None
  except ValueError:pass
  # Managed domains that merchant cannot prove via DNS TXT can be supported later via platform OAuth.
  return ('https://'+host,host)
 except (ValueError,UnicodeError):return None

def _digest(code,salt):return hashlib.sha256((salt+':'+code).encode()).hexdigest()

def _mail_configured():
 # HTTPS API works from Render Free; SMTP remains an optional local/paid-plan fallback.
 if os.getenv('MISBAR_RESEND_API_KEY', '').strip() and os.getenv('MISBAR_RESEND_FROM', '').strip():
  return True
 return bool(os.getenv('MISBAR_SMTP_HOST', '').strip() and os.getenv('MISBAR_SMTP_FROM', '').strip())


def _send_via_resend(email, code):
 key=os.getenv('MISBAR_RESEND_API_KEY', '').strip()
 sender=os.getenv('MISBAR_RESEND_FROM', '').strip()
 if not key or not sender:
  return False
 payload={'from':sender,'to':[email], 'subject':'MISBAR | رمز تأكيد بريد التاجر',
          'text':'رمز تأكيد حساب التاجر في مِسبار: '+code+'\nالصلاحية: 10 دقائق. لا تشارك الرمز.'}
 data=json.dumps(payload,ensure_ascii=False).encode('utf-8')
 req=Request('https://api.resend.com/emails',data=data,
             headers={'Authorization':'Bearer '+key,'Content-Type':'application/json',
                      'User-Agent':'misbar-merchant-verification/1.0'},method='POST')
 try:
  with urlopen(req,timeout=10) as response:
   if response.status not in (200,201):return False
   result=json.loads(response.read(16384).decode('utf-8'))
   return isinstance(result,dict) and isinstance(result.get('id'),str) and bool(result['id'])
 except (URLError,HTTPError,TimeoutError,ValueError,OSError):
  return False

def _send_otp(email,code):
 if os.getenv('MISBAR_RESEND_API_KEY','').strip():
  return _send_via_resend(email,code)
 host=os.getenv('MISBAR_SMTP_HOST','').strip(); user=os.getenv('MISBAR_SMTP_USER','').strip(); password=os.getenv('MISBAR_SMTP_PASSWORD','')
 sender=os.getenv('MISBAR_SMTP_FROM','').strip(); port=int(os.getenv('MISBAR_SMTP_PORT','465'))
 if not host or not sender:return False
 msg=EmailMessage();msg['Subject']='MISBAR | رمز تأكيد بريد التاجر';msg['From']=sender;msg['To']=email
 msg.set_content('رمز تأكيد حساب التاجر في مِسبار: '+code+'\nالصلاحية: 10 دقائق. لا تشارك الرمز.')
 try:
  if port==465:
   with smtplib.SMTP_SSL(host,port,timeout=8,context=ssl.create_default_context()) as s:
    if user:s.login(user,password)
    s.send_message(msg)
  else:
   with smtplib.SMTP(host,port,timeout=8) as s:
    s.starttls(context=ssl.create_default_context())
    if user:s.login(user,password)
    s.send_message(msg)
  return True
 except (OSError,smtplib.SMTPException):return False

def _render(error='',notice=''):
 with _db() as db:
  merchant=db.execute('SELECT email FROM merchant_accounts WHERE id=?',(_uid(),)).fetchone()
  rows=db.execute('SELECT * FROM external_sites WHERE merchant_id=? ORDER BY created DESC',(_uid(),)).fetchall()
  email_proof=db.execute('SELECT verified_until FROM external_email_proofs WHERE merchant_id=?',(_uid(),)).fetchone()
 public_api=(os.getenv('MISBAR_PUBLIC_URL','').strip().rstrip('/') or (('https://' if request.host.endswith('.onrender.com') or request.headers.get('X-Forwarded-Proto')=='https' else 'http://')+request.host))
 return render_template('external_stores.html',csrf=_csrf(),merchant=merchant,sites=rows,error=error,notice=notice,public_api=public_api,
                        email_verified=bool(email_proof and email_proof['verified_until']>int(time.time())),smtp_configured=_mail_configured())

@bp.get('/merchant/external')
def portal():
 if not _uid():return redirect('/merchant/login')
 return _render(notice=request.args.get('notice',''))

@bp.post('/merchant/external/email/start')
def otp_start():
 _check(); now=int(time.time())
 with _db() as db:
  owner=db.execute('SELECT email FROM merchant_accounts WHERE id=?',(_uid(),)).fetchone()
  prev=db.execute('SELECT last_sent FROM external_email_proofs WHERE merchant_id=?',(_uid(),)).fetchone()
  if prev and now-prev['last_sent']<90:return _render(error='انتظري 90 ثانية قبل طلب رمز جديد.')
  if not owner:return _render(error='حساب التاجر غير موجود.')
  code=f'{secrets.randbelow(1000000):06d}'
  if not _send_otp(owner['email'],code):return _render(error='تعذر إرسال البريد. تحققي من إعدادات خدمة البريد (Resend أو SMTP) وصلاحية عنوان المرسل.')
  salt=secrets.token_hex(16)
  db.execute('INSERT INTO external_email_proofs(merchant_id,hash,salt,expires,attempts,verified_until,last_sent) VALUES(?,?,?,?,0,0,?) ON CONFLICT(merchant_id) DO UPDATE SET hash=excluded.hash,salt=excluded.salt,expires=excluded.expires,attempts=0,verified_until=0,last_sent=excluded.last_sent',(_uid(),_digest(code,salt),salt,now+600,now))
 return _render(notice='أرسلنا رمز التحقق إلى بريد حساب التاجر. صلاحيته 10 دقائق.')

@bp.post('/merchant/external/email/confirm')
def otp_confirm():
 _check();code=request.form.get('code','').strip();now=int(time.time())
 if not re.fullmatch(r'\d{6}',code):return _render(error='الرمز يجب أن يتكوّن من 6 أرقام.')
 with _db() as db:
  db.execute('BEGIN IMMEDIATE')
  proof=db.execute('SELECT * FROM external_email_proofs WHERE merchant_id=?',(_uid(),)).fetchone()
  if not proof or proof['expires']<now or proof['attempts']>=5:return _render(error='الرمز منتهي أو المحاولات انتهت. اطلبي رمزًا جديدًا.')
  db.execute('UPDATE external_email_proofs SET attempts=attempts+1 WHERE merchant_id=?',(_uid(),))
  if not hmac.compare_digest(_digest(code,proof['salt']),proof['hash']):return _render(error='الرمز غير صحيح.')
  db.execute('UPDATE external_email_proofs SET verified_until=?,expires=0 WHERE merchant_id=?',(now+86400,_uid()))
 return _render(notice='تم التحقق من بريدك. الآن أثبتي التحكم بدومين متجرك.')

@bp.post('/merchant/external/site')
def add_site():
 _check(); parsed=_canonical(request.form.get('origin',''))
 if not parsed:return _render(error='أدخلي رابط HTTPS للدومين الأساسي فقط، مثل https://shop.example.com')
 origin,domain=parsed
 with _db() as db:
  proof=db.execute('SELECT verified_until FROM external_email_proofs WHERE merchant_id=?',(_uid(),)).fetchone()
  if not proof or proof['verified_until']<int(time.time()):return _render(error='أكدي بريد حساب التاجر أولًا.')
  try:
   db.execute('INSERT INTO external_sites(id,merchant_id,origin,domain,challenge,created) VALUES(?,?,?,?,?,?)',('ext-'+uuid.uuid4().hex,_uid(),origin,domain,'misbar-verification='+secrets.token_urlsafe(32),int(time.time())))
  except sqlite3.IntegrityError:return _render(error='هذا الدومين مسجّل مسبقًا. لا يمكن لتاجر آخر الاستيلاء عليه.')
 return _render(notice='تم إنشاء تحدّي الملكية. أضيفي سجل DNS TXT الموضح أدناه ثم تحققي منه.')

def _owned(site_id):
 with _db() as db:
  return db.execute('SELECT * FROM external_sites WHERE id=? AND merchant_id=?',(site_id,_uid())).fetchone()

@bp.post('/merchant/external/verify')
def verify_dns():
 _check(); row=_owned(request.form.get('site',''))
 if not row:return _render(error='المتجر غير موجود أو لا تملكين صلاحية عليه.')
 host='_misbar-verify.'+row['domain']
 try:
  values=[str(r).strip('"') for r in dns.resolver.resolve(host,'TXT',lifetime=6)]
 except (dns.exception.DNSException, OSError):values=[]
 if not any(hmac.compare_digest(v,row['challenge']) for v in values):return _render(error='لم نجد سجل TXT الصحيح بعد؛ تحققي من الاسم والقيمة وانتظري انتشار DNS.')
 with _db() as db:db.execute('UPDATE external_sites SET dns_verified=1 WHERE id=? AND merchant_id=?',(row['id'],_uid()))
 return _render(notice='نجح إثبات التحكم بالدومين. الآن ثبتي سكربت مِسبار في متجرك.')

@bp.post('/merchant/external/toggle')
def toggle():
 _check(); row=_owned(request.form.get('site',''))
 if not row:return _render(error='المتجر غير موجود.')
 action=request.form.get('action')
 if action not in ('activate','deactivate'):abort(400)
 if action=='activate' and (not row['dns_verified'] or not row['installed'] or int(time.time())-row['last_ping']>3600):return _render(error='يلزم إثبات الدومين واستلام إشارة تثبيت حديثة قبل التفعيل.')
 with _db() as db:db.execute('UPDATE external_sites SET active=? WHERE id=? AND merchant_id=?',(int(action=='activate'),row['id'],_uid()))
 return _render(notice='تم تحديث حالة الخدمة.')

def _cors(reply,site):
 origin=request.headers.get('Origin','')
 if site and origin==site['origin']:
  reply.headers['Access-Control-Allow-Origin']=origin
  reply.headers['Vary']='Origin'
  reply.headers['Access-Control-Allow-Methods']='GET,POST,OPTIONS'
  reply.headers['Access-Control-Allow-Headers']='Content-Type'
 reply.headers['Cache-Control']='no-store'
 return reply

def _site(site_id):
 with _db() as db:return db.execute('SELECT * FROM external_sites WHERE id=?',(site_id,)).fetchone()

def _req_site(site_id):
 site=_site(site_id)
 if not site or not site['dns_verified'] or request.headers.get('Origin','')!=site['origin']:return None
 return site

@bp.route('/api/external/<site_id>/status',methods=['GET','OPTIONS'])
def status(site_id):
 site=_req_site(site_id)
 if request.method=='OPTIONS':return _cors(Response(status=204),site)
 if not site:return jsonify(error='not_verified_or_origin_mismatch'),403
 if not site['installed']:
  with _db() as db:db.execute('UPDATE external_sites SET installed=1,last_ping=? WHERE id=?',(int(time.time()),site_id))
 return _cors(jsonify(ok=True,active=bool(site['active']),installed=True,site=site_id),site)

@bp.route('/api/external/<site_id>/event',methods=['POST','OPTIONS'])
def event(site_id):
 site=_req_site(site_id)
 if request.method=='OPTIONS':return _cors(Response(status=204),site)
 if not site or not site['active']:return jsonify(error='inactive'),403
 if request.content_length and request.content_length>2500:return jsonify(error='too_large'),413
 data=request.get_json(silent=True) or {}; kind=data.get('kind');sid=data.get('session');pid=data.get('product')
 if kind not in EVENTS or not isinstance(sid,str) or not re.fullmatch('[a-zA-Z0-9_-]{12,60}',sid):return jsonify(error='invalid_event'),400
 if pid is not None and (not isinstance(pid,str) or len(pid)>100):return jsonify(error='invalid_product'),400
 now=int(time.time()); reason=SIGNALS.get(kind,'')
 with _db() as db:
  # Basic per-session flood protection (at most 20 events in 60 seconds).
  count=db.execute('SELECT COUNT(*) FROM external_events WHERE site_id=? AND session_id=? AND created>?',(site_id,sid,now-60)).fetchone()[0]
  total=db.execute('SELECT COUNT(*) FROM external_events WHERE site_id=? AND created>?',(site_id,now-60)).fetchone()[0]
  if count>=20 or total>=600:return _cors(jsonify(ok=True,throttled=True,assist=None),site)
  db.execute('INSERT INTO external_events(site_id,session_id,kind,reason,product_id,created) VALUES(?,?,?,?,?,?)',(site_id,sid,kind,reason,pid,now))
  count_same=db.execute('SELECT COUNT(*) FROM external_events WHERE site_id=? AND session_id=? AND kind=? AND created>?',(site_id,sid,kind,now-900)).fetchone()[0]
  previous=db.execute('SELECT created FROM external_events WHERE site_id=? AND session_id=? AND kind="assist_shown" ORDER BY id DESC LIMIT 1',(site_id,sid)).fetchone()
 # Never send unsupported commercial promises; avoid repeated popup per session.
 eligible=bool(reason and (kind not in ('shipping_open','returns_open','cart_review') or count_same>=2) and (not previous or now-previous['created']>=12))
 title,body=LABELS[reason] if eligible else ('','')
 return _cors(jsonify(ok=True,assist={'reason':reason,'title':title,'body':body} if eligible else None),site)

@bp.get('/api/external/<site_id>/summary')
def summary(site_id):
 if not _uid():return jsonify(error='login_required'),401
 site=_owned(site_id)
 if not site:return jsonify(error='forbidden'),403
 with _db() as db:
  rows=db.execute('SELECT kind,COUNT(*) total FROM external_events WHERE site_id=? GROUP BY kind',(site_id,)).fetchall()
 return jsonify(ok=True,site=site_id,events={r['kind']:r['total'] for r in rows},active=bool(site['active']))
