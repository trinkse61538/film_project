/* Presentation only: retain raw VND and sort before pagination. */
const FilmTable=(()=>{
 const numericKeys=new Set(['revenue_vnd','tickets','release_year','production_year','runtime_minutes','rows_written','budget_vnd']);
 const dateKeys=new Set(['captured_at','started_at','finished_at','updated_at','published_at','as_of','revenue_as_of','release_date_vn','planned_release_date','start_date']);
 const collator=new Intl.Collator('vi',{numeric:true,sensitivity:'base'});
 const fmt=(n,d=2)=>new Intl.NumberFormat('vi-VN',{maximumFractionDigits:d}).format(n);
 const missing=v=>v==null||String(v).trim()==='';
 function money(v,mode='compact'){if(missing(v)||!Number.isFinite(Number(v))||Number(v)<0)return '—';const n=Number(v);if(mode==='full')return fmt(n,0)+' ₫';if(n>=1e9)return fmt(n/1e9)+' tỷ';if(n>=1e6)return fmt(n/1e6)+' triệu';return fmt(n,0)+' ₫';}
 function formatDate(v){if(missing(v))return '—';const s=String(v);if(/^\d{4}-\d{2}-\d{2}$/.test(s))return s.slice(8,10)+'/'+s.slice(5,7)+'/'+s.slice(0,4);const d=new Date(s);return Number.isFinite(d.getTime())?d.toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',hour12:false}):s;}
 function sortRows(rows,key,dir=1){return rows.slice().sort((a,b)=>{let x=a[key],y=b[key];const number=numericKeys.has(key),date=dateKeys.has(key);const invalid=v=>missing(v)||(number&&!Number.isFinite(Number(v)))||(date&&!Number.isFinite(Date.parse(v)));const xm=invalid(x),ym=invalid(y);if(xm||ym)return xm===ym?0:xm?1:-1;if(number)return dir*(Number(x)-Number(y));if(date)return dir*(Date.parse(x)-Date.parse(y));return dir*collator.compare(String(x),String(y));});}
 return {money,formatDate,sortRows,dateKeys};})();
if(typeof module!=='undefined'&&module.exports)module.exports=FilmTable;
