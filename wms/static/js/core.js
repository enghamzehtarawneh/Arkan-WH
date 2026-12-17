/* نظام إدارة المستودع — الأساسيات: اللغة، الاتصال بالخادم، المكونات، التخطيط، التنقل */
'use strict';
const App = { user: null, settings: {}, meta: null, device: null, routes: [], chat: [], lang: 'ar', warnings: [] };
const $ = (s, el) => (el || document).querySelector(s);
const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const pad = n => String(n).padStart(2, '0');
function todayStr() { const d = new Date(); return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }
function nowTime() { const d = new Date(); return pad(d.getHours()) + ':' + pad(d.getMinutes()); }
function addDays(ds, n) { const d = new Date(ds + 'T00:00:00'); d.setDate(d.getDate() + n); return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }
function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms || 250); }; }
function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } }

/* ------------------------------------------------ اللغة */
function T(s, ...args) {
  let out = s;
  if (App.lang === 'en' && window.EN && EN[s]) out = EN[s];
  args.forEach((a, i) => { out = out.split('{' + i + '}').join(a); });
  return out;
}
function TD(s) { if (App.lang === 'en' && s) { if (window.EN && EN[s]) return EN[s]; const m = /^خام\s*(\S+)$/.exec(s); if (m) return 'Ore ' + m[1]; } return s || ''; }  // ترجمة بيانات معروفة (أنواع، فئات...)
function trErr(msg, depth) {
  if (App.lang !== 'en' || !msg) return msg;
  if (window.EN && EN[msg]) return EN[msg];
  if ((depth || 0) > 2) return msg;
  for (const [rx, tpl] of (window.EN_ERR || [])) { const m = msg.match(rx); if (m) return tpl.replace(/\$(\d)/g, (_, i) => trErr(m[+i] || '', (depth || 0) + 1)); }
  return msg;
}
function siteOpts(cur) { const l = (App.meta && App.meta.sites || []).slice(); if (cur && !l.includes(cur)) l.push(cur); return '<option value="">—</option>' + l.map(x => '<option value="' + esc(x) + '"' + (x === cur ? ' selected' : '') + '>' + esc(TD(x)) + '</option>').join(''); }
function trScope(s) { return App.lang === 'en' && s ? s.split(' — ').map(x => trErr(x)).join(' — ') : s; }
function applyLang() {
  App.lang = store('wms_lang') === 'en' ? 'en' : 'ar';
  document.documentElement.lang = App.lang;
  document.documentElement.dir = App.lang === 'ar' ? 'rtl' : 'ltr';
  const fs = store('wms_fs') || 'm';
  document.documentElement.className = 'fs-' + fs;
}
function setLang(l) { store('wms_lang', l); applyLang(); if (App.user) { buildShell(); navigate(); } else App.start(); }
/* موقع التخزين بصيغة المنطقة-الرف-العلبة، مثل A-1-1 */
function locLabel(loc) { const m = String(loc || '').trim().match(/^([^-\s]+)-([^-\s]+)(?:-([^-\s]+))?$/); if (!m) return loc || ''; return T('المنطقة {0}', m[1]) + ' ← ' + T('الرف {0}', m[2]) + (m[3] ? ' ← ' + T('العلبة {0}', m[3]) : ''); }
function itemName(it) { return (App.lang === 'en' && it && it.name_en) ? it.name_en : (it ? it.name : ''); }
function catName(r) { return (App.lang === 'en' && r && r.category_en) ? r.category_en : TD(r ? r.category : ''); }

/* ------------------------------------------------ الصلاحيات */
const WRITE_PERMS = ['items_manage', 'machines_manage', 'issue_create', 'receipt_create', 'return_create', 'adjust_create', 'vouchers_cancel',
  'backdate', 'external_issue', 'pr_create', 'pr_approve', 'invoices_manage', 'payments', 'wo_manage', 'units_manage', 'stocktake',
  'stocktake_approve', 'master_data'];
const STOCK_PERMS = ['issue_create', 'receipt_create', 'return_create', 'adjust_create', 'vouchers_cancel', 'external_issue', 'units_manage',
  'stocktake', 'stocktake_approve', 'items_manage'];
function can(...perms) {
  const u = App.user; if (!u) return false;
  const d = App.device || {};
  return perms.some(p => {
    if (!(u.role === 'developer' || u.role === 'admin' || (u.perms || []).includes(p))) return false;
    if (!d.authorized && u.role !== 'developer') {
      if (d.mode === 'all' && WRITE_PERMS.includes(p)) return false;
      if (d.mode === 'stock' && STOCK_PERMS.includes(p)) return false;
    }
    return true;
  });
}
/* صلاحية المستخدم بغضّ النظر عن اعتماد الجهاز — لما هو مسموح من الهاتف (العدادات) */
/* صفحات مسموحة من أي جهاز (الهاتف) لمن يملك الصلاحية */
const ANY_DEVICE_ROUTES = ['/pm/meters', '/oils/entry', '/fleet'];
function hasPerm(...perms) { const u = App.user; return !!u && perms.some(p => u.role === 'developer' || u.role === 'admin' || (u.perms || []).includes(p)); }
const isAdmin = () => App.user && (App.user.role === 'admin' || App.user.role === 'developer');
const isDev = () => App.user && App.user.role === 'developer';
const COSTS = () => can('costs_view');

/* ------------------------------------------------ التنسيق */
const decs = () => (App.settings.currency_decimals == null ? 3 : App.settings.currency_decimals);
function money(v, cur) {
  if (v === undefined || v === null || v === '' || isNaN(v)) return '—';
  const s = Number(v).toLocaleString('en-US', { minimumFractionDigits: decs(), maximumFractionDigits: decs() });
  return cur ? s + ' ' + TD(App.settings.currency || '') : s;
}
function qty(v) { if (v === undefined || v === null || v === '' || isNaN(v)) return '—'; return Number(v).toLocaleString('en-US', { maximumFractionDigits: 3 }); }
function numf(v, d) { if (v === undefined || v === null || v === '' || isNaN(v)) return '—'; return Number(v).toLocaleString('en-US', { maximumFractionDigits: d == null ? 0 : d }); }
function qs(obj) { const p = new URLSearchParams(); Object.entries(obj || {}).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') p.set(k, v); }); const s = p.toString(); return s ? '?' + s : ''; }
function meterLbl(u) { return u === 'km' ? T('كم') : T('ساعة'); }

/* ------------------------------------------------ الاتصال بالخادم */
async function api(path, opts) {
  opts = opts || {};
  const o = { method: opts.method || 'GET', headers: { 'X-Lang': App.lang }, credentials: 'same-origin' };
  if (opts.body !== undefined) { o.headers['Content-Type'] = 'application/json'; o.body = JSON.stringify(opts.body); }
  let res;
  try { res = await fetch(path, o); } catch (e) { netDown(); throw new Error(T('تعذر الاتصال بالخادم. تأكد أن نافذة النظام ما زالت تعمل على جهاز الخادم وأن الشبكة متصلة.')); }
  if (App.offline) netUp();
  if (opts.raw) { if (!res.ok) { let m = ''; try { m = (await res.json()).error; } catch (e) { } throw new Error(trErr(m) || ('HTTP ' + res.status)); } return res; }
  let data = null; try { data = await res.json(); } catch (e) { }
  if (res.status === 401 && !opts.noAuth) { App.user = null; showLogin(); throw new Error(trErr((data && data.error) || 'انتهت الجلسة')); }
  if (!res.ok) { const er = new Error(trErr((data && data.error) || ('HTTP ' + res.status))); er.status = res.status; er.code = data && data.code; throw er; }
  return data;
}
/* شريط «غير متصل»: يظهر عند تعذّر الوصول للخادم، ويفحص الاتصال كل 10 ثوانٍ، ويختفي تلقائياً عند عودته */
function netDown() {
  if (App.offline) return;
  App.offline = true;
  let b = document.getElementById('net-bar');
  if (!b) { b = document.createElement('div'); b.id = 'net-bar'; b.setAttribute('role', 'status'); document.body.appendChild(b); }
  b.innerHTML = icon('wifioff', 18) + '<span>' + esc(T('غير متصل بالخادم. لن يُحفظ أي إدخال حتى يعود الاتصال.')) + '</span><button class="btn sm" type="button">' + esc(T('إعادة المحاولة')) + '</button>';
  b.querySelector('button').onclick = netProbe;
  document.body.classList.add('net-off');
  document.body.style.setProperty('--netbar-h', b.offsetHeight + 'px');
  clearInterval(App.netTimer); App.netTimer = setInterval(netProbe, 10000);
  if (typeof renderHealth === 'function') renderHealth();
}
function netUp() {
  if (!App.offline) return;
  App.offline = false; clearInterval(App.netTimer);
  const b = document.getElementById('net-bar'); if (b) b.remove();
  document.body.classList.remove('net-off');
  toast(T('عاد الاتصال بالخادم'));
  if (typeof healthTick === 'function') { renderHealth(); healthTick(); }
}
async function netProbe() {
  try { await fetch('/api/me', { cache: 'no-store', credentials: 'same-origin' }); netUp(); } catch (e) { }
}
window.addEventListener('offline', netDown);
window.addEventListener('online', netProbe);
/* مرجع حفظ فريد: يبقى نفسه عند إعادة المحاولة، فلا يُسجَّل الحفظ مرتين حتى لو انقطعت الشبكة قبل وصول الرد.
   getRandomValues يعمل أيضاً على http داخل الموقع (randomUUID يحتاج https). */
function newRef() { const a = new Uint8Array(16); crypto.getRandomValues(a); return Array.from(a, b => b.toString(16).padStart(2, '0')).join(''); }
/* تعطيل زر الحفظ أثناء الإرسال (يمنع الضغط المزدوج) */
async function busyBtn(b, fn) { if (!b || b.disabled) return; b.disabled = true; try { return await fn(); } finally { b.disabled = false; } }
const GET = p => api(p);
const POST = (p, b) => api(p, { method: 'POST', body: b || {} });
const PUT = (p, b) => api(p, { method: 'PUT', body: b || {} });
const DEL = p => api(p, { method: 'DELETE', body: {} });
async function download(path, opts) {
  const res = await api(path, Object.assign({}, opts || {}, { raw: true }));
  const blob = await res.blob();
  const cd = res.headers.get('Content-Disposition') || '';
  let name = 'file'; const m = cd.match(/filename\*=UTF-8''([^;]+)/); if (m) name = decodeURIComponent(m[1]);
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name;
  document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
}
function fileToB64(file) {
  return new Promise((ok, bad) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(',')[1] || ''); r.onerror = () => bad(new Error(T('تعذر قراءة الملف'))); r.readAsDataURL(file); });
}
function pickFile(accept, capture) {
  return new Promise(ok => { const i = document.createElement('input'); i.type = 'file'; if (accept) i.accept = accept; if (capture) i.setAttribute('capture', capture); i.onchange = () => ok(i.files[0] || null); i.click(); });
}
/* صور الهاتف كبيرة: تُصغّر إلى 2200 بكسل JPG قبل الرفع (تبقى واضحة للقراءة والطباعة) */
function shrinkImage(file, maxDim, quality) {
  return new Promise(ok => {
    if (!/^image\//.test(file.type || '') || /gif|svg/.test(file.type)) return ok(null);
    const url = URL.createObjectURL(file), img = new Image();
    img.onload = () => { try { const k = Math.min(1, (maxDim || 2200) / Math.max(img.width, img.height)); const c = document.createElement('canvas'); c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height); URL.revokeObjectURL(url); ok(c.toDataURL('image/jpeg', quality || 0.85).split(',')[1]); } catch (e) { ok(null); } };
    img.onerror = () => { URL.revokeObjectURL(url); ok(null); };
    img.src = url;
  });
}

/* ------------------------------------------------ أيقونات */
const IC = { wifi: 'M5 12.5a10 10 0 0 1 14 0 M8.5 16a5 5 0 0 1 7 0 M1.5 9a15 15 0 0 1 21 0 M12 20h.01', wifioff: 'M2 2l20 20 M8.5 16.4a5 5 0 0 1 7 0 M5 12.9a10 10 0 0 1 5.2-2.8 M19 12.9a10 10 0 0 0-2.4-1.7 M1.4 9.4a15 15 0 0 1 4.3-2.8 M10.7 5.1A15 15 0 0 1 22.6 9.4 M12 20h.01', bell: 'M18 8a6 6 0 1 0-12 0c0 7-3 9-3 9h18s-3-2-3-9 M13.7 21a2 2 0 0 1-3.4 0', cal: 'M4 6h16v14H4z M4 10h16 M8 3v4 M16 3v4', back: 'M9 6l6 6-6 6', down: 'M6 9l6 6 6-6', scan: 'M4 7V5a1 1 0 0 1 1-1h2 M17 4h2a1 1 0 0 1 1 1v2 M20 17v2a1 1 0 0 1-1 1h-2 M7 20H5a1 1 0 0 1-1-1v-2 M4 12h16', cam: 'M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z M12 17a4 4 0 1 0 0-8 4 4 0 0 0 0 8z', vol: 'M11 5L6 9H3v6h3l5 4z M15.5 8.5a5 5 0 0 1 0 7 M18.5 5.5a9 9 0 0 1 0 13', mute: 'M11 5L6 9H3v6h3l5 4z M22 9l-6 6 M16 9l6 6', chat: 'M21 12a8 8 0 0 1-11.6 7.1L4 21l1.9-5.4A8 8 0 1 1 21 12z', grip: 'M9 6h.01M9 12h.01M9 18h.01M15 6h.01M15 12h.01M15 18h.01',
  home: 'M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z', out: 'M12 15V3 M7 8l5-5 5 5 M4 15v5h16v-5', in: 'M12 3v12 M7 10l5 5 5-5 M4 15v5h16v-5',
  ret: 'M9 14L4 9l5-5 M4 9h11a5 5 0 0 1 0 10h-3', ext: 'M14 3h7v7 M21 3l-9 9 M19 14v6H4V5h6', doc: 'M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z M14 3v5h5 M9 13h6 M9 17h6',
  box: 'M21 8l-9-5-9 5v8l9 5 9-5z M3 8l9 5 9-5 M12 13v8', filter: 'M4 4h16l-6 8v6l-4 2v-8z', drop: 'M12 3c4 5 6 8 6 11a6 6 0 0 1-12 0c0-3 2-6 6-11z',
  get: 'M3 18h18 M5 18l2-6h10l2 6 M7 12V8 M12 12V6 M17 12V8',
  tire: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M12 3v5 M12 16v5 M3 12h5 M16 12h5',
  gear: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M12 2v3 M12 19v3 M2 12h3 M19 12h3 M4.9 4.9l2.1 2.1 M17 17l2.1 2.1 M4.9 19.1L7 17 M17 7l2.1-2.1',
  card: 'M4 4h16v16H4z M8 8h8 M8 12h8 M8 16h5', recycle: 'M7 19H4l3-5 M17 19h3l-3-5 M12 4l2 3h-4z M9 10l-2 4 M15 10l2 4 M9 19h6',
  wrench: 'M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.6 2.6-2.4-.6-.6-2.4z', clip: 'M9 4h6v3H9z M7 5H5v16h14V5h-2 M9 13l2 2 4-4',
  truck: 'M2 6h12v10H2z M14 9h4l3 4v3h-7 M6.5 19.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3z M17.5 19.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3z',
  cart: 'M3 4h2l2.4 11h11.2L21 7H6 M9 20a1 1 0 1 0 0-2 1 1 0 0 0 0 2z M18 20a1 1 0 1 0 0-2 1 1 0 0 0 0 2z', inv: 'M6 3h12v18l-3-2-3 2-3-2-3 2z M9 8h6 M9 12h6 M9 16h4',
  chart: 'M4 20V10 M10 20V4 M16 20v-7 M22 20H2', spark: 'M12 3l1.8 4.6L18 9l-4.2 1.4L12 15l-1.8-4.6L6 9l4.2-1.4z M19 15l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z',
  users: 'M16 20v-1a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v1 M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M22 20v-1a4 4 0 0 0-3-3.9 M16 3.1a4 4 0 0 1 0 7.8',
  id: 'M3 5h18v14H3z M7 15c.5-1.5 1.7-2 3-2s2.5.5 3 2 M10 11a2 2 0 1 0 0-4 2 2 0 0 0 0 4z M15 9h3 M15 13h3', shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z',
  db: 'M12 3c4.4 0 8 1.3 8 3s-3.6 3-8 3-8-1.3-8-3 3.6-3 8-3z M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6 M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6',
  info: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z M12 16v-5 M12 8h.01', search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14z M21 21l-4.3-4.3',
  plus: 'M12 5v14 M5 12h14', print: 'M6 9V3h12v6 M6 18H4v-7h16v7h-2 M6 14h12v7H6z', dl: 'M12 3v12 M7 10l5 5 5-5 M4 21h16', up: 'M12 21V9 M7 14l5-5 5 5 M4 3h16',
  x: 'M6 6l12 12 M18 6L6 18', edit: 'M4 20h4L20 8l-4-4L4 16z', menu: 'M4 6h16 M4 12h16 M4 18h16', logout: 'M15 4h4v16h-4 M10 17l-5-5 5-5 M5 12h11',
  lock: 'M6 11h12v10H6z M8 11V7a4 4 0 0 1 8 0v4', globe: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z M2 12h20 M12 2a15 15 0 0 1 0 20 M12 2a15 15 0 0 0 0 20',
  font: 'M4 20l6-16h2l6 16 M7 14h8', check: 'M5 12l5 5L20 7', eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z',
  monitor: 'M3 4h18v12H3z M8 20h8 M12 16v4', link: 'M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1 M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1'
};
function icon(n, size) { return '<svg class="ic" width="' + (size || 18) + '" height="' + (size || 18) + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' + (IC[n] || IC.info) + '"/></svg>'; }

/* ------------------------------------------------ تنبيهات ونوافذ */
function toast(msg, type) {
  const el = document.createElement('div'); el.className = 'toast ' + (type || 'ok'); el.textContent = msg;
  $('#toasts').appendChild(el); setTimeout(() => el.remove(), type === 'err' ? 7000 : 3800);
}
const toastErr = e => toast(e && e.message ? e.message : String(e), 'err');
function modal(o) {
  const ov = document.createElement('div'); ov.className = 'overlay';
  ov.innerHTML = '<div class="modal ' + (o.size || '') + '"><div class="mh"><h3>' + esc(o.title || '') + '</h3><button type="button" class="btn ghost sm" data-x aria-label="' + esc(T('إغلاق')) + '" title="' + esc(T('إغلاق')) + '">' + icon('x') + '</button></div><div class="mb"></div><div class="mf"></div></div>';
  const mb = $('.mb', ov), mf = $('.mf', ov);
  if (typeof o.body === 'string') mb.innerHTML = o.body; else if (o.body) mb.appendChild(o.body);
  const close = () => { ov.remove(); document.removeEventListener('keydown', onKey); };
  const onKey = e => { if (e.key === 'Escape') close(); };
  document.addEventListener('keydown', onKey);
  $('[data-x]', ov).onclick = close;
  (o.actions || []).forEach(a => {
    const b = document.createElement('button'); b.className = 'btn ' + (a.cls || ''); b.innerHTML = a.label;
    b.onclick = async () => { if (a.onClick) { b.disabled = true; try { await a.onClick(close, ov); } finally { b.disabled = false; } } else close(); };
    mf.appendChild(b);
  });
  if (!(o.actions || []).length) mf.remove();
  $('#modals').appendChild(ov);
  setTimeout(() => { const f = $('input:not([type=hidden]):not([disabled]),select,textarea', mb); if (f && !o.noFocus) f.focus(); }, 50);
  if (o.onOpen) o.onOpen(ov, close);
  return { el: ov, body: mb, close };
}
function confirmBox(msg, o) {
  o = o || {};
  return new Promise(ok => {
    const body = '<p style="margin:0 0 10px;white-space:pre-line">' + esc(msg) + '</p>' + (o.input ? '<div class="fld"><label>' + esc(o.input) + '</label>' + (o.textarea ? '<textarea id="cb-in"></textarea>' : '<input type="text" id="cb-in" placeholder="' + esc(o.placeholder || '') + '">') + '</div>' : '');
    let done = false;
    const m = modal({
      title: o.title || T('تأكيد'), body, actions: [
        { label: o.ok || T('تأكيد'), cls: o.danger ? 'solid-danger' : 'primary', onClick: c => { const v = o.input ? $('#cb-in').value.trim() : true; if (o.input && o.required !== false && !v) { $('#cb-in').focus(); return; } done = true; c(); ok(v); } },
        { label: T('إلغاء'), onClick: c => { c(); } }]
    });
    const obs = new MutationObserver(() => { if (!document.body.contains(m.el)) { obs.disconnect(); if (!done) ok(false); } });
    obs.observe($('#modals'), { childList: true });
  });
}

/* ------------------------------------------------ النماذج */
function fieldHTML(f, v) {
  const id = 'f_' + f.key, req = f.required ? ' <span class="req">*</span>' : '';
  const cls = 'fld' + (f.span === 2 ? ' span2' : f.span === 'all' ? ' span-all' : '') + (f.hidden ? ' hidden' : '');
  const val = v == null ? (f.def == null ? '' : f.def) : v;
  let inp = '';
  const dis = f.disabled ? ' disabled' : '';
  if (f.type === 'select') {
    inp = '<select id="' + id + '" name="' + f.key + '"' + dis + '>' + (f.options || []).map(o => { const ov = typeof o === 'object' ? o.v : o, ol = typeof o === 'object' ? o.l : TD(o); return '<option value="' + esc(ov) + '"' + (String(ov) === String(val) ? ' selected' : '') + '>' + esc(ol) + '</option>'; }).join('') + '</select>';
  } else if (f.type === 'textarea') {
    inp = '<textarea id="' + id + '" name="' + f.key + '" placeholder="' + esc(f.ph || '') + '"' + dis + '>' + esc(val) + '</textarea>';
  } else if (f.type === 'checkbox') {
    return '<div class="' + cls + '"><label class="check"><input type="checkbox" id="' + id + '" name="' + f.key + '"' + (val && val !== '0' ? ' checked' : '') + dis + '> ' + esc(f.label) + '</label>' + (f.hint ? '<div class="hint">' + esc(f.hint) + '</div>' : '') + '</div>';
  } else if (f.type === 'html') {
    return '<div class="' + cls + '">' + f.html + '</div>';
  } else {
    const t = f.type === 'number' ? 'number' : f.type === 'date' ? 'date' : f.type === 'time' ? 'time' : f.type === 'password' ? 'password' : 'text';
    const list = f.list ? ' list="dl_' + f.key + '"' : '';
    inp = '<input type="' + t + '" id="' + id + '" name="' + f.key + '" value="' + esc(val) + '" placeholder="' + esc(f.ph || '') + '"' + (f.step ? ' step="' + f.step + '"' : (t === 'number' ? ' step="any"' : '')) + (f.min != null ? ' min="' + f.min + '"' : '') + list + dis + (f.ltr ? ' class="ltr-in"' : '') + ' autocomplete="off">';
    if (f.list) inp += '<datalist id="dl_' + f.key + '">' + f.list.map(x => '<option value="' + esc(x) + '">').join('') + '</datalist>';
  }
  return '<div class="' + cls + '"><label for="' + id + '">' + esc(f.label) + req + '</label>' + inp + (f.hint ? '<div class="hint">' + esc(f.hint) + '</div>' : '') + '</div>';
}
function formHTML(fields, values, cols) { values = values || {}; return '<div class="form-grid ' + (cols === 3 ? 'g3f' : cols === 4 ? 'g4f' : '') + '">' + fields.map(f => fieldHTML(f, values[f.key])).join('') + '</div>'; }
function readForm(root, fields) {
  const out = {};
  fields.forEach(f => {
    if (f.type === 'html') return;
    const el = $('[name="' + f.key + '"]', root); if (!el) return;
    if (f.type === 'checkbox') out[f.key] = el.checked ? 1 : 0;
    else if (f.type === 'number') out[f.key] = el.value === '' ? '' : el.value;
    else out[f.key] = el.value.trim();
  });
  return out;
}
function formModal(o) {
  return new Promise(resolve => {
    const m = modal({
      title: o.title, size: o.size, body: (o.intro || '') + formHTML(o.fields, o.values, o.cols) + '<div class="form-err" id="fm-err"></div>',
      actions: [{ label: o.submit || T('حفظ'), cls: 'primary', onClick: async (close, ov) => {
        const data = readForm(ov, o.fields);
        for (const f of o.fields) { if (f.required && (data[f.key] === '' || data[f.key] == null) && !f.hidden) { $('#fm-err', ov).textContent = T('الحقل "{0}" مطلوب', f.label); return; } }
        try { const r = o.onSubmit ? await o.onSubmit(data, ov) : data; close(); resolve(r === undefined ? data : r); } catch (e) { $('#fm-err', ov).textContent = e.message; }
      } }, { label: T('إلغاء'), onClick: c => { c(); resolve(null); } }],
      onOpen: (ov) => { if (o.onOpen) o.onOpen(ov); }
    });
    return m;
  });
}

/* ------------------------------------------------ الجداول */
function visCols(cols) { return cols.filter(c => !(c.type === 'money' && !COSTS()) && !(c.show === false)); }
function cellRaw(c, r) { return c.get ? c.get(r) : r[c.key]; }
function fmtVal(type, v) { if (type === 'money') return money(v); if (type === 'qty') return qty(v); if (type === 'num') return numf(v, 1); return esc(v == null ? '' : v); }
function isNumCol(c) { return ['money', 'qty', 'num'].includes(c.type); }
function tableHTML(cols, rows, o) {
  o = o || {}; cols = visCols(cols);
  const head = '<thead><tr>' + cols.map(c => '<th class="' + (isNumCol(c) ? 'num' : '') + '">' + esc(c.label) + '</th>').join('') + '</tr></thead>';
  const body = rows.length ? rows.map((r, i) => '<tr data-i="' + i + '" class="' + (o.onRow || o.onDbl ? 'click ' : '') + (o.rowClass ? o.rowClass(r) : '') + '">' + cols.map(c => { const raw = c.html ? null : cellRaw(c, r); return '<td class="' + (isNumCol(c) ? 'num ' : '') + (c.cls || '') + (typeof raw === 'string' && raw.length <= 19 && /^\d{4}-\d{2}-\d{2}/.test(raw) ? ' nw' : '') + '">' + (c.html ? c.html(r) : fmtVal(c.type, raw)) + '</td>'; }).join('') + '</tr>').join('')
    : '<tr><td colspan="' + cols.length + '" class="empty"><span class="ux-empty-ic">' + icon(o.emptyIcon || 'search', 26) + '</span><div>' + esc(o.empty || T('لا توجد بيانات')) + '</div></td></tr>';
  const foot = o.footer ? '<tfoot><tr>' + cols.map((c, i) => { const v = o.footer[c.key]; return '<td class="' + (isNumCol(c) ? 'num' : '') + '">' + (v !== undefined ? (typeof v === 'string' && !isNumCol(c) ? esc(v) : fmtVal(c.type, v)) : (i === 0 && o.footer._label ? esc(o.footer._label) : '')) + '</td>'; }).join('') + '</tr></tfoot>' : '';
  return '<div class="table-wrap"><table class="tbl">' + head + '<tbody>' + body + '</tbody>' + foot + '</table></div>';
}
function bindRows(root, rows, fn, dbl) {
  const skip = e => e.target.closest('a,button,input,select,label');
  $$('tbody tr[data-i]', root).forEach(tr => {
    if (fn) tr.addEventListener('click', e => { if (skip(e)) return; fn(rows[+tr.dataset.i], e, tr); });
    if (dbl) tr.addEventListener('dblclick', e => { if (skip(e)) return; window.getSelection && window.getSelection().removeAllRanges(); dbl(rows[+tr.dataset.i], e, tr); });
  });
}
function renderTable(el, cols, rows, o) { el.innerHTML = tableHTML(cols, rows, o); if (o && (o.onRow || o.onDbl)) bindRows(el, rows, o.onRow, o.onDbl); }
/* ضغطة واحدة تحدّد الصف (يبقى مُضاءً)، وضغطتان تفتحان بطاقة المادة */
function selectRow(tr) { if (!tr) return; $$('tr.sel', tr.parentElement).forEach(x => x !== tr && x.classList.remove('sel')); tr.classList.toggle('sel'); }
function exportRows(title, subtitle, cols, rows, footer) {
  cols = visCols(cols).filter(c => c.export !== false);
  const data = rows.map(r => cols.map(c => { const v = c.xget ? c.xget(r) : cellRaw(c, r); return v == null ? '' : (isNumCol(c) && v !== '' ? Number(v) : maskDev(String(v).replace(/<[^>]+>/g, ''))); }));
  const f = footer ? cols.map((c, i) => footer[c.key] !== undefined ? footer[c.key] : (i === 0 ? (footer._label || T('الإجمالي')) : '')) : null;
  return download('/api/export', { method: 'POST', body: { title: maskDev(title), subtitle: maskDev(subtitle || ''), columns: cols.map(c => ({ label: c.label, type: c.type === 'money' ? 'money' : isNumCol(c) ? 'number' : 'text' })), rows: data, footer: f } }).catch(toastErr);
}

/* ------------------------------------------------ شارات الحالة */
const ST = {
  pr: { pending: ['بانتظار الاعتماد', 'warn'], approved: ['معتمد', 'info'], rejected: ['مرفوض', 'bad'], ordered: ['تم الطلب من المورد', 'info'], partial: ['مستلم جزئياً', 'warn'], received: ['مستلم بالكامل', 'ok'], cancelled: ['ملغى', ''] },
  wo: { open: ['مفتوح', 'info'], in_progress: ['قيد التنفيذ', 'warn'], waiting_parts: ['بانتظار قطع', 'bad'], done: ['منجز', 'ok'], cancelled: ['ملغى', ''] },
  inv: { unpaid: ['غير مدفوعة', 'warn'], partial: ['مدفوعة جزئياً', 'info'], paid: ['مدفوعة', 'ok'], cancelled: ['ملغاة', ''] },
  st: { open: ['قيد الجرد', 'warn'], approved: ['معتمد', 'ok'], cancelled: ['ملغى', ''] },
  v: { posted: ['مرحّل', 'ok'], cancelled: ['ملغى', 'bad'] },
  unit: { in_stock: ['في المستودع', 'info'], issued: ['مصروف — بانتظار التركيب', 'warn'], mounted: ['مركّبة على آلية', 'ok'], in_repair: ['في الإصلاح', 'warn'], scrapped: ['أُتلفت / خردة', ''] },
  cond: { new: ['جديدة', 'ok'], good: ['صالحة للاستخدام', 'ok'], repair: ['تحتاج إصلاح', 'warn'], scrap: ['تالفة / خردة', 'bad'] },
  rep: { open: ['في الإصلاح', 'warn'], returned: ['عادت مُصلّحة', 'ok'], failed: ['غير قابلة للإصلاح', 'bad'], cancelled: ['ملغى', ''] },
  prio: { normal: ['عادي', ''], urgent: ['عاجل', 'warn'], emergency: ['طارئ', 'bad'] }
};
const VT = { IN: ['إدخال', 'ok'], OUT: ['إخراج', 'brand'], RET: ['إرجاع', 'info'], ADJ: ['تسوية', 'warn'], OPEN: ['رصيد افتتاحي', ''], EXT: ['صرف لجهة خارجية', 'bad'], CUS: ['تسليم عهدة', 'warn'], CUR: ['إرجاع عهدة', 'info'] };
const CUS_COND = { good: 'سليمة', damaged: 'تالفة', lost: 'مفقودة' };
const PARTY = { subcontractor: 'مقاول فرعي', project: 'مشروع آخر', other: 'جهة أخرى' };
const FLEET = { heavy: 'الآليات الثقيلة', support: 'الآليات المساندة والسيارات', cost_center: 'مراكز الكلفة' };
/* صنف إطار يحتاج S/N عند صرفه على آلية: من قسم الإطارات واسمه يدل على إطار (وليس جنطاً أو ملحقاً) — نفس قاعدة الخادم */
function isTyreItem(it) { return !!it && it.section === 'tires' && /(إطار|اطار|كفر|TIRE|TYRE|TYR)/i.test((it.name || '') + ' ' + (it.name_en || '') + ' ' + (it.part_no || '')); }
function tyreSize(it) { const m = ((it && (it.name + ' ' + (it.name_en || ''))) || '').match(/(\d{2,3}(?:\.\d{1,2})?\/?\d{0,2}\s*-?\s*R\s*\d{2}(?:\.\d)?)/i); return m ? m[1].replace(/\s/g, '').toUpperCase() : ''; }
function badge(text, tone) { return '<span class="badge ' + (tone || '') + '">' + esc(text) + '</span>'; }
function sb(kind, s) { const x = (ST[kind] || {})[s]; return x ? badge(T(x[0]), x[1]) : esc(s || ''); }
function stl(kind, s) { const x = (ST[kind] || {})[s]; return x ? T(x[0]) : (s || ''); }
function vtb(t) { const x = VT[t] || [t, '']; return badge(T(x[0]), x[1]); }
function vtl(t) { return T((VT[t] || [t])[0]); }

/* ------------------------------------------------ سهولة الوصول: ربط التسميات بحقولها */
// كل <label> داخل .fld يُربط بأول حقل بعده عبر for/id (لا aria-label)، فيقرؤه قارئ الشاشة،
// ويضع النقر على التسمية المؤشر في الحقل. يعمل على الشاشات والنوافذ والصفوف التي تُضاف لاحقاً.
let a11yUid = 0, a11yQ = 0;
const A11Y_CTRL = 'input:not([type=hidden]):not([type=button]):not([type=submit]):not([type=reset]):not([type=image]), select, textarea';
function linkLabels(root) {
  (root || document).querySelectorAll('.fld > label:not([for])').forEach(l => {
    if (l.querySelector(A11Y_CTRL)) return;
    const c = l.parentElement.querySelector(A11Y_CTRL);
    if (!c || (c.labels && c.labels.length) || c.hasAttribute('aria-label') || c.hasAttribute('aria-labelledby')) return;
    if (!c.id) c.id = 'fl-' + (++a11yUid);
    l.htmlFor = c.id;
  });
  // حقول داخل صفوف الجداول (مثل أسطر السند): التسمية هي رأس العمود الظاهر، عبر aria-labelledby
  (root || document).querySelectorAll('table td > input:not([type=hidden]):not([aria-labelledby]):not([aria-label]), table td > select:not([aria-labelledby]):not([aria-label]), table td > textarea:not([aria-labelledby]):not([aria-label])').forEach(c => {
    if (c.labels && c.labels.length) return;
    const td = c.parentElement, tbl = td.closest('table'), th = tbl && tbl.tHead && tbl.tHead.rows[0] && tbl.tHead.rows[0].cells[td.cellIndex];
    if (!th || !th.textContent.trim()) return;
    if (!th.id) th.id = 'th-' + (++a11yUid);
    c.setAttribute('aria-labelledby', th.id);
  });
}
new MutationObserver(() => { if (!a11yQ) a11yQ = requestAnimationFrame(() => { a11yQ = 0; linkLabels(); }); }).observe(document.documentElement, { childList: true, subtree: true });

/* ------------------------------------------------ الرسوم البيانية */
function columnChart(data, o) {
  o = o || {}; if (!data.length) return '<div class="empty-state">' + T('لا توجد بيانات') + '</div>';
  const W = 640, H = o.height || 220, pl = 54, pr = 10, pt = 18, pb = 30;
  const max = Math.max(...data.map(d => d.value), 0) || 1;
  const step = niceStep(max / 4), top = Math.ceil(max / step) * step;
  const bw = Math.min(24, (W - pl - pr) / data.length * 0.6), slot = (W - pl - pr) / data.length;
  let g = '';
  for (let v = 0; v <= top + 1e-9; v += step) { const y = pt + (H - pt - pb) * (1 - v / top); g += '<line class="gl" x1="' + pl + '" x2="' + (W - pr) + '" y1="' + y + '" y2="' + y + '"/><text class="ax" x="' + (pl - 6) + '" y="' + (y + 4) + '" text-anchor="end">' + compact(v) + '</text>'; }
  data.forEach((d, i) => {
    const x = pl + slot * i + (slot - bw) / 2, h = (H - pt - pb) * (d.value / top), y = pt + (H - pt - pb) - h;
    const r = Math.min(4, h);
    const path = h > 0 ? 'M' + x + ',' + (y + h) + 'V' + (y + r) + 'Q' + x + ',' + y + ' ' + (x + r) + ',' + y + 'H' + (x + bw - r) + 'Q' + (x + bw) + ',' + y + ' ' + (x + bw) + ',' + (y + r) + 'V' + (y + h) + 'Z' : '';
    g += '<g class="col" data-tip="' + esc(d.label + '\n' + (o.fmt ? o.fmt(d.value) : numf(d.value))) + '"><rect class="bar-hit" x="' + (pl + slot * i) + '" y="' + pt + '" width="' + slot + '" height="' + (H - pt - pb) + '"/>' + (path ? '<path class="bar" d="' + path + '"/>' : '') + '</g>';
    if (data.length <= 14 || i % 2 === 0) g += '<text class="ax" x="' + (x + bw / 2) + '" y="' + (H - 10) + '" text-anchor="middle">' + esc(d.short || d.label) + '</text>';
  });
  return '<div class="chart"><svg viewBox="0 0 ' + W + ' ' + H + '" role="img"' + (o.label ? ' aria-label="' + esc(o.label) + '"' : '') + '>' + g + '</svg></div>';
}
function niceStep(x) { if (x <= 0) return 1; const p = Math.pow(10, Math.floor(Math.log10(x))), n = x / p; return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * p; }
function compact(v) { const a = Math.abs(v); if (a >= 1e6) return (v / 1e6).toFixed(a >= 1e7 ? 0 : 1) + 'M'; if (a >= 1e4) return Math.round(v / 1e3) + 'K'; return numf(v); }
function barList(data, o) {
  o = o || {}; if (!data.length) return '<div class="empty-state">' + T('لا توجد بيانات') + '</div>';
  const max = Math.max(...data.map(d => Math.abs(d.value)), 0) || 1;
  return '<div class="bars">' + data.map(d => {
    const w = Math.max(0, d.value) / max * 100; const tag = d.href ? 'a' : 'div';
    return '<' + tag + ' class="row"' + (d.href ? ' href="' + d.href + '"' : '') + ' data-tip="' + esc(d.label + ': ' + (o.fmt ? o.fmt(d.value) : numf(d.value))) + '"><div class="lb">' + esc(d.label) + (d.sub ? ' <span class="muted small">' + esc(d.sub) + '</span>' : '') + '</div><div class="tr"><div class="fl" style="width:' + w.toFixed(1) + '%"></div></div><div class="vv">' + (o.fmt ? o.fmt(d.value) : numf(d.value)) + '</div></' + tag + '>';
  }).join('') + '</div>';
}
document.addEventListener('mouseover', e => {
  const t = e.target.closest('[data-tip]'), tip = $('#tip');
  if (!tip) return; if (!t) { tip.style.display = 'none'; return; }
  tip.textContent = t.getAttribute('data-tip'); tip.style.display = 'block';
});
document.addEventListener('mousemove', e => { const tip = $('#tip'); if (tip && tip.style.display === 'block') { tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + 'px'; tip.style.top = (e.clientY + 14) + 'px'; } });

/* ------------------------------------------------ البحث التلقائي */
function autocomplete(input, o) {
  const wrap = input.parentElement; wrap.classList.add('ac');
  const list = document.createElement('div'); list.className = 'ac-list hidden'; wrap.appendChild(list);
  let items = [], sel = -1, seq = 0;
  const hide = () => { list.classList.add('hidden'); sel = -1; };
  const show = () => {
    list.innerHTML = items.length ? items.map((it, i) => '<div data-i="' + i + '" class="' + (i === sel ? 'sel' : '') + '">' + o.render(it) + '</div>').join('') : '<div class="ac-empty">' + esc(o.emptyText || T('لا توجد نتائج')) + '</div>';
    list.classList.remove('hidden');
    $$('div[data-i]', list).forEach(d => d.onmousedown = ev => { ev.preventDefault(); pick(items[+d.dataset.i]); });
  };
  const pick = it => { hide(); if (o.keep !== true) input.value = o.display ? o.display(it) : ''; o.pick(it); };
  const run = debounce(async () => {
    const q = input.value.trim(); if (q.length < (o.min == null ? 1 : o.min)) { hide(); return; }
    const my = ++seq; try { const r = await o.source(q); if (my !== seq) return; items = r || []; sel = items.length ? 0 : -1; show(); } catch (e) { hide(); }
  }, 220);
  input.addEventListener('input', () => { if (o.onType) o.onType(); run(); });
  input.addEventListener('focus', () => { if (o.min === 0) run(); });
  input.addEventListener('blur', () => setTimeout(hide, 150));
  input.addEventListener('keydown', async e => {
    if (e.key === 'ArrowDown') { sel = Math.min(sel + 1, items.length - 1); show(); e.preventDefault(); }
    else if (e.key === 'ArrowUp') { sel = Math.max(sel - 1, 0); show(); e.preventDefault(); }
    else if (e.key === 'Enter') {
      e.preventDefault();
      if (o.onEnter && await o.onEnter(input.value.trim())) { hide(); return; }
      if (!list.classList.contains('hidden') && items[sel]) pick(items[sel]);
    } else if (e.key === 'Escape') hide();
  });
  return { clear: () => { input.value = ''; hide(); } };
}
const src = {
  items: q => GET('/api/items' + qs({ q, limit: 12 })).then(r => r.rows),
  machines: q => GET('/api/machines' + qs({ q, limit: 12 })),
  employees: q => GET('/api/employees' + qs({ q })).then(r => r.slice(0, 12)),
  suppliers: q => GET('/api/suppliers' + qs({ q })).then(r => r.slice(0, 12)),
};
const rnd = {
  item: it => '<b class="ltr">' + esc(it.part_no) + '</b> — ' + esc(itemName(it)) + (it.brand ? ' <span class="muted small">' + esc(it.brand) + '</span>' : '') + '<div class="muted small">' + T('الرصيد') + ': ' + qty(it.qty) + ' ' + esc(TD(it.unit)) + (it.group_count > 1 ? ' · ' + T('رصيد البدائل') + ': ' + qty(it.group_qty) : '') + (it.location ? ' · ' + esc(it.location) : '') + '</div>',
  machine: m => '<b class="ltr">' + esc(m.code) + '</b> — ' + esc(TD(m.type)) + ' ' + esc(m.model || '') + (m.plate_no ? ' · <span class="ltr">' + esc(m.plate_no) + '</span>' : '') + '<div class="muted small">' + esc(TD(FLEET[m.fleet] || '')) + (m.site ? ' · ' + esc(m.site) : '') + '</div>',
  person: p => esc(p.name) + (p.job_title ? ' <span class="muted small">' + esc(p.job_title) + '</span>' : '')
};
function pickerField(el, kind, o) {
  // حقل اختيار مع عرض العنصر المختار (آلية/موظف/مورد/صنف)
  o = o || {};
  const state = { value: o.value || null };
  const draw = () => {
    if (state.value) {
      el.innerHTML = '<div class="picked">' + (o.show ? o.show(state.value) : esc(state.value.name || state.value.code)) + '<button class="x" type="button" title="' + T('تغيير') + '">×</button></div>';
      $('.x', el).onclick = () => { state.value = null; draw(); if (o.onChange) o.onChange(null); $('input', el) && $('input', el).focus(); };
    } else {
      el.innerHTML = '<input type="text" placeholder="' + esc(o.ph || T('اكتب للبحث…')) + '" autocomplete="off">';
      const inp = $('input', el);
      autocomplete(inp, { source: src[kind], render: o.render || rnd[kind === 'machines' ? 'machine' : kind === 'items' ? 'item' : 'person'], pick: it => { state.value = it; draw(); if (o.onChange) o.onChange(it); }, min: o.min, emptyText: o.freeText ? T('سيُسجَّل الاسم كما كتبته') : '', onEnter: o.onEnter ? (q => o.onEnter(q, it => { state.value = it; draw(); if (o.onChange) o.onChange(it); })) : null });
      if (o.freeText) inp.addEventListener('input', () => { state.text = inp.value; });
    }
  };
  draw();
  return { get: () => state.value, text: () => state.value ? '' : (($('input', el) || {}).value || '').trim(), set: v => { state.value = v; draw(); },
    clear: () => { state.value = null; draw(); const i = $('input', el); if (i) i.focus(); } };
}

/* ------------------------------------------------ الطباعة */
function letterhead() {
  const s = App.settings;
  return '<div class="lh"><div class="ar">' + esc(s.company_name || '') + (s.project_name ? '<div class="proj">' + esc(s.project_name) + '</div>' : '') + '</div><img src="/logo.png" alt=""><div class="en">' + esc(s.company_name_en || '') + (s.company_info ? '<div class="proj">' + esc(s.company_info) + '</div>' : '') + '</div></div>';
}
function maskDev(str) {
  // اسم المبرمج لا يظهر في المطبوعات وملفات Excel: يُستبدل بـ "إدارة النظام"
  // ما بين <!--keep--> و<!--/keep--> (خانات التواقيع) لا يُمسّ: أسماء الموقّعين كما حُدّدت في الإعدادات
  const mask = s => { let out = s; (App.settings.print_mask || []).forEach(n => { [n, esc(n)].forEach(x => { if (x && out.includes(x)) out = out.split(x).join(T('إدارة النظام')); }); }); return out; };
  return String(str == null ? '' : str).split(/(<!--keep-->[\s\S]*?<!--\/keep-->)/).map(p => p.startsWith('<!--keep-->') ? p : mask(p)).join('');
}
function printDoc(title, no, html) {
  const area = $('#print-area');
  area.setAttribute('dir', App.lang === 'ar' ? 'rtl' : 'ltr');
  area.innerHTML = maskDev(letterhead() + '<div class="doc-title">' + esc(title) + (no ? '<span class="no">' + esc(no) + '</span>' : '') + '</div>' + html +
    '<div class="p-foot"><span>' + T('نظام إدارة المستودع') + '</span><span>' + T('طُبع بتاريخ {0} بواسطة {1}', todayStr() + ' ' + nowTime(), esc(App.user.full_name)) + '</span></div>');
  document.body.classList.add('printing');
  const img = $('img', area);
  const go = () => { window.print(); };
  const done = () => { document.body.classList.remove('printing'); area.innerHTML = ''; window.removeEventListener('afterprint', done); };
  window.addEventListener('afterprint', done);
  if (img && !img.complete) { img.onload = go; img.onerror = go; } else setTimeout(go, 60);
}
function pInfo(pairs) { return '<div class="p-info">' + pairs.filter(p => p && p[1] !== undefined && p[1] !== null && p[1] !== '').map(p => '<div>' + esc(p[0]) + ': <b>' + esc(p[1]) + '</b></div>').join('') + '</div>'; }
function pTable(cols, rows, footer) {
  cols = visCols(cols);
  return '<table class="p-table"><thead><tr>' + cols.map(c => '<th class="' + (isNumCol(c) ? 'num' : '') + '">' + esc(c.label) + '</th>').join('') + '</tr></thead><tbody>' +
    (rows.length ? rows.map(r => '<tr>' + cols.map(c => '<td class="' + (isNumCol(c) ? 'num' : '') + '">' + (c.phtml ? c.phtml(r) : fmtVal(c.type, cellRaw(c, r))) + '</td>').join('') + '</tr>').join('') : '<tr><td colspan="' + cols.length + '">' + T('لا توجد بيانات') + '</td></tr>') + '</tbody>' +
    (footer ? '<tfoot><tr>' + cols.map((c, i) => '<td class="' + (isNumCol(c) ? 'num' : '') + '">' + (footer[c.key] !== undefined ? fmtVal(c.type, footer[c.key]) : (i === 0 ? esc(footer._label || T('الإجمالي')) : '')) + '</td>').join('') + '</tr></tfoot>' : '') + '</table>';
}
function sigs(labels) { return '<div class="sigs">' + labels.map(l => '<div>' + esc(l) + '</div>').join('') + '</div>'; }
/* توقيعات السندات المطبوعة: تُدار من الإعدادات. {user} = اسم المستخدم الذي سجّل السند، والاسم الفارغ يُكتب باليد */
function signersHTML(userName) {
  const list = (App.settings.voucher_signers || []).filter(x => x && x.t);
  return '<!--keep--><div class="sigs4" style="grid-template-columns:repeat(' + Math.max(1, list.length) + ',1fr)">' + list.map(x => {
    const nm = x.n === '{user}' ? (userName || '') : (x.n || '');
    return '<div><div class="st">' + esc(T(x.t)) + '</div><div class="sn' + (nm ? '' : ' blank') + '">' + esc(nm) + '</div><div class="sl">' + T('التوقيع') + '</div></div>';
  }).join('') + '</div><!--/keep-->';
}

/* ------------------------------------------------ عناصر الصفحات */
function pageHead(title, sub, actions) { return '<div class="page-head"><div><h1>' + esc(title) + '</h1>' + (sub ? '<div class="sub">' + sub + '</div>' : '') + '</div><div class="actions no-print">' + (actions || '') + '</div></div>'; }
function card(title, body, extra, flush) { return '<div class="card">' + (title ? '<div class="hd"><h3>' + esc(title) + '</h3><div class="actions no-print">' + (extra || '') + '</div></div>' : '') + '<div class="bd' + (flush ? ' flush' : '') + '">' + body + '</div></div>'; }
function kpi(label, value, sub, tone, href) { const tag = href ? 'a' : 'div'; return '<' + tag + ' class="kpi ' + (tone || '') + '"' + (href ? ' href="' + href + '"' : '') + '><div class="l">' + esc(label) + '</div><div class="v">' + value + '</div>' + (sub ? '<div class="s">' + sub + '</div>' : '') + '</' + tag + '>'; }
function btn(label, ic, attrs, cls) { return '<button class="btn ' + (cls || '') + '" ' + (attrs || '') + '>' + (ic ? icon(ic, 16) : '') + esc(label) + '</button>'; }
function infoGrid(pairs) { return '<div class="info-grid">' + pairs.filter(p => p).map(p => '<div class="f"><div class="l">' + esc(p[0]) + '</div><div class="v">' + (p[2] ? p[1] : esc(p[1] == null || p[1] === '' ? '—' : p[1])) + '</div></div>').join('') + '</div>'; }
function loading() { if (typeof uxSkeleton === 'function') return uxSkeleton(); return '<div class="loading"><span class="spin"></span> ' + T('جارِ التحميل…') + '</div>'; }
const main = () => $('#main');
function go(h) { if (location.hash === h) navigate(); else location.hash = h; }
/* أزرار التنقل بلا كود مضمّن في HTML (حماية CSP): data-go="#/..." أو data-back */
document.addEventListener('click', e => {
  const g = e.target.closest && e.target.closest('[data-go],[data-back]');
  if (!g || g.disabled) return;
  e.preventDefault();
  if (g.hasAttribute('data-back')) history.back(); else go(g.getAttribute('data-go'));
});

/* ------------------------------------------------ المرفقات */
async function attachmentsBox(el, entity, id, canEdit) {
  const draw = async () => {
    const list = await GET('/api/attachments' + qs({ entity, entity_id: id }));
    el.innerHTML = (list.length ? '<div class="chips">' + list.map(a => '<span class="chip"><a href="/api/attachments/' + a.id + '/file" target="_blank">' + icon('doc', 14) + ' ' + esc(a.filename) + '</a>' + (canEdit ? ' <a href="#" data-del="' + a.id + '" title="' + T('حذف') + '">×</a>' : '') + '</span>').join('') + '</div>' : '<span class="muted small">' + T('لا توجد مرفقات') + '</span>') +
      (canEdit ? ' <button class="btn sm" data-up>' + icon('up', 14) + T('إرفاق ملف') + '</button>' : '');
    $$('[data-del]', el).forEach(a => a.onclick = async e => { e.preventDefault(); if (!await confirmBox(T('حذف المرفق؟'), { danger: true })) return; try { await DEL('/api/attachments/' + a.dataset.del); draw(); } catch (er) { toastErr(er); } });
    const up = $('[data-up]', el); if (up) up.onclick = async () => {
      const f = await pickFile('.pdf,.jpg,.jpeg,.png,.webp,.xlsx,.xls,.docx,.doc,.csv,.txt'); if (!f) return;
      try { await POST('/api/attachments', { entity, entity_id: id, filename: f.name, data: await fileToB64(f) }); toast(T('تم إرفاق الملف')); draw(); } catch (er) { toastErr(er); }
    };
  };
  try { await draw(); } catch (e) { el.innerHTML = ''; }
}

/* ------------------------------------------------ الفترات الزمنية */
function periodRange(k) {
  const d = new Date(), y = d.getFullYear(), m = d.getMonth();
  const f = (yy, mm, dd) => yy + '-' + pad(mm + 1) + '-' + pad(dd);
  const t = todayStr();
  switch (k) {
    case 'w': { const b = addDays(t, -((d.getDay() + 1) % 7)); return { from: b, to: t }; }
    case 'pw': { const b = addDays(t, -((d.getDay() + 1) % 7)); return { from: addDays(b, -7), to: addDays(b, -1) }; }
    case 'm': return { from: f(y, m, 1), to: t };
    case 'pm': { const p = new Date(y, m - 1, 1), e = new Date(y, m, 0); return { from: f(p.getFullYear(), p.getMonth(), 1), to: f(e.getFullYear(), e.getMonth(), e.getDate()) }; }
    case '3m': return { from: addDays(t, -89), to: t };
    case 'y': return { from: y + '-01-01', to: t };
    case 'py': return { from: (y - 1) + '-01-01', to: (y - 1) + '-12-31' };
    default: return { from: '', to: '' };
  }
}
const PERIODS = [['w', 'هذا الأسبوع'], ['pw', 'الأسبوع الماضي'], ['m', 'هذا الشهر'], ['pm', 'الشهر الماضي'], ['3m', 'آخر 3 أشهر'], ['y', 'هذه السنة'], ['py', 'السنة الماضية'], ['all', 'الكل']];
function periodFields(q) {
  return '<div class="fld"><label>' + T('الفترة') + '</label><div class="chips" id="pchips">' + PERIODS.map(p => '<button type="button" class="chip" data-p="' + p[0] + '">' + T(p[1]) + '</button>').join('') + '</div></div>' +
    '<div class="fld"><label>' + T('من تاريخ') + '</label><input type="date" id="p-from" value="' + esc(q.from || '') + '"></div>' +
    '<div class="fld"><label>' + T('إلى تاريخ') + '</label><input type="date" id="p-to" value="' + esc(q.to || '') + '"></div>';
}
function bindPeriod(onChange) {
  $$('#pchips .chip').forEach(c => c.onclick = () => { const r = periodRange(c.dataset.p); $('#p-from').value = r.from; $('#p-to').value = r.to; $$('#pchips .chip').forEach(x => x.classList.remove('on')); c.classList.add('on'); onChange && onChange(); });
}
const periodVal = () => ({ from: $('#p-from') ? $('#p-from').value : '', to: $('#p-to') ? $('#p-to').value : '' });
/* تنبيه عند قص أسطر التقرير — المجاميع من الخادم محسوبة على الفترة كاملة */
function capNote(d) { return d && d.truncated ? '<div class="alert warn">' + esc(T('عُرض أول {0} سطر من {1}. المجاميع محسوبة على الفترة كاملة. ضيّق الفترة لعرض كل الأسطر.', numf(d.rows.length), numf(d.row_count))) + '</div>' : ''; }
function periodLabel(f, t) { return (f || t) ? T('الفترة: من {0} إلى {1}', f || T('البداية'), t || T('اليوم')) : T('الفترة: كل الحركات'); }

/* ------------------------------------------------ التنقل */
function route(pattern, fn, perms) { App.routes.push({ rx: new RegExp('^' + pattern.replace(/:(\w+)/g, '([^/]+)') + '$'), fn, perms }); }
async function navigate() {
  if (!App.user) return;
  const md = $('#modals'); if (md && md.children.length) md.innerHTML = '';
  const hash = location.hash.slice(1) || firstPage();
  const [path, query] = hash.split('?');
  const q = Object.fromEntries(new URLSearchParams(query || ''));
  for (const r of App.routes) {
    const m = path.match(r.rx); if (!m) continue;
    setActiveNav(path, q); closeTopMenus();
    const okPerm = ANY_DEVICE_ROUTES.includes(path) ? hasPerm(...[].concat(r.perms || [])) : can(...[].concat(r.perms || []));
    if (r.perms && !okPerm && !(r.perms === 'admin' && isAdmin())) { main().innerHTML = '<div class="empty-state">' + icon('lock', 40) + '<p>' + T('ليست لديك صلاحية لفتح هذه الصفحة') + '</p></div>'; return; }
    main().innerHTML = loading();
    try { await r.fn(q, ...m.slice(1).map(decodeURIComponent)); } catch (e) { console.error('route', path, e && e.stack); main().innerHTML = '<div class="alert bad">' + esc(e.message) + '</div>'; }
    if (typeof whBar === 'function' && WH_PATHS.test(path)) try { whBar(); } catch (e) { }
    window.scrollTo(0, 0); document.body.classList.remove('side-open');
    return;
  }
  main().innerHTML = '<div class="empty-state">' + T('الصفحة غير موجودة') + '</div>';
}
window.addEventListener('hashchange', navigate);
function firstPage() { const n = navItems().find(x => !x.sec); return n ? n.href.slice(1) : '/about'; }
/* كل عناصر القائمة دون فلترة الصلاحيات (تستخدمها أيضاً شاشة «لماذا هذا النظام» لأسماء الشاشات) */
function navAll() {
  return [
    { sec: 'الرئيسية' },
    { href: '#/dashboard', ic: 'home', t: 'لوحة التحكم', p: ['dashboard'] },
    { href: '#/search', ic: 'search', t: 'البحث الشامل' },
    { href: '#/why', ic: 'info', t: 'لماذا هذا النظام' },
    { href: '#/assistant', ic: 'spark', t: 'المساعد «عيد»', p: ['assistant'] },
    { sec: 'المستودع' },
    { href: '#/inventory', ic: 'clip', t: 'الأرصدة والمواقع', p: ['items_view'] },
    { href: '#/items', ic: 'box', t: 'الأصناف: إضافة وتعديل', p: ['items_manage'] },
    { href: '#/tires', ic: 'tire', t: 'الإطارات', p: ['items_view', 'units_view'] },
    { href: '#/get', ic: 'get', t: 'أدوات القطع الأرضية (GET)', p: ['items_view', 'machines_view', 'wo_view', 'units_view'] },
    { href: '#/used', ic: 'recycle', t: 'القطع المستعملة', p: ['units_view', 'units_manage'] },
    { href: '#/repaired', ic: 'wrench', t: 'القطع المصلّحة', p: ['units_view', 'units_manage', 'items_view'] },
    { href: '#/stocktakes', ic: 'clip', t: 'الجرد الفعلي (عدّ المخزون)', p: ['stocktake', 'stocktake_approve'] },
    { href: '#/card', ic: 'card', t: 'بطاقة حركة مادة', p: ['items_view'] },
    { href: '#/import', ic: 'up', t: 'استيراد البيانات (الجرد والآليات)', p: ['items_manage', 'machines_manage'] },
    { href: '#/readiness', ic: 'check', t: 'جاهزية البيانات', p: ['items_manage', 'machines_manage'] },
    { sec: 'الحركة' },
    { href: '#/vouchers/new/IN', ic: 'in', t: 'استلام (سند إدخال)', p: ['receipt_create'] },
    { href: '#/vouchers/new/OUT', ic: 'out', t: 'صرف (آلية / نقطة زيوت)', p: ['issue_create'], cta: true },
    { href: '#/vouchers/new/RET', ic: 'ret', t: 'إرجاع من آلية', p: ['return_create'] },
    { href: '#/custody', ic: 'users', t: 'العِدد والعهد', p: ['vouchers_view', 'issue_create', 'return_create'] },
    { href: '#/external', ic: 'ext', t: 'الصرف لجهات خارجية', p: ['external_view', 'external_issue'] },
    { href: '#/pending-invoices', ic: 'inv', t: 'بانتظار الفاتورة', p: ['receipt_create', 'invoices_view', 'invoices_manage', 'units_view', 'units_manage'] },
    { href: '#/daily', ic: 'cal', t: 'سجل الصرف اليومي', p: ['vouchers_view', 'reports'] },
    { href: '#/vouchers', ic: 'doc', t: 'كل السندات', p: ['vouchers_view'] },
    { sec: 'المشتريات' },
    { href: '#/prs/new', ic: 'plus', t: 'طلب شراء جديد', p: ['pr_create'] },
    { href: '#/prs', ic: 'cart', t: 'متابعة طلبات الشراء', p: ['pr_view', 'pr_create', 'pr_approve'] },
    { href: '#/invoices', ic: 'inv', t: 'الفواتير', p: ['invoices_view', 'invoices_manage'] },
    { href: '#/master?tab=suppliers&kind=supplier', ic: 'cart', t: 'الموردون', p: ['master_data'] },
    { sec: 'الإصلاحات' },
    { href: '#/wc', ic: 'check', t: 'دورة الإصلاح (إنجاز العمل)', p: ['units_view', 'units_manage'] },
    { href: '#/repairs', ic: 'wrench', t: 'أرشيف الإصلاحات', p: ['units_view', 'units_manage'] },
    { href: '#/components', ic: 'gear', t: 'المكونات الرئيسية (Major Components)', p: ['machines_view', 'wo_view', 'wo_manage', 'machines_manage', 'units_view', 'units_manage'] },
    { href: '#/master?tab=suppliers&kind=repair', ic: 'id', t: 'جهات الإصلاح (الورش)', p: ['master_data'] },
    { sec: 'الصيانة الوقائية' },
    { href: '#/pm', ic: 'clip', t: 'لوحة الاستحقاق وتوفر المواد', p: ['machines_view', 'wo_view', 'wo_manage', 'machines_manage', 'issue_create'] },
    { href: '#/pm/meters', ic: 'gear', t: 'تحديث العدادات', p: ['machines_manage', 'wo_manage', 'issue_create'], anyDevice: true },
    { href: '#/pm/service', ic: 'wrench', t: 'تنفيذ صيانة', p: ['issue_create', 'machines_manage', 'wo_manage'] },
    { href: '#/pm/sos', ic: 'drop', t: 'عينات الزيت S.O.S', p: ['machines_view', 'wo_view', 'wo_manage', 'machines_manage', 'issue_create'] },
    { href: '#/pm/setup', ic: 'edit', t: 'إعداد الصيانات', p: ['machines_view', 'machines_manage', 'maint_settings'] },
    { sec: 'الزيوت والسوائل' },
    { href: '#/oils', ic: 'drop', t: 'لوحة الزيوت ونقاط التزويد', p: ['wo_view', 'wo_manage', 'machines_view', 'machines_manage', 'reports', 'issue_create', 'maint_settings'] },
    { href: '#/oils/entry', ic: 'edit', t: 'نموذج الزيوت اليومي', p: ['wo_manage', 'machines_manage'], anyDevice: true },
    { href: '#/oils/waste', ic: 'recycle', t: 'الزيت العادم', p: ['wo_view', 'wo_manage', 'machines_view', 'machines_manage', 'reports', 'issue_create', 'maint_settings'] },
    { href: '#/oils/forecast', ic: 'cart', t: 'احتياج الشهر', p: ['wo_view', 'wo_manage', 'machines_view', 'machines_manage', 'reports', 'issue_create', 'maint_settings'] },
    { href: '#/oils/setup', ic: 'gear', t: 'إعداد الزيوت والحجرات', p: ['maint_settings'] },
    { sec: 'الآليات والتقارير' },
    { href: '#/fleet', ic: 'chart', t: 'بوابة صيانة الأسطول', p: ['wo_view', 'wo_manage', 'machines_view', 'machines_manage', 'reports', 'fleet_entry', 'maint_settings'], anyDevice: true },
    { href: '#/machines', ic: 'truck', t: 'الآليات والسيارات', p: ['machines_view'] },
    { href: '#/costs', ic: 'chart', t: 'مركز كلف الآليات', p: ['reports'], all: ['reports', 'costs_view'] },
    { href: '#/costs/log', ic: 'doc', t: 'سجل صرف الآلية', p: ['machines_view', 'reports', 'costs_view'] },
    { href: '#/reports', ic: 'chart', t: 'التقارير', p: ['reports', 'audit_view'] },
    { sec: 'الإعدادات' },
    { href: '#/settings', ic: 'db', t: 'الإعدادات والنسخ الاحتياطي', admin: true },
    { href: '#/numbering', ic: 'doc', t: 'ترقيم المستندات', admin: true },
    { href: '#/users', ic: 'users', t: 'المستخدمون والصلاحيات', admin: true },
    { href: '#/master?tab=employees', ic: 'users', t: 'الموظفون والفنيون', p: ['master_data'] },
    { href: '#/master?tab=categories', ic: 'box', t: 'الفئات والأقسام', p: ['master_data'] },
    { href: '#/about', ic: 'info', t: 'حول النظام والمساعدة' }
  ];
}
function navItems() {
  const I = navAll();
  const out = []; let pendingSec = null;
  I.forEach(x => {
    if (x.sec) { pendingSec = x; return; }
    if (x.admin ? !isAdmin() : (x.p && !(x.anyDevice ? hasPerm(...x.p) : can(...x.p)) && !(x.p.includes('items_view') && can('units_view') && x.href === '#/tires'))) return;
    if (x.all && !x.all.every(p => can(p))) return;
    if (pendingSec) { out.push(pendingSec); pendingSec = null; }
    out.push(x);
  });
  return out;
}
function navGroups() {
  const groups = [];
  navItems().forEach(x => { if (x.sec) groups.push({ t: x.sec, items: [] }); else if (groups.length) groups[groups.length - 1].items.push(x); });
  return groups.filter(g => g.items.length);
}
function topNavHTML() {
  const groups = navGroups();
  return groups.map((g, gi) => {
    if (g.t === 'الرئيسية') { const d = g.items.find(x => x.href === '#/dashboard') || g.items[0]; return '<a class="tn-btn tn-direct" href="' + d.href + '">' + icon(d.ic, 16) + T(g.t) + '</a>'; }
    const items = g.items.map(x => (x.act ? '<div class="tn-sep"></div>' : '') + '<a href="' + x.href + '" class="' + (x.act || x.act2 ? 'act' : '') + '">' + icon(x.ic, 16) + '<span>' + T(x.t) + '</span></a>').join('');
    return '<div class="tn-grp' + (gi >= groups.length - 2 ? ' end' : '') + '"><button type="button" class="tn-btn">' + T(g.t) + '<span class="car">' + icon('down', 14) + '</span></button><div class="tn-menu">' + items + '</div></div>';
  }).join('');
}
function closeTopMenus() { $$('#topnav .tn-grp.open').forEach(g => g.classList.remove('open')); }
function bindTopNav() {
  $$('#topnav .tn-grp > .tn-btn').forEach(b => b.onclick = e => { e.stopPropagation(); const g = b.parentElement, was = g.classList.contains('open'); closeTopMenus(); if (!was) g.classList.add('open'); });
  $$('#topnav .tn-menu a').forEach(a => a.addEventListener('click', () => { closeTopMenus(); a.blur(); const g = a.closest('.tn-grp'); g.classList.add('nohover'); setTimeout(() => g.classList.remove('nohover'), 400); }));
  document.addEventListener('click', e => { if (!e.target.closest('#topnav')) closeTopMenus(); });
}
function setActiveNav(path, q) {
  q = q || {};
  const score = a => {
    const [hp, hq] = a.getAttribute('href').slice(1).split('?'); const hqo = Object.fromEntries(new URLSearchParams(hq || ''));
    if (hqo.add) return -1;
    if (!(path === hp || path.startsWith(hp + '/'))) return -1;
    for (const k in hqo) if (String(q[k] || (k === 'tab' && hp === '/master' ? 'employees' : '')) !== hqo[k]) return -1;
    return hp.length * 10 + Object.keys(hqo).length;
  };
  ['#nav a', '#topnav a'].forEach(sel => {
    let best = null, bs = -1;
    $$(sel).forEach(a => { a.classList.remove('active'); const sc = score(a); if (sc > bs) { bs = sc; best = a; } });
    if (best && bs >= 0 && !best.classList.contains('cta')) best.classList.add('active');
  });
  $$('#topnav .tn-grp').forEach(g => g.classList.toggle('active', !!$('a.active', g)));
}

/* ------------------------------------------------ الهيكل العام */
function buildShell() {
  $('#auth').classList.add('hidden'); $('#app').classList.remove('hidden');
  const s = App.settings;
  $('#brand-co').textContent = App.lang === 'en' ? (s.company_name_en || s.company_name || '') : (s.company_name || '');
  $('#brand-co').parentElement.querySelector('b').textContent = T('نظام إدارة المستودع');
  $('#nav').innerHTML = navItems().map(x => x.sec ? '<div class="sec">' + T(x.sec) + '</div>' : '<a href="' + x.href + '" class="' + (x.cta ? 'cta' : '') + '">' + icon(x.ic) + '<span>' + T(x.t) + '</span></a>').join('');
  $('#topnav').innerHTML = topNavHTML(); bindTopNav();
  if (typeof mountEid === 'function') mountEid();
  $('#tb-title').textContent = T('نظام إدارة المستودع'); $('#tb-co').textContent = $('#brand-co').textContent;
  $('#top .top-brand').setAttribute('aria-label', T('نظام إدارة المستودع') + ($('#brand-co').textContent ? ' — ' + $('#brand-co').textContent : ''));  // اسم الرابط يبدأ بنصه الظاهر (يبقى للرابط اسم على الهاتف حين يُخفى النص)
  $('#top-cta').innerHTML = can('issue_create') ? '<a class="btn primary" href="#/vouchers/new/OUT">' + icon('out', 16) + T('سند إخراج') + '</a>' : '';
  $('#side-foot').innerHTML = T('الإصدار') + ' ' + esc(s.version || '') + '<br>' + T('برمجة وتطوير') + ': <span class="ltr">' + esc(s.developer || '') + '</span>';
  $('#menu-btn').innerHTML = icon('menu');
  $('#menu-btn').onclick = () => document.body.classList.toggle('side-open');
  // الضغط خارج القائمة الجانبية (على الخلفية المعتمة) يغلقها
  document.addEventListener('click', e => {
    if (!document.body.classList.contains('side-open')) return;
    if (e.target.closest('#side') || e.target.closest('#menu-btn')) return;
    document.body.classList.remove('side-open'); e.preventDefault(); e.stopPropagation();
  }, true);
  $('#gs-ic').innerHTML = icon('search', 16); $('#gsearch').placeholder = T('بحث سريع: رقم قطعة، اسم صنف، رقم آلية أو لوحة، رقم سند…');
  const u = App.user;
  $('#user-menu').innerHTML = '<button class="btn ghost" id="um-btn"><span class="avatar">' + esc((u.full_name || '?').trim().charAt(0)) + '</span><span class="uname">' + esc(u.full_name) + '<br><span class="muted small">' + esc(T(u.role_label)) + '</span></span></button><div class="menu hidden" id="um">' +
    '<button data-a="lang">' + icon('globe', 16) + (App.lang === 'ar' ? 'English' : 'العربية') + '</button>' +
    '<button data-a="fs">' + icon('font', 16) + T('حجم الخط') + '</button>' +
    '<button data-a="pw">' + icon('lock', 16) + T('تغيير كلمة المرور') + '</button>' +
    '<button data-a="ntfy">' + icon('bell', 16) + T('التنبيهات على الهاتف') + '</button>' +
    '<a href="#/about">' + icon('info', 16) + T('حول النظام والمساعدة') + '</a>' +
    '<button data-a="out">' + icon('logout', 16) + T('تسجيل الخروج') + '</button></div>';
  $('#um-btn').onclick = e => { e.stopPropagation(); $('#um').classList.toggle('hidden'); };
  document.addEventListener('click', () => { const m = $('#um'); if (m) m.classList.add('hidden'); });
  $$('#um [data-a]').forEach(b => b.onclick = () => {
    const a = b.dataset.a;
    if (a === 'lang') setLang(App.lang === 'ar' ? 'en' : 'ar');
    if (a === 'fs') { const order = ['s', 'm', 'l', 'xl']; const cur = store('wms_fs') || 'm'; store('wms_fs', order[(order.indexOf(cur) + 1) % order.length]); applyLang(); toast(T('حجم الخط') + ': ' + ({ s: T('صغير'), m: T('متوسط'), l: T('كبير'), xl: T('كبير جداً') })[store('wms_fs')]); }
    if (a === 'pw') changePassword();
    if (a === 'ntfy') phoneAlerts();
    if (a === 'out') logout();
  });
  const d = App.device || {};
  const warns = [];
  if (!d.authorized && d.mode !== 'off' && !isDev()) warns.push(icon('monitor', 15) + ' ' + T('وضع المتابعة: هذا الجهاز للعرض وإدخال العدادات، وباقي العمليات من جهاز المستودع المعتمد.'));
  if (isAdmin()) (App.warnings || []).forEach(w => warns.push(icon('shield', 15) + ' ' + esc(trErr(w))));
  const rp = App.replica || {};
  if (rp.role === 'standby') warns.unshift(icon('db', 15) + ' <b>' + T('جهاز احتياطي — للقراءة فقط.') + '</b> ' + (rp.error ? '<span class="bad-ink">' + T('التزامن متوقف: {0}', esc(trErr(rp.error))) + '</span>' : rp.last_sync_ago == null ? T('بانتظار أول تزامن…') : T('آخر تزامن مع الرئيسي قبل {0} ثانية', rp.last_sync_ago)) + (isAdmin() ? ' <a href="#/settings#replica">' + T('التفاصيل') + '</a>' : ''));
  else if (rp.enabled && isAdmin() && (rp.standby_seen_ago == null || rp.standby_seen_ago > 120)) warns.push(icon('db', 15) + ' ' + T('الجهاز الاحتياطي لم يتصل منذ أكثر من دقيقتين — تحقق منه.') + ' <a href="#/settings#replica">' + T('التفاصيل') + '</a>');
  $('#sys-warn').innerHTML = warns.map(w => '<div>' + w + '</div>').join('');
  bindGlobalSearch();
  if (typeof startHealth === 'function') startHealth();
}
function bindGlobalSearch() {
  const inp = $('#gsearch'), box = $('#gs-res');
  let links = [], sel = -1;
  const run = debounce(async () => {
    const q = inp.value.trim(); if (q.length < 2) { box.classList.add('hidden'); return; }
    try {
      const r = await GET('/api/search' + qs({ q })); let h = ''; links = [];
      const add = (title, arr, f) => { if (arr && arr.length) { h += '<div class="grp">' + T(title) + '</div>'; arr.forEach(x => { const l = f(x); links.push(l[0]);
        h += l[2] ? '<div class="gs-item"><a href="' + l[0] + '" data-card="' + l[2] + '">' + l[1] + '</a><a class="gs-card" href="' + l[2] + '" title="' + T('بطاقة المادة') + '">' + icon('card', 16) + '</a></div>' : '<a href="' + l[0] + '">' + l[1] + '</a>'; }); } };
      add('الأصناف', r.items, x => [itemHref(x), '<b class="ltr">' + esc(x.part_no) + '</b> ' + esc(itemName(x)) + (x.brand ? ' <span class="muted small">' + esc(x.brand) + '</span>' : '') + ' <span class="muted small">(' + qty(x.qty) + ' ' + esc(TD(x.unit)) + (x.location ? ' · ' + esc(x.location) : '') + ')</span>', '#/items/' + x.id]);
      add('الإطارات والقطع المرقّمة', r.units, x => ['#/units/' + x.id, '<b class="ltr">' + esc(x.serial_no || x.no) + '</b> ' + esc(x.kind === 'tire' ? (x.size || '') + ' ' + (x.brand || '') : (x.part_no || x.description || ''))]);
      add('الموردون', r.suppliers, x => ['#/master?tab=suppliers&q=' + encodeURIComponent(x.name), esc(x.name) + (x.phone ? ' <span class="muted small ltr">' + esc(x.phone) + '</span>' : '')]);
      add('الموظفون', r.employees, x => ['#/master?tab=employees&q=' + encodeURIComponent(x.name), esc(x.name) + (x.job_title ? ' <span class="muted small">' + esc(x.job_title) + '</span>' : '')]);
      add('الآليات', r.machines, x => ['#/machines/' + x.id, '<b class="ltr">' + esc(x.code) + '</b> ' + esc(TD(x.type)) + ' ' + esc(x.model || '') + (x.plate_no ? ' · <span class="ltr">' + esc(x.plate_no) + '</span>' : '')]);
      add('السندات', r.vouchers, x => ['#/vouchers/' + x.id, '<b class="ltr">' + esc(x.no) + '</b> ' + vtl(x.type) + ' · ' + esc(x.date)]);
      add('طلبات الشراء', r.prs, x => ['#/prs/' + x.id, '<b class="ltr">' + esc(x.no) + '</b> ' + stl('pr', x.status)]);
      add('الفواتير', r.invoices, x => ['#/invoices/' + x.id, '<b class="ltr">' + esc(x.invoice_no) + '</b> ' + esc(x.supplier)]);
      const all = '#/search?q=' + encodeURIComponent(q); links.push(all);
      box.innerHTML = (r.items && r.items.length ? '<div class="grp">' + T('ضغطة: قسم المادة — ضغطتان: بطاقة المادة') + '</div>' : '') + (h || '<div class="grp">' + T('لا توجد نتائج') + '</div>') + '<a class="all" href="' + all + '">' + icon('search', 14) + ' ' + T('عرض كل النتائج في شاشة البحث الشامل') + '</a>'; box.classList.remove('hidden'); sel = -1;
    } catch (e) { box.classList.add('hidden'); }
  }, 260);
  inp.oninput = run;
  inp.onkeydown = e => {
    const as = $$('a:not(.gs-card)', box);
    if (e.key === 'ArrowDown') { sel = Math.min(sel + 1, as.length - 1); as.forEach((a, i) => a.classList.toggle('sel', i === sel)); e.preventDefault(); }
    else if (e.key === 'ArrowUp') { sel = Math.max(sel - 1, 0); as.forEach((a, i) => a.classList.toggle('sel', i === sel)); e.preventDefault(); }
    else if (e.key === 'Enter') { const v = inp.value.trim(); const l = sel >= 0 ? links[sel] : (v ? '#/search?q=' + encodeURIComponent(v) : ''); if (l) { location.hash = l; box.classList.add('hidden'); inp.value = ''; inp.blur(); } }
    else if (e.key === 'Escape') box.classList.add('hidden');
  };
  inp.onblur = () => setTimeout(() => box.classList.add('hidden'), 200);
  box.onmousedown = e => e.preventDefault();
  box.onclick = e => { if (e.target.closest('a[data-card]')) return; box.classList.add('hidden'); inp.value = ''; inp.blur(); };
}
function hideGlobalSearch() { const b = $('#gs-res'), i = $('#gsearch'); if (b) b.classList.add('hidden'); if (i) { i.value = ''; i.blur(); } }
/* روابط نتائج البحث: ضغطة = قسم المادة مع إبراز صفّها، ضغطتان = بطاقة المادة مباشرة */
(function () {
  let timer = null;
  document.addEventListener('click', e => {
    const a = e.target.closest('a[data-card]'); if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
    e.preventDefault(); clearTimeout(timer);
    if (e.detail > 1) return;
    const href = a.getAttribute('href');
    timer = setTimeout(() => { hideGlobalSearch(); location.hash = href; }, 280);
  });
  document.addEventListener('dblclick', e => {
    const a = e.target.closest('a[data-card]'); if (!a) return;
    e.preventDefault(); clearTimeout(timer); hideGlobalSearch(); location.hash = a.dataset.card;
  });
})();
async function changePassword() {
  await formModal({ title: T('تغيير كلمة المرور'), fields: [
    { key: 'old', label: T('كلمة المرور الحالية'), type: 'password', required: true, span: 'all' },
    { key: 'new', label: T('كلمة المرور الجديدة'), type: 'password', required: true, span: 'all' },
    { key: 'new2', label: T('تأكيد كلمة المرور الجديدة'), type: 'password', required: true, span: 'all' }],
    onSubmit: async d => { if (d.new !== d.new2) throw new Error(T('كلمتا المرور غير متطابقتين')); await POST('/api/me/password', { old: d.old, new: d.new }); toast(T('تم تغيير كلمة المرور')); } });
}
async function logout() { try { await POST('/api/logout'); } catch (e) { } App.user = null; location.hash = ''; showLogin(); }

/* ------------------------------------------------ الدخول والإعداد الأول */
function authFrame(inner, wide) {
  const s = App.status || {};
  $('#app').classList.add('hidden');
  const a = $('#auth'); a.classList.remove('hidden');
  a.innerHTML = '<div class="auth-card ' + (wide ? 'wide' : '') + '"><div class="auth-top"><button class="btn ghost sm" id="lang-btn">' + icon('globe', 15) + (App.lang === 'ar' ? 'English' : 'العربية') + '</button></div><div class="auth-logo"><img src="/logo.png" alt=""></div><div class="auth-co">' + esc(s.company_name || '') + '</div><div class="auth-co-en">' + esc(s.company_name_en || '') + '</div><div class="auth-sys">' + T('نظام إدارة مستودع المشروع') + (s.project_name ? '<div class="small muted">' + esc(s.project_name) + '</div>' : '') + '</div>' + inner + '<div class="auth-dev">' + T('برمجة وتطوير') + ': <span class="ltr">' + esc(s.developer || '') + '</span></div></div>';
  $('#lang-btn').onclick = () => setLang(App.lang === 'ar' ? 'en' : 'ar');
}
function showLogin() {
  authFrame('<form id="login-f"><div class="fld"><label>' + T('اسم المستخدم') + '</label><input type="text" id="lu" autocomplete="username" required></div><div class="fld" style="margin-top:10px"><label>' + T('كلمة المرور') + '</label><input type="password" id="lp" autocomplete="current-password" required></div><div class="form-err" id="le"></div><button class="btn primary" style="width:100%;justify-content:center;margin-top:14px;padding:10px" type="submit">' + T('دخول') + '</button></form><div style="text-align:center;margin-top:10px"><a href="#" id="forgot" class="small">' + T('نسيت كلمة مرور حساب المبرمج؟') + '</a></div>');
  $('#lu').focus();
  $('#login-f').onsubmit = async e => {
    e.preventDefault(); $('#le').textContent = '';
    try { await api('/api/login', { method: 'POST', body: { username: $('#lu').value.trim(), password: $('#lp').value }, noAuth: true }); App.justIn = true; await boot(); }
    catch (er) { $('#le').textContent = er.message; }
  };
  $('#forgot').onclick = e => { e.preventDefault(); devRecover(); };
}
function devRecover() {
  formModal({ title: T('استعادة حساب المبرمج'), intro: '<p class="small muted">' + T('أدخل مفتاح الاسترداد الذي ظهر عند إعداد النظام.') + '</p>', fields: [
    { key: 'username', label: T('اسم مستخدم المبرمج'), required: true, span: 'all' },
    { key: 'recovery_key', label: T('مفتاح الاسترداد'), required: true, span: 'all', ltr: true, ph: 'XXXXX-XXXXX-XXXXX-XXXXX' },
    { key: 'new_password', label: T('كلمة المرور الجديدة'), type: 'password', required: true, span: 'all' }],
    onSubmit: async d => { await api('/api/dev/recover', { method: 'POST', body: d, noAuth: true }); toast(T('تم تغيير كلمة المرور. سجّل الدخول الآن.')); } });
}
function showSetup() {
  const s = App.status || {};
  const fields = [
    { key: 'h1', type: 'html', span: 'all', html: '<h3 style="margin:4px 0 0">' + T('1) حساب المبرمج — مخطط النظام') + '</h3><div class="hint">' + T('هذا الحساب محمي ولا يستطيع أحد تعديله غيرك، ومنه تنشئ باقي المستخدمين.') + '</div>' },
    { key: 'full_name', label: T('الاسم الكامل'), required: true, def: s.developer || '' },
    { key: 'username', label: T('اسم المستخدم'), required: true, ltr: true },
    { key: 'password', label: T('كلمة المرور (10 أحرف على الأقل)'), type: 'password', required: true },
    { key: 'password2', label: T('تأكيد كلمة المرور'), type: 'password', required: true },
    { key: 'h2', type: 'html', span: 'all', html: '<h3 style="margin:8px 0 0">' + T('2) بيانات الشركة والمشروع') + '</h3>' },
    { key: 'company_name', label: T('اسم الشركة بالعربية'), def: s.company_name || '', span: 'all' },
    { key: 'company_name_en', label: T('اسم الشركة بالإنجليزية'), def: s.company_name_en || '', span: 'all', ltr: true },
    { key: 'project_name', label: T('اسم المشروع / الموقع'), def: s.project_name || 'مشروع الحسا', ph: T('مثال: مشروع الحسا') },
    { key: 'currency', label: T('العملة'), def: 'د.أ', list: ['د.أ', 'JOD', 'ر.س', 'د.ع', 'د.إ', 'ج.م', '$'] },
    { key: 'currency_decimals', label: T('المنازل العشرية'), type: 'select', def: '3', options: ['0', '1', '2', '3'].map(x => ({ v: x, l: x })) },
    { key: 'demo', label: T('تعبئة بيانات تجريبية (6 أشهر من الحركات) للتعرّف على النظام — يمكن مسحها لاحقاً'), type: 'checkbox', span: 'all', def: 0 }];
  authFrame('<h3 style="text-align:center;margin:0 0 12px">' + T('إعداد النظام لأول مرة') + '</h3><form id="setup-f">' + formHTML(fields, {}) + '<div class="form-err" id="se"></div><button class="btn primary" style="width:100%;justify-content:center;margin-top:12px;padding:10px" type="submit">' + T('ابدأ') + '</button></form>', true);
  $('#setup-f').onsubmit = async e => {
    e.preventDefault(); const d = readForm($('#setup-f'), fields); $('#se').textContent = '';
    if (!d.full_name || !d.username || !d.password) { $('#se').textContent = T('أكمل بيانات حساب المبرمج'); return; }
    if (d.password !== d.password2) { $('#se').textContent = T('كلمتا المرور غير متطابقتين'); return; }
    const b = $('#setup-f button[type=submit]'); b.disabled = true; b.innerHTML = '<span class="spin"></span> ' + T('جارِ الإعداد…');
    try { const r = await api('/api/setup', { method: 'POST', body: d, noAuth: true }); showRecoveryKey(r.recovery_key); }
    catch (er) { $('#se').textContent = er.message; b.disabled = false; b.textContent = T('ابدأ'); }
  };
}
function showRecoveryKey(key) {
  authFrame('<div class="alert warn" style="margin-top:6px">' + T('احفظ مفتاح الاسترداد هذا في مكان آمن (اكتبه أو اطبعه). يُستخدم فقط إذا نسيت كلمة مرور حساب المبرمج، ولن يظهر مرة أخرى.') + '</div><div class="recovery-key ltr">' + esc(key) + '</div><label class="check" style="margin:12px 0"><input type="checkbox" id="rk-ok"> ' + T('حفظت المفتاح في مكان آمن') + '</label><div class="actions"><button class="btn" id="rk-print">' + icon('print', 16) + T('طباعة') + '</button><button class="btn primary" id="rk-go" disabled>' + T('متابعة') + '</button></div>');
  $('#rk-ok').onchange = () => { $('#rk-go').disabled = !$('#rk-ok').checked; };
  $('#rk-print').onclick = () => { const w = window.open('', '_blank'); if (w) { w.document.write('<html dir="rtl"><body style="font-family:Tahoma;padding:30px"><h2>مفتاح استرداد حساب المبرمج</h2><p style="font-size:24px;letter-spacing:2px;direction:ltr">' + esc(key) + '</p><p>' + esc((App.status || {}).company_name || '') + '</p></body></html>'); w.document.close(); w.print(); } };
  $('#rk-go').onclick = () => boot();
}

/* ------------------------------------------------ التشغيل */
async function boot() {
  try {
    const me = await api('/api/me', { noAuth: true });
    App.user = me.user; App.settings = me.settings || {}; App.device = me.device || {}; App.warnings = me.system_warnings || []; App.replica = me.replica || {};
    App.meta = await GET('/api/meta');
    buildShell();
    if (!location.hash || location.hash === '#' || location.hash === '#/') location.hash = '#' + firstPage(); else navigate();
    if (App.justIn) { App.justIn = false; setTimeout(() => { if (typeof eidGreet === 'function') eidGreet(); }, 700); }
  } catch (e) { showLogin(); }
}
App.start = async function () {
  applyLang();
  try { App.status = await api('/api/status', { noAuth: true }); } catch (e) { $('#auth').classList.remove('hidden'); $('#auth').innerHTML = '<div class="auth-card"><div class="alert bad">' + esc(e.message) + '</div></div>'; return; }
  document.title = T('نظام إدارة المستودع') + ' — ' + (App.lang === 'en' ? (App.status.company_name_en || '') : (App.status.company_name || ''));
  if (App.status.setup_needed) { showSetup(); return; }
  if (App.user) { buildShell(); navigate(); return; }
  boot();
};


/* ------------------------------------------------ البحث الشامل: الانتقال للمادة داخل قسمها */
function itemHref(x) {
  return x.section ? '#/section/' + x.section + qs({ q: x.part_no, hl: x.id }) : '#/items/' + x.id;
}
function searchResultsHTML(r, o) {
  o = o || {}; const lim = o.limit || 0, q = o.q || '';
  const grp = (title, arr, row) => {
    if (!arr || !arr.length) return '';
    const shown = lim ? arr.slice(0, lim) : arr;
    return '<div><div class="grp-h"><span>' + T(title) + ' <span class="badge">' + arr.length + '</span></span>' + (lim && arr.length > lim ? '<a href="#/search?q=' + encodeURIComponent(q) + '">' + T('عرض الكل') + '</a>' : '') + '</div><div class="list">' + shown.map(row).join('') + '</div></div>';
  };
  const go_ = t => '<span class="go">' + T(t) + '</span>';
  const h = grp('المواد', r.items, x => '<div class="sr-row"><a class="sr-main" href="' + itemHref(x) + '" data-card="#/items/' + x.id + '"><span class="pn ltr">' + esc(x.part_no) + '</span><span>' + esc(itemName(x)) + '</span>' +
      (x.brand ? '<span class="muted small">' + esc(x.brand) + '</span>' : '') + '<span class="badge brand">' + esc(T(SECTION_T[x.section] || catName(x) || '')) + '</span>' +
      '<span class="small">' + T('الرصيد') + ': <b>' + qty(x.qty) + '</b> ' + esc(TD(x.unit)) + '</span>' + (x.location ? '<span class="small">' + T('الموقع') + ': <b>' + esc(x.location) + '</b></span>' : '') +
      (x.alt_part_nos ? '<span class="muted small ltr">' + esc(x.alt_part_nos) + '</span>' : '') + go_('عرض في القسم') + '</a><a class="sr-card" href="#/items/' + x.id + '">' + icon('card', 15) + T('البطاقة') + '</a></div>') +
    grp('الآليات والسيارات', r.machines, x => '<a href="#/machines/' + x.id + '"><span class="pn ltr">' + esc(x.code) + '</span><span>' + esc(TD(x.type)) + ' ' + esc(x.model || '') + '</span>' + (x.plate_no ? '<span class="small ltr">' + esc(x.plate_no) + '</span>' : '') + (x.site ? '<span class="muted small">' + esc(TD(x.site)) + '</span>' : '') + go_('بطاقة الآلية') + '</a>') +
    grp('الإطارات والقطع المرقّمة', r.units, x => '<a href="#/units/' + x.id + '"><span class="pn ltr">' + esc(x.serial_no || x.no) + '</span><span>' + esc(x.kind === 'tire' ? (x.size || '') + ' ' + (x.brand || '') : (x.part_no || '') + ' ' + (x.description || '')) + '</span>' + (x.machine ? '<span class="small">' + T('على') + ' ' + esc(x.machine) + '</span>' : '') + go_('فتح') + '</a>') +
    grp('السندات', r.vouchers, x => '<a href="#/vouchers/' + x.id + '"><span class="pn ltr">' + esc(x.no) + '</span>' + vtb(x.type) + '<span class="small">' + esc(x.date) + '</span>' + (x.receiver_name || x.party_name ? '<span class="muted small">' + esc(x.receiver_name || x.party_name) + '</span>' : '') + go_('فتح') + '</a>') +
    grp('طلبات الشراء', r.prs, x => '<a href="#/prs/' + x.id + '"><span class="pn ltr">' + esc(x.no) + '</span>' + sb('pr', x.status) + '<span class="small">' + esc(x.date || '') + '</span>' + go_('فتح') + '</a>') +
    grp('الفواتير', r.invoices, x => '<a href="#/invoices/' + x.id + '"><span class="pn ltr">' + esc(x.invoice_no) + '</span><span>' + esc(x.supplier) + '</span><span class="small">' + esc(x.date || '') + '</span>' + go_('فتح') + '</a>') +
    grp('الموردون', r.suppliers, x => '<a href="#/master?tab=suppliers&q=' + encodeURIComponent(x.name) + '"><span>' + esc(x.name) + '</span>' + (x.contact ? '<span class="muted small">' + esc(x.contact) + '</span>' : '') + (x.phone ? '<span class="small ltr">' + esc(x.phone) + '</span>' : '') + go_('فتح') + '</a>') +
    grp('الموظفون', r.employees, x => '<a href="#/master?tab=employees&q=' + encodeURIComponent(x.name) + '"><span>' + esc(x.name) + '</span>' + (x.job_title ? '<span class="muted small">' + esc(x.job_title) + '</span>' : '') + (x.phone ? '<span class="small ltr">' + esc(x.phone) + '</span>' : '') + go_('فتح') + '</a>');
  return h ? '<div class="sres">' + (r.items && r.items.length ? '<div class="dbl-hint">' + T('ضغطة على المادة تنقلك إلى قسمها مع إبراز صفّها، وضغطتان تفتحان بطاقتها مباشرة.') + '</div>' : '') + h + '</div>' : '<div class="empty-state">' + T('لا توجد نتائج') + '</div>';
}
function bindBigSearch(inputSel, outSel, o) {
  o = o || {}; const inp = $(inputSel), out = $(outSel);
  const run = debounce(async () => {
    const q = inp.value.trim();
    if (o.onType) o.onType(q);
    if (q.length < 2) { out.innerHTML = q ? '<div class="muted small search-hint">' + T('اكتب حرفين على الأقل') + '</div>' : (o.empty || ''); return; }
    out.innerHTML = loading();
    try { const r = await GET('/api/search' + qs({ q, full: 1 })); if (inp.value.trim() === q) out.innerHTML = searchResultsHTML(r, { limit: o.limit, q }); }
    catch (e) { out.innerHTML = '<div class="alert bad">' + esc(e.message) + '</div>'; }
  }, 280);
  inp.oninput = run;
  inp.onkeydown = e => { if (e.key !== 'Enter') return; const v = inp.value.trim(), a = $('.sres a:not(.sr-card)', out); if (a && v.length >= 2) location.hash = a.getAttribute('href'); else if (v) go('#/search?q=' + encodeURIComponent(v)); };
  if (inp.value.trim()) run();
  return run;
}

/* روابط «إضافة…» في القائمة: تفتح نموذج الإضافة مرة واحدة ثم تُزال من العنوان */
function consumeAdd(q) {
  if (!q || String(q.add) !== '1') return false;
  const h = location.hash.replace(/([?&])add=1(&|$)/, (m, a, b) => b ? a : '').replace(/[?&]$/, '');
  try { history.replaceState(null, '', h || '#/'); } catch (e) { }
  return true;
}

/* ------------------------------------------------ التذكيرات: قطع رصيدها متدنٍّ وإصلاحات لم تعد (تُعرض في لوحة التحكم ويقرؤها «عيد») */
function daysSince(d) { return Math.max(0, Math.floor((Date.now() - new Date(String(d || '').slice(0, 10) + 'T00:00:00')) / 86400000)) || 0; }
function daysPhrase(n) {
  if (App.lang === 'en') return n === 1 ? '1 day' : n + ' days';
  if (n <= 0) return 'اليوم'; if (n === 1) return 'يوم واحد'; if (n === 2) return 'يومين';
  if (n <= 10) return n + ' أيام'; if (n < 100) return n + ' يوماً'; return n + ' يوم';
}
function partReminders(rows) {
  const order = typeof SECTION_T === 'object' ? Object.keys(SECTION_T) : [];
  return (rows || []).map((r, i) => {
    const nm = itemName(r) || r.part_no, out = r.qty <= 0;
    return { i, sec: r.section || '', pn: r.part_no, href: '#/items/' + r.id, tone: out ? 'bad' : 'warn',
      text: out ? T('نفد رصيد {0}', nm) : T('رصيد {0} متدنٍّ', nm),
      sub: [r.brand, r.location ? T('الموقع') + ' ' + r.location : ''].filter(Boolean).join(' · '),
      badge: qty(r.qty) + ' / ' + qty(r.min_qty) + ' ' + TD(r.unit),
      say: out ? T('نفد رصيد {0}، والحد الأدنى {1}.', nm, qty(r.min_qty)) : T('رصيد {0} {1}، والحد الأدنى {2}.', nm, qty(r.qty), qty(r.min_qty)) };
  }).sort((a, b) => ((order.indexOf(a.sec) + 1) || 99) - ((order.indexOf(b.sec) + 1) || 99) || a.i - b.i);
}
function repairReminders(rows) {
  const today = todayStr();
  return (rows || []).map(r => {
    const n = daysSince(r.date), nm = r.kind === 'tire' ? [T('إطار'), r.size, r.brand].filter(Boolean).join(' ') : (r.description || r.part_no || r.unit_no);
    const v = r.vendor_name || T('الورشة'), late = !!(r.expected_date && r.expected_date < today);
    const text = n === 0 ? T('{0} أُرسلت للإصلاح اليوم لدى {1}', nm, v) : T('{0} في الإصلاح لدى {1} منذ {2} ولم تعد', nm, v, daysPhrase(n));
    return { days: n, pn: r.serial_no || r.part_no || r.unit_no, href: '#/units/' + r.unit_id, text, say: text + '.', badge: daysPhrase(n),
      tone: late || n > 30 ? 'bad' : n > 7 ? 'warn' : '', sub: late ? T('تجاوزت موعد العودة المتوقع {0}', r.expected_date) : r.expected_date ? T('العودة المتوقعة {0}', r.expected_date) : (r.ref_no || '') };
  }).sort((a, b) => b.days - a.days);
}
function pmReminders(due, pend) {
  const a = (due || []).map(r => { const late = r.left_hours < 0, h = numf(Math.abs(r.left_hours));
    const text = late ? T('{0}: صيانة {1} ساعة متأخرة {2} ساعة', r.code, numf(r.next_level), h) : T('{0}: صيانة {1} ساعة مستحقة بعد {2} ساعة', r.code, numf(r.next_level), h);
    return { days: late ? 1000 + Math.abs(r.left_hours) : 0, pn: r.code, href: '#/pm/service?m=' + r.machine_id + '&level=' + r.next_level, text, say: text + '.', badge: late ? T('متأخرة') : T('مستحقة'), tone: late ? 'bad' : 'warn', sub: T('العداد {0} — موعدها عند {1}', numf(r.hour_meter), numf(r.due_at)) }; });
  const b = (pend || []).map(r => { const text = T('عينة زيت {0} للآلية {1} بانتظار نتيجة المختبر منذ {2}', T(r.compartment_label), r.code, daysPhrase(r.waiting_days));
    return { days: r.waiting_days, pn: r.lab_no || r.code, href: '#/pm/sos/' + r.id, text, say: text + '.', badge: daysPhrase(r.waiting_days), tone: r.late ? 'bad' : '', sub: T('أُخذت في {0}', r.date) }; });
  return a.sort((x, y) => y.days - x.days).concat(b.sort((x, y) => y.days - x.days));
}
function pmSpeech(list, max) {
  const p = list.slice(0, max);
  return p.length ? T('تذكير بالصيانة الوقائية.') + ' ' + p.map(x => x.say).join(' ') + (list.length > p.length ? ' ' + T('وهناك {0} أخرى في لوحة الاستحقاق.', list.length - p.length) : '') : '';
}
function remindersHTML(list, o) {
  o = o || {};
  if (!list.length) return '<div class="empty-state">' + esc(o.empty || T('لا توجد تذكيرات')) + '</div>';
  let h = '<div class="rem-list">', last = null;
  list.forEach(x => {
    if (o.group && x.sec !== last) { last = x.sec; h += '<div class="rem-grp">' + esc(T((typeof SECTION_T === 'object' && SECTION_T[x.sec]) || 'أخرى')) + '</div>'; }
    h += '<a class="rem ' + (x.tone || '') + '" href="' + x.href + '"><span class="dot"></span><span class="tx"><b>' + esc(x.text) + '</b><small><span class="ltr">' + esc(x.pn || '') + '</span>' + (x.sub ? ' · ' + esc(x.sub) : '') + '</small></span><span class="bg">' + esc(x.badge) + '</span></a>';
  });
  return h + '</div>';
}
function remindersSpeech(parts, reps, maxP, maxR) {
  const p = parts.slice(0, maxP), r = reps.filter(x => x.days >= 1).slice(0, maxR);
  let s = '';
  if (p.length) s += T('تذكير بالقطع العاجلة.') + ' ' + p.map(x => x.say).join(' ') + (parts.length > p.length ? ' ' + T('وهناك {0} أخرى في لوحة التحكم.', parts.length - p.length) : '');
  if (r.length) s += ' ' + T('تذكير بالإصلاحات.') + ' ' + r.map(x => x.say).join(' ');
  return s.trim();
}

/* ------------------------------------------------ صور الفاتورة: مسح ضوئي، تصوير بالكاميرا، أو ملف — تظهر مصغّرة وتُفتح بالضغط */
/* بعد حفظ فاتورة مع سند: نافذة صورة الفاتورة مباشرة — مسح من الماسح أو تصوير أو ملف */
async function invoiceImageModal(invId, after) {
  try {
    const inv = await GET('/api/invoices/' + invId);
    const m = modal({ title: T('صورة الفاتورة {0}', inv.invoice_no), body: '<p class="muted">' + T('احفظ صورة الفاتورة الآن مع السند: امسحها بالماسح، أو صوّرها، أو أرفق ملفها. يمكنك التخطي وإضافتها لاحقاً من صفحة الفاتورة.') + '</p><div id="iim-box"></div>',
      size: 'lg', actions: [{ label: T('تم'), cls: 'primary', onClick: close => { close(); if (after) after(); } }, { label: T('تخطي'), onClick: close => { close(); if (after) after(); } }] });
    await invoiceDocsBox($('#iim-box', m.el), inv.invoice || inv, true);
  } catch (e) { if (after) after(); }
}
async function invoiceDocsBox(el, inv, canEdit) {
  const isImg = a => /\.(jpe?g|png|webp|gif)$/i.test(a.filename || '') || /^image\//.test(a.mime || '');
  const view = a => modal({ title: a.filename, size: 'xwide', body: '<div style="text-align:center"><img src="/api/attachments/' + a.id + '/file" style="max-width:100%;height:auto;border:1px solid var(--line)"></div>',
    actions: [{ label: icon('ext', 15) + T('فتح في نافذة جديدة'), onClick: close => { window.open('/api/attachments/' + a.id + '/file', '_blank'); close(); } }, { label: T('إغلاق') }] });
  const base = () => 'فاتورة ' + inv.invoice_no + ' — ' + inv.supplier + ' — ' + inv.date;
  const draw = async () => {
    const list = await GET('/api/attachments' + qs({ entity: 'invoice', entity_id: inv.id }));
    el.innerHTML = (list.length ? '<div class="doc-grid">' + list.map(a => '<div class="doc-tile">' + (isImg(a) ? '<a href="/api/attachments/' + a.id + '/file" data-view="' + a.id + '"><img loading="lazy" src="/api/attachments/' + a.id + '/file" alt=""></a>'
      : '<a class="doc-file" href="/api/attachments/' + a.id + '/file" target="_blank">' + icon('doc', 30) + '<b>' + esc((a.filename.split('.').pop() || '').toUpperCase()) + '</b></a>') +
      '<div class="doc-cap"><span title="' + esc(a.filename) + '">' + esc(a.filename) + '</span>' + (canEdit ? '<button class="btn ghost sm" data-del="' + a.id + '" title="' + T('حذف') + '">' + icon('x', 13) + '</button>' : '') + '</div></div>').join('') + '</div>'
      : '<div class="empty-state">' + T('لا توجد صورة للفاتورة بعد. امسحها بالماسح الضوئي أو صوّرها أو أرفق ملفها.') + '</div>') +
      (canEdit ? '<div class="actions" style="margin-top:12px">' + (App.settings.scanner_ready ? btn(list.length ? T('مسح صفحة أخرى') : T('مسح ضوئي من الماسح'), 'scan', 'data-scan', 'primary') : '') +
        btn(T('تصوير بالكاميرا'), 'cam', 'data-cam', App.settings.scanner_ready ? '' : 'primary') + btn(T('إرفاق ملف'), 'up', 'data-up') + '</div>' : '');
    $$('[data-view]', el).forEach(x => x.onclick = e => { e.preventDefault(); view(list.find(a => String(a.id) === x.dataset.view)); });
    $$('[data-del]', el).forEach(b => b.onclick = async () => { if (!await confirmBox(T('حذف المرفق؟'), { danger: true })) return; try { await DEL('/api/attachments/' + b.dataset.del); draw(); } catch (er) { toastErr(er); } });
    const done = r => { toast(r && r.copy ? T('تم الحفظ، ونسخة منظّمة في: {0}', r.copy) : T('تم إرفاق الملف')); draw(); };
    const sc = $('[data-scan]', el); if (sc) sc.onclick = async () => {
      sc.disabled = true; sc.innerHTML = '<span class="spin"></span> ' + T('جارِ المسح… ضع الفاتورة على زجاج الماسح');
      try { done(await POST('/api/invoices/' + inv.id + '/scan', {})); } catch (er) { toastErr(er); draw(); }
    };
    const upload = async (f, name) => { const small = await shrinkImage(f); const ext = small ? '.jpg' : ('.' + (f.name.split('.').pop() || 'jpg').toLowerCase());
      return POST('/api/attachments', { entity: 'invoice', entity_id: inv.id, filename: (name || f.name.replace(/\.[^.]+$/, '')) + ext, data: small || await fileToB64(f) }); };
    const cam = $('[data-cam]', el); if (cam) cam.onclick = async () => { const f = await pickFile('image/*', 'environment'); if (!f) return; cam.disabled = true; try { done(await upload(f, base() + ' — ' + T('صورة {0}', list.length + 1))); } catch (er) { toastErr(er); cam.disabled = false; } };
    const up = $('[data-up]', el); if (up) up.onclick = async () => { const f = await pickFile('.pdf,.jpg,.jpeg,.png,.webp,.xlsx,.xls,.docx,.doc'); if (!f) return; up.disabled = true;
      try { done(/^image\//.test(f.type) ? await upload(f) : await POST('/api/attachments', { entity: 'invoice', entity_id: inv.id, filename: f.name, data: await fileToB64(f) })); } catch (er) { toastErr(er); up.disabled = false; } };
  };
  try { await draw(); } catch (e) { el.innerHTML = ''; }
}
