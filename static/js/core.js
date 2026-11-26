(function(){
  window.MISBAR = {
    id: (()=>{let v=sessionStorage.getItem('misbar_sid');if(!v){v='live-'+(crypto.randomUUID?crypto.randomUUID():Math.random().toString(36).slice(2)+'-'+Date.now());sessionStorage.setItem('misbar_sid',v)}return v})(),
    money:n=>new Intl.NumberFormat('ar-SA').format(n)+' ر.س',
    toast:(msg)=>{const c=document.getElementById('toasts');if(!c)return;const d=document.createElement('div');d.className='toast';d.textContent=msg;c.appendChild(d);setTimeout(()=>d.remove(),4000)},
    async post(url,payload){try{let res=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});if(!res.ok)throw Error('Request failed');return await res.json()}catch(e){this.toast('تعذر الاتصال بالخادم، تأكد أن Flask يعمل.');return null}},
    escape(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
  };
})();
