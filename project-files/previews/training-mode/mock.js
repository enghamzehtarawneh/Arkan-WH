/* معاينة فقط: شكل «بيئة التدريب» بقاعدة منفصلة. يُحقن في النظام الحقيقي أثناء التصوير، لا يغيّر wms/. */
'use strict';
const TRX = {
  ar: {
    tab: 'بيئة التدريب', st: 'تعمل', since: 'منذ 08:00 — 3 متدرّبين متصلين',
    hint: 'نسخة منفصلة تماماً من النظام: قاعدة بيانات ومرفقات خاصة بها على منفذ آخر. لا شيء يُكتب في المستودع الحقيقي، ولا تُرسل منها تنبيهات ولا نسخ احتياطية ولا مزامنة للجهاز الاحتياطي.',
    addr: 'العنوان للمتدرّبين', data: 'البيانات', dataV: 'بيانات تجريبية جاهزة (أصناف، آليات، فواتير، نقاط زيوت)',
    reset: 'آخر إعادة ضبط', resetV: 'اليوم 07:55', accounts: 'حسابات التدريب',
    acc: [['أمين مستودع (تدريب)', 'store.t'], ['مهندس ميكانيك (تدريب)', 'mech.t'], ['مدير صيانة (تدريب)', 'mgr.t']],
    b1: 'فتح بيئة التدريب', b2: 'إعادة ضبط البيانات', b3: 'إيقاف', note: 'إعادة الضبط تمسح كل ما أدخله المتدرّبون وتعيد البيانات التجريبية كما كانت.',
    lgT: 'بيئة التدريب', lgS: 'اختر دورك لتبدأ. كل ما تفعله هنا تجريبي ولا يمسّ المستودع الحقيقي.',
    roles: [['أمين المستودع', 'صرف وإدخال وإرجاع وجرد', 'box'], ['مهندس الميكانيك', 'نموذج الزيوت والعدادات والصيانة', 'gear'], ['مدير الصيانة', 'اعتماد الطلبات والتقارير والكلف', 'chart']],
    other: 'دخول بحساب آخر', bar: 'بيئة التدريب: بيانات تجريبية، لا شيء هنا يمسّ المستودع الحقيقي', barB: 'العودة للنظام الحقيقي',
    menuT: 'تدرّب دون خوف', menuS: 'افتح بيئة التدريب وجرّب الجولة على بيانات تجريبية', menuB: 'فتح بيئة التدريب',
  },
  en: {
    tab: 'Training environment', st: 'Running', since: 'since 08:00 — 3 trainees connected',
    hint: 'A fully separate copy of the system: its own database and attachments on another port. Nothing is written to the real warehouse, and it sends no alerts, backups or standby sync.',
    addr: 'Address for trainees', data: 'Data', dataV: 'Ready demo data (items, machines, invoices, oil points)',
    reset: 'Last reset', resetV: 'today 07:55', accounts: 'Training accounts',
    acc: [['Storekeeper (training)', 'store.t'], ['Mechanical engineer (training)', 'mech.t'], ['Maintenance manager (training)', 'mgr.t']],
    b1: 'Open training environment', b2: 'Reset data', b3: 'Stop', note: 'Reset erases everything trainees entered and restores the demo data.',
    lgT: 'Training environment', lgS: 'Pick your role to start. Everything here is practice and never touches the real warehouse.',
    roles: [['Storekeeper', 'Issue, receive, return, stocktake', 'box'], ['Mechanical engineer', 'Oil form, meters, maintenance', 'gear'], ['Maintenance manager', 'Approvals, reports, costs', 'chart']],
    other: 'Sign in with another account', bar: 'Training environment: demo data, nothing here touches the real warehouse', barB: 'Back to the real system',
    menuT: 'Practise without worry', menuS: 'Open the training environment and try the tour on demo data', menuB: 'Open training environment',
  },
};
const tx = () => TRX[document.documentElement.lang === 'en' || (window.App && App.lang === 'en') ? 'en' : 'ar'];
const e = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

function mockSettings() {
  const t = tx(), host = location.hostname, url = 'http://' + (host === '127.0.0.1' ? '192.168.1.10' : host) + ':8081';
  const c = document.createElement('div'); c.className = 'card trx-card';
  c.innerHTML = '<div class="hd"><b>' + icon('help', 18) + ' ' + e(t.tab) + '</b><span class="trx-st"><i></i>' + e(t.st) + '</span><span class="muted small">' + e(t.since) + '</span></div>' +
    '<div class="bd"><p class="trx-hint">' + e(t.hint) + '</p><div class="trx-grid">' +
    '<div><label>' + e(t.addr) + '</label><div class="trx-url ltr">' + e(url) + '</div></div>' +
    '<div><label>' + e(t.data) + '</label><div>' + e(t.dataV) + '</div></div>' +
    '<div><label>' + e(t.reset) + '</label><div>' + e(t.resetV) + '</div></div>' +
    '<div><label>' + e(t.accounts) + '</label><div>' + t.acc.map(a => e(a[0]) + ' <code class="ltr">' + e(a[1]) + '</code>').join('<br>') + '</div></div></div>' +
    '<div class="trx-btns"><button class="btn primary">' + icon('out', 16) + e(t.b1) + '</button><button class="btn">' + icon('db', 16) + e(t.b2) + '</button><button class="btn danger">' + icon('x', 16) + e(t.b3) + '</button></div>' +
    '<div class="muted small">' + e(t.note) + '</div></div>';
  const m = document.querySelector('#main'); const head = m.querySelector('.page-head') || m.firstElementChild;
  m.querySelectorAll('.set-pane, .set-strip').forEach(x => { x.style.display = 'none'; });
  m.querySelectorAll('.set-tabs [data-tab], .set-tabs button').forEach(b => b.classList.remove('on', 'active'));
  const tabs = m.querySelector('.set-tabs');
  if (tabs) { const b = document.createElement('button'); b.className = 'on active trx-tab'; b.innerHTML = icon('help', 16) + ' ' + e(t.tab); tabs.insertBefore(b, tabs.children[1] || null); }
  (tabs || head).after(c);
}

function mockLogin() {
  const t = tx(), a = document.querySelector('#auth'); if (!a) return;
  const bar = document.createElement('div'); bar.className = 'trx-bar trx-fixed'; bar.innerHTML = '<span>' + icon('help', 16) + e(t.bar) + '</span>';
  document.body.prepend(bar);
  const box = a.querySelector('.auth-box, .card, form') ; const host = (a.querySelector('#login-f') || box).closest('div');
  const w = document.createElement('div'); w.className = 'trx-login';
  w.innerHTML = '<div class="trx-hz"></div><h2>' + e(t.lgT) + '</h2><p>' + e(t.lgS) + '</p><div class="trx-roles">' +
    t.roles.map(r => '<button class="trx-role"><span class="ic-w">' + icon(r[2], 26) + '</span><b>' + e(r[0]) + '</b><small>' + e(r[1]) + '</small></button>').join('') +
    '</div><a href="#" class="small trx-other">' + e(t.other) + '</a>';
  const lf = a.querySelector('#login-f'); if (lf) { lf.style.display = 'none'; const f = a.querySelector('#forgot'); if (f) f.parentElement.style.display = 'none'; lf.after(w); }
}

function mockApp() {
  const t = tx();
  const bar = document.createElement('div'); bar.className = 'trx-bar';
  bar.innerHTML = '<span>' + icon('help', 16) + e(t.bar) + '</span><button class="btn sm">' + e(t.barB) + '</button>';
  const tb = document.querySelector('#topbar'); tb.appendChild(bar);
  document.documentElement.classList.add('trx-on');
}

function mockMenu() {
  const t = tx(), m = document.querySelector('#tour-menu'); if (!m) return;
  const d = document.createElement('div'); d.className = 'trx-menu';
  d.innerHTML = '<b>' + e(t.menuT) + '</b><small>' + e(t.menuS) + '</small><button class="btn primary sm">' + icon('out', 14) + e(t.menuB) + '</button>';
  m.appendChild(d);
}
