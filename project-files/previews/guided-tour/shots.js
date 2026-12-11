// لقطات معاينة الجولة التعليمية — يشغّل النظام الحقيقي (بيانات تجريبية) ويحقن tour.js/tour.css من مجلد المعاينة.
// التشغيل: NODE_PATH=/opt/node22/lib/node_modules node tour-preview/shots.js ar|en
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');
const LANG = process.argv[2] || 'ar';
const PORT = LANG === 'ar' ? 8797 : 8798, BASE = 'http://127.0.0.1:' + PORT;
const DIR = __dirname, OUT = path.join(DIR, 'shots'); fs.mkdirSync(OUT, { recursive: true });
const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_tour_'));
const srv = spawn('python3', ['/home/claude/wms/server.py', '--no-browser'], { env: Object.assign({}, process.env, { WMS_DATA: data, WMS_PORT: String(PORT), WMS_HOST: '127.0.0.1' }), stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const log = (...a) => console.log(...a);
let errs = 0;
(async () => {
  for (let i = 0; i < 80; i++) { try { if ((await fetch(BASE + '/api/status')).ok) break; } catch (e) { } await sleep(250); }
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-gpu'] });
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 768 }, deviceScaleFactor: 2 });
  await ctx.addInitScript(l => { localStorage.setItem('wms_lang', l); }, LANG);
  await ctx.route('**/tour-preview/*', r => { const f = path.join(DIR, path.basename(new URL(r.request().url()).pathname)); r.fulfill({ path: f, contentType: f.endsWith('.css') ? 'text/css' : 'application/javascript' }); });
  const page = await ctx.newPage();
  page.on('console', m => { if (m.type() === 'error') { errs++; log('CONSOLE', m.text()); } });
  page.on('pageerror', e => { errs++; log('PAGEERROR', e.message); });
  const api = async (m, p, body) => { const r = await ctx.request.fetch(BASE + p, { method: m, data: body }); const t = await r.text(); try { return JSON.parse(t); } catch (e) { return t; } };
  await api('POST', '/api/setup', { full_name: 'مدير النظام', username: 'admin1', password: 'train-admin-123', demo: 1, company_name: 'شركة أركان', company_name_en: 'ARKAN', project_name: 'مشروع الحسا', currency: 'د.أ', currency_decimals: '3' });
  await api('POST', '/api/users', { username: 'trainee', full_name: LANG === 'ar' ? 'أمين المستودع (تدريب)' : 'Trainee storekeeper', role: 'storekeeper', password: 'train-store-123' });
  await api('POST', '/api/logout', {});
  log('login', JSON.stringify(await api('POST', '/api/login', { username: 'trainee', password: 'train-store-123' })).slice(0, 80));
  const settled = async () => { await page.waitForFunction(() => { const m = document.querySelector('#main'); return m && m.children.length && !m.querySelector('.loading'); }, null, { timeout: 15000 }); await page.waitForLoadState('networkidle').catch(() => { }); await sleep(350); };
  const nav = async h => { await page.evaluate(x => { location.hash = x; }, h); await sleep(100); await settled(); };
  const shot = async n => { await sleep(350); await page.screenshot({ path: path.join(OUT, LANG + '-' + n + '.png') }); log('shot', n); };
  const pick = async (c, text) => { const inp = page.locator(c + ' input').first(); await inp.fill(''); await inp.type(text, { delay: 20 }); const it = page.locator(c + ' .ac-list:not(.hidden) div[data-i]').first(); await it.waitFor({ timeout: 6000 }); await sleep(200); return it; };
  const next = async () => { await page.locator('#tour-pop [data-tp=next]').click(); await sleep(400); };
  const inject = async () => { await page.addStyleTag({ url: BASE + '/tour-preview/tour.css' }); await page.addScriptTag({ url: BASE + '/tour-preview/tour.js' }); await page.evaluate(() => tourInit()); };

  // ===== سطح المكتب
  await page.goto(BASE + '/'); await settled(); await inject();
  await page.evaluate(() => tourWelcome()); await shot('d1-welcome');
  await page.locator('#tw-later').click(); await sleep(200);
  await page.locator('#tour-btn').click(); log('MENU', await page.evaluate(() => { const b = document.querySelector('.tm-it'); const cs = getComputedStyle(b); return [b.offsetHeight, cs.padding, cs.minHeight, cs.lineHeight, cs.fontSize, [...b.querySelectorAll('*')].map(x => x.tagName + ':' + x.offsetHeight + ':' + getComputedStyle(x).margin).join(' ')].join(' | '); })); await shot('d2-menu');
  await page.locator('#tour-menu [data-tour=out]').click(); await settled(); await shot('d3-intro');
  await next(); await shot('d4-dest');
  await next(); await shot('d5-machine-try');
  const m = await pick('#v-mach', '992G'); await m.dispatchEvent('mousedown'); await sleep(900); await shot('d6-machine-done');
  await next(); await page.locator('#v-emp input').fill(LANG === 'ar' ? 'سائق اللودر' : 'Loader driver'); await shot('d7-receiver');
  await next(); await next(); // العداد ثم المواد
  const it = await pick('#v-scan', '1R-0716'); await it.dispatchEvent('mousedown'); await sleep(500);
  await shot('d8-scan');
  await next(); await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').fill('2'); await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').dispatchEvent('input'); await sleep(600);
  await page.evaluate(() => tourPlace()); await shot('d9-qty');
  await next(); await shot('d10-save');
  await next(); await shot('d11-done');
  await page.locator('#tour-pop [data-tp=next]').click(); await sleep(200);
  log('done saved', await page.evaluate(() => JSON.stringify(tourDone())), 'voucher hash', await page.evaluate(() => location.hash));
  await page.locator('#tour-btn').click(); await page.locator('#tm-train').check(); await sleep(300);
  await page.evaluate(() => tourMenuClose()); await nav('/dashboard'); await page.evaluate(() => scrollTo(0, 0)); await shot('d12-training');
  await page.evaluate(() => { tourMenuClose(); tourTraining(false); });

  // ===== الهاتف
  await page.setViewportSize({ width: 390, height: 844 }); await nav('/dashboard'); await sleep(300);
  await page.evaluate(() => { localStorage.removeItem(tourKey() + '_seen'); tourWelcome(); }); await shot('p1-welcome');
  await page.locator('#tw-later').click(); await sleep(200);
  await page.locator('#tour-btn').click(); await shot('p2-menu');
  await page.locator('#tour-menu [data-tour=out]').click(); await settled(); await shot('p3-intro');
  await next(); await next(); await shot('p4-machine');
  const m2 = await pick('#v-mach', '992G'); await m2.dispatchEvent('mousedown'); await sleep(900);
  await next(); await page.locator('#v-emp input').fill(LANG === 'ar' ? 'سائق اللودر' : 'Loader driver');
  await next(); await next();
  const it2 = await pick('#v-scan', '1R-0716'); await it2.dispatchEvent('mousedown'); await sleep(500);
  await next(); await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').fill('2'); await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').dispatchEvent('input'); await sleep(600);
  await page.evaluate(() => tourPlace()); await shot('p5-qty');
  await next(); await shot('p6-save');
  await next(); await shot('p7-done');
  log('ERRORS', errs);
  await browser.close(); srv.kill(); process.exit(0);
})().catch(async e => { console.error(e); srv.kill(); process.exit(1); });
