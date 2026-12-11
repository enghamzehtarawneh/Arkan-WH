const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');
const PORT = 8795, BASE = 'http://127.0.0.1:' + PORT, OUT = '/home/claude/train/shots';
const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_tr_'));
const srv = spawn('python3', ['/home/claude/wms/server.py', '--no-browser'], { env: Object.assign({}, process.env, { WMS_DATA: data, WMS_PORT: String(PORT), WMS_HOST: '127.0.0.1' }), stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const log = (...a) => console.log(...a);
(async () => {
  for (let i = 0; i < 80; i++) { try { if ((await fetch(BASE + '/api/status')).ok) break; } catch (e) { } await sleep(250); }
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-gpu'] });
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 768 } });
  await ctx.addInitScript(() => { localStorage.setItem('wms_lang', 'ar'); });
  const page = await ctx.newPage();
  const api = async (m, p, body) => { const r = await ctx.request.fetch(BASE + p, { method: m, data: body }); const t = await r.text(); try { return JSON.parse(t); } catch (e) { return t; } };
  log('setup', JSON.stringify(await api('POST', '/api/setup', { full_name: 'مدير النظام', username: 'admin1', password: 'train-admin-123', demo: 1, company_name: 'شركة أركان', company_name_en: 'ARKAN', project_name: 'مشروع الحسا', currency: 'د.أ', currency_decimals: '3' })).slice(0, 200));
  log('user', JSON.stringify(await api('POST', '/api/users', { username: 'trainee', full_name: 'أمين المستودع (تدريب)', role: 'storekeeper', password: 'train-store-123' })));
  await api('POST', '/api/logout', {});
  log('login', JSON.stringify(await api('POST', '/api/login', { username: 'trainee', password: 'train-store-123' })).slice(0, 200));
  const settled = async () => { await page.waitForFunction(() => { const m = document.querySelector('#main'); return m && m.children.length && !m.querySelector('.loading'); }, null, { timeout: 15000 }); await page.waitForLoadState('networkidle').catch(() => { }); await sleep(300); };
  const nav = async h => { await page.evaluate(x => { location.hash = x; }, h); await sleep(100); await settled(); };
  const shot = async n => { await page.screenshot({ path: path.join(OUT, n + '.png') }); log('shot', n); };
  const pick = async (c, text) => { const inp = page.locator(c + ' input').first(); await inp.fill(''); await inp.type(text, { delay: 20 }); const it = page.locator(c + ' .ac-list:not(.hidden) div[data-i]').first(); await it.waitFor({ timeout: 6000 }); await sleep(200); return it; };
  await page.goto(BASE + '/'); await settled();
  const item = (await api('GET', '/api/items?q=1R-0716'))[0] || (await api('GET', '/api/items?q=1R-0716')).rows[0];
  log('item before', JSON.stringify({ id: item.id, pn: item.part_no, name: item.name, qty: item.qty, avg: item.avg_cost }));
  // Task 1: IN
  await nav('/vouchers/new/IN'); await shot('t1-01-empty');
  await page.locator('#v-sup').selectOption({ index: 1 }); await page.locator('#v-inv').fill('TR-1001'); await page.locator('#v-invd').fill('2026-12-10');
  await shot('t1-02-header');
  const it = await pick('#v-scan', '1R-0716'); await shot('t1-03-search'); await it.dispatchEvent('mousedown'); await sleep(400);
  await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').fill('10'); await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').dispatchEvent('input');
  await page.locator('#v-lines tr[data-i="0"] [data-f="unit_cost"]').fill('12.5'); await page.locator('#v-lines tr[data-i="0"] [data-f="unit_cost"]').dispatchEvent('input'); await sleep(300);
  await shot('t1-04-lines');
  await page.locator('#v-save').click(); await page.waitForFunction(() => /#\/vouchers\/\d+/.test(location.hash), null, { timeout: 8000 }); await settled();
  await shot('t1-05-saved');
  const vin = await page.evaluate(() => location.hash); log('IN voucher', vin, JSON.stringify(await api('GET', '/api/' + vin.slice(2))).slice(0, 600));
  const after = (await api('GET', '/api/items/' + item.id)); log('item after IN', JSON.stringify(after.item || after).slice(0, 300));
  // error: save without lines
  await nav('/vouchers/new/IN'); await page.locator('#v-save').click(); await sleep(800); log('IN empty err', await page.locator('#v-err').textContent().catch(() => '')); await shot('t1-06-err-empty');
  // Task 2: OUT
  await nav('/vouchers/new/OUT'); await shot('t2-01-empty');
  let m = await pick('#v-mach', '992G'); await shot('t2-02-machine'); await m.dispatchEvent('mousedown'); await sleep(300);
  await page.locator('#v-emp input').fill('سائق اللودر'); await sleep(200);
  const it2 = await pick('#v-scan', '1R-0716'); await it2.dispatchEvent('mousedown'); await sleep(400);
  await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').fill('2'); await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').dispatchEvent('input'); await sleep(500);
  await shot('t2-03-lines');
  await page.locator('#v-save').click(); await page.waitForFunction(() => /#\/vouchers\/\d+/.test(location.hash), null, { timeout: 8000 }).catch(async e => log('OUT save err', await page.locator('#v-err').textContent())); await settled();
  await shot('t2-04-saved');
  const vout = await page.evaluate(() => location.hash); log('OUT voucher', vout, JSON.stringify(await api('GET', '/api/' + vout.slice(2))).slice(0, 900));
  // error: too much qty
  await nav('/vouchers/new/OUT'); m = await pick('#v-mach', '992G'); await m.dispatchEvent('mousedown'); await sleep(300); await page.locator('#v-emp input').fill('سائق اللودر');
  const it3 = await pick('#v-scan', '1R-0716'); await it3.dispatchEvent('mousedown'); await sleep(400);
  await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').fill('5000'); await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').dispatchEvent('input'); await sleep(700);
  await page.locator('#v-save').click(); await sleep(900); log('OUT short err', await page.locator('#v-err').textContent()); await shot('t2-05-err-short');
  // item card
  await nav('/card?item=' + item.id); await shot('t2-06-card');
  const fin = (await api('GET', '/api/items/' + item.id)); log('item final', JSON.stringify(fin.item || fin).slice(0, 300));
  // phone
  await page.setViewportSize({ width: 375, height: 812 }); await nav('/vouchers/new/OUT'); await shot('t2-07-phone');
  await browser.close(); srv.kill();
})().catch(e => { console.error(e); srv.kill(); process.exit(1); });
