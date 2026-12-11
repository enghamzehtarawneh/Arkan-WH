/* صفحة «لا يوجد اتصال»: في ملف مستقل لأن سياسة الحماية (CSP) تمنع أي سكربت داخل الصفحة.
   تفحص الخادم كل 10 ثوانٍ، وتعود للنظام تلقائياً عند عودة الاتصال. */
(function () {
  let busy = false;
  async function check() {
    if (busy) return; busy = true;
    try { await fetch('/api/me', { cache: 'no-store', credentials: 'same-origin' }); location.reload(); }   // أي رد (حتى 401) يعني أن الخادم وصل
    catch (e) { busy = false; }
  }
  document.getElementById('retry').addEventListener('click', check);
  window.addEventListener('online', check);
  setInterval(check, 10000);
})();
