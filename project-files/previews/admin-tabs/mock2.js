const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');
const PORT = 8845, BASE = 'http://127.0.0.1:' + PORT, OUT = '/tmp/w/shots';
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


const CSS2 = `
.acc{border:1px solid var(--line);border-radius:10px;background:#fff;margin-bottom:10px;overflow:hidden}
.acc>.ah{display:flex;align-items:center;gap:12px;padding:14px 16px;cursor:pointer}
.acc>.ah .dt{width:12px;height:12px;border-radius:50%;flex:none}
.acc.ok .dt{background:#2fbf71}.acc.warn .dt{background:#ffc21a}.acc.na .dt{background:#c4c9cf}
.acc>.ah b{font-size:15px}.acc>.ah span{color:var(--muted);font-size:13px;margin-inline-start:8px}
.acc>.ah .ch{margin-inline-start:auto;font-size:18px;color:var(--muted);transition:transform .2s}
.acc.open>.ah .ch{transform:rotate(180deg)}
.acc>.ab{display:none;padding:0 14px 14px;border-top:1px solid var(--line);background:#fafbfc}
.acc.open>.ab{display:block;padding-top:14px}
.acc.dev>.ah b{color:#a33}
.hub{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
.hub a{display:block;background:#fff;border:1px solid var(--line);border-radius:12px;padding:18px;cursor:pointer;color:inherit;text-decoration:none;min-height:130px;position:relative}
.hub a:hover{border-color:var(--brand-2);box-shadow:0 4px 14px rgba(0,0,0,.06)}
.hub .ic{width:42px;height:42px;border-radius:10px;background:#fff4cc;display:flex;align-items:center;justify-content:center;font-size:22px;margin-bottom:10px}
.hub b{display:block;font-size:15.5px;margin-bottom:4px}.hub span{display:block;color:var(--muted);font-size:13px;line-height:1.6}
.hub .st{position:absolute;top:16px;inset-inline-end:16px;font-size:12px;font-weight:700;padding:2px 8px;border-radius:10px}
.hub .ok .st{background:#e3f6ec;color:#1f8f52}.hub .warn .st{background:#fff3cd;color:#8a6a10}.hub .na .st{background:#eef0f2;color:#6b7280}
.hub a.dev b{color:#a33}
.sub-back{display:inline-flex;gap:6px;align-items:center;border:1px solid var(--line);background:#fff;border-radius:6px;padding:6px 12px;font:inherit;cursor:pointer;margin-bottom:12px}
`;
const SEC = [
  ['bk', 'النسخ الاحتياطي', 'ok', 'آخر نسخة قبل 40 دقيقة — سليمة', '🛡'],
  ['dv', 'الأجهزة والجهاز الاحتياطي', 'warn', 'الجهاز الاحتياطي غير مُعدّ', '🖥'],
  ['nt', 'تنبيهات الهاتف', 'ok', 'مفعّلة — 3 مستلمين', '🔔'],
  ['pr', 'المطبوعات والتوقيعات', 'na', '4 توقيعات على السندات', '🖨'],
  ['ar', 'الأرشيف والماسح', 'warn', 'مجلد الأرشيف غير محدد', '🗂'],
  ['gn', 'عام', 'na', 'الخامات: خام 14، خام 46 — الضريبة 16%', '⚙'],
  ['dev', 'للمبرمج', 'na', 'الهوية، «عيد»، التحديث، البصمة، منطقة الخطر', '🔧']
];
const stLabel = { ok: 'سليم', warn: 'يحتاج انتباه', na: 'إعدادات' };

function injectB(args) {
  const [TABS, SEC, CSS, open] = args;
  const st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
  const main = document.querySelector('#main'); const head = main.querySelector('.page-head');
  head.querySelector('h1').textContent = 'إدارة النظام';
  const sub = head.querySelector('.sub'); if (sub) sub.textContent = 'اضغط على أي قسم لفتحه — الأقسام التي تحتاج انتباهاً بالأصفر';
  const cards = [...main.querySelectorAll('.card')];
  const byTitle = t => cards.filter(c => { const h = c.querySelector(':scope > .hd h3'); return h && h.textContent.trim() === t; });
  const wrap = document.createElement('div');
  TABS.forEach((t, i) => {
    const s = SEC[i]; const a = document.createElement('div');
    a.className = 'acc ' + s[2] + (t[0] === 'dev' ? ' dev' : '') + (t[0] === open ? ' open' : '');
    a.innerHTML = '<div class="ah"><span class="dt"></span><b>' + t[1] + '</b><span>' + s[3] + '</span><span class="ch">⌄</span></div><div class="ab"></div>';
    const ab = a.querySelector('.ab');
    t[3].forEach(title => byTitle(title).forEach(c => { const g = c.parentElement.classList.contains('grid') ? c.parentElement : null; if (g) { if (!ab.contains(g)) ab.appendChild(g); } else ab.appendChild(c); }));
    a.querySelector('.ah').onclick = () => a.classList.toggle('open');
    wrap.appendChild(a);
  });
  [...main.children].forEach(ch => { if (ch !== head) ch.style.display = 'none'; });
  head.after(wrap);
}

function injectC(args) {
  const [TABS, SEC, CSS, open] = args;
  const st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
  const main = document.querySelector('#main'); const head = main.querySelector('.page-head');
  head.querySelector('h1').textContent = 'إدارة النظام';
  const sub = head.querySelector('.sub'); if (sub) sub.textContent = 'اختر ما تريد إعداده';
  const cards = [...main.querySelectorAll('.card')];
  const byTitle = t => cards.filter(c => { const h = c.querySelector(':scope > .hd h3'); return h && h.textContent.trim() === t; });
  const hub = document.createElement('div'); hub.className = 'hub';
  hub.innerHTML = SEC.map(s => '<a class="' + s[2] + (s[0] === 'dev' ? ' dev' : '') + '" data-t="' + s[0] + '"><span class="st">' + ({ ok: 'سليم', warn: 'يحتاج انتباه', na: '' })[s[2]] + '</span><div class="ic">' + s[4] + '</div><b>' + s[1] + '</b><span>' + s[3] + '</span></a>').join('').replace(/<span class="st"><\/span>/g, '');
  const view = document.createElement('div'); view.style.display = 'none';
  [...main.children].forEach(ch => { if (ch !== head) ch.style.display = 'none'; });
  head.after(hub, view);
  const show = id => {
    const t = TABS.find(x => x[0] === id);
    hub.style.display = 'none'; view.style.display = 'block';
    view.innerHTML = '<button class="sub-back">→ رجوع إلى إدارة النظام</button><h2 style="margin:0 0 12px">' + t[1] + '</h2>';
    t[3].forEach(title => byTitle(title).forEach(c => { c.style.display = ''; const g = c.parentElement.classList.contains('grid') ? c.parentElement : null; if (g) { g.style.display = ''; if (!view.contains(g)) view.appendChild(g); } else view.appendChild(c); }));
  };
  if (open) show(open);
}

(async () => {
  await waitUp();
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-gpu'] });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
  await ctx.addInitScript(() => { try { localStorage.setItem('wms_lang', 'ar'); } catch (e) { } });
  await ctx.request.post(BASE + '/api/setup', { data: { full_name: 'Eng. Hamzeh N. Tarawneh', username: 'hamzeh', password: 'dev1234567', demo: 1, company_name: 'شركة أركان للمقاولات الإنشائية والتعهدات التعدينية ذ.م.م', company_name_en: 'ARKAN', project_name: 'مشروع الحسا', currency: 'د.أ', currency_decimals: '3' } });
  const page = await ctx.newPage();
  page.on('pageerror', e => console.log('PAGEERR', e.message));
  const load = async () => {
    await page.goto(BASE + '/#/dashboard'); await sleep(800);
    await page.goto(BASE + '/#/settings');
    await page.waitForFunction(() => document.querySelectorAll('#main .card').length > 8, null, { timeout: 20000 });
    await sleep(2500);
    await page.evaluate(() => { const b = document.querySelector('#sys-warn'); if (b) b.style.display = 'none'; });
  };
  const shots = [['B-1-closed', injectB, ''], ['B-2-open', injectB, 'pr'], ['C-1-hub', injectC, ''], ['C-2-inside', injectC, 'pr']];
  for (const [name, fn, open] of shots) {
    await load();
    await page.evaluate(fn, [TABS, SEC, CSS2, open]);
    await sleep(300);
    await page.screenshot({ path: OUT + '/' + name + '.png' });
  }
  await browser.close(); srv.kill();
})().catch(e => { console.error(e); srv.kill(); process.exit(1); });
