// probe low-contrast + small elements on given routes (light, 1440 & 375)
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');
const PORT = 8833, BASE = 'http://127.0.0.1:' + PORT;
const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_pr_'));
const srv = spawn('python3', ['/home/claude/wms/server.py', '--no-browser'], { env: Object.assign({}, process.env, { WMS_DATA: data, WMS_PORT: String(PORT), WMS_HOST: '127.0.0.1' }), stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  for (let i = 0; i < 80; i++) { try { if ((await fetch(BASE + '/api/status')).ok) break; } catch (e) { } await sleep(250); }
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  const ctx = await browser.newContext({ viewport: { width: 375, height: 812 } });
  await ctx.request.fetch(BASE + '/api/setup', { method: 'POST', data: { full_name: 'مدير النظام', username: 'admin1', password: 'review-admin-123', demo: 1, company_name: 'شركة أركان', project_name: 'مشروع الحسا', currency: 'د.أ', currency_decimals: '3' } });
  await ctx.request.fetch(BASE + '/api/login', { method: 'POST', data: { username: 'admin1', password: 'review-admin-123' } });
  const page = await ctx.newPage();
  await page.goto(BASE + '/'); await sleep(1500);
  for (const r of ['/vouchers', '/dashboard', '/master', '/machines', '/tires', '/inventory', '/oils/entry']) {
    await page.evaluate(x => { location.hash = x; }, r); await sleep(1800);
    const res = await page.evaluate(() => {
      const lum = c => { const m = c.match(/[\d.]+/g); if (!m) return null; const [r, g, b] = m.slice(0, 3).map(x => { x = x / 255; return x <= .03928 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4); }); return { L: .2126 * r + .7152 * g + .0722 * b, a: m[3] === undefined ? 1 : +m[3] }; };
      const bgOf = e => { while (e) { const c = getComputedStyle(e).backgroundColor; const l = lum(c); if (l && l.a > .9) return [l.L, c]; e = e.parentElement; } return [1, 'white']; };
      const low = {}, small = {}, tiny = {};
      for (const e of document.querySelectorAll('#main *')) {
        const rc = e.getBoundingClientRect(); if (!rc.width) continue;
        const s = getComputedStyle(e);
        const key = e.tagName.toLowerCase() + '.' + [...e.classList].join('.');
        if (/^(a|button|input|select)$/i.test(e.tagName) && rc.height < 44) small[key + ' h' + Math.round(rc.height)] = (small[key + ' h' + Math.round(rc.height)] || 0) + 1;
        if (![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
        const fs = parseFloat(s.fontSize); if (fs < 12) tiny[key + ' ' + fs] = (tiny[key + ' ' + fs] || 0) + 1;
        const fg = lum(s.color); const [bg, bgc] = bgOf(e); const cr = (Math.max(fg.L, bg) + .05) / (Math.min(fg.L, bg) + .05);
        if (cr < 4.5 && fs < 18.6) { const k = key + ' ' + s.color + ' on ' + bgc + ' ' + cr.toFixed(2); low[k] = (low[k] || 0) + 1; }
      }
      return { low, small, tiny };
    });
    console.log('==', r, JSON.stringify(res, null, 0).slice(0, 1500));
  }
  await browser.close(); srv.kill(); process.exit(0);
})();
