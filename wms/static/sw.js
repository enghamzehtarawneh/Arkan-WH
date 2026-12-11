/* عامل الخدمة: يجعل النظام قابلاً للتثبيت كتطبيق، ويسرّع الفتح على الهاتف، ويعرض صفحة واضحة عند انقطاع الاتصال.
   - يخزّن «واجهة التطبيق» فقط (ملفات JS و CSS والصور المرقّمة برقم البناء)، ويُحدَّث تلقائياً مع كل إصدار.
   - لا يخزّن أي بيانات: كل طلبات /api/ تذهب للخادم مباشرة حتى لا تظهر أرصدة أو تكاليف قديمة.
   رقم البناء يكتبه الخادم مكان __BUILD__ عند إرسال هذا الملف. */
const BUILD = '__BUILD__';
const CACHE = 'arkan-shell-' + BUILD;
const BASE = ['/offline.html', '/js/offline.js', '/img/icon-192.png', '/img/logo.png', '/manifest.webmanifest'];

/* قائمة ملفات الواجهة تُقرأ من index.html نفسه (كل ما يحمل ?v=) حتى لا تُكتب يدوياً هنا */
async function shellList() {
  const res = await fetch('/index.html', { cache: 'no-cache' });
  const html = await res.text();
  const out = new Set(BASE);
  for (const m of html.matchAll(/(?:src|href)="(\/[^"]+\?v=[^"]+)"/g)) out.add(m[1]);
  return [...out];
}

self.addEventListener('install', e => {
  e.waitUntil(shellList().then(list => caches.open(CACHE).then(c => c.addAll(list))).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(ks => Promise.all(ks.filter(k => k.startsWith('arkan-shell-') && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const r = e.request;
  if (r.method !== 'GET') return;
  const u = new URL(r.url);
  if (u.origin !== self.location.origin || u.pathname.startsWith('/api/')) return;   // البيانات: من الخادم دائماً
  if (r.mode === 'navigate') {
    // الصفحة الرئيسية من الخادم دائماً، وعند الانقطاع تظهر صفحة «لا يوجد اتصال»
    e.respondWith(fetch(r).catch(() => caches.match('/offline.html')));
    return;
  }
  // ملفات الواجهة المرقّمة: من التخزين المؤقت فوراً، وإن لم توجد فمن الخادم
  e.respondWith(caches.open(CACHE).then(c => c.match(r).then(hit => hit || fetch(r).then(res => {
    if (res.ok && u.search.startsWith('?v=' + BUILD)) c.put(r, res.clone());
    return res;
  }))));
});
