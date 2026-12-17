/* الجولات التعليمية داخل النظام: جولة رئيسية لكل دور (إضاءة على العنصر + فقاعة شرح).
   تُحمَّل بعد ux.js وقبل boot.js. بلا مكتبات وبلا JS داخل HTML (CSP).
   الحالة لكل مستخدم في الخادم: /api/me/prefs/tours = { done: { id: وقت }, seen: 1 } */
'use strict';

IC.help = 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3 M12 17h.01';

/* تعريف الجولات.
   perms: تظهر الجولة لمن يملك أياً منها. main: الأدوار التي تُعرض عليها الجولة في الترحيب أول دخول.
   خطوة: el = العنصر، up = أضئ الحقل كاملاً (.fld)، page = مسار الصفحة إن اختلف عن route،
   go = دالة تفتح الصفحة المطلوبة، try = شرط «جرّبها الآن» (يتحول أخضر عند تنفيذه). */
const TOURS = [
  {
    id: 'out', perms: ['issue_create'], main: ['storekeeper', 'store_manager', 'store_assistant'],
    title: 'سند إخراج لآلية', mins: 2, route: '/vouchers/new/OUT',
    steps: [
      { title: 'سند إخراج مواد لآلية', body: 'ستتعلم في 7 خطوات كيف تصرف قطعة من المستودع على آلية، فتُخصم من الرصيد وتُحمَّل كلفتها على الآلية. لن يُحفظ شيء حتى تضغط «حفظ».' },
      { el: '#v-dest', title: 'جهة الصرف', body: 'للقطع اختر «آلية / مركز كلفة». الزيوت لا تُصرف على آلية: تُصرف براميل إلى «نقطة تزويد زيوت».' },
      { el: '#v-mach-f', title: 'الآلية', body: 'اكتب رقم الآلية أو لوحتها واختر من القائمة. الكلفة ستُحمَّل على مركز كلفتها، ويُملأ الخام تلقائياً.', try: () => tourPicked('#v-mach') },
      { el: '#v-emp', up: 1, title: 'المستلم', body: 'اسم الفني أو السائق الذي استلم القطعة بيده. حقل إلزامي، ويظهر على السند المطبوع للتوقيع.' },
      { el: '#v-hm-f', title: 'قراءة العداد', body: 'اختياري: ساعات الآلية الآن. تفيد في متابعة الصيانة الوقائية وعمر القطعة.' },
      { el: '.scan-row', title: 'إضافة المواد', body: 'اكتب رقم القطعة أو اسمها واختر من القائمة، أو اضغط Enter بعد كتابة الرقم كاملاً.', try: () => !!$('#v-lines tr[data-i]') },
      { el: '#v-lines', title: 'الكمية والكلفة', body: 'اكتب الكمية. يظهر الرصيد المتاح، وتُحسب الكلفة تلقائياً بطريقة FIFO من أقدم فاتورة. إن زادت الكمية عن الرصيد يرفض النظام الحفظ.' },
      { el: '#v-save', title: 'الحفظ والترحيل', body: '«حفظ وترحيل السند» يخصم الرصيد ويحمّل الكلفة على الآلية. «حفظ وطباعة» يفتح النموذج للتوقيع. السند يظهر بعدها في «سند صرف» اليومي.' },
      { done: 1, title: 'أحسنت! أنهيت جولة سند الإخراج', body: 'تجد كل الجولات في أي وقت من زر «؟» في الشريط العلوي.' },
    ],
  },
  {
    id: 'oils', perms: ['wo_manage'], main: ['mech_engineer', 'maintenance'],
    title: 'نموذج الزيوت اليومي', mins: 2, route: '/oils/entry',
    steps: [
      { title: 'نموذج الزيوت اليومي', body: 'ستتعلم في 6 خطوات كيف تُدخل ورقة التزويد اليومية لنقطة زيوت: لكل آلية الحجرة والسائل واللترات، فتُحمَّل على مركز كلفتها.' },
      { el: '#oe-p', up: 1, title: 'نقطة التزويد', body: 'اختر النقطة التي جاءت منها الورقة. رصيد النقطة هو البراميل المستلمة من المستودع، ويُخصم منه ما تُدخله هنا باللتر.' },
      { el: '#oe-d', up: 1, title: 'التاريخ', body: 'تاريخ الورقة نفسها وليس يوم الإدخال. لا يُقبل تاريخ في المستقبل.' },
      { el: '#oe-rows tr .oe-m', title: 'الآلية', body: 'اختر الآلية من القائمة، واكتب قراءة العداد في الخانة التالية إن كانت على الورقة.', try: () => tourPicked('#oe-rows tr .oe-m') },
      { el: '#oe-rows tr', title: 'الحجرة والسائل واللترات', body: 'اختر الحجرة فيُقترح السائل من مواصفات الموديل. النوع «تزويد / إضافة» للإضافة العادية، و«غيار دوري» يقترح سعة الحجرة ويحسب العادم. الإضافة الكبيرة تحتاج سبباً.' },
      { el: '#oe-save', title: 'الحفظ', body: '«سطر جديد» لكل آلية أخرى، ثم «حفظ النموذج». إن لم يكن في النقطة تزويد ذلك اليوم اضغط «لا يوجد تزويد في هذا اليوم» حتى لا يُعدّ النموذج ناقصاً.' },
      { el: '#oe-list', title: 'المُسجَّل في هذا اليوم', body: 'هنا يظهر ما حُفظ لهذه النقطة في هذا التاريخ. راجعه مقابل الورقة قبل أن تنتقل لنقطة أخرى.' },
      { done: 1, title: 'أحسنت! أنهيت جولة نموذج الزيوت', body: 'تجد كل الجولات في أي وقت من زر «؟» في الشريط العلوي.' },
    ],
  },
  {
    id: 'pr', perms: ['pr_approve'], main: ['maint_manager', 'manager'],
    title: 'اعتماد طلب شراء', mins: 2, route: '/prs?status=pending',
    steps: [
      { title: 'اعتماد طلبات الشراء', body: 'ستتعلم في 6 خطوات كيف تراجع طلب شراء رفعه المهندس أو المستودع، ثم تعتمده أو ترفضه.' },
      { el: '#pr-ch', title: 'حالات الطلبات', body: '«بانتظار الاعتماد» هي الطلبات التي تنتظر قرارك. باقي الأزرار تعرض الطلبات حسب مرحلتها حتى الاستلام.' },
      { el: '#pr-tbl', title: 'قائمة الطلبات', body: 'كل سطر طلب: رقمه والآلية والأولوية والقيمة التقديرية. اضغط على طلب لفتحه، أو اضغط «التالي» لنفتح أول طلب بانتظار الاعتماد.' },
      { el: '.prf-head', page: /^\/prs\/\d+$/, go: tourOpenPendingPR, title: 'بيانات الطلب', body: 'الآلية ورقم الشصي والعداد والغرض ومقدم الطلب، كما في نموذج الشركة المطبوع.' },
      { el: '#pd-l', page: /^\/prs\/\d+$/, title: 'المواد المطلوبة', body: 'قارن الكمية بالرصيد الحالي واستهلاك السنة الماضية والحالية قبل القرار. المواد المتوفرة في المستودع لا تُطلب من المورد بل تُحجز للآلية.' },
      { el: '[data-st="approved"]', page: /^\/prs\/\d+$/, title: 'اعتماد أو رفض', body: '«اعتماد» ينقل الطلب إلى «معتمد» ليطلبه المستودع من المورد. «رفض» يطلب كتابة السبب. كل تغيير يُسجَّل في «سجل الحالات».' },
      { el: '#pd-att', page: /^\/prs\/\d+$/, title: 'النسخة الموقّعة', body: 'بعد التوقيع على النموذج الورقي ارفع صورته هنا لتبقى مع الطلب.' },
      { done: 1, title: 'أحسنت! أنهيت جولة اعتماد طلب الشراء', body: 'تجد كل الجولات في أي وقت من زر «؟» في الشريط العلوي.' },
    ],
  },
];

const Tour = { t: null, i: 0, el: null, timer: null, st: null };

/* ---------------------------------------------------------------- الحالة */
async function tourState() {
  if (Tour.st) return Tour.st;
  try { const p = await GET('/api/me/prefs/tours'); Tour.st = p && p.data && typeof p.data === 'object' ? p.data : {}; } catch (e) { Tour.st = {}; }
  if (!Tour.st.done) Tour.st.done = {};
  return Tour.st;
}
async function tourSave(patch) {
  const st = await tourState(); Object.assign(st, patch);
  try { await PUT('/api/me/prefs/tours', { data: st }); } catch (e) { }
}
const tourPath = () => location.hash.slice(1).split('?')[0] || '/';
function tourPicked(sel) { const b = $(sel); if (!b) return false; const i = $('input', b), l = $('.ac-list', b); return !!(i && i.value.trim() && (!l || l.classList.contains('hidden'))); }
function toursForMe() { return TOURS.filter(t => can(...t.perms)); }
function tourMain() { const r = App.user && App.user.role; return toursForMe().find(t => t.main.includes(r)); }
const tourSteps = t => t.steps.filter(s => s.el).length;

async function tourOpenPendingPR() {
  const r = await GET('/api/prs' + qs({ status: 'pending' })).catch(() => []);
  const p = (r || [])[0];
  if (!p) { toast(T('لا يوجد طلب بانتظار الاعتماد الآن، فانتهت الجولة هنا.')); tourEnd(false); return; }
  go('#/prs/' + p.id);
}

/* ---------------------------------------------------------------- المحرك */
function tourStart(id) {
  const t = TOURS.find(x => x.id === id); if (!t) return;
  tourMenuClose(); tourWelcomeClose(); tourEnd(false);
  Tour.t = t; Tour.i = 0;
  if (location.hash.slice(1) !== t.route) go('#' + t.route); else tourShow();
}
function tourEnd(completed) {
  const id = Tour.t && Tour.t.id;
  if (id && completed) tourState().then(st => { st.done[id] = Date.now(); return tourSave({}); }).then(tourBadge);
  clearInterval(Tour.timer); Tour.timer = null; Tour.t = null; Tour.el = null; document.body.classList.remove('tour-on');
  ['#tour-spot', '#tour-pop', '#tour-shade'].forEach(s => { const e = $(s); if (e) e.remove(); });
  document.removeEventListener('keydown', tourKeys, true);
  window.removeEventListener('resize', tourPlace); window.removeEventListener('scroll', tourPlace, true);
}
function tourFinish() { tourEnd(true); }
function tourKeys(e) {
  if (!Tour.t) return;
  const typing = e.target.matches && e.target.matches('input,textarea,select');
  if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); tourEnd(false); }
  else if (!typing && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) { e.preventDefault(); tourGo((e.key === 'ArrowLeft') === (document.dir === 'rtl') ? 1 : -1); }
}
function tourGo(d) {
  const n = Tour.t.steps.length, j = Tour.i + d;
  if (j >= n) return tourFinish();
  if (j < 0) return;
  Tour.i = j; tourShow(d);
}
function tourTarget(s) {
  if (!s.el) return null; let e = $(s.el);
  if (e && s.up) e = e.closest('.fld') || e.parentElement;
  if (!e || !e.getClientRects().length) return null;
  return e;
}
/* يُستدعى بعد كل تنقّل: إن غادر المستخدم صفحة الجولة تنتهي، وإن فتح الصفحة التالية بنفسه تتقدم */
function tourAfterNav() {
  if (!Tour.t) return;
  const s = Tour.t.steps[Tour.i], p = tourPath(), route = Tour.t.route.split('?')[0];
  const ok = x => x.page ? x.page.test(p) : p === route;
  if (s.done || ok(s)) return tourShow();
  const j = Tour.t.steps.findIndex((x, k) => k > Tour.i && x.page && x.page.test(p));
  if (j > 0) { Tour.i = j; return tourShow(); }
  tourEnd(false);
}
async function tourShow(dir) {
  const t = Tour.t; if (!t) return;
  const s = t.steps[Tour.i], p = tourPath();
  if (s.page && !s.page.test(p)) { if (s.go) await s.go(); return; }   // التنقل يعيد استدعاء tourAfterNav
  const el = tourTarget(s);
  if (s.el && !el) return tourGo(dir || 1);   // عنصر غير ظاهر (مثل العداد عند اختيار نقطة زيوت): تتخطّاه
  let shade = $('#tour-shade'), spot = $('#tour-spot'), pop = $('#tour-pop');
  if (!pop) {
    shade = document.createElement('div'); shade.id = 'tour-shade';
    spot = document.createElement('div'); spot.id = 'tour-spot';
    pop = document.createElement('div'); pop.id = 'tour-pop'; pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-live', 'polite');
    document.body.append(shade, spot, pop);
    document.addEventListener('keydown', tourKeys, true);
    window.addEventListener('resize', tourPlace); window.addEventListener('scroll', tourPlace, true);
  }
  Tour.el = el; document.body.classList.add('tour-on');
  const real = t.steps.filter(x => x.el), k = real.indexOf(s) + 1;
  pop.className = 'tour-pop' + (el ? '' : ' center') + (s.done ? ' done' : '');
  spot.hidden = !el; shade.hidden = !!el;
  let h = '<div class="tp-hd"><span class="' + (s.done ? 'tp-ok' : 'tp-ic') + '">' + icon(s.done ? 'check' : 'help', 18) + '</span>' +
    '<span class="tp-tour">' + esc(T('جولة: {0}', T(t.title))) + '</span>' +
    '<button type="button" class="tp-x" data-tp="skip" title="' + esc(T('تخطّي الجولة')) + '" aria-label="' + esc(T('تخطّي الجولة')) + '">×</button></div>' +
    '<h3>' + esc(T(s.title)) + '</h3><p>' + esc(T(s.body)) + '</p>';
  if (s.try) h += '<div class="tp-try" id="tp-try"><b>' + esc(T('جرّبها الآن')) + '</b> ' + esc(T('نفّذ الخطوة بنفسك، أو اضغط «التالي» للمتابعة دون تنفيذ.')) + '</div>';
  h += '<div class="tp-ft">';
  if (k) h += '<span class="tp-n">' + esc(T('{0} من {1}', k, real.length)) + '</span><span class="tp-dots">' + real.map((x, j) => '<i class="' + (j < k - 1 ? 'past' : j === k - 1 ? 'on' : '') + '"></i>').join('') + '</span>';
  else if (!s.done) h += '<span class="tp-n">' + esc(T('{0} خطوات · ≈ {1} د', real.length, t.mins)) + '</span>';
  h += '<span class="tp-sp"></span>';
  if (Tour.i > 0 && !s.done && !(s.page && !(t.steps[Tour.i - 1].page))) h += '<button type="button" class="btn" data-tp="prev">' + esc(T('السابق')) + '</button>';
  h += '<button type="button" class="btn primary" data-tp="next">' + esc(s.done ? T('إنهاء') : Tour.i === 0 ? T('ابدأ') : T('التالي')) + '</button></div>';
  pop.innerHTML = h;
  $$('[data-tp]', pop).forEach(b => b.onclick = () => { const a = b.dataset.tp; if (a === 'next') tourGo(1); else if (a === 'prev') tourGo(-1); else tourEnd(false); });
  clearInterval(Tour.timer); Tour.timer = null;
  if (s.try) {
    const chk = () => { if (!Tour.t || !s.try()) return; const b = $('#tp-try'); if (b) { b.classList.add('ok'); b.innerHTML = '<b>' + esc(T('تمّ ✓')) + '</b>'; } clearInterval(Tour.timer); Tour.timer = null; };
    Tour.timer = setInterval(chk, 300); chk();
  }
  if (el) el.scrollIntoView({ block: 'center', behavior: 'instant' });
  tourPlace();
  const nb = $('[data-tp=next]', pop); if (nb) nb.focus({ preventScroll: true });
}
function tourPlace() {
  const pop = $('#tour-pop'), spot = $('#tour-spot'); if (!pop || !Tour.t) return;
  const el = Tour.el;
  if (!el) { pop.style.cssText = ''; pop.classList.remove('sheet', 'sheet-top'); return; }
  if (!el.isConnected) return;
  const vw = innerWidth, vh = innerHeight, r = el.getBoundingClientRect(), pad = 6;
  Object.assign(spot.style, { top: (r.top - pad) + 'px', left: (r.left - pad) + 'px', width: (r.width + pad * 2) + 'px', height: (r.height + pad * 2) + 'px' });
  if (vw <= 640) {  // الهاتف: لوحة بعرض الشاشة فوق الشريط السفلي، أو أعلى الشاشة إن كان العنصر في نصفها السفلي
    const bn = $('#rd-bnav'), bh = bn && bn.offsetParent !== null ? bn.offsetHeight : 0, low = r.top + r.height / 2 > vh * 0.5;
    pop.classList.add('sheet'); pop.removeAttribute('data-side');
    pop.style.cssText = low ? 'top:8px' : 'bottom:' + (bh + 8) + 'px';
    return;
  }
  pop.classList.remove('sheet');
  const pw = Math.min(380, vw - 24); pop.style.cssText = 'width:' + pw + 'px';
  const ph = pop.offsetHeight, gap = 14, rtl = document.dir === 'rtl';
  let top = r.bottom + gap, side = 'below';
  if (top + ph > vh - 8 && r.top - gap - ph > 8) { top = r.top - gap - ph; side = 'above'; }
  if (top + ph > vh - 8) { top = Math.max(8, vh - ph - 8); side = ''; }
  const left = Math.max(12, Math.min(rtl ? r.right - pw : r.left, vw - pw - 12));
  pop.style.top = top + 'px'; pop.style.left = left + 'px';
  if (side) pop.dataset.side = side; else pop.removeAttribute('data-side');
  pop.style.setProperty('--ax', Math.max(18, Math.min((rtl ? r.right - 28 : r.left + 28) - left, pw - 18)) + 'px');
}

/* ---------------------------------------------------------------- زر «؟» وقائمة الجولات */
function tourBtn() {
  const tu = $('#top .top-user'); if (!tu || $('#tour-btn') || !toursForMe().length) return;
  const b = document.createElement('button'); b.type = 'button'; b.id = 'tour-btn'; b.className = 'tour-btn';
  b.title = T('الجولات التعليمية'); b.setAttribute('aria-label', T('الجولات التعليمية'));
  b.innerHTML = icon('help', 18) + '<span class="tb-l">' + esc(T('الجولات التعليمية')) + '</span> <span class="tb-n" hidden></span>';
  tu.insertBefore(b, tu.firstChild);
  b.onclick = e => { e.stopPropagation(); if ($('#tour-menu')) tourMenuClose(); else tourMenuOpen(); };
  tourBadge();
}
async function tourBadge() {
  const n = $('#tour-btn .tb-n'); if (!n) return;
  const st = await tourState(), left = toursForMe().filter(t => !st.done[t.id]).length;
  n.hidden = !left; n.textContent = left;
  n.parentElement.setAttribute('aria-label', T('الجولات التعليمية') + (left ? ': ' + left : ''));  // الاسم يحوي الرقم الظاهر
}
async function tourMenuOpen() {
  tourMenuClose(); const b = $('#tour-btn'); if (!b) return;
  const st = await tourState(), m = document.createElement('div'); m.id = 'tour-menu'; m.className = 'tour-menu';
  let h = '<div class="tm-hd">' + icon('help', 18) + '<b>' + esc(T('الجولات التعليمية')) + '</b></div><div class="tm-list">';
  toursForMe().forEach(t => {
    const done = st.done[t.id];
    h += '<button type="button" class="tm-it" data-tour="' + esc(t.id) + '"><span class="tm-t"><b>' + esc(T(t.title)) + '</b><small>' + esc(T('{0} خطوات · ≈ {1} د', tourSteps(t), t.mins)) + '</small></span>' +
      (done ? '<span class="tm-st ok">' + icon('check', 14) + esc(T('تمّت')) + '</span>' : '<span class="tm-st new">' + esc(T('جديدة')) + '</span>') + '</button>';
  });
  m.innerHTML = h + '</div>'; document.body.appendChild(m);
  const r = b.getBoundingClientRect(), rtl = document.dir === 'rtl', w = Math.min(340, innerWidth - 16);
  m.style.width = w + 'px'; m.style.top = (r.bottom + 8) + 'px';
  m.style.left = Math.max(8, Math.min(rtl ? r.left : r.right - w, innerWidth - w - 8)) + 'px';
  $$('[data-tour]', m).forEach(x => x.onclick = () => tourStart(x.dataset.tour));
  setTimeout(() => { document.addEventListener('click', tourMenuOutside); document.addEventListener('keydown', tourMenuEsc); }, 0);
}
function tourMenuOutside(e) { const m = $('#tour-menu'); if (m && !m.contains(e.target)) tourMenuClose(); }
function tourMenuEsc(e) { if (e.key === 'Escape') tourMenuClose(); }
function tourMenuClose() { const m = $('#tour-menu'); if (m) m.remove(); document.removeEventListener('click', tourMenuOutside); document.removeEventListener('keydown', tourMenuEsc); }

/* ---------------------------------------------------------------- الترحيب أول دخول (مرة واحدة لكل مستخدم)
   قرار حمزة 2026-12-12: الترحيب في نسخة التدريب فقط؛ النظام الحقيقي يبقى فيه زر «؟» للجولات بلا ترحيب */
async function tourWelcome(tries) {
  if (!isTraining()) return;
  const mine = tourMain(); if (!mine) return;
  if ($('.rd-shift') || $('#modals .overlay')) { if ((tries || 0) < 120) setTimeout(() => { if (App.user) tourWelcome((tries || 0) + 1); }, 1000); return; }   // بعد مذكرة الوردية أو أي نافذة مفتوحة
  const st = await tourState(); if (st.seen || $('#tour-welcome') || !App.user) return;
  await tourSave({ seen: 1 });
  const sh = document.createElement('div'); sh.id = 'tour-welcome'; sh.className = 'tour-welcome';
  sh.innerHTML = '<div class="tw-card" role="dialog" aria-modal="true"><div class="tw-hz"></div><div class="tw-bd"><span class="tw-ic">' + icon('help', 28) + '</span>' +
    '<h2>' + esc(T('أهلاً {0}', App.user.full_name || '')) + '</h2><p>' + esc(T('هذه أول مرة تدخل فيها النظام. خذ جولة قصيرة على أهم عمل يومي لك: {0}.', T(mine.title))) + '</p>' +
    '<div class="tw-ft"><button type="button" class="btn primary" id="tw-go">' + esc(T('ابدأ الجولة (دقيقتان)')) + '</button><button type="button" class="btn" id="tw-later">' + esc(T('لاحقاً')) + '</button></div>' +
    '<small class="muted">' + esc(T('تجدها في أي وقت من زر «؟» في الشريط العلوي.')) + '</small></div></div>';
  document.body.appendChild(sh);
  $('#tw-go').onclick = () => tourStart(mine.id);
  $('#tw-later').onclick = tourWelcomeClose;
}
function tourWelcomeClose() { const w = $('#tour-welcome'); if (w) w.remove(); }

/* ---------------------------------------------------------------- الربط مع الهيكل والتنقل والخروج */
const _tourShell0 = buildShell;
buildShell = function () { _tourShell0(); try { Tour.st = null; tourBtn(); setTimeout(() => { if (App.user) tourWelcome(); }, 600); } catch (e) { console.error('tour', e); } };
const _tourNav0 = navigate;   // مستمع hashchange في ux.js يستدعي navigate العامة، فيصل إلى هذا الغلاف
navigate = async function () { tourMenuClose(); await _tourNav0(); try { tourAfterNav(); } catch (e) { console.error('tour', e); } };
const _tourLogout0 = logout;
logout = async function () { tourEnd(false); tourMenuClose(); tourWelcomeClose(); Tour.st = null; const b = $('#tour-btn'); if (b) b.remove(); return _tourLogout0(); };

/* ---------------------------------------------------------------- نسخة التدريب المستقلة (config.ini: mode = training) */
const TRAIN_ROLES = { storekeeper: ['أمين المستودع', 'صرف وإدخال وإرجاع وجرد', 'box'], mech_engineer: ['مهندس الميكانيك', 'نموذج الزيوت والعدادات والصيانة', 'gear'], maint_manager: ['مدير الصيانة', 'اعتماد الطلبات والتقارير والكلف', 'chart'] };
const isTraining = () => !!(App.status && App.status.training);
function trainBar(inTop) {
  let b = $('#training-bar'); if (b) b.remove();
  b = document.createElement('div'); b.id = 'training-bar'; b.className = 'training-bar' + (inTop ? '' : ' fixed');
  b.innerHTML = '<span>' + icon('help', 16) + esc(T('نسخة التدريب: بيانات تجريبية، لا شيء هنا يمسّ المستودع الحقيقي')) + '</span>' +
    (inTop && App.user && ['developer', 'admin'].includes(App.user.role) ? '<button type="button" class="btn sm" id="tr-reset">' + esc(T('إعادة ضبط البيانات')) + '</button>' : '');
  if (inTop) $('#topbar').appendChild(b); else document.body.prepend(b);
  const r = $('#tr-reset');
  if (r) r.onclick = async () => {
    if (!await confirmBox(T('إعادة الضبط تمسح كل ما أدخله المتدرّبون وتعيد البيانات التجريبية كما كانت، وتُخرج الجميع. متابعة؟'), { danger: true })) return;
    try { await POST('/api/training/reset'); location.hash = ''; location.reload(); } catch (e) { toastErr(e); }
  };
}
const _tourLogin0 = showLogin;
showLogin = function () {
  _tourLogin0();
  if (!isTraining()) return;
  document.body.classList.add('is-training'); trainBar(false);
  const roles = (App.status.training_roles || []).filter(r => TRAIN_ROLES[r.role]), f = $('#login-f');
  if (!roles.length || !f) return;
  const w = document.createElement('div'); w.className = 'tr-login';
  w.innerHTML = '<h2>' + esc(T('نسخة التدريب')) + '</h2><p>' + esc(T('اختر دورك لتبدأ. كل ما تفعله هنا تجريبي ولا يمسّ المستودع الحقيقي.')) + '</p><div class="tr-roles">' +
    roles.map(r => { const x = TRAIN_ROLES[r.role]; return '<button type="button" class="tr-role" data-role="' + esc(r.role) + '"><span class="tr-ic">' + icon(x[2], 24) + '</span><b>' + esc(T(x[0])) + '</b><small>' + esc(T(x[1])) + '</small></button>'; }).join('') +
    '</div><a href="#" class="small" id="tr-other">' + esc(T('دخول بحساب آخر')) + '</a>';
  f.before(w); f.hidden = true;
  const fg = $('#forgot'); if (fg) fg.parentElement.hidden = true;
  $('#tr-other').onclick = e => { e.preventDefault(); f.hidden = !f.hidden; if (fg) fg.parentElement.hidden = f.hidden; if (!f.hidden) $('#lu').focus(); };
  $$('.tr-role', w).forEach(b => b.onclick = async () => {
    try { await api('/api/training/login', { method: 'POST', body: { role: b.dataset.role }, noAuth: true }); App.justIn = true; await boot(); } catch (e) { $('#le').textContent = e.message; f.hidden = false; }
  });
};
const _tourShell1 = buildShell;
buildShell = function () {
  _tourShell1();
  if (!isTraining()) return;
  const f = $('.training-bar.fixed'); if (f) f.remove();
  document.body.classList.add('is-training'); trainBar(true);
};
