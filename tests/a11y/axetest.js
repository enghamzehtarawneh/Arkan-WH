// فحص سهولة الوصول (axe-core) للشاشات الرئيسية — تقييم فقط، لا يغيّر شيئاً في النظام.
// Accessibility scan with a vendored, pinned axe-core (no network at test time).
// Usage: NODE_PATH=/opt/node22/lib/node_modules node tests/a11y/axetest.js [--json out.json] [--report]
//   default: strict, exit 1 if any violation (part of the delivery gate)
//   --report : print the findings but exit 0
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');

const AXE_PATH = path.join(__dirname, 'axe.min.js');
const AXE_SHA256 = '29348999450cdf2849a8e70b7912fc2da85a849da39c0d0d5394f51d4a9ed95c'; // axe-core 4.14.1 (npm)
const WMS = path.resolve(__dirname, '..', '..', 'wms', 'server.py');
const PORT = 8795, BASE = 'http://127.0.0.1:' + PORT;
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'];
const SCREENS = [
  ['الرئيسية / Dashboard', '/dashboard'],
  ['الأصناف / Items', '/items'],
  ['المخزون / Inventory', '/inventory'],
  ['الصرف / Issue (OUT)', '/vouchers/new/OUT'],
  ['الإدخال / Receipt (IN)', '/vouchers/new/IN'],
  ['الإصلاحات / Repairs', '/repairs'],
  ['الزيوت والسوائل / Oils', '/oils'],
  ['جاهزية البيانات / Data readiness', '/readiness'],
  // ما يُضاف بعد فتح الشاشة: نافذة، وصف في جدول
  ['نافذة إضافة صنف / Add-item modal', '/items', async p => { await p.locator('#i-add').click(); await p.locator('#modals .overlay').last().waitFor(); }],
  ['سطر في سند الصرف / Issue line row', '/vouchers/new/OUT', async p => { const sc = p.locator('#v-scan input'); await sc.fill('1R-0750'); await sc.press('Enter'); await p.locator('#v-lines tr[data-i]').first().waitFor({ timeout: 6000 }); }],
];
const LANGS = ['ar', 'en'];
const WIDTHS = [[375, 812], [1440, 900]];
const args = process.argv.slice(2);
const JSON_OUT = args.includes('--json') ? args[args.indexOf('--json') + 1] : null;
const STRICT = !args.includes('--report');

const crypto = require('crypto');
const axeSrc = fs.readFileSync(AXE_PATH, 'utf8');
const sha = crypto.createHash('sha256').update(axeSrc).digest('hex');
if (sha !== AXE_SHA256) { console.error('axe.min.js checksum mismatch: ' + sha); process.exit(2); }

const sleep = ms => new Promise(r => setTimeout(r, ms));
const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_axe_'));
const srv = spawn('python3', [WMS, '--no-browser'], { env: Object.assign({}, process.env, { WMS_DATA: data, WMS_PORT: String(PORT), WMS_HOST: '127.0.0.1', PYTHONUNBUFFERED: '1' }), stdio: ['ignore', 'pipe', 'pipe'] });
let srvLog = ''; srv.stdout.on('data', d => srvLog += d); srv.stderr.on('data', d => srvLog += d);
async function waitUp() { for (let i = 0; i < 80; i++) { try { const r = await fetch(BASE + '/api/status'); if (r.ok) return; } catch (e) { } await sleep(250); } throw new Error('server did not start\n' + srvLog); }

(async () => {
  const t0 = Date.now();
  let browser, code = 0;
  const results = [], blocked = new Set();
  try {
    await waitUp();
    const exe = fs.existsSync('/usr/bin/google-chrome') ? '/usr/bin/google-chrome' : undefined;
    browser = await chromium.launch({ executablePath: exe, args: ['--no-sandbox', '--disable-gpu'] });
    // demo data, once
    const sctx = await browser.newContext();
    const st = await (await sctx.request.post(BASE + '/api/setup', { data: { full_name: 'Admin', username: 'admin', password: 'dev1234567', demo: 1, company_name: 'شركة أركان', company_name_en: 'ARKAN', currency: 'د.أ', currency_decimals: '3' } })).json();
    if (!st.ok) throw new Error('setup failed ' + JSON.stringify(st));
    const state = await sctx.storageState(); await sctx.close();
    const tSetup = Date.now();

    for (const lang of LANGS) for (const [w, h] of WIDTHS) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, storageState: state, serviceWorkers: 'block' });
      await ctx.addInitScript(l => { try { localStorage.setItem('wms_lang', l); } catch (e) { } }, lang);
      // no network: anything not served by the local server is aborted and recorded
      await ctx.route('**/*', r => { const u = r.request().url(); if (u.startsWith(BASE) || u.startsWith('data:') || u.startsWith('blob:')) return r.continue(); blocked.add(u); return r.abort(); });
      const page = await ctx.newPage();
      await page.goto(BASE + '/');
      for (const [name, hash, act] of SCREENS) {
        await page.evaluate(x => { const m = document.querySelector('#modals'); if (m) m.innerHTML = ''; if (location.hash === '#' + x) location.hash = '#/'; location.hash = x; }, hash);
        await page.waitForFunction(() => { const m = document.querySelector('#main'); return m && m.children.length && !m.querySelector('.loading'); }, null, { timeout: 15000 });
        await page.waitForLoadState('networkidle').catch(() => { });
        await sleep(300);
        if (act) { await act(page); await sleep(300); }
        // inject via evaluate (CDP), not a <script> tag, so the page CSP is not involved and nothing is fetched
        if (!(await page.evaluate(() => !!window.axe))) await page.evaluate(axeSrc);
        const r = await page.evaluate(async tags => {
          const res = await axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations', 'incomplete'] });
          const pack = v => ({ id: v.id, impact: v.impact, help: v.help, tags: v.tags.filter(t => /^wcag/.test(t)), count: v.nodes.length,
            example: v.nodes[0] ? { target: v.nodes[0].target.join(' '), html: v.nodes[0].html.slice(0, 220), summary: (v.nodes[0].failureSummary || '').slice(0, 300) } : null,
            targets: v.nodes.slice(0, 15).map(n => n.target.join(' ')) });
          return { violations: res.violations.map(pack), incomplete: res.incomplete.map(pack), dir: document.documentElement.dir, lang: document.documentElement.lang };
        }, TAGS);
        results.push({ screen: name, hash, lang, width: w, ...r });
        console.log(`${lang} ${w}px ${(hash + (act ? ' +' : '')).padEnd(20)} violations=${r.violations.length} (${r.violations.map(v => v.id + ':' + v.count).join(', ')})`);
      }
      await ctx.close();
    }
    const tEnd = Date.now();
    const nViol = results.reduce((a, r) => a + r.violations.length, 0);
    console.log(`\nAXE axe-core 4.14.1 | scans ${results.length} | violation groups ${nViol} | blocked external requests ${blocked.size}`);
    console.log(`TIME total ${((tEnd - t0) / 1000).toFixed(1)}s (server+setup ${((tSetup - t0) / 1000).toFixed(1)}s, scans ${((tEnd - tSetup) / 1000).toFixed(1)}s)`);
    if (blocked.size) console.log('BLOCKED ' + [...blocked].join(' '));
    if (JSON_OUT) fs.writeFileSync(JSON_OUT, JSON.stringify({ axe: '4.14.1', tags: TAGS, blocked: [...blocked], seconds: (tEnd - t0) / 1000, results }, null, 1));
    if (STRICT && nViol) code = 1;
  } catch (e) { console.error('ERROR ' + (e.stack || e)); code = 2; }
  finally { if (browser) await browser.close(); srv.kill(); try { fs.rmSync(data, { recursive: true, force: true }); } catch (e) { } process.exit(code); }
})();
