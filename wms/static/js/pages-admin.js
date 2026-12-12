/* صلاحيات مخفية من الواجهة: متابعة السداد تتم في إدارة الشركة */
const HIDDEN_PERMS = ['payments'];
/* المساعد الذكي، البيانات الأساسية، المستخدمون والصلاحيات، الإعدادات والنسخ الاحتياطي، حول النظام */
'use strict';

/* ================================================ المساعد الذكي */
function mdLite(s) {
  s = esc(s || '');
  s = s.replace(/^\|(.+)\|\s*$/gm, (m) => m);
  const lines = s.split('\n'); let out = '', inList = false, tbl = [];
  const flushTbl = () => { if (!tbl.length) return; const rows = tbl.filter(r => !/^\|?\s*:?-{2,}/.test(r)); out += '<table>' + rows.map((r, i) => '<tr>' + r.replace(/^\||\|$/g, '').split('|').map(c => (i === 0 ? '<th>' : '<td>') + c.trim() + (i === 0 ? '</th>' : '</td>')).join('') + '</tr>').join('') + '</table>'; tbl = []; };
  lines.forEach(l => {
    if (/^\s*\|.*\|\s*$/.test(l)) { tbl.push(l.trim()); return; } flushTbl();
    const li = l.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/);
    if (li) { if (!inList) { out += '<ul>'; inList = true; } out += '<li>' + li[1] + '</li>'; return; }
    if (inList) { out += '</ul>'; inList = false; }
    out += l.trim() ? '<p>' + l + '</p>' : '';
  });
  flushTbl(); if (inList) out += '</ul>';
  return out.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>').replace(/(#\/[\w\-\/?=&]+)/g, '<a href="$1">$1</a>');
}
/* «عيد»: محرك محادثة واحد تستخدمه صفحة المساعد والنافذة العائمة، والمحادثة نفسها مشتركة بينهما */
function eidChat(root, o) {
  o = o || {};
  const on = !!App.settings.ai_enabled, idp = o.idp || 'ep', ex = o.examples || [];
  root.innerHTML = (on ? '' : '<div class="alert warn" style="margin:' + (o.compact ? '10px 10px 0' : '0 0 12px') + '">' + T('المساعد «عيد» غير مفعّل. يفعّله المبرمج من الإعدادات ← المساعد الذكي «عيد» (Claude عبر الإنترنت، أو نموذج محلي بدون إنترنت مثل Ollama).') + '</div>') +
    '<div class="eid-net hidden" data-net></div><div class="' + (o.compact ? '' : 'card ') + 'chat"><div class="msgs" id="' + idp + '-m"></div>' +
    (ex.length ? '<div class="chips" style="padding:0 12px 8px" id="' + idp + '-ex">' + ex.map(x => '<button class="chip">' + esc(T(x)) + '</button>').join('') + '</div>' : '') +
    '<div class="composer"><textarea id="' + idp + '-in" placeholder="' + T('اكتب سؤالك…') + '"' + (on ? '' : ' disabled') + '></textarea><button class="btn primary" id="' + idp + '-send"' + (on ? '' : ' disabled') + '>' + T('إرسال') + '</button></div></div>';
  const box = $('#' + idp + '-m', root), inp = $('#' + idp + '-in', root);
  const add = (cls, html) => { const d = document.createElement('div'); d.className = 'msg ' + cls; d.innerHTML = html; box.appendChild(d); box.scrollTop = box.scrollHeight; return d; };
  const draw = () => { box.innerHTML = ''; App.chat.forEach(m => add(m.role === 'user' ? 'user' : 'bot', m.role === 'user' ? esc(m.content) : mdLite(m.content))); if (!App.chat.length) add('bot', mdLite(T('مرحباً، أنا عيد، مساعد المستودع. كيف أساعدك؟'))); const exb = $('#' + idp + '-ex', root); if (exb) exb.classList.toggle('hidden', !!(o.compact && App.chat.length)); };
  const actionCard = a => {
    const d = document.createElement('div'); d.className = 'action-card';
    const pv = a.preview || {};
    d.innerHTML = '<h4>' + icon('doc', 16) + ' ' + esc(T(a.title)) + ' — ' + T('مسودة بانتظار تأكيدك') + '</h4>' + (pv.header || []).map(x => '<div class="small"><span class="muted">' + esc(T(x[0])) + ':</span> <b>' + esc(x[1]) + '</b></div>').join('') +
      (pv.rows && pv.rows.length ? '<div class="table-wrap" style="margin-top:8px"><table class="tbl"><thead><tr>' + pv.columns.map(c => '<th>' + esc(T(c)) + '</th>').join('') + '</tr></thead><tbody>' + pv.rows.map(r => '<tr>' + r.map((v, i) => '<td>' + (typeof v === 'number' && COSTS() && /تكلفة|سعر|الإجمالي/.test(pv.columns[i] || '') ? money(v) : esc(v)) + '</td>').join('') + '</tr>').join('') + '</tbody></table></div>' : '') +
      (pv.total != null && COSTS() ? '<div style="margin-top:6px"><b>' + T('الإجمالي') + ': ' + money(pv.total, true) + '</b></div>' : '') +
      '<div class="actions" style="margin-top:10px"><button class="btn primary" data-ok>' + icon('check', 16) + T('تأكيد وتنفيذ') + '</button><button class="btn" data-no>' + T('إلغاء') + '</button></div>';
    $('[data-ok]', d).onclick = async () => { $('[data-ok]', d).disabled = true; try { const r = await POST(a.endpoint, a.body); const link = a.open ? a.open + r.id : ''; $('.actions', d).innerHTML = '<span class="ok-ink">' + icon('check', 16) + ' ' + T('تم التنفيذ') + ' ' + (r.no ? '<a href="' + link + '">' + esc(r.no) + '</a>' : '') + '</span>'; App.chat.push({ role: 'assistant', content: T('تم تنفيذ {0} برقم {1}', T(a.title), r.no || r.id) }); } catch (e) { $('[data-ok]', d).disabled = false; toastErr(e); } };
    $('[data-no]', d).onclick = () => { $('.actions', d).innerHTML = '<span class="muted">' + T('أُلغيت المسودة') + '</span>'; };
    box.appendChild(d); box.scrollTop = box.scrollHeight;
  };
  const send = async (text) => {
    text = (text || inp.value).trim(); if (!text || Eid.busy) return;
    if (Eid.net && (Eid.net.online === false || Eid.net.local_up === false)) { const n = await eidNet(true); if (n && (n.online === false || n.local_up === false)) { add('err', esc(eidNetMsg(n))); return; } }
    inp.value = '';
    App.chat.push({ role: 'user', content: text }); add('user', esc(text));
    const exb = $('#' + idp + '-ex', root); if (exb && o.compact) exb.classList.add('hidden');
    const wait = add('bot', '<span class="spin"></span> ' + T('عيد يفكر…') + (App.settings.ai_local ? ' ' + T('(النموذج المحلي قد يحتاج دقيقة أو أكثر)') : '') + ' <span class="muted small ltr" data-el></span>');
    const t0 = Date.now(), tick = setInterval(() => { const el = $('[data-el]', wait), x = Math.round((Date.now() - t0) / 1000); if (el) el.textContent = Math.floor(x / 60) + ':' + String(x % 60).padStart(2, '0'); }, 1000);
    eidBusy(true);
    try { const r = await POST('/api/ai/chat', { messages: App.chat.slice(-20), lang: App.lang }); wait.innerHTML = mdLite(r.reply); App.chat.push({ role: 'assistant', content: r.reply }); (r.actions || []).forEach(actionCard); }
    catch (e) { wait.className = 'msg err'; wait.textContent = e.message; App.chat.pop(); eidNet(true); }
    finally { clearInterval(tick); eidBusy(false); }
  };
  draw(); eidNetDraw();
  $('#' + idp + '-send', root).onclick = () => send(); inp.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } };
  $$('#' + idp + '-ex .chip', root).forEach(c => c.onclick = () => on && send(c.textContent));
  return { draw, send, reset: () => { App.chat = []; draw(); }, focus: () => inp && !inp.disabled && inp.focus() };
}
route('/assistant', async () => {
  const ex = ['كم تكلفة الآلية 777D-01 هذا الشهر؟', 'ما الأصناف تحت حد الطلب؟', 'ما رصيد الفلتر 1R-0750 وبدائله؟', 'اصرف 2 فلتر 1R-0750 للآلية 777D-02 المستلم إبراهيم', 'قارن تكاليف الشاحنات هذه السنة', 'ما الفواتير المتأخرة؟'];
  main().innerHTML = pageHead(T('عيد — المساعد الذكي'), T('اسأل عن الأرصدة والتكاليف والتقارير، أو اطلب تجهيز سند صرف — لا يُنفّذ أي شيء إلا بعد تأكيدك'), btn(T('محادثة جديدة'), 'plus', 'id="as-new"')) + '<div id="as-root"></div>';
  const c = eidChat($('#as-root'), { idp: 'as', examples: ex }); eidNet();
  $('#as-new').onclick = () => c.reset();
}, ['assistant']);

/* أيقونة «عيد»: رافعة شوكية مرسومة خصيصاً للنظام */
function eidIcon(size) {
  return '<svg class="eid-ic" width="' + size + '" height="' + size + '" viewBox="0 0 48 48" aria-hidden="true">' +
    '<g class="fk-mast" fill="none" stroke="#d5dae0" stroke-width="2.2" stroke-linecap="round"><path d="M10.5 7v32"/><path d="M13.5 9v30"/></g>' +
    '<g class="fk-forks"><rect x="9" y="25" width="5.5" height="12" rx="1" fill="#d5dae0"/><rect x="1.5" y="35" width="12" height="2.6" rx="1" fill="#d5dae0"/></g>' +
    '<g fill="none" stroke="#d5dae0" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 25V11.5h15.5V24"/><path d="M15.5 11.5h19"/></g>' +
    '<path d="M15 24.5h14.5l2-3h8.5a3 3 0 0 1 3 3v10.5H15z" fill="#ffc21a"/>' +
    '<path d="M36.5 21.5h3.5a3 3 0 0 1 3 3V35h-6.5z" fill="#e3a600"/>' +
    '<rect x="23.5" y="18" width="5.5" height="6.5" rx="1.2" fill="#3a404a"/>' +
    '<path d="M19 20.5l3 3.5" stroke="#d5dae0" stroke-width="1.8" stroke-linecap="round"/>' +
    '<circle class="fk-eye" cx="17.6" cy="28.2" r="1.7" fill="#fff6d6"/>' +
    '<g stroke="#d5dae0" stroke-width="1.6"><circle cx="20" cy="37.5" r="5.2" fill="#121518"/><circle cx="36" cy="37.5" r="5.2" fill="#121518"/></g>' +
    '<circle cx="20" cy="37.5" r="1.8" fill="#ffc21a"/><circle cx="36" cy="37.5" r="1.8" fill="#ffc21a"/></svg>';
}
/* ================================================ «عيد» العائم: زر يُسحب لأي مكان + نافذة محادثة + ترحيب عند الدخول */
const Eid = { busy: false, chat: null, pos: null, drag: null };
function eidNetMsg(n) {
  if (n && n.online === false) return T('«عيد» يعمل عبر الإنترنت، والإنترنت غير متصل الآن على جهاز النظام. اتصل بالإنترنت ثم اضغط «إعادة الفحص».');
  if (n && n.local_up === false) return T('النموذج المحلي (Ollama) غير مشغّل على جهاز النظام. شغّل برنامج Ollama ثم اضغط «إعادة الفحص».');
  return '';
}
function eidNetDraw() {
  const n = Eid.net, msg = eidNetMsg(n), f = $('#eid-fab');
  if (f) { f.classList.toggle('offline', !!msg); f.title = msg || T('عيد — المساعد الذكي. اضغط لفتح المحادثة، واسحبه لتغيير مكانه'); }
  $$('[data-net]').forEach(el => { el.classList.toggle('hidden', !msg); el.innerHTML = msg ? icon('globe', 16) + '<span>' + esc(msg) + '</span><button class="btn sm" data-recheck>' + T('إعادة الفحص') + '</button>' : ''; const b = $('[data-recheck]', el); if (b) b.onclick = async () => { b.disabled = true; await eidNet(true); }; });
}
async function eidNet(fresh) {
  if (!App.user || !can('assistant') || !App.settings.ai_enabled) { Eid.net = null; eidNetDraw(); return null; }
  try { Eid.net = await GET('/api/ai/status' + (fresh ? '?fresh=1' : '')); } catch (e) { return Eid.net; }
  eidNetDraw(); return Eid.net;
}
setInterval(() => { if (document.visibilityState === 'visible' && $('#eid-fab')) eidNet(); }, 60000);
function eidBusy(b) { Eid.busy = b; ['#eid-fab', '#eid-panel'].forEach(x => { const el = $(x); if (el) el.classList.toggle('busy', b); }); }
function eidStore(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } }
function eidVoiceOn() { return eidStore('eid_voice') !== '0'; }
function eidPlaceFab(x, y) {
  const f = $('#eid-fab'); if (!f) return;
  const w = f.offsetWidth || 58, h = f.offsetHeight || 58, top = ($('#topbar') ? $('#topbar').offsetHeight : 60) + 8;
  x = Math.max(8, Math.min(window.innerWidth - w - 8, x)); y = Math.max(top, Math.min(window.innerHeight - h - 16, y));
  f.style.left = x + 'px'; f.style.top = y + 'px'; Eid.pos = { x, y };
  eidPlacePanel(); eidPlaceGreet();
}
function eidAnchor(el, gap) {
  const f = $('#eid-fab'); if (!el || el.classList.contains('hidden')) return;
  const fr = f && !f.classList.contains('hidden') ? f.getBoundingClientRect() : { left: 20, right: 78, top: window.innerHeight - 90, bottom: window.innerHeight - 32 };
  const W = window.innerWidth, H = window.innerHeight, w = el.offsetWidth, h = el.offsetHeight;
  let x = fr.left + (fr.right - fr.left) / 2 < W / 2 ? fr.left : fr.right - w;
  let y = fr.top > H / 2 ? fr.top - h - gap : fr.bottom + gap;
  if (W <= 960) x = (W - w) / 2;
  x = Math.max(8, Math.min(W - w - 8, x)); y = Math.max(8, Math.min(H - h - 8, y));
  el.style.left = x + 'px'; el.style.top = y + 'px';
}
function eidPlacePanel() { eidAnchor($('#eid-panel'), 12); }
function eidPlaceGreet() { eidAnchor($('#eid-greet'), 14); }
function eidOpen(open) {
  const p = $('#eid-panel'); if (!p) return;
  const show = open === undefined ? p.classList.contains('hidden') : open;
  p.classList.toggle('hidden', !show);
  if (show) { const g = $('#eid-greet'); if (g) g.remove(); eidNet(); Eid.chat = eidChat($('.ep-body', p), { compact: true, idp: 'ep', examples: ['ما الأصناف تحت حد الطلب؟', 'ما القطع الموجودة في الإصلاح الآن؟', 'ما أعلى الآليات كلفة هذا الشهر؟'] }); eidPlacePanel(); Eid.chat.focus(); }
}
function eidSync() {
  const f = $('#eid-fab'); if (!f) return;
  const onPage = /^#\/assistant/.test(location.hash);
  f.classList.toggle('hidden', onPage); if (onPage) eidOpen(false);
}
function mountEid() {
  ['#eid-fab', '#eid-panel'].forEach(sel => { const x = $(sel); if (x) x.remove(); });
  if (!App.user || !can('assistant')) return;
  const f = document.createElement('button'); f.id = 'eid-fab'; f.type = 'button';
  f.title = T('عيد — المساعد الذكي. اضغط لفتح المحادثة، واسحبه لتغيير مكانه'); f.setAttribute('aria-label', T('فتح المساعد عيد'));
  f.innerHTML = eidIcon(46) + '<span class="nm">' + T('عيد') + '</span>';
  const p = document.createElement('div'); p.id = 'eid-panel'; p.className = 'hidden'; p.setAttribute('role', 'dialog'); p.setAttribute('aria-label', T('عيد — المساعد الذكي'));
  p.innerHTML = '<div class="ep-h"><span class="t">' + eidIcon(26) + T('عيد') + ' <small>' + T('مساعد المستودع') + '</small></span>' +
    '<button class="btn ghost sm" data-voice></button><button class="btn ghost sm" data-new title="' + T('محادثة جديدة') + '">' + icon('plus', 16) + '</button>' +
    '<a class="btn ghost sm" href="#/assistant" title="' + T('فتح بملء الصفحة') + '">' + icon('ext', 16) + '</a><button class="btn ghost sm" data-close title="' + T('إغلاق') + '">' + icon('x', 16) + '</button></div>' +
    '<div class="ep-stripe"></div><div class="ep-body" style="flex:1;display:flex;flex-direction:column;min-height:0"></div>';
  document.body.appendChild(p); document.body.appendChild(f);
  const voiceBtn = $('[data-voice]', p);
  const drawVoice = () => { const on = eidVoiceOn(); voiceBtn.innerHTML = icon(on ? 'vol' : 'mute', 16); voiceBtn.title = on ? T('صوت عيد مُفعّل — اضغط للكتم') : T('صوت عيد مكتوم — اضغط للتفعيل'); voiceBtn.classList.toggle('on', on); };
  drawVoice();
  voiceBtn.onclick = () => { eidStore('eid_voice', eidVoiceOn() ? '0' : '1'); drawVoice(); if (eidVoiceOn()) eidSpeak(App.lang === 'en' ? 'Voice is on.' : 'تم تفعيل الصوت.', true); else if (window.speechSynthesis) speechSynthesis.cancel(); };
  $('[data-new]', p).onclick = () => Eid.chat && Eid.chat.reset();
  $('[data-close]', p).onclick = () => eidOpen(false);
  $('a[href="#/assistant"]', p).onclick = () => eidOpen(false);
  let saved = null; try { saved = JSON.parse(eidStore('eid_pos') || 'null'); } catch (e) { }
  const startDrag = (e, el) => { if (e.button) return; Eid.drag = { sx: e.clientX, sy: e.clientY, ox: Eid.pos.x, oy: Eid.pos.y, moved: false }; try { el.setPointerCapture(e.pointerId); } catch (er) { } };
  const moveDrag = e => { const d = Eid.drag; if (!d) return; const dx = e.clientX - d.sx, dy = e.clientY - d.sy; if (!d.moved && Math.hypot(dx, dy) < 6) return; d.moved = true; eidPlaceFab(d.ox + dx, d.oy + dy); };
  const endDrag = () => { const d = Eid.drag; Eid.drag = null; if (d && d.moved) { f._moved = true; eidStore('eid_pos', JSON.stringify(Eid.pos)); } return d && d.moved; };
  f.addEventListener('pointerdown', e => startDrag(e, f)); f.addEventListener('pointermove', moveDrag); f.addEventListener('pointerup', endDrag); f.addEventListener('pointercancel', endDrag);
  f.addEventListener('click', () => { if (f._moved) { f._moved = false; return; } eidOpen(); });
  const head = $('.ep-h', p);
  head.addEventListener('pointerdown', e => { if (e.target.closest('button,a')) return; startDrag(e, head); });
  head.addEventListener('pointermove', moveDrag); head.addEventListener('pointerup', endDrag); head.addEventListener('pointercancel', endDrag);
  Eid.pos = saved && typeof saved.x === 'number' ? saved : { x: App.lang === 'en' ? window.innerWidth - 90 : 22, y: window.innerHeight - 96 };
  eidPlaceFab(Eid.pos.x, Eid.pos.y);
  eidSync(); setTimeout(() => eidNet(), 1500);
}
window.addEventListener('resize', () => { if ($('#eid-fab') && Eid.pos) eidPlaceFab(Eid.pos.x, Eid.pos.y); });
window.addEventListener('hashchange', () => { eidSync(); const g = $('#eid-greet'); if (g && Date.now() - (g._t || 0) > 5000) g.remove(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && $('#eid-panel') && !$('#eid-panel').classList.contains('hidden') && !$('.overlay')) eidOpen(false); });

/* الصوت: يختار صوتاً عربياً مثبتاً على الجهاز (يُفضّل الأردني ثم السعودي، وصوت رجل لأن «عيد» اسم رجل) */
function eidPickVoice(lang) {
  const vs = (window.speechSynthesis ? speechSynthesis.getVoices() : []).filter(v => (v.lang || '').toLowerCase().replace('_', '-').startsWith(lang));
  if (!vs.length) return null;
  const pref = lang === 'ar' ? ['ar-jo', 'ar-sa', 'ar-ae', 'ar-kw', 'ar-eg'] : ['en-us', 'en-gb'];
  const male = /taim|hamed|naayf|shakir|fahed|hamdan|rami|omar|moaz|jamal|saleh|bassel|laith|abdullah|majed|zayd|guy|david|mark|ryan|christopher|andrew|brian|eric|roger|george|james|male/i;
  const score = v => { const l = (v.lang || '').toLowerCase().replace('_', '-'); const i = pref.indexOf(l); let s = i >= 0 ? 10 - i : 0; if (male.test(v.name)) s += 6; if (/natural|online|neural/i.test(v.name)) s += navigator.onLine ? 4 : -30; if (v.localService) s += 1; return s; };
  return vs.slice().sort((a, b) => score(b) - score(a))[0];
}
function eidSpeak(text, force) {
  if (!window.speechSynthesis || !window.SpeechSynthesisUtterance || (!force && !eidVoiceOn())) return;
  const lang = App.lang === 'en' ? 'en' : 'ar';
  const go = () => {
    const v = eidPickVoice(lang);
    if (!v) { if (force && lang === 'ar') toast(T('لا يوجد صوت عربي مثبت على هذا الجهاز. ثبّته من إعدادات Windows ← الوقت واللغة ← الكلام، ثم أعد فتح البرنامج.'), 'err'); if (lang === 'ar') return; }
    const u = new SpeechSynthesisUtterance(text); if (v) { u.voice = v; u.lang = v.lang; } else u.lang = 'en-US';
    u.rate = 1; u.pitch = 1;
    try { speechSynthesis.cancel(); speechSynthesis.speak(u); } catch (e) { }
  };
  if (speechSynthesis.getVoices().length) go();
  else { let done = false; const f = () => { if (done) return; done = true; go(); }; try { speechSynthesis.addEventListener('voiceschanged', f, { once: true }); } catch (e) { } setTimeout(f, 1200); }
}
function eidFirstName(n) {
  const parts = String(n || '').trim().split(/\s+/).filter(Boolean);
  const title = /^(م|د|أ|eng|mr|mrs|ms|dr|المهندس|المهندسة|الدكتور|الدكتورة|الأستاذ|الأستاذة|السيد|السيدة)$/i;
  const p = parts.filter(x => !title.test(x.replace(/\.$/, '')) && !/^\S\.$/.test(x));
  return p[0] || parts[0] || '';
}
/* الترحيب بعد تسجيل الدخول: كتابةً في بطاقة بجانب «عيد»، وصوتاً إذا وُجد صوت مناسب على الجهاز */
async function eidGreet() {
  const u = App.user; if (!u) return;
  const name = eidFirstName(u.full_name), hr = new Date().getHours();
  const g = hr < 12 ? T('صباح الخير') : T('مساء الخير');
  const line1 = T('{0} يا {1}', g, name);
  const ai = can('assistant') && App.settings.ai_enabled;
  const line2 = ai ? T('أنا عيد، مساعدك في المستودع. اضغط عليّ في أي وقت لتسألني عن مادة أو آلية أو كلفة.') : T('أنا عيد، مساعدك في المستودع. أهلاً بك في نظام إدارة المستودع.');
  let dd = {}; try { if (can('dashboard')) dd = await GET('/api/dashboard'); } catch (e) { }
  const k = dd.kpis || {};
  const stats = [];
  if (k.low_stock !== undefined) stats.push(['#/items?low=1', T('تحت حد الطلب'), k.low_stock, k.low_stock > 0]);
  if (k.repairs_open !== undefined && can('units_view', 'units_manage')) stats.push(['#/repairs', T('في الإصلاح'), k.repairs_open, false]);
  if (k.pending_invoices !== undefined) stats.push(['#/pending-invoices', T('بانتظار الفاتورة'), k.pending_invoices, false]);
  if (k.pending_prs && can('pr_approve')) stats.push(['#/prs', T('طلبات بانتظار اعتمادك'), k.pending_prs, true]);
  const old = $('#eid-greet'); if (old) old.remove();
  const el = document.createElement('div'); el.id = 'eid-greet'; el.setAttribute('role', 'status');
  el.innerHTML = '<button class="btn ghost sm gx" title="' + T('إغلاق') + '">' + icon('x', 14) + '</button><div class="g1">' + esc(line1) + '</div><div class="g2">' + esc(line2) + '</div>' +
    (stats.length ? '<div class="gs">' + stats.map(x => '<a href="' + x[0] + '" class="' + (x[3] ? 'bad' : '') + '">' + esc(x[1]) + ': <b>' + numf(x[2]) + '</b></a>').join('') + '</div>' : '');
  el._t = Date.now(); document.body.appendChild(el); eidPlaceGreet();
  const fab = $('#eid-fab'); if (fab) { fab.classList.add('hello'); setTimeout(() => fab.classList.remove('hello'), 2600); }
  const close = () => { el.remove(); };
  $('.gx', el).onclick = close; $$('.gs a', el).forEach(a => a.addEventListener('click', close));
  el.addEventListener('click', e => { if (!e.target.closest('a,button') && $('#eid-fab')) { close(); eidOpen(true); } });
  setTimeout(close, 15000);
  let say = line1 + '. ' + (App.lang === 'en' ? 'Welcome to the warehouse system.' : 'أهلاً بك في نظام إدارة المستودع.');
  const rem = (remindersSpeech(partReminders(dd.low_stock || []), repairReminders(dd.in_repair || []), 3, 2) + ' ' + (dd.pm_due ? pmSpeech(pmReminders(dd.pm_due, dd.pm_pending), 2) : '')).trim();
  if (rem) say += ' ' + rem;
  eidSpeak(say);
}

/* ================================================ الموظفون والموردون والفئات */
const SUP_KIND = { supplier: ['مورد مواد وقطع', 'info'], repair: ['جهة إصلاح / ورشة', 'warn'], both: ['مورد وجهة إصلاح', 'brand'] };
route('/master', async (q) => {
  const tab = ['employees', 'suppliers', 'categories'].includes(q.tab) ? q.tab : 'employees';
  const titles = { employees: 'الموظفون والفنيون', suppliers: q.kind === 'repair' ? 'جهات الإصلاح (الورش)' : q.kind === 'supplier' ? 'الموردون (مواد وقطع)' : 'الموردون وجهات الإصلاح', categories: 'الفئات والأقسام' };
  main().innerHTML = pageHead(T(titles[tab]), T('البيانات الأساسية المستخدمة في السندات والإصلاحات'), '') +
    '<div class="tabs" id="ms-t">' + [['employees', 'الموظفون والفنيون (المستلمون)'], ['suppliers', 'الموردون وجهات الإصلاح'], ['categories', 'الفئات والأقسام']].map(t => '<button data-t="' + t[0] + '" class="' + (t[0] === tab ? 'on' : '') + '">' + T(t[1]) + '</button>').join('') + '</div><div id="ms-b"></div>';
  $$('#ms-t button').forEach(b => b.onclick = () => go('#/master?tab=' + b.dataset.t));
  const el = $('#ms-b'); el.innerHTML = loading();
  const adding = consumeAdd(q);
  if (tab === 'categories') {
    const rows = await GET('/api/categories');
    el.innerHTML = card('', (can('items_manage') ? '<div style="margin-bottom:10px">' + btn(T('فئة جديدة'), 'plus', 'id="ms-add"', 'primary') + '</div>' : '') + '<div id="ms-tb"></div>');
    renderTable($('#ms-tb'), [{ key: 'name', label: T('الفئة') }, { key: 'name_en', label: T('الاسم بالإنجليزي') }, { label: T('القسم'), get: r => T(SECTION_T[r.section] || r.section) }, { key: 'items', label: T('الأصناف'), type: 'num' }], rows, { onRow: r => can('items_manage') && catForm(r) });
    if ($('#ms-add')) $('#ms-add').onclick = () => catForm(null);
    if (adding && can('items_manage')) catForm(null);
    return;
  }
  const kind = tab === 'suppliers' && ['supplier', 'repair'].includes(q.kind) ? q.kind : '';
  const rows = await GET('/api/' + tab + qs({ active: '', kind }));
  const status = { label: T('الحالة'), html: r => r.active ? badge(T('فعال'), 'ok') : badge(T('موقوف')), xget: r => r.active ? T('فعال') : T('موقوف') };
  const cols = tab === 'employees' ? [{ key: 'name', label: T('الاسم') }, { key: 'job_title', label: T('المسمى') }, { key: 'department', label: T('القسم') }, { key: 'phone', label: T('الهاتف') }, status]
    : [{ key: 'name', label: T('الاسم') }, { label: T('النوع'), html: r => { const k = SUP_KIND[r.kind] || SUP_KIND.supplier; return badge(T(k[0]), k[1]); }, xget: r => T((SUP_KIND[r.kind] || SUP_KIND.supplier)[0]) },
      { key: 'contact', label: T('جهة الاتصال') }, { key: 'phone', label: T('الهاتف') }, { key: 'email', label: T('البريد') }, { key: 'address', label: T('العنوان') }, { key: 'notes', label: T('ملاحظات') }, status];
  const addBtns = !can('master_data') ? '' : tab === 'employees' ? btn(T('موظف جديد'), 'plus', 'id="ms-add" data-add=""', 'primary')
    : btn(T('إضافة مورد'), 'plus', 'id="ms-add" data-add="supplier"', kind === 'repair' ? '' : 'primary') + btn(T('إضافة جهة إصلاح'), 'wrench', 'data-add="repair"', kind === 'repair' ? 'primary' : '');
  const chips = tab === 'suppliers' ? '<div class="chips">' + [['', 'الكل'], ['supplier', 'الموردون (مواد وقطع)'], ['repair', 'جهات الإصلاح (الورش)']].map(c => '<button class="chip' + (c[0] === kind ? ' on' : '') + '" data-k="' + c[0] + '">' + T(c[1]) + '</button>').join('') + '</div>' : '';
  el.innerHTML = card('', '<div class="filters" style="align-items:center"><div class="fld grow"><input type="search" id="ms-q" value="' + esc(q.q || '') + '" placeholder="' + T('ابحث بالاسم أو الهاتف أو جهة الاتصال') + '"></div>' + chips + '<div class="actions" style="margin-inline-start:auto">' + addBtns + btn('Excel', 'dl', 'id="ms-x"', 'sm') + '</div></div><div id="ms-tb"></div>', '', false);
  const norm_ = x => String(x || '').toLowerCase();
  let shown = rows;
  const draw = () => {
    const t = norm_($('#ms-q').value.trim());
    shown = rows.filter(r => !t || [r.name, r.phone, r.contact, r.email, r.job_title, r.department, r.address, r.notes].some(v => norm_(v).includes(t)));
    renderTable($('#ms-tb'), cols, shown, { onRow: r => can('master_data') && simpleForm(tab, r), rowClass: r => (q.q && norm_(r.name) === norm_(q.q) ? 'hl' : '') + (r.active ? '' : ' cancelled'), empty: T('لا توجد سجلات') });
  };
  $('#ms-q').oninput = debounce(draw, 120); draw();
  $$('#ms-b .chips .chip').forEach(c => c.onclick = () => go('#/master' + qs({ tab: 'suppliers', kind: c.dataset.k })));
  $$('#ms-b [data-add]').forEach(b => b.onclick = () => simpleForm(tab, null, b.dataset.add));
  $('#ms-x').onclick = () => exportRows(T(titles[tab]), todayStr(), cols, shown);
  if (adding && can('master_data')) simpleForm(tab, null, kind || 'supplier');
}, ['master_data']);
async function simpleForm(t, r, kind) {
  const k = (r && r.kind) || kind || 'supplier';
  const f = t === 'employees' ? [{ key: 'name', label: T('الاسم'), required: true }, { key: 'job_title', label: T('المسمى'), list: ['فني ميكانيك', 'فني كهرباء', 'فني هيدروليك', 'فني إطارات', 'مشرف صيانة', 'مشغل', 'سائق'] }, { key: 'department', label: T('القسم') }, { key: 'phone', label: T('الهاتف'), ltr: true }]
    : [{ key: 'name', label: k === 'repair' ? T('اسم جهة الإصلاح / الورشة') : T('اسم المورد'), required: true, span: 'all' },
      { key: 'kind', label: T('النوع'), type: 'select', options: Object.keys(SUP_KIND).map(x => ({ v: x, l: T(SUP_KIND[x][0]) })) },
      { key: 'contact', label: T('جهة الاتصال') }, { key: 'phone', label: T('الهاتف'), ltr: true }, { key: 'email', label: T('البريد'), ltr: true }, { key: 'address', label: T('العنوان'), span: 'all' }, { key: 'notes', label: k === 'repair' ? T('ملاحظات (التخصص: محركات، هيدروليك، إطارات…)') : T('ملاحظات'), span: 'all' }];
  if (r) f.push({ key: 'active', label: T('فعال'), type: 'checkbox', def: 1 });
  const title = t === 'employees' ? (r ? T('تعديل موظف') : T('موظف جديد')) : r ? T('تعديل: {0}', r.name) : k === 'repair' ? T('إضافة جهة إصلاح') : T('إضافة مورد');
  const res = await formModal({ title, fields: f, values: r || { kind: k }, onSubmit: d => r ? PUT('/api/' + t + '/' + r.id, d) : POST('/api/' + t, d) });
  if (res) { toast(T('تم الحفظ')); navigate(); }
}
async function catForm(c) {
  const res = await formModal({ title: c ? T('تعديل فئة') : T('فئة جديدة'), fields: [{ key: 'name', label: T('اسم الفئة'), required: true }, { key: 'name_en', label: T('الاسم بالإنجليزي'), ltr: true }, { key: 'section', label: T('القسم في المستودع'), type: 'select', options: Object.keys(SECTION_T).map(k => ({ v: k, l: T(SECTION_T[k]) })) }], values: c || { section: 'parts' }, onSubmit: d => c ? PUT('/api/categories/' + c.id, d) : POST('/api/categories', d) });
  if (res) { App.meta = await GET('/api/meta'); navigate(); }
}

/* ================================================ المستخدمون والصلاحيات */
route('/users', async () => {
  const users = await GET('/api/users');
  const manage = isDev() || App.settings.admins_manage_users;
  main().innerHTML = pageHead(T('المستخدمون والصلاحيات'), T('أنشئ مستخدماً لكل شخص وحدد ما يستطيع فعله بالضبط'), manage ? btn(T('مستخدم جديد'), 'plus', 'id="us-add"', 'primary') : '') +
    (manage ? '' : '<div class="alert warn">' + T('إدارة المستخدمين متاحة للمبرمج فقط حسب إعدادات النظام.') + '</div>') + '<div class="card"><div class="bd flush" id="us-t"></div></div>';
  renderTable($('#us-t'), [{ key: 'full_name', label: T('الاسم') }, { key: 'username', label: T('اسم المستخدم'), cls: 'pn' }, { label: T('النوع'), html: u => u.is_developer ? badge(T(u.role_label), 'brand') + ' ' + icon('lock', 14) : badge(T(u.role_label), u.role === 'admin' ? 'info' : '') },
    { label: T('عدد الصلاحيات'), get: u => u.is_admin ? T('كل الصلاحيات') : u.perms.length }, { label: T('الحالة'), html: u => u.active ? badge(T('فعال'), 'ok') : badge(T('موقوف'), 'bad') }, { key: 'created_at', label: T('تاريخ الإنشاء') }], users,
    { onRow: u => { if (u.is_developer && !isDev()) return toast(T('حساب المبرمج محمي'), 'err'); if (manage || u.id === App.user.id) userForm(u); } });
  if ($('#us-add')) $('#us-add').onclick = () => userForm(null);
}, 'admin');
function userForm(u) {
  const meta = App.meta, edit = !!u, devAcc = u && u.is_developer;
  const roleOpts = meta.templates.map(t => ({ v: t.key, l: T(t.label) })).concat([{ v: 'custom', l: T('صلاحيات مخصصة') }]);
  let perms = new Set(u ? u.perms : (meta.templates.find(t => t.key === 'storekeeper') || { perms: [] }).perms);
  const body = document.createElement('div');
  body.innerHTML = formHTML([{ key: 'full_name', label: T('الاسم الكامل'), required: true }, { key: 'username', label: T('اسم المستخدم'), required: !edit, disabled: edit, ltr: true },
    { key: 'password', label: edit ? T('كلمة مرور جديدة (اتركها فارغة لعدم التغيير)') : T('كلمة المرور'), type: 'password', required: !edit },
    devAcc ? { key: 'x', type: 'html', html: '<div class="alert info">' + T('حساب المبرمج — مخطط النظام: كل الصلاحيات، ومحمي من التعديل من أي شخص آخر.') + '</div>', span: 'all' } : { key: 'role', label: T('نوع المستخدم (قالب صلاحيات)'), type: 'select', options: roleOpts },
    devAcc ? null : { key: 'active', label: T('الحساب فعال'), type: 'checkbox', def: 1 }].filter(Boolean), u || { role: 'storekeeper', active: 1 }) +
    (devAcc ? '' : '<h3 style="margin:14px 0 8px">' + T('الصلاحيات') + '</h3><div class="hint" style="margin-bottom:8px">' + T('مدير النظام يملك كل الصلاحيات تلقائياً. اختر قالباً ثم عدّل عليه بالإشارة على ما تريد.') + '</div><div id="perm-box"></div>') + '<div class="form-err" id="uf-err"></div>';
  const drawPerms = () => {
    const box = $('#perm-box', body); if (!box) return; const role = $('[name=role]', body).value; const admin = role === 'admin';
    box.innerHTML = meta.perm_groups.map((g, gi) => '<div class="perm-group"><div class="gh"><span>' + esc(T(g.group)) + '</span>' + (admin ? '' : '<label class="check small"><input type="checkbox" data-g="' + gi + '"' + (g.perms.every(p => perms.has(p.key)) ? ' checked' : '') + '> ' + T('الكل') + '</label>') + '</div><div class="items">' +
      g.perms.filter(p => !HIDDEN_PERMS.includes(p.key)).map(p => '<label class="check"><input type="checkbox" data-p="' + p.key + '"' + (admin || perms.has(p.key) ? ' checked' : '') + (admin ? ' disabled' : '') + '> ' + esc(T(p.label)) + '</label>').join('') + '</div></div>').join('') +
      '<div class="perm-group"><div class="gh"><span>' + T('الإدارة') + '</span></div><div class="mini">' + T('إدارة المستخدمين والإعدادات والنسخ الاحتياطي: لمدير النظام والمبرمج فقط.') + '</div></div>';
    $$('[data-p]', box).forEach(c => c.onchange = () => { if (c.checked) perms.add(c.dataset.p); else perms.delete(c.dataset.p); const sel = $('[name=role]', body); if (sel.value !== 'custom') sel.value = 'custom'; drawPerms(); });
    $$('[data-g]', box).forEach(c => c.onchange = () => { meta.perm_groups[+c.dataset.g].perms.forEach(p => c.checked ? perms.add(p.key) : perms.delete(p.key)); $('[name=role]', body).value = 'custom'; drawPerms(); });
  };
  const m = modal({ title: edit ? T('تعديل مستخدم') : T('مستخدم جديد'), size: 'wide', body, actions: [{ label: T('حفظ'), cls: 'primary', onClick: async close => {
    const d = { full_name: $('[name=full_name]', body).value.trim(), username: ($('[name=username]', body) || {}).value, password: $('[name=password]', body).value };
    if (!devAcc) { d.role = $('[name=role]', body).value; d.active = $('[name=active]', body).checked ? 1 : 0; d.perms = Array.from(perms); }
    try { edit ? await PUT('/api/users/' + u.id, d) : await POST('/api/users', d); close(); toast(T('تم الحفظ')); navigate(); } catch (e) { $('#uf-err', body).textContent = e.message; }
  } }, { label: T('إلغاء') }] });
  const sel = $('[name=role]', body);
  if (sel) { if (u && u.role === 'custom') sel.value = 'custom'; sel.onchange = () => { const t = meta.templates.find(x => x.key === sel.value); if (t) perms = new Set(t.perms); drawPerms(); }; drawPerms(); }
  return m;
}

/* ================================================ الإعدادات والنسخ الاحتياطي */
route('/settings', async (q) => {
  const s = await GET('/api/settings'); const dev = isDev();
  const bk = await GET('/api/backups'); const st = bk.status;
  const devices = await GET('/api/devices').catch(() => []);
  const [rps, nts] = await Promise.all([GET('/api/replica/status').catch(() => null), GET('/api/notify/settings').catch(() => null)]);
  // الشاشة مقسّمة إلى تبويبات حسب المهمة: كل البطاقات تُرسم مرة واحدة ويظهر تبويب واحد فقط
  const P = { bk: '', dv: '', nt: '', pr: '', ar: '', gn: '', dev: '' };
  let h = '';
  // ---- حماية البيانات
  const sz = n => n > 1048576 ? numf(n / 1048576, 1) + ' MB' : numf(n / 1024) + ' KB';
  P.bk += card(T('حماية البيانات والنسخ الاحتياطي'), (st.warnings.length ? '<div class="alert warn">' + st.warnings.map(w => esc(trErr(w))).join('<br>') + '</div>' : '<div class="alert ok">' + T('النسخ الاحتياطي يعمل بشكل سليم.') + '</div>') +
    infoGrid([[T('آخر نسخة احتياطية'), st.last_backup || (st.hours_since_last != null ? T('قبل {0} ساعة', numf(st.hours_since_last, 1)) : '—')], [T('سلامة قاعدة البيانات'), st.integrity === 'ok' ? '<span class="ok-ink">' + T('سليمة') + '</span>' : '<span class="bad-ink">' + esc(st.integrity_msg || st.integrity) + '</span>', true], [T('حجم قاعدة البيانات'), sz(st.db_size)],
      [T('ملف قاعدة البيانات'), '<span class="ltr small">' + esc(st.db_path) + '</span>', true], [T('مجلد النسخ الاحتياطية'), '<span class="ltr small">' + esc(st.backup_dir) + '</span>', true], [T('مجلد نسخ Excel'), '<span class="ltr small">' + esc(st.excel_dir) + '</span>', true], [T('المجلد الإضافي'), st.extra_dir ? '<span class="ltr small">' + esc(st.extra_dir) + '</span>' + (st.extra_ok ? ' <span class="ok-ink small">(' + T('آخر نسخ') + ' ' + esc(st.extra_ok) + ')</span>' : '') : '<span class="warn-ink">' + T('غير محدد') + '</span>', true]]) +
    '<div class="form-grid" style="margin-top:14px">' + fieldHTML({ key: 'backup_dir_extra', label: T('مجلد نسخ إضافي خارج هذا الجهاز (فلاشة / قرص آخر / مجلد OneDrive أو Google Drive)'), ph: 'D:\\WarehouseBackups', ltr: true, span: 2 }, s.backup_dir_extra) +
    fieldHTML({ key: 'backup_interval_hours', label: T('نسخة تلقائية كل (ساعة) عند وجود تغييرات'), type: 'number' }, s.backup_interval_hours) +
    fieldHTML({ key: 'session_idle_hours', label: T('إنهاء الجلسة بعد عدم النشاط (ساعة، 0 = بدون)'), type: 'number', hint: T('حماية للأجهزة التي تُترك مفتوحة. الافتراضي 8 ساعات.') }, s.session_idle_hours) + '</div>' +
    '<div class="actions" style="margin-top:12px">' + btn(T('حفظ إعدادات النسخ'), 'check', 'id="bk-save"', 'primary') + btn(T('نسخة احتياطية الآن'), 'db', 'id="bk-now"') + btn(T('تنزيل نسخة Excel كاملة الآن'), 'dl', 'id="bk-xl"') + btn(T('فتح مجلد النسخ'), 'link', 'id="bk-open"') + (dev ? btn(T('استعادة من ملف'), 'up', 'id="bk-up"', 'danger') : '') + '</div>' +
    '<p class="hint" style="margin-top:10px">' + T('كل نسخة ملف zip يحتوي قاعدة البيانات بعد فحص سلامتها، ونسخة Excel تفتح بدون النظام. يُحتفظ بكل نسخ آخر يومين، ثم نسخة لكل يوم لمدة 60 يوماً، ثم نسخة لكل شهر لمدة سنتين. لا تضع قاعدة البيانات نفسها داخل مجلد سحابي — ضع المجلد الإضافي فقط.') + '</p>');
  P.bk += '<div class="grid g2">' + card(T('النسخ الاحتياطية'), '<div id="bk-l"></div>', '', true) + card(T('نسخ Excel'), '<div id="bk-x"></div>', '', true) + '</div>';
  // ---- الجهاز الاحتياطي اللحظي
  P.nt += '<div id="ntfy-adm"></div>';
  // ---- الأجهزة
  P.dv += card(T('أجهزة العمليات (الصرف من جهاز واحد والباقي للمتابعة)'), infoGrid([[T('عنوان النظام لباقي الأجهزة على الشبكة'), '<b class="ltr">' + esc(s.lan_url || '—') + '</b>', true], [T('هذا الجهاز'), App.device.authorized ? '<span class="ok-ink">' + T('معتمد للعمليات') + (App.device.name ? ' — ' + esc(TD(App.device.name)) : '') + '</span>' : '<span class="warn-ink">' + T('للمتابعة فقط') + '</span>', true], [T('عنوان هذا الجهاز'), App.device.client_ip]]) +
    '<div class="form-grid" style="margin-top:12px">' + fieldHTML({ key: 'ops_device_mode', label: T('سياسة الأجهزة'), type: 'select', disabled: !dev, options: [{ v: 'all', l: T('كل العمليات من الأجهزة المعتمدة فقط — باقي الأجهزة للمتابعة') }, { v: 'stock', l: T('حركات المخزون فقط من الأجهزة المعتمدة') }, { v: 'off', l: T('بدون قيود على الأجهزة') }] }, s.ops_device_mode || 'all') + '</div>' +
    '<div class="actions" style="margin-top:10px">' + (dev ? btn(T('حفظ السياسة'), 'check', 'id="dv-mode"', 'primary') + btn(T('رمز اعتماد جهاز (للمدير)'), 'lock', 'id="dv-code"') : '') + (!App.device.authorized || dev ? btn(T('اعتماد هذا الجهاز للعمليات'), 'monitor', 'id="dv-reg"') : '') + '</div><div id="dv-l" style="margin-top:12px"></div>' +
    '<p class="hint">' + T('الجهاز الذي يعمل عليه النظام معتمد دائماً. لاعتماد جهاز آخر (مثل كمبيوتر أمين المستودع) افتح النظام منه واضغط "اعتماد هذا الجهاز". حساب المبرمج غير مقيد بالأجهزة.') + '</p>');
  // ---- العمل والضرائب
  P.dv += '<div id="replica"></div>';
  P.gn += card(T('إعدادات عامة'), '<div class="form-grid g4f">' + fieldHTML({ key: 'work_sites', label: T('الخامات / مواقع العمل (واحد في كل سطر)'), type: 'textarea', span: 2, hint: T('تظهر عند الصرف، وتُفصل التكاليف حسبها في التقارير') }, s.work_sites) + fieldHTML({ key: 'tax_rate', label: T('نسبة الضريبة الافتراضية %'), type: 'number' }, s.tax_rate) +  '</div><div style="margin-top:10px">' + btn(T('حفظ'), 'check', 'id="gn-save"', 'primary') + '</div>');
  // ---- توقيعات السندات
  P.pr += card(T('توقيعات السندات المطبوعة'), '<p class="hint" style="margin-top:0">' + T('تظهر أسفل كل سند صرف وإدخال وإرجاع مطبوع بنفس الترتيب. اكتب {user} في خانة الاسم ليظهر اسم المستخدم الذي سجّل السند، أو اترك الاسم فارغاً ليُكتب باليد.') + '</p>' +
    '<div id="sg-rows"></div><div class="actions" style="margin-top:10px">' + btn(T('إضافة توقيع'), 'plus', 'id="sg-add"') + btn(T('حفظ التوقيعات'), 'check', 'id="sg-save"', 'primary') + btn(T('معاينة'), 'eye', 'id="sg-prev"') + '</div>');
  // ---- طلبات الشراء
  const PD = App.settings.pr_defaults || {};
  P.pr += card(T('نموذج طلب الشراء'), '<div class="form-grid g4f">' + fieldHTML({ key: 'pr_confirm_to', label: 'CONFIRM TO', ltr: true }, PD.confirm_to) + fieldHTML({ key: 'pr_maint_manager', label: 'Maintenance Manager', ltr: true }, PD.maint_manager) +
    fieldHTML({ key: 'pr_dept', label: 'DEPT SUPT', ltr: true }, PD.dept) + fieldHTML({ key: 'pr_site', label: 'Site', ltr: true }, PD.site) + '</div>' +
    '<div class="p-sec" style="margin:14px 0 6px">' + T('توقيعات طلب الشراء') + '</div><div id="ps-rows"></div><div class="actions" style="margin-top:10px">' + btn(T('إضافة توقيع'), 'plus', 'id="ps-add"') + btn(T('حفظ إعدادات طلب الشراء'), 'check', 'id="ps-save"', 'primary') + '</div>');
  // ---- الماسح الضوئي
  const SC = App.settings;
  P.ar += card(T('أرشيف المستودع والماسح الضوئي'), (SC.scanner_ready ? '' : '<div class="alert info">' + T('المسح الضوئي يعمل على جهاز Windows الذي يُشغّل النظام والماسح موصول به. من الأجهزة الأخرى والهواتف استخدم «تصوير بالكاميرا» أو «إرفاق ملف» في شاشة الفاتورة.') + '</div>') +
    '<div class="form-grid g4f">' + fieldHTML({ key: 'scanner_device', label: T('الماسح الضوئي'), type: 'select', span: 2, options: [{ v: SC.scanner_device || '', l: SC.scanner_name || T('أول ماسح متصل') }] }, SC.scanner_device || '') +
    fieldHTML({ key: 'scanner_dpi', label: T('الدقة'), type: 'select', options: [['150', '150 DPI — ' + T('حجم صغير')], ['200', '200 DPI — ' + T('مناسب للفواتير')], ['300', '300 DPI — ' + T('وضوح عالٍ')]].map(x => ({ v: x[0], l: x[1] })) }, SC.scanner_dpi) +
    fieldHTML({ key: 'scanner_color', label: T('الألوان'), type: 'select', options: [['color', T('ملوّن')], ['gray', T('رمادي')], ['bw', T('أبيض وأسود')]].map(x => ({ v: x[0], l: x[1] })) }, SC.scanner_color) +
    fieldHTML({ key: 'scanner_mode', label: T('طريقة المسح'), type: 'select', span: 2, options: [['direct', T('مباشر بالإعدادات أعلاه (أسرع)')], ['dialog', T('إظهار نافذة الماسح من Windows (معاينة وقص)')]].map(x => ({ v: x[0], l: x[1] })) }, SC.scanner_mode) +
    fieldHTML({ key: 'scanner_copy', label: T('حفظ نسخة من صور الفواتير في أرشيف المستودع'), type: 'checkbox', span: 2 }, SC.scanner_copy ? 1 : 0) +
    fieldHTML({ key: 'archive_dir', label: T('مجلد أرشيف المستودع'), ltr: true, span: 'all', ph: 'D:\\أرشيف المستودع', hint: SC.archive_dir ? T('بداخله: الفواتير، السندات، طلبات الشراء، إنجازات العمل… كل نوع ← السنة ← الشهر. مثال: {0}', SC.archive_dir + '\\الفواتير\\2026\\12 كانون الأول\\' + T('المورد') + ' - INV-123 - 2026-12-05.jpg') : T('لم يُحدد بعد: حدّد مجلداً واحداً على قرص غير C، وتُحفظ فيه كل المستندات مرتبة، ويُنسخ مع النسخ الاحتياطي الإضافي.') }, SC.archive_dir || '') +
    '<div class="actions" style="margin-top:12px">' + (SC.scanner_ready ? btn(T('البحث عن الماسحات المتصلة'), 'search', 'id="sc-find"') + btn(T('مسح تجريبي'), 'scan', 'id="sc-test"') : '') + btn(T('حفظ إعدادات الماسح'), 'check', 'id="sc-save"', 'primary') + '</div><div id="sc-prev"></div>');
  if (dev) {
    P.dev += card(T('هوية الشركة (للمبرمج فقط)'), '<div class="form-grid">' + fieldHTML({ key: 'company_name', label: T('اسم الشركة بالعربية'), span: 2 }, s.company_name) + fieldHTML({ key: 'company_name_en', label: T('اسم الشركة بالإنجليزية'), ltr: true, span: 2 }, s.company_name_en) +
      fieldHTML({ key: 'project_name', label: T('اسم المشروع / الموقع') }, s.project_name) + fieldHTML({ key: 'company_info', label: T('سطر إضافي في الترويسة (عنوان/هاتف)') }, s.company_info) + fieldHTML({ key: 'currency', label: T('العملة') }, s.currency) +
      fieldHTML({ key: 'currency_decimals', label: T('المنازل العشرية'), type: 'select', options: ['0', '1', '2', '3'].map(x => ({ v: x, l: x })) }, s.currency_decimals) + fieldHTML({ key: 'admins_manage_users', label: T('السماح لمدير النظام بإدارة المستخدمين'), type: 'checkbox' }, s.admins_manage_users !== '0') + '</div>' +
      '<div style="display:flex;gap:14px;align-items:center;margin-top:12px"><img src="/logo.png?' + Date.now() + '" style="width:60px;height:64px;object-fit:contain;border:1px solid var(--line);border-radius:8px;padding:3px">' + btn(T('تغيير الشعار'), 'up', 'id="lg-up"') + btn(T('الشعار الافتراضي'), 'x', 'id="lg-rs"') + '</div><div style="margin-top:12px">' + btn(T('حفظ'), 'check', 'id="id-save"', 'primary') + '</div>');
    P.dev += card(T('المساعد الذكي «عيد» (للمبرمج فقط)'), '<div class="form-grid">' + fieldHTML({ key: 'ai_provider', label: T('المزود'), type: 'select', options: [{ v: 'none', l: T('غير مفعّل') }, { v: 'anthropic', l: T('Claude API (يحتاج إنترنت ومفتاح API)') }, { v: 'gemini', l: T('Gemini من Google (مجاني بحدود يومية، يحتاج إنترنت)') }, { v: 'openai', l: T('نموذج محلي بدون إنترنت (Ollama / LM Studio)') }] }, s.ai_provider) +
      fieldHTML({ key: 'ai_model', label: T('اسم النموذج'), ltr: true, ph: 'claude-sonnet-5-5 / gemini-3.5-flash-lite / qwen3.5:4b' }, s.ai_model) + fieldHTML({ key: 'ai_api_key', label: T('مفتاح API') + (s.ai_api_key_set ? ' (' + s.ai_api_key_hint + ')' : ''), type: 'password', ph: s.ai_api_key_set ? T('اتركه فارغاً للإبقاء على المفتاح الحالي') : '' }, '') +
      fieldHTML({ key: 'ai_base_url', label: T('عنوان الخادم المحلي'), ltr: true }, s.ai_base_url) + '</div><p class="muted small" style="margin:8px 0 0">' + T('Gemini: أنشئ مفتاحاً مجانياً من aistudio.google.com وضعه في «مفتاح API»، واترك اسم النموذج فارغاً ليستخدم gemini-3.5-flash-lite.') + '</p><div class="actions" style="margin-top:10px">' + btn(T('حفظ'), 'check', 'id="ai-save"', 'primary') + btn(T('اختبار الاتصال'), 'spark', 'id="ai-test"') + (s.ai_api_key_set ? btn(T('حذف المفتاح'), 'x', 'id="ai-key-del"', 'danger') : '') + '</div><div id="ai-res" style="margin-top:8px"></div>');
    P.dev += card(T('تحديث النظام (للمبرمج فقط)'), '<div id="su"></div>');
    P.dev += card(T('بصمة ملفات البرنامج (للمبرمج فقط)'), '<div id="fp"></div>');
    P.dev += card(T('منطقة الخطر (للمبرمج فقط)'), '<p>' + T('مسح كل البيانات (الأصناف والحركات والآليات…) والبدء من جديد — يُستخدم بعد تجربة البيانات التجريبية. تُؤخذ نسخة احتياطية تلقائياً قبل المسح، ويبقى حساب المبرمج.') + '</p>' + btn(T('مسح كل البيانات والبدء من جديد'), 'x', 'id="rs-btn"', 'solid-danger'));
  }
  main().innerHTML = settingsTabsHTML(P, q, { st, s, dev, devices, rps, nts }) + h;
  bindSettingsTabs();
  renderTable($('#bk-l'), [{ key: 'date', label: T('التاريخ') }, { label: T('النوع'), get: r => T(({ auto: 'تلقائية', startup: 'عند التشغيل', manual: 'يدوية', 'before-restore': 'قبل الاستعادة', 'before-reset': 'قبل المسح', 'before-update': 'قبل التحديث' })[r.label] || r.label) }, { label: T('الحجم'), get: r => sz(r.size) },
    { label: '', html: r => '<button class="btn sm" data-dl="' + esc(r.name) + '">' + icon('dl', 14) + '</button>' + (dev ? ' <button class="btn sm danger" data-rs="' + esc(r.name) + '">' + T('استعادة') + '</button>' : '') }], bk.backups.slice(0, 40));
  renderTable($('#bk-x'), [{ key: 'date', label: T('التاريخ') }, { label: T('الحجم'), get: r => sz(r.size) }, { label: '', html: r => '<button class="btn sm" data-xl="' + esc(r.name) + '">' + icon('dl', 14) + ' Excel</button>' }], bk.excel.slice(0, 30));
  $$('[data-dl]').forEach(b => b.onclick = () => download('/api/backups/file/' + encodeURIComponent(b.dataset.dl)).catch(toastErr));
  $$('[data-xl]').forEach(b => b.onclick = () => download('/api/backups/excel/' + encodeURIComponent(b.dataset.xl)).catch(toastErr));
  const restoreDone = r => { modal({ title: T('تمت الاستعادة'), body: '<p>' + T('تمت استعادة قاعدة البيانات. نسخة أمان من الوضع السابق: {0}', esc(r.safety_backup || '')) + '</p>', actions: [{ label: T('متابعة'), cls: 'primary', onClick: () => location.reload() }] }); };
  $$('[data-rs]').forEach(b => b.onclick = async () => { const c = await confirmBox(T('استعادة النسخة {0}؟ ستحل محل البيانات الحالية (تُحفظ نسخة أمان أولاً). اكتب كلمة "استعادة" للتأكيد.', b.dataset.rs), { input: T('اكتب: استعادة'), danger: true }); if (!c) return; try { restoreDone(await POST('/api/backups/restore', { name: b.dataset.rs, confirm: c })); } catch (e) { toastErr(e); } });
  const val = k => { const el = $('[name="' + k + '"]'); return el ? (el.type === 'checkbox' ? (el.checked ? 1 : 0) : el.value.trim()) : undefined; };
  const saveKeys = async keys => { const b = {}; keys.forEach(k => { const v = val(k); if (v !== undefined) b[k] = v; }); try { await PUT('/api/settings', b); toast(T('تم الحفظ')); const me = await GET('/api/me'); App.settings = me.settings; App.warnings = me.system_warnings || []; buildShell(); navigate(); } catch (e) { toastErr(e); } };
  $('#bk-save').onclick = () => saveKeys(['backup_dir_extra', 'backup_interval_hours', 'session_idle_hours']);
  replicaCard($('#replica')).catch(e => { $('#replica').innerHTML = ''; });
  notifyAdminCard($('#ntfy-adm')).catch(e => { $('#ntfy-adm').innerHTML = ''; });
  $('#bk-now').onclick = async () => { try { const r = await POST('/api/backups'); toast(T('تم إنشاء النسخة {0}', r.name) + (r.extra ? ' — ' + T('ونُسخت إلى المجلد الإضافي') : '')); navigate(); } catch (e) { toastErr(e); } };
  $('#bk-xl').onclick = () => download('/api/export/full').catch(toastErr);
  $('#bk-open').onclick = async () => { try { const r = await POST('/api/backups/open-folder', { which: 'backups' }); toast(r.path); } catch (e) { toastErr(e); } };
  if ($('#bk-up')) $('#bk-up').onclick = async () => { const f = await pickFile('.zip,.db'); if (!f) return; const c = await confirmBox(T('استعادة البيانات من الملف {0}؟ ستحل محل البيانات الحالية (تُحفظ نسخة أمان أولاً).', f.name), { input: T('اكتب: استعادة'), danger: true }); if (!c) return; try { restoreDone(await POST('/api/backups/restore-upload', { filename: f.name, data: await fileToB64(f), confirm: c })); } catch (e) { toastErr(e); } };
  renderTable($('#dv-l'), [{ key: 'name', label: T('الجهاز المعتمد') }, { key: 'last_ip', label: T('آخر عنوان') }, { key: 'last_seen', label: T('آخر استخدام') }, { key: 'created_by_name', label: T('اعتمده') }, { label: T('الحالة'), html: d => d.active ? badge(T('معتمد'), 'ok') : badge(T('ملغى')) }, { label: '', html: d => d.active ? '<button class="btn sm danger" data-rv="' + d.id + '">' + T('إلغاء الاعتماد') + '</button>' : '' }], devices, { empty: T('لا توجد أجهزة معتمدة غير جهاز الخادم') });
  $$('[data-rv]').forEach(b => b.onclick = async () => { if (!await confirmBox(T('إلغاء اعتماد الجهاز؟'), { danger: true })) return; await POST('/api/devices/' + b.dataset.rv + '/revoke'); navigate(); });
  if ($('#dv-mode')) $('#dv-mode').onclick = () => saveKeys(['ops_device_mode']);
  if ($('#dv-code')) $('#dv-code').onclick = async () => { try { const r = await POST('/api/devices/pair-code'); modal({ title: T('رمز اعتماد جهاز'), body: '<p>' + T('أعطِ هذا الرمز لمدير النظام ليعتمد الجهاز الجديد خلال 30 دقيقة:') + '</p><div class="recovery-key">' + esc(r.code) + '</div>' }); } catch (e) { toastErr(e); } };
  if ($('#dv-reg')) $('#dv-reg').onclick = async () => { const f = [{ key: 'name', label: T('اسم الجهاز'), required: true, def: T('كمبيوتر المستودع') }]; if (!dev) f.push({ key: 'code', label: T('رمز الاعتماد من المبرمج'), required: true, ltr: true }); const r = await formModal({ title: T('اعتماد هذا الجهاز للعمليات'), fields: f, onSubmit: d => POST('/api/devices/register', d) }); if (r) { toast(T('تم اعتماد الجهاز')); const me = await GET('/api/me'); App.device = me.device; buildShell(); navigate(); } };
  $('#gn-save').onclick = async () => { await saveKeys(['work_sites', 'tax_rate']); App.meta = await GET('/api/meta'); };
  // التوقيعات: صفوف قابلة للتعديل والترتيب
  let signers = (App.settings.voucher_signers || []).map(x => ({ t: x.t, n: x.n }));
  const drawSg = () => {
    $('#sg-rows').innerHTML = '<div class="table-wrap"><table class="tbl"><thead><tr><th style="width:36px">#</th><th>' + T('المسمى الوظيفي') + '</th><th>' + T('الاسم') + '</th><th style="width:120px"></th></tr></thead><tbody>' +
      signers.map((x, i) => '<tr><td>' + (i + 1) + '</td><td><input data-sg="t" data-i="' + i + '" value="' + esc(x.t) + '" maxlength="60"></td><td><input data-sg="n" data-i="' + i + '" value="' + esc(x.n) + '" maxlength="80" placeholder="' + T('فارغ = يُكتب باليد') + '"></td><td class="nw">' +
        (i ? '<button class="btn ghost sm" data-up="' + i + '" title="' + T('تقديم') + '">' + icon('up', 14) + '</button>' : '') + '<button class="btn ghost sm" data-rm="' + i + '" title="' + T('حذف') + '">' + icon('x', 14) + '</button></td></tr>').join('') + '</tbody></table></div>';
    $$('#sg-rows [data-sg]').forEach(inp => inp.oninput = () => { signers[+inp.dataset.i][inp.dataset.sg] = inp.value; });
    $$('#sg-rows [data-rm]').forEach(b => b.onclick = () => { signers.splice(+b.dataset.rm, 1); drawSg(); });
    $$('#sg-rows [data-up]').forEach(b => b.onclick = () => { const i = +b.dataset.up; [signers[i - 1], signers[i]] = [signers[i], signers[i - 1]]; drawSg(); });
    $('#sg-add').disabled = signers.length >= 6;
  };
  drawSg();
  $('#sg-add').onclick = () => { if (signers.length < 6) { signers.push({ t: '', n: '' }); drawSg(); } };
  $('#sg-save').onclick = async () => { try { const r = await PUT('/api/settings', { voucher_signers: signers.filter(x => x.t.trim()) }); App.settings = Object.assign(App.settings, r); signers = (App.settings.voucher_signers || []).map(x => ({ t: x.t, n: x.n })); drawSg(); toast(T('تم الحفظ')); } catch (e) { toastErr(e); } };
  $('#sg-prev').onclick = () => { const keep = App.settings.voucher_signers; App.settings.voucher_signers = signers.filter(x => x.t.trim()); modal({ title: T('معاينة التوقيعات'), size: 'wide', body: '<div style="padding:10px 0 20px">' + signersHTML(App.user.full_name) + '</div>' }); App.settings.voucher_signers = keep; };
  // توقيعات طلب الشراء
  let psg = (App.settings.pr_signers || []).map(x => ({ t: x.t, n: x.n }));
  const drawPs = () => {
    $('#ps-rows').innerHTML = '<div class="table-wrap"><table class="tbl"><thead><tr><th style="width:36px">#</th><th>' + T('المسمى الوظيفي') + '</th><th>' + T('الاسم') + '</th><th style="width:60px"></th></tr></thead><tbody>' +
      psg.map((x, i) => '<tr><td>' + (i + 1) + '</td><td><input data-ps="t" data-i="' + i + '" value="' + esc(x.t) + '" maxlength="60"></td><td><input data-ps="n" data-i="' + i + '" value="' + esc(x.n) + '" maxlength="80" placeholder="' + T('فارغ = يُكتب باليد') + '"></td><td><button class="btn ghost sm" data-prm="' + i + '">' + icon('x', 14) + '</button></td></tr>').join('') + '</tbody></table></div>';
    $$('#ps-rows [data-ps]').forEach(inp => inp.oninput = () => { psg[+inp.dataset.i][inp.dataset.ps] = inp.value; });
    $$('#ps-rows [data-prm]').forEach(b => b.onclick = () => { psg.splice(+b.dataset.prm, 1); drawPs(); });
  };
  drawPs();
  $('#ps-add').onclick = () => { if (psg.length < 6) { psg.push({ t: '', n: '' }); drawPs(); } };
  $('#ps-save').onclick = async () => { const b = { pr_signers: psg.filter(x => x.t.trim()) }; ['pr_confirm_to', 'pr_maint_manager', 'pr_dept', 'pr_site'].forEach(k => { const v = val(k); if (v !== undefined) b[k] = v; });
    try { const r = await PUT('/api/settings', b); App.settings = Object.assign(App.settings, r); toast(T('تم الحفظ')); } catch (e) { toastErr(e); } };
  // الماسح
  if ($('#sc-find')) $('#sc-find').onclick = async () => {
    const b = $('#sc-find'); b.disabled = true; b.innerHTML = '<span class="spin"></span> ' + T('جارِ البحث…');
    try { const r = await GET('/api/scanner/devices'); const sel = $('[name="scanner_device"]');
      if (!r.devices.length) toast(T('لم يُعثر على ماسح. شغّل الماسح وتأكد من تعريفه في Windows ثم أعد البحث.'), 'err');
      sel.innerHTML = '<option value="">' + T('أول ماسح متصل') + '</option>' + r.devices.map(d => '<option value="' + esc(d.id) + '">' + esc(d.name) + '</option>').join('');
      if (r.devices.length === 1) sel.value = r.devices[0].id; else if (App.settings.scanner_device) sel.value = App.settings.scanner_device;
      if (r.devices.length) toast(T('عُثر على {0} ماسح', r.devices.length)); }
    catch (e) { toastErr(e); } finally { b.disabled = false; b.innerHTML = icon('search', 16) + T('البحث عن الماسحات المتصلة'); }
  };
  if ($('#sc-test')) $('#sc-test').onclick = async () => {
    const b = $('#sc-test'); b.disabled = true; b.innerHTML = '<span class="spin"></span> ' + T('جارِ المسح…');
    try { const r = await POST('/api/scanner/test', { scanner_device: val('scanner_device'), scanner_dpi: val('scanner_dpi'), scanner_color: val('scanner_color'), scanner_mode: val('scanner_mode') });
      $('#sc-prev').innerHTML = '<div class="alert ok" style="margin-top:12px">' + T('نجح المسح التجريبي ({0})', numf(r.size / 1024) + ' KB') + '</div><img src="' + r.preview + '" style="max-width:320px;border:1px solid var(--line)">'; }
    catch (e) { toastErr(e); } finally { b.disabled = false; b.innerHTML = icon('scan', 16) + T('مسح تجريبي'); }
  };
  $('#sc-save').onclick = async () => { const sel = $('[name="scanner_device"]'); const name = sel && sel.value ? sel.options[sel.selectedIndex].text : '';
    const b = { scanner_name: name }; ['scanner_device', 'scanner_dpi', 'scanner_color', 'scanner_mode', 'scanner_copy', 'archive_dir'].forEach(k => { const v = val(k); if (v !== undefined) b[k] = v; });
    try { await PUT('/api/settings', b); toast(T('تم الحفظ')); const me = await GET('/api/me'); App.settings = me.settings; } catch (e) { toastErr(e); } };
  if (dev) {
    $('#id-save').onclick = () => saveKeys(['company_name', 'company_name_en', 'project_name', 'company_info', 'currency', 'currency_decimals', 'admins_manage_users']);
    $('#lg-up').onclick = async () => { const f = await pickFile('.png,.jpg,.jpeg,.webp'); if (!f) return; try { await POST('/api/settings/logo', { filename: f.name, data: await fileToB64(f) }); toast(T('تم تغيير الشعار')); location.reload(); } catch (e) { toastErr(e); } };
    $('#lg-rs').onclick = async () => { await DEL('/api/settings/logo'); location.reload(); };
    $('#ai-save').onclick = () => saveKeys(['ai_provider', 'ai_model', 'ai_api_key', 'ai_base_url']);
    if ($('#ai-key-del')) $('#ai-key-del').onclick = async () => {
      if (!await confirmBox(T('حذف مفتاح API المحفوظ نهائياً من النظام؟'), { danger: true, ok: T('حذف المفتاح') })) return;
      try { await PUT('/api/settings', { ai_api_key: '', ai_api_key_clear: 1 }); toast(T('تم حذف المفتاح')); navigate(); } catch (e) { toastErr(e); }
    };
    $('#ai-test').onclick = async () => { $('#ai-res').innerHTML = loading(); try { const r = await POST('/api/ai/test'); $('#ai-res').innerHTML = '<div class="alert ok">' + esc(r.reply) + '</div>'; } catch (e) { $('#ai-res').innerHTML = '<div class="alert bad">' + esc(e.message) + '</div>'; } };
    sysUpdateCard($('#su')).catch(() => { $('#su').innerHTML = ''; });
    const fp = await GET('/api/dev/fingerprint');
    $('#fp').innerHTML = (fp.changed.length ? '<div class="alert warn">' + T('تغيّر {0} ملف منذ آخر اعتماد:', fp.changed.length) + '<br><span class="ltr small">' + fp.changed.map(esc).join('<br>') + '</span></div>' : '<div class="alert ok">' + T('ملفات البرنامج مطابقة لآخر اعتماد.') + '</div>') +
      infoGrid([[T('عدد الملفات'), fp.files], [T('آخر اعتماد'), (fp.sealed_at || '—') + (fp.sealed_by ? ' — ' + fp.sealed_by : '')], [T('البصمة الحالية'), '<span class="ltr small">' + esc((fp.current || '').slice(0, 24)) + '…</span>', true]]) + '<div style="margin-top:10px">' + btn(T('اعتماد الملفات الحالية'), 'shield', 'id="fp-seal"') + '</div>';
    $('#fp-seal').onclick = async () => { await POST('/api/dev/fingerprint'); toast(T('تم اعتماد البصمة')); navigate(); };
    $('#rs-btn').onclick = async () => { const c = await confirmBox(T('سيتم مسح كل البيانات والمستخدمين (عدا حساب المبرمج). اكتب كلمة "مسح" للتأكيد.'), { input: T('اكتب: مسح'), danger: true }); if (!c) return; try { await POST('/api/reset', { confirm: c }); toast(T('تم مسح البيانات')); App.meta = await GET('/api/meta'); go('#/dashboard'); } catch (e) { toastErr(e); } };
  }
}, 'admin');

/* ------------------------------------------------ تبويبات شاشة الإعدادات (إدارة النظام) */
const SET_TABS = [
  { k: 'bk', ic: 'db', t: 'النسخ الاحتياطي', hint: 'هل البيانات محفوظة؟ حالة النسخ، ونسخة الآن، وتنزيل نسخة Excel، والاستعادة.' },
  { k: 'dv', ic: 'monitor', t: 'الأجهزة والجهاز الاحتياطي', hint: 'أي جهاز يُسمح له بالصرف والحركات، وحالة الجهاز الاحتياطي.' },
  { k: 'nt', ic: 'bell', t: 'تنبيهات الهاتف', hint: 'تفعيل التنبيهات التي تصل للهاتف ومواعيد الفحص.' },
  { k: 'pr', ic: 'print', t: 'المطبوعات والتوقيعات', hint: 'ما يظهر أسفل السندات وطلب الشراء المطبوع.' },
  { k: 'ar', ic: 'scan', t: 'الأرشيف والماسح', hint: 'مكان حفظ صور الفواتير والمستندات، وإعداد الماسح الضوئي.' },
  { k: 'gn', ic: 'gear', t: 'عام', hint: 'الخامات ومواقع العمل، ونسبة الضريبة الافتراضية.' },
  { k: 'dev', ic: 'wrench', t: 'للمبرمج', hint: 'هوية الشركة، والمساعد «عيد»، وتحديث النظام، والبصمة، ومنطقة الخطر.', dev: true }
];
// حالة كل قسم: تظهر في الشريط العلوي، والرقم الأحمر على التبويب الذي يحتاج انتباهاً
function settingsStatus(o) {
  const st = o.st || {}, r = o.rps, n = o.nts, S = App.settings || {};
  const tiles = [], badge = {};
  const bkWarn = (st.warnings || []).length;
  tiles.push({ k: 'bk', ic: 'db', l: T('آخر نسخة احتياطية'), cls: bkWarn ? 'warn' : 'ok',
    v: bkWarn ? T('{0} تنبيه', numf(bkWarn)) : (st.last_backup || (st.hours_since_last != null ? T('قبل {0} ساعة', numf(st.hours_since_last, 1)) : '—')) });
  if (bkWarn) badge.bk = bkWarn;
  if (r) {
    let cls = 'na', v = T('غير مُفعّل');
    if (r.role === 'standby') { const ok = !r.last_error && r.last_sync_ago != null && r.last_sync_ago < 30; cls = ok ? 'ok' : 'warn'; v = ok ? T('هذا الجهاز احتياطي ومتزامن') : T('التزامن متأخر أو متوقف'); }
    else if (r.enabled) { const ok = r.standby_seen_ago != null && r.standby_seen_ago < 120; cls = ok ? 'ok' : 'warn'; v = ok ? T('متصل ومتزامن') : T('لا يوجد جهاز احتياطي متصل'); }
    if (cls === 'warn') badge.dv = 1;
    tiles.push({ k: 'dv', ic: 'shield', l: T('الجهاز الاحتياطي'), cls, v });
  }
  if (n) {
    const on = String(n.ntfy_enabled) === '1' || n.ntfy_enabled === true, err = n.state && n.state.last_error;
    if (err && on) badge.nt = 1;
    tiles.push({ k: 'nt', ic: 'bell', l: T('تنبيهات الهاتف'), cls: !on ? 'na' : err ? 'warn' : 'ok', v: !on ? T('غير مُفعّلة') : err ? T('آخر إرسال فشل') : T('مفعّلة — {0} مشترك', numf(n.subscribers || 0)) });
  }
  const act = (o.devices || []).filter(d => d.active).length;
  tiles.push({ k: 'dv', ic: 'monitor', l: T('الأجهزة المعتمدة'), cls: 'ok', v: act ? T('الخادم + {0} جهاز', numf(act)) : T('جهاز الخادم فقط') });
  if (!S.archive_dir) badge.ar = 1;
  return { tiles, badge };
}
function settingsTabsHTML(P, q, o) {
  const tabs = SET_TABS.filter(t => !t.dev || o.dev);
  const cur = tabs.some(t => t.k === (q && q.tab)) ? q.tab : 'bk';
  const S = settingsStatus(o);
  const go = icon('back', 16);
  return pageHead(T('الإعدادات والنسخ الاحتياطي'), o.dev ? T('أنت مسجل كمبرمج — مخطط النظام') : T('كل الإعدادات في صفحة واحدة، مقسّمة حسب المهمة'), '') +
    '<div class="set-strip">' + S.tiles.map(x => '<button type="button" class="' + x.cls + '" data-st="' + x.k + '"><span class="ico">' + icon(x.ic, 22) + '</span><span class="tx"><small>' + esc(x.l) + '</small><b>' + esc(x.v) + '</b></span><span class="go">' + go + '</span></button>').join('') + '</div>' +
    '<div class="set-tabs" role="tablist">' + tabs.map(t => '<button type="button" role="tab" data-tab="' + t.k + '" class="' + (t.dev ? 'dev ' : '') + (t.k === cur ? 'on' : '') + '">' + icon(t.ic, 18) + '<span>' + T(t.t) + '</span>' + (S.badge[t.k] ? '<span class="n">' + numf(S.badge[t.k]) + '</span>' : '') + '</button>').join('') +
    '<label class="srch">' + icon('search', 16) + '<input id="set-q" type="search" placeholder="' + T('ابحث في الإعدادات…') + '"></label></div><div class="set-hazard"></div>' +
    tabs.map(t => '<section class="set-pane' + (t.k === cur ? ' on' : '') + '" data-pane="' + t.k + '"><div class="set-ph"><span class="ico">' + icon(t.ic, 24) + '</span><div><h2>' + T(t.t) + '</h2><p>' + T(t.hint) + '</p></div></div>' + P[t.k] + '</section>').join('');
}
function bindSettingsTabs() {
  const sel = k => {
    $$('.set-tabs [data-tab]').forEach(b => b.classList.toggle('on', b.dataset.tab === k));
    $$('.set-pane').forEach(p => p.classList.toggle('on', p.dataset.pane === k));
    // يُحفظ التبويب في الرابط دون إعادة رسم الصفحة، فيبقى بعد الحفظ والتحديث
    try { history.replaceState(null, '', '#/settings?tab=' + k); } catch (e) { }
  };
  $$('.set-tabs [data-tab]').forEach(b => b.onclick = () => sel(b.dataset.tab));
  $$('.set-strip [data-st]').forEach(b => b.onclick = () => sel(b.dataset.st));
  // على الهاتف الشريط يُمرَّر أفقياً: أظهر التبويب المفتوح
  const bar = $('.set-tabs'), on = $('.set-tabs [data-tab].on');
  if (bar && on && bar.scrollWidth > bar.clientWidth) bar.scrollLeft += on.getBoundingClientRect().left - bar.getBoundingClientRect().left - 8;
  const qi = $('#set-q');
  if (qi) qi.oninput = () => {
    const v = qi.value.trim().toLowerCase(); let first = null;
    $$('.set-tabs [data-tab]').forEach(b => {
      const p = $('.set-pane[data-pane="' + b.dataset.tab + '"]');
      const hit = !v || (p && p.textContent.toLowerCase().includes(v)) || b.textContent.toLowerCase().includes(v);
      b.classList.toggle('dim', !hit); if (hit && v && !first) first = b.dataset.tab;
    });
    const on = $('.set-tabs [data-tab].on');
    if (first && on && on.classList.contains('dim')) sel(first);
  };
}

/* ------------------------------------------------ تحديث النظام من ملف موقّع (للمبرمج) */
async function sysUpdateCard(el) {
  const su = await GET('/api/system/update'); const L = su.last;
  let st = '';
  if (L && L.state === 'done') st = '<div class="alert ok">' + T('آخر تحديث من الإعدادات: من {0} إلى {1} — {2}', esc(L.version_from || ''), esc(L.version_now || L.version_to || ''), esc(L.updated || '')) + '</div>';
  else if (L && L.state === 'failed') st = '<div class="alert bad">' + T('فشل آخر تحديث، وبقي الإصدار {0} يعمل كما هو.', esc(L.version_now || L.version_from || su.current)) + (L.message ? '<br><span class="ltr small">' + esc(L.message) + '</span>' : '') + '</div>';
  else if (L && L.state === 'running') st = '<div class="alert warn">' + T('تحديث إلى {0} قيد التنفيذ…', esc(L.version_to || '')) + '</div>';
  if (L && L.training === 'done') st += '<div class="alert ok">' + T('نسخة التدريب حُدِّثت بنفس الملف.') + '</div>';
  else if (L && L.training === 'running') st += '<div class="alert warn">' + T('جارِ تحديث نسخة التدريب…') + '</div>';
  else if (L && L.training === 'failed') st += '<div class="alert bad">' + T('تعذّر تحديث نسخة التدريب، وبقيت على إصدارها السابق.') + (L.training_message ? '<br><span class="ltr small">' + esc(L.training_message) + '</span>' : '') + '</div>';
  el.innerHTML = '<p>' + T('ارفع ملف الإصدار الجديد كما يصلك من المبرمج (ArkanWarehouse-v….zip). يُقبل فقط إذا كان موقّعاً بمفتاح المبرمج وأحدث من الإصدار الحالي.') + '</p>' +
    '<p class="muted small">' + T('قبل الاستبدال تُؤخذ نسخة احتياطية تلقائياً، وعند أي فشل يعود الإصدار السابق. يتوقف النظام نحو دقيقة ثم يعود. الرجوع لإصدار أقدم من UPDATE-Windows.bat على جهاز الخادم فقط.') + '</p>' +
    infoGrid([[T('الإصدار الحالي'), su.current]].concat(su.training_copy ? [[T('نسخة التدريب'), su.training_copy]] : [])) + st + '<div style="margin-top:10px">' + btn(T('رفع ملف التحديث'), 'up', 'id="su-up"', 'primary') + '</div>';
  $('#su-up').onclick = async () => {
    const f = await pickFile('.zip'); if (!f) return;
    const r = await formModal({ title: T('تحديث النظام'), submit: T('رفع وتحديث'), intro: '<p>' + T('الملف: {0}', esc(f.name)) + '</p><p class="muted small">' + T('اكتب كلمة مرور المبرمج للتأكيد.') + '</p>',
      fields: [{ key: 'password', label: T('كلمة المرور'), type: 'password', required: true }].concat(su.training_copy ?
        [{ key: 'with_training', label: T('تحديث نسخة التدريب أيضاً بنفس الملف'), type: 'checkbox', def: 1 }] : []),
      onSubmit: async d => POST('/api/system/update', { filename: f.name, data: await fileToB64(f), password: d.password, with_training: !!d.with_training }) });
    if (r && r.version) sysUpdateWait(r.version);
  };
}
function sysUpdateWait(version) {
  main().innerHTML = card(T('تحديث النظام'), '<div class="loading"><span class="spin"></span> ' + T('جارِ التحديث إلى {0}. يتوقف النظام نحو دقيقة ثم يعود تلقائياً — لا تغلق هذه الصفحة.', esc(version)) + '</div><div id="su-msg"></div>');
  const t0 = Date.now();
  const tick = async () => {
    try { const s = await fetch('/api/status', { cache: 'no-store' }).then(x => x.json()); if (s.version === version) { location.reload(); return; } } catch (e) { /* النظام متوقف أثناء التحديث */ }
    if (Date.now() - t0 > 6 * 60000) { $('#su-msg').innerHTML = '<div class="alert warn">' + T('لم يعد النظام بالإصدار الجديد بعد 6 دقائق. حدّث الصفحة؛ إن ظهر الإصدار السابق فالنتيجة في «الإعدادات ← تحديث النظام»، والتفاصيل في data/update-log.txt.') + '</div>'; return; }
    setTimeout(tick, 3000);
  };
  setTimeout(tick, 4000);
}

/* ================================================ حول النظام والمساعدة */
route('/about', async () => {
  const s = App.settings;
  const steps = [['ابدأ بالبيانات الأساسية', 'أضف الآليات والسيارات (أو استوردها من Excel)، ثم الموظفين والموردين، ثم الأصناف بأرصدتها الافتتاحية من ملف Excel.'],
    ['الصرف اليومي', 'من "صرف مواد": اختر الآلية برقمها أو لوحتها، والمستلم، وأضف المواد برقم القطعة أو اسمها، ثم احفظ واطبع السند ليوقّعه المستلم.'],
    ['الاستلام من الموردين', 'من "إدخال مواد": اختر المورد ورقم الفاتورة وطلب الشراء إن وجد. تُنشأ الفاتورة للمتابعة تلقائياً ويُحدَّث متوسط التكلفة.'],
    ['تكلفة كل آلية', 'التقارير ← "تقرير مصاريف آلية حسب رقمها": كل ما صُرف بالتاريخ والوقت ومن صرف ومن استلم، مع تكلفة الساعة أو الكيلومتر.'],
    ['الإطارات والقطع المستعملة', 'سجّل كل إطار برقمه التسلسلي، وركّبه وفكّه بعداد الآلية لمعرفة عمره. القطع المفكوكة تُرسل للإصلاح ويُقاس عمر الإصلاح بالساعات.'],
    ['الجرد', 'أنشئ جرداً لفئة أو موقع، اطبع ورقة العد، أدخل الكميات، ثم يعتمد المدير الفروقات.'],
    ['الصلاحيات والأجهزة', 'لكل شخص حسابه وصلاحياته. العمليات من جهاز المستودع المعتمد، وباقي الأجهزة للمتابعة.'],
    ['النسخ الاحتياطي', 'النسخ تلقائي، ويُفضّل تحديد مجلد إضافي على فلاشة أو قرص آخر من الإعدادات.']];
  main().innerHTML = pageHead(T('حول النظام والمساعدة'), '', '') +
    card(T('نظام إدارة مستودع المشروع'), '<div style="display:flex;gap:16px;align-items:center;flex-wrap:wrap"><img src="/logo.png" style="width:80px;height:86px;object-fit:contain"><div><div style="font-weight:700;font-size:16px">' + esc(s.company_name) + '</div><div class="ltr muted">' + esc(s.company_name_en) + '</div><div class="muted">' + esc(s.project_name || '') + '</div><div style="margin-top:8px">' + T('الإصدار') + ' ' + esc(s.version) + ' · ' + T('برمجة وتطوير') + ': <b class="ltr">' + esc(s.developer) + '</b></div></div></div>') +
    card(T('الدخول من الأجهزة الأخرى'), '<p>' + T('من أي كمبيوتر أو تابلت أو موبايل على نفس الشبكة افتح المتصفح على العنوان:') + '</p><div class="recovery-key">' + esc(s.lan_url || T('يظهر في نافذة تشغيل النظام')) + '</div><p class="hint">' + T('كل شخص يدخل باسم المستخدم الخاص به ويرى ما تسمح به صلاحياته فقط.') + '</p>') +
    card(T('دليل سريع'), steps.map((x, i) => '<div style="margin-bottom:10px"><b>' + (i + 1) + '. ' + esc(T(x[0])) + '</b><div class="muted">' + esc(T(x[1])) + '</div></div>').join(''));
});

/* ------------------------------------------------ الجهاز الاحتياطي اللحظي */
async function replicaCard(el) {
  const r = await GET('/api/replica/status');
  const IG = rows => infoGrid(rows.map(r => [r[0], r[1], true]));
  const ago = n => n == null ? '—' : n < 90 ? T('قبل {0} ثانية', n) : n < 5400 ? T('قبل {0} دقيقة', Math.round(n / 60)) : T('قبل {0} ساعة', Math.round(n / 3600));
  let body = '';
  if (r.role === 'standby') {
    const ok = !r.last_error && r.last_sync_ago != null && r.last_sync_ago < 30;
    body = '<div class="alert ' + (ok ? 'ok' : 'warn') + '">' + (ok ? T('هذا الجهاز احتياطي ومتزامن مع الرئيسي.') : T('هذا الجهاز احتياطي — التزامن متأخر أو متوقف.')) + (r.last_error ? '<br>' + esc(trErr(r.last_error)) : '') + (r.version_mismatch ? '<br>' + esc(trErr(r.version_mismatch)) : '') + '</div>' +
      IG([[T('الجهاز الرئيسي'), '<b class="ltr">' + esc(r.primary_url) + '</b>'], [T('آخر تزامن'), ago(r.last_sync_ago)], [T('تغييرات بانتظار السحب'), r.lag == null ? '—' : numf(r.lag)],
        [T('آخر نسخة كاملة'), esc(r.last_full || '—')], [T('آخر مطابقة لبصمة البيانات'), r.last_digest ? esc(r.last_digest) + ' — ' + (r.digest_ok ? '<span class="ok-ink">' + T('مطابقة') + '</span>' : '<span class="bad-ink">' + T('غير مطابقة — أُخذت نسخة كاملة') + '</span>') : '—'],
        [T('مرفقات لم تُسحب بعد'), numf(r.files_pending || 0)]]) +
      '<div class="actions" style="margin-top:12px">' + btn(T('مزامنة كاملة الآن'), 'recycle', 'id="rp-full"') + btn(T('ترقية إلى رئيسي'), 'shield', 'id="rp-prom"', 'danger') + '</div>' +
      '<p class="hint">' + T('«ترقية إلى رئيسي» فقط إذا تعطل الجهاز الرئيسي فعلاً. بعدها أعطِ هذا الجهاز عنوان IP الرئيسي (أو غيّر العنوان في الراوتر) ليعمل الجميع دون تغيير في أجهزتهم.') + '</p>';
  } else if (r.enabled) {
    const seen = r.standby_seen_ago;
    body = '<div class="alert ' + (seen != null && seen < 120 ? 'ok' : 'warn') + '">' + (seen != null && seen < 120 ? T('التزامن مفعّل والجهاز الاحتياطي متصل.') : T('التزامن مفعّل، لكن لا يوجد جهاز احتياطي متصل الآن.')) + '</div>' +
      IG([[T('عنوان هذا الجهاز (يُدخل في الاحتياطي)'), '<b class="ltr">' + esc(r.lan_url || location.origin) + '</b>'], [T('مفتاح الربط'), '<code class="ltr" id="rp-tok" style="user-select:all">' + esc(r.token) + '</code>'],
        [T('الجهاز الاحتياطي'), seen == null ? T('لم يتصل بعد') : esc(r.standby_ip) + ' — ' + ago(seen)], [T('تغييرات لم يسحبها بعد'), r.standby_lag == null ? '—' : numf(r.standby_lag)]]) +
      '<div class="actions" style="margin-top:12px">' + btn(T('نسخ المفتاح'), 'clip', 'id="rp-copy"') + btn(T('مفتاح جديد'), 'recycle', 'id="rp-tok2"') + btn(T('إيقاف التزامن'), 'x', 'id="rp-off"', 'danger') + '</div>' +
      '<p class="hint">' + T('على الجهاز الاحتياطي: ثبّت النظام واختر «جهاز احتياطي» في معالج التثبيت، أو من إعداداته «تحويل هذا الجهاز إلى احتياطي»، وأدخل العنوان والمفتاح. المفتاح سري: من يملكه يستطيع نسخ البيانات.') + '</p>';
  } else {
    body = '<p>' + T('جهاز ثانٍ في الشبكة يستلم كل تغيير خلال ثانية أو ثانيتين، مع صور الفواتير وكل المرفقات. إذا تعطل هذا الجهاز تُرقّي الاحتياطي وتكمل العمل دون فقدان البيانات.') + '</p>' +
      '<div class="actions">' + btn(T('تفعيل التزامن مع جهاز احتياطي'), 'db', 'id="rp-on"', 'primary') + '</div>';
  }
  if (r.role !== 'standby') body += '<details style="margin-top:14px"><summary class="muted">' + T('تحويل هذا الجهاز إلى احتياطي لجهاز رئيسي آخر') + '</summary><div class="form-grid" style="margin-top:10px">' +
    '<div class="fld"><label>' + T('عنوان الجهاز الرئيسي') + '</label><input id="rp-url" class="ltr" placeholder="http://192.168.1.10:8080"></div><div class="fld"><label>' + T('مفتاح الربط') + '</label><input id="rp-key" class="ltr"></div></div>' +
    '<p class="hint bad-ink">' + T('تحذير: تُستبدل كل بيانات هذا الجهاز ببيانات الرئيسي (تُؤخذ نسخة احتياطية منها أولاً).') + '</p>' + btn(T('تحويل إلى احتياطي'), 'db', 'id="rp-join"') + '</details>';
  el.innerHTML = card(T('الجهاز الاحتياطي (تزامن لحظي)'), body);
  const act = async (fn, msg) => { try { await fn(); if (msg) toast(msg); const me = await GET('/api/me'); App.replica = me.replica || {}; replicaCard(el); } catch (e) { toastErr(e); } };
  if ($('#rp-on')) $('#rp-on').onclick = () => act(() => POST('/api/replica/enable', {}), T('تم التفعيل'));
  if ($('#rp-tok2')) $('#rp-tok2').onclick = async () => { if (await confirmBox(T('إنشاء مفتاح جديد؟ سيتوقف الجهاز الاحتياطي حتى تُدخل المفتاح الجديد فيه.'))) act(() => POST('/api/replica/token', {})); };
  if ($('#rp-off')) $('#rp-off').onclick = async () => { if (await confirmBox(T('إيقاف التزامن؟ لن يستلم الجهاز الاحتياطي أي تغيير بعد الآن.'), { danger: true })) act(() => POST('/api/replica/disable', {}), T('تم الإيقاف')); };
  if ($('#rp-copy')) $('#rp-copy').onclick = () => { try { navigator.clipboard.writeText(r.token); toast(T('تم النسخ')); } catch (e) { } };
  if ($('#rp-full')) $('#rp-full').onclick = () => act(() => POST('/api/replica/resync', {}), T('تمت المزامنة الكاملة'));
  if ($('#rp-prom')) $('#rp-prom').onclick = async () => {
    const c = await confirmBox(T('ترقية هذا الجهاز إلى رئيسي؟ افعل ذلك فقط إذا تعطل الجهاز الرئيسي.'), { danger: true, input: T('اكتب «رئيسي» للتأكيد') });
    if (c) act(() => POST('/api/replica/promote', { confirm: typeof c === 'string' ? c : '' }), T('أصبح هذا الجهاز رئيسياً'));
  };
  if ($('#rp-join')) $('#rp-join').onclick = async () => {
    const c = await confirmBox(T('ستُستبدل بيانات هذا الجهاز ببيانات الرئيسي.'), { danger: true, input: T('اكتب «احتياطي» للتأكيد') });
    if (c) act(() => POST('/api/replica/join', { primary_url: $('#rp-url').value.trim(), token: $('#rp-key').value.trim(), confirm: typeof c === 'string' ? c : '' }), T('أصبح هذا الجهاز احتياطياً'));
  };
}
