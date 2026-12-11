/* اختبار PWA والعمل عند انقطاع الاتصال على الهاتف — node tools/pwatest.js  ← يجب أن يطبع FAIL 0
   يفحص: manifest والأيقونات، ETag/304/gzip، عامل الخدمة وتخزين واجهة التطبيق، شريط «غير متصل»،
   صفحة offline.html وزرّها تحت CSP، وعدم تجاوز عرض الشاشة (375px) في كل صفحات القائمة. */
const { chromium } = require('playwright'); const { spawn } = require('child_process'); const fs = require('fs');
const PORT = 8815, L = 'http://localhost:' + PORT;   // localhost = سياق آمن، فيعمل عامل الخدمة دون https
let ok = 0, fail = 0;
const t = (name, cond, extra) => { if (cond) { ok++; console.log('ok  ', name); } else { fail++; console.log('FAIL', name, extra === undefined ? '' : JSON.stringify(extra)); } };
const get = async (u, o) => { const r = await fetch(u, o); r.body_ = Buffer.from(await r.arrayBuffer()); return r; };
const sleep = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  const VERSION = /VERSION = '([^']+)'/.exec(fs.readFileSync('/home/claude/wms/app/config.py', 'utf8'))[1];
  try { await fetch(L + '/sw.js'); console.log('FAIL port ' + PORT + ' already in use by another server — stop it first'); process.exit(1); } catch (e) { }
  fs.rmSync('/tmp/pwat', { recursive: true, force: true }); fs.mkdirSync('/tmp/pwat');
  const srv = spawn('python3', ['/home/claude/wms/server.py', '--no-browser'], { env: { ...process.env, WMS_DATA: '/tmp/pwat', WMS_PORT: String(PORT), WMS_NOTIFY_DELAY: '9999' } });
  let browser;
  try {
    for (let i = 0; i < 80; i++) { try { if ((await get(L + '/api/me')).status !== 503) break; } catch (e) { } await sleep(250); }   // الخادم جاهز عندما تُنشأ قاعدة البيانات
    let su; for (let i = 0; i < 40; i++) { su = await get(L + '/api/setup', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ full_name: 'Dev', username: 'dev', password: 'dev1234567', demo: 1 }) }); if (su.status !== 503) break; await sleep(250); }
    t('setup demo data', su.status === 200, su.status + ' ' + su.body_.toString().slice(0, 200));

    /* 1) manifest والأيقونات */
    const man = await (await fetch(L + '/manifest.webmanifest')).json();
    t('manifest: name/short_name/start_url/display', man.name && man.short_name && man.start_url && man.display === 'standalone');
    const sizes = man.icons.map(i => i.sizes); t('manifest: icons 192 + 512 + maskable', sizes.includes('192x192') && sizes.includes('512x512') && man.icons.some(i => i.purpose === 'maskable'));
    for (const ic of man.icons) t('icon reachable ' + ic.src, (await get(L + ic.src)).status === 200);

    /* 2) ETag و 304 و gzip */
    const idx = await (await fetch(L + '/index.html')).text();
    const assets = [...idx.matchAll(/(?:src|href)="(\/[^"]+\?v=[^"]+)"/g)].map(m => m[1]);
    t('index: all assets carry ?v=' + VERSION, assets.length > 10 && assets.every(a => a.endsWith('?v=' + VERSION)), assets.filter(a => !a.endsWith(VERSION)));
    const r1 = await fetch(L + '/js/core.js?v=' + VERSION, { headers: { 'Accept-Encoding': 'gzip' } });
    const et = r1.headers.get('etag'); await r1.arrayBuffer();
    t('static: ETag present', !!et);
    t('static: gzip for JS', r1.headers.get('content-encoding') === 'gzip');
    const r2 = await get(L + '/js/core.js?v=' + VERSION, { headers: { 'If-None-Match': et, 'Accept-Encoding': 'gzip' } });
    t('static: If-None-Match → 304', r2.status === 304, r2.status);
    const png = await get(L + '/img/icon-192.png', { headers: { 'Accept-Encoding': 'gzip' } });
    t('static: no gzip for PNG', !png.headers.get('content-encoding'));
    const swTxt = await (await fetch(L + '/sw.js')).text();
    t('sw.js: build number injected', swTxt.includes("'" + VERSION + "'") && !swTxt.includes("'__BUILD__'"));
    const api = await get(L + '/api/me');
    t('api: never cacheable (no-store)', api.headers.get('cache-control') === 'no-store');

    /* 3) الهاتف: عامل الخدمة وتخزين الواجهة */
    browser = await chromium.launch();
    const ctx = await browser.newContext({ viewport: { width: 375, height: 812 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
    const pg = await ctx.newPage();
    const errs = []; pg.on('console', m => { if (m.type() === 'error') errs.push(m.text()); }); pg.on('pageerror', e => errs.push('pageerror: ' + e.message));
    const csp = () => errs.filter(e => /Content Security Policy|Refused to/i.test(e));
    await pg.goto(L + '/'); await pg.waitForTimeout(1200);
    await pg.fill('input[type=text], input[autocomplete=username]', 'dev').catch(() => { }); await pg.fill('input[type=password]', 'dev1234567'); await pg.keyboard.press('Enter');
    await pg.waitForFunction(() => App.user, null, { timeout: 15000 }).catch(async e => { await pg.screenshot({ path: '/tmp/pwa-login.png' }); console.log(errs.slice(0,5)); throw e; });
    await pg.waitForFunction(async () => { const r = await navigator.serviceWorker.getRegistration(); return !!(r && r.active); }, null, { timeout: 15000 }).catch(() => { });
    t('sw: registered and active', await pg.evaluate(async () => { const r = await navigator.serviceWorker.getRegistration(); return !!(r && r.active); }));
    const cached = await pg.evaluate(async v => { const c = await caches.open('arkan-shell-' + v); return (await c.keys()).map(r => new URL(r.url).pathname + new URL(r.url).search); }, VERSION);
    t('sw: shell cache named by build', cached.length > 0, cached.length);
    t('sw: every ?v= asset precached', assets.every(a => cached.includes(a)), assets.filter(a => !cached.includes(a)));
    t('sw: offline page precached', cached.includes('/offline.html') && cached.includes('/js/offline.js'));
    const oldCaches = await pg.evaluate(async v => (await caches.keys()).filter(k => k.startsWith('arkan-shell-') && k !== 'arkan-shell-' + v), VERSION);
    t('sw: no stale shell caches', oldCaches.length === 0, oldCaches);
    let fromNet = 0, fromSW = 0, apiFromSW = 0;
    pg.on('response', r => { const u = new URL(r.url()); if (u.pathname.startsWith('/api/')) { if (r.fromServiceWorker()) apiFromSW++; return; } if (u.search.startsWith('?v=')) { if (r.fromServiceWorker()) fromSW++; else fromNet++; } });
    await pg.reload(); await pg.waitForFunction(() => App.user, null, { timeout: 15000 }); await pg.waitForTimeout(800);
    t('reload: shell served by SW, not network', fromSW >= assets.length && fromNet === 0, { fromSW, fromNet });
    t('reload: API never served from SW cache', apiFromSW === 0, apiFromSW);

    /* 4) انقطاع أثناء العمل: شريط «غير متصل» ثم عودة الاتصال */
    await ctx.setOffline(true);
    await pg.evaluate(() => { location.hash = '#/inventory'; }); await pg.waitForTimeout(1500);
    t('offline: net bar shown', await pg.isVisible('#net-bar'));
    t('offline: net bar text translated/non-empty', ((await pg.textContent('#net-bar')) || '').length > 20);
    t('offline: status indicator turns red', await pg.evaluate(() => !!document.querySelector('#hp.hp-bad')));
    await pg.click('#hp .hp-btn'); await pg.waitForTimeout(200);
    t('offline: status details say server/network', await pg.evaluate(() => document.querySelectorAll('#hp .hp-pop .hp-row').length === 3));
    t('offline: status popover fits 375px', await pg.evaluate(() => { const r = document.querySelector('#hp .hp-pop').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth; }));
    await pg.keyboard.press('Escape');
    await pg.screenshot({ path: '/tmp/pwa-netbar-375.png' });
    await pg.click('#net-bar button'); await pg.waitForTimeout(600);
    t('offline: Retry while still offline keeps the bar', await pg.isVisible('#net-bar'));
    await ctx.setOffline(false); await pg.waitForTimeout(1500);
    t('online: net bar removed automatically', !(await pg.isVisible('#net-bar')));
    t('online: body class cleared', !(await pg.evaluate(() => document.body.classList.contains('net-off'))));
    await pg.waitForFunction(() => !document.querySelector('#hp.hp-bad'), null, { timeout: 5000 }).catch(() => { });
    t('online: status indicator no longer red', await pg.evaluate(() => !!document.querySelector('#hp.hp-ok, #hp.hp-warn')));

    /* 5) فتح النظام وهو مقطوع: صفحة offline.html تعمل تحت CSP */
    await ctx.setOffline(true);
    await pg.reload().catch(() => { }); await pg.waitForTimeout(1200);
    t('offline reload: offline page shown', /No connection/.test(await pg.title()), await pg.title());
    t('offline page: icon loads from cache', await pg.evaluate(() => { const i = document.querySelector('img'); return !!(i && i.complete && i.naturalWidth > 0); }));
    await pg.screenshot({ path: '/tmp/pwa-offline-375.png' });
    await pg.click('#retry'); await pg.waitForTimeout(600);
    t('offline page: Retry while offline stays on page', /No connection/.test(await pg.title()));
    await ctx.setOffline(false); await pg.waitForTimeout(3000);
    t('offline page: returns to the app when the network is back', !/No connection/.test(await pg.title()), await pg.title());
    t('no CSP violations', csp().length === 0, csp().slice(0, 3));

    /* 6) كل صفحات القائمة على 375px: لا تمرير أفقي ولا أخطاء JS */
    await pg.waitForFunction(() => App.user, null, { timeout: 15000 });
    const routes = await pg.evaluate(() => [...new Set([...document.querySelectorAll('#nav a[href^="#/"]')].map(a => a.getAttribute('href')))]);
    t('nav routes found', routes.length >= 10, routes.length);
    const wide = [], jsErr = [];
    for (const r of routes) {
      const before = errs.length;
      await pg.evaluate(h => { location.hash = h; }, r); await pg.waitForTimeout(700);
      const [sw, iw] = await pg.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
      if (sw > iw + 1) wide.push(r + ' ' + sw);
      errs.slice(before).filter(e => /pageerror|TypeError|ReferenceError/.test(e)).forEach(e => jsErr.push(r + ' ' + e));
    }
    t('375px: no horizontal overflow on ' + routes.length + ' routes', wide.length === 0, wide);
    t('375px: no JS errors on routes', jsErr.length === 0, jsErr.slice(0, 3));
  } catch (e) { fail++; console.log('FAIL exception', e.message); }
  finally { if (browser) await browser.close(); srv.kill(); }
  console.log('\nOK ' + ok + ' FAIL ' + fail);
  process.exit(fail ? 1 : 0);
})();
