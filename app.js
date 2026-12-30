const tg=window.Telegram?.WebApp, go=document.querySelector('#go'), msg=document.querySelector('#status');
tg?.ready();
let proof;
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
go.onclick=async()=>{
 go.disabled=true;msg.textContent='Сверяем данные…';
 try{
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
  const res=await fetch('/verify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({auth:tg.initData,marks:[...marks],fp,proof})});
  msg.textContent=res.status===429?'Слишком много попыток. Попробуйте позже.':res.status>=500?'Сервис временно недоступен.':await res.text();
 }catch{msg.textContent='Ошибка подключения или хранилища. Откройте проверку заново.'}
 go.textContent='Вернуться в бот';go.onclick=()=>tg.close();go.disabled=false;
};
