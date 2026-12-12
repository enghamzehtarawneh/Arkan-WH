/* معاينة فقط: شاشة «لماذا هذا النظام» (#/why). لا تُحمَّل في النظام الحقيقي.
   في البناء الحقيقي: المحتوى يبقى عربياً هنا، والإنجليزية تنتقل إلى i18n/tm.json، والعنصر يُضاف إلى navItems في core.js. */
(function () {
  const D = []; // [ar, en] — تُسجَّل في EN للمعاينة
  const t = (ar, en) => { D.push([ar, en]); return ar; };

  const WHY_LEAD = t('النظام يجمع المستودع والزيوت والآليات والصيانة في مكان واحد: كل قطعة وكل لتر يُعرف أين ذهب، وعلى أي آلية، وبكم. يُدخَل كل شيء مرة واحدة، والنظام يحسب الباقي.',
    'One system for the warehouse, oils, machines and maintenance: every part and every litre is traced to a machine and a cost. Enter it once, and the system works out the rest.');

  const PROBLEMS = [
    [t('أرصدة في Excel تختلف عن الرف', 'Excel balances that differ from the shelf'), t('رصيد لحظي لكل صنف وموقع، وبطاقة حركة تشرح كل رقم', 'Live balance per item and location, with a movement card that explains every number')],
    [t('كلفة الصرف تقديرية', 'Issue cost is a guess'), t('كلفة FIFO حسب سعر كل فاتورة، تُحمَّل تلقائياً على الآلية', 'FIFO cost from each invoice price, charged to the machine automatically')],
    [t('الزيوت تُصرف دون رقابة', 'Oils issued without control'), t('براميل لنقاط التزويد، ثم لترات على كل آلية وحجرة، مع تنبيه للتزويد غير المبرر', 'Barrels to lube points, then litres per machine and compartment, with alerts on unjustified top-ups')],
    [t('الصيانة الوقائية تُنسى أو تتأخر', 'PM is forgotten or late'), t('استحقاق حسب ساعات العمل، وفحص توفر المواد قبل الموعد', 'Due by working hours, with a parts-availability check before the date')],
    [t('الورق يضيع والملفات تتلف', 'Paper gets lost, files get damaged'), t('أرشفة تلقائية، ونسخ احتياطي، وجهاز احتياطي يستلم كل تغيير خلال ثانيتين', 'Automatic archive, backups, and a standby PC that receives every change within two seconds')]
  ];

  const SECTIONS = [
    { t: 'المستودع', ic: 'box', rows: [
      ['#/inventory', t('رصيد كل صنف في كل موقع، مع التنبيه للمتدني والنافد', 'Balance of every item at every location, with low/out-of-stock alerts'), t('معرفة ما يوجد فعلاً قبل الطلب أو الوعد بالصرف', 'Know what is really there before ordering or promising an issue')],
      ['#/card', t('كل حركة للصنف مع الرصيد بعدها', 'Every movement of the item with the balance after it'), t('تفسير أي رقم عند السؤال أو التدقيق', 'Explain any number when asked or audited')],
      ['#/stocktakes', t('عدّ المخزون ومقارنته بالدفتر ثم اعتماد الفروقات', 'Count stock, compare with the books, approve differences'), t('اكتشاف الفاقد والأخطاء وتصحيحها بموافقة موثقة', 'Find losses and errors, and fix them with a documented approval')],
      ['#/used', t('القطع المفكوكة والعائدة', 'Removed and returned parts'), t('المستعملة تُصرف بلا كلفة، فلا تُحمَّل الآلية مرتين', 'Used parts are issued at zero cost, so no machine is charged twice')]
    ] },
    { t: 'الحركة', ic: 'out', rows: [
      ['#/vouchers/new/IN', t('إدخال المواد على فاتورة، وبعملة أجنبية عند الحاجة', 'Receive against an invoice, in foreign currency when needed'), t('كل كمية تدخل بسعرها الحقيقي، وهو أساس الكلفة', 'Every quantity enters at its real price, the basis of all costing')],
      ['#/vouchers/new/OUT', t('سند إخراج لآلية، أو برميل لنقطة زيوت', 'Issue to a machine, or a barrel to a lube point'), t('الكلفة تُحمَّل على الآلية والخام لحظة الصرف', 'Cost lands on the machine and the site at the moment of issue')],
      ['#/custody', t('تسليم العِدد للموظفين وإرجاعها، وبراءة الذمة', 'Tools handed to staff and returned, with clearance'), t('معرفة من يحمل كل أداة', 'Know who holds every tool')],
      ['#/pending-invoices', t('مواد استُلمت قبل فاتورتها', 'Goods received before their invoice'), t('الاستلام لا يتأخر، والسعر يُصحَّح تلقائياً عند وصول الفاتورة', 'Receiving never waits; the price corrects itself when the invoice arrives')],
      ['#/prs', t('طلب لآلية بنموذج الشركة، ثم الموافقة أو الرفض', 'Request for a machine on the company form, then approve or reject'), t('مسار واضح للطلب، والمتوفر في المستودع لا يُطلب', 'A clear path for every request; what is in stock is not ordered')]
    ] },
    { t: 'الزيوت والسوائل', ic: 'drop', rows: [
      ['#/oils', t('رصيد كل نقطة تزويد باللتر والبرميل', 'Balance of each lube point in litres and barrels'), t('معرفة ما بقي في سيارات ووحدات الصيانة دون عدّ يدوي', 'Know what is left in service trucks and units without counting')],
      ['#/oils/entry', t('تزويدات اليوم: غيار، إصلاح، فلاشنغ، إضافة', 'Today\'s fills: change, repair, flush, top-up'), t('كل لتر على آليته، مع اقتراح السائل الصحيح ومنع التكرار', 'Every litre on its machine, with the right fluid suggested and duplicates blocked')],
      ['#/oils/forecast', t('البراميل اللازمة للشهر القادم', 'Barrels needed next month'), t('الشراء في وقته قبل نفاد الزيت', 'Buy on time, before oil runs out')]
    ] },
    { t: 'الآليات والإصلاحات', ic: 'truck', rows: [
      ['#/costs', t('كلفة كل آلية حسب البند والفترة', 'Cost of each machine by category and period'), t('معرفة الآلية الأغلى ولماذا، لقرار الإصلاح أو الاستبدال', 'See which machine costs most and why, to decide repair or replace')],
      ['#/wc', t('إرسال قطعة للإصلاح أو إحضار ورشة، مع صور قبل/بعد', 'Send a part for repair or bring a workshop, with before/after photos'), t('متابعة القطعة حتى عودتها، وكلفة الإصلاح على الآلية الصحيحة', 'Track the part until it returns; repair cost lands on the right machine')],
      ['#/components', t('آخر تغيير لكل جزء رئيسي بعداد الآلية', 'Last change of every major part at its machine hours'), t('بديل تعليقات Excel، وتوقّع الأوفرهول', 'Replaces Excel comments, and helps predict overhauls')],
      ['#/tires', t('صرف الإطار برقمه، ثم تأكيد تركيبه ومتابعة المداس', 'Issue a tyre by serial, then confirm fitting and track tread'), t('لا يضيع إطار، ويُستبدل في وقته', 'No tyre is lost, and each is replaced on time')],
      ['#/get', t('الأظافر والبتات والشفرات: تركيب وعمر وكلفة', 'Teeth, bits and blades: fitting, life and cost'), t('اختيار المورد الأفضل بالكلفة لكل ساعة', 'Pick the best supplier by cost per hour')]
    ] },
    { t: 'الصيانة الوقائية', ic: 'clip', rows: [
      ['#/pm', t('الآليات المستحقة وتوفر مواد كل صيانة', 'Machines due and parts availability for each service'), t('لا تُنسى صيانة، ولا تتوقف آلية بانتظار فلتر', 'No service forgotten, no machine waiting for a filter')],
      ['#/pm/meters', t('ساعات العمل لكل آلية، ومن الهاتف', 'Working hours per machine, from the phone too'), t('العداد أساس الاستحقاق والكلفة لكل ساعة', 'The meter drives due dates and cost per hour')],
      ['#/pm/sos', t('نتائج تحليل الزيت لكل حجرة', 'Oil analysis results per compartment'), t('اكتشاف التآكل الداخلي مبكراً', 'Catch internal wear early')]
    ] },
    { t: 'التقارير والمتابعة', ic: 'chart', rows: [
      ['#/reports', t('أرصدة، راكدة، صرف، مشتريات، كلفة حسب الخام، سجل العمليات', 'Stock, slow movers, issues, purchases, cost by site, audit log'), t('كل تقرير من السندات نفسها، يُطبع ويُصدَّر Excel', 'Every report comes from the vouchers themselves, printable and exportable to Excel')],
      ['#/dashboard', t('المؤشرات الرئيسية و«مفضلتي»', 'Key indicators and My widgets'), t('كل مستخدم يبدأ يومه بما ينتظره هو', 'Each user starts the day with what is waiting for them')],
      ['#/assistant', t('مساعد يجيب عن الأسئلة ويقرأ التذكيرات', 'An assistant that answers questions and reads reminders'), t('مساعدة فورية دون البحث في الشاشات', 'Instant help without hunting through screens')]
    ] },
    { t: 'الحماية والإدارة', ic: 'shield', rows: [
      ['#/settings', t('نسخ تلقائي، أرشيف، جهاز احتياطي، تنبيهات الهاتف', 'Automatic backups, archive, standby PC, phone alerts'), t('العمل لا يتوقف والبيانات لا تضيع', 'Work never stops and data is never lost')],
      ['#/users', t('دور وصلاحيات لكل مستخدم', 'A role and permissions for each user'), t('كل شخص يرى ويعدّل ما يخصه فقط', 'Everyone sees and edits only what is theirs')]
    ] }
  ];
  SECTIONS.forEach(s => t(s.t, { 'المستودع': 'Warehouse', 'الحركة': 'Movements', 'الزيوت والسوائل': 'Oils & fluids', 'الآليات والإصلاحات': 'Machines & repairs', 'الصيانة الوقائية': 'Preventive maintenance', 'التقارير والمتابعة': 'Reports & follow-up', 'الحماية والإدارة': 'Protection & admin' }[s.t]));

  const ROLES = {
    store: { t: t('أمين المستودع', 'Storekeeper'), ic: 'box',
      work: t('استلام، صرف لآلية أو نقطة زيوت، إرجاع، عهد، صرف الإطارات ومواد الصيانة، جرد', 'Receive, issue to a machine or lube point, returns, custody, tyres and PM parts, stocktakes'),
      gain: t('رصيد صحيح دائماً، وكل سؤال عن قطعة يُجاب من بطاقة الحركة', 'A balance that is always right; every question about a part is answered from its card'),
      save: t('دفتر الصرف الورقي، ومطابقة Excel آخر الشهر، والبحث عن الفواتير', 'The paper issue book, month-end Excel matching, hunting for invoices'),
      guard: t('الفروقات غير المفسّرة في الجرد، وضياع العهد', 'Unexplained stocktake differences and lost tools'),
      alert: t('قطع متدنية، فواتير متأخرة', 'Low stock, late invoices') },
    mech: { t: t('مهندس الميكانيك', 'Mechanical engineer'), ic: 'wrench',
      work: t('النموذج اليومي للزيوت، العدادات، تسجيل الصيانة، S.O.S، تأكيد تركيب الإطار', 'Daily oil form, meters, PM records, S.O.S, tyre-fit confirmation'),
      gain: t('يعرف المستحق قبل موعده، وهل مواده متوفرة', 'Knows what is due before it is due, and whether parts are ready'),
      save: t('حساب الاستحقاق يدوياً، وجداول الزيوت والإطارات المنفصلة', 'Working out due dates by hand, separate oil and tyre sheets'),
      guard: t('الصيانة المنسية، والزيت الخاطئ للحجرة، والإدخال المكرر', 'Forgotten services, wrong fluid for a compartment, double entries'),
      alert: t('صيانة قادمة، عدادات، نموذج الزيوت، إطار بانتظار التأكيد', 'Upcoming PM, meters, oil form, tyre awaiting confirmation') },
    mgr: { t: t('مدير الصيانة', 'Maintenance manager'), ic: 'chart',
      work: t('اعتماد طلبات الشراء، متابعة اللوحة والكلف، إعداد الصيانات والزيوت', 'Approve purchase requests, follow the dashboard and costs, set up PM and oils'),
      gain: t('صورة كاملة للمستودع والآليات دون انتظار تقارير يدوية', 'The full picture of stock and machines without waiting for manual reports'),
      save: t('جمع الأرقام من عدة أشخاص وملفات', 'Collecting numbers from several people and files'),
      guard: t('قرارات مبنية على تقدير، وتكاليف مخفية', 'Decisions based on guesses, and hidden costs'),
      alert: t('المتأخر عند الآخرين، واحتياج الشهر من الزيوت', 'What others have left late, and next month\'s oil needs') }
  };
  const ROLE_OF = { storekeeper: 'store', store_manager: 'store', store_assistant: 'store', mech_engineer: 'mech', maintenance: 'mech', maint_manager: 'mgr', manager: 'mgr' };
  const L = { work: t('عملك اليومي', 'Your daily work'), gain: t('ما تكسبه', 'What you gain'), save: t('يوفّر عليك', 'Saves you'), guard: t('يحميك من', 'Protects you from'), alert: t('تصلك تنبيهات عن', 'You get alerts on') };
  t('لماذا هذا النظام', 'Why this system'); t('لك أنت', 'For you'); t('كل الأقسام', 'All sections'); t('المشكلة والحل', 'Problem and solution');
  t('قبل النظام', 'Before'); t('مع النظام', 'With the system'); t('ماذا تفعل', 'What it does'); t('لماذا وُجدت', 'Why it exists'); t('الشاشة', 'Screen');
  t('ليست ضمن صلاحياتك', 'Not in your permissions'); t('افتح', 'Open');
  t('ما تُدخِله أنت اليوم هو ما يجعل رصيد الغد وكلفة الآلية وموعد الصيانة صحيحاً. سند ناقص واحد يظهر فرقاً في الجرد وخطأً في الكلفة عند الجميع.',
    'What you enter today is what makes tomorrow\'s balance, the machine cost and the PM date right. One missing voucher shows up as a stocktake difference and a cost error for everyone.');
  if (window.EN) D.forEach(p => { if (!EN[p[0]]) EN[p[0]] = p[1]; });

  const navTitle = h => { const all = WHY_NAV_ALL(); const x = all.find(i => i.href === h); return x ? x.t : h; };

  function roleCard(k, open) {
    const r = ROLES[k];
    return '<div class="why-role">' + '<div class="why-role-hd">' + icon(r.ic, 20) + '<b>' + esc(T(r.t)) + '</b></div>' +
      ['work', 'gain', 'save', 'guard', 'alert'].map(f => '<div class="why-kv why-' + f + '"><small>' + esc(T(L[f])) + '</small><div>' + esc(T(r[f])) + '</div></div>').join('') + '</div>';
  }

  route('/why', async () => {
    const q = new URLSearchParams((location.hash.split('?')[1]) || '');
    const mine = ROLE_OF[App.user.role];
    const keys = mine ? [mine] : ['store', 'mech', 'mgr'];
    const tab = ['me', 'all', 'pb'].includes(q.get('tab')) ? q.get('tab') : 'me';
    const have = new Set(navItems().filter(x => !x.sec).map(x => x.href));
    const tabs = [['me', 'users', 'لك أنت'], ['all', 'box', 'كل الأقسام'], ['pb', 'info', 'المشكلة والحل']];

    const me = '<div class="why-roles' + (keys.length > 1 ? ' three' : '') + '">' + keys.map(k => roleCard(k)).join('') + '</div>' +
      '<div class="why-note">' + icon('info', 18) + '<span>' + esc(T('ما تُدخِله أنت اليوم هو ما يجعل رصيد الغد وكلفة الآلية وموعد الصيانة صحيحاً. سند ناقص واحد يظهر فرقاً في الجرد وخطأً في الكلفة عند الجميع.')) + '</span></div>';

    const all = SECTIONS.map(s => card(T(s.t), '<div class="table-wrap"><table class="tbl why-tbl"><thead><tr><th>' + T('الشاشة') + '</th><th>' + T('ماذا تفعل') + '</th><th>' + T('لماذا وُجدت') + '</th></tr></thead><tbody>' +
      s.rows.map(r => { const ok = have.has(r[0]); return '<tr class="' + (ok ? '' : 'why-off') + '"><td>' + (ok ? '<a href="' + r[0] + '" class="why-go">' + esc(T(navTitle(r[0]))) + '</a>' : '<span>' + esc(T(navTitle(r[0]))) + '</span><div class="muted small">' + T('ليست ضمن صلاحياتك') + '</div>') + '</td><td>' + esc(T(r[1])) + '</td><td>' + esc(T(r[2])) + '</td></tr>'; }).join('') +
      '</tbody></table></div>', '', true)).join('');

    const pb = card('', '<div class="table-wrap"><table class="tbl why-tbl"><thead><tr><th>' + T('قبل النظام') + '</th><th>' + T('مع النظام') + '</th></tr></thead><tbody>' +
      PROBLEMS.map(p => '<tr><td>' + esc(T(p[0])) + '</td><td>' + esc(T(p[1])) + '</td></tr>').join('') + '</tbody></table></div>', '', true);

    main().innerHTML = pageHead(T('لماذا هذا النظام'), esc(T(WHY_LEAD)), '') +
      '<div class="set-tabs" role="tablist">' + tabs.map(x => '<button type="button" role="tab" data-wt="' + x[0] + '" class="' + (x[0] === tab ? 'on' : '') + '">' + icon(x[1], 18) + '<span>' + T(x[2]) + '</span></button>').join('') + '</div><div class="set-hazard"></div>' +
      '<div class="why-pane" data-p="me"' + (tab === 'me' ? '' : ' hidden') + '>' + me + '</div>' +
      '<div class="why-pane" data-p="all"' + (tab === 'all' ? '' : ' hidden') + '>' + all + '</div>' +
      '<div class="why-pane" data-p="pb"' + (tab === 'pb' ? '' : ' hidden') + '>' + pb + '</div>';
    main().querySelectorAll('[data-wt]').forEach(b => b.onclick = () => {
      const k = b.dataset.wt; main().querySelectorAll('[data-wt]').forEach(x => x.classList.toggle('on', x === b));
      main().querySelectorAll('.why-pane').forEach(p => p.hidden = p.dataset.p !== k);
      history.replaceState(null, '', '#/why?tab=' + k);
    });
  });

  // المعاينة: إضافة العنصر للقائمة بعد «البحث الشامل» (في البناء الحقيقي يُكتب في navItems مباشرة)
  const orig = window.navItems;
  window.WHY_NAV_ALL = () => { const saved = App.user; const fake = Object.assign({}, saved, { role: 'admin' }); App.user = fake; try { return orig(); } finally { App.user = saved; } };
  window.navItems = function () { const out = orig(); const i = out.findIndex(x => x.href === '#/search'); out.splice(i + 1, 0, { href: '#/why', ic: 'info', t: 'لماذا هذا النظام' }); return out; };
})();
