// screenshots of extra examples (preview overlay + extras)
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');
const PORT = 8834, BASE = 'http://127.0.0.1:' + PORT, OUT = process.argv[2], OV = '/home/claude/rd/overlay';
fs.mkdirSync(OUT, { recursive: true });
const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_ex_'));
const srv = spawn('python3', ['/home/claude/wms/server.py', '--no-browser'], { env: Object.assign({}, process.env, { WMS_DATA: data, WMS_PORT: String(PORT), WMS_HOST: '127.0.0.1' }), stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  for (let i = 0; i < 80; i++) { try { if ((await fetch(BASE + '/api/status')).ok) break; } catch (e) { } await sleep(250); }
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  const mk = async (w, h, theme, mobile) => {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: mobile ? 2 : 1, isMobile: !!mobile, hasTouch: !!mobile, timezoneId: 'Asia/Amman', locale: 'ar-JO' });
    await ctx.addInitScript(t => { localStorage.setItem('wms_lang', 'ar'); localStorage.setItem('rd_theme', t); }, theme);
    await ctx.route('**/rd-fonts/*', r => r.fulfill({ path: '/mnt/project-files/previews/arkan-items-preview/fonts/' + r.request().url().split('/').pop(), contentType: 'font/woff2' }));
    await ctx.route('**/css/app.css*', async r => { const resp = await r.fetch(); await r.fulfill({ response: resp, body: (await resp.text()) + fs.readFileSync(OV + '/redesign.css', 'utf8') + fs.readFileSync(OV + '/extras.css', 'utf8'), headers: Object.assign({}, resp.headers(), { 'content-type': 'text/css' }) }); });
    await ctx.route('**/js/core.js*', async r => { const resp = await r.fetch(); await r.fulfill({ response: resp, body: (await resp.text()) + fs.readFileSync(OV + '/redesign.js', 'utf8') + fs.readFileSync(OV + '/extras.js', 'utf8'), headers: Object.assign({}, resp.headers(), { 'content-type': 'application/javascript' }) }); });
    return ctx;
  };
  const c0 = await browser.newContext();
  await c0.request.fetch(BASE + '/api/setup', { method: 'POST', data: { full_name: 'مدير النظام', username: 'admin1', password: 'review-admin-123', demo: 1, company_name: 'شركة أركان', project_name: 'مشروع الحسا', currency: 'د.أ', currency_decimals: '3' } });
  const item = (await (await c0.request.fetch(BASE + '/api/items?q=1R-0716')).json()); const iid = (Array.isArray(item) ? item : item.rows || item.items)[0].id;
  const run = async (ctx, steps) => {
    await ctx.request.fetch(BASE + '/api/login', { method: 'POST', data: { username: 'admin1', password: 'review-admin-123' } });
    const page = await ctx.newPage(); page.on('dialog', d => d.dismiss());
    const settled = async () => { await page.waitForFunction(() => { const m = document.querySelector('#main'); return m && m.children.length && !m.querySelector('.loading'); }, null, { timeout: 15000 }).catch(() => { }); await page.waitForLoadState('networkidle').catch(() => { }); await sleep(600); };
    await page.goto(BASE + '/'); await settled();
    for (const [name, route, fn, arg] of steps) {
      await page.goto(BASE + '/#' + route); await page.reload(); await sleep(300); await settled();
      if (fn) { await page.evaluate(([f, a]) => { f.split(',').forEach(x => RDX[x](a)); }, [fn, arg]); await sleep(400); }
      await page.screenshot({ path: path.join(OUT, name + '.png') }); console.log(name);
    }
  };
  let ctx = await mk(1440, 900, 'light');
  await run(ctx, [
    ['00-glow-menu', '/vouchers', 'glow'],
    ['01-saved', '/vouchers/new/OUT', 'saved'],
    ['02-skeleton', '/vouchers', 'skeleton'],
    ['03-empty', '/vouchers', 'empty'],
    ['04-enter-oils', '/oils/entry', 'enter'],
    ['05-row-edges', '/items', 'rows'],
    ['06-sparklines', '/dashboard', 'spark'],
    ['07-pending-list', '/items', 'pendingList'],
    ['08-pending-detail', '/items/' + iid, 'pendingDetail'],
    ['09-clock-calendar', '/dashboard', 'cal'],
    ['10-clock-drift', '/dashboard', 'cal', true],
  ]); await ctx.close();
  ctx = await mk(1440, 900, 'dark'); await run(ctx, [['11-dark-glow-clock', '/oils/entry', 'glow']]); await ctx.close();
  ctx = await mk(375, 812, 'light', true); await run(ctx, [['12-phone-saved', '/vouchers/new/OUT', 'saved'], ['13-phone-pending', '/items/' + iid, 'pendingDetail']]); await ctx.close();
  await browser.close(); srv.kill(); process.exit(0);
})().catch(e => { console.error(e); srv.kill(); process.exit(1); });
