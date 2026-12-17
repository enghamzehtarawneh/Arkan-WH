/* لوحة التحكم، أقسام المستودع، الأصناف، بطاقة الحركة، الآليات */
'use strict';

/* ================================================ لوحة التحكم */
route('/dashboard', async () => {
  const d = await GET('/api/dashboard'); const k = d.kpis; const C = COSTS();
  const R = k.repairs_open !== undefined, CC = C && can('reports') && can('costs_view');
  const quick = [can('issue_create') && btn(T('صرف مواد'), 'out', 'data-go="#/vouchers/new/OUT"', 'primary'),
    can('receipt_create') && btn(T('إدخال مواد'), 'in', 'data-go="#/vouchers/new/IN"'),
    can('pr_create') && btn(T('طلب شراء'), 'cart', 'data-go="#/prs/new"'),
    can('units_manage') && btn(T('إنجاز عمل'), 'wrench', 'data-go="#/wc/new"'),
    can('items_manage', 'machines_manage') && btn(T('استيراد البيانات'), 'up', 'data-go="#/import"')].filter(Boolean).join('');
  let h = pageHead(T('لوحة التحكم'), T('مرحباً {0}', esc(App.user.full_name)) + ' — ' + todayStr(), quick);
  h += '<div class="hero-search"><h2>' + T('ابحث عن أي مادة أو آلية') + '</h2><div class="sub">' + T('رقم القطعة أو رقمها البديل، الاسم، الماركة، الموديل، الموقع، رقم الآلية أو لوحتها، رقم السند أو الفاتورة، المورد') + '</div>' +
    '<div class="big-search"><input type="search" id="ds-q" autocomplete="off" placeholder="' + T('مثال: 1R-0750 أو فلتر زيت أو 777D-01') + '"><button class="btn primary" id="ds-go">' + icon('search', 16) + T('بحث شامل') + '</button></div></div><div id="ds-res"></div>';
  h += '<div class="kpis">' +
    kpi(T('الأصناف الفعالة'), numf(k.items_count), C && k.stock_value !== undefined ? T('قيمة الرصيد') + ': ' + money(k.stock_value) : T('في كل الأقسام'), 'brand', can('items_view') ? '#/inventory' : null) +
    kpi(T('تحت حد الطلب'), numf(k.low_stock), k.out_of_stock ? T('{0} نفد رصيدها', k.out_of_stock) : T('أصناف تحتاج طلب شراء'), k.low_stock ? 'bad' : 'ok', '#/items?low=1') +
    (R ? kpi(T('قطع في الإصلاح الآن'), numf(k.repairs_open), k.repairs_late ? T('{0} لها أكثر من 30 يوماً', k.repairs_late) : T('لا توجد إصلاحات متأخرة'), k.repairs_late ? 'warn' : '', '#/repairs') : '') +
    (C ? kpi(T('كلفة المواد المصروفة هذا الشهر'), money(k.month_issues), T('{0} سند صرف اليوم', numf(k.today_issues)), '', CC ? '#/costs' : '#/reports/issues') : kpi(T('سندات صرف اليوم'), numf(k.today_issues), '', '', '#/vouchers?type=OUT')) +
    kpi(T('بانتظار الفاتورة'), numf(k.pending_invoices || 0), '', k.pending_invoices ? 'warn' : '', '#/pending-invoices') +
    kpi(T('طلبات شراء مفتوحة'), numf(k.open_prs), k.pending_prs ? T('{0} بانتظار الاعتماد', k.pending_prs) : '', k.pending_prs ? 'warn' : '', '#/prs') + '</div>';
  // ثلاث مهام المستودع: حفظ القطع، الإصلاحات، كلف الآليات
  const n = 1 + (R ? 1 : 0) + (C ? 1 : 0) + (d.pm_due ? 1 : 0);
  h += '<div class="grid ' + (n === 4 ? 'g2' : n === 3 ? 'g3' : n === 2 ? 'g2' : '') + '">' +
    card(T('تذكير: قطع رصيدها متدنٍّ'), '<div id="d-low"></div>', btn(T('استمع'), 'vol', 'id="d-say-low" title="' + T('عيد يقرأ التذكيرات') + '"', 'sm') + (can('pr_create') ? '<a class="btn sm" href="#/prs/new?low=1">' + icon('cart', 14) + T('طلب شراء للنواقص') + '</a>' : ''), true) +
    (R ? card(T('تذكير: إصلاحات لم تعد بعد'), '<div id="d-rep"></div>', btn(T('استمع'), 'vol', 'id="d-say-rep" title="' + T('عيد يقرأ التذكيرات') + '"', 'sm') + '<a class="btn sm" href="#/repairs">' + T('كل الإصلاحات') + '</a>', true) : '') +
    (d.pm_due ? card(T('تذكير: الصيانة الوقائية'), '<div id="d-pm"></div>', btn(T('استمع'), 'vol', 'id="d-say-pm" title="' + T('عيد يقرأ التذكيرات') + '"', 'sm') + '<a class="btn sm" href="#/pm">' + T('لوحة الاستحقاق') + '</a>', true) : '') +
    (C ? card(T('كلف الآليات — آخر 30 يوماً'), barList((d.top_machines || []).map(m => ({ label: m.code, sub: TD(m.type) + ' ' + (m.model || ''), value: m.total, href: '#/machines/' + m.id })), { fmt: v => money(v) }), CC ? '<a class="btn sm" href="#/costs">' + T('مركز الكلف') + '</a>' : '') : '') + '</div>';
  const mshort = m => { const [y, mm] = m.split('-'); return mm + '/' + y.slice(2); };
  if (C && d.monthly) {
    h += '<div class="grid g2">' + card(T('صافي تكلفة المواد المصروفة شهرياً'), columnChart(d.monthly.map(m => ({ label: m.month, short: mshort(m.month), value: m.total })), { fmt: v => money(v), label: T('صافي تكلفة المواد المصروفة شهرياً') }), CC ? '<a class="btn sm" href="#/costs?by=month">' + T('التفاصيل') + '</a>' : '') +
      ((d.by_site || []).length ? card(T('تكلفة المواد حسب الخام — هذا الشهر'), barList(d.by_site.map(x => ({ label: TD(x.site), value: x.total })), { fmt: v => money(v) }), CC ? '<a class="btn sm" href="#/costs?by=site">' + T('التفاصيل') + '</a>' : '') : '') + '</div>';
  }
  h += card(T('آخر الحركات'), '<div id="d-rec"></div>', can('vouchers_view') ? '<a class="btn sm" href="#/vouchers">' + T('كل السندات') + '</a>' : '', true);
  main().innerHTML = h;
  bindBigSearch('#ds-q', '#ds-res', { limit: 6 });
  $('#ds-go').onclick = () => { const v = $('#ds-q').value.trim(); go('#/search' + (v ? qs({ q: v }) : '')); };
  const PR = partReminders(d.low_stock), RR = R ? repairReminders(d.in_repair || []) : [];
  $('#d-low').innerHTML = remindersHTML(PR, { group: true, empty: T('كل الأصناف فوق حد الطلب') });
  $('#d-say-low').onclick = () => eidSpeak(PR.length ? remindersSpeech(PR, [], 8, 0) : T('كل الأصناف فوق حد الطلب.'), true);
  if (d.pm_due) { const PMR = pmReminders(d.pm_due, d.pm_pending); $('#d-pm').innerHTML = remindersHTML(PMR, { empty: T('لا توجد صيانات مستحقة ولا عينات بانتظار النتيجة') }); $('#d-say-pm').onclick = () => eidSpeak(PMR.length ? pmSpeech(PMR, 8) : T('لا توجد صيانات مستحقة.'), true); }
  if (R) { $('#d-rep').innerHTML = remindersHTML(RR, { empty: T('لا توجد قطع في الإصلاح') }); $('#d-say-rep').onclick = () => eidSpeak(RR.length ? remindersSpeech([], RR, 0, 8) : T('لا توجد قطع في الإصلاح.'), true); }
  renderTable($('#d-rec'), [{ key: 'no', label: T('السند'), cls: 'pn' }, { label: T('النوع'), html: r => vtb(r.type) }, { key: 'date', label: T('التاريخ') }, { key: 'time', label: T('الوقت') },
    { label: T('الجهة'), get: r => r.machine_code || r.supplier || '' }, { key: 'receiver_name', label: T('المستلم') }, { key: 'total', label: T('القيمة'), type: 'money' }],
    d.recent, { onRow: r => go('#/vouchers/' + r.id), rowClass: r => r.status === 'cancelled' ? 'cancelled' : '' });
  $('#ds-q').focus();
}, ['dashboard']);

/* ================================================ البحث الشامل: كل النتائج من كل الأقسام */
route('/search', async (q) => {
  main().innerHTML = pageHead(T('البحث الشامل'), T('المواد والآليات والإطارات والسندات وطلبات الشراء والفواتير والموردون والموظفون')) +
    '<div class="hero-search"><div class="big-search"><input type="search" id="sq" autocomplete="off" value="' + esc(q.q || '') + '" placeholder="' + T('رقم قطعة، اسم، ماركة، موديل، موقع، رقم آلية، رقم سند…') + '"><button class="btn primary" id="sq-go">' + icon('search', 16) + T('بحث') + '</button></div>' +
    '</div><div id="sq-res"></div>';
  const run = bindBigSearch('#sq', '#sq-res', { onType: v => { try { history.replaceState(null, '', '#/search' + (v ? qs({ q: v }) : '')); } catch (e) { } }, empty: '<div class="empty-state">' + T('اكتب كلمة البحث في الخانة أعلاه') + '</div>' });
  $('#sq-go').onclick = run;
  if (!q.q) $('#sq-res').innerHTML = '<div class="empty-state">' + T('اكتب كلمة البحث في الخانة أعلاه') + '</div>';
  $('#sq').focus();
});

/* ================================================ الجرد: كل الأقسام بموادها ومواقعها */
route('/inventory', async (q) => {
  const C = COSTS();
  main().innerHTML = pageHead(T('الجرد: الأقسام والمواد والمواقع'), T('كل مواد المستودع مرتبة حسب القسم أو الموقع، مع الأرصدة وأماكن التخزين'),
    (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="iv-x"') : '') + btn(T('طباعة'), 'print', 'id="iv-p"') + (can('stocktake') ? btn(T('الجرد الفعلي (عدّ المخزون)'), 'clip', 'data-go="#/stocktakes"') : '')) +
    '<div class="filters card" style="padding:10px 14px"><div class="fld grow"><label>' + T('بحث') + '</label><input type="search" id="iv-q" value="' + esc(q.q || '') + '" placeholder="' + T('رقم القطعة، البديل، الاسم، الماركة، الموقع') + '"></div>' +
    '<div class="fld"><label>' + T('تجميع حسب') + '</label><div class="seg" id="iv-by">' + [['section', 'القسم'], ['location', 'الموقع'], ['category', 'الفئة']].map(x => '<button data-v="' + x[0] + '" class="' + ((q.by || 'section') === x[0] ? 'on' : '') + '">' + T(x[1]) + '</button>').join('') + '</div></div>' +
    '<div class="fld"><label>&nbsp;</label><label class="check"><input type="checkbox" id="iv-stk"> ' + T('بالرصيد فقط') + '</label></div><div class="fld"><label>&nbsp;</label><label class="check"><input type="checkbox" id="iv-low"> ' + T('تحت حد الطلب فقط') + '</label></div></div>' +
    '<div id="iv-k"></div><div class="tbl-hint">' + T('ضغطة على الصف تحدّده، وضغطتان تفتحان بطاقة المادة.') + '</div><div id="iv-out">' + loading() + '</div>';
  const r = await GET('/api/items' + qs({ limit: 10000, all: 1, sort: 'part_no' }));
  const all = r.rows;
  let by = q.by || 'section', groups = [], shown = [];
  const ORDER = Object.keys(SECTION_T);
  const keyOf = x => by === 'section' ? (x.section || '') : by === 'location' ? (String(x.location || '').trim()) : (x.category || '');
  const labelOf = k => by === 'section' ? (SECTION_T[k] ? T(SECTION_T[k]) : T('غير مصنّف')) : by === 'location' ? (k || T('بدون موقع')) : (k ? TD(k) : T('بدون فئة'));
  const cols = [{ label: T('رقم القطعة'), html: x => '<a class="pn ltr" href="#/items/' + x.id + '">' + esc(x.part_no) + '</a>', xget: x => x.part_no }, { label: T('الصنف'), get: x => itemName(x) }, { key: 'brand', label: T('الماركة') },
    { label: by === 'section' ? T('الفئة') : T('القسم'), get: x => by === 'section' ? catName(x) : T(SECTION_T[x.section] || '') }, { key: 'location', label: T('الموقع'), show: by !== 'location' },
    { key: 'qty', label: T('الرصيد'), type: 'qty', cls: 'qty-cell' }, { label: T('الوحدة'), get: x => TD(x.unit) }, { key: 'min_qty', label: T('حد الطلب'), type: 'qty' }, { key: 'value', label: T('القيمة'), type: 'money' }];
  const norm_ = x => String(x || '').toLowerCase().replace(/[\s\-_./]/g, '');
  const draw = () => {
    const t = norm_($('#iv-q').value), stk = $('#iv-stk').checked, low = $('#iv-low').checked;
    shown = all.filter(x => (!t || [x.part_no, x.alt_part_nos, x.oem_ref, x.name, x.name_en, x.brand, x.models, x.location, x.category].some(v => norm_(v).includes(t))) && (!stk || x.qty > 0) && (!low || (x.min_qty > 0 && x.qty <= x.min_qty)));
    const m = new Map(); shown.forEach(x => { const k = keyOf(x); if (!m.has(k)) m.set(k, []); m.get(k).push(x); });
    groups = [...m.entries()].map(([k, rows]) => ({ k, label: labelOf(k), rows, value: rows.reduce((a, x) => a + (x.value || 0), 0), low: rows.filter(x => x.min_qty > 0 && x.qty <= x.min_qty).length }));
    groups.sort((a, b) => by === 'section' ? ((ORDER.indexOf(a.k) + 1 || 99) - (ORDER.indexOf(b.k) + 1 || 99)) : (!a.k) - (!b.k) || String(a.k).localeCompare(String(b.k), 'ar', { numeric: true }));
    const locs = new Set(all.map(x => String(x.location || '').trim()).filter(Boolean)).size;
    $('#iv-k').innerHTML = '<div class="kpis">' + kpi(T('الأصناف المعروضة'), numf(shown.length), T('من أصل {0}', numf(all.length)), 'brand') + kpi(T('عدد المواقع'), numf(locs)) +
      kpi(T('تحت حد الطلب'), numf(shown.filter(x => x.min_qty > 0 && x.qty <= x.min_qty).length), '', 'bad') + (C ? kpi(T('قيمة المعروض'), money(shown.reduce((a, x) => a + (x.value || 0), 0))) : '') + '</div>';
    $('#iv-out').innerHTML = groups.length ? groups.map((g, i) => '<div class="card inv-sec"><div class="hd"><h3>' + esc(g.label) + ' <span class="badge">' + numf(g.rows.length) + '</span>' + (g.low ? ' <span class="badge bad">' + T('{0} تحت حد الطلب', g.low) + '</span>' : '') + '</h3>' +
      (C ? '<div class="small">' + T('القيمة') + ': <b>' + money(g.value) + '</b></div>' : '') + '</div><div class="bd flush" id="iv-g' + i + '"></div></div>').join('') : '<div class="empty-state">' + T('لا توجد مواد مطابقة') + '</div>';
    groups.forEach((g, i) => renderTable($('#iv-g' + i), cols, g.rows, { onRow: (x, e, tr) => selectRow(tr), onDbl: x => go('#/items/' + x.id), rowClass: x => x.min_qty > 0 && x.qty <= x.min_qty ? (x.qty <= 0 ? 'low out' : 'low') : '' }));
  };
  $('#iv-q').oninput = debounce(draw, 150); $('#iv-stk').onchange = draw; $('#iv-low').onchange = draw;
  $$('#iv-by button').forEach(b => b.onclick = () => { by = b.dataset.v; $$('#iv-by button').forEach(x => x.classList.toggle('on', x === b)); draw(); });
  draw();
  const xcols = () => [{ label: by === 'section' ? T('القسم') : by === 'location' ? T('الموقع') : T('الفئة'), get: x => labelOf(keyOf(x)) }].concat(cols);
  const title = T('الجرد: الأقسام والمواد والمواقع');
  if ($('#iv-x')) $('#iv-x').onclick = () => exportRows(title, todayStr(), xcols(), groups.flatMap(g => g.rows));
  $('#iv-p').onclick = () => printDoc(title, todayStr(), groups.map(g => '<div class="p-sec">' + esc(g.label) + ' (' + g.rows.length + ')</div>' + pTable(cols, g.rows)).join(''));
}, ['items_view']);

/* ================================================ أقسام المستودع */
const SECTION_T = { filters: 'الفلاتر', oils: 'الزيوت والشحوم', tires: 'الإطارات', parts: 'قطع الغيار', consumables: 'المواد الاستهلاكية', tools: 'العِدد والأدوات' };
route('/section/:key', async (q, key) => {
  if (!SECTION_T[key]) throw new Error(T('القسم غير موجود'));
  let listQ = q.q || '', hl = q.hl || '';
  const draw = async () => {
    const pv = periodVal();
    const d = await GET('/api/sections/' + key + qs({ from: pv.from || q.from, to: pv.to || q.to }));
    const C = COSTS(), k = d.kpis;
    const unitNote = key === 'oils' ? ' ' + T('(باللتر/الكغم)') : '';
    let h = pageHead(T(SECTION_T[key]), T('الرصيد والاستهلاك') + ' — ' + periodLabel(d.from, d.to),
      (can('issue_create') ? btn(T('صرف'), 'out', 'id="s-out"', 'primary') : '') + (can('items_manage') ? btn(T('صنف جديد'), 'plus', 'id="s-add"') : '') +
      (can('pr_create') ? btn(T('طلب شراء للنواقص'), 'cart', 'id="s-pr"') : '') + btn(T('طباعة'), 'print', 'id="s-print"'));
    h += '<div class="filters card" style="padding:10px 14px">' + periodFields(d) + '</div>';
    // 1) إحصائيات القسم
    h += '<div class="kpis">' + kpi(T('عدد الأصناف'), numf(k.count)) + kpi(T('الكمية بالمستودع') + unitNote, qty(k.qty)) +
      (C ? kpi(T('قيمة الرصيد'), money(k.value)) : '') + kpi(T('تحت حد الطلب'), numf(k.low), '', k.low ? 'bad' : 'ok') +
      kpi(T('الاستهلاك خلال الفترة') + unitNote, qty(k.used_qty)) + (C ? kpi(T('تكلفة الاستهلاك'), money(k.used_value)) : '') + '</div>';
    h += '<div class="grid g2">' + card(T('الاستهلاك حسب الآلية'), barList(d.by_machine.slice(0, 12).map(m => ({ label: m.code || '—', sub: m.plate_no || TD(m.type), value: C ? m.total : m.qty, href: m.id ? '#/machines/' + m.id : null })), { fmt: v => C ? money(v) : qty(v) })) +
      card(T('الأكثر استهلاكاً'), '<div id="s-top"></div>', '', true) + '</div>';
    // 2) كشف مواد القسم مع البحث
    h += card(T('كشف مواد القسم'), '<div class="filters" style="padding:10px 14px 0"><div class="fld grow"><input type="search" id="s-q" value="' + esc(listQ) + '" placeholder="' + T('ابحث في مواد القسم: رقم القطعة، البديل، الاسم، الماركة، الموديل، الموقع') + '"></div>' +
      '<div class="fld"><label class="check"><input type="checkbox" id="s-low"> ' + T('تحت حد الطلب فقط') + '</label></div><div class="fld"><label class="check"><input type="checkbox" id="s-stk"> ' + T('بالرصيد فقط') + '</label></div></div>' +
      '<div id="s-cnt" class="muted small" style="padding:4px 14px"></div><div class="tbl-hint">' + T('ضغطة على الصف تحدّده، وضغطتان تفتحان بطاقة المادة.') + '</div><div id="s-items"></div>', btn('Excel', 'dl', 'id="s-x0"', 'sm'), true);
    const grouped = d.groups.some(g => g.members.length > 1);
    if (grouped) h += card(T('الأرصدة حسب الرقم الأصلي مع تفصيل البدائل'), '<div id="s-stock"></div>', btn('Excel', 'dl', 'id="s-x1"', 'sm'), true);
    h += card(T('الاستهلاك حسب الآلية والصنف'), '<div id="s-mi"></div>', btn('Excel', 'dl', 'id="s-x2"', 'sm'), true);
    h += card(T('آخر الحركات'), '<div id="s-rec"></div>', '', true);
    main().innerHTML = h;
    bindPeriod(draw);
    const itemCols = [{ label: T('رقم القطعة'), html: r => '<a class="pn ltr" href="#/items/' + r.id + '">' + esc(r.part_no) + '</a>', xget: r => r.part_no }, { label: T('الصنف'), get: r => itemName(r) }, { key: 'brand', label: T('الماركة') },
      { label: T('الرقم الأصلي / البدائل'), get: r => [r.oem_ref, r.alt_part_nos].filter(Boolean).join(' · ') }, { key: 'location', label: T('الموقع') },
      { key: 'qty', label: T('الرصيد'), type: 'qty', cls: 'qty-cell' }, { label: T('الوحدة'), get: r => TD(r.unit) }, { key: 'min_qty', label: T('حد الطلب'), type: 'qty' },
      { key: 'avg_cost', label: T('متوسط التكلفة'), type: 'money' }, { key: 'value', label: T('القيمة'), type: 'money' }];
    const norm_ = x => String(x || '').toLowerCase().replace(/[\s\-_./]/g, '');
    const match = (r, t) => !t || [r.part_no, r.alt_part_nos, r.oem_ref, r.name, r.name_en, r.brand, r.models, r.location, r.category].some(v => norm_(v).includes(t));
    let shown = [];
    const drawItems = () => {
      const t = norm_($('#s-q').value), low = $('#s-low').checked, stk = $('#s-stk').checked;
      shown = d.items.filter(r => r.active !== 0 && match(r, t) && (!low || (r.min_qty > 0 && r.qty <= r.min_qty)) && (!stk || r.qty > 0));
      $('#s-cnt').textContent = T('المعروض {0} من {1}', shown.length, d.items.length);
      renderTable($('#s-items'), itemCols, shown, { onRow: (r, e, tr) => selectRow(tr), onDbl: r => go('#/items/' + r.id), rowClass: r => (r.min_qty && r.qty <= r.min_qty ? (r.qty <= 0 ? 'low out ' : 'low ') : '') + (String(r.id) === String(hl) ? 'hl' : ''), empty: T('لا توجد مواد مطابقة') });
      const tr = $('#s-items tr.hl'); if (tr) setTimeout(() => tr.scrollIntoView({ block: 'center', behavior: 'smooth' }), 80);
    };
    $('#s-q').oninput = debounce(() => { listQ = $('#s-q').value; hl = ''; drawItems(); }, 150);
    $('#s-low').onchange = drawItems; $('#s-stk').onchange = drawItems;
    drawItems();
    if (grouped) {
      const stockCols = [{ label: T('الرقم الأصلي'), html: g => '<a class="pn" href="#/card?item=' + g.members[0].id + '">' + esc(g.ref) + '</a>', xget: g => g.ref },
        { label: T('الصنف'), get: g => g.name }, { key: 'qty', label: T('الرصيد الإجمالي'), type: 'qty' }, { key: 'min_qty', label: T('حد الطلب'), type: 'qty' },
        { label: T('تفصيل الأرقام والماركات'), html: g => '<div class="grp-members">' + g.members.map(m => '<span><a class="ltr" href="#/items/' + m.id + '">' + esc(m.part_no) + '</a> ' + esc(m.brand || '') + ': <b>' + qty(m.qty) + '</b>' + (m.location ? ' <span class="muted">(' + esc(m.location) + ')</span>' : '') + '</span>').join('') + '</div>',
          xget: g => g.members.map(m => m.part_no + ' ' + (m.brand || '') + ': ' + m.qty).join(' | ') },
        { key: 'value', label: T('القيمة'), type: 'money' }];
      renderTable($('#s-stock'), stockCols, d.groups, { rowClass: g => g.min_qty && g.qty <= g.min_qty ? (g.qty <= 0 ? 'low out' : 'low') : '' });
      $('#s-x1').onclick = () => exportRows(T(SECTION_T[key]) + ' — ' + T('الأرصدة'), periodLabel(d.from, d.to), stockCols, d.groups);
    }
    renderTable($('#s-top'), [{ key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { label: T('الصنف'), get: r => r.name }, { key: 'brand', label: T('الماركة') }, { key: 'qty', label: T('الكمية'), type: 'qty' }, { key: 'total', label: T('التكلفة'), type: 'money' }], d.by_item.slice(0, 10), { onRow: r => go('#/items/' + r.id) });
    const miCols = [{ key: 'code', label: T('الآلية'), cls: 'pn' }, { key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'name', label: T('الصنف') }, { key: 'qty', label: T('الكمية'), type: 'qty' }, { label: T('الوحدة'), get: r => TD(r.unit) }, { key: 'total', label: T('التكلفة'), type: 'money' }];
    renderTable($('#s-mi'), miCols, d.by_machine_item);
    renderTable($('#s-rec'), [{ key: 'date', label: T('التاريخ') }, { key: 'time', label: T('الوقت') }, { key: 'no', label: T('السند'), cls: 'pn' }, { key: 'machine', label: T('الآلية') }, { key: 'plate_no', label: T('اللوحة') },
      { key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'qty', label: T('الكمية'), type: 'qty' }, { key: 'receiver_name', label: T('المستلم') }, { key: 'notes', label: T('ملاحظة') }], d.recent, { onRow: r => go('#/vouchers/' + r.voucher_id) });
    const title = T(SECTION_T[key]);
    $('#s-x0').onclick = () => exportRows(title + ' — ' + T('كشف المواد'), todayStr(), itemCols, shown);
    $('#s-x2').onclick = () => exportRows(title + ' — ' + T('الاستهلاك حسب الآلية والصنف'), periodLabel(d.from, d.to), miCols, d.by_machine_item);
    if ($('#s-out')) $('#s-out').onclick = () => go('#/vouchers/new/OUT');
    if ($('#s-add')) $('#s-add').onclick = () => itemForm(null, key);
    if ($('#s-pr')) $('#s-pr').onclick = () => go('#/prs/new?low=1&section=' + key);
    $('#s-print').onclick = () => printDoc(title, periodLabel(d.from, d.to), '<div class="p-sec">' + T('كشف المواد') + '</div>' + pTable(itemCols, shown) + '<div class="p-sec">' + T('الاستهلاك حسب الآلية والصنف') + '</div>' + pTable(miCols, d.by_machine_item));
  };
  await draw();
}, ['items_view']);

/* ================================================ الأصناف */
route('/items', async (q) => {
  const meta = App.meta;
  let offset = 0, rows = [], total = 0;
  const cats = '<option value="">' + T('كل الفئات') + '</option>' + meta.categories.map(c => '<option value="' + c.id + '"' + (String(q.category_id) === String(c.id) ? ' selected' : '') + '>' + esc(catName({ category: c.name, category_en: c.name_en })) + '</option>').join('');
  main().innerHTML = pageHead(T('كل الأصناف'), T('الأرصدة الحالية لكل المواد مع البدائل'),
    (can('items_manage') ? btn(T('إضافة صنف'), 'plus', 'id="i-add"', 'primary') + btn(T('استيراد من Excel'), 'up', 'id="i-imp"') : '') +
    (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="i-exp"') : '') + btn(T('طباعة'), 'print', 'id="i-print"')) +
    '<div class="filters card" style="padding:10px 14px"><div class="fld grow"><label>' + T('بحث') + '</label><input type="search" id="i-q" value="' + esc(q.q || '') + '" placeholder="' + T('رقم القطعة أو البديل أو الاسم أو الموديل أو الموقع') + '"></div>' +
    '<div class="fld"><label>' + T('الفئة') + '</label><select id="i-cat">' + cats + '</select></div>' +
    '<div class="fld"><label>&nbsp;</label><label class="check"><input type="checkbox" id="i-low"' + (q.low ? ' checked' : '') + '> ' + T('تحت حد الطلب فقط') + '</label></div>' +
    '<div class="fld"><label>&nbsp;</label><label class="check"><input type="checkbox" id="i-stock"> ' + T('بالرصيد فقط') + '</label></div></div>' +
    '<div class="card"><div class="hd"><h3 id="i-count"></h3></div><div class="bd flush" id="i-tbl"></div><div class="more" id="i-more"></div></div>';
  const cols = [{ key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { label: T('الصنف'), html: r => esc(itemName(r)) + (r.oem_ref ? ' <span class="badge">' + T('بديل') + ' ' + esc(r.oem_ref) + '</span>' : ''), xget: r => itemName(r) },
    { key: 'brand', label: T('الماركة') }, { label: T('الفئة'), get: r => catName(r) }, { key: 'location', label: T('الموقع') },
    { key: 'qty', label: T('الرصيد'), type: 'qty', cls: 'qty-cell' }, { label: T('الوحدة'), get: r => TD(r.unit) }, { key: 'min_qty', label: T('حد الطلب'), type: 'qty' },
    { label: T('رصيد البدائل'), type: 'qty', get: r => r.group_count > 1 ? r.group_qty : null }, { key: 'avg_cost', label: T('متوسط التكلفة'), type: 'money' }, { key: 'value', label: T('القيمة'), type: 'money' }];
  const params = () => ({ q: $('#i-q').value.trim(), category_id: $('#i-cat').value, low: $('#i-low').checked ? 1 : '', instock: $('#i-stock').checked ? 1 : '' });
  const load = async (more) => {
    if (!more) { offset = 0; rows = []; }
    const r = await GET('/api/items' + qs(Object.assign(params(), { limit: 200, offset })));
    rows = rows.concat(r.rows); total = r.count; offset += r.rows.length;
    $('#i-count').innerHTML = T('{0} صنف', numf(total)) + (COSTS() && r.total_value !== undefined ? ' — ' + T('القيمة') + ': ' + money(r.total_value, true) : '');
    renderTable($('#i-tbl'), cols, rows, { onRow: x => go('#/items/' + x.id), rowClass: x => x.min_qty > 0 && x.qty <= x.min_qty ? (x.qty <= 0 ? 'low out' : 'low') : '' });
    $('#i-more').innerHTML = rows.length < total ? btn(T('عرض المزيد'), '', 'id="i-mb"') : '';
    if ($('#i-mb')) $('#i-mb').onclick = () => load(true);
  };
  $('#i-q').oninput = debounce(() => load(), 300);
  ['#i-cat', '#i-low', '#i-stock'].forEach(s => $(s).onchange = () => load());
  if ($('#i-add')) $('#i-add').onclick = () => itemForm();
  if (consumeAdd(q) && can('items_manage')) itemForm();
  if ($('#i-imp')) $('#i-imp').onclick = () => importDialog('items');
  if ($('#i-exp')) $('#i-exp').onclick = async () => { const r = await GET('/api/items' + qs(Object.assign(params(), { limit: 2000 }))); exportRows(T('أرصدة الأصناف'), todayStr(), cols, r.rows); };
  $('#i-print').onclick = async () => { const r = await GET('/api/items' + qs(Object.assign(params(), { limit: 2000 }))); printDoc(T('أرصدة الأصناف'), todayStr(), pTable(cols.map(c => Object.assign({}, c, { html: null })), r.rows)); };
  await load();
}, ['items_view']);

async function itemForm(item, section, prefill) {
  const meta = App.meta; const edit = !!item && !prefill;
  const catOpts = meta.categories.filter(c => !section || c.section === section).map(c => ({ v: c.id, l: catName({ category: c.name, category_en: c.name_en }) }));
  const fields = [
    { key: 'part_no', label: T('رقم القطعة'), required: true, ltr: true },
    { key: 'name', label: T('اسم الصنف (عربي)'), required: true },
    { key: 'name_en', label: T('اسم الصنف (إنجليزي)'), ltr: true },
    { key: 'category_id', label: T('الفئة / القسم'), type: 'select', options: [{ v: '', l: '—' }].concat(catOpts.length ? catOpts : meta.categories.map(c => ({ v: c.id, l: c.name }))) },
    { key: 'brand', label: T('الماركة'), list: ['Caterpillar', 'Fleetguard', 'Donaldson', 'Baldwin', 'Mann-Filter', 'Hengst', 'Mercedes-Benz', 'Toyota'].concat(meta.brands || []) },
    { key: 'oem_ref', label: T('الرقم الأصلي (إن كان الصنف بديلاً)'), ltr: true, hint: T('مثال: صنف Fleetguard بديل للرقم 1R-0750 → اكتب 1R-0750') },
    { key: 'alt_part_nos', label: T('الأرقام البديلة (Replacement / القديمة)'), ltr: true, hint: T('افصل بفاصلة. البحث بأي رقم منها يجد هذه المادة') },
    { key: 'sap_no', label: T('رقم SAP (SAP Part NO)'), ltr: true },
    { key: 'unit', label: T('الوحدة'), def: 'حبة', list: ['حبة', 'طقم', 'لتر', 'كغم', 'متر', 'برميل', 'علبة'].concat(meta.units || []) },
    { key: 'location', label: T('الموقع (المنطقة-الرف-العلبة)'), ph: 'A-1-1', ltr: true },
    { key: 'models', label: T('الآليات / الموديلات المتوافقة') },
    { key: 'min_qty', label: T('حد إعادة الطلب'), type: 'number', def: 0 },
    { key: 'max_qty', label: T('الحد الأعلى'), type: 'number', def: 0 },
    { key: 'where_used', label: T('Where Used — الموديلات و Prefix'), type: 'textarea', span: 'all', ltr: true, ph: '992G (AXG1-UP), 777D (AGC1-UP), 3508B ENGINE (1PW1-UP)', hint: T('من SIS: الموديل مع Prefix الرقم التسلسلي ومداه. يطابقه النظام مع شاصي ومحرك كل آلية') },
    { key: 'notes', label: T('ملاحظات'), type: 'textarea', span: 'all' }];
  if (!edit && COSTS()) fields.push({ key: 'opening_qty', label: T('الرصيد الافتتاحي'), type: 'number', def: 0 }, { key: 'opening_cost', label: T('تكلفة الوحدة للرصيد الافتتاحي'), type: 'number', def: '' });
  if (edit) fields.push({ key: 'active', label: T('صنف فعال'), type: 'checkbox', def: 1 });
  const r = await formModal({ title: edit ? T('تعديل صنف') : T('إضافة صنف'), size: 'wide', fields, values: item || {}, onSubmit: d => edit ? PUT('/api/items/' + item.id, d) : POST('/api/items', d) });
  if (r) { toast(T('تم الحفظ')); App.meta = await GET('/api/meta'); if (prefill) return r; if (edit) navigate(); else go('#/items/' + r.id); }
  return r;
}

async function importDialog(kind) {
  const isM = kind === 'machines';
  const body = '<p>' + (isM ? T('ارفع ملف Excel أو CSV فيه قائمة الآليات. يتعرف النظام على الأعمدة بأسمائها (رقم الآلية، النوع، الموديل، اللوحة…).') : T('ارفع ملف Excel أو CSV فيه قائمة المواد. يتعرف النظام على الأعمدة بأسمائها (رقم القطعة، اسم الصنف، الفئة، الكمية، التكلفة…). الكمية والتكلفة تُسجلان رصيداً افتتاحياً للأصناف الجديدة فقط.')) + '</p>' +
    (isM ? '' : '<p class="hint">' + T('يعرض النظام معاينة أولاً، ولا يُحفظ شيء ولا يُرحَّل أي رصيد قبل موافقتك.') + '</p>') +
    '<p><a href="#" id="tpl">' + icon('dl', 14) + ' ' + T('تحميل قالب جاهز') + '</a></p>' + (isM ? '' : '<label class="check"><input type="checkbox" id="upd" checked> ' + T('تحديث بيانات الأصناف الموجودة (لا يغير الأرصدة)') + '</label>') + '<div id="imp-res" style="margin-top:12px"></div>';
  const done = r => '<div class="alert ok">' + T('جديد: {0} — محدّث: {1} — متجاهل: {2}', r.created, r.updated, r.skipped) + (r.opening_lines ? '<br>' + T('أرصدة افتتاحية: {0} صنف', r.opening_lines) : '') + '</div>' + (r.errors.length ? '<div class="alert bad">' + r.errors.map(esc).join('<br>') + '</div>' : '');
  const m = modal({ title: isM ? T('استيراد الآليات') : T('استيراد الأصناف'), size: isM ? '' : 'wide', body, actions: [{ label: isM ? T('اختيار الملف ورفعه') : T('اختيار الملف ومعاينته'), cls: 'primary', onClick: async () => {
    const f = await pickFile('.xlsx,.csv'); if (!f) return;
    const res = $('#imp-res'); res.innerHTML = loading();
    try {
      const data = await fileToB64(f), update = isM ? 1 : ($('#upd').checked ? 1 : 0);
      if (isM) { res.innerHTML = done(await POST('/api/import/' + kind, { filename: f.name, data, update })); App.meta = await GET('/api/meta'); return; }
      const p = await POST('/api/import/items/preview', { filename: f.name, data, update });
      itemsPreview(res, p, f.name, async () => {
        res.innerHTML = loading();
        try { res.innerHTML = done(await POST('/api/import/' + kind, { filename: f.name, data, update })); App.meta = await GET('/api/meta'); }
        catch (e) { res.innerHTML = '<div class="alert bad">' + esc(e.message) + '</div>'; }
      });
    } catch (e) { res.innerHTML = '<div class="alert bad">' + esc(e.message) + '</div>'; }
  } }, { label: T('إغلاق'), onClick: c => { c(); navigate(); } }] });
  $('#tpl', m.el).onclick = e => { e.preventDefault(); download('/api/template/' + kind).catch(toastErr); };
}

/* معاينة استيراد الأصناف: لا ترحيل قبل الموافقة. التحذيرات بالترتيب: كمية بتكلفة صفر، ثم بلا موقع، ثم بلا حد طلب */
function itemsPreview(res, p, fname, onConfirm) {
  const W = p.warnings || {}, N = p.warning_counts || {};
  const rowsTbl = (list, withQty) => '<div class="table-wrap"><table class="tbl"><thead><tr><th class="num">' + esc(T('الصف')) + '</th><th>' + esc(T('رقم القطعة')) + '</th><th>' + esc(T('اسم الصنف')) + '</th>' + (withQty ? '<th class="num">' + esc(T('الكمية')) + '</th>' : '') + '</tr></thead><tbody>' +
    list.map(r => '<tr><td class="num">' + r.row + '</td><td class="pn ltr">' + esc(r.part_no) + '</td><td>' + esc(r.name) + '</td>' + (withQty ? '<td class="num">' + qty(r.qty) + '</td>' : '') + '</tr>').join('') + '</tbody></table></div>';
  const more = (k, list) => (N[k] || 0) > list.length ? '<p class="hint">' + T('تُعرض أول {0} من {1} صفاً.', list.length, N[k]) + '</p>' : '';
  const sec = (k, title, cls, intro, withQty) => (N[k] ? '<details class="imp-w ' + cls + '"' + (k === 'unpriced' ? ' open' : '') + '><summary><b>' + esc(title) + ': ' + numf(N[k]) + '</b></summary>' + (intro ? '<p>' + intro + '</p>' : '') + rowsTbl(W[k] || [], withQty) + more(k, W[k] || []) + '</details>' : '');
  const zc = N.unpriced || 0;
  res.innerHTML = '<h4>' + esc(T('معاينة الملف: {0}', fname)) + '</h4>' +
    '<div class="kpis">' + kpi(T('أصناف جديدة'), numf(p.created)) + kpi(T('أصناف ستُحدَّث'), numf(p.updated)) + kpi(T('أرصدة افتتاحية'), numf(p.opening_lines), T('صنف')) +
    kpi(T('أخطاء'), numf(p.errors.length), '', p.errors.length ? 'bad' : 'ok') + '</div>' +
    (zc ? '<div class="alert bad imp-zc" role="alert"><b>' + esc(T('تحذير: {0} صنف بكمية افتتاحية وتكلفتها صفر', zc)) + '</b><br>' +
      esc(T('هذه الكميات تدخل المستودع بلا كلفة، فيُصرف أولها على الآليات بكلفة صفر (FIFO). ولا توجد طريقة لتصحيح تكلفة الرصيد الافتتاحي بعد الترحيل. صحّح التكلفة في الملف ثم أعد المعاينة.')) + '</div>' : '') +
    sec('unpriced', T('كمية بتكلفة صفر'), 'bad', '', true) +
    sec('no_loc', T('بلا موقع تخزين'), 'warn', esc(T('يمكن إضافة الموقع لاحقاً من بطاقة الصنف.')), false) +
    sec('no_min', T('بلا حد طلب'), 'warn', esc(T('لن يظهر تنبيه نقص لهذه الأصناف حتى يُحدَّد حد الطلب.')), false) +
    (p.errors.length ? '<div class="alert bad">' + p.errors.map(esc).join('<br>') + '</div>' : '') +
    (zc ? '<label class="check"><input type="checkbox" id="imp-ack"> ' + esc(T('فهمت أن التكلفة الصفرية لا تُصحَّح بعد الترحيل، وأريد المتابعة')) + '</label>' : '') +
    '<div class="imp-act">' + btn(p.created || p.updated ? T('موافق: ترحيل الاستيراد') : T('لا يوجد ما يُستورد'), 'check', 'id="imp-ok"' + (zc || !(p.created || p.updated) ? ' disabled' : ''), 'primary') + '</div>';
  const ok = $('#imp-ok', res), ack = $('#imp-ack', res);
  if (ack) ack.onchange = () => { ok.disabled = !ack.checked || !(p.created || p.updated); };
  ok.onclick = () => { if (!ok.disabled) onConfirm(); };
}

/* ================================================ جاهزية البيانات (قراءة فقط) */
const rdSecs = () => ({
  unpriced: [T('أصناف برصيد وتكلفتها صفر'), T('تُصرف على الآليات بكلفة صفر، فتنقص تكاليف الآليات.'), 'bad'],
  no_min: [T('أصناف بلا حد طلب'), T('لا يظهر لها تنبيه نقص في «مهامي» ولا على الهاتف.'), 'warn'],
  no_plan: [T('آليات بلا خطة صيانة'), T('لا تظهر في لوحة الصيانة الوقائية ولا في «مهام اليوم»، ولا ينبّه النظام على عدادها.'), 'warn'],
  no_model_rate: [T('آليات بلا موديل أو بلا معدل تشغيل'), T('يتخطاها توقع احتياج الزيوت. معدل التشغيل يُحسب من قراءتي عداد على الأقل خلال آخر 60 يوماً.'), 'warn'],
  no_loc: [T('أصناف بلا موقع تخزين'), T('تظهر فقط ضمن مجموعة «بدون موقع» في شاشة الأصناف.'), 'info'],
});
route('/readiness', async q => {
  const showIgn = q.ignored === '1', RD_SECS = rdSecs();
  const d = await GET('/api/readiness' + qs({ ignored: showIgn ? 1 : 0 }));
  const href = (s, r) => (s.kind === 'item' ? '#/items/' : '#/machines/') + r.id;
  const cols = s => s.kind === 'item'
    ? [{ label: T('رقم القطعة'), cls: 'pn', html: r => '<a class="ltr" href="' + href(s, r) + '">' + esc(r.part_no) + '</a>' }, { label: T('اسم الصنف'), get: r => itemName(r) },
      { label: T('الرصيد'), type: 'qty', get: r => r.qty }, { label: T('الموقع'), get: r => r.location || '—' }]
    : [{ label: T('الآلية'), cls: 'pn', html: r => '<a class="ltr" href="' + href(s, r) + '">' + esc(r.code) + '</a>' }, { label: T('النوع'), get: r => TD(r.type || '') }, { label: T('الموديل'), get: r => r.model || '—' }].concat(
      s.key === 'no_model_rate' ? [{ label: T('الناقص'), get: r => [r.no_model ? T('الموديل') : '', r.no_rate ? T('معدل التشغيل') : ''].filter(Boolean).join(uxSep()) }] : []);
  const act = s => ({ label: '', html: r => '<button type="button" class="btn sm' + (r.ignored ? '' : ' ghost') + '" data-rd-ign="' + (r.ignored ? 0 : 1) + '" data-rd-chk="' + s.key + '" data-rd-id="' + r.id + '">' + esc(r.ignored ? T('إلغاء التجاهل') : T('تجاهل')) + '</button>' });
  let h = pageHead(T('جاهزية البيانات'), T('ثغرات في البيانات تُضعف التكلفة والتنبيهات والتخطيط. الصفحة للقراءة فقط: افتح السطر لتصحيحه من بطاقة الصنف أو الآلية.'),
    btn(showIgn ? T('إخفاء المتجاهلة') : T('إظهار المتجاهلة'), 'eye', 'data-go="#/readiness' + (showIgn ? '' : '?ignored=1') + '"'));
  h += '<div class="kpis">' + d.sections.map(s => kpi(RD_SECS[s.key][0], numf(s.count), s.ignored_count ? T('متجاهل: {0}', numf(s.ignored_count)) : '', s.count ? RD_SECS[s.key][2] : 'ok')).join('') + '</div>';
  if (!d.total && !showIgn) h += '<div class="alert ok">' + esc(T('لا توجد ثغرات غير متجاهلة. البيانات جاهزة.')) + '</div>';
  d.sections.forEach(s => {
    if (!s.rows.length) return;
    h += '<div id="rd-' + s.key + '">' + card(RD_SECS[s.key][0] + ': ' + numf(s.count), '<p class="hint" style="margin:8px 12px">' + esc(RD_SECS[s.key][1]) + '</p>' + tableHTML(cols(s).concat([act(s)]), s.rows, { rowClass: r => r.ignored ? 'muted' : '' }) +
      (s.truncated ? '<p class="hint" style="margin:8px 12px">' + esc(T('تُعرض أول 1000 سطر فقط.')) + '</p>' : ''), '', true) + '</div>';
  });
  main().innerHTML = h;
  $$('#main [data-rd-ign]').forEach(b => b.onclick = async () => {
    b.disabled = true;
    try { await POST('/api/readiness/ignore', { check: b.dataset.rdChk, id: +b.dataset.rdId, ignored: +b.dataset.rdIgn }); toast(b.dataset.rdIgn === '1' ? T('تم التجاهل') : T('أُلغي التجاهل')); if (typeof uxTasksLoad === 'function') uxTasksLoad(); navigate(); }
    catch (e) { b.disabled = false; toastErr(e); }
  });
}, ['items_manage', 'machines_manage']);

route('/items/:id', async (q, id) => {
  const d = await GET('/api/items/' + id); const it = d.item; const C = COSTS();
  let h = pageHead(it.part_no + ' — ' + itemName(it), esc(catName(it)) + (it.brand ? ' · ' + esc(it.brand) : '') + (it.location ? ' · ' + T('الموقع') + ': <b class="ltr">' + esc(it.location) + '</b> (' + esc(locLabel(it.location)) + ')' : '') + (it.active ? '' : ' · ' + badge(T('موقوف'), 'bad')),
    btn(T('بطاقة الحركة'), 'card', 'data-go="#/card?item=' + it.id + '"', 'primary') +
    (can('issue_create') ? btn(T('صرف'), 'out', 'data-go="#/vouchers/new/OUT?item=' + it.id + '"') : '') +
    (can('pr_create') ? btn(T('طلب شراء'), 'cart', 'data-go="#/prs/new?item=' + it.id + '"') : '') +
    (can('items_manage') ? btn(T('تعديل'), 'edit', 'id="it-edit"') + btn(T('إيقاف / حذف'), 'x', 'id="it-del"', 'danger') : ''));
  const low = it.min_qty > 0 && it.qty <= it.min_qty, tt = d.totals || {}, li = d.last_in, lo = d.last_out, U = ' <small>' + esc(TD(it.unit)) + '</small>';
  h += '<div class="kpis">' + kpi(T('الرصيد الحالي'), qty(it.qty) + U, (low ? T('تحت حد الطلب') + ' · ' : '') + T('حد الطلب') + ' ' + qty(it.min_qty) + (d.on_order ? ' · ' + T('تحت الطلب') + ' ' + qty(d.on_order) : ''), low ? 'bad' : 'ok') +
    (d.equivalents.length ? kpi(T('رصيد المجموعة مع البدائل'), qty(d.group_qty) + U, T('{0} رقم بديل', d.equivalents.length), 'brand') : '') +
    kpi(T('إجمالي الوارد'), qty(tt.in_qty || 0) + U, (C ? money(tt.in_value || 0) + ' · ' : '') + (tt.first_date ? T('أول حركة {0}', tt.first_date) : T('لا توجد حركات'))) +
    kpi(T('إجمالي المصروف'), qty(tt.out_qty || 0) + U, T('{0} مرة صرف', numf(tt.out_count || 0)) + (C ? ' · ' + money(tt.out_value || 0) : '') + (tt.ret_qty ? ' · ' + T('أُرجع {0}', qty(tt.ret_qty)) : '')) +
    kpi(T('آخر إدخال'), li ? '<span class="d">' + esc(li.date) + '</span>' : '—', li ? qty(li.qty) + ' ' + esc(TD(it.unit)) + (li.supplier ? ' · ' + esc(li.supplier) : '') + ' · ' + esc(li.no) : T('لم تُدخل بعد'), '', li ? '#/vouchers/' + li.id : null) +
    kpi(T('آخر صرف'), lo ? '<span class="d">' + esc(lo.date) + '</span>' : '—', lo ? qty(lo.qty) + ' ' + esc(TD(it.unit)) + (lo.machine ? ' · ' + esc(lo.machine) : '') + ' · ' + esc(lo.no) : T('لم تُصرف بعد'), '', lo ? '#/vouchers/' + lo.id : null) +
    (C ? kpi(T('متوسط سعر الرصيد'), money(it.avg_cost), T('آخر سعر شراء') + ': ' + money(it.last_cost) + ' · ' + T('القيمة') + ': ' + money(it.value)) : '') + '</div>';
  if ((d.reservations || []).length) h += '<div class="alert warn">⚠️ ' + T('من رصيد هذه المادة محجوز لطلبات شراء لم تُورَّد بعد:') + ' ' + d.reservations.map(r => '<a href="#/prs/' + r.pr_id + '"><b>' + qty(r.remaining) + '</b> — ' + esc(r.no) + (r.machine ? ' (' + esc(r.machine) + ')' : '') + '</a>').join('، ') + '</div>';
  {
    const alts = (it.alt_part_nos || '').split(/[,،;\n]+/).map(x => x.trim()).filter(Boolean), fu = d.fleet_use || [];
    const chip = x => '<span class="chip ltr" style="cursor:default">' + esc(x) + '</span>';
    h += card(T('الأرقام البديلة و Where Used'),
      '<div class="form-grid g2f"><div><div class="muted small" style="margin-bottom:6px">' + T('الأرقام البديلة') + '</div><div class="chips">' + (alts.length ? alts.map(chip).join('') : '<span class="muted">—</span>') + '</div></div>' +
      '<div><div class="muted small" style="margin-bottom:6px">' + T('تُستخدم في أسطولنا (حسب Prefix الشاصي أو المحرك)') + '</div>' +
      (fu.length ? fu.map(m => '<a class="chip on" href="#/machines/' + m.id + '"><b class="ltr">' + esc(m.code) + '</b>&nbsp;<span class="small">' + esc(m.prefix) + ' · ' + (m.by === 'engine' ? T('محرك') : T('شاصي')) + '</span></a>').join(' ')
        : '<span class="muted">' + (it.where_used ? T('لا توجد آلية في الأسطول تطابق هذه الـ Prefix') : T('لم يُدخل Where Used بعد')) + '</span>') + '</div></div>' +
      (it.where_used ? '<div class="pre ltr small" style="margin-top:10px;max-height:160px;overflow:auto">' + esc(it.where_used) + '</div>' : ''),
      (can('items_manage') ? btn(T('تعديل'), 'edit', 'id="it-wu-ed"', 'sm') : '') + ' <a class="btn sm" href="https://sis2.cat.com/" target="_blank" rel="noopener" id="it-sis">' + T('افتح SIS') + '</a>');
  }
  if (d.equivalents.length) h += card(T('البدائل المتوفرة لنفس المادة'), '<div id="it-eq"></div>', '', true);
  h += card(T('سجل الحركات الكامل: متى أُدخلت ومتى صُرفت ولمن'), '<div class="filters" style="padding:10px 14px 0;align-items:center"><div class="fld grow"><input type="search" id="it-lq" placeholder="' + T('ابحث في الحركات: رقم السند، الآلية، المورد، المستلم، التاريخ') + '"></div><div class="chips" id="it-lt">' +
    [['', 'الكل'], ['IN', 'إدخال'], ['OUT', 'صرف'], ['RET', 'إرجاع'], ['EXT', 'صرف لجهة خارجية'], ['ADJ', 'تسوية']].map((x, i) => '<button class="chip' + (i ? '' : ' on') + '" data-t="' + x[0] + '">' + T(x[1]) + '</button>').join('') + '</div></div><div id="it-led" class="scroll-box"></div>',
    btn('Excel', 'dl', 'id="it-lx"', 'sm') + btn(T('طباعة'), 'print', 'id="it-lp"', 'sm') + btn(T('بطاقة الحركة بالفترة'), 'card', 'data-go="#/card?item=' + it.id + '"', 'sm'), true);
  if (C && (d.lots || []).length) h += card(T('الرصيد حسب الفاتورة (يُصرف من الأقدم أولاً بسعره الإفرادي)'), '<div id="it-lots"></div>', '', true);
  h += '<div class="grid g2">' + card(T('الاستهلاك حسب الآلية'), '<div id="it-use"></div>', '', true) + (C ? card(T('آخر أسعار الشراء'), '<div id="it-pur"></div>', '', true) : '') + '</div>';
  h += card(T('بيانات الصنف'), infoGrid([[T('الاسم بالإنجليزي'), it.name_en], [T('الرقم الأصلي'), it.oem_ref], [T('الموديلات المتوافقة'), it.models], [T('ملاحظات'), it.notes], [T('تاريخ الإضافة'), it.created_at]]));
  main().innerHTML = h;
  if ($('#it-sis')) $('#it-sis').addEventListener('click', () => { try { navigator.clipboard.writeText(it.part_no); toast(T('نُسخ رقم القطعة {0} — الصقه في بحث SIS', it.part_no)); } catch (e) { } });
  if ($('#it-wu-ed')) $('#it-wu-ed').onclick = async () => {
    const r = await formModal({ title: T('الأرقام البديلة و Where Used') + ' — ' + it.part_no, size: 'wide', fields: [
      { key: 'alt_part_nos', label: T('الأرقام البديلة (Replacement / القديمة)'), ltr: true, span: 'all', def: it.alt_part_nos || '' },
      { key: 'where_used', label: T('Where Used — الموديلات و Prefix'), type: 'textarea', span: 'all', ltr: true, def: it.where_used || '', ph: '992G (AXG1-UP), 777D (AGC1-UP)' }],
      onSubmit: v => PUT('/api/items/' + it.id + '/xref', v) });
    if (r) { toast(T('تم الحفظ')); navigate(); }
  };
  if (d.equivalents.length) renderTable($('#it-eq'), [{ key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'brand', label: T('الماركة') }, { key: 'name', label: T('الصنف') }, { key: 'qty', label: T('الرصيد'), type: 'qty' }, { key: 'location', label: T('الموقع') }, { key: 'avg_cost', label: T('متوسط التكلفة'), type: 'money' }], d.equivalents, { onRow: r => go('#/items/' + r.id) });
  let ltype = '', lrows = d.ledger;
  const lnorm = x => String(x || '').toLowerCase();
  const drawLed = () => {
    const t = lnorm($('#it-lq').value.trim());
    lrows = d.ledger.filter(r => (!ltype || r.voucher_type === ltype) && (!t || [r.voucher_no, r.machine_code, r.supplier, r.receiver_name, r.user_name, r.v_date, r.note].some(v => lnorm(v).includes(t))));
    const foot = { _label: T('المجموع ({0} حركة)', lrows.length), qty_in: lrows.reduce((a, r) => a + (r.qty_in || 0), 0), qty_out: lrows.reduce((a, r) => a + (r.qty_out || 0), 0) };
    renderTable($('#it-led'), ledgerCols(), lrows, { onRow: r => r.voucher_id && go('#/vouchers/' + r.voucher_id), footer: foot, empty: T('لا توجد حركات مطابقة') });
    return foot;
  };
  $('#it-lq').oninput = debounce(drawLed, 150);
  $$('#it-lt .chip').forEach(c => c.onclick = () => { ltype = c.dataset.t; $$('#it-lt .chip').forEach(x => x.classList.toggle('on', x === c)); drawLed(); });
  drawLed();
  const ltitle = T('سجل حركات المادة') + ' ' + it.part_no + ' — ' + itemName(it);
  $('#it-lx').onclick = () => exportRows(ltitle, todayStr(), ledgerCols(), lrows, drawLed());
  $('#it-lp').onclick = () => printDoc(ltitle, todayStr(), pTable(ledgerCols(), lrows, drawLed()));
  renderTable($('#it-use'), [{ key: 'code', label: T('الآلية'), cls: 'pn' }, { label: T('النوع'), get: r => TD(r.type) + ' ' + (r.model || '') }, { key: 'qty', label: T('الكمية'), type: 'qty' }, { key: 'total', label: T('التكلفة'), type: 'money' }, { key: 'last_date', label: T('آخر صرف') }], d.usage, { onRow: r => go('#/machines/' + r.id) });
  if ($('#it-lots')) renderTable($('#it-lots'), [{ label: '#', get: r => r._n }, { key: 'date', label: T('التاريخ') }, { label: T('المصدر'), get: r => r.invoice_no ? T('فاتورة {0}', r.invoice_no) : r.vtype === 'OPEN' ? T('رصيد افتتاحي') : (r.voucher_no || '') },
    { key: 'supplier', label: T('المورد') }, { key: 'voucher_no', label: T('السند'), cls: 'pn' }, { key: 'qty', label: T('الكمية الواردة'), type: 'qty' }, { key: 'left_qty', label: T('المتبقي منها'), type: 'qty' },
    { key: 'unit_cost', label: T('السعر الإفرادي'), type: 'money' }, { label: T('القيمة'), type: 'money', get: r => r.left_qty * r.unit_cost }], d.lots.map((r, i) => Object.assign({ _n: i + 1 }, r)), { onRow: r => r.voucher_id && go('#/vouchers/' + r.voucher_id) });
  if ($('#it-pur')) renderTable($('#it-pur'), [{ key: 'date', label: T('التاريخ') }, { key: 'no', label: T('السند'), cls: 'pn' }, { key: 'supplier', label: T('المورد') }, { key: 'qty', label: T('الكمية'), type: 'qty' }, { key: 'unit_cost', label: T('سعر الوحدة'), type: 'money' }], d.purchases, { onRow: r => go('#/vouchers/' + r.voucher_id) });
  if ($('#it-edit')) $('#it-edit').onclick = () => itemForm(it);
  if ($('#it-del')) $('#it-del').onclick = async () => { if (!await confirmBox(T('إيقاف الصنف أو حذفه إن لم تكن عليه حركات؟'), { danger: true })) return; try { const r = await DEL('/api/items/' + it.id); toast(r.deleted ? T('تم الحذف') : T('تم إيقاف الصنف')); go('#/items'); } catch (e) { toastErr(e); } };
}, ['items_view']);
function ledgerCols() {
  return [{ label: T('التاريخ'), get: r => r.v_date || (r.ts || '').slice(0, 10) }, { label: T('الوقت'), get: r => r.v_time || (r.ts || '').slice(11, 16) },
    { key: 'voucher_no', label: T('السند'), cls: 'pn' }, { label: T('الحركة'), html: r => (r.note || '').indexOf('إلغاء') === 0 ? badge(T('إلغاء'), 'bad') + ' ' + vtl(r.voucher_type) : vtb(r.voucher_type), xget: r => vtl(r.voucher_type) },
    { key: 'qty_in', label: T('وارد'), type: 'qty' }, { key: 'qty_out', label: T('صادر'), type: 'qty' }, { key: 'balance', label: T('الرصيد'), type: 'qty' },
    { key: 'unit_cost', label: T('التكلفة'), type: 'money' }, { label: T('الآلية / المورد'), get: r => r.machine_code || r.supplier || '' }, { key: 'receiver_name', label: T('المستلم') }, { key: 'user_name', label: T('بواسطة') }];
}

/* ================================================ بطاقة حركة مادة */
route('/card', async (q) => {
  main().innerHTML = pageHead(T('بطاقة حركة مادة'), T('كل حركات المادة حسب رقمها: رصيد أول المدة، الوارد، الصادر، الرصيد بعد كل حركة'), '') +
    '<div class="filters card" style="padding:10px 14px"><div class="fld grow"><label>' + T('رقم القطعة أو اسم المادة') + '</label><div id="c-item"></div></div>' + periodFields(q) +
    '<div class="fld"><label>&nbsp;</label>' + btn(T('عرض'), 'search', 'id="c-go"', 'primary') + '</div></div><div id="c-out"></div>';
  let picked = null;
  const pf = pickerField($('#c-item'), 'items', { ph: T('اكتب رقم القطعة أو الاسم…'), show: it => '<b>' + esc(it.part_no) + '</b> — ' + esc(itemName(it)), onChange: it => { picked = it; if (it) show(); },
    onEnter: async (code, set) => { const r = await GET('/api/items/lookup' + qs({ code })); if (r.item) { set(r.item); return true; } return false; } });
  bindPeriod(() => picked && show());
  $('#c-go').onclick = () => show();
  const show = async () => {
    picked = pf.get(); if (!picked) { toast(T('اختر المادة أولاً'), 'err'); return; }
    const pv = periodVal(); $('#c-out').innerHTML = loading();
    try {
      const d = await GET('/api/items/' + picked.id + '/card' + qs(pv)); const it = d.item; const C = COSTS();
      const cols = [{ key: 'date', label: T('التاريخ') }, { key: 'time', label: T('الوقت') }, { label: T('رقم السند'), html: r => r.voucher_id ? '<a class="pn" href="#/vouchers/' + r.voucher_id + '">' + esc(r.no || '') + '</a>' : '', xget: r => r.no },
        { label: T('نوع الحركة'), get: r => r.kind ? T(r.kind) : '' }, { label: T('الآلية / المورد / الجهة'), get: r => r.party }, { key: 'receiver_name', label: T('المستلم') },
        { key: 'user_name', label: T('نفّذها') }, { key: 'qty_in', label: T('وارد'), type: 'qty' }, { key: 'qty_out', label: T('صادر'), type: 'qty' }, { key: 'balance', label: T('الرصيد'), type: 'qty' },
        { key: 'unit_cost', label: T('سعر الوحدة'), type: 'money' }, { key: 'move_value', label: T('قيمة الحركة'), type: 'money' }];
      const open = { date: '', time: '', kind: 'رصيد أول المدة', balance: d.opening };
      const head = '<div class="kpis">' + kpi(T('رصيد أول المدة'), qty(d.opening)) + kpi(T('مجموع الوارد'), qty(d.total_in), '', 'ok') + kpi(T('مجموع الصادر'), qty(d.total_out), '', 'warn') + kpi(T('رصيد آخر المدة'), qty(d.closing) + ' <small>' + esc(TD(it.unit)) + '</small>', '', 'brand') + (C ? kpi(T('القيمة الحالية'), money(it.value)) : '') + '</div>';
      $('#c-out').innerHTML = card(it.part_no + ' — ' + itemName(it), infoGrid([[T('الفئة'), catName(it)], [T('الماركة'), it.brand], [T('الموقع'), it.location], [T('الرقم الأصلي'), it.oem_ref], [T('الفترة'), periodLabel(d.from, d.to)], [T('عدد الحركات'), d.count]]),
        btn(T('طباعة'), 'print', 'id="c-print"', 'sm') + (can('export') ? btn('Excel', 'dl', 'id="c-x"', 'sm') : '')) + head + card(T('الحركات'), '<div id="c-tbl"></div>', '', true);
      const rows = [open].concat(d.rows);
      renderTable($('#c-tbl'), cols, rows, { footer: { _label: T('المجموع'), qty_in: d.total_in, qty_out: d.total_out, balance: d.closing }, rowClass: r => r.status === 'cancelled' ? 'cancelled' : '' });
      const sub = it.part_no + ' — ' + itemName(it) + ' — ' + periodLabel(d.from, d.to);
      $('#c-print').onclick = () => printDoc(T('بطاقة حركة مادة'), it.part_no, pInfo([[T('رقم القطعة'), it.part_no], [T('الصنف'), itemName(it)], [T('الوحدة'), TD(it.unit)], [T('الموقع'), it.location], [T('الماركة'), it.brand], [T('الفترة'), periodLabel(d.from, d.to)], [T('رصيد أول المدة'), qty(d.opening)], [T('رصيد آخر المدة'), qty(d.closing)]]) +
        pTable(cols.map(c => Object.assign({}, c, { html: null })), rows, { _label: T('المجموع'), qty_in: d.total_in, qty_out: d.total_out, balance: d.closing }) + sigs([T('أمين المستودع'), T('المدقق'), T('المدير')]));
      if ($('#c-x')) $('#c-x').onclick = () => exportRows(T('بطاقة حركة مادة') + ' ' + it.part_no, sub, cols, rows, { qty_in: d.total_in, qty_out: d.total_out, balance: d.closing, _label: T('المجموع') });
    } catch (e) { $('#c-out').innerHTML = '<div class="alert bad">' + esc(e.message) + '</div>'; }
  };
  if (q.item) { try { const d = await GET('/api/items/' + q.item); pf.set(d.item); picked = d.item; show(); } catch (e) { } }
}, ['items_view']);

/* ================================================ الآليات */
route('/machines', async (q) => {
  const fleet = q.fleet || 'heavy';
  main().innerHTML = pageHead(T('الآليات والسيارات'), T('الآليات الثقيلة والمساندة والسيارات ومراكز الكلفة'),
    (can('machines_manage') ? btn(T('إضافة آلية / سيارة'), 'plus', 'id="m-add"', 'primary') + btn(T('استيراد من Excel'), 'up', 'id="m-imp"') : '') + (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="m-x"') : '')) +
    '<div class="tabs" id="m-tabs">' + Object.keys(FLEET).map(k => '<button data-f="' + k + '" class="' + (k === fleet ? 'on' : '') + '">' + T(FLEET[k]) + '</button>').join('') + '</div>' +
    '<div class="filters"><div class="fld grow"><input type="search" id="m-q" placeholder="' + T('بحث بالرقم أو اللوحة أو النوع أو الموديل') + '"></div></div><div class="card"><div class="bd flush" id="m-tbl"></div></div>';
  const cols = [{ key: 'code', label: T('رقم الآلية'), cls: 'pn' }, { label: T('النوع'), get: r => TD(r.type) }, { key: 'make', label: T('الصانع') }, { key: 'model', label: T('الموديل') },
    { key: 'plate_no', label: T('رقم اللوحة'), cls: 'pn' }, { label: T('الخام / الموقع'), get: r => TD(r.site) }, { label: T('الحالة'), html: r => badge(TD(r.status), r.status === 'عاملة' ? 'ok' : 'warn'), xget: r => r.status },
    { label: T('العداد'), get: r => r.hour_meter, type: 'num' }, { label: T('الوحدة'), get: r => meterLbl(r.meter_unit) },
    { key: 'cost_month', label: T('تكلفة الشهر'), type: 'money' }, { key: 'cost_year', label: T('تكلفة السنة'), type: 'money' }];
  let cur = fleet, rows = [];
  const load = async () => { rows = await GET('/api/machines' + qs({ fleet: cur, q: $('#m-q').value.trim() })); renderTable($('#m-tbl'), cols, rows, { onRow: r => go('#/machines/' + r.id) }); };
  $$('#m-tabs button').forEach(b => b.onclick = () => { cur = b.dataset.f; $$('#m-tabs button').forEach(x => x.classList.toggle('on', x === b)); load(); });
  $('#m-q').oninput = debounce(load, 300);
  if ($('#m-add')) $('#m-add').onclick = () => machineForm(null, cur);
  if (consumeAdd(q) && can('machines_manage')) machineForm(null, cur);
  if ($('#m-imp')) $('#m-imp').onclick = () => importDialog('machines');
  if ($('#m-x')) $('#m-x').onclick = () => exportRows(T('الآليات والسيارات') + ' — ' + T(FLEET[cur]), todayStr(), cols, rows);
  await load();
}, ['machines_view']);

async function machineForm(m, fleet) {
  const meta = App.meta; const edit = !!m;
  const fields = [
    { key: 'fleet', label: T('المجموعة'), type: 'select', def: fleet || 'heavy', options: Object.keys(FLEET).map(k => ({ v: k, l: T(FLEET[k]) })) },
    { key: 'code', label: T('رقم الآلية'), required: true, ltr: true },
    { key: 'type', label: T('النوع'), list: ['شاحنة قلاب', 'لودر عجلات', 'بلدوزر', 'جريدر', 'حفار', 'رافعة', 'صهريج مياه', 'شاحنة نقل', 'بك أب', 'باص نقل عمال', 'سيارة صغيرة', 'مولد كهرباء', 'كمبروسر', 'مركز كلفة'].concat(meta.machine_types || []) },
    { key: 'make', label: T('الشركة الصانعة'), list: ['Caterpillar', 'Komatsu', 'Volvo', 'Mercedes-Benz', 'MAN', 'Toyota', 'Nissan', 'Mitsubishi', 'Isuzu', 'Hyundai'].concat(meta.makes || []) },
    { key: 'model', label: T('الموديل'), ltr: true },
    { key: 'plate_no', label: T('رقم اللوحة'), ltr: true },
    { key: 'serial_no', label: T('الرقم التسلسلي للشاصي (S/N)'), ltr: true, ph: 'AXG01577' },
    { key: 'engine_serial', label: T('الرقم التسلسلي للمحرك'), ltr: true },
    { key: 'year', label: T('سنة الصنع'), type: 'number' },
    { key: 'site', label: T('الخام / موقع العمل'), list: meta.sites || [], hint: T('تُحمّل تكاليف الآلية على هذا الخام افتراضياً، ويمكن تغييره في كل سند') },
    { key: 'meter_unit', label: T('نوع العداد'), type: 'select', def: (fleet === 'support' ? 'km' : 'hours'), options: [{ v: 'hours', l: T('ساعات تشغيل') }, { v: 'km', l: T('كيلومتر') }] },
    { key: 'hour_meter', label: T('قراءة العداد الحالية'), type: 'number', def: 0 },
    { key: 'status', label: T('الحالة'), def: 'عاملة', list: ['عاملة', 'متوقفة للصيانة', 'معطلة', 'خارج الخدمة'] },
    { key: 'notes', label: T('ملاحظات'), type: 'textarea', span: 'all' }];
  if (edit) fields.push({ key: 'active', label: T('آلية فعالة'), type: 'checkbox', def: 1 });
  const r = await formModal({ title: edit ? T('تعديل آلية') : T('إضافة آلية / سيارة'), size: 'wide', fields, values: m || {}, onSubmit: d => edit ? PUT('/api/machines/' + m.id, d) : POST('/api/machines', d) });
  if (r) { toast(T('تم الحفظ')); App.meta = await GET('/api/meta'); go('#/machines/' + r.id); }
}

route('/machines/:id', async (q, id) => {
  const d = await GET('/api/machines/' + id); const m = d.machine; const C = COSTS();
  let h = pageHead(m.code + ' — ' + TD(m.type) + ' ' + (m.model || ''), [m.make, m.plate_no ? T('لوحة') + ' ' + m.plate_no : '', m.serial_no ? 'S/N ' + m.serial_no + (m.chassis_prefix ? ' (' + m.chassis_prefix + ')' : '') : '', m.engine_serial ? T('محرك') + ' ' + m.engine_serial + (m.engine_prefix ? ' (' + m.engine_prefix + ')' : '') : '', m.site].filter(Boolean).map(esc).join(' · ') + ' ' + badge(TD(m.status), m.status === 'عاملة' ? 'ok' : 'warn'),
    (can('reports') ? btn(T('تقرير المصاريف'), 'chart', 'data-go="#/reports/machine-cost?machine=' + m.id + '"', 'primary') : '') +
    (can('issue_create') ? btn(T('صرف مواد'), 'out', 'data-go="#/vouchers/new/OUT?machine=' + m.id + '"') : '') +
    (can('return_create') ? btn(T('إرجاع'), 'ret', 'data-go="#/vouchers/new/RET?machine=' + m.id + '"') : '') +
    (can('units_manage') ? btn(T('إنجاز عمل'), 'wrench', 'data-go="#/wc/new"') : '') +
    (can('machines_manage') ? btn(T('تعديل'), 'edit', 'id="m-edit"') : ''));
  h += '<div class="kpis">' + kpi(T('العداد الحالي'), numf(m.hour_meter) + ' <small>' + meterLbl(m.meter_unit) + '</small>') +
    (C ? kpi(T('تكلفة هذا الشهر'), money(d.cost_month)) + kpi(T('تكلفة هذه السنة'), money(d.cost_year)) + kpi(T('الإجمالي منذ البداية'), money(d.cost_all)) + kpi(T('خدمات خارجية هذه السنة'), money(d.services_year)) : '') + '</div>';
  if (d.units_mounted && d.units_mounted.length) h += card(T('الإطارات والقطع المركبة حالياً'), '<div class="pos-grid">' + d.units_mounted.map(u => '<a class="pos-card" href="#/units/' + u.id + '"><div class="mini">' + esc(u.kind === 'tire' ? (TD(u.position) || T('إطار')) : T('قطعة')) + '</div><div class="pn ltr">' + esc(u.serial_no || u.no) + '</div><div>' + esc(u.kind === 'tire' ? (u.size + ' · ' + u.brand) : (u.part_no || u.description)) + '</div><div class="mini">' + T('منذ') + ' ' + esc(u.mount_date) + ' @ ' + numf(u.mount_hour_meter) + '</div></a>').join('') + '</div>');
  h += card(T('المواد المصروفة للآلية من المستودع'), '<div class="filters" style="padding:10px 14px 0;align-items:center"><div class="seg" id="m-mt"><button data-v="item" class="on">' + T('حسب الصنف') + '</button><button data-v="lines">' + T('كل الحركات') + '</button></div>' +
    '<div class="fld grow"><input type="search" id="m-mq" placeholder="' + T('ابحث: رقم القطعة، الصنف، الفئة، رقم السند، المستلم') + '"></div></div><div id="m-mat" class="scroll-box"></div>', btn('Excel', 'dl', 'id="m-mx"', 'sm') + btn(T('طباعة'), 'print', 'id="m-mp"', 'sm'), true);
  h += card(T('آخر سندات الصرف والإرجاع'), '<div id="m-rec"></div>', can('reports') ? '<a class="btn sm" href="#/reports/machine-cost?machine=' + m.id + '">' + T('كل المصاريف') + '</a>' : '', true);
  if (d.unit_events && d.unit_events.length) h += card(T('سجل الإطارات والقطع على الآلية'), '<div id="m-ue"></div>', '', true);
  if (m.notes) h += card(T('ملاحظات'), esc(m.notes));
  main().innerHTML = h;
  renderTable($('#m-rec'), [{ key: 'date', label: T('التاريخ') }, { key: 'time', label: T('الوقت') }, { key: 'no', label: T('السند'), cls: 'pn' }, { label: T('النوع'), html: r => vtb(r.type) }, { key: 'lines', label: T('الأصناف'), type: 'num' }, { key: 'receiver_name', label: T('المستلم') }, { key: 'issued_by', label: T('صرف بواسطة') }, { key: 'total', label: T('القيمة'), type: 'money' }], d.recent, { onRow: r => go('#/vouchers/' + r.id) });
  if ($('#m-ue')) renderTable($('#m-ue'), [{ key: 'date', label: T('التاريخ') }, { label: T('الحدث'), get: r => TD(({ register: 'تسجيل', mount: 'تركيب', dismount: 'فك', repair_send: 'إرسال للإصلاح', repair_return: 'عودة من الإصلاح', scrap: 'إتلاف' })[r.type] || r.type) }, { key: 'serial_no', label: 'S/N', cls: 'pn' }, { label: T('القطعة'), get: r => r.kind === 'tire' ? r.size + ' ' + r.brand : (r.part_no || r.description) }, { label: T('الموقع'), get: r => TD(r.position) }, { key: 'hour_meter', label: T('العداد'), type: 'num' }, { key: 'hours', label: T('ساعات العمل'), type: 'num' }, { key: 'reason', label: T('السبب') }], d.unit_events, { onRow: r => go('#/units/' + r.unit_id) });
  const iCols = [{ label: T('رقم القطعة'), html: r => '<a class="pn ltr" href="#/items/' + r.item_id + '">' + esc(r.part_no) + '</a>', xget: r => r.part_no }, { label: T('الصنف'), get: r => itemName(r) }, { label: T('الفئة'), get: r => catName(r) },
    { key: 'qty', label: T('صافي الكمية'), type: 'qty' }, { label: T('الوحدة'), get: r => TD(r.unit) }, { key: 'times', label: T('مرات الصرف'), type: 'num' }, { key: 'last_date', label: T('آخر صرف') }, { key: 'total', label: T('صافي التكلفة'), type: 'money' }];
  const lCols = [{ key: 'date', label: T('التاريخ') }, { key: 'time', label: T('الوقت') }, { label: T('السند'), html: r => '<a class="pn ltr" href="#/vouchers/' + r.voucher_id + '">' + esc(r.no) + '</a>', xget: r => r.no }, { label: T('النوع'), html: r => vtb(r.type), xget: r => vtl(r.type) },
    { label: T('رقم القطعة'), get: r => r.part_no, cls: 'pn' }, { label: T('الصنف'), get: r => itemName(r) }, { key: 'qty', label: T('الكمية'), type: 'qty' }, { label: T('الوحدة'), get: r => TD(r.unit) },
    { key: 'unit_cost', label: T('سعر الوحدة'), type: 'money' }, { key: 'total', label: T('التكلفة'), type: 'money' }, { key: 'receiver_name', label: T('المستلم') }, { key: 'issued_by', label: T('بواسطة') }];
  let mview = 'item', mrows = [];
  const mnorm = x => String(x || '').toLowerCase();
  const drawMat = () => {
    const t = mnorm($('#m-mq').value.trim()), src = mview === 'item' ? (d.by_item || []) : (d.lines || []);
    mrows = src.filter(r => !t || [r.part_no, r.name, r.name_en, r.category, r.no, r.receiver_name, r.issued_by, r.date].some(v => mnorm(v).includes(t)));
    const foot = { _label: T('المجموع ({0})', mrows.length), total: mrows.reduce((a, r) => a + (r.total || 0), 0) };
    renderTable($('#m-mat'), mview === 'item' ? iCols : lCols, mrows, { footer: foot, onRow: r => mview === 'item' ? go('#/items/' + r.item_id) : go('#/vouchers/' + r.voucher_id), empty: T('لم يُصرف شيء لهذه الآلية بعد') });
    return foot;
  };
  $$('#m-mt button').forEach(b => b.onclick = () => { mview = b.dataset.v; $$('#m-mt button').forEach(x => x.classList.toggle('on', x === b)); drawMat(); });
  $('#m-mq').oninput = debounce(drawMat, 150); drawMat();
  const mtitle = T('المواد المصروفة للآلية') + ' ' + m.code;
  $('#m-mx').onclick = () => exportRows(mtitle + ' — ' + (mview === 'item' ? T('حسب الصنف') : T('كل الحركات')), todayStr(), mview === 'item' ? iCols : lCols, mrows, drawMat());
  $('#m-mp').onclick = () => printDoc(mtitle, mview === 'item' ? T('حسب الصنف') : T('كل الحركات'), pTable(mview === 'item' ? iCols : lCols, mrows, drawMat()));
  if ($('#m-edit')) $('#m-edit').onclick = () => machineForm(m);
}, ['machines_view']);


/* ================================================ استيراد البيانات: الجرد، الآليات، والحركات القديمة */
route('/import', async () => {
  const tile = (ic, t, d, act, on) => '<div class="card" style="padding:18px;display:flex;flex-direction:column;gap:8px">' + '<h3 style="margin:0">' + icon(ic, 20) + ' ' + esc(t) + '</h3><p class="muted" style="margin:0;flex:1">' + esc(d) + '</p>' +
    (on ? btn(act, 'up', on, 'primary') : '<span class="badge">' + esc(act) + '</span>') + '</div>';
  main().innerHTML = pageHead(T('استيراد البيانات'), T('ابدأ النظام ببياناتكم الحالية من ملفات Excel، دون إدخالها يدوياً.')) +
    '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px">' +
    (can('items_manage') ? tile('box', T('الأصناف والجرد الافتتاحي'), T('رقم القطعة، الاسم، القسم، الكمية الحالية، والموقع (مثل A-1-1). الكميات تصبح الرصيد الافتتاحي في تاريخ التحوّل.'), T('اختيار ملف الجرد'), 'id="im-items"') : '') +
    (can('machines_manage') ? tile('truck', T('الآليات'), T('رقم الآلية، النوع، الموديل، رقم اللوحة، وعداد الساعات الحالي.'), T('اختيار ملف الآليات'), 'id="im-mach"') : '') +
    tile('doc', T('الحركات القديمة (أرشيف)'), T('إدخالات وإخراجات ما قبل تاريخ التحوّل، بلا فواتير، تظهر في بطاقة كل مادة وسجل كل آلية للاطلاع فقط.'), T('يُفعَّل بعد تجهيزه على عيّنة ملفكم'), '') +
    '</div><p class="hint" style="margin-top:14px">' + T('الترتيب المقترح: الآليات، ثم الأصناف والجرد، ثم الحركات القديمة.') + '</p>';
  if ($('#im-items')) $('#im-items').onclick = () => importDialog('items');
  if ($('#im-mach')) $('#im-mach').onclick = () => importDialog('machines');
}, ['items_manage', 'machines_manage']);
