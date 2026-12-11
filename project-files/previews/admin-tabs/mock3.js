const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');
const PORT = 8846, BASE = 'http://127.0.0.1:' + PORT, OUT = '/tmp/w/shots';
fs.mkdirSync(OUT, { recursive: true });
const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_adm_'));
const srv = spawn('python3', ['/tmp/w/src/Arkan-Project/wms/server.py', '--no-browser'], { env: Object.assign({}, process.env, { WMS_DATA: data, WMS_PORT: String(PORT), WMS_HOST: '127.0.0.1', PYTHONUNBUFFERED: '1' }), stdio: ['ignore', 'pipe', 'pipe'] });
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function waitUp() { for (let i = 0; i < 80; i++) { try { const r = await fetch(BASE + '/api/status'); if (r.ok) return; } catch (e) { } await sleep(250); } throw new Error('no server'); }

const CSS = `
.adm-strip{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:0 0 14px}
.adm-strip a{display:flex;gap:10px;align-items:center;background:#fff;border:1px solid var(--line);border-radius:10px;padding:12px 14px;color:inherit;text-decoration:none;cursor:pointer}
.adm-strip a:hover{border-color:var(--brand-2)}
.adm-strip .dt{width:12px;height:12px;border-radius:50%;flex:none}
.adm-strip .ok .dt{background:#2fbf71}.adm-strip .warn .dt{background:#ffc21a}.adm-strip .bad .dt{background:#ff4d4f}.adm-strip .na .dt{background:#c4c9cf}
.adm-strip b{display:block;font-size:13.5px}.adm-strip span{display:block;font-size:12.5px;color:var(--muted)}
.adm-tabs{position:sticky;top:0;background:var(--bg,#f4f5f7);z-index:5;padding-top:4px}
.adm-tabs button .n{display:inline-block;min-width:18px;padding:0 5px;margin-inline-start:6px;border-radius:9px;background:#ffc21a;color:#222;font-size:11px;font-weight:700}
.adm-tabs button.dev{color:#a33}
.adm-search{display:flex;gap:8px;align-items:center;margin-inline-start:auto;padding-bottom:6px}
.adm-search input{width:220px;padding:6px 10px;border:1px solid var(--line);border-radius:6px;font:inherit}
.adm-pane{display:none}.adm-pane.on{display:block}
.adm-hint{margin:-4px 0 12px;color:var(--muted);font-size:13px}
`;
// tab id, label, hint, card titles
const TABS = [
  ['bk', 'النسخ الاحتياطي', 'هل بياناتي محفوظة؟ — حالة النسخ، النسخ الآن، تنزيل نسخة Excel، الاستعادة.', ['حماية البيانات والنسخ الاحتياطي', 'النسخ الاحتياطية', 'نسخ Excel']],
  ['dv', 'الأجهزة والجهاز الاحتياطي', 'أي جهاز يُسمح له بالصرف، وحالة الجهاز الاحتياطي.', ['أجهزة العمليات (الصرف من جهاز واحد والباقي للمتابعة)', 'الجهاز الاحتياطي (تزامن لحظي)']],
  ['nt', 'تنبيهات الهاتف', 'من يصله التنبيه وعلى أي هاتف.', ['تنبيهات الهاتف (ntfy)']],
  ['pr', 'المطبوعات والتوقيعات', 'ما يظهر أسفل السندات وطلب الشراء المطبوع.', ['توقيعات السندات المطبوعة', 'نموذج طلب الشراء']],
  ['ar', 'الأرشيف والماسح', 'مكان حفظ صور الفواتير والمستندات، وإعداد الماسح.', ['أرشيف المستودع والماسح الضوئي']],
  ['gn', 'عام', 'الخامات / مواقع العمل ونسبة الضريبة.', ['إعدادات عامة']],
  ['dev', 'للمبرمج', 'هوية الشركة، المساعد «عيد»، التحديث، البصمة، منطقة الخطر. لا يظهر هذا التبويب لمدير النظام.', ['هوية الشركة (للمبرمج فقط)', 'المساعد الذكي «عيد» (للمبرمج فقط)', 'تحديث النظام (للمبرمج فقط)', 'بصمة ملفات البرنامج (للمبرمج فقط)', 'منطقة الخطر (للمبرمج فقط)']]
];

function inject(args) {
  const [TABS, CSS, active] = args;
  const st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
  const main = document.querySelector('#main');
  const cards = [...main.querySelectorAll('.card')];
  const byTitle = t => cards.filter(c => { const h = c.querySelector(':scope > .hd h3'); return h && h.textContent.trim() === t; });
  const head = main.querySelector('.page-head');
  head.querySelector('h1').textContent = 'إدارة النظام';
  const sub = head.querySelector('.sub'); if (sub) sub.textContent = 'كل الإعدادات في صفحة واحدة، مقسّمة حسب المهمة';
  const strip = document.createElement('div'); strip.className = 'adm-strip';
  strip.innerHTML = [
    ['ok', 'آخر نسخة احتياطية', 'قبل 40 دقيقة — قاعدة البيانات سليمة', 'bk'],
    ['warn', 'الجهاز الاحتياطي', 'غير مُعدّ بعد', 'dv'],
    ['ok', 'تنبيهات الهاتف', 'مفعّلة — 3 مستلمين', 'nt'],
    ['ok', 'الأجهزة المعتمدة', 'جهازان للعمليات', 'dv']
  ].map(x => '<a class="' + x[0] + '" data-t="' + x[3] + '"><span class="dt"></span><div><b>' + x[1] + '</b><span>' + x[2] + '</span></div></a>').join('');
  const tabs = document.createElement('div'); tabs.className = 'tabs adm-tabs';
  tabs.innerHTML = TABS.map(t => '<button data-t="' + t[0] + '" class="' + (t[0] === 'dev' ? 'dev ' : '') + (t[0] === active ? 'on' : '') + '">' + t[1] + (t[0] === 'dv' ? '<span class="n">1</span>' : '') + '</button>').join('') +
    '<div class="adm-search"><input placeholder="ابحث في الإعدادات… (مثل: ضريبة، توقيع، ماسح)"></div>';
  const wrap = document.createElement('div');
  TABS.forEach(t => {
    const p = document.createElement('div'); p.className = 'adm-pane' + (t[0] === active ? ' on' : ''); p.dataset.t = t[0];
    p.innerHTML = '<p class="adm-hint">' + t[2] + '</p>';
    const grid = t[0] === 'bk' ? null : null;
    t[3].forEach(title => byTitle(title).forEach(c => {
      // keep the backups/excel side-by-side grid together
      const g = c.parentElement.classList.contains('grid') ? c.parentElement : null;
      if (g) { if (!p.contains(g)) p.appendChild(g); } else p.appendChild(c);
    }));
    wrap.appendChild(p);
  });
  // anything left over (wrappers) is hidden
  [...main.children].forEach(ch => { if (ch !== head) ch.style.display = 'none'; });
  head.after(strip, tabs, wrap);
  const sel = id => { tabs.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.t === id)); wrap.querySelectorAll('.adm-pane').forEach(p => p.classList.toggle('on', p.dataset.t === id)); };
  tabs.querySelectorAll('button').forEach(b => b.onclick = () => sel(b.dataset.t));
  strip.querySelectorAll('a').forEach(a => a.onclick = () => sel(a.dataset.t));
  window.__sel = sel;
}


// ---- v2: stronger tabs (graphite bar + yellow active, like the top nav)
const CSS3 = `
.adm2-strip{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:0 0 16px}
.adm2-strip a{display:flex;gap:12px;align-items:center;background:var(--card);border:1px solid var(--line);border-inline-start:5px solid var(--line);border-radius:8px;padding:14px 16px;color:inherit;text-decoration:none;cursor:pointer}
.adm2-strip a:hover{box-shadow:0 3px 10px rgba(0,0,0,.08);text-decoration:none}
.adm2-strip a.ok{border-inline-start-color:var(--ok)}.adm2-strip a.warn{border-inline-start-color:var(--machine-dk)}.adm2-strip a.bad{border-inline-start-color:var(--bad)}
.adm2-strip .ico{width:40px;height:40px;border-radius:8px;display:flex;align-items:center;justify-content:center;flex:none}
.adm2-strip .ok .ico{background:var(--ok-soft);color:var(--ok)}.adm2-strip .warn .ico{background:var(--machine-soft);color:#8a6400}
.adm2-strip small{display:block;color:var(--muted);font-size:12.5px}
.adm2-strip b{display:block;font-size:15px;margin-top:1px}
.adm2-strip .go{margin-inline-start:auto;color:var(--muted)}
.adm2-tabs{position:sticky;top:0;z-index:5;display:flex;gap:6px;align-items:center;flex-wrap:wrap;background:var(--steel);border-radius:10px;padding:6px;margin-bottom:0;box-shadow:0 2px 8px rgba(0,0,0,.12)}
.adm2-tabs button{display:flex;align-items:center;gap:8px;border:0;background:transparent;color:#dfe3e8;font:inherit;font-size:15px;font-weight:600;padding:11px 16px;border-radius:7px;cursor:pointer}
.adm2-tabs button:hover{background:var(--steel-2);color:#fff}
.adm2-tabs button.on{background:var(--machine);color:var(--machine-ink);font-weight:700}
.adm2-tabs .n{min-width:20px;height:20px;padding:0 6px;border-radius:10px;background:var(--bad);color:#fff;font-size:12px;font-weight:700;display:inline-flex;align-items:center;justify-content:center}
.adm2-tabs button.on .n{background:var(--graphite);color:var(--machine)}
.adm2-tabs button.dev{color:#ffb3ab}.adm2-tabs button.dev.on{color:var(--machine-ink)}
.adm2-tabs .srch{margin-inline-start:auto;position:relative}
.adm2-tabs .srch input{width:230px;height:40px;padding:0 36px 0 12px;border-radius:7px;border:1px solid var(--steel-2);background:var(--graphite);color:#fff;font:inherit}
[dir=rtl] .adm2-tabs .srch input{padding:0 36px 0 12px}
.adm2-tabs .srch .ic{position:absolute;top:11px;inset-inline-start:10px;color:#9aa3ad}
.adm2-hazard{height:5px;background:var(--hazard);border-radius:0 0 4px 4px;margin:0 10px 16px}
.adm2-ph{display:flex;align-items:center;gap:12px;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px 16px;margin-bottom:12px}
.adm2-ph .ico{width:44px;height:44px;border-radius:9px;background:var(--machine-soft);color:#8a6400;display:flex;align-items:center;justify-content:center;flex:none}
.adm2-ph h2{margin:0;font-size:19px}.adm2-ph p{margin:2px 0 0;color:var(--muted);font-size:13.5px}
.adm2-pane{display:none}.adm2-pane.on{display:block}
`;
const TICON = { bk: 'db', dv: 'monitor', nt: 'bell', pr: 'print', ar: 'scan', gn: 'gear', dev: 'wrench' };

function inject3(args) {
  const [TABS, TICON, CSS, active] = args;
  const st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
  const main = document.querySelector('#main'); const head = main.querySelector('.page-head');
  head.querySelector('h1').textContent = 'إدارة النظام';
  const sub = head.querySelector('.sub'); if (sub) sub.textContent = 'كل الإعدادات في صفحة واحدة، مقسّمة حسب المهمة';
  const cards = [...main.querySelectorAll('.card')];
  const byTitle = t => cards.filter(c => { const h = c.querySelector(':scope > .hd h3'); return h && h.textContent.trim() === t; });
  const strip = document.createElement('div'); strip.className = 'adm2-strip';
  strip.innerHTML = [
    ['ok', 'db', 'آخر نسخة احتياطية', 'قبل 40 دقيقة — سليمة', 'bk'],
    ['warn', 'shield', 'الجهاز الاحتياطي', 'غير مُعدّ بعد', 'dv'],
    ['ok', 'bell', 'تنبيهات الهاتف', 'مفعّلة — 3 مستلمين', 'nt'],
    ['ok', 'monitor', 'الأجهزة المعتمدة', 'جهازان للعمليات', 'dv']
  ].map(x => '<a class="' + x[0] + '" data-t="' + x[4] + '"><span class="ico">' + icon(x[1], 22) + '</span><div><small>' + x[2] + '</small><b>' + x[3] + '</b></div><span class="go">' + icon('back', 16) + '</span></a>').join('');
  // RTL: "back" chevron points right; flip for "go" in RTL
  strip.querySelectorAll('.go svg').forEach(s => { if (document.dir === 'rtl' || document.documentElement.dir === 'rtl') s.style.transform = 'scaleX(-1)'; });
  const tabs = document.createElement('div'); tabs.className = 'adm2-tabs';
  tabs.innerHTML = TABS.map(t => '<button data-t="' + t[0] + '" class="' + (t[0] === 'dev' ? 'dev ' : '') + (t[0] === active ? 'on' : '') + '">' + icon(TICON[t[0]], 18) + '<span>' + t[1] + '</span>' + (t[0] === 'dv' ? '<span class="n">1</span>' : '') + '</button>').join('') +
    '<div class="srch">' + icon('search', 16) + '<input placeholder="ابحث في الإعدادات…"></div>';
  const hz = document.createElement('div'); hz.className = 'adm2-hazard';
  const wrap = document.createElement('div');
  TABS.forEach(t => {
    const p = document.createElement('div'); p.className = 'adm2-pane' + (t[0] === active ? ' on' : ''); p.dataset.t = t[0];
    p.innerHTML = '<div class="adm2-ph"><span class="ico">' + icon(TICON[t[0]], 24) + '</span><div><h2>' + t[1] + '</h2><p>' + t[2] + '</p></div></div>';
    t[3].forEach(title => byTitle(title).forEach(c => { const g = c.parentElement.classList.contains('grid') ? c.parentElement : null; if (g) { if (!p.contains(g)) p.appendChild(g); } else p.appendChild(c); }));
    wrap.appendChild(p);
  });
  [...main.children].forEach(ch => { if (ch !== head) ch.style.display = 'none'; });
  head.after(strip, tabs, hz, wrap);
  const sel = id => { tabs.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.t === id)); wrap.querySelectorAll('.adm2-pane').forEach(p => p.classList.toggle('on', p.dataset.t === id)); };
  tabs.querySelectorAll('button').forEach(b => b.onclick = () => sel(b.dataset.t));
  strip.querySelectorAll('a').forEach(a => a.onclick = () => sel(a.dataset.t));
}

(async () => {
  await waitUp();
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-gpu'] });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
  await ctx.addInitScript(() => { try { localStorage.setItem('wms_lang', 'ar'); } catch (e) { } });
  await ctx.request.post(BASE + '/api/setup', { data: { full_name: 'Eng. Hamzeh N. Tarawneh', username: 'hamzeh', password: 'dev1234567', demo: 1, company_name: 'شركة أركان للمقاولات الإنشائية والتعهدات التعدينية ذ.م.م', company_name_en: 'ARKAN', project_name: 'مشروع الحسا', currency: 'د.أ', currency_decimals: '3' } });
  const page = await ctx.newPage();
  page.on('pageerror', e => console.log('PAGEERR', e.message));
  for (const [id, name] of [['bk', 'A2-1-backup'], ['dv', 'A2-2-devices'], ['pr', 'A2-3-print']]) {
    await page.goto(BASE + '/#/dashboard'); await sleep(800);
    await page.goto(BASE + '/#/settings');
    await page.waitForFunction(() => document.querySelectorAll('#main .card').length > 8, null, { timeout: 20000 });
    await sleep(2500);
    await page.evaluate(() => { const b = document.querySelector('#sys-warn'); if (b) b.style.display = 'none'; });
    await page.evaluate(inject3, [TABS, TICON, CSS3, id]);
    await sleep(300);
    await page.screenshot({ path: OUT + '/' + name + '.png' });
  }
  await browser.close(); srv.kill();
})().catch(e => { console.error(e); srv.kill(); process.exit(1); });
