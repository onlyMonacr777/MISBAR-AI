(()=>{const M=window.MISBAR,$=id=>document.getElementById(id);let fetching=false;
const shortDate=d=>{let x=new Date(d);return Number.isNaN(x.getTime())?'—':new Intl.DateTimeFormat('ar-SA',{month:'short',day:'numeric'}).format(x)};
const shortTime=d=>{let x=new Date(d);return Number.isNaN(x.getTime())?'—':new Intl.DateTimeFormat('ar-SA',{hour:'2-digit',minute:'2-digit'}).format(x)};
function chart(data){let el=$('activityChart');if(!data.length){el.innerHTML='<div class="empty-chart">لا توجد بيانات بعد</div>';return}let max=Math.max(1,...data.map(x=>Math.max(x.visits,x.orders)));el.innerHTML=data.map(x=>`<div class="chart-column"><div class="bar-pair"><div title="${x.visits} جلسات" class="bar bar-blue" style="height:${Math.max(0,x.visits/max*160)}px"></div><div title="${x.orders} طلبات" class="bar bar-green" style="height:${Math.max(0,x.orders/max*160)}px"></div></div><span>${shortDate(x.date)}</span></div>`).join('')}
function reasons(arr){let e=$('reasonBars');if(!arr.length){e.innerHTML='<div class="empty-chart">لم تُرصد أسباب تردد بعد. جرب المتجر أولًا.</div>';return}let max=Math.max(...arr.map(x=>x.value),1);e.innerHTML=arr.map(x=>`<div class="reason-row"><div class="reason-label"><span>${M.escape(x.label)}</span><strong>${x.value}</strong></div><div class="reason-track"><div class="reason-fill" style="width:${x.value/max*100}%"></div></div></div>`).join('')}
function sessions(arr){$('sessionsTable').innerHTML=arr.length?arr.map(s=>`<tr><td class="mono">#${M.escape(s.id)}</td><td><span class="tag ${s.demo?'tag-demo':'tag-live'}">${s.demo?'محاكاة':'تجربة مباشرة'}</span></td><td>${M.escape(s.reason)}</td><td>${s.events}</td><td><span class="tag ${s.converted?'tag-success':'tag-pending'}">${s.converted?'اكتمل ✓':'غير مكتمل'}</span></td><td>${shortTime(s.last_seen)}</td></tr>`).join(''):'<tr><td colspan="6">لا توجد جلسات بعد. افتح المتجر وجرب التفاعل معه.</td></tr>'}
function timeline(arr){$('timeline').innerHTML=arr.length?arr.slice(0,18).map(e=>`<div class="timeline-item"><span class="timeline-circle">${e.event==='إكمال طلب'?'✓':'◉'}</span><div class="timeline-description"><b>${M.escape(e.event)} ${e.demo?'<span class="tag tag-demo">محاكاة</span>':''}</b><small>الجلسة #${M.escape(e.session)} ${e.product?'• '+M.escape(e.product):''}</small></div><span class="timeline-time">${shortTime(e.time)}</span></div>`).join(''):'<div class="empty-chart">لا توجد أحداث بعد</div>'}
async function fetchData(){if(fetching)return;fetching=true;try{const res=await fetch('/api/analytics?demo='+($('demoToggle').checked?'1':'0'),{cache:'no-store'});if(!res.ok)throw Error('Network');const d=await res.json();$('metricVisitors').textContent=d.stats.visitors;$('metricHesitant').textContent=d.stats.hesitant;$('metricInterventions').textContent=d.stats.interventions;$('metricOrders').textContent=d.stats.orders;$('metricRevenue').textContent=M.money(d.stats.revenue);$('metricAssisted').textContent=d.stats.assisted_orders;$('metricConversion').textContent=d.stats.conversion+'%';$('aiStatusNotice').textContent='وضع المحرك: '+(d.ai_mode==='llm'?'النموذج اللغوي مهيأ — تُفحص نتيجة كل رسالة على حدة':'قواعد سلوكية فقط — لم يُفعّل النموذج اللغوي');$('demoNotice').style.display=$('demoToggle').checked?'':'none';chart(d.trend);reasons(d.reasons);sessions(d.sessions);timeline(d.timeline)}catch(e){M.toast('تعذر تحميل بيانات اللوحة.')}finally{fetching=false}}
$('demoToggle').addEventListener('change',fetchData);$('refreshBtn').addEventListener('click',()=>{fetchData();M.toast('تم طلب تحديث البيانات')});fetchData();setInterval(fetchData,8000);
async function fetchStores(){
 const container=$('storesList');
 try{
  const response=await fetch('/api/platform/stores',{cache:'no-store',credentials:'same-origin'});
  if(!response.ok)throw Error('status');
  const data=await response.json();
  $('storesRegistered').textContent=data.registered;
  $('storesConnected').textContent=data.connected;
  container.replaceChildren();
  if(!data.stores.length){container.textContent='لم يُسجَّل أي متجر في التكامل بعد.';return;}
  for(const site of data.stores){
   const item=document.createElement('div');item.className='platform-store-entry';
   const info=document.createElement('div');
   const title=document.createElement('b');title.textContent=site.name;
   const detail=document.createElement('small');detail.textContent=site.url;
   info.append(title,detail);
   const state=document.createElement('span');state.className='platform-store-state'+(site.active?' on':'');state.textContent=site.active?'● متصل ومفعّل':'○ غير مفعّل';
   item.append(info,state);container.append(item);
  }
 }catch(e){container.textContent='تعذر قراءة حالات المتاجر. أعيدي تحميل الصفحة.'}
}
$('refreshStoresBtn').addEventListener('click',fetchStores);
fetchStores();setInterval(fetchStores,12000);
})();
