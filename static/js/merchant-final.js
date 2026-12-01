/* MISBAR FINAL merchant onboarding — no simulated status or dummy activation. */
(()=>{'use strict';
const $=id=>document.getElementById(id);if(!$('setupActivate'))return;
const LAB_ORIGINS=new Set(['http://127.0.0.1:5057','http://localhost:5057']);
const reasons={comparison:'مقارنة بين الجوالات',price:'اهتمام بالسعر',shipping:'مراجعة الشحن',returns:'مراجعة الاسترجاع',product:'استكشاف المنتج',cart:'مراجعة السلة'};
const setMessage=(s,error=false)=>{$('setupMessage').textContent=s;$('setupMessage').classList.toggle('error',error)};
function checkInput(){let u;try{u=new URL($('setupStoreUrl').value.trim());}catch{return setMessage('الرابط غير صالح. مثال: http://127.0.0.1:5057',true),false;}
 const platform=$('setupPlatform').value;
 if(platform!=='demo'){setMessage(platform==='custom'?'المواقع المملوكة تحتاج إضافة كود مِسبار والتحقق من الملكية أولاً؛ لم يُنفّذ تثبيت تلقائي لهذا النوع.':'هذه المنصة تتطلب تطبيق شريك رسمي وتفويض صاحب المتجر. لا يكفي الرابط وحده.',true);return false;}
 if(!LAB_ORIGINS.has(u.origin)||u.pathname!=='/'||u.search||u.hash){setMessage('للربط الفوري أدخلي رابط متجر الجوالات المحلي: http://127.0.0.1:5057',true);return false;}
 $('setupOpenStore').href=u.origin;return true;
}
async function json(url,opts){const res=await fetch(url,{cache:'no-store',...opts});const body=await res.json().catch(()=>({}));if(!res.ok)throw Error(body.error||'تعذر الاتصال بالخادم');return body;}
async function refresh(){try{
 const [s,m]=await Promise.all([json('/api/connect/status'),json('/api/connect/metrics')]);
 $('setupStatus').textContent=s.activated?'● مِسبار مفعّل':'○ بانتظار التفعيل';$('setupStatus').classList.toggle('is-on',!!s.activated);
 $('setupConnectionState').textContent=s.activated?'اتصال نشط · متجر التجربة':'غير متصل · المتجر التجريبي';
 $('setupCheckAPI').textContent='✓ خدمة مِسبار متصلة';$('setupAiStatus').textContent=s.ai_configured?'✓ مفتاح Gemini مهيأ (التوفر يتحقق عند الطلب)':'○ Gemini غير مهيأ — تعمل قواعد المساعدة الآمنة';
 $('setupCheckSite').textContent=s.activated?'✓ المتجر مرتبط بمِسبار':'○ لم يبدأ الربط بعد';
 $('setupCheckWidget').textContent=m.total?'✓ تم استقبال أحداث من المتجر':'○ بانتظار أول حدث مؤهل';
 $('setupEvents').textContent=m.total??0;$('setupCompare').textContent=m.by_reason?.comparison??0;$('setupShipping').textContent=m.by_reason?.shipping??0;
 $('setupLatency').textContent=m.browser_samples?String(m.browser_p95_ms)+' ms':'—';
 const recent=$('setupRecent');recent.replaceChildren();if(!m.recent?.length){recent.className='mc-empty';recent.textContent='لم تُسجّل إشارات من المتجر بعد. افتحي المتجر وجرّبي المقارنة أو السعر أو الشحن.';}
 else{recent.className='';for(const event of m.recent){const row=document.createElement('div');row.className='mc-recent-row';const name=document.createElement('strong');name.textContent=reasons[event.reason]||event.reason;const date=document.createElement('small');date.textContent=new Date(event.created*1000).toLocaleString('ar-SA');row.append(name,date);recent.append(row);}}
 }catch(e){$('setupStatus').textContent='تعذر الاتصال بمِسبار';$('setupCheckAPI').textContent='× الخدمة غير متاحة';}}
async function change(action){if(!checkInput())return;
 $('setupActivate').disabled=true;$('setupDeactivate').disabled=true;setMessage('جارٍ التحقق من الربط ...');
 try{const s=await json('/api/connect/demo',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action})});
 setMessage(action==='activate'?'✓ تم تفعيل أداة مِسبار في متجر الجوالات بنجاح. افتحي المتجر وحدّثي الصفحة ثم تفاعلي مع المنتجات.':'✓ تم إيقاف الربط. حدّثي المتجر للتأكد أن المساعدة لم تعد تظهر.');await refresh();
 }catch(e){setMessage('فشل الإجراء: '+e.message,true)}finally{$('setupActivate').disabled=false;$('setupDeactivate').disabled=false;}}
 $('setupActivate').onclick=()=>change('activate');$('setupDeactivate').onclick=()=>change('deactivate');$('setupRefresh').onclick=refresh;
 $('setupPlatform').onchange=()=>{if($('setupPlatform').value!=='demo')setMessage('هذه المنصة تحتاج صلاحيات تثبيت إضافية. التجربة الفورية متوفرة لمتجر ڤولت موبايل فقط.',true);else setMessage('جاهز لتجربة الربط المباشر بمتجر الجوالات المستقل.');};
 refresh();setInterval(()=>{if(!document.hidden)refresh()},10000);
})();
