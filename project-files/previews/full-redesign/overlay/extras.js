/* أمثلة إضافية (معاينة فقط) */
(function () {
  const MON = ['كانون الثاني', 'شباط', 'آذار', 'نيسان', 'أيار', 'حزيران', 'تموز', 'آب', 'أيلول', 'تشرين الأول', 'تشرين الثاني', 'كانون الأول'];
  const DAY = ['الأحد', 'الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت'];
  const p2 = n => String(n).padStart(2, '0');
  const hijri = d => { try { return new Intl.DateTimeFormat('ar-SA-u-ca-islamic-umalqura-nu-latn', { day: 'numeric', month: 'long', year: 'numeric' }).format(d); } catch (e) { return ''; } };
  function clock() {
    const tu = document.querySelector('#top .top-user'); if (!tu || document.querySelector('.rd-clock')) return;
    const c = document.createElement('div'); c.className = 'rd-clock'; tu.parentNode.insertBefore(c, tu);
    const draw = () => { const d = new Date(), h = d.getHours(); const sh = h >= 6 && h < 18 ? 'وردية النهار' : 'وردية الليل';
      c.querySelector('.t') ? (c.querySelector('.t').innerHTML = p2(h) + ':' + p2(d.getMinutes()) + '<small>' + p2(d.getSeconds()) + '</small>') :
        (c.innerHTML = '<div class="t">' + p2(h) + ':' + p2(d.getMinutes()) + '<small>' + p2(d.getSeconds()) + '</small></div><div class="d"><b>' + DAY[d.getDay()] + ' ' + d.getDate() + ' ' + MON[d.getMonth()] + '</b>' + hijri(d) + '</div><span class="sh">' + sh + '</span>'); };
    draw(); setInterval(draw, 1000);
  }
  function cal(drift) {
    const c = document.querySelector('.rd-clock'); if (!c) return; if (drift) c.classList.add('drift');
    const d = new Date(), y = d.getFullYear(), m = d.getMonth(), first = new Date(y, m, 1).getDay(), n = new Date(y, m + 1, 0).getDate();
    // بيانات توضيحية: أيام النموذج اليومي المدخلة/الناقصة وصيانات مستحقة
    const miss = [3, 7, 8], pm = [12, 15, 19, 23];
    let g = ['أحد', 'اثن', 'ثلا', 'أرب', 'خمي', 'جمع', 'سبت'].map(x => '<div class="wd">' + x + '</div>').join('');
    for (let i = 0; i < first; i++) g += '<div></div>';
    for (let k = 1; k <= n; k++) { const wd = (first + k - 1) % 7; let cls = 'c', dot = '';
      if (k === d.getDate()) cls += ' today'; if (wd === 5) cls += ' fri';
      if (k < d.getDate() && wd !== 5) { cls += miss.includes(k) ? ' miss' : ' ok'; dot = '<i></i>'; }
      if (pm.includes(k)) { cls += ' pm'; dot = '<i></i>'; }
      g += '<div class="' + cls + '">' + k + dot + '</div>'; }
    const box = document.createElement('div'); box.className = 'rd-cal';
    box.innerHTML = '<div class="h"><b>' + MON[m] + ' ' + y + '</b><span>' + hijri(d) + '</span></div><div class="g">' + g + '</div>' +
      '<div class="lg"><span><i style="background:var(--ok)"></i>نموذج الزيوت مُدخل</span><span><i style="background:var(--bad)"></i>نموذج ناقص</span><span><i style="background:var(--p-y500)"></i>صيانة وقائية متوقعة</span></div>' +
      '<div class="up"><div><span>777D-03 — خدمة 500 ساعة</span><b>12 ' + MON[m] + '</b></div><div><span>D9R-01 — خدمة 250 ساعة</span><b>15 ' + MON[m] + '</b></div></div>' +
      (drift ? '<div class="note">ساعة هذا الجهاز متأخرة 7 دقائق عن الخادم. السندات تُسجَّل بوقت الخادم، لكن صحّح ساعة الجهاز لتفادي الالتباس.</div>' : '<div class="note ok">ساعة الجهاز مطابقة لساعة الخادم.</div>');
    c.appendChild(box);
  }
  function glow() { const g = document.querySelector('#topnav .tn-grp.active'); if (g) g.classList.add('open'); }
  function saved() { const e = document.createElement('div'); e.className = 'rd-saved'; e.innerHTML = '<div class="ck">' + icon('check', 28) + '</div><div><b>تم حفظ السند وترحيله</b><span class="no">OUT-2026-00208</span> · 3 أصناف · 1,053.973 د.أ<div class="act"><button class="btn sm">' + icon('print', 14) + 'طباعة</button><button class="btn sm primary">' + icon('plus', 14) + 'سند جديد</button></div></div>'; document.body.appendChild(e); }
  function skeleton() { const c = document.querySelector('#main .card .table-wrap, #main .table-wrap'); if (!c) return; let h = ''; for (let i = 0; i < 9; i++) h += '<div class="rd-sk-row">' + '<div class="rd-sk"></div>'.repeat(6) + '</div>'; c.innerHTML = h; }
  function empty() { const c = document.querySelector('#main .table-wrap'); if (!c) return; c.innerHTML = '<div class="rd-empty"><div class="ill">' + icon('doc', 44) + '</div><h3>لا توجد سندات بهذه الفلاتر</h3><p>جرّب توسيع الفترة، أو أنشئ أول سند صرف لليوم.</p><a class="btn primary" href="#/vouchers/new/OUT">' + icon('out', 16) + 'سند صرف جديد</a> <button class="btn">مسح الفلاتر</button></div>'; }
  function enter() { const rows = document.querySelectorAll('#main table.tbl tbody tr'); if (!rows.length) return; const r = rows[0];
    const ins = r.querySelectorAll('input,select'); if (ins[0]) ins[0].value = '777D-03'; if (ins[1]) ins[1].value = '52870'; if (ins[2]) { ins[2].classList.add('rd-enter-focus'); ins[2].value = 'C'; } if (ins[3]) ins[3].classList.add('rd-next');
    const t = document.createElement('div'); t.className = 'rd-enter-tip'; t.innerHTML = '<kbd>Enter ↵</kbd> للانتقال إلى الحقل التالي · في آخر حقل ينتقل إلى السطر التالي · <kbd>Shift+Enter</kbd> للرجوع';
    const card = r.closest('.card'); const bd = card && card.querySelector('.bd'); (bd || card).insertBefore(t, (bd || card).firstChild); }
  function rows() { document.querySelectorAll('#main table.tbl tbody tr').forEach(tr => { const cells = [...tr.cells]; const q = parseFloat((cells[5] || {}).textContent), min = parseFloat((cells[7] || {}).textContent); if (isNaN(q)) return; if (q <= 0) tr.classList.add('rd-out'); else if (min > 0 && q <= min) tr.classList.add('rd-low'); });
    const tb = document.querySelector('#main table.tbl tbody'); if (tb) [...tb.querySelectorAll('tr.rd-low, tr.rd-out')].reverse().forEach(r => tb.insertBefore(r, tb.firstChild));
    const tw = document.querySelector('#main .table-wrap'); if (tw) { const l = document.createElement('div'); l.className = 'rd-legend'; l.innerHTML = '<span><i style="background:var(--bad)"></i>نافد</span><span><i style="background:var(--warn)"></i>عند حد الطلب أو تحته</span>'; tw.parentNode.insertBefore(l, tw); } }
  function spark() { const data = [[38, 41, 40, 44, 47, 52, 55, 60], [6, 7, 7, 9, 8, 10, 11, 11], [7.2, 8.1, 6.9, 9.4, 10.2, 9.8, 10.9, 11.1], [2, 1, 3, 1, 0, 1, 0, 0]];
    const tr = [['+4 هذا الشهر', 'up'], ['+3 منذ 30 يوماً', 'up'], ['+12% عن الشهر الماضي', 'up'], ['−2 عن الشهر الماضي', 'dn']];
    document.querySelectorAll('#main .kpi').forEach((k, i) => { const d = data[i % data.length]; const mx = Math.max(...d), mn = Math.min(...d); const W = 140, H = 30;
      const pts = d.map((v, j) => [j * W / (d.length - 1), H - 3 - (v - mn) / ((mx - mn) || 1) * (H - 6)]); const l = 'M' + pts.map(p => p.join(',')).join(' L');
      const s = document.createElement('div'); s.innerHTML = '<svg class="rd-spark" width="' + W + '" height="' + H + '"><path class="a" d="' + l + ' L' + W + ',' + H + ' L0,' + H + 'Z"/><path class="l" d="' + l + '"/></svg><span class="rd-trend ' + tr[i % 4][1] + '">' + tr[i % 4][0] + '</span>';
      k.appendChild(s); if (i > 3) s.style.opacity = .9; }); }
  function crumb(t) { const mw = document.getElementById('sys-warn'); const b = document.createElement('div'); b.className = 'rd-crumb'; b.innerHTML = t; mw.parentNode.insertBefore(b, mw.nextSibling); }
  function pendingDetail() { crumb('<a class="back" href="#/items">' + icon('back', 16) + 'رجوع</a><nav><a href="#/dashboard">الرئيسية</a><span class="sep">‹</span><a href="#/items">المستودع</a><span class="sep">‹</span><a href="#/items">كل الأصناف</a><span class="sep">‹</span><b>1R-0716 فلتر زيت محرك</b></nav><span class="fchip">الرجوع يحفظ: الفئة «فلاتر» · تحت حد الطلب · الصف 14</span>'); }
  function pendingList() { crumb('<a class="back" href="#/dashboard">' + icon('back', 16) + 'رجوع</a><nav><a href="#/dashboard">الرئيسية</a><span class="sep">‹</span><a>المستودع</a><span class="sep">‹</span><b>كل الأصناف</b></nav><span class="fchip">فلاتر محفوظة: فلاتر · تحت حد الطلب ✕</span>');
    const h = document.querySelector('#main .page-head'); const r = document.createElement('div'); r.className = 'rd-restore'; r.innerHTML = icon('info', 18) + '<span>رجعت إلى مكانك السابق: نفس الفلاتر ونفس موضع التمرير، والصف الذي فتحته مميّز.</span><button class="btn sm x">بدء من جديد</button>'; h.parentNode.insertBefore(r, h.nextSibling);
    const tr = document.querySelectorAll('#main table.tbl tbody tr')[3]; if (tr) tr.classList.add('rd-here'); }
  window.RDX = { clock, cal, glow, saved, skeleton, empty, enter, rows, spark, pendingDetail, pendingList };
  const st = () => { if (document.querySelector('#top .top-user')) clock(); else setTimeout(st, 200); }; st();
})();
