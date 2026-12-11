/* معاينة: الجولة التعليمية داخل النظام (عيّنة «سند إخراج» لأمين المستودع)
   Vanilla JS، بلا مكتبات، بلا JS داخل HTML (CSP: script-src 'self').
   في البناء الحقيقي: يصبح static/js/tour.js ويُحمَّل قبل boot.js، والنصوص تُترجم في i18n/tm.json. */
'use strict';

/* ---- ترجمة المعاينة فقط (في البناء الحقيقي: i18n/tm.json) ---- */
Object.assign(window.EN = window.EN || {}, {
  'الجولات التعليمية': 'Guided tours',
  'الجولات التعليمية — {0}': 'Guided tours — {0}',
  'جولة': 'Tour',
  'خطوات': 'steps',
  '{0} خطوات · ≈ {1} د': '{0} steps · ≈ {1} min',
  'تمّت': 'Done',
  'جديدة': 'New',
  'قريباً': 'Soon',
  'ابدأ': 'Start',
  'أعد': 'Replay',
  'التالي': 'Next',
  'السابق': 'Back',
  'تخطّي الجولة': 'Skip tour',
  'إنهاء': 'Finish',
  '{0} من {1}': '{0} of {1}',
  'جرّبها الآن': 'Try it now',
  'نفّذ الخطوة ليظهر «التالي»، أو اضغط «التالي» للمتابعة دون تنفيذ.': 'Do the step and Next lights up, or press Next to continue without it.',
  'تمّ ✓': 'Done ✓',
  'وضع التدريب (بيانات تجريبية)': 'Training mode (demo data)',
  'وضع التدريب: بيانات تجريبية، لا شيء هنا يمسّ المستودع الحقيقي': 'Training mode: demo data, nothing here touches the real warehouse',
  'الخروج من التدريب': 'Leave training',
  'أهلاً {0}': 'Welcome, {0}',
  'هذه أول مرة تدخل فيها النظام. خذ جولة قصيرة على أهم عمل يومي لك: صرف المواد على الآليات.': 'This is your first time in the system. Take a short tour of your main daily task: issuing parts to machines.',
  'ابدأ الجولة (دقيقتان)': 'Start the tour (2 min)',
  'لاحقاً': 'Later',
  'تجدها في أي وقت من زر «؟» في الشريط العلوي.': 'You can run it any time from the “?” button in the top bar.',
  'أمين المستودع': 'Storekeeper',
  /* الجولات */
  'سند إخراج لآلية': 'Issue voucher to a machine',
  'سند إدخال (استلام)': 'Receiving voucher (IN)',
  'إرجاع مواد': 'Return materials',
  'صرف براميل لنقطة زيوت': 'Barrels to an oil point',
  'طلب شراء': 'Purchase request',
  'الجرد': 'Stocktake',
  'العهدة': 'Custody',
  /* خطوات سند الإخراج */
  'سند إخراج مواد لآلية': 'Issuing parts to a machine',
  'ستتعلم في 7 خطوات كيف تصرف قطعة من المستودع على آلية، فتُخصم من الرصيد وتُحمَّل كلفتها على الآلية. لن يُحفظ شيء حتى تضغط «حفظ».': 'In 7 steps you will learn how to issue a part to a machine: it leaves stock and its cost is charged to the machine. Nothing is saved until you press Save.',
  'جهة الصرف': 'Issue to',
  'للقطع اختر «آلية / مركز كلفة». الزيوت لا تُصرف على آلية: تُصرف براميل إلى «نقطة تزويد زيوت».': 'For parts choose “Machine / cost center”. Oils are never issued to a machine: they go as barrels to an “oil point”.',
  'الآلية': 'Machine',
  'اكتب رقم الآلية أو لوحتها واختر من القائمة. الكلفة ستُحمَّل على مركز كلفتها، ويُملأ الخام تلقائياً.': 'Type the machine number or plate and pick it from the list. The cost goes to its cost center, and the site fills in automatically.',
  'المستلم': 'Receiver',
  'اسم الفني أو السائق الذي استلم القطعة بيده. حقل إلزامي، ويظهر على السند المطبوع للتوقيع.': 'The technician or driver who took the part. Required, and printed on the voucher for signature.',
  'قراءة العداد': 'Hour meter',
  'اختياري: ساعات الآلية الآن. تفيد في متابعة الصيانة الوقائية وعمر القطعة.': 'Optional: the machine hours now. Helps PM tracking and part life.',
  'إضافة المواد': 'Add materials',
  'اكتب رقم القطعة أو اسمها (مثل 1R-0716) واختر من القائمة، أو اضغط Enter بعد كتابة الرقم كاملاً.': 'Type the part number or name (e.g. 1R-0716) and pick it, or press Enter after the full number.',
  'الكمية والكلفة': 'Quantity and cost',
  'اكتب الكمية. يظهر الرصيد المتاح، وتُحسب الكلفة تلقائياً بطريقة FIFO من أقدم فاتورة. إن زادت الكمية عن الرصيد يرفض النظام الحفظ.': 'Type the quantity. The available balance shows, and cost is computed by FIFO from the oldest invoice. If it exceeds the balance, saving is refused.',
  'الحفظ والترحيل': 'Save and post',
  '«حفظ وترحيل السند» يخصم الرصيد ويحمّل الكلفة على الآلية. «حفظ وطباعة» يفتح النموذج للتوقيع. السند يظهر بعدها في «سند صرف» اليومي.': '“Save and post” deducts stock and charges the machine. “Save and print” opens the form for signatures. The voucher then appears in the daily issue log.',
  'أحسنت! أنهيت جولة سند الإخراج': 'Well done! You finished the issue voucher tour',
  'الجولة التالية المقترحة: «إرجاع مواد». تجد كل الجولات من زر «؟» في الأعلى.': 'Suggested next tour: “Return materials”. All tours are under the “?” button at the top.',
  'الجولة التالية': 'Next tour',
});

IC.help = 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3 M12 17h.01';

/* ---- تعريف الجولات: كل جولة لأدوار محددة، وخطواتها تشير لعناصر موجودة فعلاً في الصفحة ---- */
const TOURS = [
  { id: 'in', roles: ['storekeeper'], title: 'سند إدخال (استلام)', mins: 3, steps: 8, soon: 1 },
  {
    id: 'out', roles: ['storekeeper'], title: 'سند إخراج لآلية', mins: 2, route: '/vouchers/new/OUT',
    steps: [
      { title: 'سند إخراج مواد لآلية', body: 'ستتعلم في 7 خطوات كيف تصرف قطعة من المستودع على آلية، فتُخصم من الرصيد وتُحمَّل كلفتها على الآلية. لن يُحفظ شيء حتى تضغط «حفظ».' },
      { el: '#v-dest', title: 'جهة الصرف', body: 'للقطع اختر «آلية / مركز كلفة». الزيوت لا تُصرف على آلية: تُصرف براميل إلى «نقطة تزويد زيوت».' },
      { el: '#v-mach-f', title: 'الآلية', body: 'اكتب رقم الآلية أو لوحتها واختر من القائمة. الكلفة ستُحمَّل على مركز كلفتها، ويُملأ الخام تلقائياً.',
        try: () => { const i = document.querySelector('#v-mach input'); const l = document.querySelector('#v-mach .ac-list'); return !!(i && i.value.trim() && (!l || l.classList.contains('hidden'))); } },
      { el: '#v-emp', up: 1, title: 'المستلم', body: 'اسم الفني أو السائق الذي استلم القطعة بيده. حقل إلزامي، ويظهر على السند المطبوع للتوقيع.' },
      { el: '#v-hm-f', title: 'قراءة العداد', body: 'اختياري: ساعات الآلية الآن. تفيد في متابعة الصيانة الوقائية وعمر القطعة.' },
      { el: '.scan-row', title: 'إضافة المواد', body: 'اكتب رقم القطعة أو اسمها (مثل 1R-0716) واختر من القائمة، أو اضغط Enter بعد كتابة الرقم كاملاً.',
        try: () => !!document.querySelector('#v-lines tr[data-i]') },
      { el: '#v-lines', title: 'الكمية والكلفة', body: 'اكتب الكمية. يظهر الرصيد المتاح، وتُحسب الكلفة تلقائياً بطريقة FIFO من أقدم فاتورة. إن زادت الكمية عن الرصيد يرفض النظام الحفظ.' },
      { el: '#v-save', up: 1, title: 'الحفظ والترحيل', body: '«حفظ وترحيل السند» يخصم الرصيد ويحمّل الكلفة على الآلية. «حفظ وطباعة» يفتح النموذج للتوقيع. السند يظهر بعدها في «سند صرف» اليومي.' },
      { done: 1, title: 'أحسنت! أنهيت جولة سند الإخراج', body: 'الجولة التالية المقترحة: «إرجاع مواد». تجد كل الجولات من زر «؟» في الأعلى.', next: 'ret' },
    ],
  },
  { id: 'ret', roles: ['storekeeper'], title: 'إرجاع مواد', mins: 2, steps: 6, soon: 1 },
  { id: 'oilpt', roles: ['storekeeper'], title: 'صرف براميل لنقطة زيوت', mins: 2, steps: 6, soon: 1 },
  { id: 'pr', roles: ['storekeeper'], title: 'طلب شراء', mins: 2, steps: 7, soon: 1 },
  { id: 'st', roles: ['storekeeper'], title: 'الجرد', mins: 3, steps: 8, soon: 1 },
  { id: 'cus', roles: ['storekeeper'], title: 'العهدة', mins: 2, steps: 5, soon: 1 },
];

/* ---- الحالة: ما أُنجز يُحفظ لكل مستخدم (في البناء الحقيقي: /api/me/prefs/tours) ---- */
const tourKey = () => 'wms_tours_' + ((App.user && App.user.username) || '');
function tourDone() { try { return JSON.parse(localStorage.getItem(tourKey()) || '{}'); } catch (e) { return {}; } }
function tourMark(id) { const d = tourDone(); d[id] = Date.now(); localStorage.setItem(tourKey(), JSON.stringify(d)); }
function toursForMe() { const r = App.user && App.user.role; return TOURS.filter(t => r === 'admin' || t.roles.includes(r)); }
const stepCount = t => Array.isArray(t.steps) ? t.steps.filter(s => s.el).length : t.steps;

/* ---- المحرك ---- */
const Tour = { t: null, i: 0, el: null, timer: null };

function tourStart(id) {
  const t = TOURS.find(x => x.id === id); if (!t || t.soon) return;
  tourMenuClose(); tourWelcomeClose();
  Tour.t = t; Tour.i = 0;
  if (t.route && location.hash.slice(1) !== t.route) { location.hash = t.route; setTimeout(tourWaitReady, 50); } else tourShow();
}
function tourWaitReady(n) {
  n = n || 0; const m = document.querySelector('#main');
  if (m && m.children.length && !m.querySelector('.loading')) return tourShow();
  if (n < 100) setTimeout(() => tourWaitReady(n + 1), 80);
}
function tourEnd(completed) {
  if (Tour.t && completed) tourMark(Tour.t.id);
  clearInterval(Tour.timer); Tour.timer = null; Tour.t = null;
  ['#tour-spot', '#tour-pop', '#tour-shade'].forEach(s => { const e = document.querySelector(s); if (e) e.remove(); });
  document.removeEventListener('keydown', tourKeys, true);
  window.removeEventListener('resize', tourPlace); window.removeEventListener('scroll', tourPlace, true);
  tourBtnBadge();
}
function tourKeys(e) {
  if (!Tour.t) return;
  if (e.key === 'Escape') { e.preventDefault(); tourEnd(false); }
  else if (e.key === 'ArrowLeft' && !e.target.matches('input,textarea,select')) { e.preventDefault(); tourGo(document.dir === 'rtl' ? 1 : -1); }
  else if (e.key === 'ArrowRight' && !e.target.matches('input,textarea,select')) { e.preventDefault(); tourGo(document.dir === 'rtl' ? -1 : 1); }
}
function tourGo(d) {
  const n = Tour.t.steps.length, j = Tour.i + d;
  if (j >= n) return tourEnd(true);
  if (j < 0) return;
  Tour.i = j; tourShow();
}
function tourTarget(s) {
  if (!s.el) return null; let e = document.querySelector(s.el);
  if (e && s.up) e = e.closest('.fld') || e.parentElement;
  if (!e || e.hidden || !e.getClientRects().length) return null;
  return e;
}
function tourShow() {
  const t = Tour.t, s = t.steps[Tour.i];
  let shade = document.querySelector('#tour-shade'), spot = document.querySelector('#tour-spot'), pop = document.querySelector('#tour-pop');
  if (!pop) {
    shade = document.createElement('div'); shade.id = 'tour-shade';
    spot = document.createElement('div'); spot.id = 'tour-spot';
    pop = document.createElement('div'); pop.id = 'tour-pop'; pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-live', 'polite');
    document.body.append(shade, spot, pop);
    document.addEventListener('keydown', tourKeys, true);
    window.addEventListener('resize', tourPlace); window.addEventListener('scroll', tourPlace, true);
  }
  const el = tourTarget(s);
  // خطوة بلا عنصر ظاهر (مثل «قراءة العداد» مخفية عند اختيار نقطة زيوت) تُتخطّى تلقائياً
  if (s.el && !el) return tourGo(1);
  Tour.el = el;
  const real = t.steps.filter(x => x.el), k = real.indexOf(s) + 1;
  const center = !el;
  pop.className = 'tour-pop' + (center ? ' center' : '') + (s.done ? ' done' : '');
  spot.hidden = center; shade.hidden = !center;
  let h = '<div class="tp-hd">' + (s.done ? '<span class="tp-ok">' + icon('check', 18) + '</span>' : '<span class="tp-ic">' + icon('help', 18) + '</span>') +
    '<span class="tp-tour">' + esc(T('جولة')) + ': ' + esc(T(t.title)) + '</span>' +
    '<button type="button" class="tp-x" data-tp="skip" aria-label="' + esc(T('تخطّي الجولة')) + '">×</button></div>';
  h += '<h3>' + esc(T(s.title)) + '</h3><p>' + esc(T(s.body)) + '</p>';
  if (s.try) h += '<div class="tp-try" id="tp-try"><b>' + esc(T('جرّبها الآن')) + '</b> ' + esc(T('نفّذ الخطوة ليظهر «التالي»، أو اضغط «التالي» للمتابعة دون تنفيذ.')) + '</div>';
  h += '<div class="tp-ft">';
  if (k) h += '<span class="tp-n">' + esc(T('{0} من {1}', k, real.length)) + '</span><span class="tp-dots">' + real.map((x, j) => '<i class="' + (j < k - 1 ? 'past' : j === k - 1 ? 'on' : '') + '"></i>').join('') + '</span>';
  else h += '<span class="tp-n">' + esc(T('{0} خطوات · ≈ {1} د', real.length, t.mins)) + '</span>';
  h += '<span class="tp-sp"></span>';
  if (Tour.i > 0 && !s.done) h += '<button type="button" class="btn" data-tp="prev">' + esc(T('السابق')) + '</button>';
  if (s.done) {
    if (s.next) h += '<button type="button" class="btn" data-tp="nexttour">' + esc(T('الجولة التالية')) + '</button>';
    h += '<button type="button" class="btn primary" data-tp="next">' + esc(T('إنهاء')) + '</button>';
  } else h += '<button type="button" class="btn primary" data-tp="next">' + esc(Tour.i === 0 ? T('ابدأ') : T('التالي')) + '</button>';
  h += '</div>';
  pop.innerHTML = h;
  pop.querySelectorAll('[data-tp]').forEach(b => b.onclick = () => {
    const a = b.dataset.tp;
    if (a === 'next') tourGo(1); else if (a === 'prev') tourGo(-1); else if (a === 'skip') tourEnd(false);
    else if (a === 'nexttour') { tourEnd(true); tourMenuOpen(); }
  });
  clearInterval(Tour.timer); Tour.timer = null;
  if (s.try) {
    const chk = () => { const ok = s.try(); const b = document.querySelector('#tp-try'); if (b) { b.classList.toggle('ok', ok); if (ok) b.innerHTML = '<b>' + esc(T('تمّ ✓')) + '</b>'; } if (ok) { clearInterval(Tour.timer); Tour.timer = null; } };
    Tour.timer = setInterval(chk, 300);
  }
  if (el) el.scrollIntoView({ block: 'center', behavior: 'instant' });
  tourPlace();
  const nb = pop.querySelector('[data-tp=next]'); if (nb) nb.focus({ preventScroll: true });
}
function tourPlace() {
  const pop = document.querySelector('#tour-pop'), spot = document.querySelector('#tour-spot'); if (!pop || !Tour.t) return;
  const el = Tour.el; const vw = innerWidth, vh = innerHeight, phone = vw <= 640;
  if (!el) { pop.style.cssText = ''; return; }
  const r = el.getBoundingClientRect(), pad = 6;
  Object.assign(spot.style, { top: (r.top - pad) + 'px', left: (r.left - pad) + 'px', width: (r.width + pad * 2) + 'px', height: (r.height + pad * 2) + 'px' });
  if (phone) {  // على الهاتف: لوحة سفلية فوق الشريط السفلي، أو علوية إن كان العنصر في النصف السفلي
    const bn = document.querySelector('#rd-bnav'), bh = bn && bn.offsetParent !== null ? bn.offsetHeight : 0;
    const low = r.top + r.height / 2 > vh * 0.5;
    pop.classList.toggle('sheet-top', low); pop.classList.add('sheet');
    pop.style.cssText = low ? 'top:8px' : 'bottom:' + (bh + 8) + 'px';
    return;
  }
  pop.classList.remove('sheet', 'sheet-top');
  const pw = Math.min(380, vw - 24); pop.style.width = pw + 'px';
  const ph = pop.offsetHeight, gap = 14;
  let top = r.bottom + gap, side = 'below';
  if (top + ph > vh - 8 && r.top - gap - ph > 8) { top = r.top - gap - ph; side = 'above'; }
  if (top + ph > vh - 8) top = Math.max(8, vh - ph - 8);
  const rtl = document.dir === 'rtl';
  let left = rtl ? r.right - pw : r.left;
  left = Math.max(12, Math.min(left, vw - pw - 12));
  pop.style.top = top + 'px'; pop.style.left = left + 'px';
  pop.dataset.side = side;
  const ax = Math.max(18, Math.min((rtl ? r.right - 28 : r.left + 28) - left, pw - 18));
  pop.style.setProperty('--ax', ax + 'px');
}

/* ---- زر «؟» في الشريط العلوي وقائمة الجولات ---- */
function tourBtn() {
  const tu = document.querySelector('#top .top-user'); if (!tu || document.querySelector('#tour-btn')) return;
  if (!toursForMe().length) return;
  const b = document.createElement('button'); b.type = 'button'; b.id = 'tour-btn'; b.className = 'tour-btn';
  b.title = T('الجولات التعليمية'); b.setAttribute('aria-label', T('الجولات التعليمية'));
  b.innerHTML = icon('help', 18) + '<span class="tb-l">' + esc(T('الجولات التعليمية')) + '</span><span class="tb-n" hidden></span>';
  tu.insertBefore(b, tu.firstChild);
  b.onclick = e => { e.stopPropagation(); document.querySelector('#tour-menu') ? tourMenuClose() : tourMenuOpen(); };
  tourBtnBadge();
}
function tourBtnBadge() {
  const n = document.querySelector('#tour-btn .tb-n'); if (!n) return;
  const d = tourDone(), left = toursForMe().filter(t => !t.soon && !d[t.id]).length;
  n.hidden = !left; n.textContent = left;
}
function tourMenuOpen() {
  tourMenuClose(); const b = document.querySelector('#tour-btn'); if (!b) return;
  const d = tourDone(), m = document.createElement('div'); m.id = 'tour-menu'; m.className = 'tour-menu';
  const role = App.user && App.user.role_label ? T(App.user.role_label) : '';
  let h = '<div class="tm-hd">' + icon('help', 18) + '<b>' + esc(T('الجولات التعليمية — {0}', role)) + '</b></div><div class="tm-list">';
  toursForMe().forEach(t => {
    const st = t.soon ? '<span class="tm-st soon">' + esc(T('قريباً')) + '</span>' : d[t.id] ? '<span class="tm-st ok">' + icon('check', 14) + esc(T('تمّت')) + '</span>' : '<span class="tm-st new">' + esc(T('جديدة')) + '</span>';
    h += '<button type="button" class="tm-it' + (t.soon ? ' dis' : '') + '" data-tour="' + esc(t.id) + '"' + (t.soon ? ' disabled' : '') + '><span class="tm-t"><b>' + esc(T(t.title)) + '</b><small>' + esc(T('{0} خطوات · ≈ {1} د', stepCount(t), t.mins)) + '</small></span>' + st + '</button>';
  });
  h += '</div><label class="tm-train"><input type="checkbox" id="tm-train"' + (document.body.classList.contains('training') ? ' checked' : '') + '> ' + esc(T('وضع التدريب (بيانات تجريبية)')) + '</label>';
  m.innerHTML = h; document.body.appendChild(m);
  const r = b.getBoundingClientRect(), rtl = document.dir === 'rtl', w = Math.min(340, innerWidth - 16);
  m.style.width = w + 'px'; m.style.top = (r.bottom + 8) + 'px';
  m.style.left = Math.max(8, Math.min(rtl ? r.left : r.right - w, innerWidth - w - 8)) + 'px';
  m.querySelectorAll('[data-tour]').forEach(x => x.onclick = () => tourStart(x.dataset.tour));
  m.querySelector('#tm-train').onchange = e => tourTraining(e.target.checked);
  setTimeout(() => document.addEventListener('click', tourMenuOutside), 0);
}
function tourMenuOutside(e) { const m = document.querySelector('#tour-menu'); if (m && !m.contains(e.target)) tourMenuClose(); }
function tourMenuClose() { const m = document.querySelector('#tour-menu'); if (m) m.remove(); document.removeEventListener('click', tourMenuOutside); }

/* ---- شريط وضع التدريب (المعاينة تُظهر الشكل فقط؛ التبديل الفعلي للقاعدة قرار مفتوح) ---- */
function tourTraining(on) {
  document.body.classList.toggle('training', !!on);
  let bar = document.querySelector('#training-bar');
  if (on && !bar) {
    bar = document.createElement('div'); bar.id = 'training-bar';
    bar.innerHTML = '<span>' + icon('help', 16) + esc(T('وضع التدريب: بيانات تجريبية، لا شيء هنا يمسّ المستودع الحقيقي')) + '</span><button type="button" class="btn sm" id="tb-exit">' + esc(T('الخروج من التدريب')) + '</button>';
    const tb = document.querySelector('#topbar'); (tb || document.body).appendChild(bar);
    bar.querySelector('#tb-exit').onclick = () => tourTraining(false);
  } else if (!on && bar) bar.remove();
}

/* ---- الترحيب أول دخول (مرة واحدة لكل مستخدم) ---- */
function tourWelcome() {
  if (localStorage.getItem(tourKey() + '_seen')) return;
  const mine = toursForMe().find(t => !t.soon); if (!mine) return;
  localStorage.setItem(tourKey() + '_seen', '1');
  const sh = document.createElement('div'); sh.id = 'tour-welcome'; sh.className = 'tour-welcome';
  sh.innerHTML = '<div class="tw-card" role="dialog"><div class="tw-hz"></div><div class="tw-bd"><span class="tw-ic">' + icon('help', 28) + '</span>' +
    '<h2>' + esc(T('أهلاً {0}', App.user.full_name || '')) + '</h2><p>' + esc(T('هذه أول مرة تدخل فيها النظام. خذ جولة قصيرة على أهم عمل يومي لك: صرف المواد على الآليات.')) + '</p>' +
    '<div class="tw-ft"><button type="button" class="btn primary" id="tw-go">' + esc(T('ابدأ الجولة (دقيقتان)')) + '</button><button type="button" class="btn" id="tw-later">' + esc(T('لاحقاً')) + '</button></div>' +
    '<small class="muted">' + esc(T('تجدها في أي وقت من زر «؟» في الشريط العلوي.')) + '</small></div></div>';
  document.body.appendChild(sh);
  sh.querySelector('#tw-go').onclick = () => tourStart(mine.id);
  sh.querySelector('#tw-later').onclick = tourWelcomeClose;
}
function tourWelcomeClose() { const w = document.querySelector('#tour-welcome'); if (w) w.remove(); }

/* ---- الربط: بعد بناء الهيكل (في البناء الحقيقي: من buildShell كما في ux.js) ---- */
function tourInit() { tourBtn(); }
