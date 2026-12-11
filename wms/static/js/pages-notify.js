/* تنبيهات الهاتف عبر ntfy + تثبيت النظام كتطبيق (PWA) */
(function () {
  if ('serviceWorker' in navigator && window.isSecureContext) {
    window.addEventListener('load', () => { navigator.serviceWorker.register('/sw.js').catch(() => { }); });
  }
  window.addEventListener('beforeinstallprompt', e => { e.preventDefault(); App.installPrompt = e; });
})();

const NTFY_APPS = {
  android: 'https://play.google.com/store/apps/details?id=io.heckel.ntfy',
  fdroid: 'https://f-droid.org/packages/io.heckel.ntfy/',
  ios: 'https://apps.apple.com/app/ntfy/id1625396347'
};
function copyBtn(val, label) { return '<button class="btn sm" data-copy="' + esc(val) + '">' + icon('clip', 14) + esc(label || T('نسخ')) + '</button>'; }
function bindCopy(root) {
  $$('[data-copy]', root).forEach(b => b.onclick = () => {
    const v = b.dataset.copy;
    const done = () => toast(T('تم النسخ'));
    try { navigator.clipboard.writeText(v).then(done, () => { prompt(T('انسخ النص'), v); }); } catch (e) { prompt(T('انسخ النص'), v); }
  });
}

async function phoneAlerts() {
  let d;
  try { d = await GET('/api/notify/me'); } catch (e) { return toastErr(e); }
  const kindLabel = k => App.lang === 'en' ? k.label_en : k.label;
  const render = () => {
    if (!d.enabled) {
      return '<div class="alert warn">' + T('تنبيهات الهاتف غير مفعّلة على الخادم بعد. اطلب من مدير النظام تفعيلها من الإعدادات.') + '</div>' + installBlock();
    }
    let h = '';
    if (d.subscribed) {
      h += '<div class="alert ok">' + T('اشترك بهذه القناة في تطبيق ntfy على هاتفك:') + '</div>' +
        infoGrid([[T('الخادم'), '<code class="ltr" style="user-select:all">' + esc(d.server) + '</code> ' + copyBtn(d.server), true],
          [T('القناة (سرية)'), '<code class="ltr" style="user-select:all">' + esc(d.topic) + '</code> ' + copyBtn(d.topic), true]]) +
        '<ol class="small" style="line-height:1.9;margin:10px 0">' +
        '<li>' + T('ثبّت تطبيق ntfy:') + ' <a href="' + NTFY_APPS.android + '" target="_blank" rel="noopener">Android</a> · <a href="' + NTFY_APPS.fdroid + '" target="_blank" rel="noopener">F-Droid</a> · <a href="' + NTFY_APPS.ios + '" target="_blank" rel="noopener">iPhone</a></li>' +
        '<li>' + T('اضغط + (Subscribe to topic)، والصق القناة.') + '</li>' +
        (d.server !== 'https://ntfy.sh' ? '<li>' + T('فعّل «Use another server» والصق عنوان الخادم.') + '</li>' : '') +
        '<li>' + T('على Android فعّل «Instant delivery» لتصل التنبيهات فوراً والتطبيق مغلق.') + '</li>' +
        '<li>' + T('اضغط «إرسال تنبيه تجريبي» بالأسفل للتأكد.') + '</li></ol>' +
        '<p class="hint">' + T('لا تشارك القناة مع أحد: من يعرفها يستلم تنبيهاتك. إن انكشفت اضغط «تغيير القناة» واشترك من جديد.') + '</p>';
    } else {
      h += '<p>' + T('تصلك على هاتفك تنبيهات بما يخص عملك فقط، حتى والتطبيق مغلق، عبر تطبيق ntfy المجاني (Android و iPhone). الرسائل لا تحتوي أسعاراً أو تكاليف.') + '</p>';
    }
    h += '<h4 style="margin:14px 0 6px">' + T('ما الذي تريد أن يصلك؟') + '</h4><div class="form-grid">' +
      d.available.map(k => '<div class="fld span-all" style="margin:0"><label class="check"><input type="checkbox" data-k="' + k.key + '"' + (d.kinds.includes(k.key) || (!d.subscribed && k.key !== 'daily') ? ' checked' : '') + '> ' + esc(kindLabel(k)) + '</label></div>').join('') + '</div>' +
      '<div class="form-grid" style="margin-top:10px">' +
      fieldHTML({ key: 'quiet_from', label: T('ساعات الهدوء: من'), type: 'time', hint: T('لا تصل إلا تنبيهات النظام الحرجة') }, d.quiet_from) +
      fieldHTML({ key: 'quiet_to', label: T('إلى'), type: 'time' }, d.quiet_to) +
      fieldHTML({ key: 'lang', label: T('لغة الرسائل'), type: 'select', options: [{ v: 'ar', l: 'العربية' }, { v: 'en', l: 'English' }] }, d.lang) +
      (d.subscribed ? fieldHTML({ key: 'active', label: T('التنبيهات مفعّلة لي'), type: 'checkbox' }, d.active ? 1 : 0) : '') + '</div>' +
      installBlock();
    return h;
  };
  const m = modal({ title: T('التنبيهات على الهاتف'), body: render(), size: 'md', noFocus: true, actions: [] });
  const foot = document.createElement('div'); foot.className = 'mf'; m.el.querySelector('.modal').appendChild(foot);
  const draw = () => {
    m.body.innerHTML = render(); bindCopy(m.body); bindInstall(m.body);
    foot.innerHTML = !d.enabled ? '' : btn(d.subscribed ? T('حفظ') : T('تفعيل التنبيهات لي'), 'check', 'id="nt-save"', 'primary') +
      (d.subscribed ? btn(T('إرسال تنبيه تجريبي'), 'bell', 'id="nt-test"') + btn(T('تغيير القناة'), 'recycle', 'id="nt-reset"') : '');
    const save = $('#nt-save', foot);
    if (save) save.onclick = async () => {
      const body = { kinds: $$('[data-k]', m.body).filter(x => x.checked).map(x => x.dataset.k), quiet_from: $('[name=quiet_from]', m.body).value, quiet_to: $('[name=quiet_to]', m.body).value, lang: $('[name=lang]', m.body).value };
      const act = $('[name=active]', m.body); if (act) body.active = act.checked ? 1 : 0;
      try { const first = !d.subscribed; d = await POST('/api/notify/me', body); toast(first ? T('تم التفعيل — اشترك الآن بالقناة في تطبيق ntfy') : T('تم الحفظ')); draw(); } catch (e) { toastErr(e); }
    };
    const tst = $('#nt-test', foot);
    if (tst) tst.onclick = async () => { tst.disabled = true; try { await POST('/api/notify/me/test', {}); toast(T('أُرسل التنبيه التجريبي — تحقق من هاتفك')); } catch (e) { toastErr(e); } tst.disabled = false; };
    const rst = $('#nt-reset', foot);
    if (rst) rst.onclick = async () => { if (!await confirmBox(T('تغيير القناة؟ ستتوقف التنبيهات على الهاتف حتى تشترك بالقناة الجديدة.'))) return; try { d = await POST('/api/notify/me/reset', {}); draw(); } catch (e) { toastErr(e); } };
  };
  draw();
}

function installBlock() {
  const standalone = window.matchMedia && window.matchMedia('(display-mode: standalone)').matches;
  if (standalone) return '';
  const ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
  return '<details style="margin-top:14px"><summary class="muted">' + icon('monitor', 14) + ' ' + T('إضافة النظام إلى الشاشة الرئيسية كتطبيق') + '</summary><div class="small" style="line-height:1.9;margin-top:6px">' +
    (App.installPrompt ? btn(T('تثبيت التطبيق'), 'dl', 'id="pwa-inst"', 'primary') :
      ios ? T('في Safari: زر المشاركة ثم «إضافة إلى الشاشة الرئيسية».') : T('في Chrome: القائمة ⋮ ثم «إضافة إلى الشاشة الرئيسية» أو «تثبيت التطبيق».')) +
    (window.isSecureContext ? '' : '<div class="hint">' + T('للتثبيت الكامل كتطبيق يلزم رابط آمن https (مثل Tailscale)؛ على الشبكة المحلية يُضاف كاختصار يفتح المتصفح.') + '</div>') +
    '</div></details>';
}
function bindInstall(root) {
  const b = $('#pwa-inst', root);
  if (b) b.onclick = async () => { try { App.installPrompt.prompt(); await App.installPrompt.userChoice; App.installPrompt = null; } catch (e) { } };
}

async function notifyAdminCard(el) {
  const s = await GET('/api/notify/settings');
  const st = s.state || {};
  const f = [
    { key: 'ntfy_enabled', label: T('تفعيل تنبيهات الهاتف'), type: 'checkbox' },
    { key: 'ntfy_server', label: T('خادم ntfy'), ltr: true, hint: T('https://ntfy.sh مجاني ولا يحتاج إعداداً. للخصوصية الكاملة شغّل خادم ntfy داخل المشروع وضع عنوانه هنا.') },
    { key: 'ntfy_token', label: T('رمز الدخول للخادم (اختياري)') + (s.token_set ? ' ✓' : ''), type: 'password', ph: s.token_set ? T('اتركه فارغاً للإبقاء عليه، أو - لحذفه') : 'tk_...' },
    { key: 'ntfy_public_url', label: T('رابط فتح النظام من الرسالة (اختياري)'), ltr: true, ph: 'http://100.x.y.z:8080', hint: T('عنوان النظام كما يفتحه الهاتف (عنوان الشبكة أو Tailscale). عند الضغط على التنبيه تفتح الصفحة المعنية.') },
    { key: 'ntfy_interval_min', label: T('الفحص كل (دقيقة)'), type: 'number', min: 5 },
    { key: 'ntfy_daily_hour', label: T('ساعة الملخص اليومي (0–23)'), type: 'number', min: 0 },
    { key: 'ntfy_pm_ahead', label: T('تنبيه الصيانة قبل موعدها بـ (ساعة)'), type: 'number', min: 0, hint: T('مع حالة توفر الفلاتر والمواد في الرسالة') },
    { key: 'ntfy_meter_days', label: T('تنبيه إن لم يُحدَّث العداد خلال (يوم)'), type: 'number', min: 1 },
    { key: 'ntfy_sos_days', label: T('تنبيه عينات الزيت بعد (يوم)'), type: 'number', min: 1, hint: T('نتيجة لم تُدخل، أو صيانة لم تُسجَّل بعدها عينة') },
    { key: 'ntfy_inv_days', label: T('تنبيه الاستلام بلا فاتورة بعد (يوم)'), type: 'number', min: 1 }];
  const info = infoGrid([[T('المشتركون'), numf(s.subscribers || 0)], [T('آخر فحص'), st.last_run || '—'], [T('رسائل أُرسلت منذ التشغيل'), numf(st.sent || 0)]].concat(st.last_error ? [[T('آخر خطأ'), '<span class="bad-ink">' + esc(st.last_error) + '</span>', true]] : []));
  el.innerHTML = card(T('تنبيهات الهاتف (ntfy)'), '<p>' + T('ترسل تنبيهات تصل للهاتف والتطبيق مغلق، كل مستخدم حسب صلاحياته. يحتاج الجهاز الرئيسي اتصالاً بالإنترنت (Starlink يكفي) عند استخدام ntfy.sh.') + '</p>' +
    formHTML(f, s) + info +
    '<div class="actions" style="margin-top:12px">' + btn(T('حفظ'), 'check', 'id="nt-asave"', 'primary') + btn(T('فحص وإرسال الآن'), 'bell', 'id="nt-run"') + btn(T('تنبيهاتي على الهاتف'), 'bell', 'id="nt-mine"') + '</div>' +
    '<p class="hint">' + T('iPhone مع خادم داخلي: فعّل في إعداد الخادم upstream-base-url = https://ntfy.sh ليصل التنبيه والتطبيق مغلق (يمر إشعار فارغ فقط عبر ntfy.sh، والمحتوى يبقى عندك).') + '</p>');
  $('#nt-asave', el).onclick = async () => { try { await POST('/api/notify/settings', readForm(el, f)); toast(T('تم الحفظ')); notifyAdminCard(el); } catch (e) { toastErr(e); } };
  $('#nt-run', el).onclick = async () => { try { const r = await POST('/api/notify/run', {}); toast(T('أُرسلت {0} رسالة', r.sent_now)); notifyAdminCard(el); } catch (e) { toastErr(e); } };
  $('#nt-mine', el).onclick = () => phoneAlerts();
}
