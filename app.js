const tg=window.Telegram?.WebApp, go=document.querySelector('#go'), msg=document.querySelector('#status');
tg?.ready();
const opened=performance.now(), box=document.querySelector('#challenge'), code=document.querySelector('#code');
let proof, payload, nonce;
if(!document.querySelector('.cf-turnstile')) go.disabled=!tg?.initData;
if(!tg?.initData)msg.textContent='Откройте проверку через /start в Telegram.';
window.readyProof=v=>{proof=v;go.disabled=!tg?.initData;msg.textContent=go.disabled?'Откройте страницу из Telegram.':'Можно продолжить.'};
window.expiredProof=()=>{go.disabled=true;msg.textContent='Откройте проверку заново.'};
const hex=a=>Array.from(new Uint8Array(a),v=>v.toString(16).padStart(2,'0')).join('');
const key='miner_device_v4';
function read(store){
 return new Promise(resolve=>{
   const timer=setTimeout(()=>resolve(null),1600);
   try{store.getItem(key,(err,v)=>{clearTimeout(timer);resolve(err?null:v)})}catch{clearTimeout(timer);resolve(null)}
 });
}
async function submit(){
  const response=await fetch('/verify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...payload,nonce,answer:code.value})});
  if(response.status===429)throw Error('rate');
  if(!response.ok)throw Error('verify');
  const data=await response.json();
  if(!data.nonce){
    box.hidden=true;msg.textContent=data.message;
    go.textContent='Вернуться в бот';go.onclick=()=>tg.close();go.disabled=false;return;
  }
  nonce=data.nonce;code.value='';
  if(!data.image)return submit();
  box.hidden=false;document.querySelector('#picture').src=data.image;
  msg.textContent=data.rounds===2?'Дополнительная проверка в два шага.':'Подтвердите код в течение двух минут.';
  go.textContent='Проверить код';go.disabled=false;code.focus();
}
go.onclick=async event=>{
 if(nonce&&!/^[0-9]{5}$/.test(code.value)){msg.textContent='Введите все пять цифр.';return;}
 go.disabled=true;msg.textContent='Сверяем данные…';
 try{
  if(nonce){await submit();return;}
  const stores=[tg.DeviceStorage,tg.CloudStorage].filter(Boolean);
  const old=await Promise.all(stores.map(read));
  const marks=new Set([localStorage.getItem(key),...old].filter(v=>/^[0-9a-f]{32}$/.test(v)));
  const mark=[...marks][0]||hex(crypto.getRandomValues(new Uint8Array(16)));
  marks.add(mark); localStorage.setItem(key,mark);
  if(localStorage.getItem(key)!==mark)throw Error();
  stores.forEach((s,i)=>{if(!old[i])try{s.setItem(key,mark,()=>{})}catch{}});
  const traits=[navigator.userAgent,tg.platform,tg.version,navigator.language,Intl.DateTimeFormat().resolvedOptions().timeZone,
    ...[screen.width,screen.height].sort(),devicePixelRatio,navigator.hardwareConcurrency,navigator.deviceMemory];
  const fp=hex(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(traits))));
  payload={auth:tg.initData,marks:[...marks],fp,proof,behavior:{touch:event.isTrusted,elapsed:Math.round(performance.now()-opened),auto:navigator.webdriver===true}};
  await submit();
 }catch(e){
  box.hidden=true;
  msg.textContent=e.message==='rate'?'Слишком много попыток. Попробуйте позже.':'Не удалось проверить вход. Откройте Mini App заново.';
  go.textContent='Вернуться в бот';go.onclick=()=>tg.close();go.disabled=false;
 }
};
