// build before/after comparison boards
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const B = '/home/claude/rd/before', A = '/home/claude/rd/after', OUT = process.argv[2];
fs.mkdirSync(OUT, { recursive: true });
const S = [
  ['dashboard', 'لوحة التحكم', '01'], ['items', 'الأصناف والمخزون', '02'], ['vouchers_new_OUT', 'سند الإخراج (صرف على آلية)', '03'],
  ['oils_entry', 'نموذج الزيوت اليومي', '04'], ['machines__m', 'بطاقة الآلية 777D-01', '05'], ['tires', 'الإطارات', '06'],
  ['reports', 'التقارير', '07'], ['reports_machines-cost', 'تقرير مقارنة تكاليف الآليات', '08'], ['vouchers', 'قائمة السندات', '09'],
];
const img = p => fs.existsSync(p) ? 'data:image/png;base64,' + fs.readFileSync(p).toString('base64') : '';
const css = `body{margin:0;background:#E9E3D3;font-family:"Segoe UI",Tahoma,sans-serif;direction:rtl;padding:24px}
h1{margin:0 0 4px;font-size:30px;color:#22252A} .sub{color:#5F5849;margin-bottom:18px;font-size:16px}
.row{display:flex;gap:20px;align-items:flex-start} .col{flex:1;min-width:0} .col.m{flex:none}
.lab{font-weight:700;font-size:17px;padding:8px 12px;border-radius:6px 6px 0 0;display:inline-block}
.b .lab{background:#5F5849;color:#fff} .a .lab{background:#FFCD11;color:#111} .d .lab{background:#111214;color:#FFCD11}
img{display:block;width:100%;border:1px solid #B0A99A;border-radius:0 6px 6px 6px;box-shadow:0 6px 18px rgba(0,0,0,.15)}
.m img{width:300px}`;
(async () => {
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  const page = await browser.newPage({ viewport: { width: 2400, height: 800 } });
  for (const [k, t, n] of S) {
    let h = `<style>${css}</style><h1>${t} — شاشة الحاسوب 1440</h1><div class="sub">يمين: الحالي (البناء .9) — يسار: المقترح</div><div class="row">
      <div class="col b"><span class="lab">قبل</span><img src="${img(B + '/1440-light__' + k + '.png')}"></div>
      <div class="col a"><span class="lab">بعد — فاتح</span><img src="${img(A + '/1440-light__' + k + '.png')}"></div></div>
      <div class="row" style="margin-top:20px"><div class="col"></div><div class="col d"><span class="lab">بعد — داكن (المناوبة الليلية)</span><img src="${img(A + '/1440-dark__' + k + '.png')}"></div></div>`;
    await page.setContent(h); await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(OUT, n + '-' + k + '-1440.png'), fullPage: true });
    const s2 = fs.existsSync(A + '/375-light__' + k + '__s2.png');
    h = `<style>${css}</style><h1>${t} — الهاتف 375</h1><div class="sub">الحالي ثم المقترح (فاتح وداكن)${s2 ? '، مع لقطة بعد التمرير إلى القائمة' : ''}</div><div class="row">
      <div class="col m b"><span class="lab">قبل</span><img src="${img(B + '/375-light__' + k + '.png')}"></div>
      ${fs.existsSync(B + '/375-light__' + k + '__s2.png') ? `<div class="col m b"><span class="lab">قبل — بعد التمرير</span><img src="${img(B + '/375-light__' + k + '__s2.png')}"></div>` : ''}
      <div class="col m a"><span class="lab">بعد — فاتح</span><img src="${img(A + '/375-light__' + k + '.png')}"></div>
      ${s2 ? `<div class="col m a"><span class="lab">بعد — بعد التمرير</span><img src="${img(A + '/375-light__' + k + '__s2.png')}"></div>` : ''}
      <div class="col m d"><span class="lab">بعد — داكن</span><img src="${img(A + '/375-dark__' + k + '.png')}"></div>
      ${s2 ? `<div class="col m d"><span class="lab">داكن — بعد التمرير</span><img src="${img(A + '/375-dark__' + k + '__s2.png')}"></div>` : ''}</div>`;
    await page.setViewportSize({ width: 2100, height: 800 });
    await page.setContent(h); await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(OUT, n + '-' + k + '-375.png'), fullPage: true });
    await page.setViewportSize({ width: 2400, height: 800 });
    console.log('board', k);
  }
  await browser.close();
})();
