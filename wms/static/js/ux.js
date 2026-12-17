/* تجربة الاستخدام (بناء 1.0.0-20261211)
   الهوية والوضع الداكن، الشريط السفلي للهاتف، شريط المهام للمكتب، الساعة والتقويم التشغيلي،
   لوحة الأوامر Ctrl+K، مذكرة تسليم الوردية، زر الرجوع والمسار وحفظ المكان، تأكيد الحفظ،
   هيكل التحميل، التنقل بـ Enter في نموذج الزيوت، خطوط الاتجاه، تخصيص لوحة التحكم، وأدوات صغيرة.
   كل شيء هنا يُضاف فوق الصفحات الحالية دون تغيير منطقها. */
'use strict';
const UX = { cur: '', backFlag: false, trav: false, tasks: null, tTimer: null, clockT: null, calMonth: '', dash: null, lastRow: null, shiftShown: false, stack: [] };
const BARREL_L = 209;

(function applyTheme() { const t = store('wms_theme'); document.documentElement.dataset.theme = t === 'dark' ? 'dark' : 'light'; })();
const uxNarrow = () => matchMedia('(max-width: 640px)').matches;
const uxDesk = () => matchMedia('(min-width: 961px)').matches;
const uxTyping = e => { const t = e.target; return t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)); };
const uxKey = k => 'ux_' + k + '_' + (App.user ? App.user.id : 0);
const uxSep = () => App.lang === 'en' ? ', ' : '، ';
function uxLocale() { return App.lang === 'en' ? 'en-GB' : 'ar-JO-u-nu-latn'; }
function uxFmt(d, o) { try { return new Intl.DateTimeFormat(uxLocale(), o).format(d); } catch (e) { return d.toDateString(); } }
function uxHijri(d) { try { return new Intl.DateTimeFormat((App.lang === 'en' ? 'en' : 'ar') + '-u-ca-islamic-umalqura-nu-latn', { day: 'numeric', month: 'long', year: 'numeric' }).format(d); } catch (e) { return ''; } }
function uxMark(text, q) {
  const s = esc(text); if (!q) return s;
  const i = String(text).toLowerCase().indexOf(q.toLowerCase()); if (i < 0) return s;
  return esc(text.slice(0, i)) + '<mark>' + esc(text.slice(i, i + q.length)) + '</mark>' + esc(text.slice(i + q.length));
}
function uxClosePops(except) { $$('.rd-pop').forEach(p => { if (p !== except) p.remove(); }); $$('#rd-tb .on').forEach(b => b.classList.remove('on')); const c = $('.rd-cal'); if (c && c !== except) c.hidden = true; }

/* ================================================ الوضع الداكن */
function uxSetTheme(t) {
  document.documentElement.dataset.theme = t; store('wms_theme', t);
  const b = $('.rd-theme'); if (b) { b.innerHTML = icon(t === 'dark' ? 'spark' : 'eye', 20); b.title = t === 'dark' ? T('الوضع الفاتح') : T('الوضع الداكن'); b.setAttribute('aria-label', b.title); }
}
function uxToggleTheme() { uxSetTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'); }

/* ================================================ الهيكل: يُستدعى بعد buildShell */
function uxShell() {
  const tu = $('#top .top-user');
  if (tu && !$('.rd-theme', tu)) { const b = document.createElement('button'); b.type = 'button'; b.className = 'rd-theme'; tu.insertBefore(b, tu.firstChild); b.onclick = uxToggleTheme; }
  uxSetTheme(document.documentElement.dataset.theme || 'light');
  const um = $('#um');
  if (um && !$('[data-a=ux-theme]', um)) {
    const add = (a, ic, t, fn) => { const b = document.createElement('button'); b.dataset.a = a; b.innerHTML = icon(ic, 16) + esc(t); b.onclick = fn; um.insertBefore(b, $('[data-a=out]', um)); };
    add('ux-theme', 'eye', T('الوضع الداكن / الفاتح'), uxToggleTheme);
    add('ux-conv', 'drop', T('محوّل البراميل والعملات'), uxConverter);
    add('ux-keys', 'font', T('اختصارات لوحة المفاتيح'), uxShortcuts);
  }
  uxCompactWarn(); uxSearchBtn(); uxBnav(); uxClock(); uxTaskbar();
  $$('#topnav .tn-menu a').forEach(a => a.dataset.here = T('أنت هنا'));
  uxTasksLoad(); clearInterval(UX.tTimer); UX.tTimer = setInterval(() => { if (!document.hidden && App.user) uxTasksLoad(); }, 60000);
  if (!UX.shiftShown) { UX.shiftShown = true; setTimeout(uxShiftOnLogin, 900); }
}

/* تنبيهات النظام: سطر واحد يفتح التفاصيل (النص يبقى في الصفحة) */
function uxCompactWarn() {
  const w = $('#sys-warn'); if (!w || w.children.length < 2 || $('details', w)) return;
  const items = [...w.children].map(d => d.innerHTML);
  w.innerHTML = '<details><summary>' + icon('shield', 16) + '<span></span></summary>' + items.map(x => '<div>' + x + '</div>').join('') + '</details>' + (isAdmin() ? '<a class="go" href="#/settings"></a>' : '');
  w.classList.toggle('has-go', isAdmin());  // الرابط خارج <summary>: لا عناصر تفاعلية متداخلة
  $('summary span', w).textContent = T('{0} تنبيهات تحتاج انتباهك', items.length);
  const g = $('.go', w); if (g) g.textContent = T('فتح الإعدادات');
}
function uxSearchBtn() {
  const g = $('#top .gsearch'); if (!g || $('.rd-sbtn')) return;
  const a = document.createElement('a'); a.className = 'rd-sbtn'; a.href = '#/search'; a.setAttribute('aria-label', T('بحث')); a.innerHTML = icon('search', 22);
  g.parentNode.insertBefore(a, g);
}

/* ================================================ الشريط السفلي للهاتف */
function uxBnav() {
  const old = $('#rd-bnav'); if (old) old.remove();
  const items = navItems().filter(x => !x.sec), has = h => items.some(x => x.href === h);
  const slots = [];
  slots.push(['#/dashboard', 'home', T('الرئيسية'), '/dashboard']);
  if (has('#/inventory')) slots.push(['#/inventory', 'box', T('الأرصدة'), '/inventory']); else if (has('#/machines')) slots.push(['#/machines', 'truck', T('الآليات'), '/machines']); else slots.push(['#/search', 'search', T('بحث'), '/search']);
  if (can('issue_create')) slots.push(['#/vouchers/new/OUT', 'out', T('صرف'), '/vouchers/new', 1]); else if (has('#/oils/entry')) slots.push(['#/oils/entry', 'edit', T('نموذج الزيوت'), '/oils/entry', 1]); else if (has('#/pm/meters')) slots.push(['#/pm/meters', 'gear', T('العدادات'), '/pm/meters', 1]); else slots.push(['#/search', 'search', T('بحث'), '/search', 1]);
  if (has('#/oils') && !slots.some(s => s[3].startsWith('/oils'))) slots.push(['#/oils', 'drop', T('الزيوت'), '/oils']); else if (has('#/pm')) slots.push(['#/pm', 'wrench', T('الصيانة'), '/pm']); else if (has('#/vouchers')) slots.push(['#/vouchers', 'doc', T('السندات'), '/vouchers']); else slots.push(['#/about', 'info', T('المساعدة'), '/about']);
  const n = document.createElement('nav'); n.id = 'rd-bnav'; n.setAttribute('aria-label', T('تنقل سريع'));
  n.innerHTML = slots.map(s => '<a href="' + s[0] + '" data-r="' + s[3] + '"' + (s[4] ? ' class="cta"' : '') + '>' + (s[4] ? '<span class="b">' + icon(s[1], 24) + '</span>' : icon(s[1], 22)) + '<span class="t"></span></a>').join('') +
    '<button type="button" id="rd-more">' + icon('menu', 22) + '<span class="t"></span></button>';
  $$('a .t', n).forEach((t, i) => t.textContent = slots[i][2]); $('#rd-more .t', n).textContent = T('المزيد');
  ($('#app') || document.body).appendChild(n);
  $('#rd-more', n).onclick = e => { e.stopPropagation(); document.body.classList.toggle('side-open'); };
  uxBnavActive();
}
function uxBnavActive() { const h = location.hash.slice(1); $$('#rd-bnav [data-r]').forEach(a => a.classList.toggle('on', h.startsWith(a.dataset.r))); }

/* ================================================ الساعة والتقويم التشغيلي */
function uxClock() {
  const tu = $('#top .top-user'); if (!tu) return; let c = $('.rd-clock');
  if (!c) { c = document.createElement('div'); c.className = 'rd-clock'; c.tabIndex = 0; c.setAttribute('role', 'button'); tu.parentNode.insertBefore(c, tu);
    c.innerHTML = '<div class="t"></div><div class="d"><b></b><span class="hj"></span></div><span class="sh"></span><div class="rd-cal" hidden></div>';
    c.addEventListener('click', e => { if (e.target.closest('.rd-cal')) return; uxCalToggle(); });
    c.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); uxCalToggle(); } });
  }
  c.title = T('التقويم التشغيلي'); c.removeAttribute('aria-label');  // الاسم = النص الظاهر (الوقت والتاريخ)، والعنوان وصف
  const draw = () => {
    const d = new Date(), h = d.getHours();
    $('.t', c).innerHTML = pad(h) + ':' + pad(d.getMinutes()) + '<small>' + pad(d.getSeconds()) + '</small>';
    if (d.getSeconds() === 0 || !$('.d b', c).textContent) {
      $('.d b', c).textContent = uxFmt(d, { weekday: 'long', day: 'numeric', month: 'long' }); $('.hj', c).textContent = uxHijri(d);
      $('.sh', c).textContent = h >= 6 && h < 18 ? T('وردية النهار') : T('وردية الليل');
    }
    const dr = uxDrift(); c.classList.toggle('drift', dr != null && Math.abs(dr) >= 120);
  };
  draw(); clearInterval(UX.clockT); UX.clockT = setInterval(draw, 1000);
}
/* فرق ساعة الجهاز عن الخادم بالثواني (موجب = الجهاز متأخر) من آخر فحص لـ /api/health */
function uxDrift() {
  if (typeof Health === 'undefined' || !Health.data || !Health.data.ts || !Health.at) return null;
  return Math.round((Health.data.ts * 1000 - (Health.at - (Health.lat || 0) / 2)) / 1000);
}
function uxCalToggle() {
  const k = $('.rd-cal'); if (!k) return;
  if (!k.hidden) { k.hidden = true; return; }
  uxClosePops(k); k.hidden = false; UX.calMonth = todayStr().slice(0, 7); uxCalLoad();
}
async function uxCalLoad() {
  const k = $('.rd-cal'); if (!k) return;
  k.innerHTML = '<div class="loading" style="padding:20px">' + esc(T('جارِ التحميل…')) + '</div>';
  let d; try { d = await GET('/api/ux/calendar' + qs({ month: UX.calMonth })); } catch (e) { k.innerHTML = '<div class="note">' + esc(e.message) + '</div>'; return; }
  const [y, m] = d.month.split('-').map(Number), first = new Date(y, m - 1, 1), firstWd = first.getDay(), n = new Date(y, m, 0).getDate();
  let g = ''; for (let i = 0; i < 7; i++) g += '<div class="wd">' + esc(uxFmt(new Date(2023, 0, 1 + i), { weekday: 'short' })) + '</div>';
  for (let i = 0; i < firstWd; i++) g += '<div></div>';
  for (let day = 1; day <= n; day++) {
    const ds = d.month + '-' + pad(day), v = d.days[ds] || {}, wd = (firstWd + day - 1) % 7; let cls = 'c', dot = '', tip = [];
    if (ds === d.today) cls += ' today'; if (wd === 5) cls += ' fri';
    if (v.oil === 'miss') { cls += ' miss'; dot = '<i></i>'; tip.push(T('نموذج ناقص') + ': ' + (v.oil_missing || []).join(uxSep())); }
    else if (v.oil === 'ok') { cls += ' ok'; dot = '<i></i>'; }
    if (v.pm && v.pm.length) { cls += ' pm'; dot = '<i></i>'; tip.push(T('صيانة وقائية متوقعة') + ': ' + v.pm.join(uxSep())); }
    g += '<div class="' + cls + '"' + (tip.length ? ' data-tip="' + esc(tip.join('\n')) + '"' : '') + '>' + day + dot + '</div>';
  }
  const lg = (d.oil ? '<span><i style="background:var(--ok)"></i>' + esc(T('نموذج الزيوت مُدخل')) + '</span><span><i style="background:var(--bad)"></i>' + esc(T('نموذج ناقص')) + '</span>' : '') +
    (d.pm_on ? '<span><i style="background:var(--p-y500)"></i>' + esc(T('صيانة وقائية متوقعة')) + '</span>' : '');
  const st = { overdue: T('متأخرة'), due: T('مستحقة'), soon: T('قريبة') };
  const up = (d.pm || []).map(p => '<div><a href="#/machines/' + p.machine_id + '"><b class="ltr">' + esc(p.code) + '</b> — ' + esc(T('خدمة {0} ساعة', p.level)) + '</a><span class="st-' + p.state + '">' + esc(st[p.state] || '') + ' · ' + esc(p.date) + '</span></div>').join('');
  const dr = uxDrift(); let note = '';
  if (dr != null) note = Math.abs(dr) >= 120 ? '<div class="note">' + esc(T('ساعة هذا الجهاز {0} عن الخادم بـ {1} دقيقة. السندات تُسجَّل بوقت الخادم، لكن صحّح ساعة الجهاز لتفادي الالتباس.', dr > 0 ? T('متأخرة') : T('متقدمة'), Math.round(Math.abs(dr) / 60))) + '</div>'
    : '<div class="note ok">' + esc(T('ساعة الجهاز مطابقة لساعة الخادم.')) + '</div>';
  k.innerHTML = '<div class="h"><b>' + esc(uxFmt(first, { month: 'long', year: 'numeric' })) + '</b><span class="nav"><button type="button" data-m="-1" aria-label="' + esc(T('الشهر السابق')) + '">‹</button><button type="button" data-m="1" aria-label="' + esc(T('الشهر التالي')) + '">›</button></span></div>' +
    '<div class="h"><span>' + esc(uxHijri(new Date())) + '</span></div><div class="g">' + g + '</div>' + (lg ? '<div class="lg">' + lg + '</div>' : '') + (up ? '<div class="up">' + up + '</div>' : '') + note;
  $$('[data-m]', k).forEach(b => b.onclick = e => { e.stopPropagation(); const [yy, mm] = UX.calMonth.split('-').map(Number); const nd = new Date(yy, mm - 1 + Number(b.dataset.m), 1); UX.calMonth = nd.getFullYear() + '-' + pad(nd.getMonth() + 1); uxCalLoad(); });
  $$('.c[data-tip]', k).forEach(c => c.title = c.dataset.tip);
  $$('.up a', k).forEach(a => a.addEventListener('click', () => { k.hidden = true; }));
}

/* ================================================ شريط المهام (المكتب) */
function uxTaskbar() {
  const old = $('#rd-tb'); if (old) old.remove();
  document.body.classList.add('rd-has-tb', 'ux-tb');
  const t = document.createElement('div'); t.id = 'rd-tb'; t.setAttribute('role', 'toolbar'); t.setAttribute('aria-label', T('شريط المهام'));
  t.innerHTML = '<div class="grp"><button type="button" class="tasks" data-p="tasks">' + icon('check', 18) + '<span class="l"></span><span class="cnt"></span></button></div>' +
    '<div class="grp rec"><span class="lab"></span></div>' +
    '<div class="grp"><button type="button" data-p="cmd">' + icon('search', 16) + '<span class="l"></span><span class="rd-kbd">Ctrl K</span></button>' +
    '<button type="button" data-p="note">' + icon('doc', 17) + '<span class="l"></span></button>' +
    '<button type="button" data-p="bell">' + icon('bell', 18) + '<span class="cnt"></span></button>' +
    (can('assistant') ? '<button type="button" class="eid" data-p="eid"><span class="fk">' + (typeof eidIcon === 'function' ? eidIcon(20) : icon('spark', 16)) + '</span><span class="l"></span></button>' : '') + '</div>';
  $('.tasks .l', t).textContent = T('مهامي'); $('.rec .lab', t).textContent = T('آخر ما فتحت:');
  $('[data-p=cmd] .l', t).textContent = T('أوامر'); $('[data-p=note] .l', t).textContent = T('مذكرة الوردية');
  $('[data-p=bell]', t).title = T('الإشعارات'); $('[data-p=bell]', t).setAttribute('aria-label', T('الإشعارات'));
  const e = $('[data-p=eid] .l', t); if (e) e.textContent = T('عيد');
  ($('#app') || document.body).appendChild(t);
  t.addEventListener('click', ev => {
    const b = ev.target.closest('button[data-p]'); if (!b) return; ev.stopPropagation();
    const p = b.dataset.p, was = b.classList.contains('on');
    uxClosePops(); if (was) return;
    if (p === 'tasks') { b.classList.add('on'); uxTasksPop(b); }
    if (p === 'bell') { b.classList.add('on'); uxBellPop(b); }
    if (p === 'note') { b.classList.add('on'); uxNotePop(b); }
    if (p === 'cmd') uxPalette();
    if (p === 'eid') uxEidOpen(b);
  });
  uxRecentDraw();
}
function uxEidOpen(b) {
  if (typeof eidOpen !== 'function' || !$('#eid-panel')) return go('#/assistant');
  eidOpen(true);
  const p = $('#eid-panel'), r = b.getBoundingClientRect(), w = p.offsetWidth, h = p.offsetHeight;
  let x = App.lang === 'ar' ? Math.max(8, r.right - w) : Math.min(window.innerWidth - w - 8, r.left);
  if (x < 8) x = 8; p.style.left = x + 'px'; p.style.top = Math.max(8, window.innerHeight - 62 - h) + 'px';
}
function uxPop(anchor, html) {
  const p = document.createElement('div'); p.className = 'rd-pop'; p.innerHTML = html; ($('#app') || document.body).appendChild(p);
  if (anchor && uxDesk()) { const r = anchor.getBoundingClientRect(), w = p.offsetWidth; let x = App.lang === 'ar' ? r.right - w : r.left; x = Math.max(8, Math.min(window.innerWidth - w - 8, x)); p.style.left = x + 'px'; }
  p.addEventListener('click', e => { if (e.target.closest('a[href^="#/"]')) uxClosePops(); });
  return p;
}
const uxIt = (lvl, ic, title, sub, go_, href, attrs) => '<a class="it ' + lvl + '" href="' + (href || '#/dashboard') + '"' + (attrs || '') + '><span class="ico">' + icon(ic, 18) + '</span><span class="tx"><b>' + esc(title) + '</b>' + (sub ? '<small>' + esc(sub) + '</small>' : '') + '</span><span class="go">' + esc(go_ == null ? '' : go_) + '</span></a>';
const TASK_IC = { oil_missing: 'drop', pr_pending: 'cart', pm_due: 'wrench', low_stock: 'box', pending_invoices: 'inv', stocktakes: 'clip', tyres_due: 'tire', tyres_fit: 'tire', readiness: 'check', backup: 'db' };
function uxTaskText(r) {
  const L = (r.names || []).join(uxSep());
  switch (r.key) {
    case 'oil_missing': return [T('نموذج الزيوت اليومي ناقص'), L + (r.dates && r.dates.length ? ' · ' + r.dates.join(uxSep()) : '')];
    case 'pr_pending': return [T('طلبات شراء بانتظار اعتمادك'), L + (r.urgent ? ' · ' + T('{0} عاجل', r.urgent) : '')];
    case 'pm_due': return [T('صيانة وقائية مستحقة'), L + (r.overdue ? ' · ' + T('{0} متأخرة', r.overdue) : '')];
    case 'low_stock': return [T('أصناف تحت حد الطلب'), r.out ? T('{0} منها نفد رصيدها', r.out) : ''];
    case 'pending_invoices': return [T('سندات إدخال بانتظار الفاتورة'), ''];
    case 'stocktakes': return [T('جرد مفتوح لم يُعتمد'), ''];
    case 'tyres_due': return [T('إطارات مستحقة الاستبدال'), ''];
    case 'tyres_fit': return [T('إطارات مصروفة بانتظار تأكيد التركيب'), ''];
    case 'readiness': return [T('ثغرات في جاهزية البيانات'), T('أصناف وآليات تنقصها بيانات تؤثر على التكلفة والتنبيهات')];
    case 'backup': return [T('النسخة الاحتياطية'), r.hours == null ? T('لا توجد نسخة بعد') : T('آخر نسخة قبل {0} ساعة', numf(r.hours, 1))];
  }
  return [r.key, ''];
}
async function uxTasksLoad() {
  try { UX.tasks = await GET('/api/ux/tasks'); } catch (e) { return; }
  const c = $('#rd-tb .tasks .cnt'); if (c) c.textContent = UX.tasks.count || '';
  const b = $('#rd-tb [data-p=bell] .cnt'); if (b) { const k = (UX.tasks.alerts || []).length; b.textContent = k || ''; b.parentElement.setAttribute('aria-label', T('الإشعارات') + (k ? ': ' + k : '')); }
  const w = $('#ux-tasks'); if (w) uxTasksCard(w);
}
function uxTasksHTML(d) {
  if (!d) return '<div class="empty">' + esc(T('جارِ التحميل…')) + '</div>';
  if (!d.tasks.length) return '<div class="empty">' + esc(T('لا توجد مهام معلّقة الآن')) + '</div>';
  return d.tasks.map(r => { const [t, s] = uxTaskText(r); return uxIt(r.level, TASK_IC[r.key] || 'info', t, s, r.key === 'backup' ? (r.level === 'ok' ? '✓' : '!') : numf(r.count), r.href); }).join('');
}
function uxTasksPop(b) {
  const p = uxPop(b, '<div class="h"><b></b><span></span></div><div class="lst">' + uxTasksHTML(UX.tasks) + '</div><div class="ft"></div>');
  $('.h b', p).textContent = T('مهامي اليوم'); $('.h span', p).textContent = T(App.user.role_label) + ' · ' + uxFmt(new Date(), { weekday: 'long', day: 'numeric', month: 'long' });
  $('.ft', p).textContent = T('العدّادات حسب صلاحياتك، وتتحدّث كل دقيقة.');
  uxTasksLoad().then(() => { const l = $('.lst', p); if (l && document.body.contains(p)) l.innerHTML = uxTasksHTML(UX.tasks); });
}
function uxBellPop(b) {
  const d = UX.tasks || { alerts: [] };
  const rows = (d.alerts || []).map(a => {
    if (a.key === 'shift') return uxIt('info', 'chat', T('ملاحظات وردية غير مقروءة: {0}', a.count), T('اضغط للاطلاع'), '', '#/dashboard', ' data-shift="1"');
    if (a.key === 'pm') return uxIt(a.level, 'wrench', a.code + ' — ' + T('خدمة {0} ساعة', a.level_h), a.left != null ? T('المتبقي {0} ساعة', numf(a.left)) : '', '', a.href);
    if (a.key === 'low') return uxIt(a.level, 'box', a.part_no + ' — ' + a.name, T('الرصيد {0} من حد {1}', qty(a.qty), qty(a.min)) + ' ' + TD(a.unit || ''), '', a.href);
    if (a.key === 'tyres') return uxIt('warn', 'tire', T('{0} إطار مستحق الاستبدال', a.count), '', '', a.href);
    return '';
  }).join('');
  const p = uxPop(b, '<div class="h"><b></b></div>' + (rows || '<div class="empty"></div>'));
  $('.h b', p).textContent = T('الإشعارات'); const em = $('.empty', p); if (em) em.textContent = T('لا توجد إشعارات جديدة');
  const s = $('[data-shift]', p); if (s) s.onclick = e => { e.preventDefault(); uxClosePops(); uxShiftModal(true); };
}

/* آخر ما فتحت */
const UX_IC = [[/^\/vouchers\/\d/, 'doc'], [/^\/items\/\d/, 'box'], [/^\/machines\/\d/, 'truck'], [/^\/prs\/\d/, 'cart'], [/^\/invoices\/\d/, 'inv'], [/^\/units\/\d/, 'tire'], [/^\/oils/, 'drop'], [/^\/costs/, 'chart'], [/^\/reports/, 'chart'], [/^\/pm/, 'wrench'], [/^\/section/, 'box'], [/^\/tires/, 'tire']];
function uxRecentList() { try { return JSON.parse(store(uxKey('recent')) || '[]'); } catch (e) { return []; } }
function uxRecentAdd(h) {
  const path = h.slice(1).split('?')[0]; if (!path || /^\/(dashboard|search|assistant)?$/.test(path) || /\/new/.test(path)) return;
  const h1 = $('#main .page-head h1'); if (!h1) return;
  let t = h1.textContent.trim(); if (t.length > 34) t = t.slice(0, 33) + '…';
  const ic = (UX_IC.find(x => x[0].test(path)) || [0, 'link'])[1];
  const l = uxRecentList().filter(x => x.h !== h && x.t !== t); l.unshift({ h, t, ic }); store(uxKey('recent'), JSON.stringify(l.slice(0, 8)));
  uxRecentDraw();
}
function uxRecentDraw() {
  const g = $('#rd-tb .rec'); if (!g) return; $$('a', g).forEach(a => a.remove());
  uxRecentList().filter(x => x.h !== location.hash).slice(0, 5).forEach(x => { const a = document.createElement('a'); a.href = x.h; a.title = x.t; a.innerHTML = icon(x.ic, 15) + '<span></span>'; $('span', a).textContent = x.t; g.appendChild(a); });
}

/* ================================================ مذكرة تسليم الوردية */
const NOTE_PR = { urgent: ['عاجل', 'u'], follow: ['متابعة', 'm'], info: ['للعلم', 'i'] };
const NOTE_TO = { all: 'الجميع', storekeeper: 'أمين المستودع', mech_engineer: 'مهندس الميكانيك', maint_manager: 'مدير الصيانة', store_manager: 'مدير المستودع', admin: 'مدير النظام' };
function uxNotePop(b) {
  const st = { pr: 'info', to: 'all' };
  const p = uxPop(b, '<div class="h"><b></b><span></span></div><div class="frm"><textarea maxlength="600"></textarea>' +
    '<div class="row pr">' + Object.keys(NOTE_PR).map(k => '<span class="tag ' + NOTE_PR[k][1].replace('u', 'on-u') + '" data-pr="' + k + '"></span>').join('') + '</div>' +
    '<div class="row to">' + Object.keys(NOTE_TO).map(k => '<span class="tag" data-to="' + k + '"></span>').join('') + '</div>' +
    '<label class="small"><input type="checkbox" id="ux-n-link"> <span></span></label>' +
    '<div class="row"><button type="button" class="btn primary" id="ux-n-save">' + icon('check', 16) + '<span></span></button></div><div class="form-err" id="ux-n-err"></div></div>' +
    '<div class="lst"></div><div class="ft"></div>');
  $('.h b', p).textContent = T('مذكرة لتسليم الوردية'); $('.h span', p).textContent = T('تظهر للوردية التالية عند الدخول');
  $('textarea', p).placeholder = T('مثال: نقطة خام 46 بقي فيها برميل واحد، اصرفوا برميلين صباحاً.');
  $$('[data-pr]', p).forEach(x => x.textContent = T(NOTE_PR[x.dataset.pr][0])); $$('[data-to]', p).forEach(x => x.textContent = T('إلى: {0}', T(NOTE_TO[x.dataset.to])));
  $('label span', p).textContent = T('اربطها بالصفحة الحالية'); $('#ux-n-save span', p).textContent = T('إضافة إلى المذكرة');
  $('.ft', p).textContent = T('تُحفظ في السجل، ويُعرف من اطّلع عليها ومتى.');
  const draw = () => { $$('[data-pr]', p).forEach(x => { x.className = 'tag' + (x.dataset.pr === st.pr ? ' on ' + NOTE_PR[x.dataset.pr][1].replace('m', 'f') : ''); }); $$('[data-to]', p).forEach(x => x.className = 'tag' + (x.dataset.to === st.to ? ' on r' : '')); };
  draw();
  $$('[data-pr]', p).forEach(x => x.onclick = () => { st.pr = x.dataset.pr; draw(); }); $$('[data-to]', p).forEach(x => x.onclick = () => { st.to = x.dataset.to; draw(); });
  const list = async () => {
    let rows = []; try { rows = await GET('/api/shift-notes'); } catch (e) { }
    const l = $('.lst', p); if (!l) return;
    l.innerHTML = rows.slice(0, 6).map(r => '<div class="nl"><span class="tx"></span>' + (r.author_id === App.user.id || isAdmin() ? '<button type="button" class="btn ghost sm" data-del="' + r.id + '">' + icon('x', 14) + '</button>' : '') + '</div>').join('');
    $$('.nl .tx', l).forEach((x, i) => { const r = rows[i]; x.textContent = r.body; const s = document.createElement('small'); s.textContent = r.author_name + ' · ' + String(r.created_at).slice(5, 16) + ' · ' + T('اطّلع عليها {0}', r.reads); x.appendChild(s); });
    $$('[data-del]', l).forEach(b2 => b2.onclick = async e => { e.stopPropagation(); try { await DEL('/api/shift-notes/' + b2.dataset.del); list(); } catch (er) { toastErr(er); } });
  };
  list();
  $('#ux-n-save', p).onclick = () => busyBtn($('#ux-n-save', p), async () => {
    const body = { body: $('textarea', p).value.trim(), priority: st.pr, to_role: st.to };
    if ($('#ux-n-link', p).checked) { body.link = location.hash; const h = $('#main .page-head h1'); body.link_label = h ? h.textContent.trim() : ''; }
    try { await POST('/api/shift-notes', body); $('textarea', p).value = ''; $('#ux-n-err', p).textContent = ''; toast(T('أُضيفت الملاحظة إلى مذكرة الوردية')); list(); }
    catch (e) { $('#ux-n-err', p).textContent = e.message; }
  });
  setTimeout(() => $('textarea', p).focus(), 30);
}
async function uxShiftOnLogin() {
  if (!App.user) return; const k = uxKey('shift_seen'); if (sessionStorage.getItem(k)) return; sessionStorage.setItem(k, '1');
  uxShiftModal(false);
}
async function uxShiftModal(always) {
  let rows = []; try { rows = await GET('/api/shift-notes?unread=1'); } catch (e) { return; }
  if (!rows.length) { if (always) toast(T('لا توجد ملاحظات وردية جديدة')); return; }
  const old = $('.rd-shift'); if (old) old.remove();
  const ov = document.createElement('div'); ov.className = 'rd-shift'; ov.setAttribute('role', 'dialog');
  ov.innerHTML = '<div class="box"><div class="hd"><b></b><span></span></div><div class="lst">' + rows.map(r => '<div class="n"><span class="pr ' + (NOTE_PR[r.priority] || NOTE_PR.info)[1] + '"></span><div class="tx"><span class="b"></span><small></small></div>' + (r.link ? '<a href="' + esc(r.link) + '"></a>' : '') + '</div>').join('') + '</div>' +
    '<div class="ft"><span class="small muted"></span><button type="button" class="btn primary">' + icon('check', 16) + '<span></span></button></div></div>';
  $('.hd b', ov).textContent = T('مذكرة تسليم الوردية'); $('.hd span', ov).textContent = T('{0} ملاحظة من الوردية السابقة', rows.length);
  $$('.n', ov).forEach((n, i) => { const r = rows[i]; $('.pr', n).textContent = T((NOTE_PR[r.priority] || NOTE_PR.info)[0]); $('.b', n).textContent = r.body; $('small', n).textContent = r.author_name + ' · ' + String(r.created_at).slice(0, 16) + ' · ' + T('إلى: {0}', T(NOTE_TO[r.to_role] || r.to_role)); const a = $('a', n); if (a) a.textContent = r.link_label || T('فتح'); });
  $('.ft .small', ov).textContent = T('يُسجَّل اطّلاعك على الملاحظات.'); $('.ft .btn span', ov).textContent = T('اطّلعت عليها');
  const ack = async () => { try { await POST('/api/shift-notes/ack', { ids: rows.map(r => r.id) }); } catch (e) { } ov.remove(); uxTasksLoad(); };
  $('.ft .btn', ov).onclick = ack; $$('.n a', ov).forEach(a => a.addEventListener('click', ack));
  document.body.appendChild(ov); setTimeout(() => $('.ft .btn', ov).focus(), 30);
}

/* ================================================ لوحة الأوامر Ctrl+K */
function uxPalette() {
  if ($('.rd-cmd-bg')) return; uxClosePops();
  const bg = document.createElement('div'); bg.className = 'rd-cmd-bg';
  bg.innerHTML = '<div class="rd-cmd" role="dialog"><div class="in">' + icon('search', 22) + '<input type="text" autocomplete="off"><kbd>Esc</kbd></div><div class="res"></div><div class="ft"><span><kbd>↑</kbd> <kbd>↓</kbd> <span class="a"></span></span><span><kbd>Enter</kbd> <span class="b"></span></span><span><kbd>Esc</kbd> <span class="c"></span></span></div></div>';
  const inp = $('input', bg), res = $('.res', bg);
  inp.placeholder = T('اكتب أمراً أو اسم صفحة أو رقماً… مثال: صرف 777D'); inp.setAttribute('aria-label', inp.placeholder);
  $('.ft .a', bg).textContent = T('للتنقل'); $('.ft .b', bg).textContent = T('للتنفيذ'); $('.ft .c', bg).textContent = T('للإغلاق');
  document.body.appendChild(bg);
  let acts = [], sel = 0, seq = 0;
  const close = () => { bg.remove(); document.removeEventListener('keydown', onKey, true); };
  const run = a => { close(); if (!a) return; if (a.fn) a.fn(); else if (a.h) go(a.h); };
  const draw = (groups, q) => {
    acts = []; let h = '';
    groups.forEach(g => { if (!g.items.length) return; h += '<div class="gh">' + esc(g.t) + '</div>'; g.items.forEach(a => { h += '<div class="r" data-i="' + acts.length + '">' + icon(a.ic || 'link', 18) + '<span class="t">' + uxMark(a.t, q) + (a.s ? '<small>' + esc(a.s) + '</small>' : '') + '</span></div>'; acts.push(a); }); });
    res.innerHTML = h || '<div class="gh">' + esc(T('لا توجد نتائج')) + '</div>'; sel = 0; mark();
    $$('.r', res).forEach(r => { r.onmousemove = () => { sel = +r.dataset.i; mark(); }; r.onclick = () => run(acts[+r.dataset.i]); });
  };
  const mark = () => $$('.r', res).forEach(r => r.classList.toggle('sel', +r.dataset.i === sel));
  const tools = () => [
    { t: T('محوّل البراميل والعملات'), ic: 'drop', fn: uxConverter },
    { t: T('مذكرة الوردية'), ic: 'doc', fn: () => { const b = $('#rd-tb [data-p=note]'); if (b && uxDesk()) b.click(); else uxShiftModal(true); } },
    { t: T('الوضع الداكن / الفاتح'), ic: 'eye', fn: uxToggleTheme },
    { t: T('اختصارات لوحة المفاتيح'), ic: 'font', fn: uxShortcuts }];
  const update = debounce(async () => {
    const raw = inp.value.trim(), my = ++seq;
    const verb = /^(صرف|out|issue)\s*(.*)$/i.exec(raw), verbIn = /^(استلام|ادخال|إدخال|in|receive)\s*(.*)$/i.exec(raw);
    const q = (verb ? verb[2] : verbIn ? verbIn[2] : raw).trim(), ql = q.toLowerCase();
    const pages = navItems().filter(x => !x.sec).map(x => ({ t: T(x.t), ic: x.ic, h: x.href }));
    const pm = raw ? pages.filter(x => x.t.toLowerCase().includes(raw.toLowerCase())) : pages.slice(0, 6);
    const tl = raw ? tools().filter(x => x.t.toLowerCase().includes(raw.toLowerCase())) : tools();
    const groups = [];
    if (verb && can('issue_create')) groups.push({ t: T('إجراءات'), items: q ? [] : [{ t: T('سند صرف جديد'), ic: 'out', h: '#/vouchers/new/OUT' }] });
    if (verbIn && can('receipt_create')) groups.push({ t: T('إجراءات'), items: [{ t: T('سند إدخال جديد'), ic: 'in', h: '#/vouchers/new/IN' }] });
    groups.push({ t: T('الصفحات'), items: (verb || verbIn) ? [] : pm.slice(0, 7) }, { t: T('أدوات'), items: (verb || verbIn) ? [] : tl });
    draw(groups, verb || verbIn ? q : raw);
    if (q.length < 2) return;
    let r; try { r = await GET('/api/search' + qs({ q })); } catch (e) { return; }
    if (my !== seq || !document.body.contains(bg)) return;
    const ms = (r.machines || []).slice(0, 5), it = (r.items || []).slice(0, 5);
    if (verb && can('issue_create')) {
      groups[0].items = ms.map(m => ({ t: T('صرف مواد على {0}', m.code), s: TD(m.type) + ' ' + (m.model || '') + (m.site ? ' · ' + TD(m.site) : ''), ic: 'out', h: '#/vouchers/new/OUT?machine=' + m.id }))
        .concat(it.map(x => ({ t: T('صرف {0}', x.part_no + ' ' + itemName(x)), s: T('الرصيد') + ' ' + qty(x.qty), ic: 'out', h: '#/vouchers/new/OUT?item=' + x.id })));
    } else if (!verbIn) {
      groups.push({ t: T('الآليات'), items: ms.map(m => ({ t: m.code + ' — ' + TD(m.type) + ' ' + (m.model || ''), ic: 'truck', h: '#/machines/' + m.id })) });
      groups.push({ t: T('الأصناف'), items: it.map(x => ({ t: x.part_no + ' — ' + itemName(x), s: T('الرصيد') + ' ' + qty(x.qty) + (x.location ? ' · ' + x.location : ''), ic: 'box', h: '#/items/' + x.id })) });
      groups.push({ t: T('السندات'), items: (r.vouchers || []).slice(0, 4).map(v => ({ t: v.no + ' — ' + vtl(v.type), s: v.date, ic: 'doc', h: '#/vouchers/' + v.id })) });
      groups.push({ t: T('طلبات الشراء'), items: (r.prs || []).slice(0, 3).map(v => ({ t: v.no, s: stl('pr', v.status), ic: 'cart', h: '#/prs/' + v.id })) });
    }
    draw(groups, q);
  }, 160);
  const onKey = e => {
    if (!document.body.contains(bg)) { document.removeEventListener('keydown', onKey, true); return; }
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); }
    else if (e.key === 'ArrowDown') { e.preventDefault(); sel = Math.min(sel + 1, acts.length - 1); mark(); const s = $('.r.sel', res); if (s) s.scrollIntoView({ block: 'nearest' }); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); sel = Math.max(sel - 1, 0); mark(); const s = $('.r.sel', res); if (s) s.scrollIntoView({ block: 'nearest' }); }
    else if (e.key === 'Enter') { e.preventDefault(); run(acts[sel]); }
  };
  document.addEventListener('keydown', onKey, true);
  bg.addEventListener('mousedown', e => { if (e.target === bg) close(); });
  inp.addEventListener('input', update); inp.focus(); update();
}

/* ================================================ أدوات صغيرة */
function uxConverter() {
  const body = '<div class="ux-conv"><div class="row"><div class="fld"><label></label><input type="number" id="cv-b" step="any" min="0" value="1"></div><span class="eq">=</span><div class="fld"><label></label><input type="number" id="cv-l" step="any" min="0"></div></div>' +
    '<div class="small muted" id="cv-bn"></div><hr>' +
    '<div class="row"><div class="fld"><label></label><input type="number" id="cv-a" step="any" min="0" value="1000"></div><span class="eq">×</span><div class="fld"><label></label><input type="number" id="cv-r" step="any" min="0"></div></div><div class="res" id="cv-out"></div><div class="small muted" id="cv-cn"></div></div>';
  const m = modal({ title: T('محوّل البراميل والعملات'), body, size: 'sm' });
  const lb = $$('label', m.body);
  lb[0].textContent = T('براميل'); lb[1].textContent = T('لتر'); lb[2].textContent = T('المبلغ بالعملة الأجنبية'); lb[3].textContent = T('سعر الصرف إلى الدينار');
  $('#cv-bn', m.body).textContent = T('البرميل = {0} لتر (حسب قرار تعريف الزيوت بالبرميل).', BARREL_L);
  $('#cv-cn', m.body).textContent = T('للتقدير فقط. الفاتورة تُسجَّل بسعر الصرف المكتوب عليها.');
  const rate = store('ux_fx_rate'); $('#cv-r', m.body).value = rate || '';
  const b = $('#cv-b', m.body), l = $('#cv-l', m.body), a = $('#cv-a', m.body), r = $('#cv-r', m.body), out = $('#cv-out', m.body);
  const fx = () => { const v = (+a.value || 0) * (+r.value || 0); out.textContent = r.value ? money(v) + ' ' + T('دينار') : '—'; if (r.value) store('ux_fx_rate', r.value); };
  b.oninput = () => { l.value = b.value === '' ? '' : +((+b.value) * BARREL_L).toFixed(3); };
  l.oninput = () => { b.value = l.value === '' ? '' : +((+l.value) / BARREL_L).toFixed(4); };
  a.oninput = r.oninput = fx; b.oninput(); fx();
}
function uxShortcuts() {
  const rows = [['Ctrl + K', T('لوحة الأوامر: صفحات، أصناف، آليات، وإجراءات مثل «صرف 777D»')], ['/', T('الانتقال إلى البحث السريع')],
    ['N', T('سند صرف جديد')], ['?', T('هذه القائمة')], ['Enter', T('في نموذج الزيوت والعدادات: الحقل التالي')], ['Shift + Enter', T('الحقل السابق')], ['Esc', T('إغلاق النوافذ والقوائم')]];
  const m = modal({ title: T('اختصارات لوحة المفاتيح'), body: '<table class="ux-keys">' + rows.map(() => '<tr><td><kbd class="rd-kbd"></kbd></td><td></td></tr>').join('') + '</table>', size: 'sm', noFocus: true });
  $$('tr', m.body).forEach((tr, i) => { $('kbd', tr).textContent = rows[i][0]; tr.cells[1].textContent = rows[i][1]; });
}
document.addEventListener('keydown', e => {
  if (!App.user || $('#app.hidden')) return;
  if ((e.ctrlKey || e.metaKey) && !e.altKey && (e.key === 'k' || e.key === 'K' || e.code === 'KeyK')) { e.preventDefault(); uxPalette(); return; }
  if (e.ctrlKey || e.metaKey || e.altKey || uxTyping(e) || $('#modals .overlay') || $('.rd-cmd-bg') || $('.rd-shift')) return;
  if (e.key === '/') { const g = $('#gsearch'); if (g && g.offsetParent) { e.preventDefault(); g.focus(); } else { e.preventDefault(); go('#/search'); } }
  else if ((e.key === 'n' || e.key === 'N' || e.code === 'KeyN') && can('issue_create')) { e.preventDefault(); go('#/vouchers/new/OUT'); }
  else if (e.key === '?') { e.preventDefault(); uxShortcuts(); }
  else if (e.key === 'Escape') uxClosePops();
});

/* ================================================ تأكيد الحفظ (بطاقة واضحة بعد حفظ السند) */
function uxSaved(r, body) {
  const old = $('.rd-saved'); if (old) old.remove();
  const e = document.createElement('div'); e.className = 'rd-saved'; e.setAttribute('role', 'status');
  e.innerHTML = '<div class="ck">' + icon('check', 28) + '</div><div><b></b><span class="no ltr"></span> <span class="mt"></span><div class="act"><button type="button" class="btn sm" data-a="p">' + icon('print', 14) + '<span></span></button><button type="button" class="btn sm primary" data-a="n">' + icon('plus', 14) + '<span></span></button><button type="button" class="btn sm ghost" data-a="x">' + icon('x', 14) + '</button></div></div>';
  $('b', e).textContent = T('تم حفظ السند وترحيله'); $('.no', e).textContent = r.no + (r.out_no ? ' + ' + r.out_no : '');
  const n = (body.lines || []).length; $('.mt', e).textContent = n ? ' · ' + T('{0} سطر', n) : '';
  $('[data-a=p] span', e).textContent = T('طباعة'); $('[data-a=n] span', e).textContent = T('سند جديد');
  const kill = () => { clearTimeout(e._t); e.remove(); };
  $('[data-a=p]', e).onclick = () => { kill(); go('#/vouchers/' + r.id + '?print=1'); };
  $('[data-a=n]', e).onclick = () => { kill(); go('#/vouchers/new/' + (body.type || 'OUT')); };
  $('[data-a=x]', e).onclick = kill;
  document.body.appendChild(e); e._t = setTimeout(kill, 8000);
}

/* ================================================ هيكل التحميل */
function uxSkeleton() {
  let rows = ''; for (let i = 0; i < 7; i++) rows += '<div class="rd-sk-row">' + '<div class="rd-sk"></div>'.repeat(6) + '</div>';
  return '<div class="loading rd-skel" aria-busy="true"><span class="sr-only">' + esc(T('جارِ التحميل…')) + '</span><div class="rd-sk rd-sk-h"></div><div class="card">' + rows + '</div></div>';
}

/* ================================================ التنقل وزر الرجوع والمسار وحفظ المكان */
function uxSnapKey(h) { return 'ux_snap:' + h; }
function uxSaveSnap(h) {
  if (!h || !$('#main')) return;
  const f = {}; $$('#main input[id], #main select[id]').forEach(el => { if (el.closest('.overlay') || /password|file|hidden/.test(el.type)) return; if (el.type === 'checkbox' || el.type === 'radio') f[el.id] = el.checked ? '1' : '0'; else if (el.value) f[el.id] = el.value; });
  try { sessionStorage.setItem(uxSnapKey(h), JSON.stringify({ y: window.scrollY, f, row: UX.lastRow, t: Date.now() })); } catch (e) { }
}
function uxRestore(h) {
  let s = null; try { s = JSON.parse(sessionStorage.getItem(uxSnapKey(h)) || 'null'); } catch (e) { }
  if (!s || Date.now() - s.t > 4 * 3600e3) return;
  let changed = 0;
  Object.entries(s.f || {}).forEach(([id, v]) => {
    const el = document.getElementById(id); if (!el || !el.closest('#main') || /^(ds-q|sq)$/.test(id)) return;
    if (el.type === 'checkbox' || el.type === 'radio') { if (el.checked !== (v === '1')) { el.checked = v === '1'; el.dispatchEvent(new Event('change', { bubbles: true })); changed++; } }
    else if (el.value !== v) { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true })); changed++; }
  });
  const fin = () => {
    window.scrollTo(0, s.y || 0);
    if (s.row) { const t = $$('#main table.tbl')[s.row[0]]; const tr = t && $('tbody tr[data-i="' + s.row[1] + '"]', t); if (tr) tr.classList.add('rd-here'); }
    if (changed || s.y > 200 || s.row) {
      const hd = $('#main .page-head'); if (!hd || $('#main .rd-restore')) return;
      const r = document.createElement('div'); r.className = 'rd-restore no-print'; r.innerHTML = icon('info', 18) + '<span></span><button type="button" class="btn sm x"></button>';
      $('span', r).textContent = T('رجعت إلى مكانك السابق: نفس الفلاتر وموضع التمرير، والصف الذي فتحته مميّز.'); $('button', r).textContent = T('بدء من جديد');
      $('button', r).onclick = () => { sessionStorage.removeItem(uxSnapKey(h)); UX.cur = ''; navigate(); };
      hd.parentNode.insertBefore(r, hd.nextSibling);
    }
  };
  setTimeout(fin, changed ? 450 : 30);
}
function uxCrumb() {
  let c = $('#rd-crumb'); const path = location.hash.slice(1).split('?')[0] || '/dashboard';
  if (!c) { c = document.createElement('div'); c.id = 'rd-crumb'; c.className = 'rd-crumb'; const w = $('#sys-warn'); if (!w) return; w.parentNode.insertBefore(c, w.nextSibling); }
  if (/^\/(dashboard)?$/.test(path)) { c.hidden = true; return; }
  c.hidden = false;
  const a = $('#topnav a.active'), grp = a && a.closest('.tn-grp'), h1 = $('#main .page-head h1');
  const parts = ['<a href="#/dashboard"></a>'], txt = [T('الرئيسية')];
  if (grp) { parts.push('<span class="sep">‹</span><span class="g"></span>'); txt.push($('.tn-btn', grp).textContent.trim()); }
  const self = h1 ? h1.textContent.trim() : (a ? a.textContent.trim() : '');
  if (a && a.getAttribute('href') !== location.hash && a.textContent.trim() !== self) { parts.push('<span class="sep">‹</span><a href="' + a.getAttribute('href') + '"></a>'); txt.push(a.textContent.trim()); }
  if (self) { parts.push('<span class="sep">‹</span><b></b>'); txt.push(self); }
  c.innerHTML = '<button type="button" class="back">' + icon(App.lang === 'ar' ? 'back' : 'back', 16) + '<span></span></button><nav aria-label="breadcrumb">' + parts.join('') + '</nav>';
  if (App.lang === 'ar') $('.back svg', c).style.transform = 'none'; else $('.back svg', c).style.transform = 'scaleX(-1)';
  $('.back span', c).textContent = T('رجوع');
  $$('nav a, nav .g, nav b', c).forEach((el, i) => el.textContent = txt[i]);
  $('.back', c).onclick = () => {
    if (UX.stack.length > 1) { UX.backFlag = true; history.back(); }
    else go(a && a.getAttribute('href') !== location.hash ? a.getAttribute('href') : '#/dashboard');
  };
}
document.addEventListener('click', ev => { if (!ev.target.closest('.rd-pop, #rd-tb, .rd-cmd-bg, #modals, .rd-clock')) uxClosePops(); });
if (window.navigation && navigation.addEventListener) navigation.addEventListener('navigate', e => { if (e.navigationType === 'traverse') UX.trav = true; });
window.addEventListener('scroll', debounce(() => { if (UX.cur && App.user) uxSaveSnap(UX.cur); }, 300), { passive: true });
document.addEventListener('click', e => {
  const tr = e.target.closest('#main table.tbl tbody tr[data-i]'); if (!tr) return;
  UX.lastRow = [$$('#main table.tbl').indexOf(tr.closest('table')), tr.dataset.i];
}, true);

const _uxNav0 = navigate;
window.removeEventListener('hashchange', _uxNav0);
navigate = async function () {
  const h = location.hash, trav = UX.backFlag || UX.trav; UX.backFlag = UX.trav = false;
  if (UX.cur && UX.cur !== h) uxSaveSnap(UX.cur);
  if (UX.cur !== h) { const i = UX.stack.lastIndexOf(h); if (trav && i >= 0) UX.stack = UX.stack.slice(0, i + 1); else UX.stack.push(h); if (UX.stack.length > 50) UX.stack.shift(); UX.lastRow = null; }
  UX.cur = h;
  uxClosePops(); const cm = $('.rd-cmd-bg'); if (cm) cm.remove();
  await _uxNav0();
  if (!App.user) return;
  try { uxAfter(h, trav); } catch (e) { console.error('ux', e); }
};
window.addEventListener('hashchange', () => navigate());

function uxAfter(h, trav) {
  const path = h.slice(1).split('?')[0];
  uxBnavActive(); uxCrumb(); uxRecentAdd(h); uxRecentDraw(); uxSaveBar(); uxCardTables();
  if (path === '/dashboard' || (!path && firstPage() === '/dashboard')) uxDashboard();
  if (/^\/(oils\/entry|pm\/meters)/.test(path)) uxEnterNav();
  if (/^\/items\/\d+$/.test(path)) uxLabelBtn(path.split('/')[2]);
  if (/^\/(inventory|section\/|items$|reports\/low-stock)/.test(path)) uxLegend();
  if (trav) uxRestore(h);
}

/* شريط الحفظ الثابت على الهاتف + الجداول كبطاقات */
function uxSaveBar() { const s = $('#v-save'); if (s) { const c = s.closest('.card'); if (c) c.classList.add('rd-savebar'); } }
const UX_T1 = /^(رقم القطعة|رقم السند|السند|الآلية|رقم الآلية|الرقم|S\/N|رقم الطلب|Part No\.?|No\.?|Voucher|Machine)$/i;
const UX_T2 = /^(الصنف|الاسم|الوصف|النوع|المادة|Item|Name|Description)$/i;
function uxCardTables() {
  if (!uxNarrow()) return;
  $$('#main table.tbl').forEach(t => {
    if (t.closest('.cm-mx') || t.classList.contains('no-cards')) return;
    const ths = $$('thead th', t).map(th => th.textContent.trim()); if (ths.length < 3) return;
    t.classList.add('rd-cards');
    $$('tbody tr', t).forEach(tr => {
      if (tr.dataset.rd) return; tr.dataset.rd = 1;
      [...tr.cells].forEach((td, i) => {
        if (td.colSpan > 1) { td.dataset.th = ''; return; }
        const hh = ths[i] || ''; td.dataset.th = hh;
        if (i === 0 && (UX_T1.test(hh) || !td.querySelector('input,select'))) td.classList.add('rd-t1');
        else if (i === 1 && UX_T2.test(hh)) td.classList.add('rd-t2');
        if (!hh && !td.textContent.trim() && !td.querySelector('input,select,button,a')) td.classList.add('rd-blank');
      });
    });
  });
}
let uxMoQ = 0;
new MutationObserver(() => { if (!uxMoQ && uxNarrow()) uxMoQ = requestAnimationFrame(() => { uxMoQ = 0; uxCardTables(); uxSaveBar(); }); }).observe(document.documentElement, { childList: true, subtree: true });

/* حواف الصفوف: دليل الألوان */
function uxLegend() {
  const t = $('#main table.tbl'); if (!t || $('#main .rd-legend') || !$('tr.low, tr.out', t)) return;
  const l = document.createElement('div'); l.className = 'rd-legend'; l.innerHTML = '<span><i style="background:var(--bad)"></i><b></b></span><span><i style="background:var(--warn)"></i><b></b></span>';
  $$('b', l)[0].textContent = T('نافد'); $$('b', l)[1].textContent = T('عند حد الطلب أو تحته');
  const w = t.closest('.table-wrap') || t; w.parentNode.insertBefore(l, w);
}

/* التنقل بـ Enter في نموذج الزيوت والعدادات */
function uxEnterNav() {
  const tb = $('#main table.tbl'); if (!tb || $('#main .rd-enter-tip')) return;
  const t = document.createElement('div'); t.className = 'rd-enter-tip no-print'; t.innerHTML = '<kbd>Enter ↵</kbd><span></span><kbd>Shift+Enter</kbd><span></span>';
  $$('span', t)[0].textContent = T('للانتقال إلى الحقل التالي، وفي آخر حقل إلى السطر التالي.'); $$('span', t)[1].textContent = T('للرجوع');
  const w = tb.closest('.table-wrap') || tb; w.parentNode.insertBefore(t, w);
}
document.addEventListener('keydown', e => {
  if (e.key !== 'Enter' || e.ctrlKey || e.altKey || e.metaKey) return;
  const el = e.target; if (!el || !/^(INPUT|SELECT)$/.test(el.tagName) || /^(button|submit|checkbox|radio|file)$/.test(el.type)) return;
  if (!/^#\/(oils\/entry|pm\/meters)/.test(location.hash) || !el.closest('#main table.tbl')) return;
  const all = $$('#main table.tbl input, #main table.tbl select').filter(x => !x.disabled && !x.readOnly && x.type !== 'hidden' && x.type !== 'checkbox' && x.offsetParent);
  const i = all.indexOf(el); if (i < 0) return;
  e.preventDefault(); const n = all[i + (e.shiftKey ? -1 : 1)];
  if (n) { n.focus(); if (n.select && n.tagName === 'INPUT') try { n.select(); } catch (er) { } }
});

/* ملصق رف نصي (بلا باركود) */
function uxLabelBtn(id) {
  const acts = $('#main .page-head .actions'); if (!acts || $('[data-ux=label]', acts)) return;
  const b = document.createElement('button'); b.className = 'btn'; b.dataset.ux = 'label'; b.innerHTML = icon('print', 16) + '<span></span>'; $('span', b).textContent = T('ملصق رف');
  acts.appendChild(b);
  b.onclick = async () => {
    const d = await GET('/api/items/' + id); const it = d.item;
    const lab = '<div class="ux-label"><div class="pn"></div><div class="nm"></div><div class="ft"><span class="loc"></span><span class="u"></span></div></div>';
    const area = $('#print-area'); area.setAttribute('dir', App.lang === 'ar' ? 'rtl' : 'ltr');
    area.innerHTML = '<div class="ux-label-sheet">' + lab + lab + '</div>';
    $$('.ux-label', area).forEach(l => { $('.pn', l).textContent = it.part_no; $('.nm', l).textContent = itemName(it) + (it.brand ? ' · ' + it.brand : ''); $('.loc', l).textContent = it.location || '—'; $('.u', l).textContent = T('الوحدة') + ': ' + TD(it.unit) + (it.min_qty ? ' · ' + T('حد الطلب') + ' ' + qty(it.min_qty) : ''); });
    document.body.classList.add('printing');
    const done = () => { document.body.classList.remove('printing'); area.innerHTML = ''; window.removeEventListener('afterprint', done); };
    window.addEventListener('afterprint', done); setTimeout(() => window.print(), 60);
  };
}

/* ================================================ لوحة التحكم: مهامي + خطوط الاتجاه + التخصيص */
const UX_W = { tasks: 'مهامي اليوم', search: 'البحث', kpis: 'المؤشرات', remind: 'التذكيرات', charts: 'الرسوم البيانية', recent: 'آخر الحركات' };
function uxDashDefault() {
  const r = App.user.role;
  if (r === 'storekeeper') return { order: ['tasks', 'search', 'kpis', 'remind', 'recent', 'charts'], hidden: ['charts'] };
  if (r === 'mech_engineer') return { order: ['tasks', 'kpis', 'remind', 'search', 'recent', 'charts'], hidden: [] };
  return { order: ['tasks', 'kpis', 'charts', 'remind', 'search', 'recent'], hidden: [] };
}
async function uxDashboard() {
  const m = $('#main'); if (!m || $('.ux-w', m) || !$('.kpis', m)) return;
  const focus = document.activeElement && document.activeElement.id === 'ds-q';
  const kids = [...m.children], wrap = (id, nodes) => { const w = document.createElement('div'); w.className = 'ux-w'; w.dataset.w = id; nodes.filter(Boolean).forEach(n => w.appendChild(n)); return w; };
  const grids = kids.filter(n => n.classList.contains('grid'));
  const W = {
    search: wrap('search', [kids.find(n => n.classList.contains('hero-search')), $('#ds-res', m)]),
    kpis: wrap('kpis', [$('.kpis', m)]),
    remind: wrap('remind', [grids[0]]),
    charts: grids[1] ? wrap('charts', [grids[1]]) : null,
    recent: wrap('recent', [kids.filter(n => n.classList.contains('card')).pop()]),
    tasks: wrap('tasks', [Object.assign(document.createElement('div'), { className: 'card ux-tasks-card', innerHTML: '<div class="hd"><h3></h3><div class="actions"></div></div><div class="bd flush" id="ux-tasks"></div>' })])
  };
  $('h3', W.tasks).textContent = T('مهامي اليوم');
  const bar = document.createElement('div'); bar.className = 'ux-dash-bar no-print';
  bar.innerHTML = '<button type="button" class="btn sm" id="ux-d-edit">' + icon('edit', 14) + '<span></span></button>'; $('span', bar).textContent = T('تخصيص اللوحة');
  const head = $('.page-head', m); head.after(bar);
  const host = document.createElement('div'); host.id = 'ux-dash'; bar.after(host);
  Object.values(W).forEach(w => { if (!w) return; const t = document.createElement('div'); t.className = 'ux-wtools'; t.innerHTML = '<span></span><button type="button" data-mv="-1">▲</button><button type="button" data-mv="1">▼</button><button type="button" data-hide></button>';
    $('span', t).textContent = T(UX_W[w.dataset.w]); $('[data-hide]', t).textContent = T('إخفاء'); w.prepend(t); });
  if (!UX.dash) { try { const p = await GET('/api/me/prefs/dash_widgets'); UX.dash = p.data; } catch (e) { } }
  if (!document.body.contains(host)) return;
  const def = uxDashDefault(); let cfg = UX.dash && Array.isArray(UX.dash.order) ? UX.dash : def;
  const lay = () => {
    const order = cfg.order.filter(k => W[k]).concat(Object.keys(W).filter(k => W[k] && !cfg.order.includes(k)));
    order.forEach(k => { host.appendChild(W[k]); W[k].hidden = (cfg.hidden || []).includes(k) && !document.body.classList.contains('ux-edit'); W[k].style.opacity = (cfg.hidden || []).includes(k) ? '.45' : ''; $('[data-hide]', W[k]).textContent = (cfg.hidden || []).includes(k) ? T('إظهار') : T('إخفاء'); });
    cfg.order = order;
  };
  lay();
  const q0 = $('#ds-q'); if (q0 && (focus || document.activeElement === document.body)) q0.focus({ preventScroll: true });
  uxTasksCard($('#ux-tasks')); uxSparks();
  host.addEventListener('click', e => {
    const b = e.target.closest('.ux-wtools button'); if (!b) return; const k = b.closest('.ux-w').dataset.w;
    cfg = { order: cfg.order.slice(), hidden: (cfg.hidden || []).slice() };
    if (b.dataset.mv) { const i = cfg.order.indexOf(k), j = i + Number(b.dataset.mv); if (j >= 0 && j < cfg.order.length) { cfg.order.splice(i, 1); cfg.order.splice(j, 0, k); } }
    else cfg.hidden = cfg.hidden.includes(k) ? cfg.hidden.filter(x => x !== k) : cfg.hidden.concat(k);
    lay();
  });
  const eb = $('#ux-d-edit');
  const setEdit = on => {
    document.body.classList.toggle('ux-edit', on); lay();
    eb.innerHTML = icon(on ? 'check' : 'edit', 14) + '<span></span>'; $('span', eb).textContent = on ? T('حفظ الترتيب') : T('تخصيص اللوحة'); eb.classList.toggle('primary', on);
    let rs = $('#ux-d-reset'); if (on && !rs) { rs = document.createElement('button'); rs.type = 'button'; rs.className = 'btn sm'; rs.id = 'ux-d-reset'; rs.textContent = T('الترتيب الافتراضي'); bar.prepend(rs); rs.onclick = () => { cfg = uxDashDefault(); lay(); }; }
    if (!on && rs) rs.remove();
  };
  eb.onclick = async () => {
    if (!document.body.classList.contains('ux-edit')) return setEdit(true);
    try { await PUT('/api/me/prefs/dash_widgets', { data: cfg }); UX.dash = cfg; toast(T('حُفظ ترتيب لوحة التحكم')); } catch (er) { toastErr(er); }
    setEdit(false);
  };
  document.body.classList.remove('ux-edit');
}
window.addEventListener('hashchange', () => document.body.classList.remove('ux-edit'));
function uxTasksCard(el) {
  if (!el) return;
  el.innerHTML = UX.tasks ? (UX.tasks.tasks.length ? UX.tasks.tasks.map(r => { const [t, s] = uxTaskText(r); return uxIt(r.level, TASK_IC[r.key] || 'info', t, s, r.key === 'backup' ? (r.level === 'ok' ? '✓' : '!') : numf(r.count), r.href); }).join('')
    : '<div class="empty-state"></div>') : '<div class="loading" style="padding:16px"></div>';
  const em = $('.empty-state', el); if (em) em.textContent = T('لا توجد مهام معلّقة الآن');
  const ld = $('.loading', el); if (ld) { ld.textContent = T('جارِ التحميل…'); ld.className = 'muted'; ld.style.padding = '16px'; }
}
async function uxSparks() {
  const ks = $$('#main .kpis .kpi'); if (!ks.length) return;
  let d; try { d = await GET('/api/ux/trends'); } catch (e) { return; }
  const map = { '#/costs': d.issues_value ? 'issues_value' : 'issues_count', '#/reports/issues': d.issues_value ? 'issues_value' : 'issues_count', '#/vouchers?type=OUT': 'issues_count', '#/prs': 'prs_count', '#/inventory': 'receipts_count', '#/pending-invoices': 'receipts_count' };
  const cap = { issues_value: T('قيمة الصرف'), issues_count: T('سندات الصرف'), prs_count: T('طلبات الشراء'), receipts_count: T('سندات الإدخال') };
  ks.forEach(k => {
    const key = map[k.getAttribute('href')]; const s = key && d[key]; if (!s || $('.rd-spark', k)) return;
    const W = 140, H = 30, mx = Math.max(...s), mn = Math.min(...s);
    const pts = s.map((v, j) => [(j * W / (s.length - 1)).toFixed(1), (H - 3 - (v - mn) / ((mx - mn) || 1) * (H - 6)).toFixed(1)]);
    const l = 'M' + pts.map(p => p.join(',')).join(' L');
    const a = s.slice(15).reduce((x, y) => x + y, 0), b = s.slice(0, 15).reduce((x, y) => x + y, 0);
    const pct = b ? Math.round((a - b) / b * 100) : null;
    const box = document.createElement('div');
    box.innerHTML = '<svg class="rd-spark" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '" aria-hidden="true"><path class="a" d="' + l + ' L' + W + ',' + H + ' L0,' + H + 'Z"/><path class="l" d="' + l + '"/></svg><span class="rd-trend"></span>';
    const tr = $('.rd-trend', box);
    tr.textContent = cap[key] + ' · ' + T('آخر 30 يوماً') + (pct == null ? '' : ' · ' + (pct >= 0 ? '+' : '−') + Math.abs(pct) + '%');
    if (pct != null) tr.classList.add(pct > 0 ? 'up' : 'dn');
    if (key === 'prs_count' || key === 'receipts_count') tr.classList.remove('up', 'dn');
    k.appendChild(box);
  });
}

/* ================================================ ربط الهيكل */
const _uxShell0 = buildShell;
buildShell = function () { _uxShell0(); try { uxShell(); } catch (e) { console.error('uxShell', e); } };
const _uxLogout0 = logout;
logout = async function () { clearInterval(UX.tTimer); UX.tasks = null; UX.dash = null; UX.shiftShown = false; UX.cur = ''; UX.stack = []; uxClosePops(); ['#rd-tb', '#rd-bnav', '.rd-shift', '.rd-saved'].forEach(s => { const x = $(s); if (x) x.remove(); }); document.body.classList.remove('rd-has-tb', 'ux-tb'); return _uxLogout0(); };
