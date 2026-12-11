const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');
const PORT = 8797, BASE = 'http://127.0.0.1:' + PORT, OUT = '/home/claude/train3/shots';
const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_tr3_'));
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
  await api('POST', '/api/users', { username: 'mech', full_name: 'مهندس الميكانيك (تدريب)', role: 'mech_engineer', password: 'train-mech-123' });
  // top-up PM kit for first due machine (as admin)
  const due = await api('GET', '/api/pm/due'); const d = due[0]; log('due0', JSON.stringify(d).slice(0, 400));
  const kit0 = await api('GET', '/api/pm/kit/' + d.machine_id + '?level=' + d.next_level); log('kit', JSON.stringify(kit0).slice(0, 400));
  await api('POST', '/api/vouchers', { type: 'IN', supplier_id: 1, invoice_no: 'TOPUP-1', invoice_date: '2026-12-01', lines: kit0.map(i => ({ item_id: i.item_id, qty: i.qty + 5, unit_cost: 10 })) });
  await api('POST', '/api/logout', {}); log('login', JSON.stringify(await api('POST', '/api/login', { username: 'mech', password: 'train-mech-123' })).slice(0, 80));
  const settled = async () => { await page.waitForFunction(() => { const m = document.querySelector('#main'); return m && m.children.length && !m.querySelector('.loading'); }, null, { timeout: 15000 }); await page.waitForLoadState('networkidle').catch(() => { }); await sleep(400); };
  const nav = async h => { await page.evaluate(x => { location.hash = x; }, h); await sleep(120); await settled(); };
  const shot = async (n, full) => { await page.screenshot({ path: path.join(OUT, n + '.png'), fullPage: !!full }); log('shot', n); };
  const pick = async (c, text) => { const inp = page.locator(c + ' input').first(); await inp.fill(''); await inp.type(text, { delay: 20 }); const it = page.locator(c + ' .ac-list:not(.hidden) div[data-i]').first(); await it.waitFor({ timeout: 6000 }); await sleep(200); await it.dispatchEvent('mousedown'); await sleep(350); };
  const top = () => page.locator('#modals .overlay').last();
  const step = async (n, f) => { try { await f(); } catch (e) { log('FAIL', n, e.message.split('\n')[0]); await shot('FAIL-' + n); } };
  await page.goto(BASE + '/'); await settled(); await shot('00-dashboard');
  log('menu', await page.evaluate(() => [...document.querySelectorAll('nav a, .nav a, #nav a')].map(a => a.textContent.trim()).filter(Boolean).join(' | ').slice(0, 1500)));

  await step('pm2', async () => {
    await nav('/pm/service?m=' + d.machine_id + '&level=' + d.next_level); await sleep(900);
    await page.locator('#sv-hm').fill(String(d.hour_meter)); await pick('#sv-e', 'جمال'); await page.locator('#sv-rec').check(); await sleep(300); await shot('c2-pm-service', 1);
    await page.locator('#sv-s').click();
    for (let k = 0; k < 4; k++) {
      await page.locator('#modals .overlay').first().waitFor({ timeout: 6000 }).catch(() => { }); await sleep(300);
      if (!(await page.locator('#modals .overlay').count())) break;
      const t = await top().textContent(); log('modal', k, t.replace(/\s+/g, ' ').slice(0, 400)); await shot('c3-modal-' + k);
      if (/محجوزة|reserved/i.test(t)) { await top().locator('.mf .btn').first().click(); await sleep(1200); continue; }
      log('modal buttons', await top().locator('.mf .btn').allTextContents());
      await top().locator('.mf .btn:not(.primary)').last().click().catch(() => { }); await settled(); break;
    }
    log('sv err', await page.locator('#sv-err').textContent().catch(() => ''));
    const after = (await api('GET', '/api/pm/due')).find(x => x.machine_id === d.machine_id); log('due after', JSON.stringify(after).slice(0, 400));
    log('url', page.url()); await shot('c4-after-service', 1);
    const vs = await api('GET', '/api/vouchers?type=OUT&limit=1'); log('last OUT', JSON.stringify((vs.rows || vs)[0]).slice(0, 300));
  });
  await browser.close(); srv.kill();
})().catch(e => { console.error(e); srv.kill(); process.exit(1); });
