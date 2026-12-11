// معاينة «بيئة التدريب»: NODE_PATH=/opt/node22/lib/node_modules node training-preview/shots.js ar|en
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');
const LANG = process.argv[2] || 'ar';
const PORT = LANG === 'ar' ? 8811 : 8812, BASE = 'http://127.0.0.1:' + PORT;
const DIR = __dirname, OUT = path.join(DIR, 'shots'); fs.mkdirSync(OUT, { recursive: true });
const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_trx_'));
const srv = spawn('python3', ['/home/claude/wms/server.py', '--no-browser'], { env: Object.assign({}, process.env, { WMS_DATA: data, WMS_PORT: String(PORT), WMS_HOST: '127.0.0.1' }), stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let errs = 0;
(async () => {
  for (let i = 0; i < 80; i++) { try { if ((await fetch(BASE + '/api/status')).ok) break; } catch (e) { } await sleep(250); }
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-gpu'] });
  const adm = await browser.newContext();
  const api = async (c, m, p, body) => { const r = await c.request.fetch(BASE + p, { method: m, data: body }); const t = await r.text(); try { return JSON.parse(t); } catch (e) { return t; } };
  await api(adm, 'POST', '/api/setup', { full_name: LANG === 'ar' ? 'مدير النظام' : 'System admin', username: 'admin1', password: 'train-admin-123', demo: 1, company_name: 'شركة أركان', company_name_en: 'ARKAN', project_name: 'مشروع الحسا', currency: 'د.أ', currency_decimals: '3' });
  await api(adm, 'POST', '/api/users', { username: 'store.t', full_name: LANG === 'ar' ? 'أمين مستودع (تدريب)' : 'Storekeeper (training)', role: 'storekeeper', password: 'train-pass-123' });
  async function ctxFor(vp) {
    const ctx = await browser.newContext({ viewport: vp, deviceScaleFactor: 2 });
    await ctx.addInitScript(l => { localStorage.setItem('wms_lang', l); }, LANG);
    await ctx.route('**/trx-preview/*', r => { const f = path.join(DIR, path.basename(new URL(r.request().url()).pathname)); r.fulfill({ path: f, contentType: f.endsWith('.css') ? 'text/css' : 'application/javascript' }); });
    const page = await ctx.newPage();
    page.on('pageerror', e => { errs++; console.log('PAGEERROR', e.message); });
    const inject = async () => { await page.addStyleTag({ url: BASE + '/trx-preview/mock.css' }); await page.addScriptTag({ url: BASE + '/trx-preview/mock.js' }); };
    const shot = async n => { await sleep(400); await page.screenshot({ path: path.join(OUT, LANG + '-' + n + '.png') }); console.log('shot', n); };
    const settled = async () => { await page.waitForFunction(() => { const m = document.querySelector('#main'); return m && m.children.length && !m.querySelector('.loading'); }, null, { timeout: 15000 }); await sleep(500); };
    const login = async (u, p) => { await page.goto(BASE + '/'); await page.locator('#lu').fill(u); await page.locator('#lp').fill(p); await page.locator('#login-f button[type=submit]').click(); await page.waitForSelector('#tour-btn', { timeout: 10000 }); await settled(); };
    return { ctx, page, inject, shot, settled, login };
  }
  const D = { width: 1366, height: 768 }, P = { width: 390, height: 844 };
  // 1) الإعدادات: بطاقة بيئة التدريب (مدير النظام)
  let c = await ctxFor(D);
  await c.login('admin1', 'train-admin-123'); await c.page.evaluate(() => { location.hash = '/settings?tab=gn'; }); await c.settled();
  await c.inject(); await c.page.evaluate(() => { const g = document.querySelector('#eid-greet'); if (g) g.remove(); mockSettings(); scrollTo(0, 0); }); await c.shot('1-settings');
  await c.ctx.close();
  // 2) صفحة الدخول في بيئة التدريب
  for (const [vp, n] of [[D, '2-login'], [P, '2-login-phone']]) {
    c = await ctxFor(vp); await c.page.goto(BASE + '/'); await c.page.waitForSelector('#login-f'); await sleep(400);
    await c.inject(); await c.page.evaluate(() => mockLogin()); await c.shot(n); await c.ctx.close();
  }
  // 3) داخل بيئة التدريب: الشريط الأصفر + قائمة الجولات في النظام الحقيقي
  c = await ctxFor(D);
  await c.login('store.t', 'train-pass-123'); await c.page.locator('#tw-later').click().catch(() => { });
  await c.inject(); await c.page.evaluate(() => { const g = document.querySelector('#eid-greet'); if (g) g.remove(); mockApp(); }); await c.shot('3-training-app');
  await c.page.evaluate(() => document.querySelector('.trx-bar').remove());
  await c.page.locator('#tour-btn').click(); await sleep(300); await c.page.evaluate(() => mockMenu()); await c.shot('4-real-menu');
  await c.ctx.close();
  console.log('ERRORS', errs);
  await browser.close(); srv.kill(); process.exit(0);
})().catch(e => { console.error(e); srv.kill(); process.exit(1); });
