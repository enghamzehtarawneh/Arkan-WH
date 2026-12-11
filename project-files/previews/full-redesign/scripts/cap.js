// Capture screens of the real app (before) or with the redesign overlay injected (after).
// usage: node cap.js <before|after> <routesFile|default>
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');
const MODE = process.argv[2] || 'before';
const ONLY = process.argv[3] ? process.argv[3].split(',') : null;
const PORT = MODE === 'before' ? 8831 : 8832, BASE = 'http://127.0.0.1:' + PORT;
const OUT = '/home/claude/rd/' + MODE;
const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_rd_'));
const srv = spawn('python3', ['/home/claude/wms/server.py', '--no-browser'], { env: Object.assign({}, process.env, { WMS_DATA: data, WMS_PORT: String(PORT), WMS_HOST: '127.0.0.1' }), stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const OVER = '/home/claude/rd/overlay';
const ROUTES = ['/dashboard', '/items', '/items/:item', '/vouchers', '/vouchers/new/OUT', '/vouchers/:v', '/inventory', '/card', '/invoices', '/oils', '/oils/entry', '/machines', '/machines/:m', '/tires', '/pm', '/pm/meters', '/prs', '/reports', '/reports/stock', '/reports/machines-cost', '/costs', '/wc', '/stocktakes', '/custody', '/used', '/components', '/get', '/master', '/settings', '/users', '/search?q=filter'];
(async () => {
  for (let i = 0; i < 80; i++) { try { if ((await fetch(BASE + '/api/status')).ok) break; } catch (e) { } await sleep(250); }
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-gpu'] });
  const setupCtx = await browser.newContext();
  const api0 = async (m, p, body) => { const r = await setupCtx.request.fetch(BASE + p, { method: m, data: body }); try { return JSON.parse(await r.text()); } catch (e) { return null; } };
  await api0('POST', '/api/setup', { full_name: 'مدير النظام', username: 'admin1', password: 'review-admin-123', demo: 1, company_name: 'شركة أركان', company_name_en: 'ARKAN', project_name: 'مشروع الحسا', currency: 'د.أ', currency_decimals: '3' });
  const arr = r => Array.isArray(r) ? r : (r && (r.rows || r.items || r.data)) || [];
  const item = arr(await api0('GET', '/api/items?q=1R-0716'))[0];
  const mach = arr(await api0('GET', '/api/machines?q=777D-01'))[0];
  const vs = arr(await api0('GET', '/api/vouchers?type=OUT'));
  const ids = { ':item': item && item.id, ':m': mach && mach.id, ':v': vs[0] && vs[0].id };
  const audit = [];
  const views = [
    { tag: '1440-light', w: 1440, h: 900, theme: 'light' },
    { tag: '375-light', w: 375, h: 812, theme: 'light', mobile: true },
  ];
  if (MODE === 'after') views.push({ tag: '1440-dark', w: 1440, h: 900, theme: 'dark' }, { tag: '375-dark', w: 375, h: 812, theme: 'dark', mobile: true });
  for (const v of views) {
    const ctx = await browser.newContext({ viewport: { width: v.w, height: v.h }, deviceScaleFactor: v.mobile ? 2 : 1, isMobile: !!v.mobile, hasTouch: !!v.mobile });
    await ctx.addInitScript(t => { localStorage.setItem('wms_lang', 'ar'); localStorage.setItem('rd_theme', t); window.print = () => { }; }, v.theme);
    if (MODE === 'after') {
      await ctx.route('**/css/app.css*', async r => { const resp = await r.fetch(); const css = await resp.text(); const extra = fs.readFileSync(OVER + '/redesign.css', 'utf8'); await r.fulfill({ response: resp, body: css + '\n' + extra, headers: Object.assign({}, resp.headers(), { 'content-type': 'text/css' }) }); });
      await ctx.route('**/rd-fonts/*', r => r.fulfill({ path: '/mnt/project-files/previews/arkan-items-preview/fonts/' + r.request().url().split('/').pop(), contentType: 'font/woff2' }));
      await ctx.route('**/js/core.js*', async r => { const resp = await r.fetch(); const js = await resp.text(); const extra = fs.readFileSync(OVER + '/redesign.js', 'utf8'); await r.fulfill({ response: resp, body: js + '\n' + extra, headers: Object.assign({}, resp.headers(), { 'content-type': 'application/javascript' }) }); });
    }
    const r = await ctx.request.fetch(BASE + '/api/login', { method: 'POST', data: { username: 'admin1', password: 'review-admin-123' } });
    const page = await ctx.newPage(); page.on('dialog', d => d.dismiss());
    let errs = []; page.on('console', m => { if (m.type() === 'error') errs.push(m.text().slice(0, 120)); });
    const settled = async () => { await page.waitForFunction(() => { const m = document.querySelector('#main'); return m && m.children.length && !m.querySelector('.loading'); }, null, { timeout: 15000 }).catch(() => { }); await page.waitForLoadState('networkidle').catch(() => { }); await sleep(500); };
    await page.goto(BASE + '/'); await settled();
    for (const r0 of (ONLY || ROUTES)) {
      let rt = r0; for (const k in ids) rt = rt.replace(k, ids[k]);
      errs = [];
      await page.evaluate(x => { location.hash = x; }, rt); await sleep(150); await settled();
      const name = r0.replace(/^\//, '').replace(/[/:?=]/g, '_') || 'root';
      await page.screenshot({ path: path.join(OUT, v.tag + '__' + name + '.png') });
      if (v.mobile) {
        const y = await page.evaluate(() => { const t = document.querySelector('#main table.tbl tbody tr, #main .pos-card'); if (!t) return -1; const y = t.getBoundingClientRect().top + scrollY - 140; scrollTo(0, y); return y; });
        if (y > 0) { await sleep(300); await page.screenshot({ path: path.join(OUT, v.tag + '__' + name + '__s2.png') }); await page.evaluate(() => scrollTo(0, 0)); }
      }
      if (v.tag.endsWith('light')) {
        const m = await page.evaluate(mob => {
          const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
          const lum = c => { const m = c.match(/[\d.]+/g); if (!m) return null; const [r, g, b] = m.slice(0, 3).map(x => { x = x / 255; return x <= .03928 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4); }); return { L: .2126 * r + .7152 * g + .0722 * b, a: m[3] === undefined ? 1 : +m[3] }; };
          const bgOf = e => { while (e) { const c = getComputedStyle(e).backgroundColor; const l = lum(c); if (l && l.a > .9) return l.L; e = e.parentElement; } return 1; };
          const inter = [...document.querySelectorAll('#main a, #main button, #main input, #main select, #top button, #top a, #topnav a, #topnav button')].filter(vis);
          const small = inter.filter(e => { const r = e.getBoundingClientRect(); return r.height < (mob ? 44 : 32); });
          let minFont = 99, lowC = 0, txt = 0, tinyTxt = 0;
          for (const e of document.querySelectorAll('#main *, #top *, #topnav *')) {
            if (!vis(e) || ![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
            const s = getComputedStyle(e); const fs = parseFloat(s.fontSize); txt++; if (fs < minFont) minFont = fs; if (fs < 12) tinyTxt++;
            const fg = lum(s.color); if (!fg) continue; const bg = bgOf(e); const hi = Math.max(fg.L, bg), lo = Math.min(fg.L, bg); const cr = (hi + .05) / (lo + .05);
            const large = fs >= 24 || (fs >= 18.6 && +s.fontWeight >= 700); if (cr < (large ? 3 : 4.5)) lowC++;
          }
          return { hOverflow: document.documentElement.scrollWidth - innerWidth, pageH: document.documentElement.scrollHeight, interactive: inter.length, smallTargets: small.length, minFont, tinyTxt, lowContrast: lowC, textEls: txt, tables: document.querySelectorAll('#main table').length, maxCols: Math.max(0, ...[...document.querySelectorAll('#main table')].map(t => (t.rows[0] || { cells: [] }).cells.length)) };
        }, !!v.mobile);
        audit.push(Object.assign({ view: v.tag, route: r0, consoleErr: errs.length }, m));
      }
      console.log(v.tag, r0);
    }
    await ctx.close();
  }
  fs.writeFileSync(path.join(OUT, 'audit.json'), JSON.stringify(audit, null, 1));
  await browser.close(); srv.kill(); process.exit(0);
})().catch(e => { console.error(e); srv.kill(); process.exit(1); });
