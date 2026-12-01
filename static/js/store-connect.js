/* In-dashboard controlled lab activation. Never claims remote installation. */
(() => { 'use strict';
 const $ = id => document.getElementById(id); if (!$('setupActivate')) return;
 const DEMO = new Set(['http://127.0.0.1:5057','http://localhost:5057']);
 function message(text, error=false){$('setupMessage').textContent=text;$('setupMessage').style.color=error?'#a83a3a':'#426277';}
 function valid() {
  const platform=$('setupPlatform').value;let origin;
  try{const url=new URL($('setupStoreUrl').value.trim());origin=url.origin;if(url.pathname!=='/'||url.search||url.hash)throw Error('unsupported path');}
  catch(e){message('أدخلي رابط المتجر صحيحًا مثل http://127.0.0.1:5057',true);return false;}
  if(platform!=='demo') {message('هذه المنصة تحتاج تفويضًا رسميًا أو تطبيقًا معتمدًا؛ لا يمكن تثبيت مِسبار بإدخال الرابط فقط.',true);return false;}
  if(!DEMO.has(origin)){message('هذا النموذج يفعّل فقط متجر الاختبار المحلي. لا يمكن تفعيل متجر خارجي من هنا.',true);return false;}
  $('setupOpenStore').href=origin;return true;
 }
 async function refresh(){try{
  const [sr,mr]=await Promise.all([fetch('/api/connect/status',{cache:'no-store'}),fetch('/api/connect/metrics',{cache:'no-store'})]);
  if(!sr.ok||!mr.ok) throw Error('server unavailable');
  const [s,m]=await Promise.all([sr.json(),mr.json()]);
  $('setupStatus').textContent=s.activated?'● مِسبار مفعّل':'○ غير مفعّل';$('setupStatus').classList.toggle('enabled',Boolean(s.activated));
  $('setupEvents').textContent=m.total;$('setupLatency').textContent=m.total ? `${m.latency_ms_max_observed} ms` : '—';
 }catch(e){$('setupStatus').textContent='تعذر قراءة الحالة';}}
 async function change(action){if(!valid())return;const t=performance.now();
  $('setupActivate').disabled=true;$('setupDeactivate').disabled=true;
  try{
    let r=await fetch('/api/connect/demo',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action})});
    const body=await r.json();if(!r.ok||!body.ok)throw Error(body.error||'لم ينجح الربط');
    message((action==='activate'?'تم تفعيل أداة مِسبار في متجر الاختبار. افتح المتجر وحدّث الصفحة لتبدأ التجربة.':'تم إيقاف الربط.')+` زمن الطلب ${Math.round(performance.now()-t)} ms، ولا يمثل وقت إعداد متجر خارجي.`);
    await refresh();
  }catch(e){message('تعذر التفعيل: '+e.message,true)}finally{$('setupActivate').disabled=false;$('setupDeactivate').disabled=false;}
 }
 $('setupActivate').addEventListener('click',()=>change('activate'));
 $('setupDeactivate').addEventListener('click',()=>change('deactivate'));
 $('setupPlatform').addEventListener('change',()=>{if($('setupPlatform').value!=='demo')message('هذه المنصة غير مدعومة بالتفعيل الفوري في النسخة الحالية؛ يلزم ربط رسمي.',true);else message('يمكنك تفعيل متجر الجوالات التجريبي.');});
 refresh();
})();
