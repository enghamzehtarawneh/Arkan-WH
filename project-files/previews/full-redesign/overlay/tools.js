/* Taskbar + Ctrl+K + مذكرة الوردية (معاينة فقط، بيانات توضيحية) */
(function () {
  const FK = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 4v14h6 M4 9h5l2 4v5 M14 18h6 M17 7v11"/><circle cx="7" cy="19" r="1.6"/><circle cx="13" cy="19" r="1.6"/></svg>';
  function bar() {
    if (document.getElementById('rd-tb')) return; document.body.classList.add('rd-has-tb');
    const t = document.createElement('div'); t.id = 'rd-tb';
    t.innerHTML = '<div class="grp"><button class="tasks" data-p="tasks">' + icon('check', 18) + 'مهامي <span class="cnt">5</span></button></div>' +
      '<div class="grp rec"><span class="lab">آخر ما فتحت:</span><a href="#/vouchers">' + icon('out', 15) + '<b>OUT-2026-00207</b></a><a href="#/items">' + icon('box', 15) + '<b>1R-0716</b> فلتر زيت</a><a href="#/machines">' + icon('truck', 15) + '<b>777D-01</b></a><a href="#/oils/entry">' + icon('drop', 15) + 'نموذج الزيوت</a><a href="#/costs">' + icon('chart', 15) + 'مركز الكلف</a></div>' +
      '<div class="grp"><button data-p="cmd">' + icon('search', 16) + 'أوامر <span class="rd-kbd">Ctrl K</span></button><button class="note-dot" data-p="note">' + icon('doc', 17) + 'مذكرة الوردية</button><button data-p="bell">' + icon('bell', 18) + '<span class="cnt">3</span></button><button class="eid"><span class="fk">' + FK + '</span>عِيد</button></div>';
    document.body.appendChild(t);
  }
  function pop(html, side) { const p = document.createElement('div'); p.className = 'rd-pop'; p.innerHTML = html; p.style[side === 'end' ? 'left' : 'right'] = '12px'; document.body.appendChild(p); return p; }
  const it = (cls, ic, b, s, go, href) => '<a class="it ' + cls + '" href="' + (href || '#') + '"><span class="ico">' + icon(ic, 18) + '</span><span class="tx"><b>' + b + '</b><small>' + s + '</small></span><span class="go">' + go + '</span></a>';
  function tasks() { document.querySelector('#rd-tb .tasks').classList.add('on');
    pop('<div class="h"><b>مهامي اليوم</b><span>مدير النظام · الجمعة 11 كانون الأول</span></div>' +
      it('bad', 'drop', 'نموذج الزيوت اليومي ناقص', 'نقطتا خام 46 و ورشة الحفارات لم تُدخلا اليوم', '2', '#/oils/entry') +
      it('warn', 'cart', 'طلب شراء بانتظار اعتمادك', 'PR-2026-00014 · فلاتر هواء لصيانة 500 · عاجل', '1', '#/prs') +
      it('warn', 'wrench', 'صيانة وقائية مستحقة هذا الأسبوع', '777D-03 خدمة 500 ساعة · D9R-01 خدمة 250 ساعة', '2', '#/pm') +
      it('info', 'box', 'أصناف تحت حد الطلب', 'منها فلتر هواء رئيسي 6I-2501 (3 من 5)', '11', '#/reports/low-stock') +
      it('ok', 'db', 'النسخة الاحتياطية', 'آخر نسخة قبل 40 دقيقة — سليمة', '✓', '#/settings') +
      '<div class="ft">العدّادات حسب صلاحياتك. أمين المستودع يرى مهامه هو فقط.</div>'); }
  function bell() { document.querySelector('#rd-tb [data-p=bell]').classList.add('on');
    pop('<div class="h"><b>الإشعارات</b><span>تعليم الكل كمقروء</span></div>' +
      it('bad', 'info', 'DEO 15W-40 قارب النفاد', 'الرصيد 523 من حد طلب 600 لتر · قبل 10 دقائق', '', '#/items') +
      it('warn', 'tire', 'إطار مستحق الاستبدال', '777D-03 أمامي يسار — عمق 9 ملم · قبل ساعة', '', '#/tires') +
      it('info', 'chat', 'رد على طلب الشراء PR-2026-00013', 'مدير الصيانة: «اصرف من المستودع» · أمس 18:40', '', '#/prs'), 'end'); }
  function note() { document.querySelector('#rd-tb .note-dot').classList.add('on');
    pop('<div class="h"><b>مذكرة لتسليم الوردية</b><span>تصل لوردية النهار عند الدخول</span></div><div class="frm">' +
      '<textarea>زيت 15W-40 في نقطة خام 46 بقي برميل واحد تقريباً، اصرفوا برميلين صباحاً قبل وردية الحفارات.</textarea>' +
      '<div class="row"><span class="tag on">عاجل</span><span class="tag">متابعة</span><span class="tag">للعلم</span></div>' +
      '<div class="row"><span class="tag">إلى: أمين المستودع</span><span class="tag">إلى: مهندس الميكانيك</span><span class="tag">إلى: الجميع</span></div>' +
      '<div class="row"><button class="btn primary">' + icon('check', 16) + 'إضافة إلى المذكرة</button><button class="btn">ربط بصنف أو آلية</button></div></div>' +
      '<div class="ft">بنود هذه الوردية: 2 · تُحفظ في السجل ويُعرف من اطّلع عليها ومتى.</div>', 'end'); }
  function cmd() {
    const bg = document.createElement('div'); bg.className = 'rd-cmd-bg';
    const r = (ic, t, s, sel, k) => '<div class="r' + (sel ? ' sel' : '') + '">' + icon(ic, 18) + '<span class="t">' + t + (s ? '<small>' + s + '</small>' : '') + '</span>' + (k ? '<kbd>' + k + '</kbd>' : '') + '</div>';
    bg.innerHTML = '<div class="rd-cmd"><div class="in">' + icon('search', 22) + '<input value="صرف 777D"><kbd>Esc</kbd></div>' +
      '<div class="gh">إجراءات</div>' + r('out', '<mark>صرف</mark> مواد على <mark>777D</mark>-01', 'شاحنة قلاب · خام 14', true, 'Enter') + r('out', '<mark>صرف</mark> مواد على <mark>777D</mark>-02', 'شاحنة قلاب · خام 14') + r('out', '<mark>صرف</mark> مواد على <mark>777D</mark>-03', 'شاحنة قلاب · خام 46') +
      '<div class="gh">آليات</div>' + r('truck', 'بطاقة <mark>777D</mark>-01', 'العداد 38,420 · كلفة الشهر 1,792.648') + r('wrench', 'إنجاز عمل على <mark>777D</mark>-01', '') +
      '<div class="gh">صفحات</div>' + r('doc', 'سجل <mark>الصرف</mark> اليومي', 'الحركة') +
      '<div class="ft"><span><kbd>↑</kbd> <kbd>↓</kbd> للتنقل</span><span><kbd>Enter</kbd> للفتح</span><span><kbd>Ctrl K</kbd> من أي شاشة</span><span>يفهم: صرف، استلام، بطاقة، تقرير + رقم</span></div></div>';
    document.body.appendChild(bg); }
  function shift() {
    const bg = document.createElement('div'); bg.className = 'rd-shift';
    const n = (c, l, t, s, a) => '<div class="n"><span class="pr ' + c + '">' + l + '</span><div class="tx">' + t + '<small>' + s + '</small></div>' + (a ? '<a href="#">' + a + '</a>' : '') + '</div>';
    bg.innerHTML = '<div class="box"><div class="hd"><b>مذكرة تسليم الوردية</b><span>من وردية الليل (أمين المستودع — حسن) · سُلّمت 05:52 · 3 بنود</span></div>' +
      n('u', 'عاجل', 'زيت 15W-40 في نقطة خام 46 بقي برميل واحد تقريباً، اصرفوا برميلين صباحاً.', 'مرتبط بنقطة: خام 46', 'فتح صرف نقطة') +
      n('m', 'متابعة', 'الإطار SN41794 على 777D-03 عمقه 9 ملم، يحتاج فحصاً عند الصيانة.', 'مرتبط بالآلية: 777D-03', 'فتح البطاقة') +
      n('i', 'للعلم', 'وصلت شحنة فلاتر من الوكيل ولم تُدخل بعد بانتظار الفاتورة.', 'بانتظار الفاتورة', 'الفواتير المعلّقة') +
      '<div class="ft"><span class="muted small">يُسجَّل أنك اطّلعت عليها ووقت ذلك.</span><span><button class="btn">لاحقاً</button> <button class="btn primary">' + icon('check', 16) + 'اطّلعت على المذكرة</button></span></div></div>';
    document.body.appendChild(bg); }
  window.RDT = { bar, tasks, bell, note, cmd, shift };
  const st = () => { if (document.querySelector('#top .top-user')) bar(); else setTimeout(st, 200); }; st();
})();
