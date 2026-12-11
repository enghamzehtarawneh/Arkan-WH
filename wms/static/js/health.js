/* مؤشر حالة النظام أعلى الشاشة (في الزاوية: يسار الشاشة بالعربية، ويمينها بالإنجليزية).
   - يفحص /api/health كل 30 ثانية (ولا يفحص والصفحة مخفية)، ويعمل مع شريط «غير متصل» من نفس المصدر.
   - أخضر: كل شيء سليم. أصفر: العمل مستمر لكن هناك ما يحتاج نظرة. أحمر: لا اتصال بالخادم، فلن يُحفظ أي إدخال.
   - الإنترنت يُفحص على جهاز الخادم، لأنه هو من يرسل تنبيهات الهاتف ويتصل بـ«عيد».
   - تفاصيل الجهاز الاحتياطي والنسخ الاحتياطية لمن يملك صلاحية «عرض تفاصيل حالة النظام». */
const Health = { data: null, lat: null, at: 0, timer: null, busy: false, bound: false, open: false };
const HEALTH_EVERY = 30000;
const HEALTH_SLOW = 2500;   // ملّي ثانية: بعدها يُعد الاتصال بطيئاً

function agoTxt(sec) {
  if (sec == null) return '—';
  if (sec < 60) return T('{0} ثانية', Math.max(1, Math.round(sec)));
  if (sec < 3600) return T('{0} دقيقة', Math.round(sec / 60));
  if (sec < 172800) return T('{0} ساعة', Math.round(sec / 3600));
  return T('{0} يوم', Math.round(sec / 86400));
}

async function healthTick(manual) {
  if (!App.user || Health.busy) return;
  if (!manual && document.hidden) return;
  Health.busy = true;
  const t0 = performance.now();
  try {
    const res = await fetch('/api/health' + (manual ? '?wait=1' : ''), { cache: 'no-store', credentials: 'same-origin', headers: { 'X-Lang': App.lang } });
    Health.lat = Math.round(performance.now() - t0);
    if (res.status === 401) { Health.data = null; return; }
    Health.data = res.ok ? await res.json() : null;
    Health.at = Date.now();
    if (App.offline) netUp(); else renderHealth();
  } catch (e) {
    Health.data = null; Health.lat = null; Health.at = Date.now();
    if (!App.offline) netDown(); else renderHealth();
  } finally { Health.busy = false; }
}

/* صفوف التفاصيل: [المستوى ok|warn|bad|na، العنوان، الشرح، الحالة] */
function healthRows() {
  const rows = [], d = Health.data, lan = navigator.onLine !== false;
  if (App.offline || !d) {
    rows.push(['bad', T('الخادم الرئيسي'), lan
      ? T('لا يستجيب. الشبكة على هذا الجهاز تعمل، فالمشكلة غالباً أن جهاز الخادم مطفأ أو النظام متوقف عليه، أو انقطاع في كابل أو سويتش الشبكة.')
      : T('لا يمكن الوصول إليه لأن هذا الجهاز غير متصل بالشبكة.'), T('لا يستجيب')]);
    rows.push(lan ? ['ok', T('شبكة هذا الجهاز'), T('متصل بالشبكة'), T('متصلة')]
      : ['bad', T('شبكة هذا الجهاز'), T('هذا الجهاز غير متصل بالشبكة (WiFi أو الكابل). أعد الاتصال بالشبكة.'), T('مقطوعة')]);
    rows.push(['na', T('الإنترنت والاحتياطي والنسخ'), T('لا يمكن معرفتها حتى يعود الاتصال بالخادم'), '—']);
    return rows;
  }
  const slow = Health.lat != null && Health.lat > HEALTH_SLOW;
  rows.push([slow ? 'warn' : 'ok', T('الخادم الرئيسي'),
    slow ? T('بطيء: استجاب خلال {0} ثانية. قد تكون الشبكة مزدحمة أو الإشارة ضعيفة.', (Health.lat / 1000).toFixed(1)) : T('يستجيب خلال {0} ملّي ثانية', Health.lat == null ? '—' : Health.lat),
    slow ? T('بطيء') : T('يعمل')]);
  rows.push(['ok', T('شبكة هذا الجهاز'), T('متصل بالشبكة'), T('متصلة')]);
  const net = d.internet || {}, uses = (net.uses || []).map(u => u === 'ntfy' ? T('تنبيهات الهاتف') : T('«عيد»'));
  const usesTxt = uses.join(App.lang === 'en' ? ', ' : '، ');
  if (net.online === true) rows.push(['ok', T('الإنترنت (Starlink)'), uses.length ? T('على جهاز الخادم. يلزم فقط لـ: {0}. العمل اليومي لا يتأثر.', usesTxt) : T('على جهاز الخادم. لا تستخدمه أي ميزة حالياً، والعمل اليومي لا يحتاجه.'), T('متصل')]);
  else if (net.online === false) rows.push([uses.length ? 'warn' : 'na', T('الإنترنت (Starlink)'),
    (net.since_ago != null ? T('مقطوع منذ {0}.', agoTxt(net.since_ago)) + ' ' : '') + (uses.length ? T('العمل اليومي مستمر، والمتوقف مؤقتاً: {0}.', usesTxt) : T('العمل اليومي لا يتأثر.')), T('مقطوع')]);
  else rows.push(['na', T('الإنترنت (Starlink)'), T('جارٍ الفحص…'), '—']);
  const rp = d.replica;
  if (rp) {
    if (rp.role === 'standby') rows.push([rp.level, T('هذا الجهاز احتياطي — للقراءة فقط'), rp.error ? T('التزامن متوقف: {0}', trErr(rp.error)) : rp.last_sync_ago == null ? T('بانتظار أول تزامن…') : T('آخر تزامن مع الرئيسي قبل {0}', agoTxt(rp.last_sync_ago)), rp.level === 'ok' ? T('متزامن') : T('متأخر')]);
    else if (!rp.enabled) rows.push(['na', T('الجهاز الاحتياطي'), T('التزامن غير مفعّل'), T('غير مفعّل')]);
    else if (rp.standby_seen_ago == null) rows.push(['warn', T('الجهاز الاحتياطي'), T('لم يتصل بعد منذ تشغيل الخادم. تحقق أنه يعمل.'), T('لم يتصل')]);
    else rows.push([rp.level, T('الجهاز الاحتياطي'), rp.level === 'ok' ? T('آخر اتصال قبل {0}', agoTxt(rp.standby_seen_ago)) : T('لم يتصل منذ {0}. تحقق أنه يعمل.', agoTxt(rp.standby_seen_ago)), rp.level === 'ok' ? T('متزامن') : T('متأخر')]);
  }
  const bk = d.backup;
  if (bk) {
    const when = bk.last ? T('{0} (قبل {1})', bk.last, agoTxt(bk.hours * 3600)) : bk.hours != null ? T('قبل {0}', agoTxt(bk.hours * 3600)) : T('لا توجد نسخة بعد');
    const why = bk.integrity_bad ? T('فحص سلامة قاعدة البيانات أظهر مشكلة — استعد آخر نسخة سليمة') : bk.error ? trErr(bk.error) : (bk.level === 'warn' ? T('مضى أكثر من يوم على آخر نسخة.') : '');
    rows.push([bk.level, T('آخر نسخة احتياطية'), when + (why ? ' — ' + why : ''), bk.level === 'ok' ? T('سليمة') : bk.level === 'bad' ? T('مشكلة') : T('تحتاج نظرة')]);
  }
  return rows;
}

function healthLevel(rows) {
  if (App.offline || !Health.data) return 'bad';
  return rows.some(r => r[0] === 'warn' || r[0] === 'bad') ? 'warn' : 'ok';
}

function renderHealth() {
  const box = document.getElementById('hp');
  if (!box || !App.user) return;
  const rows = healthRows(), lv = healthLevel(rows);
  const label = { ok: T('متصل'), warn: T('متصل — تنبيه'), bad: T('غير متصل') }[lv];
  const open = Health.open;
  box.className = 'hp-' + lv;
  box.innerHTML = '<button type="button" class="hp-btn" aria-haspopup="true" aria-expanded="' + open + '" title="' + esc(T('حالة النظام')) + '">' +
    '<span class="hp-dot"></span>' + icon(lv === 'bad' ? 'wifioff' : 'wifi', 17) + '<span class="hp-txt">' + esc(label) + '</span></button>';
  if (open) box.insertAdjacentHTML('beforeend', healthPopHTML(rows));
  box.querySelector('.hp-btn').onclick = e => { e.stopPropagation(); toggleHealth(); };
  const rc = box.querySelector('[data-a="recheck"]'); if (rc) rc.onclick = e => { e.stopPropagation(); rc.disabled = true; healthTick(true); };
}

function healthPopHTML(rows) {
  const ago = Health.at ? Math.round((Date.now() - Health.at) / 1000) : null;
  return '<div class="hp-pop" role="dialog" aria-label="' + esc(T('حالة النظام')) + '"><h4>' + esc(T('حالة النظام')) + '<small>' + esc(ago == null ? '' : T('آخر فحص قبل {0}', agoTxt(ago))) + '</small></h4>' +
    rows.map(r => '<div class="hp-row hp-' + r[0] + '"><span class="hp-dot"></span><div><b>' + esc(r[1]) + '</b><span>' + esc(r[2]) + '</span></div><span class="hp-st">' + esc(r[3]) + '</span></div>').join('') +
    '<div class="hp-foot"><span>' + esc(T('يُفحص تلقائياً كل 30 ثانية')) + '</span><button type="button" class="btn sm" data-a="recheck">' + esc(T('إعادة الفحص')) + '</button></div></div>';
}

function toggleHealth(force) {
  Health.open = force === undefined ? !Health.open : !!force;
  renderHealth();
}

function startHealth() {
  if (!document.getElementById('hp')) { const um = document.getElementById('user-menu'); if (!um) return; const d = document.createElement('div'); d.id = 'hp'; um.after(d); }
  renderHealth();
  clearInterval(Health.timer); Health.timer = setInterval(healthTick, HEALTH_EVERY);
  healthTick();
  if (Health.bound) return;
  Health.bound = true;
  document.addEventListener('click', e => { if (Health.open && !e.target.closest('#hp')) toggleHealth(false); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && Health.open) toggleHealth(false); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden && Date.now() - Health.at > HEALTH_EVERY / 2) healthTick(); });
  window.addEventListener('online', () => { renderHealth(); healthTick(); });
  window.addEventListener('offline', renderHealth);
}
