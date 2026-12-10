/* Presentation only: retain raw VND and sort before pagination. */
const FilmTable=(()=>{
 const numericKeys=new Set(['revenue_vnd','tickets','release_year','production_year','runtime_minutes','rows_written','budget_vnd','snapshot_count','change_vnd','change_pct']);
 const dateKeys=new Set(['captured_at','started_at','finished_at','updated_at','published_at','as_of','revenue_as_of','release_date_vn','planned_release_date','start_date']);
 const collator=new Intl.Collator('vi',{numeric:true,sensitivity:'base'});
 const fmt=(n,d=2)=>new Intl.NumberFormat('vi-VN',{maximumFractionDigits:d}).format(n);
 const missing=v=>v==null||String(v).trim()==='';
 function money(v,mode='compact'){if(missing(v)||!Number.isFinite(Number(v))||Number(v)<0)return '—';const n=Number(v);if(mode==='full')return fmt(n,0)+' ₫';if(n>=1e9)return fmt(n/1e9)+' tỷ';if(n>=1e6)return fmt(n/1e6)+' triệu';return fmt(n,0)+' ₫';}
 function formatDate(v){if(missing(v))return '—';const s=String(v);if(/^\d{4}-\d{2}-\d{2}$/.test(s))return s.slice(8,10)+'/'+s.slice(5,7)+'/'+s.slice(0,4);const d=new Date(s);return Number.isFinite(d.getTime())?d.toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',hour12:false}):s;}
 const sourceHosts={
 'boxofficevietnam.com':'Box Office Vietnam','v1.boxofficevietnam.com':'Box Office Vietnam · cũ',
 'cinematone.info':'Cinematone','doanhthuphim.vn':'DoanhThuPhim','vnexpress.net':'VnExpress',
 'ngoisao.vnexpress.net':'Ngôi Sao (VnExpress)','thanhnien.vn':'Thanh Niên','tuoitre.vn':'Tuổi Trẻ',
 'cuoi.tuoitre.vn':'Tuổi Trẻ Cười','dantri.com.vn':'Dân trí','dansinh.dantri.com.vn':'Dân sinh (Dân trí)',
 'vietnamnet.vn':'Vietnamnet','tienphong.vn':'Tiền Phong','hoahoctro.tienphong.vn':'Hoa Học Trò',
 'sggp.org.vn':'Sài Gòn Giải Phóng','vietnamfinance.vn':'VietnamFinance','moveek.com':'Moveek',
 'themoviedb.org':'TMDB','wikidata.org':'Wikidata','boxofficemojo.com':'Box Office Mojo',
 'galaxycine.vn':'Galaxy Cinema','suckhoedoisong.vn':'Sức khỏe & Đời sống','thethaovanhoa.vn':'Thể thao & Văn hóa',
 'nld.com.vn':'Người Lao Động'};
 function sourceInfo(value){try{const u=new URL(String(value??''));if(!['https:','http:'].includes(u.protocol)||u.username||u.password)return null;const host=u.hostname.toLowerCase().replace(/^www\./,'');const name=host==='tuoitre.vn'&&u.pathname.startsWith('/nld/')?'Người Lao Động (qua Tuổi Trẻ)':(Object.prototype.hasOwnProperty.call(sourceHosts,host)?sourceHosts[host]:host);return {url:u.href,name,host};}catch{return null;}}
 function sortRows(rows,key,dir=1){return rows.slice().sort((a,b)=>{let x=a[key],y=b[key];if(key==='source_url'||key==='revenue_source'){x=sourceInfo(x)?.name;y=sourceInfo(y)?.name;}const number=numericKeys.has(key),date=dateKeys.has(key);const invalid=v=>missing(v)||(number&&!Number.isFinite(Number(v)))||(date&&!Number.isFinite(Date.parse(v)));const xm=invalid(x),ym=invalid(y);if(xm||ym)return xm===ym?0:xm?1:-1;if(number)return dir*(Number(x)-Number(y));if(date)return dir*(Date.parse(x)-Date.parse(y));return dir*collator.compare(String(x),String(y));});}
 function validRevenue(r){return !!r.film_id&&r.scope==='VN'&&r.revenue_period==='total'&&/^https?:\/\//i.test(r.source_url||'')&&/^\d{4}-\d{2}-\d{2}$/.test(r.as_of||'')&&!missing(r.revenue_vnd)&&Number.isFinite(Number(r.revenue_vnd))&&Number(r.revenue_vnd)>=0;}
 function revenueGroups(rows){const by=new Map();for(const r of rows.filter(validRevenue)){if(!by.has(r.film_id))by.set(r.film_id,[]);by.get(r.film_id).push(r)}return Array.from(by.values(),list=>{const history=list.slice().sort((a,b)=>String(b.as_of).localeCompare(String(a.as_of))||String(b.captured_at||'').localeCompare(String(a.captured_at||'')));const latest=history[0],prev=history.slice(1).find(x=>x.source_url===latest.source_url&&(!latest.revenue_verification||!x.revenue_verification||latest.revenue_verification===x.revenue_verification)&&!String(latest.revenue_verification||'').includes('cần xác minh kỳ')&&(x.as_of!==latest.as_of||x.captured_at!==latest.captured_at));const delta=prev?Number(latest.revenue_vnd)-Number(prev.revenue_vnd):null;return {...latest,snapshot_count:history.length,change_vnd:delta,change_pct:prev&&Number(prev.revenue_vnd)>0?100*delta/Number(prev.revenue_vnd):null,history};});}
 function signedMoney(v,mode){if(missing(v)||!Number.isFinite(Number(v)))return '—';return (v>0?'+':v<0?'−':'')+money(Math.abs(Number(v)),mode);}
 function duplicateCandidates(films){const by=new Map();const n=s=>String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/đ/g,'d').replace(/[^a-z0-9]+/g,' ').trim();for(const f of films){for(const name of new Set([n(f.title),n(f.original_title)])){if(!name||!f.release_year)continue;const k=name+'|'+f.release_year;if(!by.has(k))by.set(k,new Map());by.get(k).set(f.film_id,f)}}const seen=new Set();return [...by.values()].filter(m=>m.size>1).map(m=>[...m.values()]).filter(g=>{const k=g.map(f=>f.film_id).sort().join('|');if(seen.has(k))return false;seen.add(k);return true});}
 return {sourceInfo,money,formatDate,sortRows,dateKeys,validRevenue,revenueGroups,signedMoney,duplicateCandidates};})();
if(typeof module!=='undefined'&&module.exports)module.exports=FilmTable;
