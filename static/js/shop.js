(()=>{
  const M=window.MISBAR, products=window.MISBAR_PRODUCTS||[], lookup=Object.fromEntries(products.map(p=>[p.id,p]));
  const $=id=>document.getElementById(id);
  let cart=JSON.parse(sessionStorage.getItem('misbar_cart')||'{}'), current=null, assistReason=null, overlayOpen=false;
  let suppressUntil=0;let lastView='',viewTimer=null, shippingTimes=0;
  // Two deliberate product changes, not random cursor motion.
  let interestLast=null, interestSwitches=0, interestTriggered=false, hoverTimer=null;
  const interestSeenAt=new Map();
  function registerInterest(id, source){
    if(!['p1','p2'].includes(id) || interestTriggered || Date.now()<suppressUntil)return;
    const now=Date.now();
    if(now-(interestSeenAt.get(id)||0)<1400)return;
    interestSeenAt.set(id, now);
    if(interestLast && interestLast!==id)interestSwitches++;
    interestLast=id;
    if(interestSwitches>=2 && interestSeenAt.has('p1') && interestSeenAt.has('p2')){
      interestTriggered=true;
      track('compare',id,{source:'natural_product_navigation',method:source,changes:interestSwitches});
    }
  }
  function initPassiveComparison(){
    if(!window.matchMedia || !window.matchMedia('(hover: hover) and (pointer: fine)').matches)return;
    document.querySelectorAll('.product-card[data-id="p1"],.product-card[data-id="p2"]').forEach(card=>{
      card.addEventListener('pointerenter',e=>{
        if(e.pointerType==='touch')return;
        clearTimeout(hoverTimer);
        const id=card.dataset.id;
        hoverTimer=setTimeout(()=>{if(card.matches(':hover'))registerInterest(id,'pointer_dwell')},850);
      });
      card.addEventListener('pointerleave',()=>clearTimeout(hoverTimer));
    });
  }
  async function track(kind,id=null,meta={}){
    const r=await M.post('/api/track',{session_id:M.id,kind,product_id:id,meta});
    if(r?.intervention && Date.now()>suppressUntil){
      if(r.intervention.reason==='comparison' && overlayOpen)closeModal();
      showAssist(r.intervention);
    }
    return r;
  }
  function save(){sessionStorage.setItem('misbar_cart',JSON.stringify(cart));updateCart()}
  function updateCart(){const count=Object.values(cart).reduce((a,b)=>a+b,0);$('cartCount').textContent=count;const lines=Object.entries(cart).filter(([id,q])=>lookup[id]&&q>0);$('cartItems').innerHTML=lines.length?lines.map(([id,q])=>{const p=lookup[id];return `<div class="cart-line"><img src="/static/assets/products/${p.image}" alt=""><div class="cart-line-main"><b>${M.escape(p.name)}</b><small>${M.money(p.price*q)}</small><div class="qty-buttons"><button data-qty="${id}" data-change="-1">−</button><span>${q}</span><button data-qty="${id}" data-change="1">+</button></div></div></div>`}).join(''):'<div class="cart-empty"><span>🛍️</span>سلتك فارغة حاليًا<br>أضف منتجًا يعجبك!</div>';$('cartTotal').textContent=M.money(lines.reduce((s,[id,q])=>s+lookup[id].price*q,0));$('checkoutBtn').disabled=lines.length===0}
  function addToCart(id){if(!lookup[id])return;cart[id]=(cart[id]||0)+1;save();track('add_cart',id);M.toast('تمت إضافة '+lookup[id].name+' إلى السلة ✓')}
  function openCart(){if(overlayOpen)closeModal();$('cartDrawer').classList.add('open');$('cartDrawer').setAttribute('aria-hidden','false');$('overlay').hidden=false;document.body.style.overflow='hidden';track('cart_open')}
  function closeCart(){$('cartDrawer').classList.remove('open');$('cartDrawer').setAttribute('aria-hidden','true');$('overlay').hidden=true;document.body.style.overflow=''}
  function openProduct(id){const p=lookup[id];if(!p)return;registerInterest(id,'product_details');current=id;if(lastView===id)track('repeat_product',id);lastView=id;
    $('modalImage').style.background=p.color;$('modalImage').innerHTML=`<img src="/static/assets/products/${p.image}" alt="${M.escape(p.name)}">`;
    $('modalCategory').textContent=p.category;$('modalTitle').textContent=p.name;$('modalDesc').textContent=p.desc;
    $('modalSpecs').innerHTML=p.specs.map(s=>`<span>✓ ${M.escape(s)}</span>`).join('');$('modalPrice').textContent=M.money(p.price);
    $('productModal').hidden=false;overlayOpen=true;document.body.style.overflow='hidden';track('product_view',id);
    clearTimeout(viewTimer);viewTimer=setTimeout(()=>{if(overlayOpen&&current===id)track('price_focus',id)},18000);
  }
  function closeModal(){overlayOpen=false;$('productModal').hidden=true;clearTimeout(viewTimer);document.body.style.overflow=''}
  function showAssist(item){assistReason=item.reason;$('assistTitle').textContent=item.title;$('assistBody').textContent=item.body;$('assistAction').textContent=item.button+' ←';$('assistMode').textContent=item.mode==='llm'?'رسالة مولّدة بنموذج لغوي':item.mode==='fallback'?'رد احتياطي آمن — تعذر اتصال الذكاء الاصطناعي':'قواعد سلوكية — دون نموذج لغوي';$('assistant').hidden=false;}
  function info(type){if(type==='shipping'){shippingTimes++;track('shipping_view',current);M.toast('التوصيل التجريبي: 2–5 أيام عمل. شحن مجاني فوق 500 ر.س.')}else{track('returns_view',current);M.toast('سياسة تجريبية: يمكن طلب الاسترجاع خلال 14 يومًا.')}}
  function action(){M.post('/api/assist',{session_id:M.id});$('assistant').hidden=true;
    if(assistReason==='comparison'){closeModal();openCompare()}else if(assistReason==='shipping'){info('shipping')}else if(assistReason==='trust'){info('returns')}else if(assistReason==='cart'){openCart()}else if(assistReason==='price'){if(current)openProduct(current);else document.querySelector('#catalog').scrollIntoView({behavior:'smooth'})}
  }
  function openCompare(){const a=lookup.p1,b=lookup.p2;if(!a||!b)return;
    $('compareDetails').innerHTML='<table class="comparison-table"><thead><tr><th>المعيار</th><th>'+M.escape(a.name)+'</th><th>'+M.escape(b.name)+'</th></tr></thead><tbody><tr><td>السعر</td><td>'+M.money(a.price)+'</td><td>'+M.money(b.price)+'</td></tr><tr><td>البطارية</td><td>35 ساعة</td><td>24 ساعة</td></tr><tr><td>الميزة</td><td>'+M.escape(a.specs[0])+'</td><td>'+M.escape(b.specs[0])+'</td></tr></tbody></table>';
    $('compareRecommendation').textContent='اختاري أولويتك لعرض اقتراح مناسب.';$('comparePanel').hidden=false;
  }
  function closeCompare(){$('comparePanel').hidden=true}
  async function testScenario(type){const box=$('workshopResult');box.textContent='يتم اختبار السيناريو…';
    try{const r=await M.post('/api/demo/scenario',{scenario:type});
      if(!r?.ok)throw Error(r?.error||'خطأ في استجابة الخادم');
      box.textContent='السيناريو: '+r.scenario_label+' — '+r.explanation+' | نتيجة الاختبار: '+(r.passed?'نجاح ✓':'تحتاج مراجعة');
      if(r.intervention)showAssist(r.intervention);
    }catch(e){box.textContent='تعذر تنفيذ الاختبار. تأكدي من تشغيل الخادم ثم أعيدي المحاولة.'}
  }
  document.querySelectorAll('[data-test]').forEach(b=>b.addEventListener('click',()=>testScenario(b.dataset.test)));
  $('closeCompare').addEventListener('click',closeCompare);$('closeCompareBottom').addEventListener('click',closeCompare);
  document.querySelectorAll('[data-priority]').forEach(b=>b.addEventListener('click',()=>{const a=lookup.p1,alt=lookup.p2;
    $('compareRecommendation').textContent=b.dataset.priority==='battery'?`${a.name} توفر 35 ساعة مقابل 24 ساعة في ${alt.name}، لكنها أغلى. الاختيار لك.`:`${alt.name} أقل سعرًا (${M.money(alt.price)} مقابل ${M.money(a.price)}). راجعي الفرق في المواصفات قبل القرار.`;
  }));
  async function simulate(reason){$('assistant').hidden=true;M.toast('يتم تنفيذ سلوك تجريبي: '+reason);const eventMap={comparison:['product_view','compare','compare'],shipping:['product_view','shipping_view','shipping_view'],trust:['product_view','returns_view','returns_view'],price:['product_view','price_focus','price_focus']};for(const kind of eventMap[reason])await track(kind,reason==='comparison'?'p1':'p3',{source:'demo_lab'});}
  document.addEventListener('click',e=>{const target=e.target.closest('[data-open],[data-add],[data-close-modal],[data-category],[data-sim],[data-qty]');if(!target)return;
    if(target.dataset.open)openProduct(target.dataset.open);
    if(target.dataset.add)addToCart(target.dataset.add);
    if(target.hasAttribute('data-close-modal'))closeModal();
    if(target.dataset.category){document.querySelectorAll('.filter').forEach(x=>x.classList.toggle('active',x===target));document.querySelectorAll('.product-card').forEach(x=>x.style.display=target.dataset.category==='الكل'||x.dataset.category===target.dataset.category?'':'none')}
    if(target.dataset.sim)simulate(target.dataset.sim);
    if(target.dataset.qty){let id=target.dataset.qty;cart[id]=Math.max(0,(cart[id]||0)+Number(target.dataset.change));if(cart[id]===0)delete cart[id];save()}
  });
  $('cartButton').addEventListener('click',openCart);$('closeCart').addEventListener('click',closeCart);$('overlay').addEventListener('click',closeCart);$('modalAdd').addEventListener('click',()=>{if(current)addToCart(current)});$('shippingInfo').addEventListener('click',()=>info('shipping'));$('returnsInfo').addEventListener('click',()=>info('returns'));$('focusPrice').addEventListener('click',()=>{track('price_focus',current);M.toast('نساعدك تقارن قيمة المنتج ومواصفاته قبل القرار.')});$('assistAction').addEventListener('click',action);$('dismissAssist').addEventListener('click',()=>{$('assistant').hidden=true;suppressUntil=Date.now()+600000;M.post('/api/assist/dismiss',{session_id:M.id})});
  $('checkoutBtn').addEventListener('click',async()=>{let items=Object.entries(cart).filter(([id,q])=>q>0).map(([id,qty])=>({id,qty}));if(!items.length)return;await track('checkout_start');let r=await M.post('/api/checkout',{session_id:M.id,items});if(r?.ok){cart={};save();closeCart();M.toast('🎉 تم تسجيل الطلب '+r.order_id+' بقيمة '+M.money(r.total)+' (تجريبي)');setTimeout(()=>{if(confirm('تم إتمام الطلب التجريبي بنجاح! هل تريد مشاهدة النتيجة في لوحة مسبار؟'))location.href='/dashboard'},350)}});
  window.addEventListener('keydown',e=>{if(e.key==='Escape'){closeModal();closeCart();$('assistant').hidden=true}});
  // Exit intent: desktop only, capped by server intervention cooldown.
  let exitSent=false;document.addEventListener('mouseout',e=>{if(!exitSent&&e.clientY<=1&&e.relatedTarget===null){exitSent=true;track('page_exit')}});
  initPassiveComparison();
  updateCart();
})();
