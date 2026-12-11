const { chromium } = require('playwright'); const { spawn } = require('child_process'); const fs = require('fs'), os = require('os'), path = require('path');
const PORT = 8797, BASE = 'http://127.0.0.1:' + PORT; const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_dbg_'));
const srv = spawn('python3', ['/home/claude/wms/server.py', '--no-browser'], { env: Object.assign({}, process.env, { WMS_DATA: data, WMS_PORT: String(PORT) }), stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  for (let i = 0; i < 60; i++) { try { if ((await fetch(BASE + '/api/status')).ok) break; } catch (e) { } await sleep(250); }
  const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] }); const ctx = await b.newContext(); const page = await ctx.newPage();
  await ctx.request.post(BASE + '/api/setup', { data: { full_name: 'Dev', username: 'dev', password: 'dev1234567', demo: 1, company_name: 'x' } });
  const invs = await (await ctx.request.get(BASE + '/api/invoices?status=open')).json(); const inv = invs.find(x => x.remaining > 1);
  const d = await (await ctx.request.get(BASE + '/api/invoices/' + inv.id)).json();
  console.log('list', inv.id, inv.total, inv.paid, inv.remaining, '| detail', d.total, d.paid, d.remaining, typeof d.remaining);
  await page.goto(BASE + '/#/invoices/' + inv.id); await page.waitForSelector('#ivd-pay'); await page.click('#ivd-pay'); await sleep(300);
  console.log('amount value =', await page.locator('[name=amount]').inputValue(), '| decs =', await page.evaluate(() => [decs(), typeof decs(), App.settings.currency_decimals]));
  await b.close(); srv.kill();
})();
