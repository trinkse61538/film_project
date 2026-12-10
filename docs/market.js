/* FilmOS Market Intelligence v1.6.0 — read-only analytics. */
const FilmMarket=(()=>{
 const MS=86400000;
 const clean=v=>String(v??'').trim();
 const name=v=>clean(v).normalize('NFC').toLocaleLowerCase('vi').replace(/[^\p{L}\p{N}]+/gu,' ').trim();
 const day=v=>{if(!/^\d{4}-\d{2}-\d{2}$/.test(clean(v)))return null;const n=Date.parse(v+'T00:00:00Z');return Number.isFinite(n)&&new Date(n).toISOString().slice(0,10)===v?n:null};
 const iso=n=>new Date(n).toISOString().slice(0,10);
 const number=v=>clean(v)!==''&&Number.isFinite(Number(v))&&Number(v)>=0;
 const url=v=>{try{const u=new URL(v);return /^https?:$/.test(u.protocol)&&!u.username&&!u.password?u.href:''}catch{return ''}};
 const isFeature=f=>!(/short|phim ngắn|tv series|tv_series|phim truyền hình/i.test(f.format_hint||'')||(+f.runtime_minutes>0&&+f.runtime_minutes<60)||['1','4','5','6','7'].includes(clean(f.vn_release_type)));
 const genres=f=>[...new Map(clean(f.genres).split(/[;,|]/).map(clean).filter(Boolean).map(g=>[name(g),g])).values()];
 const valid=(r,t,rd)=>r.scope==='VN'&&r.revenue_period==='total'&&number(r.revenue_vnd)&&url(r.source_url)&&day(r.as_of)!==null&&day(r.as_of)>=rd&&day(r.as_of)<=t;
 const order=(a,b)=>b.as_of.localeCompare(a.as_of)||clean(b.captured_at).localeCompare(clean(a.captured_at));
 const median=xs=>{if(!xs.length)return null;const a=xs.slice().sort((a,b)=>a-b),i=Math.floor(a.length/2);return a.length%2?a[i]:(a[i-1]+a[i])/2};
 const sum=xs=>xs.reduce((s,n)=>s+n,0);
 function stats(films){const values=films.filter(f=>f.gross).map(f=>Number(f.gross.revenue_vnd));return {count:films.length,covered:values.length,total:values.length?sum(values):null,median:median(values),mean:values.length?sum(values)/values.length:null}}
 function group(films,field){const groups=new Map();for(const f of films){const labels=field==='genre'?genres(f):[clean(f.distributor)].filter(Boolean);for(const label of labels){const k=name(label);if(!k)continue;if(!groups.has(k))groups.set(k,{label,films:[]});groups.get(k).films.push(f)}}return [...groups.values()].map(g=>({label:g.label,...stats(g.films)})).sort((a,b)=>(b.total??-1)-(a.total??-1)||b.count-a.count||a.label.localeCompare(b.label,'vi'))}
 function model(db,today,opts={}){
  const t=day(today);if(t===null)throw Error('Invalid reference date');const meta=new Map((db.film_metadata||[]).map(f=>[f.film_id,f]));
  const all=[...new Map((db.films||[]).filter(f=>f.film_id&&clean(f.title)).map(f=>[f.film_id,{...meta.get(f.film_id),...f}])).values()].filter(isFeature);
  const allBy=new Map(all.map(f=>[f.film_id,f]));const histories=new Map();for(const r of db.box_office||[]){const f=allBy.get(r.film_id),rd=day(f?.release_date_vn);if(rd===null||!valid(r,t,rd))continue;if(!histories.has(r.film_id))histories.set(r.film_id,[]);histories.get(r.film_id).push(r)}
  const released=all.filter(f=>day(f.release_date_vn)!==null&&day(f.release_date_vn)<=t).map(f=>({...f,gross:(histories.get(f.film_id)||[]).sort(order)[0]||null}));
  const years=[...new Set([today.slice(0,4),...released.map(f=>f.release_date_vn.slice(0,4))])].sort().reverse();const year=years.includes(String(opts.year))?String(opts.year):today.slice(0,4);
  const annual=released.filter(f=>f.release_date_vn.startsWith(year+'-'));
  const genreOptions=[...new Map(annual.flatMap(genres).map(g=>[name(g),g])).values()].sort((a,b)=>a.localeCompare(b,'vi'));
  const genre=genreOptions.find(g=>name(g)===name(opts.genre))||'';const cohort=genre?annual.filter(f=>genres(f).some(g=>name(g)===name(genre))):annual;
  const ranked=cohort.filter(f=>f.gross).sort((a,b)=>Number(b.gross.revenue_vnd)-Number(a.gross.revenue_vnd)||a.title.localeCompare(b.title,'vi'));
  const selected=ranked.find(f=>f.film_id===opts.film)||ranked[0]||null;
  const lead=selected&&stats(cohort.filter(f=>f.film_id!==selected.film_id));
  const position=selected?ranked.findIndex(f=>f.film_id===selected.film_id)+1:null;
  const calendar=[];const seen=new Set(),seenIds=new Set();const knownCatalog=new Map((db.films||[]).map(f=>[f.film_id,f]));
  // Catalogue date takes priority; do not use a conflicting project date silently.
  function add(f,d,kind){const n=day(d),k=name(f.title)+'|'+d;if(n===null||n<=t||n>t+97*MS||!name(f.title)||!isFeature(f)||seen.has(k)||(f.film_id&&seenIds.has(f.film_id)))return;seen.add(k);if(f.film_id)seenIds.add(f.film_id);calendar.push({...f,date:d,kind,source_url:url(f.source_url)})}
  for(const f of all)add(f,f.release_date_vn,'Lịch phát hành ghi nhận');
  for(const p of db.upcoming_projects||[]){const f=knownCatalog.get(p.film_id);if(f&&(!allBy.has(p.film_id)||day(f.release_date_vn)!==null))continue;add({...allBy.get(p.film_id),...p,film_id:f?.film_id||'',title:p.title||f?.title},p.planned_release_date,'Dự án dự kiến')}
  calendar.sort((a,b)=>a.date.localeCompare(b.date)||a.title.localeCompare(b.title,'vi'));
  const upcoming=calendar.filter(f=>day(f.date)<=t+90*MS);const plan=day(opts.plan)!==null&&day(opts.plan)>t&&day(opts.plan)<=t+90*MS?opts.plan:upcoming[0]?.date||iso(t+7*MS);const pd=day(plan);
  const clashes=calendar.filter(f=>Math.abs(day(f.date)-pd)<=7*MS).map(f=>({...f,offset:Math.round((day(f.date)-pd)/MS)}));
  const weeks=new Map();for(const f of upcoming){const n=day(f.date),weekday=(new Date(n).getUTCDay()+6)%7,k=iso(n-weekday*MS);if(!weeks.has(k))weeks.set(k,[]);weeks.get(k).push(f)}
  // Equal-age snapshots only: exact observation date and verified cumulative period. No interpolation.
  const age=[2,6,29].map(offset=>{const entries=[];for(const f of cohort){const d=iso(day(f.release_date_vn)+offset*MS);if(d>today)continue;const rows=(histories.get(f.film_id)||[]).filter(r=>r.as_of===d&&/^(BOV mới|BOV cũ) · tổng tích lũy rõ$/.test(r.revenue_verification||''));if(!rows.length)continue;const bySource=new Map();for(const r of rows){const host=new URL(r.source_url).hostname.replace(/^www\./,'');if(!bySource.has(host))bySource.set(host,[]);bySource.get(host).push(r)}// prefer same provider throughout; no arbitrary choice between conflicting same-day observations
    const consistent=[...bySource.values()].filter(rs=>new Set(rs.map(r=>Number(r.revenue_vnd))).size===1);if(consistent.length!==1||bySource.size!==1)continue;entries.push({film_id:f.film_id,title:f.title,row:consistent[0].sort(order)[0]});}
    return {offset,entries,median:median(entries.map(x=>Number(x.row.revenue_vnd))),selected:entries.find(x=>x.film_id===selected?.film_id)||null};});
  return {today,years,year,genreOptions,genre,cohort,ranked,selected,position,peer:lead,summary:stats(cohort),distributors:group(cohort,'distributor'),genres:group(annual,'genre'),calendar:upcoming,plan,clashes,weeks:[...weeks].map(([date,films])=>({date,films})),age};
 }
 function render(m,{esc,table}){
  const money=v=>v==null?'—':esc(table.money(v));const date=v=>esc(table.formatDate(v));const num=v=>Number(v).toLocaleString('vi-VN');const no='<div class="empty">Chưa có dữ liệu phù hợp.</div>';
  const film=f=>f.film_id?`<button class="film-link" data-film="${esc(f.film_id)}">${esc(f.title)}</button>`:esc(f.title);
  const source=r=>{const s=table.sourceInfo(r?.source_url);return s?`<a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.name)} ↗</a>`:'—'};
  const options=(xs,value)=>xs.map(x=>`<option value="${esc(x)}" ${x===value?'selected':''}>${esc(x)}</option>`).join('');
  const panel=(h,b,sub='')=>`<section class="panel market-panel"><h2>${h}</h2>${sub?`<p class="muted market-sub">${sub}</p>`:''}${b}</section>`;
  const metric=(l,n,s)=>`<div class="metric"><small>${esc(l)}</small><strong>${esc(n)}</strong><span>${esc(s)}</span></div>`;
  const dataTable=(headers,rows)=>rows.length?`<div class="tablewrap"><table class="market-table"><thead><tr>${headers.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(c=>`<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:no;
  const slate=m.weeks.map(w=>`<div class="market-week"><div class="market-week-head"><strong>Tuần ${date(w.date)}</strong><span>${num(w.films.length)} phim</span></div>${w.films.map(f=>`<div class="market-event"><span>${date(f.date)}</span><div>${film(f)}<small>${esc(f.distributor||f.producer||f.production_companies||f.stage||f.kind)} · ${source(f)}</small></div></div>`).join('')}</div>`).join('')||no;
  const calendar=panel('Lịch phát hành · 90 ngày',`<div class="market-weeks">${slate}</div>`,'Lịch công bố hoặc dự kiến trong FilmOS; không phải lịch rạp đã xác nhận.');
  const clash=panel('Kiểm tra cạnh tranh lịch chiếu',`<label class="market-label">Ngày phát hành dự kiến <input id="market-plan" type="date" min="${iso(day(m.today)+MS)}" max="${iso(day(m.today)+90*MS)}" value="${esc(m.plan)}"></label><div class="market-clash"><strong>${num(m.clashes.length)}</strong> phim sắp ra rạp trong khoảng ±7 ngày · ${num(m.clashes.filter(f=>f.offset===0).length)} cùng ngày</div>${dataTable(['Phim','Ngày','Chênh lệch'],m.clashes.map(f=>[film(f),date(f.date),f.offset===0?'Cùng ngày':`${f.offset>0?'+':''}${f.offset} ngày`]))}`,'Chọn ngày dự kiến của dự án để rà lịch đối thủ, không phải dự báo mức độ cạnh tranh.');
  const compare=m.selected?`<label class="market-label">Phim đối chiếu <select id="market-film">${m.ranked.map(f=>`<option value="${esc(f.film_id)}" ${f.film_id===m.selected.film_id?'selected':''}>${esc(f.title)}</option>`).join('')}</select></label><div class="market-comparison"><div><small>Doanh thu ghi nhận</small><strong>${money(m.selected.gross.revenue_vnd)}</strong><small>${date(m.selected.gross.as_of)} · ${source(m.selected.gross)}</small></div><div><small>Vị trí trong nhóm</small><strong>${m.position}/${m.ranked.length}</strong><small>Chỉ phim có doanh thu</small></div><div><small>Trung vị các phim còn lại</small><strong>${money(m.peer?.median)}</strong><small>${m.peer?.covered||0} phim có số liệu</small></div></div>`:no;
  const benchmark=panel('Revenue Benchmarking',compare+dataTable(['Phim','Ra rạp','Doanh thu','Mốc / nguồn'],m.ranked.slice(0,10).map(f=>[film(f),date(f.release_date_vn),money(f.gross.revenue_vnd),`${date(f.gross.as_of)}<small>${source(f.gross)}</small>`])),'Tổng tích lũy tại mốc công bố khác nhau, không phải doanh thu cuối kỳ đồng nhất.');
  const segment=(xs)=>dataTable(['Nhóm','Có doanh thu / phim','Tổng ghi nhận','Trung vị'],xs.slice(0,12).map(g=>[esc(g.label),`${g.covered}/${g.count}`,money(g.total),money(g.median)]));
  const age=panel('So sánh doanh thu cùng tuổi phim',dataTable(['Mốc','Phim đối chiếu','Trung vị mẫu','Số phim'],m.age.map(a=>[`Ngày ${a.offset+1}`,a.selected?`${money(a.selected.row.revenue_vnd)}<small>${date(a.selected.row.as_of)} · ${source(a.selected.row)}</small>`:'—',money(a.median),num(a.entries.length)])),'Chỉ dùng mốc tích lũy đã xác minh đúng ngày thứ 3/7/30 từ ngày ra rạp. Không nội suy. Đây không phải doanh thu cuối tuần mở màn (opening weekend); dữ liệu hiện chưa có kỳ đó được xác minh riêng.');
  return `<div class="market-intro"><div><strong>Competitive &amp; Market Intelligence</strong><small>Việt Nam · ${date(m.today)}</small></div></div><div class="split market-split">${calendar}${clash}</div><div class="market-filters"><label>Năm phát hành VN <select id="market-year">${options(m.years,m.year)}</select></label><label>Thể loại <select id="market-genre"><option value="">Tất cả</option>${options(m.genreOptions,m.genre)}</select></label></div><div class="cards market-cards">${metric('Phim trong nhóm',num(m.summary.count),'Theo ngày ra rạp VN')}${metric('Tổng doanh thu ghi nhận',m.summary.total==null?'—':table.money(m.summary.total),`${m.summary.covered} phim có số liệu`)}${metric('Trung vị doanh thu',m.summary.median==null?'—':table.money(m.summary.median),'Không tính phim thiếu số liệu')}${metric('Trung bình doanh thu',m.summary.mean==null?'—':table.money(m.summary.mean),'Không phải toàn thị trường')}</div>${benchmark}${age}<div class="split market-split">${panel('Nhà phát hành · theo tổng ghi nhận',segment(m.distributors),'Nhóm theo tên nhà phát hành ghi nhận; nhiều tên trên một bản ghi được giữ chung, không phân bổ doanh thu.')}${panel('Thể loại · toàn năm',segment(m.genres),'Một phim có thể thuộc nhiều thể loại; không cộng các nhóm thành tổng thị trường.')}</div><p class="muted">Mẫu FilmOS, không phải toàn thị trường. Các phim thiếu ngày ra rạp hoặc dữ liệu doanh thu không được suy đoán. Không tính lợi nhuận, ROI hay thị phần từ doanh thu phòng vé.</p>`;
 }
 return {model,render,day,median,stats};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=FilmMarket;
