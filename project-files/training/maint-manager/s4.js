const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');
const PORT = 8798, BASE = 'http://127.0.0.1:' + PORT, OUT = '/home/claude/train4/shots';
const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_tr4_'));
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
  await api('POST', '/api/users', { username: 'mgr', full_name: 'مدير الصيانة (تدريب)', role: 'maint_manager', password: 'train-mgr-123' });
  await api('POST', '/api/users', { username: 'mech', full_name: 'مهندس الميكانيك (تدريب)', role: 'mech_engineer', password: 'train-mech-123' });
  await api('POST', '/api/logout', {}); await api('POST', '/api/login', { username: 'mech', password: 'train-mech-123' });
  const arr = r => Array.isArray(r) ? r : (r.rows || r.items || r.data || []); const iid = async q => { const r = await api('GET', '/api/items?q=' + q); const x = arr(r)[0]; if (!x) log('items resp', JSON.stringify(r).slice(0,300)); return x.id; }; const mid = async q => arr(await api('GET', '/api/machines?q=' + q))[0].id;
  const prA = await api('POST', '/api/prs', { machine_id: await mid('777D-01'), priority: 'urgent', requested_by: 'مهندس الميكانيك (تدريب)', notes: 'فلاتر هواء لصيانة 500', lines: [{ item_id: await iid('6I-2502'), qty: 4, est_price: 68 }, { item_id: await iid('6I-2501'), qty: 2, est_price: 147 }] });
  const prB = await api('POST', '/api/prs', { machine_id: await mid('D9R-01'), priority: 'normal', requested_by: 'مهندس الميكانيك (تدريب)', notes: 'ديسك فرامل', lines: [{ item_id: await iid('BRK-DISC'), qty: 6, est_price: 217 }] });
  log('prA', JSON.stringify(prA).slice(0, 200), 'prB', JSON.stringify(prB).slice(0, 200));
  await api('POST', '/api/logout', {}); log('login', JSON.stringify(await api('POST', '/api/login', { username: 'mgr', password: 'train-mgr-123' })).slice(0, 80));
  const settled = async () => { await page.waitForFunction(() => { const m = document.querySelector('#main'); return m && m.children.length && !m.querySelector('.loading'); }, null, { timeout: 15000 }); await page.waitForLoadState('networkidle').catch(() => { }); await sleep(400); };
  const nav = async h => { await page.evaluate(x => { location.hash = x; }, h); await sleep(120); await settled(); };
  const shot = async (n, full) => { await page.screenshot({ path: path.join(OUT, n + '.png'), fullPage: !!full }); log('shot', n); };
  await page.goto(BASE + '/'); await settled(); await shot('00-dashboard', 1);
  log('menu', await page.evaluate(() => [...document.querySelectorAll('#topnav .tn-grp')].map(g => g.querySelector('a,button,span').textContent.trim() + ': ' + [...g.querySelectorAll('.tn-menu a')].map(a => a.textContent.trim() + '=' + a.getAttribute('href')).join(', ')).join('\n')));
  const txt = async () => (await page.locator('#main').innerText()).replace(/\n+/g,' | ');
  const top = () => page.locator('#modals .overlay').last();
  const step = async (n, f) => { try { await f(); } catch (e) { log('FAIL', n, e.message.split('\n')[0]); await shot('FAIL-' + n); } };
  const mtxt = async () => (await page.locator('#modals .overlay').count()) ? (await top().innerText()).replace(/\n+/g,' | ').slice(0,900) : '(no modal)';
  await step('pr', async () => {
    await nav('/prs?status=pending'); await shot('b0-pr-list');
    log('pending', (await txt()).slice(0, 700));
    await nav('/prs/' + prB.id); await page.locator('#main button', { hasText: 'رفض' }).first().click(); await sleep(500);
    await top().getByRole('button', { name: 'تأكيد', exact: true }).click(); await sleep(500); log('reject empty', await mtxt());
    await top().locator('#cb-in').fill('الرصيد يكفي، اصرف من المستودع'); await shot('b2-pr-reject');
    await top().getByRole('button', { name: 'تأكيد', exact: true }).click(); await sleep(900); await settled(); log('after reject', (await txt()).slice(0, 200));
    await nav('/prs/' + prA.id); await shot('b1-pr-detail', 1);
    await page.locator('#main button', { hasText: 'اعتماد' }).first().click(); await sleep(600); log('approve modal', await mtxt()); await shot('b3-pr-approve');
    await top().getByRole('button', { name: 'تأكيد', exact: true }).click(); await sleep(900); await settled(); log('after approve', (await txt()).slice(0, 300)); await shot('b4-pr-approved', 1);
  });
  await step('costs', async () => {
    await nav('/costs'); await page.locator('#main button', { hasText: 'هذا الشهر' }).first().click(); await sleep(800); await settled(); await shot('c1-costs', 1);
    log('costs month', (await txt()).slice(0, 900));
    await page.locator('#main tr', { hasText: '777D-03' }).locator('text=تفاصيل').first().click(); await sleep(800); await settled(); log('drill', (await txt()).slice(0, 1200)); await shot('c2-costs-drill', 1);
  });
  await step('reports', async () => {
    await nav('/reports'); await shot('d0-reports', 1);
    log('report links', await page.evaluate(() => [...document.querySelectorAll('#main a')].map(a => a.textContent.trim().slice(0,30) + '=' + a.getAttribute('href')).join(' ; ')));
  });
  await step('pmsetup', async () => {
    await nav('/pm/setup'); const inp = page.locator('#main input').first(); await inp.type('777D-02', { delay: 20 });
    const it = page.locator('#main .ac-list:not(.hidden) div[data-i]').first(); await it.waitFor({ timeout: 6000 }); await it.dispatchEvent('mousedown'); await sleep(900); await settled();
    log('pm setup', (await txt()).slice(0, 1500)); await shot('f1-pm-setup', 1);
    log('pm btns', await page.evaluate(() => [...document.querySelectorAll('#main button')].map(b => (b.id||'') + ':' + b.textContent.trim()).join(' ; ')));
  });
  await step('rep', async () => {
    await nav('/reports/machines-cost'); log('mc', (await txt()).slice(0, 1200)); await shot('d1-machines-cost', 1);
    await nav('/reports/low-stock'); log('ls', (await txt()).slice(0, 900)); await shot('d2-low-stock');
  });
  await step('emp', async () => {
    await nav('/master?tab=employees'); await page.locator('#ms-add').click(); await sleep(500); log('emp modal', await mtxt());
    log('emp inputs', await top().evaluate(o => [...o.querySelectorAll('input,textarea,select')].map(i => i.id + ':' + (i.closest('label,.fld')?.innerText||'').trim().slice(0,20)).join(',')));
    await top().locator('#f_name').fill('فني تدريب'); await top().locator('#f_job_title').fill('ميكانيكي'); await top().locator('#f_department').fill('الصيانة'); await shot('e1-emp-new');
    await top().locator('.mf .btn.primary').last().click(); await sleep(800); await settled(); log('emp after', await mtxt(), (await txt()).includes('فني تدريب'));
    await top().locator('.mf .btn.primary').last().click().catch(()=>{});
    await nav('/master?tab=employees'); await page.locator('#ms-add').click(); await sleep(400); await top().locator('.mf .btn.primary').last().click(); await sleep(600); log('emp empty err', await mtxt());
  });
  await browser.close(); srv.kill(); process.exit(0);
})();
