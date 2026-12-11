/* Display actual live observation / check, not static dashboard generation time. */
const FilmLiveHealth=(()=>{
 function text(db,now=new Date()){
  const h=db.live_health||{},stamp=v=>{const t=Date.parse(v||'');return Number.isFinite(t)&&t<=+now?t:null};
  const fmt=v=>new Date(v).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',hour12:false});
  const check=stamp(h.last_check),obs=stamp(h.last_observation);let label='Chưa có mốc kiểm tra doanh thu live';
  if(check!==null){if(+now-check>12*3600000)label='Đã lâu chưa kiểm tra doanh thu';else if(h.status==='success')label='Đã thu được mốc doanh thu';else if(h.status==='partial')label='Doanh thu cập nhật một phần';else if(h.status==='cooldown')label='Nguồn đang tạm nghỉ · giữ mốc cũ';else if(h.status==='no_new_degraded')label='Chưa thu được doanh thu mới';else if(h.status==='no_change')label='Đã kiểm tra · chưa đổi số liệu';else label='Chưa có mốc doanh thu mới';}
  return `${label}${obs!==null?' · Mốc thu gần nhất: '+fmt(obs):''}${check!==null?' · Kiểm tra: '+fmt(check):''}`;
 }
 return {text};
})();
if(typeof module!=='undefined')module.exports=FilmLiveHealth;
