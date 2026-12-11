const $ = s => document.querySelector(s);
const api = (p, opt) => fetch(p, opt).then(r => r.json());

// ---------- вкладки ----------
document.querySelectorAll('nav button').forEach(b => {
  b.onclick = () => {
    document.querySelectorAll('nav button').forEach(x => x.classList.remove('active'));
    document.querySelectorAll('.tab').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    document.getElementById('tab-' + b.dataset.tab).classList.add('active');
    if (b.dataset.tab === 'hoz') loadMonitor('хоз.товары');
    if (b.dataset.tab === 'hook') loadMonitor('кальяны');
  };
});

// ---------- утилиты ----------
function toast(msg){
  const t = $('#toast'); t.textContent = msg; t.hidden = false;
  clearTimeout(t._t); t._t = setTimeout(() => t.hidden = true, 2000);
}

function cardHTML(r){
  const tag = r.tag || 'ok';
  const sellBtn = r.id
    ? `<button class="sell" data-id="${r.id}" data-name="${esc(r.name)}" data-max="${r.qty||0}" ${(!r.qty)?'disabled':''}>Продать</button>`
    : '';
  return `<div class="card ${tag}">
    <div class="info">
      <div class="name">${esc(r.name||'—')}</div>
      <div class="sub">${esc(r.status || r.brand || r.category || '')}</div>
    </div>
    <div class="qty">${r.qty ?? ''}</div>
    ${sellBtn}
  </div>`;
}
function esc(s){return String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}

// ---------- склад ----------
let ALL = [];
async function loadStock(){
  const data = await api('/api/items');
  ALL = data.items || [];
  // категории
  const cats = ['Все категории', ...new Set(ALL.map(r => r.category).filter(Boolean))];
  const sel = $('#cat'); const cur = sel.value || 'Все категории';
  sel.innerHTML = cats.map(c => `<option ${c===cur?'selected':''}>${esc(c)}</option>`).join('');
  // datalist для формы
  $('#cats').innerHTML = cats.slice(1).map(c=>`<option value="${esc(c)}">`).join('');
  render();
}
function render(){
  const q = ($('#search').value || '').toLowerCase();
  const cat = $('#cat').value;
  const list = ALL.filter(r =>
    (cat === 'Все категории' || r.category === cat) &&
    (!q || (r.name||'').toLowerCase().includes(q))
  );
  $('#stock-list').innerHTML = list.map(cardHTML).join('') ||
    '<p style="color:var(--muted);text-align:center;padding:30px">Пусто</p>';
}
$('#search').oninput = render;
$('#cat').onchange = render;

// ---------- продажа (делегирование) ----------
$('#stock-list').addEventListener('click', async e => {
  const btn = e.target.closest('.sell');
  if (!btn) return;
  const id = +btn.dataset.id;
  const max = +btn.dataset.max;
  const n = prompt(`Сколько продать «${btn.dataset.name}»?`, max);
  if (!n) return;
  const r = await api('/api/sell', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({id, qty:+n})
  });
  if (r.ok){ toast(`Продано: ${r.sold}`); loadStock(); }
  else toast('Ошибка: ' + (r.error||'?'));
});

// ---------- добавление ----------
$('#add-btn').onclick = () => {
  $('#f-name').value = ''; $('#f-cat').value = ''; $('#f-qty').value = 1;
  $('#f-exp').value = ''; $('#f-err').textContent = '';
  $('#add-dialog').showModal();
};
// авто-формат даты
$('#f-exp').addEventListener('input', e => {
  let d = e.target.value.replace(/\D/g,'').slice(0,8);
  let out = d;
  if (d.length > 4) out = d.slice(0,2)+'.'+d.slice(2,4)+'.'+d.slice(4);
  else if (d.length > 2) out = d.slice(0,2)+'.'+d.slice(2);
  e.target.value = out;
});
$('#add-dialog').addEventListener('close', async () => {
  if ($('#add-dialog').returnValue !== 'default') return;
  const name = $('#f-name').value.trim();
  const cat = $('#f-cat').value.trim();
  const qty = +$('#f-qty').value;
  const exp = $('#f-exp').value.trim();
  if (!name || !cat || !qty || !exp){ $('#f-err').textContent='Заполните все поля'; return; }
  const r = await api('/api/items', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({name, category:cat, qty, expiry:exp})
  });
  if (r.ok){ toast('Добавлено'); loadStock(); }
  else {
    $('#f-err').textContent = 'Ошибка: ' + (r.error||'?');
    // откроем обратно, если ошибка
    setTimeout(()=>$('#add-dialog').showModal(), 0);
  }
});

// ---------- мониторинг (хоз/кальяны) ----------
async function loadMonitor(section){
  const r = await api('/api/monitor/' + encodeURIComponent(section));
  const el = section === 'кальяны' ? $('#hook-list') : $('#hoz-list');
  if (!r.items){ el.innerHTML = '<p style="color:var(--muted)">Ошибка загрузки</p>'; return; }
  el.innerHTML = r.items.map(x => cardHTML({
    id: 0, name: (x.brand ? x.brand + ' — ' : '') + x.name,
    qty: x.qty, status: 'Ед.: ' + (x.unit||'шт'), tag:'ok'
  })).join('') || '<p style="color:var(--muted);text-align:center;padding:30px">Пусто</p>';
}

// ---------- PWA ----------
let deferredPrompt = null;
window.addEventListener('beforeinstallprompt', e => {
  e.preventDefault(); deferredPrompt = e; $('#install').hidden = false;
});
$('#install').onclick = async () => {
  if (!deferredPrompt) return;
  deferredPrompt.prompt();
  await deferredPrompt.userChoice;
  deferredPrompt = null; $('#install').hidden = true;
};
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/service-worker.js').catch(console.error);
}

// ---------- старт ----------
loadStock();