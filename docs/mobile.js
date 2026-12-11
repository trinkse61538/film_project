/* Responsive menu: desktop navigation unchanged; no dependency on the data loader. */
(()=>{
 const sidebar=document.getElementById('site-sidebar'),button=document.getElementById('mobile-menu'),nav=document.getElementById('nav');
 if(!sidebar||!button||!nav)return;
 const media=window.matchMedia('(max-width: 850px)');
 const close=()=>{sidebar.classList.remove('mobile-open');button.setAttribute('aria-expanded','false')};
 const adapt=()=>{button.hidden=!media.matches;close()};
 button.addEventListener('click',()=>{const open=!sidebar.classList.contains('mobile-open');sidebar.classList.toggle('mobile-open',open);button.setAttribute('aria-expanded',String(open))});
 nav.addEventListener('click',e=>{if(media.matches&&e.target.closest('button[data-tab]'))close()});
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&sidebar.classList.contains('mobile-open')){close();button.focus()}});
 if(media.addEventListener)media.addEventListener('change',adapt);else media.addListener(adapt);
 sidebar.classList.add('mobile-ready');adapt();
})();
