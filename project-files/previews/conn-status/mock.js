const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');
const PORT = 8833, BASE = 'http://127.0.0.1:' + PORT, OUT = '/tmp/w/shots';
const data = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_mock_'));
const srv = spawn('python3', ['/tmp/w/src/Arkan-Project/wms/server.py', '--no-browser'], { env: Object.assign({}, process.env, { WMS_DATA: data, WMS_PORT: String(PORT), WMS_HOST: '127.0.0.1' }), stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const CSS = `
#hp{position:relative;flex:none}
#hp>button{display:flex;align-items:center;gap:7px;height:36px;padding:0 12px;border-radius:18px;border:1px solid #3a4049;background:#2b3038;color:#e9ecef;font:inherit;font-size:13px;cursor:pointer;white-space:nowrap}
#hp .dot{width:10px;height:10px;border-radius:50%;flex:none;box-shadow:0 0 0 3px rgba(255,255,255,.08)}
#hp.ok .dot{background:#2fbf71} #hp.warn .dot{background:#ffc21a} #hp.bad .dot{background:#ff4d4f}
#hp.bad>button{background:#5c1d1f;border-color:#ff4d4f;color:#fff}
#hp.warn>button{border-color:#8a6a10}
#hp .pop{position:absolute;top:44px;inset-inline-end:0;width:360px;background:#fff;color:#1b1e22;border-radius:8px;box-shadow:0 10px 30px rgba(0,0,0,.3);border:1px solid #dde1e6;z-index:60;overflow:hidden}
#hp .pop h4{margin:0;padding:12px 14px;font-size:14px;border-bottom:1px solid #eceff2;display:flex;justify-content:space-between}
#hp .pop h4 small{color:#6b7280;font-weight:400}
#hp .row{display:flex;gap:10px;padding:10px 14px;border-bottom:1px solid #f1f3f5;align-items:flex-start}
#hp .row .dot{margin-top:6px}
#hp .row b{display:block;font-size:13.5px}
#hp .row span{display:block;font-size:12.5px;color:#5b6470}
#hp .row .st{margin-inline-start:auto;font-size:12px;font-weight:600;white-space:nowrap}
#hp .r-ok .st{color:#1f8f52} #hp .r-warn .st{color:#a66f00} #hp .r-bad .st{color:#d12f32} #hp .r-na .st{color:#8a929c}
#hp .r-ok .dot{background:#2fbf71} #hp .r-warn .dot{background:#ffc21a} #hp .r-bad .dot{background:#ff4d4f} #hp .r-na .dot{background:#c4c9cf;box-shadow:none}
#hp .foot{padding:10px 14px;display:flex;gap:8px;justify-content:space-between;align-items:center;font-size:12px;color:#6b7280;background:#f8f9fa}
#hp .foot button{border:1px solid #c9ced4;background:#fff;border-radius:6px;padding:5px 10px;font:inherit;font-size:12.5px}
`;
const L = {
 ar: { ok:'متصل', warn:'متصل — تنبيه', bad:'غير متصل', title:'حالة النظام', checked:'آخر فحص قبل 5 ثوانٍ', recheck:'إعادة الفحص',
  rows: {
   srv:['الخادم الرئيسي','يستجيب خلال 40 ملّي ثانية','يعمل'],
   srvBad:['الخادم الرئيسي','لا يستجيب. الشبكة على هذا الجهاز تعمل، فالمشكلة غالباً أن جهاز الخادم مطفأ أو النظام متوقف عليه.','لا يستجيب'],
   lan:['شبكة هذا الجهاز','متصل بالشبكة','متصلة'],
   net:['الإنترنت (Starlink)','على جهاز الخادم. يلزم لتنبيهات الهاتف و«عيد» فقط، والعمل اليومي لا يتأثر.','متصل'],
   netBad:['الإنترنت (Starlink)','مقطوع منذ 25 دقيقة. العمل اليومي مستمر، وتنبيهات الهاتف و«عيد» متوقفة مؤقتاً.','مقطوع'],
   rep:['الجهاز الاحتياطي','آخر تزامن قبل 8 ثوانٍ','متزامن'],
   repBad:['الجهاز الاحتياطي','لم يتصل منذ 14 دقيقة. تحقق أنه يعمل.','متأخر'],
   bak:['آخر نسخة احتياطية','اليوم 06:00 (قبل 4 ساعات)','سليمة'],
   unk:['الإنترنت والاحتياطي والنسخ','لا يمكن معرفتها حتى يعود الاتصال بالخادم','—'] } },
 en: { ok:'Connected', warn:'Connected — notice', bad:'Offline', title:'System status', checked:'Checked 5 s ago', recheck:'Check again',
  rows: {
   srv:['Main server','Responding in 40 ms','Running'],
   lan:['This device’s network','Connected to the network','Connected'],
   net:['Internet (Starlink)','On the server. Needed only for phone alerts and Eid; daily work is not affected.','Online'],
   rep:['Standby server','Last sync 8 s ago','In sync'],
   bak:['Last backup','Today 06:00 (4 h ago)','OK'] } } };
function build(lang, state, rows, open) {
  const t = L[lang]; const cls = {ok:'r-ok',warn:'r-warn',bad:'r-bad',na:'r-na'};
  const ic = state === 'bad' ? 'M2 2l20 20 M8.5 16.4a5 5 0 0 1 7 0 M5 12.9a10 10 0 0 1 5.2-2.8 M19 12.9a10 10 0 0 0-2.4-1.7 M1.4 9.4a15 15 0 0 1 4.3-2.8 M10.7 5.1A15 15 0 0 1 22.6 9.4 M12 20h.01' : 'M5 12.5a10 10 0 0 1 14 0 M8.5 16a5 5 0 0 1 7 0 M1.5 9a15 15 0 0 1 21 0 M12 20h.01';
  const svg = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="'+ic+'"/></svg>';
  let h = '<button type="button"><span class="dot"></span>'+svg+'<span>'+t[state]+'</span></button>';
  if (open) h += '<div class="pop"><h4>'+t.title+'<small>'+t.checked+'</small></h4>' + rows.map(([k,s]) => { const r=t.rows[k]; return '<div class="row '+cls[s]+'"><span class="dot"></span><div><b>'+r[0]+'</b><span>'+r[1]+'</span></div><span class="st">'+r[2]+'</span></div>'; }).join('') + '<div class="foot"><span>'+(lang==='ar'?'اضغط خارج النافذة لإغلاقها':'Click outside to close')+'</span><button>'+t.recheck+'</button></div></div>';
  return h;
}
(async () => {
  for (let i = 0; i < 80; i++) { try { if ((await fetch(BASE + '/api/status')).ok) break; } catch (e) { } await sleep(250); }
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-gpu'] });
  const ctx0 = await browser.newContext();
  await ctx0.request.post(BASE + '/api/setup', { data: { full_name: 'م. حمزة الطراونة', username: 'admin1', password: 'mock-admin-123', demo: 1, company_name: 'شركة أركان', company_name_en: 'ARKAN', project_name: 'مشروع الحسا', currency: 'د.أ', currency_decimals: '3' } });
  const st = await ctx0.storageState();
  async function shot(name, lang, state, rows, open, vw, netbar) {
    const ctx = await browser.newContext({ viewport: { width: vw || 1366, height: vw ? 700 : 620 }, storageState: st, deviceScaleFactor: vw ? 2 : 1 });
    await ctx.addInitScript(l => localStorage.setItem('wms_lang', l), lang);
    const p = await ctx.newPage(); await p.goto(BASE + '/#/dashboard');
    await p.waitForFunction(() => { const m = document.querySelector('#main'); return m && m.children.length && !m.querySelector('.loading'); }, null, { timeout: 15000 }); await sleep(800);
    await p.addStyleTag({ content: CSS });
    await p.evaluate(([h, s, nb]) => { const d = document.createElement('div'); d.id = 'hp'; d.className = s; d.innerHTML = h; document.querySelector('.top-user').appendChild(d); if (nb) netDown(); }, [build(lang, state, rows, open), state, netbar]);
    await sleep(300); await p.screenshot({ path: path.join(OUT, name + '.png') }); console.log('shot', name); await ctx.close();
  }
  const all = [['srv','ok'],['lan','ok'],['net','ok'],['rep','ok'],['bak','ok']];
  await shot('1-ar-ok-open', 'ar', 'ok', all, true);
  await shot('2-en-ok-open', 'en', 'ok', all, true);
  await shot('3-ar-warn-open', 'ar', 'warn', [['srv','ok'],['lan','ok'],['netBad','warn'],['repBad','warn'],['bak','ok']], true);
  await shot('4-ar-bad-open', 'ar', 'bad', [['srvBad','bad'],['lan','ok'],['unk','na']], true, 0, true);
  await shot('5-ar-closed-ok', 'ar', 'ok', all, false);
  await browser.close(); srv.kill();
})().catch(e => { console.error(e); srv.kill(); process.exit(1); });
