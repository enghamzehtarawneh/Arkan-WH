/* التقارير */
'use strict';
const REPORT_LIST = [
  ['تكاليف الآليات', [['machine-cost', 'تقرير مصاريف آلية حسب رقمها', 'كل ما صُرف لآلية: التاريخ والوقت ومن صرف ومن استلم، مع العمالة والخدمات وتكلفة الساعة/الكيلومتر', 'truck'],
    ['machines-cost', 'مقارنة تكاليف الآليات', 'ترتيب الآليات حسب التكلفة الكلية وتكلفة ساعة التشغيل', 'chart'],
    ['site-cost', 'التكاليف حسب الخام', 'تكلفة المواد والعمالة والخدمات لكل خام / موقع عمل، مع توزيعها على الآليات والفئات', 'box']]],
  ['المخزون', [['stock', 'الأرصدة وقيمة المخزون', 'رصيد وقيمة كل صنف وإجمالي كل فئة', 'box'], ['low-stock', 'الأصناف تحت حد الطلب', 'النواقص والكمية المقترحة للطلب مع رصيد البدائل', 'cart'],
    ['slow-moving', 'الأصناف الراكدة', 'أصناف لها رصيد ولم تُصرف منذ مدة — قيمة مجمدة', 'clip'], ['consumption', 'استهلاك الأصناف', 'أكثر المواد استهلاكاً خلال فترة', 'drop']]],
  ['الحركات', [['issues', 'تقرير الصرف التفصيلي', 'كل أسطر الصرف والإرجاع مع التجميع حسب الآلية والفئة والمستلم ومن صرف', 'out'], ['receipts', 'تقرير الاستلام والمشتريات', 'المواد المستلمة حسب المورد والفاتورة', 'in'],
    ['daily', 'الحركة اليومية', 'كل سندات يوم محدد', 'doc']]],
  ['المشتريات والفواتير', [['purchase-requests', 'طلبات الشراء', 'الطلبات وحالاتها وقيمتها التقديرية', 'cart'], ['invoices', 'سجل الفواتير', 'فواتير الموردين ومطابقتها مع المواد المستلمة', 'inv']]],
  ['الرقابة', [['audit', 'سجل العمليات', 'من فعل ماذا ومتى', 'shield']]]
];
route('/reports', async () => {
  let h = pageHead(T('التقارير'), T('كل تقرير يُطبع على ترويسة الشركة ويُصدّر إلى Excel'), '');
  if (can('reports') && can('costs_view')) h += '<a class="card" href="#/costs" style="display:flex;gap:14px;align-items:center;padding:16px 18px;color:inherit;text-decoration:none;border-inline-start:5px solid var(--machine)">' + icon('chart', 26) +
    '<div><b style="font-size:16px">' + T('مركز الكلف') + '</b><div class="muted small">' + T('كلف الآليات حسب الآلية أو المورد أو الشهر أو القسم أو الفئة، أو أكثر من تصنيف معاً، مع التنقل من الإجمالي إلى التفاصيل') + '</div></div></a>';
  REPORT_LIST.forEach(([g, list]) => {
    const vis = list.filter(r => r[0] === 'audit' ? can('audit_view') : can('reports'));
    if (!vis.length) return;
    h += '<h3 style="margin:16px 0 8px">' + T(g) + '</h3><div class="grid g3">' + vis.map(r => '<a class="card" href="#/reports/' + r[0] + '" style="display:block;padding:14px 16px;color:inherit;text-decoration:none"><div style="display:flex;gap:10px;align-items:center;font-weight:700">' + icon(r[3], 20) + T(r[1]) + '</div><div class="muted small" style="margin-top:6px">' + T(r[2]) + '</div></a>').join('') + '</div>';
  });
  if (can('items_view')) h += '<h3 style="margin:16px 0 8px">' + T('المادة') + '</h3><div class="grid g3"><a class="card" href="#/card" style="display:block;padding:14px 16px;color:inherit;text-decoration:none"><div style="display:flex;gap:10px;align-items:center;font-weight:700">' + icon('card', 20) + T('بطاقة حركة مادة') + '</div><div class="muted small" style="margin-top:6px">' + T('كل حركات مادة برقمها مع الرصيد الجاري') + '</div></a></div>';
  main().innerHTML = h;
}, ['reports', 'audit_view']);

/* هيكل عام لصفحة تقرير */
async function reportPage(o) {
  main().innerHTML = pageHead(T(o.title), o.sub || '', btn(T('طباعة'), 'print', 'id="r-print"') + (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="r-xls"') : '')) +
    '<div class="filters card" style="padding:10px 14px">' + (o.filters || '') + '<div class="fld"><label>&nbsp;</label>' + btn(T('عرض'), 'search', 'id="r-go"', 'primary') + '</div></div><div id="r-out"></div>';
  if (o.bind) await o.bind();
  let last = null;
  const run = async () => {
    $('#r-out').innerHTML = loading();
    try { last = await o.load(); $('#r-out').innerHTML = o.render(last); if (o.after) o.after(last); }
    catch (e) { $('#r-out').innerHTML = '<div class="alert bad">' + esc(e.message) + '</div>'; last = null; }
  };
  $('#r-go').onclick = run;
  $('#r-print').onclick = () => { if (!last) return toast(T('اعرض التقرير أولاً'), 'err'); printDoc(T(o.title), o.printSub ? o.printSub(last) : '', o.print(last)); };
  if ($('#r-xls')) $('#r-xls').onclick = () => { if (!last) return toast(T('اعرض التقرير أولاً'), 'err'); o.xls(last); };
  if (o.auto !== false) await run();
  return run;
}
const selOpts = (arr, cur, all) => (all ? '<option value="">' + esc(all) + '</option>' : '') + arr.map(x => '<option value="' + esc(x.v) + '"' + (String(cur) === String(x.v) ? ' selected' : '') + '>' + esc(x.l) + '</option>').join('');

/* ------------------------------------------------ تقرير مصاريف آلية */
route('/reports/machine-cost', async (q) => {
  let mach = null;
  const cols = [{ key: 'date', label: T('التاريخ') }, { key: 'time', label: T('الوقت') }, { key: 'no', label: T('رقم السند'), cls: 'pn' }, { label: T('النوع'), get: r => vtl(r.type) }, { key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'item_name', label: T('الصنف') },
    { key: 'qty', label: T('الكمية'), type: 'qty' }, { key: 'unit_cost', label: T('سعر الوحدة'), type: 'money' }, { key: 'total', label: T('الإجمالي'), type: 'money' }, { key: 'issued_by', label: T('صرف بواسطة') }, { key: 'receiver_name', label: T('المستلم') }, { label: T('الخام'), get: r => TD(r.site) }, { key: 'hour_meter', label: T('العداد'), type: 'num' }, { key: 'reason', label: T('السبب') }];
  const wcols = [{ key: 'no', label: T('رقم الإنجاز'), cls: 'pn' }, { key: 'date', label: T('التاريخ') }, { label: T('النوع'), get: r => r.kind === 'workshop' ? T('إحضار ورشة للموقع') : T('إصلاح قطعة أو قطع') }, { key: 'title', label: T('اسم الإنجاز') }, { key: 'vendor', label: T('جهة الإصلاح') }, { key: 'invoice_no', label: T('رقم الفاتورة') }, { label: T('التكلفة'), type: 'money', get: r => r.repair_event_id ? null : r.cost }];
  const ucols = [{ key: 'date', label: T('التاريخ') }, { key: 'unit_no', label: T('السجل'), cls: 'pn' }, { label: T('القطعة'), get: r => r.kind === 'tire' ? T('إطار') + ' ' + (r.serial_no || '') : (r.part_no || r.description) + ' ' + (r.serial_no || '') }, { key: 'hour_meter', label: T('العداد'), type: 'num' }, { key: 'cost', label: T('تكلفة الإصلاح المحمّلة'), type: 'money' }];
  const summary = (d) => {
    const s = d.summary, mu = meterLbl(s.meter_unit), C = COSTS();
    return '<div class="kpis">' + (C ? kpi(T('صافي القطع والمواد'), money(s.net_parts), T('مصروف {0} — مرتجع {1}', money(s.issued), money(s.returned))) + kpi(T('خدمات خارجية (إنجازات عمل)'), money(s.external)) + (s.lube ? kpi(T('زيوت وسوائل'), money(s.lube)) : '') + (s.repaired_units ? kpi(T('قطع مُصلّحة مركّبة'), money(s.repaired_units)) : '') + kpi(T('إجمالي تكلفة الآلية'), money(s.grand_total), '', 'brand') : '') +
      kpi(T('عدد سندات الصرف'), numf(s.vouchers), T('{0} صنف مختلف', s.items)) + kpi(T('التشغيل خلال الفترة'), s.hours ? numf(s.hours) + ' <small>' + mu + '</small>' : '—', s.first_reading ? T('من {0} إلى {1}', numf(s.first_reading), numf(s.last_reading)) : T('أدخل قراءات العداد عند الصرف')) +
      (C ? kpi(s.meter_unit === 'km' ? T('تكلفة الكيلومتر') : T('تكلفة ساعة التشغيل'), s.cost_per_hour != null ? money(s.cost_per_hour) : '—', '', 'warn') : '') + kpi(T('إنجازات العمل'), numf(s.work_completions)) + '</div>';
  };
  const run = await reportPage({
    title: 'تقرير مصاريف آلية حسب رقمها', auto: false,
    filters: '<div class="fld grow"><label>' + T('الآلية (رقمها أو لوحتها)') + '</label><div id="rm-m"></div></div>' + periodFields(Object.assign({}, periodRange('y'), q)),
    bind: async () => {
      const pf = pickerField($('#rm-m'), 'machines', { show: m => '<b>' + esc(m.code) + '</b> — ' + esc(TD(m.type)) + ' ' + esc(m.model || '') + (m.plate_no ? ' · ' + esc(m.plate_no) : ''), onChange: m => { mach = m; if (m) run(); } });
      bindPeriod(() => mach && run());
      if (q.machine) { const m = (await GET('/api/machines' + qs({ limit: 2000, active: '' }))).find(x => String(x.id) === String(q.machine)); if (m) { pf.set(m); mach = m; } }
    },
    load: () => { if (!mach) throw new Error(T('اختر الآلية')); return GET('/api/reports/machine-cost' + qs(Object.assign({ machine_id: mach.id }, periodVal()))); },
    render: d => { const m = d.machine; const C = COSTS();
      return card(m.code + ' — ' + TD(m.type) + ' ' + (m.model || ''), infoGrid([[T('الشركة الصانعة'), m.make], [T('رقم اللوحة'), m.plate_no], [T('الرقم التسلسلي'), m.serial_no], [T('الموقع'), m.site], [T('العداد الحالي'), numf(m.hour_meter) + ' ' + meterLbl(m.meter_unit)], [T('الفترة'), periodLabel(d.from, d.to)]])) + summary(d) +
        (C ? '<div class="grid g2">' + card(T('التكلفة الشهرية'), columnChart(d.by_month.map(x => ({ label: x.month, short: x.month.slice(5) + '/' + x.month.slice(2, 4), value: x.total })), { fmt: v => money(v), label: T('التكلفة الشهرية') })) + card(T('التوزيع حسب الفئة'), barList(d.by_category.map(x => ({ label: TD(x.category), value: x.total })), { fmt: v => money(v) })) + '</div>' : '') +
        (C && (d.by_site || []).length > 1 ? card(T('التوزيع حسب الخام'), barList(d.by_site.map(x => ({ label: TD(x.site), value: x.total })), { fmt: v => money(v) })) : '') +
        card(T('أعلى القطع تكلفة'), '<div id="rm-top"></div>', '', true) + card(T('تفاصيل المصروف (كل سطر بتاريخه ووقته ومن صرف ومن استلم)'), '<div id="rm-l"></div>', '', true) +
        (d.unit_charges.length ? card(T('قطع وإطارات مُصلّحة رُكّبت على الآلية'), '<div id="rm-u"></div>', '', true) : '') + (d.work_completions.length ? card(T('إنجازات العمل خلال الفترة'), '<div id="rm-w"></div>', '', true) : '') + ((d.oils || []).length ? card(T('الزيوت والسوائل خلال الفترة'), '<div id="rm-o"></div>', '', true) : ''); },
    after: d => { renderTable($('#rm-top'), [{ key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'name', label: T('الصنف') }, { key: 'qty', label: T('الكمية'), type: 'qty' }, { key: 'times', label: T('مرات الصرف'), type: 'num' }, { key: 'total', label: T('التكلفة'), type: 'money' }], d.top_items);
      renderTable($('#rm-l'), cols, d.lines, { onRow: r => go('#/vouchers/' + r.voucher_id), footer: COSTS() ? { total: d.summary.net_parts, _label: T('صافي القطع والمواد') } : null });
      if ($('#rm-u')) renderTable($('#rm-u'), ucols, d.unit_charges);
      if ($('#rm-w')) renderTable($('#rm-w'), wcols, d.work_completions, { onRow: r => go('#/wc/' + r.id) });
      if ($('#rm-o')) renderTable($('#rm-o'), [{ label: T('السائل'), get: r => TD(r.fluid) }, { label: T('النوع'), get: r => T(r.kind_label) }, { key: 'liters', label: T('اللترات'), type: 'num' }, { key: 'cost', label: T('الكلفة'), type: 'money' }], d.oils, { onRow: () => go('#/oils/entry?machine=' + d.machine.id) }); },
    printSub: d => d.machine.code + (d.machine.plate_no ? ' — ' + d.machine.plate_no : ''),
    print: d => { const m = d.machine, s = d.summary, C = COSTS();
      return pInfo([[T('الآلية'), m.code + ' — ' + TD(m.type) + ' ' + (m.model || '')], [T('رقم اللوحة'), m.plate_no], [T('الرقم التسلسلي'), m.serial_no], [T('الموقع'), m.site], [T('الفترة'), periodLabel(d.from, d.to)], [T('التشغيل خلال الفترة'), s.hours ? numf(s.hours) + ' ' + meterLbl(s.meter_unit) : '—']]) +
        (C ? '<div class="p-kpis"><div>' + T('صافي القطع والمواد') + '<b>' + money(s.net_parts) + '</b></div><div>' + T('خدمات وقطع مُصلّحة وزيوت') + '<b>' + money(s.external + (s.repaired_units || 0) + (s.lube || 0)) + '</b></div><div>' + T('إجمالي التكلفة') + '<b>' + money(s.grand_total) + '</b></div><div>' + (s.meter_unit === 'km' ? T('تكلفة الكيلومتر') : T('تكلفة ساعة التشغيل')) + '<b>' + (s.cost_per_hour != null ? money(s.cost_per_hour) : '—') + '</b></div></div>' : '') +
        '<div class="p-sec">' + T('تفاصيل المصروف') + '</div>' + pTable(cols, d.lines, C ? { total: s.net_parts } : null) + (d.work_completions.length ? '<div class="p-sec">' + T('إنجازات العمل') + '</div>' + pTable(wcols, d.work_completions) : '') + sigs([T('أمين المستودع'), T('قسم الكلف'), T('مدير المشروع')]); },
    xls: d => exportRows(T('مصاريف الآلية') + ' ' + d.machine.code, periodLabel(d.from, d.to) + (d.machine.plate_no ? ' — ' + T('لوحة') + ' ' + d.machine.plate_no : ''), cols, d.lines, COSTS() ? { total: d.summary.net_parts, _label: T('صافي القطع والمواد') } : null)
  });
  if (mach) run();
}, ['reports']);

/* ------------------------------------------------ مقارنة الآليات */
route('/reports/machines-cost', async (q) => {
  const cols = [{ key: 'code', label: T('الآلية'), cls: 'pn' }, { label: T('النوع'), get: r => TD(r.type) + ' ' + (r.model || '') }, { key: 'plate_no', label: T('اللوحة') }, { key: 'parts', label: T('قطع ومواد'), type: 'money' }, { key: 'external', label: T('خدمات'), type: 'money' }, { key: 'lube', label: T('زيوت'), type: 'money' }, { key: 'repaired_units', label: T('قطع مُصلّحة'), type: 'money' }, { key: 'total', label: T('الإجمالي'), type: 'money' },
    { label: T('الحصة %'), get: r => r.share != null ? numf(r.share, 1) : '' }, { label: T('التشغيل'), get: r => r.hours ? numf(r.hours) + ' ' + meterLbl(r.meter_unit) : '—' }, { key: 'cost_per_hour', label: T('تكلفة الساعة/الكم'), type: 'money' }, { key: 'vouchers', label: T('سندات'), type: 'num' }];
  await reportPage({
    title: 'مقارنة تكاليف الآليات',
    filters: periodFields(Object.assign({}, periodRange('y'), q)) + '<div class="fld"><label>' + T('الخام / موقع العمل') + '</label><select id="rc-s">' + siteOpts(q.site || '').replace('>—<', '>' + esc(T('الكل')) + '<') + '</select></div><div class="fld"><label>' + T('المجموعة') + '</label><select id="rc-f">' + selOpts(Object.keys(FLEET).map(k => ({ v: k, l: T(FLEET[k]) })), 'heavy', T('الكل')) + '</select></div><div class="fld"><label>' + T('النوع') + '</label><select id="rc-t">' + selOpts((App.meta.machine_types || []).map(t => ({ v: t, l: TD(t) })), '', T('الكل')) + '</select></div>',
    bind: () => bindPeriod(), load: () => GET('/api/reports/machines-cost' + qs(Object.assign(periodVal(), { fleet: $('#rc-f').value, type: $('#rc-t').value, site: $('#rc-s').value }))),
    render: d => (COSTS() ? '<div class="kpis">' + kpi(T('إجمالي القطع'), money(d.totals.parts)) + kpi(T('الخدمات'), money(d.totals.external)) + kpi(T('الزيوت'), money(d.totals.lube || 0)) + kpi(T('الإجمالي'), money(d.totals.total), '', 'brand') + '</div>' + card(T('ترتيب الآليات حسب التكلفة'), barList(d.rows.filter(r => r.total > 0).slice(0, 20).map(r => ({ label: r.code, sub: TD(r.type), value: r.total, href: '#/reports/machine-cost?machine=' + r.id })), { fmt: v => money(v) })) : '') + card('', '<div id="rc-tb"></div>', '', true),
    after: d => renderTable($('#rc-tb'), cols, d.rows, { onRow: r => go('#/reports/machine-cost?machine=' + r.id), footer: COSTS() ? Object.assign({ _label: T('الإجمالي') }, d.totals) : null }),
    printSub: d => periodLabel(d.from, d.to) + ($('#rc-s').value ? ' — ' + TD($('#rc-s').value) : ''), print: d => pTable(cols, d.rows, COSTS() ? d.totals : null), xls: d => exportRows(T('مقارنة تكاليف الآليات'), periodLabel(d.from, d.to) + ($('#rc-s').value ? ' — ' + TD($('#rc-s').value) : ''), cols, d.rows, d.totals)
  });
}, ['reports']);

/* ------------------------------------------------ الأرصدة */
route('/reports/stock', async () => {
  const cols = [{ key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'name', label: T('الصنف') }, { label: T('الفئة'), get: r => TD(r.category) }, { key: 'location', label: T('الموقع') }, { key: 'qty', label: T('الرصيد'), type: 'qty' }, { label: T('الوحدة'), get: r => TD(r.unit) }, { key: 'avg_cost', label: T('متوسط التكلفة'), type: 'money' }, { key: 'value', label: T('القيمة'), type: 'money' }];
  await reportPage({ title: 'الأرصدة وقيمة المخزون', filters: '<div class="fld"><label>' + T('الفئة') + '</label><select id="rs-c">' + selOpts(App.meta.categories.map(c => ({ v: c.id, l: catName({ category: c.name, category_en: c.name_en }) })), '', T('كل الفئات')) + '</select></div><div class="fld"><label>' + T('الموقع') + '</label><input type="text" id="rs-l"></div><div class="fld"><label>&nbsp;</label><label class="check"><input type="checkbox" id="rs-nz" checked> ' + T('بالرصيد فقط') + '</label></div>',
    load: () => GET('/api/reports/stock' + qs({ category_id: $('#rs-c').value, location: $('#rs-l').value.trim(), nonzero: $('#rs-nz').checked ? 1 : '' })),
    render: d => '<div class="kpis">' + kpi(T('عدد الأصناف'), numf(d.count)) + (COSTS() ? kpi(T('قيمة المخزون'), money(d.total_value), '', 'brand') : '') + '</div>' + (COSTS() ? card(T('القيمة حسب الفئة'), barList(d.by_category.map(c => ({ label: TD(c.category), sub: T('{0} صنف', c.items), value: c.value })), { fmt: v => money(v) })) : '') + card('', '<div id="rs-t"></div>', '', true),
    after: d => renderTable($('#rs-t'), cols, d.rows, { onRow: r => go('#/items/' + r.id), footer: COSTS() ? { value: d.total_value, _label: T('الإجمالي') } : null }),
    printSub: () => todayStr(), print: d => pTable(cols, d.rows, COSTS() ? { value: d.total_value } : null), xls: d => exportRows(T('الأرصدة وقيمة المخزون'), todayStr(), cols, d.rows, { value: d.total_value }) });
}, ['reports']);

/* ------------------------------------------------ تحت حد الطلب */
route('/reports/low-stock', async () => {
  const cols = [{ key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'name', label: T('الصنف') }, { key: 'brand', label: T('الماركة') }, { key: 'qty', label: T('الرصيد'), type: 'qty' }, { key: 'min_qty', label: T('حد الطلب'), type: 'qty' }, { key: 'group_qty', label: T('رصيد البدائل'), type: 'qty' }, { key: 'on_order', label: T('تحت الطلب'), type: 'qty' }, { key: 'monthly_use', label: T('الاستهلاك الشهري'), type: 'qty' }, { key: 'suggested', label: T('الكمية المقترحة'), type: 'qty' }, { key: 'est_cost', label: T('التكلفة التقديرية'), type: 'money' }];
  await reportPage({ title: 'الأصناف تحت حد الطلب', filters: (can('pr_create') ? '<div class="fld"><label>&nbsp;</label>' + btn(T('إنشاء طلب شراء بالكميات المقترحة'), 'cart', 'data-go="#/prs/new?low=1"') + '</div>' : ''),
    load: () => GET('/api/reports/low-stock'), render: d => '<div class="kpis">' + kpi(T('عدد الأصناف'), numf(d.count), '', d.count ? 'bad' : 'ok') + (COSTS() ? kpi(T('التكلفة التقديرية للطلب'), money(d.est_total)) : '') + '</div>' + card('', '<div id="rl-t"></div>', '', true),
    after: d => renderTable($('#rl-t'), cols, d.rows, { onRow: r => go('#/items/' + r.id), rowClass: r => r.group_qty > r.min_qty ? '' : 'low' }),
    printSub: () => todayStr(), print: d => pTable(cols, d.rows), xls: d => exportRows(T('الأصناف تحت حد الطلب'), todayStr(), cols, d.rows) });
}, ['reports']);

/* ------------------------------------------------ الراكد */
route('/reports/slow-moving', async () => {
  const cols = [{ key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'name', label: T('الصنف') }, { label: T('الفئة'), get: r => TD(r.category) }, { key: 'location', label: T('الموقع') }, { key: 'qty', label: T('الرصيد'), type: 'qty' }, { key: 'value', label: T('القيمة'), type: 'money' }, { key: 'last_issue', label: T('آخر صرف') }, { key: 'last_receipt', label: T('آخر استلام') }, { key: 'idle_days', label: T('أيام الركود'), type: 'num' }];
  await reportPage({ title: 'الأصناف الراكدة', filters: '<div class="fld"><label>' + T('بدون صرف منذ') + '</label><select id="rw-d">' + [90, 180, 365, 730].map(x => '<option value="' + x + '"' + (x === 180 ? ' selected' : '') + '>' + T('{0} يوم', x) + '</option>').join('') + '</select></div>',
    load: () => GET('/api/reports/slow-moving' + qs({ days: $('#rw-d').value })), render: d => '<div class="kpis">' + kpi(T('عدد الأصناف'), numf(d.rows.length)) + (COSTS() ? kpi(T('القيمة المجمدة'), money(d.total_value), '', 'warn') : '') + '</div>' + card('', '<div id="rw-t"></div>', '', true),
    after: d => renderTable($('#rw-t'), cols, d.rows, { onRow: r => go('#/items/' + r.id) }), printSub: d => T('بدون صرف منذ {0} يوم', d.days), print: d => pTable(cols, d.rows, COSTS() ? { value: d.total_value } : null), xls: d => exportRows(T('الأصناف الراكدة'), T('بدون صرف منذ {0} يوم', d.days), cols, d.rows) });
}, ['reports']);

/* ------------------------------------------------ استهلاك الأصناف */
route('/reports/consumption', async (q) => {
  const cols = [{ key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'name', label: T('الصنف') }, { label: T('الفئة'), get: r => TD(r.category) }, { key: 'qty', label: T('الكمية المستهلكة'), type: 'qty' }, { label: T('الوحدة'), get: r => TD(r.unit) }, { key: 'times', label: T('مرات الصرف'), type: 'num' }, { key: 'machines', label: T('عدد الآليات'), type: 'num' }, { key: 'stock_qty', label: T('الرصيد الحالي'), type: 'qty' }, { key: 'total', label: T('التكلفة'), type: 'money' }];
  await reportPage({ title: 'استهلاك الأصناف', filters: periodFields(Object.assign({}, periodRange('3m'), q)) + '<div class="fld"><label>' + T('الفئة') + '</label><select id="rn-c">' + selOpts(App.meta.categories.map(c => ({ v: c.id, l: catName({ category: c.name, category_en: c.name_en }) })), '', T('كل الفئات')) + '</select></div>',
    bind: () => bindPeriod(), load: () => GET('/api/reports/consumption' + qs(Object.assign(periodVal(), { category_id: $('#rn-c').value }))),
    render: d => (COSTS() ? '<div class="kpis">' + kpi(T('إجمالي تكلفة الاستهلاك'), money(d.total), '', 'brand') + '</div>' : '') + card('', '<div id="rn-t"></div>', '', true),
    after: d => renderTable($('#rn-t'), cols, d.rows, { onRow: r => go('#/items/' + r.id) }), printSub: d => periodLabel(d.from, d.to), print: d => pTable(cols, d.rows, COSTS() ? { total: d.total } : null), xls: d => exportRows(T('استهلاك الأصناف'), periodLabel(d.from, d.to), cols, d.rows) });
}, ['reports']);

/* ------------------------------------------------ الصرف التفصيلي */
route('/reports/issues', async (q) => {
  const meta = App.meta;
  const cols = [{ key: 'date', label: T('التاريخ') }, { key: 'time', label: T('الوقت') }, { key: 'no', label: T('السند'), cls: 'pn' }, { label: T('النوع'), get: r => vtl(r.type) }, { key: 'machine', label: T('الآلية') }, { label: T('الخام'), get: r => TD(r.site) }, { key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'name', label: T('الصنف') }, { key: 'qty', label: T('الكمية'), type: 'qty' }, { key: 'total', label: T('التكلفة'), type: 'money' }, { key: 'receiver_name', label: T('المستلم') }, { key: 'issued_by', label: T('صرف بواسطة') }];
  const emps = await GET('/api/employees').catch(() => []);
  await reportPage({ title: 'تقرير الصرف التفصيلي', filters: periodFields(Object.assign({}, periodRange('m'), q)) +
      '<div class="fld"><label>' + T('الفئة') + '</label><select id="ri-c">' + selOpts(meta.categories.map(c => ({ v: c.id, l: catName({ category: c.name, category_en: c.name_en }) })), '', T('الكل')) + '</select></div>' +
      '<div class="fld"><label>' + T('الخام / موقع العمل') + '</label><select id="ri-s">' + siteOpts(q.site || '').replace('>—<', '>' + esc(T('الكل')) + '<') + '</select></div>' +
      '<div class="fld"><label>' + T('نوع الآلية') + '</label><select id="ri-mt">' + selOpts((meta.machine_types || []).map(t => ({ v: t, l: TD(t) })), '', T('الكل')) + '</select></div>' +
      '<div class="fld"><label>' + T('المستلم') + '</label><select id="ri-e">' + selOpts(emps.map(e => ({ v: e.id, l: e.name })), '', T('الكل')) + '</select></div>' +
      '<div class="fld"><label>' + T('صرف بواسطة') + '</label><select id="ri-u">' + selOpts((meta.users || []).map(u => ({ v: u.id, l: u.full_name })), '', T('الكل')) + '</select></div>',
    bind: () => bindPeriod(), load: () => GET('/api/reports/issues' + qs(Object.assign(periodVal(), { category_id: $('#ri-c').value, machine_type: $('#ri-mt').value, employee_id: $('#ri-e').value, user_id: $('#ri-u').value, site: $('#ri-s').value }))),
    render: d => { const C = COSTS(); const bl = (arr, f) => barList(arr.slice(0, 12).map(x => ({ label: f ? f(x.name) : x.name, value: x.total })), { fmt: v => money(v) });
      return capNote(d) + (C ? '<div class="kpis">' + kpi(T('صافي الصرف'), money(d.total), T('{0} سطر', numf(d.truncated ? d.row_count : d.rows.length)), 'brand') + '</div><div class="grid g2">' + card(T('حسب الخام'), bl(d.by_site || [], TD)) + card(T('حسب الآلية'), bl(d.by_machine)) + card(T('حسب الفئة'), bl(d.by_category, TD)) + card(T('حسب المستلم'), bl(d.by_receiver)) + card(T('حسب من صرف'), bl(d.by_user)) + '</div>' : '') + card('', '<div id="ri-t"></div>', '', true); },
    after: d => renderTable($('#ri-t'), cols, d.rows, { onRow: r => go('#/vouchers/' + r.voucher_id) }), printSub: d => periodLabel(d.from, d.to), print: d => pTable(cols, d.rows, COSTS() ? { total: d.total } : null), xls: d => exportRows(T('تقرير الصرف التفصيلي'), periodLabel(d.from, d.to), cols, d.rows, { total: d.total }) });
}, ['reports']);

/* ------------------------------------------------ الاستلام */
route('/reports/receipts', async (q) => {
  const sups = await GET('/api/suppliers').catch(() => []);
  const cols = [{ key: 'date', label: T('التاريخ') }, { key: 'no', label: T('السند'), cls: 'pn' }, { key: 'supplier', label: T('المورد') }, { key: 'invoice_no', label: T('الفاتورة') }, { key: 'pr_no', label: T('طلب الشراء') }, { key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'name', label: T('الصنف') }, { key: 'qty', label: T('الكمية'), type: 'qty' }, { key: 'unit_cost', label: T('سعر الوحدة'), type: 'money' }, { key: 'total', label: T('الإجمالي'), type: 'money' }, { key: 'received_by', label: T('استلمه') }];
  await reportPage({ title: 'تقرير الاستلام والمشتريات', filters: periodFields(Object.assign({}, periodRange('m'), q)) + '<div class="fld"><label>' + T('المورد') + '</label><select id="rr-s">' + selOpts(sups.map(s => ({ v: s.id, l: s.name })), '', T('الكل')) + '</select></div>',
    bind: () => bindPeriod(), load: () => GET('/api/reports/receipts' + qs(Object.assign(periodVal(), { supplier_id: $('#rr-s').value }))),
    render: d => capNote(d) + (COSTS() ? '<div class="kpis">' + kpi(T('قيمة المستلم'), money(d.total), '', 'brand') + '</div>' + card(T('حسب المورد'), barList(d.by_supplier.map(x => ({ label: x.name, value: x.total })), { fmt: v => money(v) })) : '') + card('', '<div id="rr-t"></div>', '', true),
    after: d => renderTable($('#rr-t'), cols, d.rows, { onRow: r => go('#/vouchers/' + r.voucher_id) }), printSub: d => periodLabel(d.from, d.to), print: d => pTable(cols, d.rows, COSTS() ? { total: d.total } : null), xls: d => exportRows(T('تقرير الاستلام والمشتريات'), periodLabel(d.from, d.to), cols, d.rows, { total: d.total }) });
}, ['reports']);

/* ------------------------------------------------ اليومية */
route('/reports/daily', async () => {
  const cols = [{ key: 'time', label: T('الوقت') }, { key: 'no', label: T('السند'), cls: 'pn' }, { label: T('النوع'), get: r => vtl(r.type) }, { label: T('الجهة'), get: r => r.machine_code || r.supplier || '' }, { key: 'receiver_name', label: T('المستلم') }, { key: 'lines_count', label: T('الأصناف'), type: 'num' }, { key: 'total', label: T('القيمة'), type: 'money' }, { key: 'created_by_name', label: T('بواسطة') }, { label: T('الحالة'), get: r => stl('v', r.status) }];
  await reportPage({ title: 'الحركة اليومية', filters: '<div class="fld"><label>' + T('التاريخ') + '</label><input type="date" id="rd-d" value="' + todayStr() + '"></div>',
    load: () => GET('/api/reports/daily' + qs({ date: $('#rd-d').value })), render: d => (COSTS() ? '<div class="kpis">' + d.sums.map(s => kpi(vtl(s.type), money(s.total))).join('') + '</div>' : '') + card('', '<div id="rd-t"></div>', '', true),
    after: d => renderTable($('#rd-t'), cols, d.rows, { onRow: r => go('#/vouchers/' + r.id), rowClass: r => r.status === 'cancelled' ? 'cancelled' : '' }), printSub: d => d.date, print: d => pTable(cols, d.rows), xls: d => exportRows(T('الحركة اليومية'), d.date, cols, d.rows) });
}, ['reports']);

/* ------------------------------------------------ طلبات الشراء */
route('/reports/purchase-requests', async (q) => {
  const cols = [{ key: 'no', label: T('رقم الطلب'), cls: 'pn' }, { key: 'date', label: T('التاريخ') }, { key: 'requested_by', label: T('مقدم الطلب') }, { key: 'machine_code', label: T('الآلية') }, { label: T('الأولوية'), get: r => stl('prio', r.priority) }, { label: T('الحالة'), get: r => stl('pr', r.status) }, { key: 'lines_count', label: T('الأصناف'), type: 'num' }, { key: 'est_total', label: T('القيمة التقديرية'), type: 'money' }];
  await reportPage({ title: 'طلبات الشراء', filters: periodFields(Object.assign({}, periodRange('y'), q)) + '<div class="fld"><label>' + T('الحالة') + '</label><select id="rp-s">' + selOpts(Object.keys(ST.pr).map(k => ({ v: k, l: stl('pr', k) })).concat([{ v: 'open', l: T('المفتوحة') }]), '', T('الكل')) + '</select></div>',
    bind: () => bindPeriod(), load: () => GET('/api/reports/purchase-requests' + qs(Object.assign(periodVal(), { status: $('#rp-s').value }))),
    render: d => '<div class="kpis">' + d.by_status.map(s => kpi(stl('pr', s.status), numf(s.count))).join('') + (COSTS() ? kpi(T('القيمة التقديرية'), money(d.est_total), '', 'brand') : '') + '</div>' + card('', '<div id="rp-t"></div>', '', true),
    after: d => renderTable($('#rp-t'), cols, d.rows, { onRow: r => go('#/prs/' + r.id) }), printSub: () => periodLabel(periodVal().from, periodVal().to), print: d => pTable(cols, d.rows), xls: d => exportRows(T('طلبات الشراء'), periodLabel(periodVal().from, periodVal().to), cols, d.rows) });
}, ['reports']);

/* ------------------------------------------------ سجل الفواتير (الاستحقاق والسداد من إدارة الشركة) */
route('/reports/invoices', async () => {
  const sups = await GET('/api/suppliers').catch(() => []);
  const cols = [{ key: 'supplier', label: T('المورد') }, { key: 'invoice_no', label: T('رقم الفاتورة'), cls: 'pn' }, { key: 'date', label: T('التاريخ') }, { key: 'pr_no', label: T('طلب الشراء'), cls: 'pn' },
    { key: 'total', label: T('الإجمالي'), type: 'money' }, { key: 'received_value', label: T('قيمة المواد المستلمة'), type: 'money' }, { label: T('الحالة'), get: r => r.status === 'cancelled' ? stl('inv', r.status) : '' }];
  await reportPage({ title: 'سجل الفواتير', filters: '<div class="fld"><label>' + T('من') + '</label><input type="date" id="rv-f"></div><div class="fld"><label>' + T('إلى') + '</label><input type="date" id="rv-to"></div><div class="fld"><label>' + T('المورد') + '</label><select id="rv-p">' + selOpts(sups.map(s => ({ v: s.id, l: s.name })), '', T('الكل')) + '</select></div>',
    load: () => GET('/api/reports/invoices' + qs({ from: $('#rv-f').value, to: $('#rv-to').value, supplier_id: $('#rv-p').value })),
    render: d => (COSTS() ? '<div class="kpis">' + kpi(T('عدد الفواتير'), numf(d.rows.filter(r => r.status !== 'cancelled').length)) + kpi(T('إجمالي الفواتير'), money(d.totals.total), '', 'brand') + kpi(T('قيمة المواد المستلمة'), money(d.totals.received)) + '</div>' : '') + card('', '<div id="rv-t"></div>', '', true),
    after: d => renderTable($('#rv-t'), cols, d.rows, { onRow: r => go('#/invoices/' + r.id), rowClass: r => r.status === 'cancelled' ? 'cancelled' : '' }), printSub: () => todayStr(), print: d => pTable(cols, d.rows, COSTS() ? { total: d.totals.total } : null), xls: d => exportRows(T('سجل الفواتير'), todayStr(), cols, d.rows) });
}, ['reports']);

/* ------------------------------------------------ سجل العمليات */
route('/reports/audit', async (q) => {
  const cols = [{ key: 'ts', label: T('الوقت') }, { key: 'user_name', label: T('المستخدم') }, { key: 'action', label: T('العملية') }, { key: 'entity', label: T('الجهة') }, { key: 'details', label: T('التفاصيل') }];
  await reportPage({ title: 'سجل العمليات', filters: periodFields(Object.assign({}, periodRange('m'), q)) + '<div class="fld"><label>' + T('المستخدم') + '</label><select id="ra-u">' + selOpts((App.meta.users || []).map(u => ({ v: u.id, l: u.full_name })), '', T('الكل')) + '</select></div>',
    bind: () => bindPeriod(), load: () => GET('/api/reports/audit' + qs(Object.assign(periodVal(), { user_id: $('#ra-u').value }))), render: () => card('', '<div id="ra-t"></div>', '', true),
    after: d => renderTable($('#ra-t'), cols, d.rows), printSub: () => periodLabel(periodVal().from, periodVal().to), print: d => pTable(cols, d.rows), xls: d => exportRows(T('سجل العمليات'), periodLabel(periodVal().from, periodVal().to), cols, d.rows) });
}, ['audit_view']);

/* ------------------------------------------------ التكاليف حسب الخام */
route('/reports/site-cost', async (q) => {
  const cols = [{ label: T('الخام / موقع العمل'), get: r => TD(r.site) }, { key: 'parts', label: T('قطع ومواد'), type: 'money' }, { key: 'external', label: T('خدمات'), type: 'money' }, { key: 'lube', label: T('زيوت'), type: 'money' }, { key: 'repaired_units', label: T('قطع مُصلّحة'), type: 'money' }, { key: 'total', label: T('الإجمالي'), type: 'money' },
    { label: T('الحصة %'), get: r => r.share != null ? numf(r.share, 1) : '' }, { key: 'machines', label: T('عدد الآليات'), type: 'num' }, { key: 'vouchers', label: T('سندات'), type: 'num' }, { key: 'wcs', label: T('إنجازات العمل'), type: 'num' }];
  const mcols = [{ label: T('الخام / موقع العمل'), get: r => TD(r.site) }, { key: 'code', label: T('الآلية'), cls: 'pn' }, { label: T('النوع'), get: r => TD(r.type) }, { key: 'plate_no', label: T('اللوحة') }, { key: 'total', label: T('صافي القطع والمواد'), type: 'money' }];
  const ccols = [{ label: T('الخام / موقع العمل'), get: r => TD(r.site) }, { label: T('الفئة'), get: r => TD(r.category) }, { key: 'total', label: T('التكلفة'), type: 'money' }];
  await reportPage({
    title: 'التكاليف حسب الخام', sub: T('كل سند صرف يُسجَّل عليه الخام الذي تعمل فيه الآلية، فتظهر تكلفة كل خام بدقة حتى لو تنقلت الآلية بين الخامات'),
    filters: periodFields(Object.assign({}, periodRange('y'), q)), bind: () => bindPeriod(),
    load: () => GET('/api/reports/site-cost' + qs(periodVal())),
    render: d => { const C = COSTS();
      return (C ? '<div class="kpis">' + d.rows.map(r => kpi(TD(r.site), money(r.total), T('قطع {0} — خدمات وزيوت {1}', money(r.parts), money(r.external + r.repaired_units + (r.lube || 0))), '', '#/reports/machines-cost?site=' + encodeURIComponent(r.site === 'غير محدد' ? '' : r.site))).join('') + kpi(T('الإجمالي'), money(d.totals.total), '', 'brand') + '</div>' +
        '<div class="grid g2">' + card(T('تكلفة كل خام'), barList(d.rows.map(r => ({ label: TD(r.site), value: r.total })), { fmt: v => money(v) })) + card(T('المواد المصروفة شهرياً حسب الخام'), '<div id="rs-m"></div>', '', true) + '</div>' : '') +
        card('', '<div id="rs-t"></div>', '', true) + '<div class="grid g2">' + card(T('حسب الآلية داخل كل خام'), '<div id="rs-mc"></div>', '', true) + card(T('حسب الفئة داخل كل خام'), '<div id="rs-c"></div>', '', true) + '</div>'; },
    after: d => {
      renderTable($('#rs-t'), cols, d.rows, { footer: COSTS() ? Object.assign({ _label: T('الإجمالي') }, d.totals) : null });
      renderTable($('#rs-mc'), mcols, d.by_machine, { onRow: r => go('#/reports/machine-cost?machine=' + r.id) });
      renderTable($('#rs-c'), ccols, d.by_category);
      if ($('#rs-m')) { const sites = [...new Set(d.by_month.map(x => x.site))]; const months = [...new Set(d.by_month.map(x => x.month))];
        renderTable($('#rs-m'), [{ key: 'month', label: T('الشهر') }].concat(sites.map(s => ({ key: s, label: TD(s), type: 'money' }))), months.map(m => { const o = { month: m }; d.by_month.filter(x => x.month === m).forEach(x => { o[x.site] = x.total; }); return o; })); }
    },
    printSub: d => periodLabel(d.from, d.to),
    print: d => pTable(cols, d.rows, COSTS() ? d.totals : null) + '<div class="p-sec">' + T('حسب الآلية داخل كل خام') + '</div>' + pTable(mcols, d.by_machine) + '<div class="p-sec">' + T('حسب الفئة داخل كل خام') + '</div>' + pTable(ccols, d.by_category) + sigs([T('قسم الكلف'), T('مدير المشروع')]),
    xls: d => exportRows(T('التكاليف حسب الخام'), periodLabel(d.from, d.to), cols, d.rows, d.totals)
  });
}, ['reports']);


/* ================================================ مركز الكلف */
const COST_DIM_T = { machine: 'الآلية', mtype: 'نوع الآلية', site: 'الخام / الموقع', section: 'القسم', category: 'الفئة', month: 'الشهر', kind: 'نوع الكلفة', supplier: 'المورد / الورشة' };
const COST_DIMS_UI = { ops: ['machine', 'mtype', 'site', 'section', 'category', 'month', 'kind'], purchases: ['supplier', 'month', 'section', 'category', 'kind'] };
const COST_DRILL = { machine: 'category', mtype: 'machine', site: 'machine', section: 'category', category: 'machine', month: 'machine', kind: 'machine', supplier: 'month' };
route('/costs', async (q) => {
  if (!can('costs_view')) { main().innerHTML = pageHead(T('مركز الكلف'), '') + '<div class="alert warn">' + T('ليست لديك صلاحية عرض التكاليف') + '</div>'; return; }
  const st = { mode: q.mode === 'purchases' ? 'purchases' : 'ops', by: q.by || '', by2: q.by2 || '', f: {} };
  Object.keys(COST_DIM_T).forEach(k => { if (q[k]) st.f[k] = { v: q[k], l: q[k + '_l'] || q[k] }; });
  if (!COST_DIMS_UI[st.mode].includes(st.by)) st.by = COST_DIMS_UI[st.mode][0];
  if (!COST_DIMS_UI[st.mode].includes(st.by2) || st.by2 === st.by) st.by2 = '';
  const y0 = todayStr().slice(0, 4) + '-01-01';
  main().innerHTML = pageHead(T('مركز الكلف'), T('كلف الآليات من المستودع والورش: حسب الآلية أو المورد أو الشهر، أو أكثر من تصنيف معاً'),
    btn(T('طباعة'), 'print', 'id="cc-p"') + (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="cc-x"') : '')) +
    '<div class="card" style="padding:10px 14px"><div class="filters" style="margin-bottom:6px">' +
    '<div class="fld"><label>' + T('نوع الكلف') + '</label><div class="seg" id="cc-mode"><button data-v="ops">' + T('التشغيل على الآليات') + '</button><button data-v="purchases">' + T('المشتريات والإصلاحات') + '</button></div></div>' +
    '<div class="fld"><label>' + T('التصنيف') + '</label><select id="cc-by"></select></div><div class="fld"><label>' + T('ثم حسب (اختياري)') + '</label><select id="cc-by2"></select></div></div>' +
    '<div class="filters" style="margin-bottom:0">' + periodFields({ from: q.from !== undefined ? q.from : y0, to: q.to || '' }) + '</div></div>' +
    '<div class="filter-chips" id="cc-f"></div><div id="cc-out">' + loading() + '</div>';
  let last = null;
  const lbl = r => App.lang === 'en' && r.label_en ? r.label_en : TD(T(r.label));
  const sync = () => { try { const o = { mode: st.mode === 'ops' ? '' : st.mode, by: st.by, by2: st.by2, from: $('#p-from').value, to: $('#p-to').value }; Object.keys(st.f).forEach(k => { o[k] = st.f[k].v; o[k + '_l'] = st.f[k].l; }); history.replaceState(null, '', '#/costs' + qs(o)); } catch (e) { } };
  const fillSelects = () => {
    const dims = COST_DIMS_UI[st.mode];
    $('#cc-by').innerHTML = dims.map(d => '<option value="' + d + '"' + (d === st.by ? ' selected' : '') + '>' + T(COST_DIM_T[d]) + '</option>').join('');
    $('#cc-by2').innerHTML = '<option value="">' + T('— بدون —') + '</option>' + dims.filter(d => d !== st.by).map(d => '<option value="' + d + '"' + (d === st.by2 ? ' selected' : '') + '>' + T(COST_DIM_T[d]) + '</option>').join('');
    $$('#cc-mode button').forEach(b => b.classList.toggle('on', b.dataset.v === st.mode));
  };
  const chips = () => {
    const ks = Object.keys(st.f);
    $('#cc-f').innerHTML = ks.length ? ks.map(k => '<button class="chip" data-k="' + k + '">' + T(COST_DIM_T[k]) + ': <b>' + esc(TD(T(st.f[k].l))) + '</b> ' + icon('x', 12) + '</button>').join('') + '<button class="chip" data-k="*">' + T('إزالة كل التصفيات') + '</button>' : '';
    $$('#cc-f .chip').forEach(c => c.onclick = () => { if (c.dataset.k === '*') st.f = {}; else delete st.f[c.dataset.k]; load(); });
  };
  const cellTD = v => v ? money(v) : '<span class="muted">—</span>';
  const render = d => {
    const C = d.columns || [], pv = !!d.by2;
    let h = '<div class="kpis">' + kpi(T('إجمالي الكلفة'), money(d.total), T('{0} قيد', numf(d.entries)), 'brand') + d.kinds.slice(0, 5).map(k => kpi(T(k.label), money(k.total), d.total ? numf(k.total / d.total * 100, 1) + '%' : '')).join('') + '</div>';
    if (!d.rows.length) return h + '<div class="card"><div class="empty-state">' + T('لا توجد كلف في هذه الفترة') + '</div></div>';
    if (!pv) {
      const chart = d.by === 'month' ? columnChart(d.rows.map(r => ({ label: r.label, short: r.label.slice(5) + '/' + r.label.slice(2, 4), value: r.total })), { fmt: v => money(v) })
        : barList(d.rows.slice(0, 15).map(r => ({ label: lbl(r), value: r.total })), { fmt: v => money(v) });
      h += card(T('الكلفة حسب {0}', T(COST_DIM_T[d.by])), chart);
    }
    const head = '<tr><th>' + esc(T(COST_DIM_T[d.by])) + '</th>' + (pv ? C.map(c => '<th class="num">' + esc(lbl(c)) + '</th>').join('') : '') + '<th class="num tot">' + T('الإجمالي') + '</th>' + (pv ? '' : '<th class="num">' + T('النسبة') + '</th>') + '<th></th></tr>';
    const body = d.rows.map((r, i) => '<tr class="click" data-i="' + i + '"><td><b>' + esc(lbl(r)) + '</b>' + (r.machine_id ? ' <a href="#/machines/' + r.machine_id + '" class="small" title="' + T('بطاقة الآلية') + '">' + icon('card', 13) + '</a>' : '') + '</td>' +
      (pv ? C.map(c => '<td class="num' + (r.cells[c.key] ? '' : ' cell-0') + '">' + cellTD(r.cells[c.key]) + '</td>').join('') : '') + '<td class="num tot">' + money(r.total) + '</td>' + (pv ? '' : '<td class="num">' + (r.share != null ? numf(r.share, 1) + '%' : '') + '</td>') +
      '<td class="small muted nw">' + T('تفاصيل') + '</td></tr>').join('');
    const foot = '<tr><td>' + T('الإجمالي') + '</td>' + (pv ? C.map(c => '<td class="num">' + money(c.total) + '</td>').join('') : '') + '<td class="num">' + money(d.total) + '</td>' + (pv ? '' : '<td class="num">100%</td>') + '<td></td></tr>';
    h += card(pv ? T('{0} × {1}', T(COST_DIM_T[d.by]), T(COST_DIM_T[d.by2])) : T('التفاصيل حسب {0}', T(COST_DIM_T[d.by])), '<div class="tbl-hint">' + T('اضغط على أي صف لعرض تفاصيله حسب التصنيف التالي.') + '</div><div class="table-wrap"><table class="tbl pivot"><thead>' + head + '</thead><tbody>' + body + '</tbody><tfoot>' + foot + '</tfoot></table></div>', '', true);
    return h;
  };
  const load = async () => {
    fillSelects(); chips(); sync();
    $('#cc-out').innerHTML = loading();
    const pvv = periodVal(), params = { mode: st.mode, by: st.by, by2: st.by2, from: pvv.from, to: pvv.to };
    Object.keys(st.f).forEach(k => params[k] = st.f[k].v);
    try { last = await GET('/api/reports/cost-center' + qs(params)); }
    catch (e) { $('#cc-out').innerHTML = '<div class="alert bad">' + esc(e.message) + '</div>'; last = null; return; }
    $('#cc-out').innerHTML = render(last);
    $$('#cc-out tbody tr[data-i]').forEach(tr => tr.addEventListener('click', e => {
      if (e.target.closest('a')) return;
      const r = last.rows[+tr.dataset.i]; st.f[last.by] = { v: r.key, l: r.label };
      const dims = COST_DIMS_UI[st.mode].filter(x => !st.f[x]);
      let nx = COST_DRILL[last.by]; if (st.mode === 'purchases' && (last.by === 'month' || last.by === 'kind')) nx = 'supplier';
      if (!dims.includes(nx)) nx = dims[0];
      if (!nx) return toast(T('لا توجد تفاصيل أخرى'));
      st.by = nx; if (st.by2 === nx || st.f[st.by2]) st.by2 = ''; load();
    }));
  };
  $$('#cc-mode button').forEach(b => b.onclick = () => { if (st.mode === b.dataset.v) return; st.mode = b.dataset.v; st.by = COST_DIMS_UI[st.mode][0]; st.by2 = ''; st.f = {}; load(); });
  $('#cc-by').onchange = () => { st.by = $('#cc-by').value; if (st.by2 === st.by) st.by2 = ''; load(); };
  $('#cc-by2').onchange = () => { st.by2 = $('#cc-by2').value; load(); };
  bindPeriod(load); $('#p-from').onchange = load; $('#p-to').onchange = load;
  const cols = d => [{ label: T(COST_DIM_T[d.by]), get: r => lbl(r) }].concat(d.by2 ? d.columns.map(c => ({ label: lbl(c), type: 'money', get: r => r.cells[c.key] || 0 })) : [])
    .concat([{ key: 'total', label: T('الإجمالي'), type: 'money' }]).concat(d.by2 ? [] : [{ label: T('النسبة %'), type: 'num', get: r => r.share == null ? '' : Math.round(r.share * 10) / 10 }]);
  const sub = d => periodLabel(d.from, d.to) + (Object.keys(st.f).length ? ' — ' + Object.keys(st.f).map(k => T(COST_DIM_T[k]) + ': ' + TD(T(st.f[k].l))).join('، ') : '');
  const title = () => T('مركز الكلف') + ' — ' + (st.mode === 'ops' ? T('التشغيل على الآليات') : T('المشتريات والإصلاحات'));
  const foot = d => { const f = { _label: T('الإجمالي'), total: d.total }; return f; };
  if ($('#cc-x')) $('#cc-x').onclick = () => { if (!last) return; const c = cols(last); const f = { _label: T('الإجمالي'), total: last.total }; exportRows(title(), sub(last), c, last.rows, f); };
  $('#cc-p').onclick = () => { if (!last) return; printDoc(title(), sub(last), '<div class="p-kpis">' + [[T('إجمالي الكلفة'), money(last.total)]].concat(last.kinds.slice(0, 3).map(k => [T(k.label), money(k.total)])).map(x => '<div>' + esc(x[0]) + '<b>' + x[1] + '</b></div>').join('') + '</div>' + pTable(cols(last), last.rows, foot(last))); };
  await load();
}, ['reports']);
