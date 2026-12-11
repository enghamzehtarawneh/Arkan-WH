const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');
const PORT = 8796, BASE = 'http://127.0.0.1:' + PORT, OUT = '/home/claude/train2/shots';
const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_tr2_'));
const srv = spawn('python3', ['/home/claude/wms/server.py', '--no-browser'], { env: Object.assign({}, process.env, { WMS_DATA: data, WMS_PORT: String(PORT), WMS_HOST: '127.0.0.1' }), stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const log = (...a) => console.log(...a);
(async () => {
  for (let i = 0; i < 80; i++) { try { if ((await fetch(BASE + '/api/status')).ok) break; } catch (e) { } await sleep(250); }
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-gpu'] });
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 768 } });
  await ctx.addInitScript(() => { localStorage.setItem('wms_lang', 'ar'); window.print = () => { }; });
  const page = await ctx.newPage(); page.on('dialog', d => d.dismiss());
  const api = async (m, p, body) => { const r = await ctx.request.fetch(BASE + p, { method: m, data: body }); const t = await r.text(); try { return JSON.parse(t); } catch (e) { return t; } };
  await api('POST', '/api/setup', { full_name: 'مدير النظام', username: 'admin1', password: 'train-admin-123', demo: 1, company_name: 'شركة أركان', company_name_en: 'ARKAN', project_name: 'مشروع الحسا', currency: 'د.أ', currency_decimals: '3' });
  await api('POST', '/api/users', { username: 'trainee', full_name: 'أمين المستودع (تدريب)', role: 'storekeeper', password: 'train-store-123' });
  await api('POST', '/api/logout', {}); await api('POST', '/api/login', { username: 'trainee', password: 'train-store-123' });
  const settled = async () => { await page.waitForFunction(() => { const m = document.querySelector('#main'); return m && m.children.length && !m.querySelector('.loading'); }, null, { timeout: 15000 }); await page.waitForLoadState('networkidle').catch(() => { }); await sleep(350); };
  const nav = async h => { await page.evaluate(x => { location.hash = x; }, h); await sleep(120); await settled(); };
  const shot = async (n, full) => { await page.screenshot({ path: path.join(OUT, n + '.png'), fullPage: !!full }); log('shot', n); };
  const pick = async (c, text) => { const inp = page.locator(c + ' input').first(); await inp.fill(''); await inp.type(text, { delay: 20 }); const it = page.locator(c + ' .ac-list:not(.hidden) div[data-i]').first(); await it.waitFor({ timeout: 6000 }); await sleep(200); await it.dispatchEvent('mousedown'); await sleep(350); };
  const top = () => page.locator('#modals .overlay').last();
  const saveV = async () => { await page.locator('#v-save').click(); try { await page.waitForFunction(() => /#\/vouchers\/\d+/.test(location.hash), null, { timeout: 8000 }); await settled(); return await page.evaluate(() => location.hash); } catch (e) { log('ERR', await page.locator('#v-err').textContent().catch(() => '?')); return null; } };
  const step = async (n, f) => { try { await f(); } catch (e) { log('FAIL', n, e.message.split('\n')[0]); await shot('FAIL-' + n); } };
  await page.goto(BASE + '/'); await settled();
  await shot('00-dashboard');
  const vinfo = async h => { const v = await api('GET', '/api/' + h.replace(/^#\//, '').replace(/\?.*/, '')); const vv = v.voucher || v; return JSON.stringify({ no: vv.no, total: vv.total, status: vv.status, machine: vv.machine_code, recv: vv.receiver_name, lines: (v.lines || []).map(l => [l.part_no, l.qty, l.unit_cost, l.total]) }); };
  const itemQ = async q => { const r = await api('GET', '/api/items?q=' + encodeURIComponent(q)); const rows = Array.isArray(r) ? r : r.rows; return rows[0]; };
  // A: issue then return
  await step('ret', async () => {
    let it = await itemQ('1R-0750'); log('1R-0750 before', it.qty, it.name);
    await nav('/vouchers/new/OUT'); await pick('#v-mach', '992G'); await page.locator('#v-emp input').fill('سائق اللودر');
    await pick('#v-scan', '1R-0750'); await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').fill('2'); await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').dispatchEvent('input'); await sleep(400);
    let h = await saveV(); log('OUT', await vinfo(h));
    await nav('/vouchers/new/RET'); await shot('a1-ret-empty');
    await pick('#v-mach', '992G'); await page.locator('#v-issued [data-add]').first().waitFor(); await shot('a2-ret-issued');
    await page.locator('#v-issued [data-add]').first().click(); await sleep(300);
    const q = page.locator('#v-lines tr[data-i="0"] [data-f="qty"]'); await q.fill('1'); await q.dispatchEvent('input'); await sleep(300);
    await shot('a3-ret-lines');
    h = await saveV(); log('RET', await vinfo(h)); await shot('a4-ret-saved');
    it = await itemQ('1R-0750'); log('1R-0750 after', it.qty);
  });
  // B: oil barrel to point
  await step('oil', async () => {
    const r = await api('GET', '/api/items?limit=400'); const rows = Array.isArray(r) ? r : r.rows;
    const oils = rows.filter(x => /زيت|شحم|سائل/.test(x.name) && !/فلتر/.test(x.name)); log('oil items', JSON.stringify(oils.slice(0, 6).map(x => [x.part_no, x.name, x.unit, x.qty])));
    await nav('/vouchers/new/OUT'); await page.locator('input[name="v-dest"][value="p"]').check(); await sleep(300);
    log('points', await page.locator('#v-pt').evaluate(s => [...s.options].map(o => o.textContent).join(' | ')));
    await page.locator('#v-emp input').fill('عامل نقطة التزويد');
    const o = oils.find(x => x.qty > 0); await pick('#v-scan', o.part_no);
    const q = page.locator('#v-lines tr[data-i="0"] [data-f="qty"]'); await q.fill('1'); await q.dispatchEvent('input'); await sleep(300);
    await shot('b1-oil-point');
    const h = await saveV(); log('OIL', h && await vinfo(h)); if (h) await shot('b2-oil-saved');
  });
  // C: PR
  await step('pr', async () => {
    await nav('/prs/new'); await shot('c1-pr-empty');
    await pick('#p-m', 'D9R-01'); await pick('#p-scan', '1R-0716'); await sleep(800);
    await page.locator('#p-purpose').fill('صيانة 500 ساعة'); await page.locator('#p-title').fill('Filter').catch(() => { });
    await shot('c2-pr-filled');
    await page.locator('#p-save').click(); await page.waitForFunction(() => /^#\/prs\/\d+$/.test(location.hash), null, { timeout: 8000 }); await settled();
    log('PR', await page.locator('.page-head h1').textContent(), '|', await page.locator('.page-head').textContent()); await shot('c3-pr-saved');
    log('PR approve btn visible', await page.locator('[data-st="approved"]').count());
  });
  // D: custody
  await step('cus', async () => {
    await nav('/custody'); await shot('d0-custody');
    await nav('/vouchers/new/CUS'); await pick('#v-emp', 'جمال');
    const r = await api('GET', '/api/items?limit=300'); const it = (Array.isArray(r) ? r : r.rows).find(x => x.qty >= 3);
    await pick('#v-scan', it.part_no); log('cus item', it.part_no, it.name);
    await shot('d1-cus-filled');
    const h = await saveV(); log('CUS', h && await vinfo(h)); await shot('d2-cus-saved');
    await page.locator('#vd-cr').click(); await sleep(500); await shot('d3-cur-modal');
    log('CUR modal', (await top().textContent()).slice(0, 300));
    await top().locator('.mf .btn.primary').click(); await settled(); log('CUR', await page.locator('h1').textContent()); await shot('d4-cur-saved');
  });
  // E: stocktake
  await step('st', async () => {
    await nav('/stocktakes'); await page.locator('#st-add').click(); await sleep(400);
    await top().locator('[name="location"]').fill('A-01'); await shot('e1-st-new');
    await top().locator('.mf .btn.primary').click(); await page.waitForFunction(() => /#\/stocktakes\/\d+/.test(location.hash), null, { timeout: 8000 }); await settled();
    await shot('e2-st-sheet');
    const inps = page.locator('#sd-tbl [data-c]'); log('st lines', await inps.count());
    await inps.nth(0).fill('39'); await inps.nth(0).dispatchEvent('change'); await sleep(200);
    await page.locator('#sd-save').click(); await sleep(800); await settled();
    await page.locator('#sd-diff').check().catch(() => { }); await sleep(400); await shot('e3-st-diff');
    log('st approve btn', await page.locator('#sd-ap').count(), '| head', await page.locator('.page-head').textContent());
  });
  // F: used part
  await step('used', async () => {
    await nav('/used'); await shot('f1-used'); await page.locator('#u-add').click(); await sleep(400);
    log('used form fields', await top().evaluate(o => [...o.querySelectorAll('[name]')].map(e => e.name + ':' + (e.closest('.fld') && e.closest('.fld').querySelector('label') ? e.closest('.fld').querySelector('label').textContent : '')).join(' | ')));
    const f = { part_no: '10R-0001', description: 'دينمو 24 فولت', serials: 'ALT-TR-1', machine_code: '777D-03', hour_meter: '12000', reason: 'لا يشحن', person: 'فني الكهرباء', condition: 'repair' };
    for (const [k, v] of Object.entries(f)) { const el = top().locator('[name="' + k + '"]').first(); if (await el.count()) { const tg = await el.evaluate(e => e.tagName); if (tg === 'SELECT') await el.selectOption(v); else await el.fill(v); } }
    await shot('f2-used-form');
    await top().locator('.mf .btn.primary').click(); await sleep(800); await settled(); await shot('f3-used-list');
  });
  // phone dashboard
  await page.setViewportSize({ width: 375, height: 812 }); await nav('/dashboard'); await shot('g1-phone-dashboard');
  await browser.close(); srv.kill();
})().catch(e => { console.error(e); srv.kill(); process.exit(1); });
