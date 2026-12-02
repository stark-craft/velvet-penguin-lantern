const DAY = 86400000;
export function istDay(now = Date.now()) {
  return new Date(now + 19800000).toISOString().slice(0,10);
}
export function rangeFor(period, today = istDay()) {
  const days = period==='7'?7:period==='30'?30:1;
  return {first:new Date(Date.parse(today+'T00:00:00Z')-(days-1)*DAY).toISOString().slice(0,10),last:today};
}
export function duration(ms) {
  let seconds=Math.floor(Math.max(0,Number(ms)||0)/1000);
  const hours=Math.floor(seconds/3600); seconds%=3600;
  const minutes=Math.floor(seconds/60); seconds%=60;
  return [hours?hours+'h':'',minutes?minutes+'m':'',seconds||(!hours&&!minutes)?seconds+'s':''].filter(Boolean).join(' ');
}
export function istStamp(value) {
  if(!value) return '—';
  const date=new Date(value);
  return Number.isNaN(date.valueOf())?'—':date.toLocaleString('en-IN',{timeZone:'Asia/Kolkata',hour12:false});
}
export function eventLabel(value) {
  return ({save_for_later:'Follow',save_for_later_remove:'Unfollow',for_you:'For You',all_news:'All News',samsung_news:'Samsung News',voc:'VOC',reaction_clear:'Reaction removed',self_reported:'Self-reported',administrator_label:'Administrator label'})[value]||String(value||'').replace(/_/g,' ').replace(/^./,c=>c.toUpperCase());
}
