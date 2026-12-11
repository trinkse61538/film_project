/* FilmOS executive presentation: no data writes or new sources. */
const FilmExecutive=(()=>{
 const dayMs=86400000;
 const day=v=>{if(!/^\d{4}-\d{2}-\d{2}$/.test(String(v||'')))return null;const d=Date.parse(v+'T00:00:00Z');return Number.isFinite(d)&&new Date(d).toISOString().slice(0,10)===v?d:null};
 const vnToday=(now=new Date())=>{const p=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Ho_Chi_Minh',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(now);const get=k=>p.find(x=>x.type===k).value;return `${get('year')}-${get('month')}-${get('day')}`};
 const name=v=>String(v||'').normalize('NFC').toLocaleLowerCase('vi').replace(/[^\p{L}\p{N}]+/gu,' ').trim();
 const shortFilm=f=>String(f.format_hint||'').toLowerCase().includes('short')||/phim ngắn|tv series|tv_series|phim truyền hình/i.test(f.format_hint||'')||(+f.runtime_minutes>0&&+f.runtime_minutes<60)||['1','4','5','6','7'].includes(String(f.vn_release_type||''));
 function model(db,rev,days=30,today=vnToday(),upcomingDays=60){
  const t=day(today);if(t===null)throw new Error('Invalid reference date');days=[30,60,90].includes(days)?days:30;
  const meta=new Map((db.film_metadata||[]).map(x=>[x.film_id,x]));const films=[...new Map((db.films||[]).filter(f=>f.film_id).map(f=>[f.film_id,{...meta.get(f.film_id),...f}])).values()];
  // Separate observations before the scheduled release from post-release gross.
  // History provides a fallback if a latest row is dated after the reference day.
  const sourceOK=v=>{try{const u=new URL(v);return /^https?:$/.test(u.protocol)&&!u.username&&!u.password}catch{return false}};
  const valid=r=>r&&day(r.as_of)!==null&&day(r.as_of)<=t&&r.revenue_vnd!=null&&String(r.revenue_vnd).trim()!==''&&typeof r.revenue_vnd!=='boolean'&&Number.isFinite(Number(r.revenue_vnd))&&Number(r.revenue_vnd)>=0&&sourceOK(r.source_url);
  const rowsByFilm=new Map();
  for(const r of db.box_office||[]){if(r.scope!=='VN'||r.revenue_period!=='total'||!r.film_id||!valid(r))continue;if(!rowsByFilm.has(r.film_id))rowsByFilm.set(r.film_id,[]);rowsByFilm.get(r.film_id).push(r)}
  const candidates=f=>{const r=rev[f.film_id];const rows=[...(rowsByFilm.get(f.film_id)||[])];if(valid(r)&&(!r.scope||r.scope==='VN')&&(!r.revenue_period||r.revenue_period==='total'))rows.push(r);return rows.sort((a,b)=>b.as_of.localeCompare(a.as_of)||String(b.captured_at||'').localeCompare(String(a.captured_at||'')))};
  const knownGross=f=>{const rd=day(f.release_date_vn);return rd===null?null:candidates(f).find(r=>day(r.as_of)>=rd)||null};
  const beforeRelease=(f,d=f.release_date_vn)=>{const rd=day(d);return rd===null?null:candidates(f).find(r=>day(r.as_of)<rd)||null};
  const released=films.filter(f=>!shortFilm(f)&&day(f.release_date_vn)!==null&&day(f.release_date_vn)<=t);
  const decorate=f=>({...f,gross:knownGross(f),before_release:beforeRelease(f)});
  const recent=released.filter(f=>day(f.release_date_vn)>=t-(days-1)*dayMs).sort((a,b)=>b.release_date_vn.localeCompare(a.release_date_vn)||String(a.title).localeCompare(String(b.title),'vi')).map(decorate);
  const rank=xs=>xs.filter(f=>f.gross).slice().sort((a,b)=>Number(b.gross.revenue_vnd)-Number(a.gross.revenue_vnd)||String(a.title).localeCompare(String(b.title),'vi'));
  const year=rank(released.filter(f=>f.release_date_vn.startsWith(today.slice(0,4)+'-')).map(decorate));
  const ranked=rank(recent);const upcoming=[];const seenIds=new Set(),seenNames=new Set();
  const add=(f,d)=>{const dt=day(d),key=name(f.title)+'|'+d;if(dt===null||dt<=t||dt>t+upcomingDays*dayMs||!name(f.title)||shortFilm(f)||(f.film_id&&seenIds.has(f.film_id))||seenNames.has(key))return;upcoming.push({...f,date:d,before_release:beforeRelease(f,d)});if(f.film_id)seenIds.add(f.film_id);seenNames.add(key)};
  for(const f of films)add(f,f.release_date_vn);
  for(const p of db.upcoming_projects||[]){const f=films.find(x=>x.film_id&&x.film_id===p.film_id);if(f&&day(f.release_date_vn)!==null&&day(f.release_date_vn)<=t)continue;add({...f,...p,film_id:f?.film_id||'',production_companies:f?.production_companies,distributor:f?.distributor},p.planned_release_date)}
  upcoming.sort((a,b)=>a.date.localeCompare(b.date)||String(a.title).localeCompare(String(b.title),'vi'));
  const news=(db.news||[]).filter(n=>n.title&&day(String(n.published_at||'').slice(0,10))!==null&&day(String(n.published_at).slice(0,10))<=t&&day(String(n.published_at).slice(0,10))>=t-29*dayMs).sort((a,b)=>String(b.published_at).localeCompare(String(a.published_at))).slice(0,4);
  return {today,days,upcomingDays,recent,ranked,year,upcoming,news,total:ranked.reduce((s,f)=>s+Number(f.gross.revenue_vnd),0)};
 }
 // Release chronology is independent of ingestion timestamp. Year fallback does not invent an actual release day.
 function historyCompare(a,b,mode='release'){
  const desc=(x,y)=>String(y||'').localeCompare(String(x||''));
  if(mode==='captured')return desc(a.captured_at,b.captured_at)||desc(a.as_of,b.as_of);
  if(mode==='as_of')return desc(a.as_of,b.as_of)||desc(a.captured_at,b.captured_at);
  const release=x=>day(x.release_date_vn)!==null?x.release_date_vn:/^\d{4}$/.test(String(x.release_year||''))?String(x.release_year):'';
  return desc(release(a),release(b))||desc(a.as_of,b.as_of)||desc(a.captured_at,b.captured_at);
 }
 function render(m,{esc,fmt,table,safeLink}){
  const money=v=>esc(table.money(v,'compact')),date=v=>esc(table.formatDate(v));
  const film=f=>f.film_id?`<button class="film-link" data-film="${esc(f.film_id)}">${esc(f.title)}</button>`:esc(f.title);
  const source=r=>{const s=table.sourceInfo(r?.source_url);return s?`<a class="exec-source" href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.name)} ↗</a>`:'—'};
  const metric=(l,n,detail)=>`<div class="metric"><small>${esc(l)}</small><strong>${esc(n)}</strong><span>${esc(detail)}</span></div>`;
  const section=(title,tab,body,label='Xem thêm')=>`<div class="panel exec-panel"><div class="exec-head"><h2>${title}</h2><button class="exec-more" data-exec-tab="${tab}">${esc(label)} ↗</button></div>${body}</div>`;
  const no=' <div class="empty">Chưa có dữ liệu phù hợp.</div>';
  const leader=m.ranked[0];
  const observation=f=>f.gross||f.before_release;
  const beforeLabel=r=>`<small class="exec-before">Trước ngày khởi chiếu${/cần xác minh|chưa xác minh/i.test(r.revenue_verification||'')||!r.revenue_verification?' · Chưa xác minh kỳ':''}</small>`;
  const observationMoney=f=>f.gross?money(f.gross.revenue_vnd):f.before_release?money(f.before_release.revenue_vnd)+beforeLabel(f.before_release):'Chờ số liệu';
  const observationSource=f=>{const r=observation(f);return r?`${date(r.as_of)}<small>${source(r)}${day(m.today)-day(r.as_of)>2*dayMs?' · Mốc cũ':''}</small>`:'—'};
  const recent=m.recent.length?`<div class="tablewrap exec-recent-wrap"><table class="exec-table exec-recent" role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader">Phim</th><th role="columnheader">Ra rạp VN</th><th role="columnheader">Doanh thu VN</th><th role="columnheader">Mốc doanh thu / nguồn</th></tr></thead><tbody role="rowgroup">${m.recent.slice(0,8).map(f=>`<tr role="row"><td role="cell">${film(f)}${f.distributor||f.production_companies?`<small>${esc(f.distributor||f.production_companies)}</small>`:''}</td><td role="cell" data-label="Ra rạp VN">${date(f.release_date_vn)}</td><td role="cell" data-label="Doanh thu VN" class="exec-money">${observationMoney(f)}</td><td role="cell" data-label="Mốc / nguồn">${observationSource(f)}</td></tr>`).join('')}</tbody></table></div>`:no;
  const top=m.year.length?m.year.slice(0,5).map((f,i)=>`<div class="exec-rank"><span class="exec-rank-num">${i+1}</span><div class="exec-rank-main">${film(f)}<div class="track"><div class="bar" style="width:${Math.max(0,Math.min(100,100*Number(f.gross.revenue_vnd)/Math.max(1,Number(m.year[0].gross.revenue_vnd))))}%"></div></div><small>${date(f.gross.as_of)} · ${source(f.gross)}</small></div><strong>${money(f.gross.revenue_vnd)}</strong></div>`).join(''):no;
  const upcoming=m.upcoming.length?m.upcoming.slice(0,6).map(f=>`<div class="exec-event"><span class="exec-date">${date(f.date)}</span><div>${film(f)}<small>${esc(f.distributor||f.producer||f.production_companies||f.stage||'Lịch dự kiến')} · ${source(f)}</small>${f.before_release?`<div class="exec-upcoming-gross">${money(f.before_release.revenue_vnd)}${beforeLabel(f.before_release)}<small>${date(f.before_release.as_of)} · ${source(f.before_release)}</small></div>`:''}</div></div>`).join(''):no;
  const news=m.news.length?`<div class="exec-news">${m.news.map(n=>`<div>${esc(n.title)}<small>${date(String(n.published_at).slice(0,10))} · ${source(n)}</small></div>`).join('')}</div>`:no;
  return `<div class="exec-head exec-period"><div><span class="muted">Thị trường Việt Nam · ${date(m.today)}</span></div><div class="exec-period-controls" aria-label="Khoảng thời gian">${[30,60,90].map(d=>`<button data-exec-days="${d}" aria-pressed="${d===m.days}">${d} ngày</button>`).join('')}</div></div><div class="cards exec-cards">${metric('Phim ra rạp gần đây',fmt(m.recent.length),`${m.days} ngày · theo lịch ghi nhận`)}${metric('Doanh thu tích lũy sau phát hành',m.ranked.length?table.money(m.total):'Chưa có',`${m.ranked.length} phim có mốc sau phát hành`)}${metric('Dẫn đầu nhóm gần đây',leader?table.money(leader.gross.revenue_vnd):'Chưa có',leader?leader.title:'Chưa có số liệu')}${metric('Phim dự kiến ra rạp',fmt(m.upcoming.length),`${m.upcomingDays||60} ngày tới`)}</div>${section('Phim ra rạp gần đây','films',recent,'Danh mục phim')}<div class="split exec-split">${section('Top doanh thu '+esc(m.today.slice(0,4)),'box_office',top)}${section('Lịch phát hành · '+(m.upcomingDays||60)+' ngày tới','upcoming_projects',upcoming)}</div>${section('Tin thị trường · 30 ngày','news',news)}<p class="muted exec-note">Số liệu theo phim có trong FilmOS, không đại diện toàn thị trường. Doanh thu là tổng tích lũy tại mốc nguồn công bố, không phải doanh thu phát sinh trong khoảng lọc. Mốc trước khởi chiếu hiển thị riêng, không cộng vào KPI hay xếp hạng. Ngày ra rạp không xác nhận phim còn đang chiếu; lịch sắp tới có thể thay đổi.</p>`;
 }
 return {model,render,historyCompare,vnToday,day};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=FilmExecutive;
