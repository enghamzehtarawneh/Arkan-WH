// لقطات الجولات الرئيسية الثلاث من البناء الحقيقي (wms/). التشغيل: NODE_PATH=/opt/node22/lib/node_modules node tour-preview/shots2.js ar|en
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');
const LANG = process.argv[2] || 'ar';
const PORT = LANG === 'ar' ? 8801 : 8802, BASE = 'http://127.0.0.1:' + PORT;
const OUT = path.join(__dirname, 'shots-build'); fs.mkdirSync(OUT, { recursive: true });
const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_tour2_'));
const srv = spawn('python3', ['/home/claude/wms/server.py', '--no-browser'], { env: Object.assign({}, process.env, { WMS_DATA: data, WMS_PORT: String(PORT), WMS_HOST: '127.0.0.1' }), stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const log = (...a) => console.log(...a);
let errs = 0;
const ar = LANG === 'ar';
(async () => {
  for (let i = 0; i < 80; i++) { try { if ((await fetch(BASE + '/api/status')).ok) break; } catch (e) { } await sleep(250); }
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-gpu'] });
  const adm = await browser.newContext();
  const api = async (c, m, p, body) => { const r = await c.request.fetch(BASE + p, { method: m, data: body }); const t = await r.text(); try { return JSON.parse(t); } catch (e) { return t; } };
  await api(adm, 'POST', '/api/setup', { full_name: 'مدير النظام', username: 'admin1', password: 'train-admin-123', demo: 1, company_name: 'شركة أركان', company_name_en: 'ARKAN', project_name: 'مشروع الحسا', currency: 'د.أ', currency_decimals: '3' });
  const U = [['trainee', ar ? 'أمين المستودع (تدريب)' : 'Trainee storekeeper', 'storekeeper'], ['mech', ar ? 'مهندس الميكانيك (تدريب)' : 'Trainee mechanical engineer', 'mech_engineer'], ['mgr', ar ? 'مدير الصيانة (تدريب)' : 'Trainee maintenance manager', 'maint_manager']];
  for (const u of U) log('user', u[0], JSON.stringify(await api(adm, 'POST', '/api/users', { username: u[0], full_name: u[1], role: u[2], password: 'train-pass-123' })).slice(0, 60));
  log('pending PRs', (await api(adm, 'GET', '/api/prs?status=pending')).length);

  async function role(u, vp, tag, fn) {
    const ctx = await browser.newContext({ viewport: vp, deviceScaleFactor: 2 });
    await ctx.addInitScript(l => { localStorage.setItem('wms_lang', l); }, LANG);
    const page = await ctx.newPage();
    page.on('console', m => { if (m.type() === 'error') { errs++; log('CONSOLE', m.text()); } }); page.on('pageerror', e => { errs++; log('PAGEERROR', e.message); });
    await page.goto(BASE + '/'); await page.locator('#lu').fill(u); await page.locator('#lp').fill('train-pass-123'); await page.locator('#login-f button[type=submit]').click();
    await page.waitForSelector('#tour-btn', { timeout: 10000 });
    const shot = async n => { await sleep(400); await page.screenshot({ path: path.join(OUT, LANG + '-' + tag + '-' + n + '.png') }); log('shot', tag, n); };
    const next = async () => { await page.locator('#tour-pop [data-tp=next]').click(); await sleep(450); };
    const pick = async (c, text) => { const inp = page.locator(c + ' input').first(); await inp.fill(''); await inp.type(text, { delay: 20 }); const it = page.locator(c + ' .ac-list:not(.hidden) div[data-i]').first(); await it.waitFor({ timeout: 6000 }); await sleep(200); await it.dispatchEvent('mousedown'); await sleep(700); };
    await fn(page, shot, next, pick);
    await ctx.close();
  }
  const D = { width: 1366, height: 768 }, P = { width: 390, height: 844 };

  // أمين المستودع: الترحيب ثم سند الإخراج
  await role('trainee', D, 'store', async (page, shot, next, pick) => {
    await page.locator('#tour-welcome').waitFor({ timeout: 5000 }); await shot('1-welcome');
    await page.locator('#tw-go').click(); await page.locator('#tour-pop.center').waitFor(); await shot('2-intro');
    await next(); await next(); await pick('#v-mach', '992G'); await shot('3-machine');
    await next(); await next(); await next(); await pick('#v-scan', '1R-0716'); await next();
    await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').fill('2'); await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').dispatchEvent('input'); await sleep(500); await page.evaluate(() => tourPlace()); await shot('4-qty');
    await next(); await next(); await shot('5-done');
  });
  // مهندس الميكانيك: نموذج الزيوت
  await role('mech', D, 'mech', async (page, shot, next, pick) => {
    await page.locator('#tour-welcome').waitFor({ timeout: 5000 }); await shot('1-welcome');
    await page.locator('#tw-go').click(); await page.locator('#tour-pop.center').waitFor(); await shot('2-intro');
    await next(); await shot('3-point');
    await next(); await next(); await pick('#oe-rows tr .oe-m', '992G'); await shot('4-machine');
    await next(); await shot('5-row');
    await next(); await shot('6-save');
  });
  // مدير الصيانة: اعتماد طلب شراء
  await role('mgr', D, 'mgr', async (page, shot, next) => {
    await page.locator('#tour-welcome').waitFor({ timeout: 5000 }); await shot('1-welcome');
    await page.locator('#tw-go').click(); await page.locator('#tour-pop.center').waitFor();
    await next(); await shot('2-chips');
    await next(); await shot('3-list');
    await next(); await sleep(1200); await shot('4-head');
    await next(); await next(); await shot('5-approve');
    await page.locator('#tour-btn').click(); await sleep(300); await shot('6-menu');
  });
  // الهاتف
  await role('mech', P, 'mech-phone', async (page, shot, next, pick) => {
    await page.locator('#tour-btn').click(); await sleep(300); await shot('1-menu');
    await page.locator('#tour-menu [data-tour=oils]').click(); await page.locator('#tour-pop.center').waitFor();
    await next(); await next(); await next(); await shot('2-machine');
  });
  await role('mgr', P, 'mgr-phone', async (page, shot, next) => {
    await page.locator('#tour-btn').click(); await page.locator('#tour-menu [data-tour=pr]').click(); await page.locator('#tour-pop.center').waitFor();
    await next(); await next(); await next(); await sleep(1200); await next(); await next(); await shot('1-approve');
  });
  log('ERRORS', errs);
  await browser.close(); srv.kill(); process.exit(0);
})().catch(async e => { console.error(e); srv.kill(); process.exit(1); });
