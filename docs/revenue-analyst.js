/* Shared read-only revenue analysis, usable in Worker and static dashboard. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.FilmAnalyst=api;})(globalThis,()=>{
 const arr=x=>Array.isArray(x)?x:[], str=x=>String(x??'').trim();
 const norm=x=>str(x).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/đ/g,'d');
 const labels={'boxofficevietnam.com':'Box Office Vietnam','cinematone.info':'Cinematone','doanhthuphim.vn':'DoanhThuPhim','thanhnien.vn':'Thanh Niên','vnexpress.net':'VnExpress','tuoitre.vn':'Tuổi Trẻ','dantri.com.vn':'Dân trí','vietnamnet.vn':'Vietnamnet','tienphong.vn':'Tiền Phong','vietnamfinance.vn':'VietnamFinance','sggp.org.vn':'SGGP'};
 function host(url){try{const u=new URL(url);if(!['https:','http:'].includes(u.protocol)||u.username||u.password||!u.hostname)return '';return u.hostname.toLowerCase().replace(/^www\./,'').replace(/^v1\.boxofficevietnam\.com$/,'boxofficevietnam.com');}catch{return '';}}
 const sourceName=h=>labels[h]||h;
 const date=s=>/^\d{4}-\d{2}-\d{2}$/.test(str(s))&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s;
 function valid(r){return !!(r&&r.film_id&&r.scope==='VN'&&r.revenue_period==='total'&&date(r.as_of)&&host(r.source_url)&&/^\d+$/.test(str(r.revenue_vnd))&&Number.isSafeInteger(Number(r.revenue_vnd)));}
 const compare=(a,b)=>str(a.as_of).localeCompare(str(b.as_of))||(Date.parse(a.captured_at)||0)-(Date.parse(b.captured_at)||0);
 const fingerprint=r=>[r.film_id,str(r.source_url).replace(/\/$/,''),r.as_of,Number(r.revenue_vnd)].join('\0');
 function dataset(db,films=arr(db.films)){
  const fs=new Map(films.filter(f=>f.film_id).map(f=>[f.film_id,f]));
  const main=arr(db.box_office).filter(r=>valid(r)&&fs.has(r.film_id)).map(r=>({...r,origin:'BOX_OFFICE',host:host(r.source_url)}));
  const fingerprints=new Set(main.map(fingerprint));
  const evidence=arr(db.revenue_evidence).filter(r=>r.status==='verified'&&valid(r)&&fs.has(r.film_id)&&['','VND'].includes(str(r.currency).toUpperCase())).map(r=>({...r,origin:'REVENUE_EVIDENCE',host:host(r.source_url)}));
  const all=[...main,...evidence.filter(r=>!fingerprints.has(fingerprint(r)))];
  const groups=new Map();for(const r of all){if(!groups.has(r.film_id))groups.set(r.film_id,new Map());const m=groups.get(r.film_id),old=m.get(r.host);if(!old||compare(r,old)>0)m.set(r.host,r);}
  return {fs,main,evidence,all,groups,fingerprints};
 }
 function analyze(db,p={},films=arr(db.films)){
  const d=dataset(db,films),view=p.analysis_view||'film_sources',allowed=new Set(arr(p.analysis_sources)),srcOK=r=>!allowed.size||allowed.has(r.host),rows=[];
  const {fs,main,evidence,groups}=d;const film=id=>fs.get(id);
  const base=id=>({film_id:id,title:film(id)?.title||id,release_year:film(id)?.release_year||''});
  const states=new Map(arr(db.revenue_lifecycle_states).map(r=>[r.film_id,r.status]));
  if(view==='film_sources')for(const [id,m] of groups){const rs=[...m.values()].filter(srcOK);if(rs.length<(p.analysis_min_sources??2)||allowed.size&&rs.length!==allowed.size)continue;const ns=rs.map(r=>Number(r.revenue_vnd)),min=Math.min(...ns),max=Math.max(...ns),gap=max-min;const row={...base(id),sources:rs,source_count:rs.length,gap_vnd:gap,gap_pct:min>0?100*gap/min:gap===0?0:null,same_date:new Set(rs.map(r=>r.as_of)).size===1};if(p.analysis_different&&gap===0)continue;rows.push(row);}
  if(view==='source_stats'){const g=new Map();for(const [id,m] of groups)for(const r of m.values())if(srcOK(r)){if(!g.has(r.host))g.set(r.host,{title:sourceName(r.host),host:r.host,film_count:0});g.get(r.host).film_count++;}rows.push(...g.values());}
  if(view==='history_changes'){
   const by=new Map();for(const r of main){if(!srcOK(r)||r.host==='boxofficevietnam.com'&&!(r.source_url.includes('v1.boxofficevietnam.com')?/^bov149(?:v1|hist):/.test(r.snapshot_id||''):/^bov149:/.test(r.snapshot_id||'')))continue; // unverified legacy periods cannot be compared
    if(p.analysis_active&&!['live_watch','presale_candidate','live_candidate','cooling'].includes(states.get(r.film_id)))continue;
    const k=r.film_id+'\0'+str(r.source_url).replace(/\/$/,'');if(!by.has(k))by.set(k,[]);by.get(k).push(r);}
   const newest=new Map();for(const rs of by.values()){rs.sort((a,b)=>(Date.parse(b.captured_at)||0)-(Date.parse(a.captured_at)||0));const a=rs[0],at=Date.parse(a.captured_at);if(!Number.isFinite(at))continue;const b=rs.find(r=>Number.isFinite(Date.parse(r.captured_at))&&Date.parse(r.captured_at)<at);if(!b||a.as_of<b.as_of)continue;const diff=Number(a.revenue_vnd)-Number(b.revenue_vnd);const row={...base(a.film_id),sources:[a,b],change_vnd:diff,change_pct:Number(b.revenue_vnd)>0?100*diff/Number(b.revenue_vnd):null};const old=newest.get(a.film_id);if(!old||at>Date.parse(old.sources[0].captured_at))newest.set(a.film_id,row);}rows.push(...newest.values());
  }
  if(view==='verified_unimported'){const seen=new Set();for(const r of evidence.filter(srcOK)){const k=fingerprint(r);if(d.fingerprints.has(k)||seen.has(k))continue;seen.add(k);rows.push({...base(r.film_id),sources:[r],revenue_vnd:Number(r.revenue_vnd)});}}
  if(view==='lifecycle'){const ids=new Set(main.map(r=>r.film_id));for(const [id,status] of states){if(!fs.has(id)||status==='out_of_scope')continue;if(p.analysis_final==='not_final'&&(!ids.has(id)||status==='final_locked'))continue;if(p.analysis_final==='final'&&status!=='final_locked')continue;if(p.analysis_active&&!['live_watch','presale_candidate','live_candidate','cooling'].includes(status))continue;rows.push({...base(id),status,sources:[...(groups.get(id)?.values()||[])].filter(srcOK)});}}
  const key=p.analysis_measure||({film_sources:'gap_vnd',source_stats:'film_count',history_changes:'change_vnd',verified_unimported:'revenue_vnd',lifecycle:'title'}[view]);
  const filtered=rows.filter(r=>(p.analysis_min==null||Number.isFinite(r[key])&&(p.analysis_min_op==='gte'?r[key]>=p.analysis_min:r[key]>p.analysis_min))&&(p.analysis_max==null||Number.isFinite(r[key])&&(p.analysis_max_op==='lte'?r[key]<=p.analysis_max:r[key]<p.analysis_max)));
  filtered.sort((a,b)=>{const x=a[key],y=b[key];if(x==null)return y==null?str(a.title).localeCompare(str(b.title),'vi'):1;if(y==null)return -1;const delta=typeof x==='number'&&typeof y==='number'?x-y:str(x).localeCompare(str(y),'vi');return (p.sort_order==='asc'?delta:-delta)||str(a.title).localeCompare(str(b.title),'vi');});
  return {view,rows:filtered,film_count:new Set(filtered.map(r=>r.film_id).filter(Boolean)).size,hasEvidence:Array.isArray(db.revenue_evidence),hasLifecycle:Array.isArray(db.revenue_lifecycle_states),multi: [...groups.values()].filter(m=>m.size>1).length};
 }
 return {analyze,dataset,sourceName,host,valid};
});
