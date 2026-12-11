const { chromium } = require('playwright'); const { spawn } = require('child_process'); const fs = require('fs');
(async () => {
  fs.rmSync('/tmp/mck', { recursive: true, force: true }); fs.mkdirSync('/tmp/mck');
  const srv = spawn('python3', ['/home/claude/wms/server.py', '--no-browser'], { env: { ...process.env, WMS_DATA: '/tmp/mck', WMS_PORT: '8813', WMS_NOTIFY_DELAY: '9999' } });
  await new Promise(r => setTimeout(r, 4000)); const L = 'http://127.0.0.1:8813';
  await fetch(L + '/api/setup', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ full_name: 'Dev', username: 'dev', password: 'dev1234567', demo: 1 }) });
  const b = await chromium.launch(); const pg = await b.newPage({ viewport: { width: 400, height: 860 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  await pg.goto(L + '/'); await pg.waitForTimeout(1200);
  await pg.fill('input[type=text], input[autocomplete=username]', 'dev').catch(() => { }); await pg.fill('input[type=password]', 'dev1234567'); await pg.keyboard.press('Enter'); await pg.waitForTimeout(2000);
  for (const r of ['/wc', '/prs', '/vouchers', '/inventory']) {
    await pg.goto(L + '/#' + r); await pg.waitForTimeout(1500);
    const w = await pg.evaluate(() => [document.documentElement.scrollWidth, innerWidth]); console.log(r, 'scrollWidth/innerWidth', w);
  }
  await pg.goto(L + '/#/wc'); await pg.waitForTimeout(1200);
  await pg.click('#menu-btn'); await pg.waitForTimeout(500);
  console.log('side rect', await pg.evaluate(() => JSON.stringify(document.querySelector('#side').getBoundingClientRect())));
  await pg.screenshot({ path: '/tmp/m-menu.png' });
  await pg.click('#nav a[href="#/prs"]'); await pg.waitForTimeout(800);
  console.log('after nav: side-open =', await pg.evaluate(() => document.body.classList.contains('side-open')), location = await pg.evaluate(() => location.hash));
  await pg.click('#menu-btn'); await pg.waitForTimeout(400); await pg.mouse.click(40, 500); await pg.waitForTimeout(400);
  console.log('after backdrop tap: side-open =', await pg.evaluate(() => document.body.classList.contains('side-open'))); await b.close(); srv.kill();
})();
