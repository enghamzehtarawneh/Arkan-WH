// UI smoke + flow test for the warehouse system (headless Chrome via Playwright)
const { chromium } = require('playwright');
const { spawn, execSync } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');
const LANG = process.argv[2] || 'ar';
const ONLY = process.argv[3] || 'all';          // all | pages | flows | device
const PORT = 8790 + (LANG === 'en' ? 1 : 0);
const BASE = 'http://127.0.0.1:' + PORT;
const OUT = '/home/claude/tools/shots/' + LANG; fs.mkdirSync(OUT, { recursive: true });
const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_ui_'));
const srv = spawn('python3', ['/home/claude/wms/server.py', '--no-browser'], { env: Object.assign({}, process.env, { WMS_DATA: data, WMS_PORT: String(PORT), WMS_HOST: '0.0.0.0', PYTHONUNBUFFERED: '1' }), stdio: ['ignore', 'pipe', 'pipe'] });
let srvLog = ''; srv.stdout.on('data', d => srvLog += d); srv.stderr.on('data', d => srvLog += d);
const R = { ok: [], fail: [], errors: [] };
let cur = '';
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function waitUp() { for (let i = 0; i < 80; i++) { try { const r = await fetch(BASE + '/api/status'); if (r.ok) return; } catch (e) { } await sleep(250); } throw new Error('server did not start\n' + srvLog); }

(async () => {
  await waitUp();
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-gpu'] });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
  await ctx.addInitScript(l => { try { localStorage.setItem('wms_lang', l); } catch (e) { } window.print = () => { window.__printed = (window.__printed || 0) + 1; }; }, LANG);
  const page = await ctx.newPage();
  page.on('console', m => { if (m.type() === 'error') R.errors.push(cur + ' :: ' + m.text().slice(0, 300)); });
  page.on('pageerror', e => R.errors.push(cur + ' :: PAGEERROR ' + e.message.slice(0, 300)));
  page.on('dialog', d => d.dismiss());
  page.on('response', r => { if (r.status() >= 400) R.errors.push(cur + ' :: HTTP ' + r.status() + ' ' + r.request().method() + ' ' + r.url().replace(BASE, '')); });
  const api = async (m, p, body) => { const r = await ctx.request.fetch(BASE + p, { method: m, data: body, headers: { 'X-Lang': LANG } }); const t = await r.text(); try { return JSON.parse(t); } catch (e) { return t; } };

  // ---------- setup with demo data
  const st = await api('POST', '/api/setup', { full_name: 'Eng. Hamzeh N. Tarawneh', username: 'hamzeh', password: 'dev1234567', demo: 1, company_name: 'شركة أركان للمقاولات الإنشائية والتعهدات التعدينية ذ.م.م', company_name_en: 'ARKAN for Contracting Construction & Mining Work L.T.D', project_name: 'مشروع المحجر — الموقع الرئيسي', currency: 'د.أ', currency_decimals: '3' });
  if (!st.ok) throw new Error('setup failed ' + JSON.stringify(st));
  const settled = async () => { await page.waitForFunction(() => { const m = document.querySelector('#main'); return m && m.children.length && !m.querySelector('.loading'); }, null, { timeout: 15000 }); await page.waitForLoadState('networkidle').catch(() => { }); await sleep(120); };
  const nav = async h => { cur = h; await page.evaluate(x => { if (location.hash === '#' + x) navigate(); else location.hash = x; }, h); await sleep(60); await settled(); };
  const shot = async (name, full) => { await page.screenshot({ path: path.join(OUT, name + '.png'), fullPage: !!full }); };
  const mainErr = async () => page.evaluate(() => { const b = document.querySelector('#main > .alert.bad'); const e = document.querySelector('#main .empty-state'); return b ? 'ALERT: ' + b.textContent : (e && /صلاحية|permission|غير موجودة|not found/i.test(e.textContent) && document.querySelector('#main').children.length === 1 ? 'EMPTY: ' + e.textContent : ''); });
  const step = async (name, fn) => { cur = name; try { await fn(); R.ok.push(name); } catch (e) { R.fail.push(name + ' :: ' + (e.message || e).toString().split('\n')[0].slice(0, 400)); try { await shot('FAIL-' + name.replace(/[^\w-]+/g, '_')); await page.evaluate(() => { document.querySelector('#modals').innerHTML = ''; }); } catch (x) { } } };
  const top = () => page.locator('#modals .overlay').last();
  const fill = async (obj, root) => { await sleep(150); root = root || top(); for (const [k, v] of Object.entries(obj)) { const el = root.locator('[name="' + k + '"]').first(); const tag = await el.evaluate(e => e.tagName + ':' + (e.type || '')); if (tag.startsWith('SELECT')) await el.selectOption(String(v)); else if (tag.endsWith('checkbox')) await el.setChecked(!!v); else await el.fill(String(v)); } };
  const submit = async () => { await top().locator('.mf .btn.primary').click(); await sleep(400); const err = await page.evaluate(() => { const o = [...document.querySelectorAll('#modals .overlay')].pop(); return o ? (o.querySelector('.form-err') || {}).textContent || 'modal still open' : ''; }); if (err) throw new Error('modal: ' + err); await settled(); };
  const confirmOk = async (txt) => { const o = top(); if (txt != null) await o.locator('#cb-in').fill(txt); await o.locator('.mf button').first().click(); await sleep(400); await settled(); };
  const pick = async (container, text, nth) => { const inp = page.locator(container + ' input').first(); await inp.fill(''); await inp.type(text, { delay: 20 }); const it = page.locator(container + ' .ac-list:not(.hidden) div[data-i]').nth(nth || 0); await it.waitFor({ timeout: 6000 }); await it.dispatchEvent('mousedown'); await sleep(250); };
  const toastText = async () => page.evaluate(() => [...document.querySelectorAll('#toasts .toast')].map(t => t.className + ':' + t.textContent).join(' | '));

  await page.goto(BASE + '/'); await settled();
  const id = async (p, k) => { const r = await api('GET', p); const rows = Array.isArray(r) ? r : (r.rows || []); return rows.length ? rows[0][k || 'id'] : null; };
  const ids = { v: await id('/api/vouchers?type=OUT&limit=1'), vin: await id('/api/vouchers?type=IN&limit=1'), pr: await id('/api/prs?status=pending'), prr: await id('/api/prs?status=receivable'), inv: await id('/api/invoices?status=open'), woo: await id('/api/workorders?status=open'), m: await id('/api/machines?q=777D-01'), item: await id('/api/items?q=1R-0750'), unit: await id('/api/units?kind=part'), tire: await id('/api/units?kind=tire') };
  const stk = await api('POST', '/api/stocktakes', { category_id: '', location: 'A-01', include_zero: 1, notes: 'UI test' }); ids.st = stk.id;

  // ---------- every page renders
  const pages = [['01-dashboard', '/dashboard', 1], ['02-out-new', '/vouchers/new/OUT'], ['03-in-new', '/vouchers/new/IN'], ['04-ret-new', '/vouchers/new/RET'], ['05-adj-new', '/vouchers/new/ADJ'], ['06-ext-new', '/vouchers/new/EXT'],
    ['07-vouchers', '/vouchers'], ['08-voucher', '/vouchers/' + ids.v, 1], ['09-sec-filters', '/section/filters', 1], ['10-sec-oils', '/section/oils'], ['11-sec-parts', '/section/parts'], ['12-sec-cons', '/section/consumables'],
    ['13-tires', '/tires', 1], ['14-used', '/used'], ['15-repairs', '/repairs', 1], ['16-items', '/items'], ['17-item', '/items/' + ids.item, 1], ['18-card', '/card?item=' + ids.item], ['19-stocktakes', '/stocktakes'], ['20-stocktake', '/stocktakes/' + ids.st],
    ['21-machines', '/machines'], ['22-machine', '/machines/' + ids.m, 1], ['23-wcs', '/wc'], ['24-site-cost', '/reports/site-cost'], ['26-prs', '/prs'], ['27-pr-new', '/prs/new?low=1'], ['28-pr', '/prs/' + ids.pr],
    ['29-invoices', '/invoices'], ['30-invoice', '/invoices/' + ids.inv], ['31-external', '/external'], ['32-reports', '/reports'], ['33-r-machine', '/reports/machine-cost?machine=' + ids.m, 1], ['34-r-machines', '/reports/machines-cost', 1],
    ['35-r-stock', '/reports/stock'], ['36-r-low', '/reports/low-stock'], ['37-r-slow', '/reports/slow-moving'], ['38-r-cons', '/reports/consumption'], ['39-r-issues', '/reports/issues'], ['40-r-receipts', '/reports/receipts'], ['41-r-daily', '/reports/daily'],
    ['42-r-prs', '/reports/purchase-requests'], ['43-r-inv', '/reports/invoices'], ['44-r-mcost', '/reports/machines-cost'], ['45-r-audit', '/reports/audit'], ['46-assistant', '/assistant'], ['47-master', '/master'], ['48-master-sup', '/master?tab=suppliers'], ['49-master-cat', '/master?tab=categories'],
    ['50-users', '/users'], ['51-settings', '/settings', 1], ['52-about', '/about'], ['53-unit', '/units/' + ids.unit], ['54-tire', '/units/' + ids.tire], ['55-tires-life', '/tires?tab=life'], ['56-tires-all', '/tires?tab=all'], ['57-r-site', '/reports/site-cost', 1], ['58-r-machines-ore', '/reports/machines-cost?site=' + encodeURIComponent('خام 46')],
    ['o1-oils', '/oils', 1], ['o2-oil-entry', '/oils/entry', 1], ['o3-oil-fc', '/oils/forecast'], ['o4-oil-setup', '/oils/setup', 1], ['o5-oil-fluids', '/oils/setup?tab=fluids'], ['o6-oil-points', '/oils/setup?tab=points'], ['o7-oil-opts', '/oils/setup?tab=opts'], ['o10-oil-waste', '/oils/waste', 1], ['p59-search', '/search?q=1R', 1], ['p60-inventory', '/inventory'], ['p61-costs', '/costs', 1], ['p62-costs-pivot', '/costs?by=machine&by2=month', 1], ['p63-master-rep', '/master?tab=suppliers&kind=repair'], ['p64-section-hl', '/section/filters?q=1R-0750&hl=' + ids.item], ['p65-costs-pur', '/costs?mode=purchases'], ['f1-fleet', '/fleet', 1], ['f2-fleet-site', '/fleet?site=' + encodeURIComponent('خام 14'), 1], ['f3-fleet-day', '/fleet?tab=day&site=' + encodeURIComponent('خام 14'), 1], ['f4-fleet-wo', '/fleet?tab=wo'], ['f5-fleet-comp', '/fleet?tab=comp'], ['f6-fleet-parts', '/fleet?tab=parts'], ['f7-fleet-reg', '/fleet?tab=reg'], ['f8-fleet-set', '/fleet?tab=settings', 1], ['p66-readiness', '/readiness', 1]];
  const arabic = new Map();
  if (ONLY === 'all' || ONLY === 'pages' || ONLY === 'scan') for (const [name, h, full] of pages) {
    await step('page ' + h, async () => { await nav(h); const e = await mainErr(); if (ONLY !== 'scan') await shot(name, full); if (e) throw new Error(e);
      if (ONLY === 'scan') { const found = await page.evaluate(() => { const out = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n; while ((n = w.nextNode())) { const t = n.textContent.trim(); if (/[\u0600-\u06FF]/.test(t) && !n.parentElement.closest('td, #print-area, .picked, option')) out.push(t); } document.querySelectorAll('[placeholder],[title]').forEach(el => { const t = el.getAttribute('placeholder') || el.getAttribute('title'); if (/[\u0600-\u06FF]/.test(t || '')) out.push('[attr] ' + t); }); return out; }); found.forEach(t => { if (!arabic.has(t)) arabic.set(t, h); }); }
    });
  }
  if (ONLY === 'scan') { fs.writeFileSync(path.join(OUT, 'arabic-left.txt'), [...arabic].map(([t, h]) => h + '  ::  ' + t).join('\n')); return finish(); }
  if (ONLY === 'pages') return finish();

  // ---------- flows
  await step('flow OUT voucher', async () => {
    await nav('/vouchers/new/OUT');
    await pick('#v-mach', '777D-02'); await pick('#v-emp', 'إبراهيم');
    const sc = page.locator('#v-scan input'); await sc.fill('1R-0750'); await sc.press('Enter'); await page.locator('#v-lines tr[data-i]').first().waitFor({ timeout: 5000 });
    await sc.fill('1r0739'); await sleep(500); await sc.press('Enter'); await sleep(500);
    const n = await page.locator('#v-lines tr[data-i]').count(); if (n < 2) throw new Error('lines=' + n + ' ' + await toastText());
    await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').fill('2'); await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').dispatchEvent('change');
    await page.locator('#v-hm').fill('99999'); await page.locator('#v-reason').fill('صيانة دورية');
    await shot('60-out-filled');
    await page.locator('#v-save-print').click(); await page.waitForFunction(() => /#\/vouchers\/\d+/.test(location.hash), null, { timeout: 8000 }); await settled(); await sleep(500);
    const printed = await page.evaluate(() => window.__printed || 0); if (!printed) throw new Error('print not triggered');
    await page.emulateMedia({ media: 'print' }); await page.evaluate(() => { document.body.classList.add('printing'); }); await shot('61-out-print', 1); await page.emulateMedia({ media: 'screen' });
    await page.evaluate(() => { document.body.classList.remove('printing'); });
    await shot('62-out-saved', 1);
    const vid = await page.evaluate(() => location.hash.match(/vouchers\/(\d+)/)[1]); const vv = await api('GET', '/api/vouchers/' + vid);
    if (vv.site !== 'خام 14') throw new Error('voucher site not recorded: ' + JSON.stringify(vv.site));
  });
  await step('flow OUT insufficient + alt', async () => {
    await nav('/vouchers/new/OUT'); await pick('#v-mach', '992G'); await page.locator('#v-emp input').fill('عامل من الموقع');
    const sc = page.locator('#v-scan input'); await sc.fill('1R-0750'); await sc.press('Enter'); await page.locator('#v-lines tr[data-i]').first().waitFor();
    await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').fill('5000'); await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').dispatchEvent('change'); await sleep(700);
    await shot('63-out-short');
    await page.locator('#v-save').click(); await sleep(800); const err = await page.locator('#v-err').textContent(); if (!err) throw new Error('expected stock error');
  });
  await step('flow OUT old part', async () => {
    await nav('/vouchers/new/OUT'); await pick('#v-mach', 'D9R-01'); await pick('#v-emp', 'زياد');
    const sc = page.locator('#v-scan input'); await sc.fill('1R-0750'); await sc.press('Enter'); await page.locator('#v-lines tr[data-i]').first().waitFor();
    await page.locator('#v-lines tr[data-i="0"] [data-f="old_part"]').check(); await page.locator('#v-lines tr[data-i="0"] [data-f="old_part"]').dispatchEvent('change'); await sleep(200);
    await page.locator('#v-lines tr[data-i="0"] [data-f="old_serial"]').fill('OLD-SN-1'); await page.locator('#v-lines tr[data-i="0"] [data-f="old_serial"]').dispatchEvent('change');
    await page.locator('#v-save').click(); await page.waitForFunction(() => /#\/vouchers\/\d+/.test(location.hash), null, { timeout: 8000 }); await settled();
    const u = await api('GET', '/api/units?kind=part&q=OLD-SN-1'); if (!u.length) throw new Error('old part not registered');
  });
  await step('flow RET voucher', async () => {
    await nav('/vouchers/new/RET'); await pick('#v-mach', '777D-02'); await page.locator('#v-issued [data-add]').first().waitFor();
    await page.locator('#v-issued [data-add]').first().click(); await sleep(200); await page.locator('#v-save').click();
    await page.waitForFunction(() => /#\/vouchers\/\d+/.test(location.hash), null, { timeout: 8000 }); await settled(); await shot('64-ret-saved');
  });
  await step('flow IN from PR', async () => {
    await nav('/vouchers/new/IN?pr=' + ids.prr); await sleep(800);
    const n = await page.locator('#v-lines tr[data-i]').count(); if (!n) throw new Error('PR lines not prefilled ' + await toastText());
    await page.locator('#v-inv').fill('INV-UI-1'); await page.locator('#v-invd').fill('2026-11-20'); await shot('65-in-filled');
    await page.locator('#v-save').click(); await page.waitForFunction(() => /#\/vouchers\/\d+/.test(location.hash), null, { timeout: 8000 }); await settled();
  });
  await step('flow receipt awaiting invoice, then late invoice', async () => {
    await nav('/vouchers/new/IN'); await sleep(600);
    await page.locator('#v-await').check(); await pick('#v-scan', '1R-0716'); await sleep(300);
    await page.locator('#v-save').click(); await page.waitForFunction(() => /#\/vouchers\/\d+/.test(location.hash), null, { timeout: 8000 }); await settled();
    const lateVid = +(await page.evaluate(() => location.hash.match(/vouchers\/(\d+)/)[1]));
    if (!(await page.locator('#vd-inv').count())) throw new Error('enter-invoice button missing');
    await nav('/pending-invoices'); await sleep(600); await shot('66-pending-invoices');
    await page.locator('[data-v]').first().click(); await sleep(700);
    await nav('/vouchers/' + lateVid); await page.locator('#vd-inv').click(); await sleep(700);
    await top().locator('[name=invoice_no]').fill('LATE-UI-1'); await top().locator('[data-line]').first().fill('22.5');
    await top().locator('.mf .btn.primary').click(); await sleep(700);
    if (!(await top().locator('#ri-err').textContent()).trim()) throw new Error('missing supplier was not reported');   // المورد إلزامي
    await top().locator('[name=supplier_id]').selectOption({ index: 1 });
    await top().locator('.mf .btn.primary').click(); await sleep(900); await settled();
    const lv = await api('GET', '/api/vouchers/' + lateVid);
    if ((lv.voucher || lv).awaiting_invoice) throw new Error('late invoice was not saved');
  });
  await step('flow IN foreign currency + import costs', async () => {
    await nav('/vouchers/new/IN'); await sleep(600);
    await page.locator('#v-sup').selectOption({ index: 1 }); await page.locator('#v-inv').fill('IND-UI-1'); await page.locator('#v-invd').fill('2026-12-01');
    await page.locator('#v-cur').fill('INR'); await page.locator('#v-cur').dispatchEvent('change'); await sleep(200);
    if (await page.locator('#v-fx-f').isHidden()) throw new Error('exchange rate field not shown for INR');
    await pick('#v-scan', '1R-0716'); await sleep(300);
    await page.locator('#v-lines [data-f="unit_cost"]').first().fill('1200'); await page.locator('#v-fx').fill('0.008'); await page.locator('#v-fxd').fill('2026-12-01');
    await page.locator('#v-lines [data-f="qty"]').first().fill('10'); await sleep(200);
    if (!/INR/.test(await page.locator('#v-total').textContent())) throw new Error('foreign total not shown');
    await shot('66b-in-foreign');
    await page.locator('#v-save').click(); await page.waitForFunction(() => /#\/vouchers\/\d+/.test(location.hash), null, { timeout: 8000 }); await settled();
    await sleep(1200); await page.evaluate(() => { document.querySelectorAll('#modals .overlay').forEach(o => o.remove()); });
    const iv = (await api('GET', '/api/invoices?q=IND-UI-1'))[0]; if (!iv || iv.currency !== 'INR' || Math.abs(iv.amount - 96) > 0.001) throw new Error('INR invoice wrong ' + JSON.stringify(iv));
    await nav('/invoices/' + iv.id); await page.locator('#ivd-cha').click(); await sleep(300);
    await fill({ kind: 'freight', amount: '24', ref: 'BL-77' }); await submit(); await settled();
    const d = await api('GET', '/api/invoices/' + iv.id);
    if (Math.abs(d.landed_applied - 24) > 0.001 || Math.abs(d.fx_lines[0].unit_cost - 12) > 0.001) throw new Error('landed cost not applied ' + JSON.stringify(d.fx_lines));
    if (!(await page.locator('#ivd-fx tbody tr').count())) throw new Error('fx lines table missing');
    await shot('66c-invoice-foreign', true);
  });
  await step('import hub page', async () => {
    await nav('/import'); await sleep(500); if (!(await page.locator('#im-items').count())) throw new Error('import items tile missing'); await shot('67-import-hub');
  });
  await step('flow items import preview', async () => {
    await nav('/import'); await page.locator('#im-items').click(); await sleep(300);
    const csv = '\ufeffرقم القطعة,اسم الصنف,الفئة,الوحدة,الموقع,حد الطلب,الكمية,التكلفة\nUI-RD-Z1,صنف بتكلفة صفر,فلاتر,حبة,A-9-1,2,5,0\nUI-RD-L1,صنف بلا موقع,فلاتر,حبة,,1,,\n';
    const [fc] = await Promise.all([page.waitForEvent('filechooser'), top().locator('.mf .btn.primary').click()]);
    await fc.setFiles({ name: 'ui-rd.csv', mimeType: 'text/csv', buffer: Buffer.from(csv, 'utf-8') });
    await page.locator('#imp-ok').waitFor({ timeout: 8000 });
    if (!(await page.locator('#imp-res .imp-zc').count())) throw new Error('zero-cost warning missing');
    if (!(await page.locator('#imp-ok').isDisabled())) throw new Error('confirm enabled before acknowledging zero cost');
    const pre = await api('GET', '/api/items?q=UI-RD-Z1'); if ((pre.rows || pre).length) throw new Error('preview saved the item');
    await shot('67b-import-preview', true);
    await page.locator('#imp-ack').check(); if (await page.locator('#imp-ok').isDisabled()) throw new Error('confirm still disabled');
    await page.locator('#imp-ok').click(); await page.locator('#imp-res .alert.ok').waitFor({ timeout: 8000 });
    const post = await api('GET', '/api/items?q=UI-RD-Z1'); if (!(post.rows || post).length) throw new Error('import not posted after approval');
    await top().locator('.mf .btn').last().click(); await settled();
  });
  await step('readiness page + ignore', async () => {
    await nav('/readiness');
    if (!(await page.locator('#rd-unpriced [data-rd-ign]').count())) throw new Error('zero-cost section missing');
    const n0 = (await api('GET', '/api/readiness')).total;
    await page.locator('#rd-no_loc [data-rd-ign="1"]').first().click(); await sleep(400); await settled();
    const n1 = (await api('GET', '/api/readiness')).total; if (n1 !== n0 - 1) throw new Error('ignore did not reduce total ' + n0 + ' -> ' + n1);
    await nav('/readiness?ignored=1'); await page.locator('#rd-no_loc [data-rd-ign="0"]').first().click(); await sleep(400); await settled();
    if ((await api('GET', '/api/readiness')).total !== n0) throw new Error('unignore did not restore total');
    await page.locator('#rd-unpriced a[href^="#/items/"]').first().click(); await settled();
    if (!/#\/items\/\d+/.test(await page.evaluate(() => location.hash))) throw new Error('row does not open the item');
    await nav('/readiness'); await shot('67c-readiness', true);
  });
  await step('flow EXT voucher + statement', async () => {
    await nav('/vouchers/new/EXT'); await page.locator('#v-pk').selectOption('subcontractor'); await page.locator('#v-pn').fill('مؤسسة الريان للمقاولات'); await page.locator('#v-pref').fill('عقد 14/2026'); await page.locator('#v-pm').fill('لودر 950H'); await page.locator('#v-rcv').fill('أبو أحمد');
    const sc = page.locator('#v-scan input'); await sc.fill('1R-0750'); await sc.press('Enter'); await page.locator('#v-lines tr[data-i]').first().waitFor();
    await page.locator('#v-save').click(); await page.waitForFunction(() => /#\/vouchers\/\d+/.test(location.hash), null, { timeout: 8000 }); await settled();
    await nav('/external'); await page.evaluate(() => { window.__printed = 0; window.print = () => { window.__printed++; }; }); await page.locator('#ex-pr').click(); await sleep(400); if (!(await page.evaluate(() => window.__printed))) throw new Error('external statement not printed'); await page.evaluate(() => { document.body.classList.remove('printing'); }); await shot('67-external');
  });
  await step('flow ADJ voucher', async () => {
    await nav('/vouchers/new/ADJ'); await page.locator('#v-reason').fill('إتلاف مواد تالفة');
    const sc = page.locator('#v-scan input'); await sc.fill('1R-0750'); await sc.press('Enter'); await page.locator('#v-lines tr[data-i]').first().waitFor();
    await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').fill('-1'); await page.locator('#v-lines tr[data-i="0"] [data-f="qty"]').dispatchEvent('change');
    await page.locator('#v-save').click(); await page.waitForFunction(() => /#\/vouchers\/\d+/.test(location.hash), null, { timeout: 8000 }); await settled();
    await page.locator('#vd-c').click(); await confirmOk('اختبار الإلغاء'); const t = await page.locator('.page-head .sub').textContent(); if (!/ملغى|Cancelled/i.test(t)) throw new Error('not cancelled: ' + t + ' ' + await toastText());
    await shot('63b-adj-cancelled');
  });
  await step('flow PR create/approve/order', async () => {
    await nav('/prs/new'); const sc = page.locator('#p-scan input'); await sc.type('1R-0750', { delay: 20 }); const it = page.locator('#p-scan .ac-list:not(.hidden) div[data-i]').first(); await it.waitFor(); await it.dispatchEvent('mousedown'); await sleep(200);
    await page.locator('#p-free').click(); await page.locator('#p-lines tr[data-i="1"] [data-f="part_no"]').fill('XX-123'); await page.locator('#p-lines tr[data-i="1"] [data-f="description"]').fill('قطعة غير معرفة');
    await page.locator('#p-title').fill('Sensor'); await page.locator('#p-save').click(); await page.waitForFunction(() => /#\/prs\/\d+$/.test(location.hash), null, { timeout: 8000 }); await settled();
    await page.locator('[data-st="approved"]').click(); await confirmOk(); await page.locator('[data-st="ordered"]').click(); await confirmOk(); await shot('68-pr-ordered', 1);
  });
  await step('flow invoice register (no payment tracking)', async () => {
    const invs = await api('GET', '/api/invoices'); await nav('/invoices/' + invs[0].id);
    if (await page.locator('#ivd-pay').count()) throw new Error('payment button still shown'); await shot('69-invoice');
    await nav('/invoices'); await page.locator('#iv-add').click(); await fill({ supplier_id: (await api('GET', '/api/suppliers'))[0].id, invoice_no: 'UI-INV-77', amount: '125.5' }); await submit();
  });
  await step('flow oils: compartments, daily form, dashboard', async () => {
    await nav('/oils/setup'); await page.locator('#os-mo').fill('777D'); await page.locator('#os-mo').dispatchEvent('change'); await sleep(300);
    await page.locator('#os-sr tr').first().locator('.sf').selectOption({ index: 1 }); await page.locator('#os-sr tr').first().locator('.sl').fill('140'); await page.locator('#os-sr tr').first().locator('.si').fill('250');
    await page.locator('#os-ss').click(); await sleep(400);
    await nav('/oils/entry'); const r0 = page.locator('#oe-rows tr').first();
    await pick('#oe-rows tr:first-child .oe-m', '777D-01'); await sleep(300);
    await r0.locator('.oe-c').fill('المحرك'); await r0.locator('.oe-c').dispatchEvent('change'); await r0.locator('.oe-l').fill('8');
    await page.locator('#oe-save').click(); await sleep(600); await settled();
    const n = await page.locator('#oe-list tbody tr').count(); if (n < 1) throw new Error('oil entry not saved: ' + (await page.locator('#oe-err').textContent()));
    await shot('o8-oil-saved', 1); await nav('/oils'); await page.waitForSelector('#oil-sum'); await shot('o9-oils-after', 1);
  });
  await step('flow oils: extra compartment for one machine', async () => {
    await nav('/oils/setup'); await sleep(300); await pick('#os-xm', '777D-03'); await sleep(600);
    if (await page.locator('#os-xb').isHidden()) throw new Error('machine extras card did not open');
    await page.locator('#os-xa').click(); const tr = page.locator('#os-xr tr').last();
    await tr.locator('.sc').fill('مبرّد فرامل إضافي'); await tr.locator('.sf').selectOption({ index: 1 }); await tr.locator('.sl').fill('40'); await tr.locator('.si').fill('500');
    await page.locator('#os-xs').click(); await sleep(500); await shot('o4b-oil-machine-extra', 1);
    const m3 = (await api('GET', '/api/machines?q=777D-03&limit=1'))[0];
    const sp = await api('GET', '/api/oils/specs?machine_id=' + m3.id); if (!sp.some(x => x.compartment === 'مبرّد فرامل إضافي' && x.extra)) throw new Error('extra compartment not saved: ' + (await page.locator('#os-xe').textContent()));
    const m1 = (await api('GET', '/api/machines?q=777D-01&limit=1'))[0];
    if ((await api('GET', '/api/oils/specs?machine_id=' + m1.id)).some(x => x.extra)) throw new Error('extra compartment leaked to another machine');
  });
  await step('flow oils: response lost after saving, retry is stored once', async () => {
    await nav('/oils/entry'); const n0 = await page.locator('#oe-list tbody tr').count(); const r0 = page.locator('#oe-rows tr').first();
    await pick('#oe-rows tr:first-child .oe-m', '777D-01'); await sleep(300);
    await r0.locator('.oe-c').fill('المحرك'); await r0.locator('.oe-c').dispatchEvent('change'); await r0.locator('.oe-l').fill('3');
    let hit = 0;   // أول حفظ يصل الخادم ويُحفظ، ثم «تنقطع الشبكة» قبل وصول الرد للمتصفح
    await page.route('**/api/oils/entries', async route => { if (route.request().method() !== 'POST' || hit++) return route.continue(); await route.fetch(); await route.abort('failed'); });
    await page.locator('#oe-save').click(); await sleep(800);
    if (hit !== 1) throw new Error('first save not intercepted');
    const again = page.waitForResponse(r => r.url().endsWith('/api/oils/entries') && r.request().method() === 'POST');
    await page.locator('#oe-save').click(); const body = await (await again).json(); await sleep(600); await settled();
    await page.unroute('**/api/oils/entries');
    if (!body.duplicate) throw new Error('retry was not recognised as the same save: ' + JSON.stringify(body));
    const n1 = await page.locator('#oe-list tbody tr').count(); if (n1 !== n0 + 1) throw new Error('expected ' + (n0 + 1) + ' lines, got ' + n1);
  });
  await step('menu: oils section with 5 pages', async () => {
    await nav('/dashboard');
    const n = await page.evaluate(() => { const g = [...document.querySelectorAll('#topnav .tn-grp')].find(x => x.querySelector('a[href="#/oils/waste"]')); return g ? g.querySelectorAll('.tn-menu a').length : 0; });
    if (n !== 5) throw new Error('oils section has ' + n + ' pages');
  });
  await step('flow oils: warehouse issue to point, waste pickup', async () => {
    await nav('/vouchers/new/OUT'); await page.locator('input[name="v-dest"][value="p"]').check(); await sleep(200);
    if (!(await page.locator('#v-pt-f').isVisible()) || await page.locator('#v-mach-f').isVisible()) throw new Error('point destination not toggled');
    await shot('o11-out-to-point', 1);
    await nav('/oils/waste'); await page.locator('[data-wt]').first().click(); await sleep(200);
    await page.locator('#wt-pk').click(); await fill({ liters: '5' }); await submit(); await sleep(500);
    if ((await page.locator('#wt-a tbody tr').count()) < 1) throw new Error('pickup not archived');
    await shot('o12-waste-after', 1);
  });
  await step('CSP-safe navigation buttons (data-go / data-back)', async () => {
    await nav('/dashboard'); await page.locator('main [data-go="#/vouchers/new/OUT"]').first().click();
    await page.waitForFunction(() => location.hash === '#/vouchers/new/OUT', null, { timeout: 5000 });
    await nav('/wc/new'); await page.locator('[data-back]').first().click();
    await page.waitForFunction(() => location.hash !== '#/wc/new', null, { timeout: 5000 });
  });
  await step('status indicator: corner, colour, details', async () => {
    await nav('/dashboard');
    await page.waitForFunction(() => document.querySelector('#hp.hp-ok, #hp.hp-warn'), null, { timeout: 8000 });
    const pos = await page.evaluate(() => { const h = document.querySelector('#hp').getBoundingClientRect(), u = document.querySelector('#user-menu').getBoundingClientRect(); return { h: h.left, u: u.left }; });
    if (LANG === 'ar' ? !(pos.h < pos.u) : !(pos.h > pos.u)) throw new Error('indicator not in the corner ' + JSON.stringify(pos));
    await page.locator('#hp .hp-btn').click(); await page.waitForSelector('#hp .hp-pop', { timeout: 3000 });
    const rows = await page.locator('#hp .hp-pop .hp-row').count();
    if (rows < 5) throw new Error('expected server, network, internet, standby, backup rows; got ' + rows);
    const txt = await page.locator('#hp .hp-pop').innerText();
    if (LANG === 'en' && /[\u0600-\u06FF]/.test(txt)) throw new Error('untranslated status text: ' + txt.slice(0, 200));
    await shot('status-indicator');
    await page.locator('#hp .hp-pop [data-a="recheck"]').click(); await sleep(400);
    await page.keyboard.press('Escape'); await sleep(100);
    if (await page.locator('#hp .hp-pop').count()) throw new Error('popover did not close on Escape');
  });
  await step('flow stocktake count/approve', async () => {
    await nav('/stocktakes/' + ids.st); const inps = page.locator('#sd-tbl [data-c]'); const n = await inps.count(); if (!n) throw new Error('no lines');
    await inps.first().fill('0'); await inps.first().dispatchEvent('change'); await sleep(200); await page.locator('#sd-save').click(); await sleep(500);
    await page.locator('#sd-ap').click(); await confirmOk(); await shot('71-stocktake-approved');
  });
  await step('flow used part repair cycle', async () => {
    await nav('/used'); await page.locator('#u-add').click(); await fill({ part_no: '10R-0001', description: 'دينمو 24 فولت', serials: 'ALT-UI-1', machine_code: '777D-03', hour_meter: '12000', reason: 'لا يشحن', person: 'فادي', condition: 'repair' }); await submit();
    const u = (await api('GET', '/api/units?kind=part&q=ALT-UI-1'))[0]; await nav('/units/' + u.id);
    await page.locator('#u-rep').click(); await fill({ vendor_name: 'ورشة الكهرباء والتوربو الفنية', reason: 'إعادة لف' }); await submit();
    await page.locator('#u-recv').click(); await fill({ job_no: 'JOB-551', invoice_no: 'R-889', cost: '85' }); await top().locator('.mf .btn.primary').click(); await sleep(600);
    await top().locator('.mf .btn.primary').click(); await settled();   // «تسجيل إنجاز العمل الآن؟» ← نعم
    if (!/#\/wc\/new\?repair=/.test(page.url())) throw new Error('not on work completion form: ' + page.url());
    if (!(await page.locator('#w-mat').inputValue()).includes('ALT-UI-1')) throw new Error('work completion not prefilled');
    await page.locator('#w-aft').fill('تم الإصلاح والفحص على جهاز الاختبار'); if (!(await page.locator('#w-bef').inputValue())) await page.locator('#w-bef').fill('تسريب زيت من المضخة'); await page.locator('#w-title').fill('Hydraulic pump'); await page.locator('#w-save').click(); await settled();
    if (!/#\/wc\/\d+$/.test(page.url())) throw new Error('work completion not saved: ' + page.url() + ' ' + await page.locator('#w-err').textContent());
    await shot('72a-wc-detail', 1);
    await page.evaluate(() => { window.__printed = 0; }); await page.locator('#wd-p').click(); await sleep(500);
    const wp = await page.locator('#print-area').textContent(); await page.evaluate(() => { document.body.classList.remove('printing'); document.querySelector('#print-area').innerHTML = ''; });
    if (!wp.includes('ALT-UI-1') || !wp.includes(LANG === 'en' ? 'Supply and Procurement Department' : 'دائرة التزويد والمشتريات المحترمين')) throw new Error('work completion print: ' + wp.slice(0, 200));
    await nav('/units/' + u.id);
    await page.locator('#u-mount').click(); await fill({ machine: '777D-01', hour_meter: '99990' }); await submit(); await shot('72-unit-mounted', 1);
    await nav('/repairs'); await shot('73-repairs-after', 1);
  });
  await step('flow custody handover and return', async () => {
    await nav('/vouchers/new/CUS'); await pick('#v-emp', 'جمال');
    const it = (await api('GET', '/api/items?limit=300')).rows.find(x => x.qty >= 3);
    const sc = page.locator('#v-scan input'); await sc.fill(it.part_no); await sc.press('Enter'); await page.locator('#v-lines tr[data-i]').first().waitFor({ timeout: 5000 });
    await page.locator('#v-save').click(); await settled();
    if (!/#\/vouchers\/\d+/.test(page.url())) throw new Error('custody voucher not saved: ' + await page.locator('#v-err').textContent());
    await shot('76a-custody-voucher', 1);
    await page.locator('#vd-cr').click(); await sleep(400); await top().locator('.mf .btn.primary').click(); await settled();
    if (!/#\/vouchers\/\d+/.test(page.url()) || !(await page.locator('h1').textContent()).match(/CUR|عهدة|custody/i)) throw new Error('custody return not saved');
    await nav('/custody'); await sleep(500); await shot('76b-custody-list', 1);
  });
  await step('new pages: daily log, repaired, work completions, machine log, numbering', async () => {
    await nav('/daily'); await sleep(500); if (!(await page.locator('#dl-t tbody tr').count())) throw new Error('daily log month empty');
    await page.locator('#dl-t tbody tr').first().click(); await settled(); await sleep(400);
    if (!(await page.locator('#dl-t tbody tr').count())) throw new Error('daily log day empty'); await shot('77a-daily-day', 1);
    await nav('/repaired'); await sleep(400); await shot('77b-repaired', 1);
    await nav('/wc'); await sleep(400); if (!(await page.locator('#wc-t tbody tr').count())) throw new Error('work completions list empty'); await shot('77c-wc-list', 1);
    await nav('/costs/log?m=777D-01'); await sleep(900); if (!(await page.locator('#ml-tb tbody tr').count())) throw new Error('machine log empty'); await shot('77d-machine-log', 1);
    await nav('/numbering'); await sleep(400); await shot('77e-numbering', 1);
    await nav('/section/filters'); await sleep(500); if (!(await page.locator('.wh-bar #wh-q').count())) throw new Error('warehouse search bar missing');
    await page.locator('#wh-q').fill('1R-07'); await sleep(900); if (!(await page.locator('#wh-res .sr-row, #wh-res a').count())) throw new Error('warehouse global search no results');
    await shot('77f-wh-search', 1);
  });
  await step('preventive maintenance: board, setup, service, S.O.S', async () => {
    await nav('/pm'); await sleep(600); if (!(await page.locator('#pm-t tbody tr').count())) throw new Error('PM board empty'); await shot('78a-pm-board', 1);
    const due = await api('GET', '/api/pm/due'); let d = due[0];
    const kit0 = await api('GET', '/api/pm/kit/' + d.machine_id + '?level=' + d.next_level);
    const rin = await api('POST', '/api/vouchers', { type: 'IN', lines: kit0.map(i => ({ item_id: i.item_id, qty: i.qty + 5, unit_cost: 10 })) });
    if (!rin.no) throw new Error('stock top-up: ' + JSON.stringify(rin));
    await nav('/pm/setup?m=' + d.machine_id); await sleep(700);
    if (!(await page.locator('.pm-iv.on').count())) throw new Error('no active intervals in setup');
    const add = page.locator('.pm-iv.on [data-add]').first(); await add.type('1R-07', { delay: 20 }); await sleep(600); await page.locator('.pm-iv.on .ac-list:not(.hidden) div[data-i]').first().click(); await sleep(200);
    await page.locator('#ps-save').click(); await settled(); await sleep(300); const err = await page.locator('#ps-e').textContent(); if (err) throw new Error('setup save: ' + err);
    await shot('78b-pm-setup', 1);
    await nav('/pm/service?m=' + d.machine_id + '&level=' + d.next_level); await sleep(900);
    if (!(await page.locator('#sv-kit tbody tr').count())) throw new Error('service kit empty');
    await pick('#sv-e', 'جمال'); await shot('78c-pm-service', 1);
    await page.locator('#sv-s').click();
    for (let k = 0; k < 3; k++) {
      await page.locator('#modals .overlay').first().waitFor({ timeout: 8000 }).catch(() => {}); await sleep(300);
      const ov = top(); if (!(await page.locator('#modals .overlay').count())) break;
      const t = await ov.textContent();
      if (/محجوزة|reserved/i.test(t)) { await ov.locator('.mf .btn').first().click(); await sleep(1200); continue; }
      await ov.locator('.mf .btn:not(.primary)').last().click().catch(() => {}); await settled(); break;
    }
    const after = (await api('GET', '/api/pm/due')).find(x => x.machine_id === d.machine_id); if (!(after.due_at > d.hour_meter)) throw new Error('service not recorded: ' + (await page.locator('#sv-err').textContent()));
    await nav('/pm/sos?m=' + (await api('GET', '/api/machines?q=777D-01&limit=1'))[0].id + '&c=engine'); await sleep(900);
    if (!(await page.locator('.trend').count())) throw new Error('S.O.S trend charts missing'); await shot('78d-pm-sos', 1);
    await page.locator('#so-t tbody tr').first().click(); await settled(); await sleep(400); await shot('78e-pm-sos-detail', 1);
    await nav('/pm/meters'); await sleep(400); await shot('78f-pm-meters', 1);
    const pend = await api('GET', '/api/pm/samples-pending'); if (!pend.length) throw new Error('no pending demo sample');
    await nav('/pm/sos/' + pend[0].id + '?result=1'); await sleep(700);
    await top().locator('[data-el="fe"]').fill('22'); await top().locator('.mf .btn.primary').click(); await settled(); await sleep(400);
    if ((await api('GET', '/api/pm/samples/' + pend[0].id)).status === 'pending') throw new Error('result not saved'); await shot('78g-pm-sos-result', 1);
    await nav('/dashboard'); await sleep(700); if (!(await page.locator('#d-pm').count())) throw new Error('PM reminders missing on dashboard');
  });
  await step('S.O.S PDF report: preview, unread fields highlighted, save + attach + previous samples', async () => {
    const mc = await api('POST', '/api/machines', { code: 'SOS-UI-01', type: 'شاحنة قلاب', model: '777D', serial_no: 'FDX00011', site: 'خام 14' }); if (!mc.id) throw new Error('machine: ' + JSON.stringify(mc));
    await nav('/pm/sos'); await sleep(500);
    const [fc] = await Promise.all([page.waitForEvent('filechooser'), page.locator('#so-pdf').click()]);
    await fc.setFiles(path.join(__dirname, '..', 'tests', 'fixtures', 'sos', 'sos_fd_left_777.pdf')); await sleep(1500);
    const pv = top(); const t = await pv.textContent();
    if (!t.includes('SOS-UI-01')) throw new Error('machine not matched by serial');
    if (!(await pv.locator('.sos-miss').count())) throw new Error('unread field (oil hours) not highlighted');
    if (await pv.locator('#sp-oh').inputValue() !== '') throw new Error('empty Meter On Fluid must stay empty');
    if (await pv.locator('[data-el="fe"]').inputValue() !== '96') throw new Error('Fe not read');
    if (!(await pv.locator('#sp-c').inputValue())) await pv.locator('#sp-c').selectOption({ index: 1 });
    await sleep(700); await shot('78h-pm-sos-pdf-preview', 1); await pv.locator('#sp-ap').check();
    await pv.locator('.mf .btn.primary').click(); await sleep(1500); await settled();
    const rows = await api('GET', '/api/pm/samples?machine_id=' + mc.id); if (rows.length !== 3) throw new Error('expected current + 2 previous, got ' + rows.length);
    const cur = rows.find(r => r.status === 'monitor'); if (!cur || cur.files !== 1) throw new Error('report not attached');
    await shot('78i-pm-sos-pdf-saved', 1);
  });
  await step('S.O.S: convert old samples to compartment names (review list)', async () => {
    const plan = await api('GET', '/api/pm/sos-legacy'); if (!plan.total) throw new Error('no legacy demo samples');
    await nav('/pm/sos'); await page.locator('#so-lg').click(); await sleep(700);
    const box = top(); if (!(await box.textContent()).includes(plan.auto.length ? plan.auto[0].to : '')) throw new Error('auto mapping not shown');
    await shot('78j-pm-sos-legacy', 1);
    await box.locator('.mf .btn.primary').click(); await sleep(900); await settled();
    const after = await api('GET', '/api/pm/sos-legacy'); if (plan.auto.length && after.auto.length) throw new Error('auto rows not converted');
  });
  await step('major components: matrix, part history, add repair, reports', async () => {
    const xb = require('fs').readFileSync(path.join(__dirname, '..', 'tests', 'fixtures', 'mc_test.xlsx')).toString('base64');
    const ri = await api('POST', '/api/comp/import', { filename: 'mc.xlsx', data: xb }); if (!ri.events) throw new Error('import: ' + JSON.stringify(ri));
    await nav('/components?class=dump_truck'); await sleep(800);
    if (!(await page.locator('.cm-mx .cm-c').count())) throw new Error('matrix empty'); await shot('79a-components', 1);
    await page.locator('.cm-mx td.cm-c.k-failure, .cm-mx td.cm-c').first().click(); await sleep(700);
    const box = top(); await box.locator('[data-f="description"]').first().fill('تبديل بخاخات من الاختبار'); await box.locator('[data-f="machine_hm"]').first().fill('50100'); await box.locator('[data-f="vendor"]').first().fill('الجرارات');
    await box.locator('#cc-s').click(); await sleep(800);
    if (!(await box.textContent()).includes('تبديل بخاخات من الاختبار')) throw new Error('event not shown in history'); await shot('79b-component-card', 1);
    await page.keyboard.press('Escape'); await sleep(300);
    await nav('/components?class=dump_truck&view=analysis'); await sleep(600); await shot('79c-components-analysis', 1);
    await nav('/pm/reports'); await sleep(800); if (!(await page.locator('#pr-m tbody tr').count())) throw new Error('PM report empty'); await shot('79d-pm-reports', 1);
  });
  await step('GET: active sets, analysis, install from voucher', async () => {
    await nav('/get'); await sleep(700); if (!(await page.locator('#gt-t tbody tr').count())) throw new Error('no active GET sets'); await shot('80a-get-active', 1);
    await page.locator('#gt-v button[data-v="analysis"]').click(); await sleep(700); if (!(await page.locator('#ga-t tbody tr').count())) throw new Error('no analysis'); await shot('80b-get-analysis', 1);
    const ms = await api('GET', '/api/machines?q=D9R-01'); const m = ms.find(x => x.code === 'D9R-01');
    const it = (await api('GET', '/api/items?q=6Y-1937&limit=5')).rows.find(x => x.part_no === '6Y-1937');
    const v = await api('POST', '/api/vouchers', { type: 'OUT', machine_id: m.id, receiver_name: 'فادي', hour_meter: m.hour_meter + 20, lines: [{ item_id: it.id, qty: 2 }] });
    if (!v.id) throw new Error('voucher: ' + JSON.stringify(v));
    await nav('/vouchers/' + v.id + '?get=1'); await sleep(900);
    const box = top(); if (!(await box.textContent()).toLowerCase().includes('end bit')) throw new Error('GET install modal not shown'); await shot('80c-get-from-voucher', 1);
    await box.locator('.mf .btn.primary').click(); await sleep(800);
    const fv = await api('GET', '/api/get/from-voucher/' + v.id); if (!fv.done) throw new Error('install not saved');
  });
  await step('tires: fleet map, tread depth, needs, sheet import preview', async () => {
    await nav('/tires'); await sleep(900); if (!(await page.locator('.tm-card').count())) throw new Error('tire map empty'); await shot('81a-tire-map', 1);
    await page.locator('#tm-c [data-c="wheel_loader"]').click(); await sleep(700); await shot('81b-tire-map-loaders', 1);
    await page.locator('.tm-card [data-dp]').first().click(); await sleep(500);
    const box = top(); const inp = box.locator('[data-u]').first(); await inp.fill('19.5'); await shot('81c-tire-depth-form', 1);
    await box.locator('.mf .btn.primary').click(); await sleep(900); if (await page.locator('#modals .overlay').count()) throw new Error('depth form did not close');
    await page.locator('#t-tabs [data-t="needs"]').click(); await sleep(800); if (!(await page.locator('#tn-t tbody tr').count())) throw new Error('needs empty'); await shot('81d-tire-needs', 1);
    const [fc] = await Promise.all([page.waitForEvent('filechooser'), page.locator('#t-imp').click()]);
    await fc.setFiles(path.join(__dirname, '..', 'tests', 'fixtures', 'tires_sheet.xlsx')); await sleep(1500);
    const pv = top(); if (!(await pv.textContent()).includes('777D - 35')) throw new Error('import preview missing machines'); await shot('81e-tire-import-preview', 1);
    await page.keyboard.press('Escape'); await sleep(300);
  });
  await step('standby replication card: enable, key shown, disable', async () => {
    await nav('/settings?tab=dv'); await sleep(900); await page.locator('#rp-on').click(); await sleep(1200);
    if (!(await page.locator('#rp-tok').count())) throw new Error('no key; toasts=' + (await page.locator('#toasts').textContent()) + ' html=' + (await page.locator('#replica').innerHTML()).slice(0, 300));
    const tok = (await page.locator('#rp-tok').textContent()).trim(); if (tok.length < 20) throw new Error('no pairing key');
    await page.locator('#replica').scrollIntoViewIfNeeded(); await shot('82a-replica-primary', 1);
    await page.locator('#rp-off').click(); await sleep(400); await top().locator('.mf .btn').first().click(); await sleep(900);
    if (!(await page.locator('#rp-on').count())) throw new Error('not disabled');
  });
  await step('phone notifications: admin enables, user subscribes', async () => {
    await nav('/settings?tab=nt'); await sleep(900);
    const c = page.locator('#ntfy-adm'); await c.scrollIntoViewIfNeeded();
    await c.locator('[name=ntfy_enabled]').setChecked(true); await c.locator('#nt-asave').click(); await sleep(900);
    await page.locator('#um-btn').click(); await page.locator('#um [data-a=ntfy]').click(); await sleep(700);
    await top().locator('#nt-save').click(); await sleep(900);
    const t = await top().textContent(); if (!/arkan-[0-9a-f]{20}/.test(t)) throw new Error('topic not shown');
    await shot('83-phone-alerts', 1); await page.keyboard.press('Escape'); await sleep(300);
    await api('POST', '/api/notify/settings', { ntfy_enabled: 0, ntfy_server: 'https://ntfy.sh', ntfy_interval_min: 15, ntfy_daily_hour: 7 });
  });
  await step('flow tire register/mount/dismount', async () => {
    await nav('/tires'); await page.locator('#t-new').click(); const opt = await top().locator('[name=item_id] option').nth(1).getAttribute('value');
    await fill({ item_id: opt, size: '24.00R35', brand: 'Michelin XDR2', mfg_year: '2025', serials: 'UI-TIRE-1' }); await submit();
    const t = (await api('GET', '/api/units?kind=tire&q=UI-TIRE-1'))[0]; await nav('/units/' + t.id);
    // الإطار المسجّل يُصرف من المستودع، ثم يؤكد المهندس التركيب (بناء .8)
    await page.locator('#u-issue').click(); await pick('#ty-m', 'MB-02'); await shot('74a-tyre-yard-issue'); await submit();
    await nav('/units/' + t.id); await page.locator('#u-fit').click(); await sleep(500);
    await fill({ hour_meter: '150000' }); await top().locator('[name="confirm"]').setChecked(true); await top().locator('#ty-pos').selectOption('أمامي يسار'); await shot('74b-tyre-fit'); await submit();
    const u2 = await api('GET', '/api/units/' + t.id); if (u2.status !== 'mounted' || u2.position !== 'أمامي يسار') throw new Error('tyre not fitted: ' + u2.status);
    await nav('/units/' + t.id); await page.locator('#u-dis').click(); await fill({ hour_meter: '150250', reason: 'قطع / جرح' }); await submit(); await shot('74-tire-cycle', 1);
  });
  await step('flow tyre two-step: OUT voucher with S/N -> pending -> fit -> report', async () => {
    await nav('/vouchers/new/OUT'); await pick('#v-mach', '777D-01'); await pick('#v-emp', 'إبراهيم');
    const sc = page.locator('#v-scan input'); await sc.fill('TYR-2700R49'); await sc.press('Enter'); await page.locator('#v-lines tr[data-i]').first().waitFor({ timeout: 5000 });
    if (!(await page.locator('#v-lines .tyre-box').count())) throw new Error('tyre box missing');
    await page.locator('#v-lines [data-f="qty"]').first().fill('2'); await sleep(200);
    if ((await page.locator('#v-lines [data-ty$=":serial_no"]').count()) !== 2) throw new Error('tyre rows != qty');
    await page.locator('#v-lines [data-ty="0:0:serial_no"]').fill('UI-TY-01'); await page.locator('#v-lines [data-ty="0:0:spec"]').fill('L5');
    await page.locator('#v-save').click(); await sleep(700); const e1 = await page.locator('#v-err').textContent(); if (!e1) throw new Error('expected S/N error for 2nd tyre');
    await page.locator('#v-lines [data-ty="0:1:serial_no"]').fill('UI-TY-02'); await shot('76a-out-tyres');
    await page.locator('#v-save').click(); await page.waitForFunction(() => /#\/vouchers\/\d+/.test(location.hash), null, { timeout: 8000 }); await settled();
    await nav('/tires?tab=pending'); await sleep(500); if (!(await page.locator('.pend').count())) throw new Error('pending list empty'); await shot('76b-tyre-pending', 1);
    await page.locator('[data-fit]').first().click(); await sleep(700);
    await top().locator('[name="confirm"]').setChecked(true); await fill({ depth: '75' }); await shot('76c-tyre-fit-grid');
    if (!(await top().locator('.tm-seat').count())) throw new Error('operator seat marker missing');
    await top().locator('#ty-pos').selectOption('احتياط'); await submit();
    await nav('/tires?tab=report'); await page.locator('#tr-s').selectOption('all'); await page.locator('#tr-go').click(); await sleep(900);
    if (!(await page.locator('#tr-1 tbody tr').count())) throw new Error('report empty'); await shot('76d-tyre-report', 1);
    await page.locator('#tr-p').click(); await sleep(500);
  });
  await step('flow user create', async () => {
    await nav('/users'); await page.locator('#us-add').click(); await fill({ full_name: 'مستخدم تجربة', username: 'uitest', password: 'test1234', role: 'storekeeper' }); await top().locator('[data-p="invoices_view"]').setChecked(true); await shot('75-user-form');
    await top().locator('.mf .btn.primary').click(); await sleep(600); await settled();
    const us = await api('GET', '/api/users'); const u = us.find(x => x.username === 'uitest'); if (!u || u.role !== 'custom') throw new Error('user not saved as custom: ' + JSON.stringify(u && u.role));
  });
  await step('flow master data', async () => {
    await nav('/master'); await page.locator('#ms-add').click(); await fill({ name: 'موظف تجربة', job_title: 'سائق' }); await submit();
  });
  await step('flow settings backup', async () => {
    const ext = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_ext_'));
    await nav('/settings?tab=bk'); await page.locator('[name=backup_dir_extra]').fill(ext); await page.locator('#bk-save').click(); await sleep(800); await settled();
    await page.locator('#bk-now').click(); await sleep(2500); await settled(); await shot('76-settings-after', 1);
    const files = fs.readdirSync(ext); if (!files.length) throw new Error('extra backup folder empty');
  });
  await step('flow delete api key', async () => {
    await api('PUT', '/api/settings', { ai_provider: 'openai', ai_model: 'qwen3.5:4b', ai_api_key: 'sk-ant-api03-TESTKEYhFQY' });
    await nav('/settings?tab=dev'); if (!(await page.locator('#ai-key-del').count())) throw new Error('delete button missing');
    await page.locator('#ai-key-del').click(); await sleep(200); await confirmOk(); await sleep(300);
    const s = await api('GET', '/api/settings'); if (s.ai_api_key_set) throw new Error('key still saved');
    if (await page.locator('#ai-key-del').count()) throw new Error('button still shown'); await shot('76b-key-deleted');
  });
  await step('flow report machine-cost select', async () => {
    await nav('/reports/machine-cost'); await pick('#rm-m', 'PU-01'); await sleep(800); await settled(); await shot('77-r-vehicle', 1);
    await page.locator('#r-print').click(); await sleep(300); await page.emulateMedia({ media: 'print' }); await page.evaluate(() => document.body.classList.add('printing')); await shot('78-r-vehicle-print', 1); await page.emulateMedia({ media: 'screen' }); await page.evaluate(() => { document.body.classList.remove('printing'); });
  });
  await step('flow global search', async () => {
    await page.locator('#gsearch').fill('22-15873'); await sleep(900); const t = await page.locator('#gs-res').textContent(); if (!/PU-01/.test(t)) throw new Error('search: ' + t); await shot('79-search');
    await page.locator('#gsearch').fill('');
  });
  await step('flow assistant disabled msg', async () => { await nav('/assistant'); const d = await page.locator('#as-in').isDisabled(); if (!d) throw new Error('should be disabled'); });

  // ---------- 1.1.0 flows
  await step('flow dashboard search: double-click opens item card', async () => {
    await nav('/dashboard'); await page.locator('#ds-q').fill('1R-0750'); await page.locator('#ds-res .sr-main').first().waitFor({ timeout: 6000 });
    await page.locator('#ds-res .sr-main').first().dblclick(); await page.waitForFunction(() => /^#\/items\/\d+$/.test(location.hash), null, { timeout: 6000 }); await settled();
  });
  await step('flow search: click opens section with row highlighted', async () => {
    await nav('/search?q=1R-0750'); await page.locator('#sq-res .sr-main').first().waitFor({ timeout: 6000 });
    await page.locator('#sq-res .sr-main').first().click(); await page.waitForFunction(() => /^#\/section\/filters/.test(location.hash), null, { timeout: 6000 }); await settled();
    await page.locator('#s-items tr.hl').first().waitFor({ timeout: 6000 }); await shot('p70-section-highlight');
  });
  await step('flow add machine and add repair shop open their forms', async () => {
    await nav('/machines?add=1'); await top().waitFor({ timeout: 6000 }); await shot('p71-add-machine');
    if (/add=1/.test(await page.evaluate(() => location.hash))) throw new Error('add=1 not consumed'); await page.evaluate(() => { document.querySelector('#modals').innerHTML = ''; });
    await nav('/master?tab=suppliers&kind=repair&add=1'); await top().waitFor({ timeout: 6000 });
    const k = await top().locator('[name="kind"]').inputValue(); if (k !== 'repair') throw new Error('kind=' + k);
    await fill({ name: 'ورشة اختبار الواجهة' }); await submit();
    const t = await page.locator('#ms-tb').textContent(); if (!/ورشة اختبار الواجهة/.test(t)) throw new Error('repair shop not listed');
  });
  await step('flow Eid: floating button opens panel and can be dragged', async () => {
    await nav('/dashboard'); await page.evaluate(() => { document.body.classList.remove('rd-has-tb'); document.querySelector('#toasts').innerHTML = ''; const sl = window.getSelection(); if (sl) sl.removeAllRanges(); }); const f = page.locator('#eid-fab'); await f.waitFor({ timeout: 6000 });
    const b0 = await f.boundingBox(); await page.mouse.move(b0.x + 20, b0.y + 20); await page.mouse.down(); await page.mouse.move(720, 420, { steps: 8 }); await page.mouse.up(); await sleep(200);
    const b1 = await f.boundingBox(); if (Math.abs(b1.x - b0.x) < 100) throw new Error('not dragged');
    if (!(await page.locator('#eid-panel').evaluate(e => e.classList.contains('hidden')))) throw new Error('drag opened the panel');
    await f.click(); await page.locator('#eid-panel:not(.hidden)').waitFor({ timeout: 3000 }); await shot('p72-eid-panel');
    await page.locator('#eid-panel [data-close]').click();
    await nav('/assistant'); if (await f.isVisible()) throw new Error('fab visible on assistant page');
    await page.evaluate(() => document.body.classList.add('rd-has-tb'));
  });
  await step('flow Eid: taskbar button opens panel on desktop', async () => {
    await nav('/dashboard'); await page.locator('#rd-tb [data-p=eid]').click(); await page.locator('#eid-panel:not(.hidden)').waitFor({ timeout: 3000 });
    const b = await page.locator('#eid-panel').boundingBox(); if (!b || b.y + b.height > 900 - 50) throw new Error('panel covers taskbar ' + JSON.stringify(b));
    await page.locator('#eid-panel [data-close]').click();
  });
  await step('flow UX: taskbar tasks, bell, Ctrl+K palette, shift note, calendar, theme', async () => {
    await nav('/dashboard'); await page.locator('#ux-tasks .it, #ux-tasks .empty-state').first().waitFor({ timeout: 8000 });
    await page.locator('#rd-tb .tasks').click(); await page.locator('.rd-pop .it, .rd-pop .empty').first().waitFor({ timeout: 6000 }); await shot('p72b-tasks');
    await page.locator('#rd-tb [data-p=bell]').click(); await page.locator('.rd-pop').waitFor({ timeout: 3000 });
    await page.keyboard.press('Escape'); await page.mouse.click(700, 300);
    await page.keyboard.press('Control+k'); await page.locator('.rd-cmd input').waitFor({ timeout: 3000 }); await page.keyboard.type(LANG === 'en' ? 'out 777' : 'صرف 777', { delay: 20 });
    await page.locator('.rd-cmd .r.sel').waitFor({ timeout: 6000 }); await page.waitForFunction(() => [...document.querySelectorAll('.rd-cmd .r')].some(r => /777/.test(r.textContent)), null, { timeout: 6000 }); await shot('p72c-palette');
    await page.keyboard.press('Enter'); await page.waitForFunction(() => /^#\/vouchers\/new\/OUT/.test(location.hash), null, { timeout: 6000 }); await settled();
    await page.locator('#rd-tb [data-p=note]').click(); await page.locator('.rd-pop textarea').fill('UI test shift note'); await page.locator('.rd-pop [data-pr=urgent]').click(); await page.locator('#ux-n-save').click();
    await page.waitForFunction(() => [...document.querySelectorAll('.rd-pop .nl')].some(n => /UI test shift note/.test(n.textContent)), null, { timeout: 6000 }); await shot('p72d-shift-note');
    const notes = await api('GET', '/api/shift-notes'); if (!notes.some(n => n.body === 'UI test shift note' && n.priority === 'urgent')) throw new Error('note not saved');
    await page.mouse.click(700, 300); await nav('/dashboard'); await page.locator('.rd-clock').click(); await page.locator('.rd-cal .g .c').first().waitFor({ timeout: 6000 }); await shot('p72e-calendar');
    await page.mouse.click(700, 500);
    await page.locator('.rd-theme').click(); if ((await page.evaluate(() => document.documentElement.dataset.theme)) !== 'dark') throw new Error('theme not dark'); await shot('p72f-dark'); await page.locator('.rd-theme').click();
  });
  await step('flow UX: dashboard customize saved, breadcrumb back restores place', async () => {
    await nav('/dashboard'); await page.locator('#ux-d-edit').click(); await page.locator('.ux-w[data-w=search] [data-hide]').click(); await page.locator('#ux-d-edit').click(); await sleep(400);
    const p = await api('GET', '/api/me/prefs/dash_widgets'); if (!p.data || !p.data.hidden.includes('search')) throw new Error('pref not saved ' + JSON.stringify(p));
    if (await page.locator('.ux-w[data-w=search]').isVisible()) throw new Error('search still visible');
    await page.locator('#ux-d-edit').click(); await page.locator('#ux-d-reset').click(); await page.locator('#ux-d-edit').click(); await sleep(300);
    await nav('/inventory'); await page.evaluate(() => window.scrollTo(0, 600)); await sleep(500);
    await page.locator('#main table.tbl tbody tr[data-i]').nth(6).dblclick(); await page.waitForFunction(() => /^#\/items\/\d/.test(location.hash), null, { timeout: 6000 }); await settled();
    if (!(await page.locator('#rd-crumb .back').isVisible())) throw new Error('no back button');
    await page.locator('#rd-crumb .back').click(); await page.waitForFunction(() => location.hash === '#/inventory', null, { timeout: 6000 }); await settled(); await sleep(600);
    const y = await page.evaluate(() => window.scrollY); if (y < 300) throw new Error('scroll not restored ' + y);
    await page.locator('#main .rd-restore').waitFor({ timeout: 3000 }); await page.locator('#main tr.rd-here').waitFor({ timeout: 3000 }); await shot('p72g-restore');
  });
  await step('flow cost center: row drills down with a filter chip', async () => {
    await nav('/costs'); await page.locator('#cc-out tbody tr[data-i]').first().click(); await page.locator('#cc-f .chip').first().waitFor({ timeout: 6000 }); await settled(); await shot('p73-costs-drill', 1);
  });
  await step('flow invoice screen: issue vouchers and image box', async () => {
    const inv = await api('GET', '/api/invoices?status='); const one = (inv.rows || inv).find(x => x.received_value > 0) || (inv.rows || inv)[0];
    await nav('/invoices/' + one.id); await page.locator('#ivd-o').waitFor(); await page.locator('#ivd-att [data-cam]').waitFor(); await shot('p74-invoice', 1);
  });
  await step('flow settings: signatures and scanner cards', async () => {
    await nav('/settings?tab=pr'); const n = await page.locator('#sg-rows tbody tr').count(); if (n !== 4) throw new Error('signers rows=' + n);
    if (!(await page.locator('#sc-save').count())) throw new Error('scanner card missing'); await page.locator('#sg-rows').scrollIntoViewIfNeeded(); await shot('p75-settings-signers');
  });
  await step('flow settings tabs: one pane shown, tab kept in link and after save, search', async () => {
    await nav('/settings');
    const tabs = await page.locator('.set-tabs [data-tab]').count(); if (tabs !== 7) throw new Error('tabs=' + tabs);
    if ((await page.locator('.set-pane.on').count()) !== 1 || !(await page.locator('.set-pane.on[data-pane=bk] #bk-save').count())) throw new Error('backup pane not default');
    if ((await page.locator('.set-strip > button').count()) < 3) throw new Error('status strip missing');
    await page.locator('.set-tabs [data-tab=gn]').click(); await sleep(150);
    if (!(await page.locator('#gn-save').isVisible()) || await page.locator('#bk-save').isVisible()) throw new Error('tab switch failed');
    if (!(await page.evaluate(() => location.hash)).includes('tab=gn')) throw new Error('tab not in link');
    await page.locator('#gn-save').click(); await sleep(900); await settled();
    if (!(await page.locator('#gn-save').isVisible())) throw new Error('tab lost after save');
    await page.locator('#set-q').fill(LANG === 'en' ? 'DPI' : 'DPI'); await sleep(150);
    if (!(await page.locator('#sc-save').isVisible())) throw new Error('search did not open the scanner tab');
    if (!(await page.locator('.set-tabs [data-tab=bk].dim').count())) throw new Error('search did not dim other tabs');
    await page.locator('.set-strip > button').first().click(); await sleep(200);
    if (!(await page.locator('#bk-save').isVisible())) throw new Error('strip tile did not open its tab');
    await shot('p75b-settings-tabs');
  });
  await step('flow why-this-system screen: menu item, role cards, all sections, links', async () => {
    if (!(await page.locator('#nav a[href="#/why"], .rd-nav a[href="#/why"], a[href="#/why"]').count())) throw new Error('menu item missing');
    await nav('/why');
    if ((await page.locator('[data-wt]').count()) !== 3) throw new Error('tabs != 3');
    const roles = await page.locator('.why-pane[data-p=me]:not([hidden]) .why-role').count(); if (roles !== 3) throw new Error('admin should see 3 role cards, got ' + roles);
    await page.locator('[data-wt=all]').click(); await sleep(150);
    if (!(await page.evaluate(() => location.hash)).includes('tab=all')) throw new Error('tab not in link');
    const links = await page.locator('.why-pane[data-p=all] a.why-go').count(); if (links < 25) throw new Error('links=' + links);
    if (LANG === 'en') { const ar = await page.evaluate(() => (document.querySelector('#main').innerText.match(/[؀-ۿ]+/g) || []).slice(0, 5)); if (ar.length) throw new Error('Arabic left in English: ' + ar.join(' ')); }
    await page.locator('[data-wt=pb]').click(); await sleep(150);
    if ((await page.locator('.why-pane[data-p=pb]:not([hidden]) tbody tr').count()) !== 5) throw new Error('problem rows != 5');
    await page.locator('[data-wt=all]').click(); await sleep(100); await shot('p75c-why');
    await page.locator('.why-pane[data-p=all] a.why-go[href="#/inventory"]').click(); await sleep(100); await settled();
    if (!(await page.evaluate(() => location.hash)).startsWith('#/inventory')) throw new Error('link did not open inventory');
  });
  await step('flow voucher print shows the four signatures', async () => {
    await nav('/vouchers/' + ids.v); await page.evaluate(() => { window.__printed = 0; });
    await page.locator('#vd-p').click(); await sleep(400);
    const sig = await page.evaluate(() => [...document.querySelectorAll('#print-area .sigs4 > div')].map(d => d.textContent));
    if (sig.length !== 4 || !sig[2].includes(LANG === 'en' ? 'Maintenance manager' : 'مدير الصيانة')) throw new Error('signatures: ' + JSON.stringify(sig));
    await page.evaluate(() => { document.body.classList.remove('printing'); document.querySelector('#print-area').innerHTML = ''; });
  });
  await step('flow print keeps signer names even when a signer is the developer', async () => {
    await nav('/vouchers/' + ids.v);
    const dev = await page.evaluate(() => { window.__sgKeep = JSON.stringify(App.settings.voucher_signers); App.settings.voucher_signers[2].n = App.user.full_name; return App.user.full_name; });
    await page.locator('#vd-p').click(); await sleep(400);
    const r = await page.evaluate(() => ({ sig: document.querySelector('#print-area .sigs4').textContent, foot: (document.querySelector('#print-area .p-foot') || {}).textContent || '', mask: App.settings.print_mask }));
    await page.evaluate(() => { document.body.classList.remove('printing'); document.querySelector('#print-area').innerHTML = ''; App.settings.voucher_signers = JSON.parse(window.__sgKeep); });
    if (!r.mask.includes(dev)) throw new Error('test premise: developer not in print_mask ' + JSON.stringify(r.mask));
    if (!r.sig.includes(dev)) throw new Error('signer name masked: ' + r.sig);
    if (r.foot.includes(dev)) throw new Error('developer name leaked in footer: ' + r.foot);
  });

  await step('flow purchase requisition: live stock check, reservation, template print', async () => {
    const cands = (await api('GET', '/api/items?limit=300&sort=qty')).rows.filter(x => x.qty >= 3);
    let pick_ = null; for (const c of cands) { const rs = await api('GET', '/api/items/' + c.id + '/reservations'); if (!rs.length) { pick_ = c; break; } }
    if (!pick_) throw new Error('no item with free stock'); global.__resItem = pick_;
    await nav('/prs/new'); await pick('#p-m', 'D9R-01');
    const pi = page.locator('#p-scan input'); await pi.fill(pick_.part_no); await page.locator('#p-scan .ac-list:not(.hidden) div[data-i]').first().waitFor({ timeout: 6000 });
    await page.locator('#p-scan .ac-list:not(.hidden) div[data-i]').first().dispatchEvent('mousedown'); await page.locator('#p-lines tr[data-i] .badge.ok').first().waitFor({ timeout: 6000 });
    if (!(await page.locator('#p-ser').inputValue()) && !(await page.locator('#p-hm').inputValue())) throw new Error('machine details not filled');
    await page.locator('#p-purpose').fill('اختبار طلب'); await shot('p76-pr-form', 1);
    await page.locator('#p-title').fill('Sensor'); await page.locator('#p-save').click(); await page.waitForFunction(() => /^#\/prs\/\d+$/.test(location.hash), null, { timeout: 8000 }); await settled();
    const no = await page.locator('.page-head h1').textContent(); if (!/PR\d{6}/.test(no)) throw new Error('numbering: ' + no);
    await page.locator('#pd-s').waitFor({ timeout: 5000 });
    const devN = await page.evaluate(() => { window.__prKeep = JSON.stringify(App.settings.pr_signers); App.settings.pr_signers[2].n = App.user.full_name; return App.user.full_name; });
    await page.locator('#pd-p').click(); await sleep(500); const pt = await page.locator('#print-area').textContent(); if (!/PURCHASE REQUISITION/.test(pt)) throw new Error('print');
    const ps = await page.locator('#print-area .prp-s').textContent(); if (!ps.includes(devN)) throw new Error('PR signer masked: ' + ps);
    await page.emulateMedia({ media: 'print' }); await shot('p77-pr-print'); await page.emulateMedia({ media: 'screen' });
    await page.evaluate(() => { document.body.classList.remove('printing'); const a = document.querySelector('#print-area'); a.innerHTML = ''; a.className = ''; App.settings.pr_signers = JSON.parse(window.__prKeep); });
  });
  await step('flow issue to another machine needs no reservation confirmation', async () => {
    const it = (await api('GET', '/api/items/' + global.__resItem.id)).item;
    await nav('/vouchers/new/OUT'); await pick('#v-mach', '777D-02'); await pick('#v-emp', 'إبراهيم');
    const sc = page.locator('#v-scan input'); await sc.fill(it.part_no); await sc.press('Enter'); await page.locator('#v-lines tr[data-i]').first().waitFor({ timeout: 5000 });
    const q = page.locator('#v-lines tr[data-i="0"] [data-f="qty"]'); await q.fill(String(it.qty)); await q.dispatchEvent('change');
    await page.locator('#v-reason').fill('اختبار الحجز'); await page.locator('#v-save').click();
    await page.waitForFunction(() => /#\/vouchers\/\d+/.test(location.hash), null, { timeout: 8000 }); await settled();
    if (await page.locator('#modals .overlay').count()) throw new Error('reservation prompt should not appear');
  });

  await step('flow guided tours: menu by permission, full OUT tour saved as done, Escape, PR tour opens a request, no welcome in the real system', async () => {
    await nav('/dashboard'); await page.evaluate(() => { document.querySelector('#modals').innerHTML = ''; });
    const ck = async (sel, tag) => { try { await page.locator(sel).first().click({ timeout: 8000 }); } catch (e) { throw new Error(tag + ': ' + e.message.split('\n')[0]); } };
    const AR = /[؀-ۿ]/;
    await ck('#tour-btn', 'click1'); await page.locator('#tour-menu .tm-it').first().waitFor({ timeout: 4000 });
    const items = await page.locator('#tour-menu .tm-it').count(); if (items !== 3) throw new Error('admin should see 3 tours, got ' + items);
    if (LANG === 'en' && AR.test(await page.locator('#tour-menu').textContent())) throw new Error('Arabic text in tour menu (en)');
    await ck('#tour-menu [data-tour=out]', 'click2'); await page.waitForFunction(() => location.hash === '#/vouchers/new/OUT' && document.querySelector('#tour-pop.center'), null, { timeout: 8000 });
    let guard = 0;
    while (!(await page.locator('#tour-pop.done').count()) && guard++ < 12) {
      await ck('#tour-pop [data-tp=next]', 'click3'); await sleep(150);
      if (!(await page.locator('#tour-pop.done').count())) {
        const ok = await page.evaluate(() => { const s = document.querySelector('#tour-spot'), r = s.getBoundingClientRect(), p = document.querySelector('#tour-pop').getBoundingClientRect(); return !s.hidden && r.width > 20 && r.height > 20 && p.top >= 0 && p.bottom <= innerHeight + 1 && p.left >= 0 && p.right <= innerWidth + 1; });
        if (!ok) throw new Error('step ' + guard + ': spotlight hidden or bubble off screen');
      }
    }
    if (LANG === 'en' && AR.test(await page.locator('#tour-pop').textContent())) throw new Error('Arabic text in tour bubble (en)');
    await ck('#tour-pop [data-tp=next]', 'click4'); await sleep(400);
    if (await page.locator('#tour-pop').count()) throw new Error('tour bubble still open after Finish');
    const st = await api('GET', '/api/me/prefs/tours'); if (!(st.data && st.data.done && st.data.done.out)) throw new Error('OUT tour not saved as done: ' + JSON.stringify(st));
    await ck('#tour-btn', 'click5'); await ck('#tour-menu [data-tour=oils]', 'click6'); await page.locator('#tour-pop').waitFor({ timeout: 8000 });
    await page.keyboard.press('Escape'); await sleep(200); if (await page.locator('#tour-pop, #tour-spot').count()) throw new Error('Escape did not close the tour');
    await ck('#tour-btn', 'click7'); await ck('#tour-menu [data-tour=pr]', 'click8'); await page.locator('#tour-pop.center').waitFor({ timeout: 8000 });
    for (let i = 0; i < 3; i++) { await ck('#tour-pop [data-tp=next]', 'click9'); await sleep(250); }
    await page.waitForFunction(() => /^#\/prs\/\d+$/.test(location.hash) || !document.querySelector('#tour-pop'), null, { timeout: 8000 }); await settled(); await sleep(300);
    if (/^#\/prs\/\d+$/.test(await page.evaluate(() => location.hash))) { if (!(await page.locator('#tour-pop').count())) throw new Error('PR tour lost after opening the request'); }
    await page.evaluate(() => tourEnd(false));
    // ترحيب أول دخول لأمين المستودع، مرة واحدة فقط
    const c3 = await browser.newContext({ viewport: { width: 1280, height: 800 } }); await c3.addInitScript(l => localStorage.setItem('wms_lang', l), LANG);
    const p3 = await c3.newPage(); p3.on('pageerror', e => R.errors.push('tour :: ' + e.message));
    const login3 = async () => { await p3.goto(BASE + '/'); await p3.locator('#lu').fill('store'); await p3.locator('#lp').fill('store123'); await p3.locator('#login-f button[type=submit]').click(); await p3.waitForSelector('#tour-btn', { timeout: 10000 }); };
    const noShift = () => p3.evaluate(() => { const x = document.querySelector('.rd-shift'); if (x) x.remove(); });
    await login3(); await sleep(2500); await noShift();
    if (await p3.locator('#tour-welcome').count()) throw new Error('welcome must not show in the real system (training copy only)');
    if (await p3.locator('#tour-menu [data-tour]').count()) throw new Error('menu open by itself');
    await p3.locator('#tour-btn').click(); const n3 = await p3.locator('#tour-menu .tm-it').count(); if (n3 !== 1) throw new Error('storekeeper should see only the OUT tour, got ' + n3);
    await c3.close();
  });

  await step('training copy (mode = training): role tiles, yellow bar, tour welcome, reset by admin only', async () => {
    const TP = PORT + 50, TB = 'http://127.0.0.1:' + TP, tdata = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_tr_'));
    const tsrv = spawn('python3', ['/home/claude/wms/server.py', '--no-browser'], { env: Object.assign({}, process.env, { WMS_DATA: tdata, WMS_PORT: String(TP), WMS_HOST: '127.0.0.1', WMS_MODE: 'training' }), stdio: 'ignore' });
    try {
      for (let i = 0; i < 80; i++) { try { if ((await fetch(TB + '/api/status')).ok) break; } catch (e) { } await sleep(250); }
      const ac = await browser.newContext({ viewport: { width: 1280, height: 800 } }); await ac.addInitScript(l => localStorage.setItem('wms_lang', l), LANG);
      const su = await ac.request.post(TB + '/api/setup', { data: { full_name: 'Trainer', username: 'trainer', password: 'trainer12345', company_name: 'شركة أركان', company_name_en: 'ARKAN' } });
      if (!su.ok()) throw new Error('training setup failed: ' + su.status());
      const pg = await ac.newPage(); pg.on('pageerror', e => R.errors.push('training :: ' + e.message));
      await pg.goto(TB + '/'); await pg.waitForSelector('#tr-reset', { timeout: 10000 });          // المدير (من الإعداد) يرى زر إعادة الضبط
      const t1 = await browser.newContext({ viewport: { width: 1280, height: 800 } }); await t1.addInitScript(l => localStorage.setItem('wms_lang', l), LANG);
      const p1 = await t1.newPage(); p1.on('pageerror', e => R.errors.push('training :: ' + e.message));
      await p1.goto(TB + '/'); await p1.waitForSelector('.tr-role', { timeout: 10000 });
      const n = await p1.locator('.tr-role').count(); if (n !== 3) throw new Error('expected 3 role tiles, got ' + n);
      if (!(await p1.locator('.training-bar.fixed').count())) throw new Error('no training bar on login');
      if (!(await p1.locator('#login-f').evaluate(f => f.hidden))) throw new Error('password form should be hidden behind «another account»');
      if (LANG === 'en' && /[؀-ۿ]/.test(await p1.locator('.tr-login').textContent() + await p1.locator('.training-bar').textContent())) throw new Error('Arabic text on training login (en)');
      await p1.locator('.tr-role[data-role=storekeeper]').click(); await p1.waitForSelector('#topbar .training-bar', { timeout: 10000 });
      if (await p1.locator('#tr-reset').count()) throw new Error('trainee must not see the reset button');
      await p1.locator('#tour-welcome').waitFor({ timeout: 6000 });
      await p1.locator('#tw-later').click(); await p1.reload(); await p1.waitForSelector('#topbar .training-bar', { timeout: 10000 }); await sleep(2000);
      if (await p1.locator('#tour-welcome').count()) throw new Error('training welcome shown twice');
      const me = await (await t1.request.get(TB + '/api/me')).json(); if (me.user.username !== 'store.t') throw new Error('logged in as ' + me.user.username);
      const rs = await t1.request.post(TB + '/api/training/reset'); if (rs.status() !== 403) throw new Error('trainee reset allowed: ' + rs.status());
      const ra = await ac.request.post(TB + '/api/training/reset'); if (!ra.ok()) throw new Error('admin reset failed: ' + ra.status());
      const after = await t1.request.get(TB + '/api/me'); if (after.status() !== 401) throw new Error('sessions should end after reset: ' + after.status());
      await ac.close(); await t1.close();
    } finally { tsrv.kill(); }
  });

  // ---------- monitoring device (non-localhost IP) with storekeeper
  if (ONLY === 'all' || ONLY === 'device') await step('device monitoring mode', async () => {
    const ip = execSync("hostname -I").toString().trim().split(/\s+/)[0];
    const c2 = await browser.newContext({ viewport: { width: 1280, height: 800 } }); await c2.addInitScript(l => localStorage.setItem('wms_lang', l), LANG);
    const p2 = await c2.newPage(); p2.on('pageerror', e => R.errors.push('device :: ' + e.message));
    await p2.goto('http://' + ip + ':' + PORT + '/'); await p2.locator('#lu').fill('store'); await p2.locator('#lp').fill('store123'); await p2.locator('#login-f button[type=submit]').click();
    await p2.waitForSelector('#topnav .tn-btn'); await sleep(800);
    const warn = await p2.locator('#sys-warn').textContent(); const navT = (await p2.locator('#topnav').textContent()) + (await p2.locator('#top-cta').textContent());
    await p2.screenshot({ path: path.join(OUT, '80-monitor-device.png') });
    if (!warn || /صرف مواد|Issue materials/i.test(navT)) throw new Error('monitor mode not applied: warn=' + warn);
    const r = await c2.request.post('http://' + ip + ':' + PORT + '/api/vouchers', { data: { type: 'OUT' } }); if (r.status() !== 403) throw new Error('server allowed write from monitor device: ' + r.status());
    await c2.close();
  });
  finish();

  async function finish() {
    await browser.close(); srv.kill();
    fs.writeFileSync(path.join(OUT, 'result.json'), JSON.stringify(R, null, 1));
    console.log('OK', R.ok.length, 'FAIL', R.fail.length, 'CONSOLE', R.errors.length);
    R.fail.forEach(f => console.log('FAIL', f)); [...new Set(R.errors)].slice(0, 40).forEach(e => console.log('ERR', e));
    process.exit(0);
  }
})().catch(e => { console.error('FATAL', e); srv.kill(); process.exit(1); });
