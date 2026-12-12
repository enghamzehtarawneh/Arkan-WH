// لقطات معاينة شاشة «لماذا هذا النظام» — يشغّل النظام الحقيقي (بيانات تجريبية) ويحقن why.js/why.css.
// التشغيل: NODE_PATH=/opt/node22/lib/node_modules node shots.js <مسار wms> ar|en
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');
const WMS = process.argv[2], LANG = process.argv[3] || 'ar';
const PORT = LANG === 'ar' ? 8791 : 8792, BASE = 'http://127.0.0.1:' + PORT;
const DIR = __dirname, OUT = path.join(DIR, 'shots'); fs.mkdirSync(OUT, { recursive: true });
const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_why_'));
const srv = spawn('python3', [path.join(WMS, 'server.py'), '--no-browser'], { env: Object.assign({}, process.env, { WMS_DATA: data, WMS_PORT: String(PORT), WMS_HOST: '127.0.0.1' }), stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let errs = 0;
(async () => {
  for (let i = 0; i < 80; i++) { try { if ((await fetch(BASE + '/api/status')).ok) break; } catch (e) { } await sleep(250); }
  const browser = await chromium.launch({ args: ['--no-sandbox'] });
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 768 }, deviceScaleFactor: 2 });
  await ctx.addInitScript(l => { localStorage.setItem('wms_lang', l); }, LANG);
  await ctx.route('**/why-preview/*', r => { const f = path.join(DIR, path.basename(new URL(r.request().url()).pathname)); r.fulfill({ path: f, contentType: f.endsWith('.css') ? 'text/css' : 'application/javascript' }); });
  const page = await ctx.newPage();
  page.on('console', m => { if (m.type() === 'error') { errs++; console.log('CONSOLE', m.text()); } });
  page.on('pageerror', e => { errs++; console.log('PAGEERROR', e.message); });
  const api = async (m, p, body) => { const r = await ctx.request.fetch(BASE + p, { method: m, data: body }); const t = await r.text(); try { return JSON.parse(t); } catch (e) { return t; } };
  await api('POST', '/api/setup', { full_name: 'مدير النظام', username: 'admin1', password: 'train-admin-123', demo: 1, company_name: 'شركة أركان', company_name_en: 'ARKAN', project_name: 'مشروع الحسا', currency: 'د.أ', currency_decimals: '3' });
  const users = [['store', 'storekeeper', 'أمين المستودع (تدريب)'], ['mech', 'mech_engineer', 'مهندس الميكانيك (تدريب)'], ['mgr', 'maint_manager', 'مدير الصيانة (تدريب)']];
  for (const u of users) await api('POST', '/api/users', { username: u[0] + 't', full_name: u[2], role: u[1], password: 'train-' + u[0] + '-123' });
  const settled = async () => { await page.waitForFunction(() => { const m = document.querySelector('#main'); return m && m.children.length && !m.querySelector('.loading'); }, null, { timeout: 15000 }); await sleep(400); };
  const shot = async (n, full) => { await sleep(300); const vp = page.viewportSize(); if (full) { const h = await page.evaluate(() => document.documentElement.scrollHeight); await page.setViewportSize({ width: vp.width, height: Math.max(vp.height, h + 70) }); await sleep(300); } await page.screenshot({ path: path.join(OUT, LANG + '-' + n + '.png') }); if (full) await page.setViewportSize(vp); console.log('shot', n); };
  const login = async (u, p) => { await api('POST', '/api/logout', {}); await api('POST', '/api/login', { username: u, password: p }); await api('PUT', '/api/me/prefs/tours', { data: { seen: 1, done: {} } }); await page.goto(BASE + '/'); await settled();
    await page.addStyleTag({ url: BASE + '/why-preview/why.css' }); await page.addScriptTag({ url: BASE + '/why-preview/why.js' }); await page.evaluate(() => { buildShell(); }); };
  const go = async h => { await page.evaluate(x => { location.hash = x; }, h); await sleep(150); await settled(); await page.evaluate(() => scrollTo(0, 0)); };

  for (const u of users) {
    await page.setViewportSize({ width: 1366, height: 768 });
    await login(u[0] + 't', 'train-' + u[0] + '-123');
    await go('/why'); await shot('d-' + u[0] + '-1-me', true);
    if (u[0] === 'store') { await page.locator('[data-wt=all]').click(); await sleep(300); await shot('d-store-2-all', true); await page.locator('[data-wt=pb]').click(); await sleep(300); await shot('d-store-3-problems'); }
  }
  await login('admin1', 'train-admin-123'); await go('/why'); await shot('d-admin-1-me', true);
  await page.setViewportSize({ width: 390, height: 844 }); await login('mecht', 'train-mech-123'); await go('/why'); await shot('p-mech-1-me', true);
  await go('/why?tab=all'); await shot('p-mech-2-all');
  console.log('ERRORS', errs);
  await browser.close(); srv.kill(); process.exit(0);
})().catch(e => { console.error(e); srv.kill(); process.exit(1); });
