/* MISBAR Signal Engine v19 — installed with owner permission in the controlled demo store.
   Behavior is an indication of possible information needs, NOT a diagnosis of intent.
   Only event categories/product IDs are logged, never names, passwords or form values.
*/
(()=>{'use strict';
const src=document.currentScript;
if(!src || src.dataset.misbarViewer==='owner')return;
const api=(src.dataset.misbarApi||'').replace(/\/$/,'');
const site=src.dataset.misbarSite||'';
if(!api||!site)return;
const ids=new Set(['nova','aura','orbit','pixel']);
const qs=s=>document.querySelector(s), all=s=>Array.from(document.querySelectorAll(s));
const product=id=>ids.has(id)?id:null;
function sessionId(){const key='misbar_demo_sid';try{const x=sessionStorage.getItem(key);if(x&&/^lab_[0-9a-f]{24}$/.test(x))return x;}catch(_){}
 const b=new Uint8Array(12);crypto.getRandomValues(b);const s='lab_'+Array.from(b,v=>v.toString(16).padStart(2,'0')).join('');try{sessionStorage.setItem(key,s);}catch(_){}return s;}
const sid=sessionId();
function getJSON(k,fallback){try{return JSON.parse(sessionStorage.getItem(k)||'null')||fallback}catch(_){return fallback}}
function storeJSON(k,v){try{sessionStorage.setItem(k,JSON.stringify(v))}catch(_){}}
let seen=getJSON('misbar_v4_seen',[]).filter(x=>x&&product(x.id)).slice(-12), enabled=false;
let blockedUntil=Number(sessionStorage.getItem('misbar_quiet_until')||0), rendered=new Set(), activePopup=null, widget=null, lastInteraction=Date.now();
const SEPARATION_MS=10000; // quiet gap after an automatic assistance; not a 35s blackout
const KEY_COOLDOWN_MS=120000; // suppress repeating the same reason/product context for two minutes
const shownByKey=getJSON('misbar_v5_shown',{});
function setQuiet(ms){blockedUntil=Date.now()+ms;try{sessionStorage.setItem('misbar_quiet_until',String(blockedUntil))}catch(_){}}
function afterDisplay(key){shownByKey[key]=Date.now();storeJSON('misbar_v5_shown',shownByKey);setQuiet(SEPARATION_MS)}

let productTimers=new Map(), pointerTimers=new Map(), travelTimer=null, policyTimer=null, inFlight=false;
let activeReason=null, candidate=null, activePopupShownAt=0, activePopupReason=null;
let priceLast=getJSON('misbar_v14_prices',{}), policyReadTimer=new Map(), recentDetail=getJSON('misbar_v14_detail',{});
function resetTimerFor(map,el,delay,fn){clearTimeout(map.get(el));const t=setTimeout(fn,delay);map.set(el,t)}
function guardActivity(){return enabled&&clean()&&Date.now()-lastInteraction<35000}

const clean=()=>document.visibilityState==='visible';
const coarse=()=>matchMedia('(pointer: coarse)').matches;
const currentProduct=()=>product(qs('[data-featured-product]')?.dataset.featuredProduct)||null;
function track(kind,id){if(!enabled||!clean())return;
 const payload={site,session:sid,kind,product:product(id)};
 // Events record only the type and product ID. Fire-and-forget so browsing is unaffected.
 fetch(api+'/api/bridge/activity',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),keepalive:true}).catch(()=>{});
}
function touch(){lastInteraction=Date.now()}
function remember(id, source='deliberate'){
 id=product(id);if(!id||!enabled)return;
 const now=Date.now(),last=seen.at(-1);
 // Record a deliberate product navigation only. Scrolling past a card is not intent.
 if(last?.id!==id || now-last.at>15000){seen.push({id,at:now});seen=seen.slice(-12);storeJSON('misbar_v4_seen',seen);track('product_view',id);}
 const recent=seen.filter(x=>now-x.at<10*60*1000);
 // Strong comparison pattern: returning to a phone after visiting another (A -> B -> A).
 if(recent.length>=3){const a=recent.at(-3)?.id,b=recent.at(-2)?.id,c=recent.at(-1)?.id;
  if(a&&b&&a===c&&a!==b){track('compare_products',id);queue('compare_products',[b,a]);return;}}
 // Two sufficiently deliberate phone detail visits also indicate comparing options.
 if(source==='detail'&&recent.length>=2){const prev=recent.at(-2)?.id;
  if(prev&&prev!==id){track('compare_products',id);queue('compare_products',[prev,id]);return;}}
 if(recent.filter(x=>x.id===id).length>=2&&last?.id!==id){track('repeat_product',id);queue('repeat_product',[id]);}
}
function style(el,txt){el.style.cssText=txt;return el}
function createWidget(){if(widget)return;widget=document.createElement('div');widget.id='misbar-status-v4';widget.setAttribute('dir','rtl');widget.setAttribute('aria-label','مِسبار مفعل');
 style(widget,'position:fixed;bottom:15px;left:15px;z-index:8500;font:12px Tahoma,Arial,sans-serif;color:#12685e;background:#ecfaf7;border:1px solid #afe2d7;box-shadow:0 5px 20px #102e4222;padding:9px 12px;border-radius:999px;display:flex;align-items:center;gap:7px;max-width:calc(100vw - 30px)');
 const dot=document.createElement('span');dot.textContent='✦';dot.style.color='#009e90';const msg=document.createElement('span');msg.textContent='مِسبار جاهز للمساعدة';
 const btn=document.createElement('button');btn.type='button';btn.textContent='اسأل مِسبار';style(btn,'border:0;background:transparent;color:#12685e;text-decoration:underline;cursor:pointer;font:inherit');
 btn.addEventListener('click',()=>{touch();queue('manual_help',currentProduct()?[currentProduct()]:[],true)});widget.append(dot,msg,btn);document.body.append(widget);
}
function removeWidget(){widget?.remove();widget=null;activePopup?.remove();activePopup=null;activePopupShownAt=0;activePopupReason=null}
function report(kind,extra={}){window.dispatchEvent(new CustomEvent('misbar:signal',{detail:{kind,...extra}}));}
function queue(kind,products=[],force=false){if(!enabled||!clean())return;products=products.filter(product).slice(0,3);
 const key=kind+':'+products.slice().sort().join(',');report(kind,{products});
 if(!force&&(Date.now()<blockedUntil||(Date.now()-(shownByKey[key]||0))<KEY_COOLDOWN_MS||rendered.has(key)))return;
 // Only one assistance card is ever shown. If the visitor changes context after
 // the quiet period, replace the old card instead of trapping subsequent help.
 if(activePopup && (force || (kind!==activePopupReason && Date.now()-activePopupShownAt>=SEPARATION_MS))){
  activePopup.remove();activePopup=null;activePopupShownAt=0;activePopupReason=null;
 }
 if(activePopup||inFlight)return;
 if(!force)rendered.add(key);
 inFlight=true;const start=performance.now();
 fetch(api+'/api/bridge/event',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({site,session:sid,kind,products}),signal:AbortSignal.timeout?.(3500)})
 .then(async r=>{if(!r.ok)throw Error('MISBAR event '+r.status);return r.json()})
 .then(data=>{if(!enabled||!data.show){if(!force)rendered.delete(key);return}const popup=render(data,kind);
 const elapsed=Math.round(performance.now()-start);console.info('[MISBAR] rendered',kind,elapsed+'ms');
 fetch(api+'/api/bridge/timing',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({site,session:sid,elapsed_ms:elapsed}),keepalive:true}).catch(()=>{});
 report('rendered',{kind,elapsed_ms:elapsed});if(popup){if(!force)afterDisplay(key);if(data.reason!=='comparison')enhance(data,popup)}})
 .catch(err=>{if(!force)rendered.delete(key);console.warn('[MISBAR] تعذر عرض المساعدة',err.message)})
 .finally(()=>{inFlight=false});
}
function render(data,kind){if(activePopup)return null;
 const box=document.createElement('aside');box.id='misbar-assist';box.setAttribute('role','region');box.setAttribute('aria-label','مساعدة مِسبار');box.dir='rtl';box.setAttribute('aria-live','polite');
 style(box,'position:fixed;bottom:76px;right:18px;z-index:9000;width:370px;max-width:calc(100vw - 36px);box-sizing:border-box;max-height:min(75vh,590px);overflow:auto;background:#fff;border:1px solid #c9e6e3;border-radius:20px;box-shadow:0 20px 60px #081e3850;padding:22px;font:14px/1.8 Tahoma,Arial,sans-serif;color:#18334a');
 const heading=document.createElement('div');heading.textContent='✦ مِسبار | مساعد قرار الشراء';style(heading,'font-weight:800;color:#078f85;font-size:12px');
 const title=document.createElement('h3');title.textContent=data.title||'كيف نساعدك؟';style(title,'font-size:19px;margin:12px 0 6px');
 const body=document.createElement('p');body.textContent=data.body||'';style(body,'font-size:13px;line-height:1.9;color:#4d697f;margin:0 0 14px');
 // Comparison content is generated from the canonical backend catalog, not hallucinated by Gemini.
 let comparison=null;
 if(data.reason==='comparison'&&Array.isArray(data.products)&&data.products.length>=2){
  comparison=document.createElement('div');comparison.className='misbar-spec-compare';
  style(comparison,'display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px;margin-bottom:15px');
  for(const item of data.products.slice(0,2)){
   const col=document.createElement('div');style(col,'border:1px solid #d9e7ef;border-radius:12px;padding:11px;background:#f5f9fc;min-width:0');
   const name=document.createElement('strong');name.textContent=item.name||'هاتف';style(name,'display:block;color:#17364c;font-size:12px;margin-bottom:6px');
   const price=document.createElement('b');price.textContent=Number(item.price).toLocaleString('ar-SA')+' ر.س';style(price,'display:block;color:#007e78;font-size:13px;margin-bottom:6px');
   const ul=document.createElement('ul');style(ul,'margin:0;padding:0 15px 0 0;font-size:11px;line-height:1.9;color:#425b6b');
   for(const spec of (item.specs||[]).slice(0,4)){const li=document.createElement('li');li.textContent=spec;ul.append(li)}
   col.append(name,price,ul);comparison.append(col);
  }
 }
 const buttons=document.createElement('div');style(buttons,'display:flex;gap:9px;flex-wrap:wrap');
 const yes=document.createElement('button');yes.type='button';yes.textContent=data.cta||'اعرف أكثر';style(yes,'background:#078c84;color:white;border:0;border-radius:10px;padding:11px 16px;cursor:pointer;font:700 12px Tahoma');
 const no=document.createElement('button');no.type='button';no.textContent='لا، شكرًا';style(no,'background:#edf3f7;color:#31516a;border:0;border-radius:10px;padding:11px 16px;cursor:pointer;font:700 12px Tahoma');
 const close=()=>{box.remove();activePopup=null;activePopupShownAt=0;activePopupReason=null;setQuiet(12000)};
 no.onclick=()=>{track('dismiss',currentProduct());close()};
 yes.onclick=()=>{track('assist_click',currentProduct());if(data.reason==='comparison'){document.dispatchEvent(new CustomEvent('misbar:compare',{detail:{products:data.product_ids||[]}}))}else if(data.reason==='shipping'||data.reason==='returns'){
 const section=qs('[data-policy="'+(data.reason==='shipping'?'shipping':'returns')+'"]');section?.scrollIntoView({behavior:'smooth',block:'center'});section?.click();
 }else if(data.reason==='cart'){qs('#cartTop')?.click()}else{(qs('#phones')||qs('[data-featured-product]'))?.scrollIntoView({behavior:'smooth',block:'start'});}close()};
 buttons.append(yes,no);box.append(heading,title,body);if(comparison)box.append(comparison);box.append(buttons);document.body.append(box);activePopup=box;activePopupShownAt=Date.now();activePopupReason=kind;track('assist_shown',currentProduct());return box;
}
async function enhance(data,box){try{const r=await fetch(api+'/api/bridge/ai',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({site,session:sid,reason:data.reason,products:data.product_ids||[]}),signal:AbortSignal.timeout?.(2600)});if(!r.ok)return;const j=await r.json();if(j.enhanced&&box.isConnected){const p=box.querySelector('p');if(p)p.textContent=j.message;}}catch(_){}}
function pointerDwell(el,kind,ms,id){
 let timer;el.addEventListener('pointerenter',e=>{
  if(e.pointerType==='touch'||!enabled)return;touch();clearTimeout(timer);
  timer=setTimeout(()=>{if(enabled&&clean()&&el.matches(':hover')){
    track(kind,id);queue(kind,[id].filter(Boolean));
  }},ms);
 });
 el.addEventListener('pointerleave',()=>clearTimeout(timer));
 el.addEventListener('pointercancel',()=>clearTimeout(timer));
 // A keyboard-focused field should be as accessible as a mouse hover.
 el.addEventListener('focusin',()=>{if(!enabled)return;touch();clearTimeout(timer);
  timer=setTimeout(()=>{if(enabled&&clean()&&el.contains(document.activeElement)){
   track(kind,id);queue(kind,[id].filter(Boolean));
  }},ms);});
 el.addEventListener('focusout',()=>clearTimeout(timer));
}
function monitorActivePage(){const id=currentProduct();if(!id)return;
 remember(id,'detail');
 const t=setTimeout(()=>{if(guardActivity()){track('product_engaged',id);queue('product_engaged',[id])}},12000);
 productTimers.set('featured',t);
}
function attach(){createWidget();if(document.body.dataset.misbarAttached==='yes')return;document.body.dataset.misbarAttached='yes';
 all('[data-price]').forEach(el=>{
  const id=product(el.dataset.price);
  pointerDwell(el,'price_dwell',2600,id);
  // A second deliberate look at the same price is informative without asserting budget concerns.
  if(id)el.addEventListener('pointerenter',e=>{
    if(e.pointerType==='touch'||!enabled)return;
    const now=Date.now(),old=Number(priceLast[id]||0);
    priceLast[id]=now;storeJSON('misbar_v14_prices',priceLast);
    if(old&&now-old>3000&&now-old<180000){resetTimerFor(pointerTimers,el,1300,()=>{
      if(guardActivity()&&el.matches(':hover')){track('price_revisit',id);queue('price_revisit',[id])}
    })}
  });
 });
 if(coarse()&&'IntersectionObserver'in window){const priceObserver=new IntersectionObserver(entries=>entries.forEach(e=>{const id=product(e.target.dataset.price);if(!id)return;if(e.isIntersecting&&e.intersectionRatio>.7){const started=Date.now();const timer=setTimeout(()=>{if(enabled&&clean()&&Date.now()-lastInteraction<11000&&Date.now()-started>=6500){track('price_dwell',id);queue('price_dwell',[id])}},6800);productTimers.set(e.target,timer)}else{clearTimeout(productTimers.get(e.target));productTimers.delete(e.target)}}),{threshold:[0,.7]});all('[data-price]').forEach(el=>priceObserver.observe(el));}
 // Entire shipping/returns policy card is a valid information area; not only the small link.
 all('.policy').forEach(card=>{
  const type=card.querySelector('[data-policy]')?.dataset.policy;
  if(type!=='shipping'&&type!=='returns')return;
  const kind=type==='shipping'?'shipping_dwell':'returns_dwell';
  pointerDwell(card,kind,3400,null);
 });
 // More time reading the phone details and features also signals an information need.
 // Mobile browsers have no hover. Read policy cards after deliberate on-screen engagement.
 if(coarse()&&'IntersectionObserver'in window){
  const policyObserver=new IntersectionObserver(entries=>entries.forEach(entry=>{
   const card=entry.target,kind=card.querySelector('[data-policy]')?.dataset.policy;
   if(!['shipping','returns'].includes(kind))return;
   if(entry.isIntersecting&&entry.intersectionRatio>=.65){
    resetTimerFor(policyReadTimer,card,7000,()=>{
     if(guardActivity()&&card.getBoundingClientRect().height>0){
      const eventKind=kind+'_dwell';track(eventKind);queue(eventKind);
     }
    });
   }else{clearTimeout(policyReadTimer.get(card));policyReadTimer.delete(card)}
  }),{threshold:[0,.65]});
  all('.policy').forEach(card=>policyObserver.observe(card));
 }
 all('.detail-panel').forEach(el=>{
  const id=product(el.closest('[data-product]')?.dataset.product);
  if(id)pointerDwell(el,'specs_review',3000,id);
 });
 all('.featured-specs').forEach(el=>{
  const id=currentProduct();if(id)pointerDwell(el,'specs_review',3000,id);
 });
 // The details CTA is where shoppers commonly pause; make this target discoverable too.
 all('[data-detail], .detail-btn').forEach(el=>{
  const id=product(el.dataset.detail)||currentProduct()||product(el.closest('[data-product]')?.dataset.product);
  if(id)pointerDwell(el,'specs_review',3200,id);
 });
 // Only time actively reviewing an open policy; do not infer that any visitor dislikes shipping.
 all('[data-policy]').forEach(el=>{
  const k=el.dataset.policy;if(!['shipping','returns'].includes(k))return;
  pointerDwell(el,k==='shipping'?'shipping_dwell':'returns_dwell',2300,null);
  el.addEventListener('click',()=>{touch();track(k+'_open');storeJSON('misbar_v4_policy',{kind:k,at:Date.now()});
   // Opening the policy is a useful signal on its own; show help if user remains reviewing.
   clearTimeout(policyTimer);policyTimer=setTimeout(()=>{if(guardActivity())queue(k+'_open',[])},1200);
   const content=qs('#'+(k==='shipping'?'shippingPolicy':'returnsPolicy'));
   if(content){resetTimerFor(policyReadTimer,content,5500,()=>{
     if(guardActivity()&&getComputedStyle(content).display!=='none'){
       track(k+'_read');queue(k+'_read',[]);
     }
   });}
  
  });
 });
 all('[data-product]').forEach(el=>{
  const id=product(el.dataset.product);if(!id)return;
  el.addEventListener('pointerenter',e=>{if(e.pointerType==='touch')return;touch();const t=setTimeout(()=>{track('product_engaged',id)},2200);pointerTimers.set(el,t)});
  el.addEventListener('pointerleave',()=>{clearTimeout(pointerTimers.get(el));pointerTimers.delete(el)});
  el.addEventListener('click',()=>{touch();remember(id,'detail')});
 });
 document.addEventListener('store:product-detail',e=>{touch();remember(e.detail?.product,'detail');});
 // Active engagement in a product detail view. Passive background tabs do not qualify.
 const featured=qs('[data-featured-product]');if(featured){
   const id=currentProduct();if(id){
     featured.addEventListener('pointerdown',()=>{recentDetail[id]=Date.now();storeJSON('misbar_v14_detail',recentDetail)});
     featured.addEventListener('scroll',()=>touch(),{passive:true});
     const spec=qs('.featured-specs');if(spec&&'IntersectionObserver'in window){
       const io=new IntersectionObserver(entries=>entries.forEach(e=>{
         if(e.isIntersecting&&e.intersectionRatio>.65){resetTimerFor(productTimers,spec,8500,()=>{
           if(guardActivity()){track('specs_review',id);queue('specs_review',[id])}
         })}else{clearTimeout(productTimers.get(spec));}
       }),{threshold:[0,.65]});io.observe(spec)
     }
   }
 }

 document.addEventListener('store:cart-add',e=>{touch();track('cart_add',e.detail?.product)});
 document.addEventListener('store:cart-review',e=>{touch();if(e.detail?.count>0){track('cart_review');queue('cart_review')}});
 document.addEventListener('store:checkout',()=>{track('checkout_demo');setQuiet(60*60*1000);activePopup?.remove();activePopup=null});
 document.addEventListener('scroll',()=>{touch()},{passive:true});
 document.addEventListener('pointerdown',touch,{passive:true});
 document.addEventListener('keydown',touch,{passive:true});
 const priorPolicy=getJSON('misbar_v4_policy',null);
 if(priorPolicy&&Date.now()-priorPolicy.at<5*60*1000&&currentProduct()){
   track(priorPolicy.kind+'_return');queue(priorPolicy.kind+'_return',[]);storeJSON('misbar_v4_policy',null);
 }
 monitorActivePage();
 if(coarse()&&'IntersectionObserver'in window){const obs=new IntersectionObserver(entries=>entries.forEach(entry=>{
  const id=product(entry.target.dataset.product);if(!id)return;
  if(entry.isIntersecting&&entry.intersectionRatio>=.6){const t=setTimeout(()=>{if(clean()&&enabled){track('product_engaged',id);queue('product_engaged',[id])}},17000);productTimers.set(entry.target,t)}
  else{clearTimeout(productTimers.get(entry.target));productTimers.delete(entry.target)}
 }),{threshold:[0,.6]});all('[data-product]').forEach(el=>obs.observe(el));}
 document.addEventListener('visibilitychange',()=>{if(document.hidden){clearTimeout(policyTimer);for(const t of pointerTimers.values())clearTimeout(t);for(const t of productTimers.values())clearTimeout(t);for(const t of policyReadTimer.values())clearTimeout(t);pointerTimers.clear();productTimers.clear();policyReadTimer.clear()}});
}
async function status(){try{const r=await fetch(api+'/api/bridge/status?site='+encodeURIComponent(site),{cache:'no-store',signal:AbortSignal.timeout?.(2500)});if(!r.ok)throw Error('status '+r.status);
 const d=await r.json();enabled=Boolean(d.active);if(enabled)attach();else removeWidget();}
 catch(e){enabled=false;removeWidget();console.warn('[MISBAR] تحقق الاتصال',e.message)}}
status();setInterval(()=>{if(clean())status()},10000);
})();
