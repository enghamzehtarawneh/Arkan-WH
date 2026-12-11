/* معاينة شاشة الأصناف والمخزون — Vanilla JS بلا مكتبات. لا تتصل بالخادم ولا تكتب في قاعدة البيانات. */
(function () {
  'use strict';
  const D = window.PREVIEW_DATA;
  const $ = (s, el) => (el || document).querySelector(s);
  const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const qty = v => Number(v || 0).toLocaleString('en-US', { maximumFractionDigits: 3 });
  const money = v => Number(v || 0).toLocaleString('en-US', { minimumFractionDigits: D.decimals, maximumFractionDigits: D.decimals });
  const ic = (id, cls) => '<svg class="ic' + (cls ? ' ' + cls : '') + '" aria-hidden="true"><use href="#i-' + id + '"/></svg>';

  /* نفس منطق النظام: تحت حد الطلب = min_qty > 0 و qty <= min_qty، ونافد = qty <= 0 */
  const status = x => x.qty <= 0 ? 'out' : (x.min_qty > 0 && x.qty <= x.min_qty ? 'low' : 'ok');
  const ST = { ok: { t: 'متوفر', i: 'ok' }, low: { t: 'قرب النفاد', i: 'warn' }, out: { t: 'نافد', i: 'bad' } };
  const badge = s => '<span class="st ' + s + '">' + ic(ST[s].i) + ST[s].t + '</span>';
  const loc = l => l ? '<span class="loc">' + ic('pin') + esc(l) + '</span>' : '<span class="muted">—</span>';
  const gaugePct = x => { const top = Math.max(x.max_qty || 0, (x.min_qty || 0) * 2, x.qty, 1); return Math.max(0, Math.min(100, x.qty / top * 100)); };

  const items = D.items.map(x => Object.assign({}, x, { st: status(x) }));
  const state = { q: '', cat: '', st: 'all', stk: false, sort: 'st', dir: 1 }; /* الحرج أولاً */

  /* ---------- الوضع الداكن ---------- */
  const themeBtn = $('#theme-btn');
  const applyTheme = t => {
    document.documentElement.dataset.theme = t;
    themeBtn.setAttribute('aria-pressed', t === 'dark');
    themeBtn.setAttribute('aria-label', t === 'dark' ? 'الوضع الفاتح' : 'الوضع الداكن');
    themeBtn.innerHTML = ic(t === 'dark' ? 'sun' : 'moon');
  };
  const urlTheme = new URLSearchParams(location.search).get('theme');
  let theme = urlTheme || (function () { try { return localStorage.getItem('arkan-preview-theme'); } catch (e) { return null; } })() || 'light';
  applyTheme(theme);
  themeBtn.onclick = () => { theme = theme === 'dark' ? 'light' : 'dark'; applyTheme(theme); try { localStorage.setItem('arkan-preview-theme', theme); } catch (e) { } };

  /* ---------- القائمة الجانبية على الجوال ---------- */
  const side = $('#side'), scrim = $('#scrim'), menuBtn = $('#menu-btn');
  const setMenu = open => { side.classList.toggle('open', open); scrim.hidden = !open; menuBtn.setAttribute('aria-expanded', open); if (open) $('a', side).focus(); };
  menuBtn.onclick = () => setMenu(!side.classList.contains('open'));
  scrim.onclick = () => setMenu(false);

  /* ---------- المؤشرات والتنبيه الحرج ---------- */
  function renderKpis() {
    const low = items.filter(x => x.st === 'low').length, out = items.filter(x => x.st === 'out').length;
    const locs = new Set(items.map(x => x.location).filter(Boolean)).size;
    const val = items.reduce((a, x) => a + (x.value || 0), 0);
    $('#kpis').innerHTML =
      '<div class="kpi"><div class="t">الأصناف الفعالة</div><div class="v">' + items.length + '</div><div class="s">في ' + new Set(items.map(x => x.category)).size + ' فئة</div></div>' +
      '<div class="kpi"><div class="t">عدد المواقع</div><div class="v">' + locs + '</div><div class="s">رف وعلبة ومنطقة</div></div>' +
      '<button type="button" class="kpi warn" data-st="low"><div class="t">' + ic('warn') + ' قرب النفاد</div><div class="v">' + low + '</div><div class="s">تحت حد الطلب، تحتاج طلب شراء</div></button>' +
      '<div class="kpi"><div class="t">قيمة الرصيد</div><div class="v">' + Math.round(val).toLocaleString('en-US') + '</div><div class="s">' + esc(D.currency) + '، بتكلفة FIFO</div></div>';
    $$('#kpis [data-st]').forEach(b => b.onclick = () => setStatus(b.dataset.st));
    const crit = $('#crit');
    if (out) {
      const names = items.filter(x => x.st === 'out').map(x => '<span class="pn ltr">' + esc(x.part_no) + '</span> ' + esc(x.name)).join('، ');
      crit.innerHTML = ic('bad') + '<div class="grow"><b>' + out + ' صنف نافد</b> و' + low + ' قرب النفاد. ' + names + '</div><button class="btn sm" type="button" id="crit-go">عرض الأصناف النافدة</button>';
      crit.hidden = false;
      $('#crit-go').onclick = () => setStatus('out');
    }
  }

  /* ---------- الفلاتر ---------- */
  const cats = [...new Set(items.map(x => x.category))].sort((a, b) => a.localeCompare(b, 'ar'));
  $('#f-cat').innerHTML = '<option value="">كل الفئات</option>' + cats.map(c => '<option>' + esc(c) + '</option>').join('');
  $('#fm-cat').innerHTML = '<option value="">—</option>' + D.categories.map(c => '<option value="' + c.id + '">' + esc(c.name) + '</option>').join('');
  function renderSeg() {
    const cnt = k => k === 'all' ? items.length : items.filter(x => x.st === k).length;
    $('#f-st').innerHTML = [['all', 'الكل', ''], ['ok', 'متوفر', 'ok'], ['low', 'قرب النفاد', 'warn'], ['out', 'نافد', 'bad']].map(([k, t, i]) =>
      '<button type="button" role="radio" data-k="' + k + '" aria-checked="' + (state.st === k) + '" tabindex="' + (state.st === k ? 0 : -1) + '">' + (i ? ic(i) : '') + t + ' <span class="n">' + cnt(k) + '</span></button>').join('');
    $$('#f-st button').forEach(b => {
      b.onclick = () => setStatus(b.dataset.k);
      b.onkeydown = e => { const L = $$('#f-st button'), i = L.indexOf(b);
        const step = e.key === 'ArrowLeft' ? 1 : e.key === 'ArrowRight' ? -1 : 0; /* RTL: اليسار = التالي */
        if (step) { e.preventDefault(); const n = L[(i + step + L.length) % L.length]; setStatus(n.dataset.k); $('#f-st [data-k="' + n.dataset.k + '"]').focus(); } };
    });
  }
  function setStatus(k) { state.st = k; renderSeg(); render(); }
  let t0; $('#f-q').oninput = e => { clearTimeout(t0); t0 = setTimeout(() => { state.q = e.target.value; render(); }, 200); };
  $('#f-cat').onchange = e => { state.cat = e.target.value; render(); };
  $('#f-stk').onchange = e => { state.stk = e.target.checked; render(); };
  $('#clear-f').onclick = () => { Object.assign(state, { q: '', cat: '', st: 'all', stk: false }); $('#f-q').value = ''; $('#f-cat').value = ''; $('#f-stk').checked = false; renderSeg(); render(); };

  const norm = s => String(s || '').toLowerCase().replace(/[\s\-_./]/g, '');
  function filtered() {
    const t = norm(state.q);
    const r = items.filter(x => (!t || [x.part_no, x.alt_part_nos, x.oem_ref, x.name, x.name_en, x.brand, x.models, x.location, x.category].some(v => norm(v).includes(t))) &&
      (!state.cat || x.category === state.cat) && (state.st === 'all' || x.st === state.st) && (!state.stk || x.qty > 0));
    const k = state.sort, d = state.dir, ord = { out: 0, low: 1, ok: 2 };
    return r.sort((a, b) => k === 'st' ? (ord[a.st] - ord[b.st]) * d || a.part_no.localeCompare(b.part_no) :
      typeof a[k] === 'number' ? (a[k] - b[k]) * d : String(a[k] || '').localeCompare(String(b[k] || ''), 'ar', { numeric: true }) * d);
  }

  /* ---------- الجدول ---------- */
  const COLS = [
    { k: 'st', t: 'الحالة' }, { k: 'part_no', t: 'رقم القطعة' }, { k: 'name', t: 'الصنف والماركة' },
    { k: 'category', t: 'الفئة' }, { k: 'location', t: 'الموقع' }, { k: 'qty', t: 'الرصيد', n: 1 }, { k: 'min_qty', t: 'حد الطلب', n: 1 },
    { k: 'group_qty', t: 'رصيد البدائل', n: 1, nos: 1 }, { k: 'avg_cost', t: 'متوسط التكلفة', n: 1 }, { k: 'value', t: 'القيمة', n: 1 }];
  function renderHead() {
    $('#thead').innerHTML = COLS.map(c => '<th scope="col"' + (c.n ? ' class="n"' : '') + (state.sort === c.k ? ' aria-sort="' + (state.dir > 0 ? 'ascending' : 'descending') + '"' : '') + '>' +
      (c.nos ? '<span class="plain">' + c.t + '</span>' : '<button type="button" class="sort" data-k="' + c.k + '">' + c.t + ic('sort') + '</button>') + '</th>').join('');
    $$('#thead .sort').forEach(b => b.onclick = () => { const k = b.dataset.k; state.dir = state.sort === k ? -state.dir : 1; state.sort = k; renderHead(); render(); $('#thead [data-k="' + k + '"]').focus(); });
  }
  function row(x) {
    return '<tr class="st-' + x.st + '" data-id="' + x.id + '">' +
      '<td>' + badge(x.st) + '</td>' +
      '<td><button type="button" class="row-btn ltr" data-open="' + x.id + '" aria-label="تفاصيل ' + esc(x.part_no) + '">' + esc(x.part_no) + '</button></td>' +
      '<td class="c-name"><span class="name">' + esc(x.name) + '</span>' + (x.oem_ref ? ' <span class="tag">بديل <span class="ltr">' + esc(x.oem_ref) + '</span></span>' : '') + '<span class="sub"><bdi>' + esc(x.name_en) + '</bdi>' + (x.brand ? ' · <bdi>' + esc(x.brand) + '</bdi>' : '') + '</span></td>' +
      '<td class="c-cat">' + esc(x.category) + '</td>' +
      '<td>' + loc(x.location) + '</td>' +
      '<td class="n"><span class="qty">' + qty(x.qty) + '</span> <span class="muted">' + esc(x.unit) + '</span><span class="gauge" aria-hidden="true"><i data-w="' + gaugePct(x).toFixed(0) + '"></i></span></td>' +
      '<td class="n num">' + qty(x.min_qty) + '</td>' +
      '<td class="n num">' + (x.group_count > 1 ? qty(x.group_qty) : '<span class="muted">—</span>') + '</td>' +
      '<td class="n num">' + money(x.avg_cost) + '</td>' +
      '<td class="n num">' + money(x.value) + '</td></tr>';
  }
  function card(x) {
    return '<li class="icard st-' + x.st + '"><button type="button" class="open" data-open="' + x.id + '">' +
      '<span class="r1"><span class="pn">' + esc(x.part_no) + '</span>' + badge(x.st) + '</span>' +
      '<span class="nm">' + esc(x.name) + '</span>' +
      '<span class="r3"><span class="q">' + qty(x.qty) + ' <small>' + esc(x.unit) + ' · حد الطلب ' + qty(x.min_qty) + '</small></span>' + loc(x.location) + '</span>' +
      '<span class="meta">' + (x.brand ? '<span class="ltr">' + esc(x.brand) + '</span> · ' : '') + esc(x.category) + (x.oem_ref ? ' <span class="tag">بديل ' + esc(x.oem_ref) + '</span>' : '') + '</span>' +
      '</button></li>';
  }
  function render() {
    const r = filtered();
    $('#tbody').innerHTML = r.map(row).join('');
    $('#cards').innerHTML = r.map(card).join('');
    $('#empty').hidden = r.length > 0;
    sizeBars($('#tbody'));
    $('#count').textContent = 'المعروض ' + r.length + ' من ' + items.length + ' صنف';
    $$('[data-open]').forEach(b => b.onclick = e => { e.stopPropagation(); openDetail(+b.dataset.open, b); });
    $$('#tbody tr').forEach(tr => tr.onclick = () => openDetail(+tr.dataset.id, $('[data-open]', tr)));
  }

  /* CSP بلا unsafe-inline: الأبعاد تُضبط عبر CSSOM لا عبر style="" */
  function sizeBars(root) { $$('[data-w]', root).forEach(i => i.style.width = i.dataset.w + '%'); $$('[data-pos]', root).forEach(b => b.style.insetInlineStart = b.dataset.pos + '%'); }

  /* ---------- الأدراج ---------- */
  let lastFocus = null;
  function openDrawer(el, opener) {
    lastFocus = opener || document.activeElement; el.hidden = false;
    const f = $('[data-close]', el); setTimeout(() => (($('input', el) && el.id === 'form-dlg') ? $('input', el) : f).focus(), 30);
  }
  function closeDrawer(el) { el.hidden = true; if (lastFocus) lastFocus.focus(); }
  $$('.drawer').forEach(d => {
    $$('[data-close]', d).forEach(b => b.onclick = () => closeDrawer(d));
    d.addEventListener('keydown', e => {
      if (e.key === 'Escape') closeDrawer(d);
      if (e.key === 'Tab') { const f = $$('button, input, select, a[href]', d).filter(x => !x.disabled && x.offsetParent !== null); if (!f.length) return;
        if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); } else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); } }
    });
  });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && side.classList.contains('open')) setMenu(false); });

  function openDetail(id, opener) {
    const x = items.find(i => i.id === id); if (!x) return;
    $('#d-title').innerHTML = '<span class="pn ltr">' + esc(x.part_no) + '</span> — ' + esc(x.name);
    const top = Math.max(x.max_qty || 0, (x.min_qty || 0) * 2, x.qty, 1);
    const alts = x.group_count > 1 ? items.filter(i => i.id !== x.id && (i.oem_ref === x.part_no || (x.oem_ref && (i.part_no === x.oem_ref || i.oem_ref === x.oem_ref)))) : [];
    $('#d-body').innerHTML =
      '<div>' + badge(x.st) + '</div>' +
      '<div><div class="big-q"><span class="v">' + qty(x.qty) + '</span><span class="muted">' + esc(x.unit) + ' في المستودع</span></div>' +
      '<div class="bar ' + x.st + '" role="img" aria-label="الرصيد ' + qty(x.qty) + ' من حد أعلى ' + qty(x.max_qty) + '، حد الطلب ' + qty(x.min_qty) + '"><i data-w="' + (x.qty / top * 100).toFixed(0) + '"></i>' +
      (x.min_qty ? '<b data-pos="' + (x.min_qty / top * 100).toFixed(0) + '"></b>' : '') + '</div>' +
      '<div class="bar-l"><span>0</span><span>حد الطلب ' + qty(x.min_qty) + '</span><span>الحد الأعلى ' + qty(x.max_qty) + '</span></div></div>' +
      '<dl class="kv">' +
      '<dt>الموقع</dt><dd>' + loc(x.location) + '</dd>' +
      '<dt>الاسم بالإنجليزية</dt><dd><bdi>' + esc(x.name_en || '—') + '</bdi></dd>' +
      '<dt>الماركة</dt><dd>' + esc(x.brand || '—') + '</dd>' +
      '<dt>الفئة</dt><dd>' + esc(x.category) + '</dd>' +
      '<dt>الموديلات</dt><dd><bdi>' + esc(x.models || '—') + '</bdi></dd>' +
      (x.oem_ref ? '<dt>بديل للرقم</dt><dd><bdi class="pn">' + esc(x.oem_ref) + '</bdi></dd>' : '') +
      (x.group_count > 1 ? '<dt>رصيد البدائل</dt><dd><span class="num">' + qty(x.group_qty) + '</span> ' + esc(x.unit) + ' في ' + x.group_count + ' أرقام</dd>' : '') +
      '<dt>متوسط التكلفة</dt><dd><span class="num">' + money(x.avg_cost) + '</span> ' + esc(D.currency) + '</dd>' +
      '<dt>القيمة</dt><dd><span class="num">' + money(x.value) + '</span> ' + esc(D.currency) + '</dd></dl>' +
      (alts.length ? '<div><h3 class="h3">البدائل المتوفرة</h3><ul class="alts">' + alts.map(a => '<li><bdi class="pn">' + esc(a.part_no) + '</bdi><span>' + esc(a.brand) + '</span><span><b class="num">' + qty(a.qty) + '</b> ' + esc(a.unit) + '</span>' + loc(a.location) + '</li>').join('') + '</ul></div>' : '') +
      '<div class="d-actions"><button class="btn" type="button" data-demo>' + ic('out') + 'صرف</button><button class="btn" type="button" data-demo>' + ic('cart') + 'طلب شراء</button><button class="btn" type="button" data-demo>' + ic('clip') + 'بطاقة الحركة</button></div>';
    sizeBars($('#d-body'));
    $$('#d-body [data-demo]').forEach(b => b.onclick = () => toast('معاينة فقط: هذا الزر يفتح الشاشة الحقيقية في النظام.'));
    openDrawer($('#detail'), opener);
  }

  /* ---------- نموذج الإضافة مع التحقق ---------- */
  const fm = $('#fm');
  const LOC_RE = /^[A-Za-z]{1,4}(-\d{1,3}){1,3}$/;
  const rules = {
    'fm-pn': v => !v.trim() ? 'رقم القطعة مطلوب.' : items.some(x => x.part_no.toLowerCase() === v.trim().toLowerCase()) ? 'هذا الرقم مسجّل مسبقاً لصنف آخر.' : '',
    'fm-name': v => !v.trim() ? 'اسم الصنف مطلوب.' : '',
    'fm-loc': v => v.trim() && !LOC_RE.test(v.trim()) ? 'صيغة الموقع غير صحيحة. اكتبها مثل A-1-1.' : '',
    'fm-min': v => v !== '' && Number(v) < 0 ? 'لا يقبل حد الطلب قيمة سالبة.' : '',
    'fm-max': v => { const mn = Number($('#fm-min').value || 0); return v !== '' && Number(v) < 0 ? 'لا يقبل الحد الأعلى قيمة سالبة.' : Number(v) > 0 && Number(v) < mn ? 'يجب أن يكون الحد الأعلى أكبر من حد الطلب أو مساوياً له.' : ''; }
  };
  const labelOf = id => $('label[for="' + id + '"]').childNodes[0].textContent.trim();
  function check(id) {
    const el = $('#' + id), msg = rules[id](el.value), e = $('#' + id + '-e');
    el.setAttribute('aria-invalid', msg ? 'true' : 'false'); if (e) e.textContent = msg ? 'خطأ: ' + msg : ''; return msg;
  }
  Object.keys(rules).forEach(id => { const el = $('#' + id); el.addEventListener('blur', () => check(id)); el.addEventListener('input', () => { if (el.getAttribute('aria-invalid') === 'true') check(id); }); });
  fm.onsubmit = e => {
    e.preventDefault();
    const errs = Object.keys(rules).map(id => [id, check(id)]).filter(x => x[1]);
    const sum = $('#err-sum');
    if (errs.length) {
      sum.innerHTML = '<h3>صحّح الحقول التالية قبل الحفظ (' + errs.length + ')</h3><ul>' + errs.map(([id, m]) => '<li><a href="#' + id + '" data-f="' + id + '">' + esc(labelOf(id)) + ': ' + esc(m) + '</a></li>').join('') + '</ul>';
      sum.hidden = false; sum.focus();
      $$('a[data-f]', sum).forEach(a => a.onclick = ev => { ev.preventDefault(); $('#' + a.dataset.f).focus(); });
      return;
    }
    sum.hidden = true; const b = $('#fm-save'); b.disabled = true; b.textContent = 'جارٍ الحفظ…';
    setTimeout(() => { b.disabled = false; b.textContent = 'حفظ الصنف'; closeDrawer($('#form-dlg')); toast('تم التحقق بنجاح (معاينة: لم يُحفظ شيء).'); }, 600);
  };
  $('#btn-add').onclick = e => { fm.reset(); $('#err-sum').hidden = true; $$('[aria-invalid]', fm).forEach(x => x.removeAttribute('aria-invalid')); $$('.fe', fm).forEach(x => x.textContent = ''); openDrawer($('#form-dlg'), e.currentTarget); };
  $('#btn-x').onclick = () => toast('معاينة فقط: التصدير يعمل في النظام الحقيقي.');
  $('#btn-p').onclick = () => window.print();

  let tt; function toast(m) { const t = $('#toast'); t.textContent = m; t.hidden = false; clearTimeout(tt); tt = setTimeout(() => t.hidden = true, 2600); }

  renderKpis(); renderSeg(); renderHead(); render();

  /* فتح مباشر للقطات الشاشة: ?open=form أو ?open=<part_no> */
  const o = new URLSearchParams(location.search).get('open');
  if (o === 'form') { $('#btn-add').click(); }
  else if (o) { const x = items.find(i => i.part_no === o); if (x) openDetail(x.id); }
})();
