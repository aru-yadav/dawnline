document.getElementById('theme')?.addEventListener('click',()=>{const t=document.documentElement.dataset.theme==='dark'?'light':'dark';document.documentElement.dataset.theme=t;localStorage.theme=t});
document.querySelectorAll('.filters button').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('.filters button').forEach(x=>x.classList.toggle('on',x===b));document.body.classList.toggle('vonly',b.dataset.f==='v')}));
const q=document.getElementById('q');
if(q){let idx=[];fetch('search.json').then(r=>r.json()).then(d=>{idx=d;run()});
const esc=s=>s.replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function run(){const t=q.value.trim().toLowerCase().split(/\s+/).filter(Boolean);const res=document.getElementById('res');
if(!t.length){res.innerHTML='';document.getElementById('n').textContent=idx.length+' stories in the archive';return}
const hits=idx.filter(x=>t.every(w=>(x.h+' '+x.t+' '+x.s).toLowerCase().includes(w))).slice(0,100);
document.getElementById('n').textContent=hits.length+' result'+(hits.length===1?'':'s');
res.innerHTML=hits.map(x=>`<li><small>${esc(x.d)} · ${esc(x.s)} · <span class="badge ${x.b}">${x.b==='v'?'Verified':x.b==='s'?'Single source':'Disputed'}</span></small><br><a href="e/${esc(x.d)}.html#${encodeURIComponent(x.id)}"><b>${esc(x.h)}</b></a><br>${esc(x.t)}</li>`).join('')}
q.addEventListener('input',run)}
