/* ================================================ العهد، سجل الصرف اليومي، إنجازات العمل، القطع المصلّحة، سجل الآلية، الترقيم */
const MONTHS_AR = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر'];
function monthName(ym) { return ym ? ym.slice(5, 7) + ' — ' + T(MONTHS_AR[+ym.slice(5, 7) - 1]) + ' ' + ym.slice(0, 4) : ''; }
function archTree(list, cur, opts) {
  // list: [{ym, n}] → شجرة السنة ← الشهر بنفس شكل أرشيف طلبات الشراء
  const years = {}; list.forEach(x => { const y = x.ym.slice(0, 4); (years[y] = years[y] || []).push(x); });
  return '<button class="pa-m' + (cur ? '' : ' on') + '" data-ym="">' + T(opts.all) + '</button>' + Object.keys(years).sort().reverse().map(y => '<div class="pa-year' + (cur.slice(0, 4) === y || !cur ? ' open' : '') + '"><button class="pa-y" data-ym="' + y + '">' + icon('box', 15) + '<b>' + y + '</b><span class="badge">' + years[y].reduce((a, b) => a + (b.n || 0), 0) + '</span></button><div class="pa-ms">' +
    years[y].map(x => '<button class="pa-m' + (cur === x.ym ? ' on' : '') + '" data-ym="' + x.ym + '">' + x.ym.slice(5, 7) + ' — ' + T(MONTHS_AR[+x.ym.slice(5, 7) - 1]) + ' <span class="badge">' + (x.n || 0) + '</span></button>').join('') + '</div></div>').join('');
}
function bindArch(onPick) {
  $$('.pr-arch [data-ym]').forEach(b => b.onclick = () => { if (b.classList.contains('pa-y')) { b.parentElement.classList.toggle('open'); return; } $$('.pr-arch .on').forEach(x => x.classList.remove('on')); b.classList.add('on'); onPick(b.dataset.ym); });
}

/* ------------------------------------------------ شريط البحث في صفحات المستودع */
const WH_PATHS = /^\/(inventory|section\/|tires|used|repaired|items|card|stocktakes)/;
function whBar() {
  const m = main(); if ($('.wh-bar', m) || $('.alert.bad', m)) return;
  const own = $$('input[type=search]', m)[0];
  const bar = document.createElement('div'); bar.className = 'wh-bar no-print';
  bar.innerHTML = '<div class="wh-in"><label for="wh-q">' + icon('search', 16) + T('بحث شامل في المستودع') + '</label><input type="search" id="wh-q" autocomplete="off" placeholder="' + T('رقم قطعة، اسم، ماركة، موقع، رقم آلية، رقم سند…') + '"></div>' +
    (own ? '<div class="wh-in sec"><label for="wh-s">' + icon('filter', 16) + T('بحث في هذا القسم') + '</label><input type="search" id="wh-s" autocomplete="off" placeholder="' + esc(own.placeholder || '') + '" value="' + esc(own.value || '') + '"></div>' : '') +
    '<div id="wh-res" class="wh-res"></div>';
  m.prepend(bar);
  document.documentElement.style.setProperty('--tb-h', ($('#topbar') ? $('#topbar').offsetHeight : 0) + 'px');
  bindBigSearch('#wh-q', '#wh-res', { limit: 5 });
  if (own) {
    const f = own.closest('.fld'); if (f) f.classList.add('wh-hidden');
    const s = $('#wh-s'); s.oninput = () => { own.value = s.value; own.dispatchEvent(new Event('input', { bubbles: true })); own.dispatchEvent(new Event('change', { bubbles: true })); };
  }
  const away = e => { if (!document.body.contains(bar)) { document.removeEventListener('click', away); return; } if (!bar.contains(e.target)) $('#wh-res').innerHTML = ''; };
  document.addEventListener('click', away);
}

/* ------------------------------------------------ العهد والعِدد */
route('/custody', async q => {
  let st = q.status != null ? q.status : 'open';
  main().innerHTML = pageHead(T('العهد والعِدد'), T('ما سُلّم للموظفين كعهدة، وما أُرجع منها، وما زال في ذمتهم'),
    (can('issue_create') ? btn(T('سند تسليم عهدة'), 'plus', 'data-go="#/vouchers/new/CUS"', 'primary') : '') + btn(T('عهدة موظف / براءة ذمة'), 'users', 'id="cu-clr"')) +
    '<div class="filters card" style="padding:10px 14px"><div class="seg" id="cu-st">' + [['open', 'عهد مفتوحة'], ['closed', 'مُغلقة'], ['', 'الكل']].map(x => '<button data-s="' + x[0] + '"' + (x[0] === st ? ' class="on"' : '') + '>' + T(x[1]) + '</button>').join('') + '</div>' +
    '<div class="fld grow"><input type="search" id="cu-q" placeholder="' + T('اسم الموظف، رقم السند، رقم القطعة…') + '"></div></div><div class="card"><div class="hd"><h3 id="cu-c"></h3></div><div class="bd flush" id="cu-t"></div></div>';
  const cols = [{ key: 'no', label: T('رقم السند'), cls: 'pn' }, { key: 'date', label: T('التاريخ') }, { label: T('صاحب العهدة'), get: r => r.receiver_name + (r.job_title ? ' — ' + r.job_title : '') },
    { key: 'items', label: T('المواد') }, { key: 'qty', label: T('الكمية'), type: 'qty' }, { key: 'outstanding', label: T('المتبقي بالعهدة'), type: 'qty' },
    { label: T('الحالة'), html: r => badge(r.state === 'open' ? T('مفتوحة') : T('مُغلقة'), r.state === 'open' ? 'warn' : 'ok'), xget: r => r.state === 'open' ? T('مفتوحة') : T('مُغلقة') }];
  const load = async () => { const rows = await GET('/api/custody' + qs({ status: st, q: $('#cu-q').value.trim() })); $('#cu-c').textContent = T('{0} سند عهدة', numf(rows.length)); renderTable($('#cu-t'), cols, rows, { onRow: r => go('#/vouchers/' + r.id), empty: T('لا توجد عهد') }); };
  $$('#cu-st button').forEach(b => b.onclick = () => { st = b.dataset.s; $$('#cu-st button').forEach(x => x.classList.toggle('on', x === b)); load(); });
  $('#cu-q').oninput = debounce(load, 300);
  $('#cu-clr').onclick = () => modal({ title: T('عهدة موظف / براءة ذمة'), size: 'lg', body: '<div class="fld"><label>' + T('الموظف') + '</label><div id="cl-e"></div></div><div id="cl-r" style="margin-top:12px"></div>',
    onOpen: ov => pickerField($('#cl-e', ov), 'employees', { ph: T('اسم الموظف…'), onChange: async p => {
      const box = $('#cl-r', ov); if (!p) { box.innerHTML = ''; return; }
      const e = await GET('/api/employees/' + p.id + '/custody');
      const lc = [{ key: 'no', label: T('سند العهدة'), cls: 'pn' }, { key: 'date', label: T('التاريخ') }, { key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { label: T('الصنف'), get: r => itemName(r) }, { key: 'qty', label: T('المسلّم'), type: 'qty' }, { key: 'returned_qty', label: T('أُرجع'), type: 'qty' }, { key: 'outstanding', label: T('في ذمته'), type: 'qty' }];
      box.innerHTML = (e.clear ? '<div class="alert ok">' + T('لا توجد في ذمة {0} أي عهدة — يمكن طباعة براءة الذمة.', esc(e.name)) + '</div>' : '<div class="alert warn">' + T('في ذمة {0} مواد لم تُرجع بعد:', esc(e.name)) + '</div><div id="cl-t"></div>') +
        '<div style="margin-top:10px">' + btn(e.clear ? T('طباعة براءة الذمة') : T('طباعة كشف العهدة'), 'print', 'id="cl-p"', 'primary') + '</div>';
      if (!e.clear) renderTable($('#cl-t', box), lc, e.lines);
      $('#cl-p', box).onclick = () => printDoc(e.clear ? T('براءة ذمة — عهد المستودع') : T('كشف عهدة موظف'), e.name, pInfo([[T('الموظف'), e.name], [T('الوظيفة'), e.job_title], [T('القسم'), e.department], [T('التاريخ'), todayStr()]]) +
        (e.clear ? '<div class="pledge"><p>' + esc(T('نشهد بأن السيد/ة {0} لا توجد في ذمته أي عهدة أو عِدد لصالح مستودع المشروع حتى تاريخه.', e.name)) + '</p></div>' : pTable(lc, e.lines)) + signersHTML(App.user.full_name));
    } }) });
  await load();
}, ['vouchers_view', 'issue_create', 'return_create']);

/* ------------------------------------------------ سجل الصرف اليومي */
function dailyCols() {
  return [{ key: 'time', label: T('الوقت') }, { key: 'no', label: T('رقم السند'), cls: 'pn' }, { label: T('النوع'), html: r => vtb(r.type), xget: r => vtl(r.type) },
    { label: T('لمن صُرفت'), get: r => r.to }, { key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { label: T('الصنف'), get: r => r.item_name }, { key: 'qty', label: T('الكمية'), type: 'qty' }, { label: T('الوحدة'), get: r => TD(r.unit) },
    { key: 'total', label: T('الكلفة'), type: 'money' }, { key: 'issued_by', label: T('من صرفها') }, { label: T('من استلمها'), get: r => r.receiver_name + (r.receiver_title ? ' — ' + r.receiver_title : '') }];
}
route('/daily', async q => {
  const C = COSTS(); let ym = q.ym || '', date = q.date || '';
  const f = { machine: null, receiver: q.receiver || '' };
  const top = await GET('/api/daily-log');
  if (!ym && !date && top.months.length) ym = top.months[0].ym;
  if (date) ym = date.slice(0, 7);
  main().innerHTML = pageHead(T('سجل الصرف اليومي'), T('يُبنى تلقائياً مما صُرف من المستودع كل يوم: لمن صُرفت، ومن صرفها، ومن استلمها')) +
    '<div class="pr-layout"><aside class="card pr-arch"><div class="hd"><h3>' + T('الأرشيف') + '</h3></div><div class="bd">' + archTree(top.months.map(x => ({ ym: x.ym, n: x.days })), ym, { all: 'آخر شهر' }) + '</div></aside><div>' +
    '<div class="filters card" style="padding:10px 14px"><div class="fld"><label>' + T('الآلية') + '</label><div id="dl-m"></div></div><div class="fld"><label>' + T('المستلم') + '</label><input type="search" id="dl-r" value="' + esc(f.receiver) + '"></div></div><div id="dl-main"></div></div></div>';
  pickerField($('#dl-m'), 'machines', { ph: T('كل الآليات'), onChange: m => { f.machine = m; show(); } });
  $('#dl-r').oninput = debounce(() => { f.receiver = $('#dl-r').value.trim(); show(); }, 350);
  const fq = () => ({ machine_id: f.machine ? f.machine.id : '', receiver: f.receiver });
  const show = async () => {
    const box = $('#dl-main');
    if (date) {
      const d = await GET('/api/daily-log' + qs(Object.assign({ date }, fq())));
      const cols = dailyCols().filter(c => C || c.type !== 'money');
      box.innerHTML = card(T('سجل يوم {0}', date) + ' — ' + T('{0} سند', d.vouchers), '<div id="dl-t"></div>', btn(T('رجوع للشهر'), 'back', 'id="dl-b"', 'sm') + btn(T('طباعة'), 'print', 'id="dl-p"', 'sm primary') + (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="dl-x"', 'sm') : ''), true);
      renderTable($('#dl-t'), cols, d.rows, { onRow: r => go('#/vouchers/' + r.voucher_id), footer: C ? { total: d.total, _label: T('مجموع اليوم') } : null, empty: T('لا يوجد صرف في هذا اليوم') });
      $('#dl-b').onclick = () => { date = ''; show(); };
      $('#dl-p').onclick = () => printDoc(T('سجل الصرف اليومي'), date, pInfo([[T('اليوم'), date], [T('عدد السندات'), d.vouchers], f.machine && [T('الآلية'), f.machine.code], f.receiver && [T('المستلم'), f.receiver]]) + pTable(cols, d.rows, C ? { total: d.total } : null) + signersHTML(App.user.full_name));
      if ($('#dl-x')) $('#dl-x').onclick = () => exportRows(T('سجل الصرف اليومي'), date, cols, d.rows);
      return;
    }
    const m = await GET('/api/daily-log' + qs(Object.assign({ ym }, fq())));
    const cols = [{ key: 'date', label: T('اليوم'), cls: 'pn' }, { label: T('اليوم من الأسبوع'), get: r => new Date(r.date + 'T00:00:00').toLocaleDateString(App.lang === 'en' ? 'en-GB' : 'ar', { weekday: 'long' }) }, { key: 'vouchers', label: T('السندات'), type: 'num' }, { key: 'lines', label: T('الأسطر'), type: 'num' }].concat(C ? [{ key: 'total', label: T('الكلفة'), type: 'money' }] : []);
    const tot = m.days.reduce((a, b) => a + (b.total || 0), 0);
    box.innerHTML = card(monthName(ym) || T('السجل'), '<div id="dl-t"></div>', can('export') ? btn(T('تصدير الشهر كاملاً إلى Excel'), 'dl', 'id="dl-x"', 'sm') : '', true);
    renderTable($('#dl-t'), cols, m.days, { onRow: r => { date = r.date; show(); }, footer: C ? { total: tot, _label: T('مجموع الشهر') } : null, empty: T('لا يوجد صرف في هذا الشهر') });
    if ($('#dl-x')) $('#dl-x').onclick = async () => { const rows = await GET('/api/daily-log/rows' + qs(Object.assign({ ym }, fq()))); rows.forEach(r => { r.to = r.machine_code ? r.machine_code + (r.machine_type ? ' — ' + TD(r.machine_type) : '') : (r.party_name || (r.type === 'CUS' ? T('عهدة') + ': ' + r.receiver_name : '')); });
      exportRows(T('سجل الصرف اليومي'), monthName(ym), [{ key: 'date', label: T('اليوم') }].concat(dailyCols().filter(c => C || c.type !== 'money')), rows); };
  };
  bindArch(v => { ym = v || (top.months[0] || {}).ym || ''; date = ''; show(); });
  await show();
}, ['vouchers_view', 'reports']);

/* ------------------------------------------------ القطع المصلّحة */
route('/repaired', async q => {
  main().innerHTML = pageHead(T('القطع المصلّحة'), T('قطع عادت من الإصلاح وهي في المستودع جاهزة للتركيب')) +
    '<div class="filters card" style="padding:10px 14px"><div class="fld grow"><input type="search" id="rp-q" placeholder="' + T('رقم القطعة، الاسم، الرقم التسلسلي…') + '"></div></div><div class="card"><div class="hd"><h3 id="rp-c"></h3></div><div class="bd flush" id="rp-t"></div></div>';
  const cols = [{ key: 'no', label: T('رقم القطعة في النظام'), cls: 'pn' }, { key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'name', label: T('الصنف') }, { key: 'serial_no', label: T('الرقم التسلسلي'), cls: 'pn' },
    { key: 'vendor_name', label: T('جهة الإصلاح') }, { key: 'return_date', label: T('تاريخ العودة') }, { key: 'ref_no', label: T('رقم الإصلاح'), cls: 'pn' }, { key: 'invoice_no', label: T('الفاتورة') },
    { key: 'repair_cost', label: T('كلفة الإصلاح'), type: 'money' }, { key: 'location', label: T('الموقع') },
    { label: T('إنجاز العمل'), html: r => r.wc_id ? '<a class="pn" href="#/wc/' + r.wc_id + '">' + esc(r.wc_no) + '</a>' : (can('units_manage') ? '<a class="btn sm" href="#/wc/new?repair=' + r.repair_id + '">' + T('تسجيل') + '</a>' : '—'), xget: r => r.wc_no || '' }];
  const load = async () => { const rows = await GET('/api/repaired' + qs({ q: $('#rp-q').value.trim() })); $('#rp-c').textContent = T('{0} قطعة', numf(rows.length)); renderTable($('#rp-t'), COSTS() ? cols : cols.filter(c => c.type !== 'money'), rows, { onRow: r => go('#/units/' + r.id), empty: T('لا توجد قطع مصلّحة في المستودع الآن') }); };
  $('#rp-q').oninput = debounce(load, 300); await load();
}, ['units_view', 'units_manage', 'items_view']);

/* ------------------------------------------------ إنجازات العمل */
route('/wc', async q => {
  let ym = q.ym || '';
  const r0 = await GET('/api/wc');
  main().innerHTML = pageHead(T('إنجازات العمل'), T('إنجاز عمل إصلاح مواد — مع فواتيرها وجهات الإصلاح'), can('units_manage') ? btn(T('إنجاز عمل جديد'), 'plus', 'id="wc-new"', 'primary') : '') +
    '<div class="pr-layout"><aside class="card pr-arch"><div class="hd"><h3>' + T('الأرشيف') + '</h3></div><div class="bd">' + archTree(r0.archive, ym, { all: 'كل الإنجازات' }) + '</div></aside><div>' +
    '<div class="filters"><div class="fld grow"><input type="search" id="wc-q" placeholder="' + T('رقم الإنجاز، المادة، الآلية، جهة الإصلاح، الفاتورة…') + '"></div></div><div class="card"><div class="bd flush" id="wc-t"></div></div></div></div>';
  const cols = [{ key: 'no', label: T('رقم الإنجاز'), cls: 'pn' }, { label: T('الآلية / الجهة'), cls: 'pn', get: r => r.machine_code || r.side_no || r.unit_no || '' }, { label: T('اسم الإنجاز'), html: r => '<b>' + esc(r.title || '') + '</b>', xget: r => r.title },
    { key: 'date', label: T('التاريخ') }, { label: T('المرحلة'), html: r => r.status === 'cancelled' ? '' : !r.repair_event_id ? ((r.invoice_no || r.invoice_id) ? badge(T('مكتمل'), 'ok') : r.kind === 'workshop' ? badge(T('بانتظار الفاتورة'), 'warn') : badge(T('لم تُرسل بعد'))) : r.repair_status === 'open' ? badge(T('في الإصلاح'), 'info') : r.awaiting_invoice ? badge(T('بانتظار الفاتورة'), 'warn') : badge(T('مكتمل'), 'ok'), export: false }, { key: 'materials', label: T('القطعة أو القطع أو المواد') },
    { key: 'request_no', label: T('طلب الإصلاح'), cls: 'pn' }, { label: T('جهة الإصلاح'), get: r => r.supplier || r.vendor_name }, { key: 'invoice_no', label: T('الفاتورة') }, { key: 'cost', label: T('الكلفة'), type: 'money' },
    { label: T('الحالة'), html: r => r.status === 'cancelled' ? badge(T('ملغى'), 'bad') : badge(T('معتمد'), 'ok'), xget: r => r.status }];
  const load = async () => { const r = await GET('/api/wc' + qs({ ym, q: $('#wc-q').value.trim() })); renderTable($('#wc-t'), COSTS() ? cols : cols.filter(c => c.type !== 'money'), r.rows, { onRow: x => go('#/wc/' + x.id), rowClass: x => x.status === 'cancelled' ? 'cancelled' : '', empty: T('لا توجد إنجازات عمل') }); };
  bindArch(v => { ym = v; load(); }); $('#wc-q').oninput = debounce(load, 300);
  if ($('#wc-new')) $('#wc-new').onclick = async () => {
    const reps = await GET('/api/wc/repairs');
    modal({ title: T('إنجاز عمل جديد'), size: 'lg', body: (reps.length ? '<div class="tbl-hint">' + T('اختر عملية إصلاح عادت من الورشة ليُعبّأ النموذج تلقائياً:') + '</div><div id="wn-t"></div>' : '<div class="muted">' + T('لا توجد إصلاحات عائدة بدون إنجاز عمل.') + '</div>') +
      '<div style="margin-top:12px">' + btn(T('نموذج فارغ بدون عملية إصلاح'), 'plus', 'id="wn-blank"') + '</div>',
      onOpen: (ov, close) => {
        if (reps.length) renderTable($('#wn-t', ov), [{ key: 'ref_no', label: T('رقم الإصلاح'), cls: 'pn' }, { key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { label: T('الصنف'), get: r => r.item_name || r.description }, { key: 'serial_no', label: T('الرقم التسلسلي') }, { key: 'vendor_name', label: T('جهة الإصلاح') }, { key: 'return_date', label: T('تاريخ العودة') }], reps, { onRow: r => { close(); go('#/wc/new?repair=' + r.id); } });
        $('#wn-blank', ov).onclick = () => { close(); go('#/wc/new'); };
      } });
  };
  await load();
}, ['units_view', 'units_manage']);

function wcForm(w, pre) {
  const v = w || pre || {}, isNew = !w;
  const kind = v.kind || 'repair';
  main().innerHTML = pageHead(isNew ? T('إنجاز عمل جديد') : T('تعديل إنجاز العمل {0}', w.no), T('طلب إصلاح قطعة أو إحضار ورشة للموقع، يُرسل للإدارة لعروض الأسعار. الكلفة تُعرف لاحقاً من فاتورة الإصلاح.')) +
    card(T('بيانات الإنجاز'), '<div class="form-grid g4f">' +
      '<div class="fld span2"><label>' + T('نوع العمل') + '</label><div class="seg" id="w-kind">' + [['repair', 'إصلاح قطعة أو قطع'], ['workshop', 'إحضار ورشة للموقع']].map(x => '<button type="button" data-v="' + x[0] + '"' + (x[0] === kind ? ' class="on"' : '') + '>' + T(x[1]) + '</button>').join('') + '</div></div>' +
      '<div class="fld span2"><label>' + T('اسم الإنجاز') + ' <span class="req">*</span></label><input id="w-title" maxlength="60" class="ltr-in" value="' + esc(v.title || '') + '" placeholder="' + T('وصف قصير يُحفظ به الإنجاز، مثل: Hydraulic pump') + '"></div>' +
      '<div class="fld"><label>' + T('التاريخ') + '</label><input type="date" id="w-date" value="' + esc(v.date || todayStr()) + '"></div>' +
      '<div class="fld"><label>' + T('الآلية') + '</label><div id="w-m"></div></div>' +
      '<div class="fld"><label>' + T('رقم الجنب / اللوحة') + '</label><input type="text" id="w-side" value="' + esc(v.side_no || '') + '"></div>' +
      '<div class="fld"><label>' + T('عداد ساعات العمل (إن وجد)') + '</label><input type="number" step="any" min="0" id="w-hm" value="' + esc(v.hour_meter == null ? '' : v.hour_meter) + '"></div>' +
      '<div class="fld span-all"><label id="w-mat-l">' + T('القطعة أو القطع أو المواد') + ' <span class="req">*</span></label><textarea id="w-mat" rows="2">' + esc(v.materials || '') + '</textarea></div>' +
      '<div class="fld span2"><label>' + T('الرقم التسلسلي S/N (إن وجد)') + '</label><input type="text" id="w-sn" class="ltr-in" value="' + esc(v.serials || '') + '" placeholder="' + T('أكثر من رقم: افصل بفاصلة') + '"></div>' +
      '<div class="fld span2"><label>' + T('رقم طلب الإصلاح (اختياري)') + '</label><input type="text" id="w-req" value="' + esc(v.request_no || '') + '"></div>' +
      '<div class="fld span-all"><label>' + T('سبب الإرسال / وصف العطل') + ' <span class="req">*</span></label><textarea id="w-bef" rows="3" placeholder="' + T('ما هو عطل القطعة، ولماذا تُرسل للإصلاح') + '">' + esc(v.before_text || '') + '</textarea></div>' +
      '<div class="fld span-all"><label>' + T('حالة القطعة بعد الإصلاح') + '</label><textarea id="w-aft" rows="2" placeholder="' + T('يُترك فارغاً الآن، ويُكتب لاحقاً: تركّبت وعملت جيداً، أو ظهرت مشكلة') + '">' + esc(v.after_text || '') + '</textarea></div>' +
      '<div class="fld span2"><label>' + T('جهة الإصلاح (إن عُرفت)') + '</label><div id="w-s"></div></div>' +
      '<div class="fld span2"><label>' + T('ملاحظات') + '</label><input type="text" id="w-notes" value="' + esc(v.notes || '') + '"></div></div>' +
      '<div class="err" id="w-err"></div><div style="margin-top:10px;display:flex;gap:8px">' + btn(T('حفظ'), 'check', 'id="w-save"', 'primary') + btn(T('إلغاء'), 'x', 'data-back="1"') + '</div>');
  let k = kind;
  const setKind = x => { k = x; $$('#w-kind button').forEach(b => b.classList.toggle('on', b.dataset.v === x)); $('#w-mat-l').firstChild.textContent = x === 'workshop' ? T('العمل المطلوب من الورشة') + ' ' : T('القطعة أو القطع أو المواد') + ' '; };
  $$('#w-kind button').forEach(b => b.onclick = () => setKind(b.dataset.v)); setKind(k);
  const mp = pickerField($('#w-m'), 'machines', { ph: T('رقم الآلية…'), value: v.machine_id ? { id: v.machine_id, code: v.machine_code || '' } : null, show: m => '<b class="ltr">' + esc(m.code) + '</b>', onChange: m => { if (m && !$('#w-side').value) $('#w-side').value = m.plate_no || m.code; if (m && !$('#w-hm').value && m.hour_meter) $('#w-hm').value = m.hour_meter; } });
  const sp = pickerField($('#w-s'), 'suppliers', { ph: T('الورشة أو جهة الإصلاح…'), freeText: true, value: v.supplier_id ? { id: v.supplier_id, name: v.supplier || v.vendor_name } : null });
  $('#w-save').onclick = async () => {
    const s = sp.get(), m = mp.get();
    const b = { kind: k, date: $('#w-date').value, machine_id: m ? m.id : '', side_no: $('#w-side').value.trim(), hour_meter: $('#w-hm').value, request_no: $('#w-req').value.trim(), materials: $('#w-mat').value.trim(),
      serials: $('#w-sn').value.trim(), title: $('#w-title').value.trim(), before_text: $('#w-bef').value.trim(), after_text: $('#w-aft').value.trim(),
      supplier_id: s ? s.id : '', vendor_name: s ? s.name : sp.text(), invoice_no: v.invoice_no || '', cost: v.cost || 0, notes: $('#w-notes').value.trim() };
    if (!b.title) { toast(T('اكتب اسم الإنجاز (وصف قصير)'), 'err'); $('#w-title').focus(); return; }
    if (!b.before_text) { toast(T('اكتب سبب الإرسال أو وصف العطل'), 'err'); $('#w-bef').focus(); return; }
    if (isNew && pre) { b.repair_event_id = pre.repair_event_id; b.invoice_id = pre.invoice_id; if (pre.invoice_no) b.invoice_no = pre.invoice_no; if (pre.cost) b.cost = pre.cost; }
    try { const r = isNew ? await POST('/api/wc', b) : await PUT('/api/wc/' + w.id, b); toast(isNew ? T('تم حفظ إنجاز العمل {0}', r.no) : T('تم الحفظ')); go('#/wc/' + (isNew ? r.id : w.id)); } catch (e) { $('#w-err').textContent = trErr(e.message); }
  };
}
route('/wc/new', async q => wcForm(null, q.repair ? await GET('/api/wc/prefill' + qs({ repair: q.repair })) : null), ['units_manage']);
route('/wc/:id/edit', async (q, id) => wcForm(await GET('/api/wc/' + id), null), ['units_manage']);

function wcSigners(w) {
  const all = App.settings.voucher_signers || [], find = k => (all.find(x => (x.t || '').indexOf(k) >= 0) || {}).n || '';
  return [[T('المستودع'), ''], [T('مدير الصيانة'), find('مدير الصيانة')], [T('مدير المشروع'), find('مدير المشروع')]];
}
function wcPrintHTML(w) {
  const ph = tag => (w.attachments || []).filter(a => /^image\//.test(a.mime || '') && a.filename.indexOf(tag) === 0).slice(0, 3).map(a => '<img src="/api/attachments/' + a.id + '/file" alt="">').join('');
  const box = (title, txt, imgs) => '<div class="wcp-box"><div class="wcp-bt">' + esc(title) + '</div><div class="wcp-tx">' + (txt ? esc(txt).replace(/\n/g, '<br>') : '<span class="dots"></span><span class="dots"></span><span class="dots"></span>') + '</div>' + (imgs ? '<div class="wcp-ph">' + imgs + '</div>' : '') + '</div>';
  return '<div class="wcp" dir="rtl"><div class="wcp-top"><img src="/logo.png" alt=""><div class="co"><div>' + esc(App.settings.company_name || '') + '</div><div dir="ltr">' + esc(App.settings.company_name_en || '') + '</div></div><div class="no"><div>' + esc(w.no) + '</div><div>' + T('التاريخ:') + ' ' + esc(w.date) + '</div></div></div>' +
    '<div class="wcp-to">' + T('دائرة التزويد والمشتريات المحترمين') + '</div><div class="wcp-title">' + (w.kind === 'workshop' ? T('إنجاز عمل — طلب ورشة للموقع') : T('إنجاز عمل إصلاح مواد')) + '</div>' +
    '<table class="wcp-h"><tr><td><b>' + T('المواد المرسلة للإصلاح / طلب الإصلاح:') + '</b> ' + esc(w.materials) + (w.request_no ? ' — ' + esc(w.request_no) : '') + '</td><td><b>' + T('الآلية ورقم الجنب:') + '</b> ' + esc([w.machine_code, w.side_no].filter((x, i, a) => x && a.indexOf(x) === i).join(' / ')) + '</td></tr>' +
    ((w.hour_meter != null || w.serials) ? '<tr><td><b>' + T('عداد ساعات العمل:') + '</b> ' + (w.hour_meter == null ? '' : esc(numf(w.hour_meter))) + '</td><td><b>' + T('الرقم التسلسلي S/N:') + '</b> <span dir="ltr">' + esc(w.serials || '') + '</span></td></tr>' : '') +
    ((w.supplier || w.vendor_name || w.invoice_no) ? '<tr><td><b>' + T('جهة الإصلاح:') + '</b> ' + esc(w.supplier || w.vendor_name || '') + '</td><td><b>' + T('رقم الفاتورة:') + '</b> ' + esc(w.invoice_no || '') + '</td></tr>' : '') + '</table>' +
    box(T('سبب الإرسال / وصف العطل:'), w.before_text, ph('قبل')) + box(T('لبيان حالة القطع/ة بعد الإصلاح:'), w.after_text, ph('بعد')) +
    '<div class="wcp-end">' + T('واقبلوا الاحترام والتقدير') + '</div>' +
    '<!--keep--><div class="sigs4" style="grid-template-columns:repeat(3,1fr)">' + wcSigners(w).map(x => '<div><div class="t">' + esc(x[0]) + '</div><div class="n">' + esc(x[1]) + '</div><div class="ln"></div></div>').join('') + '</div><!--/keep--></div>';
}
function printWC(w) {
  const html = maskDev(wcPrintHTML(w)), area = $('#print-area'); area.setAttribute('dir', 'rtl'); area.className = ''; area.innerHTML = html;
  document.body.classList.add('printing');
  POST('/api/wc/' + w.id + '/archive', { html }).then(r => { if (r.path) toast(T('حُفظت نسخة في أرشيف المستودع: {0}', r.path)); }).catch(() => { });
  const done = () => { document.body.classList.remove('printing'); area.innerHTML = ''; window.removeEventListener('afterprint', done); };
  window.addEventListener('afterprint', done);
  const imgs = $$('img', area); Promise.all(imgs.map(i => i.complete ? 0 : new Promise(r => { i.onload = i.onerror = r; }))).then(() => setTimeout(() => window.print(), 60));
}
/* دورة الإصلاح: إنجاز عمل (أمر العمل) ← إرسال ← عودة واستلام ← الفاتورة */
function wcStages(w) {
  if (w.kind === 'workshop' || (!w.repair_event_id && (w.invoice_no || w.invoice_id))) {
    const st2 = [[T('إنجاز عمل'), true, w.no], [T('الفاتورة'), !!(w.invoice_no || w.invoice_id), w.invoice_no || T('بانتظار الفاتورة')], [T('بعد الإصلاح'), !!w.after_text, '']];
    return '<div class="chips">' + st2.map((x, i) => '<span class="chip' + (x[1] ? ' on' : '') + '">' + (x[1] ? '✓ ' : (i + 1) + '. ') + esc(x[0]) + (x[2] ? ' — ' + esc(x[2]) : '') + '</span>').join('<span class="muted">←</span>') + '</div>';
  }
  const st = [[T('إنجاز عمل'), true, w.no], [T('إرسال للإصلاح'), !!w.repair_event_id, w.repair_ref || ''],
    [T('عودة واستلام'), w.repair_status === 'returned' || w.repair_status === 'failed', w.repair_status === 'failed' ? T('غير قابلة للإصلاح') : ''],
    [T('الفاتورة'), !!(w.repair_event_id && w.repair_status === 'returned' && !w.awaiting_invoice && (w.invoice_no || w.invoice_id)), w.awaiting_invoice ? T('بانتظار الفاتورة') : (w.invoice_no || '')]];
  return '<div class="chips">' + st.map((x, i) => '<span class="chip' + (x[1] ? ' on' : '') + '">' + (x[1] ? '✓ ' : (i + 1) + '. ') + esc(x[0]) + (x[2] ? ' — ' + esc(x[2]) : '') + '</span>').join('<span class="muted">←</span>') + '</div>';
}
route('/wc/:id', async (q, id) => {
  const w = await GET('/api/wc/' + id), E = can('units_manage') && w.status === 'active';
  main().innerHTML = pageHead(T('إنجاز عمل') + ' ' + w.no + (w.title ? ' — ' + w.title : ''), w.status === 'cancelled' ? badge(T('ملغى'), 'bad') + ' ' + esc(w.notes) : T('أنشأه {0} في {1}', esc(w.created_by_name || ''), esc(w.created_at)),
    btn(T('طباعة بنموذج الشركة'), 'print', 'id="wd-p"', 'primary') +
    (E && !w.repair_event_id && w.kind !== 'workshop' && !w.invoice_no ? btn(T('إرسال القطعة للإصلاح'), 'wrench', 'id="wd-send"', 'primary') : '') +
    (E && !w.repair_event_id && !w.invoice_no && !w.invoice_id ? btn(T('إدخال الفاتورة'), 'inv', 'id="wd-winv"', 'primary') : '') +
    (E ? btn(T('حالة القطعة بعد الإصلاح'), 'edit', 'id="wd-after"') : '') +
    (E && w.repair_status === 'open' ? btn(T('استلام من الإصلاح'), 'check', 'id="wd-rcv"', 'primary') : '') +
    (E && w.awaiting_invoice ? btn(T('إدخال فاتورة الإصلاح'), 'inv', 'id="wd-ri"', 'primary') : '') + (E ? btn(T('تعديل'), 'edit', 'data-go="#/wc/' + w.id + '/edit"') + btn(T('إلغاء'), 'x', 'id="wd-c"', 'danger') : '')) +
    card(T('دورة الإصلاح'), wcStages(w)) +
    card('', infoGrid([[T('نوع العمل'), w.kind === 'workshop' ? T('إحضار ورشة للموقع') : T('إصلاح قطعة أو قطع')], [T('التاريخ'), w.date], [T('الآلية'), w.machine_code ? w.machine_code + ' — ' + TD(w.machine_type || '') : ''], [T('رقم الجنب / اللوحة'), w.side_no],
      [T('عداد ساعات العمل'), w.hour_meter == null ? '' : numf(w.hour_meter)], [T('الرقم التسلسلي S/N'), w.serials], [T('رقم طلب الإصلاح'), w.request_no],
      [T('جهة الإصلاح'), w.supplier || w.vendor_name], [T('رقم الفاتورة'), w.invoice_no], COSTS() && [T('كلفة الإصلاح'), money(w.cost)], w.unit_id && [T('القطعة'), '<a href="#/units/' + w.unit_id + '">' + esc(w.unit_no || '') + '</a>', true]])) +
    card(w.kind === 'workshop' ? T('العمل المطلوب من الورشة') : T('القطعة أو القطع أو المواد'), '<div class="pre">' + esc(w.materials) + '</div>') +
    '<div class="doc-grid">' + ['قبل', 'بعد'].map(k => card(k === 'قبل' ? T('سبب الإرسال / وصف العطل') : T('حالة القطعة بعد الإصلاح'), '<div class="pre">' + esc((k === 'قبل' ? w.before_text : w.after_text) || '—') + '</div><div class="wc-ph" data-k="' + k + '"></div>',
      E ? btn(T('كاميرا'), 'cam', 'data-cam="' + k + '"', 'sm') + btn(T('صورة من ملف'), 'up', 'data-file="' + k + '"', 'sm') : '')).join('') + '</div>' +
    card(T('فاتورة الإصلاح ومرفقاتها'), (w.invoice_id ? '<div class="muted small" style="margin-bottom:6px"><a href="#/invoices/' + w.invoice_id + '">' + T('فتح الفاتورة {0}', esc(w.inv_no || w.invoice_no)) + '</a></div>' : '') + '<div id="wd-inv"></div><div id="wd-att" style="margin-top:8px"></div>');
  const drawPh = () => ['قبل', 'بعد'].forEach(k => { const el = $('.wc-ph[data-k="' + k + '"]'); const ims = w.attachments.filter(a => /^image\//.test(a.mime || '') && a.filename.indexOf(k) === 0);
    el.innerHTML = ims.length ? ims.map(a => '<span class="th"><a href="/api/attachments/' + a.id + '/file" target="_blank"><img src="/api/attachments/' + a.id + '/file" alt=""></a>' + (E ? '<button class="x" data-del="' + a.id + '" title="' + T('حذف') + '">×</button>' : '') + '</span>').join('') : '<div class="muted small">' + T('لا توجد صور') + '</div>';
    $$('[data-del]', el).forEach(b => b.onclick = async () => { if (!await confirmBox(T('حذف الصورة؟'), { danger: true })) return; await DEL('/api/attachments/' + b.dataset.del); w.attachments = w.attachments.filter(a => String(a.id) !== b.dataset.del); drawPh(); }); });
  drawPh();
  const up = async (k, capture) => { const f = await pickFile('image/*', capture); if (!f) return; const small = await shrinkImage(f);
    try { const name = k + ' — ' + w.no + ' — ' + (w.attachments.length + 1) + '.jpg'; await POST('/api/attachments', { entity: 'wc', entity_id: w.id, filename: name, data: small || await fileToB64(f) }); w.attachments = (await GET('/api/wc/' + w.id)).attachments; drawPh(); toast(T('تمت إضافة الصورة')); } catch (e) { toastErr(e); } };
  $$('[data-cam]').forEach(b => b.onclick = () => up(b.dataset.cam, 'environment')); $$('[data-file]').forEach(b => b.onclick = () => up(b.dataset.file));
  $('#wd-inv').innerHTML = w.invoice_attachments.length ? '<div class="chips">' + w.invoice_attachments.map(a => '<a class="chip" target="_blank" href="/api/attachments/' + a.id + '/file">' + icon('doc', 14) + ' ' + esc(a.filename) + '</a>').join('') + '</div>' : '';
  attachmentsBox($('#wd-att'), 'wc', w.id, E);
  $('#wd-p').onclick = () => printWC(w);
  if ($('#wd-winv')) $('#wd-winv').onclick = async () => {
    const sups = await GET('/api/suppliers');
    const r = await formModal({ title: T('فاتورة إنجاز العمل {0}', w.no), fields: [
      { key: 'supplier_id', label: T('جهة الإصلاح / الورشة'), type: 'select', options: [{ v: '', l: '—' }].concat(sups.map(x => ({ v: x.id, l: x.name }))), def: w.supplier_id || '' },
      { key: 'invoice_no', label: T('رقم الفاتورة'), required: true, ltr: true }, { key: 'date', label: T('تاريخ الفاتورة'), type: 'date', def: todayStr() },
      { key: 'cost', label: T('قيمة الفاتورة (قبل الضريبة)'), type: 'number', required: true }], onSubmit: d => POST('/api/wc/' + w.id + '/invoice', d) });
    if (r) { toast(T('حُفظت الفاتورة')); navigate(); if (r.invoice_id && can('invoices_manage')) { const h0 = location.hash; setTimeout(() => { if (location.hash === h0) invoiceImageModal(r.invoice_id); }, 900); } }
  };
  $('#wd-after').onclick = async () => {
    const r = await formModal({ title: T('حالة القطعة بعد الإصلاح'), fields: [{ key: 'after_text', label: T('مثلاً: تركّبت وعملت جيداً، أو وصف المشكلة التي ظهرت'), type: 'textarea', span: 'all', def: w.after_text || '' }],
      onSubmit: d => POST('/api/wc/' + w.id + '/after', d) });
    if (r) { toast(T('تم الحفظ')); navigate(); }
  };
  if ($('#wd-rcv')) $('#wd-rcv').onclick = () => receiveRepair({ id: w.repair_event_id, ref_no: w.repair_ref, job_no: w.no });
  if ($('#wd-ri')) $('#wd-ri').onclick = () => repairInvoiceModal({ id: w.repair_event_id, ref_no: w.repair_ref });
  if ($('#wd-send')) $('#wd-send').onclick = async () => {
    const [us, sups] = await Promise.all([GET('/api/units' + qs({ kind: 'part', status: 'in_stock', limit: 2000 })), GET('/api/suppliers')]);
    if (!us.length) { toast(T('لا توجد قطع مستعملة في المستودع. سجّل القطعة أولاً من «القطع المستعملة» ثم أرسلها.'), 'err'); return; }
    const r = await formModal({ title: T('إرسال القطعة للإصلاح — {0}', w.no), fields: [
      { key: 'unit', label: T('القطعة'), type: 'select', required: true, options: [{ v: '', l: '—' }].concat(us.map(u => ({ v: u.id, l: [u.no, u.part_no, u.description, u.serial_no && ('S/N ' + u.serial_no)].filter(Boolean).join(' — ') }))) },
      { key: 'supplier_id', label: T('جهة الإصلاح / الورشة'), type: 'select', options: [{ v: '', l: '—' }].concat(sups.map(x => ({ v: x.id, l: x.name }))), def: w.supplier_id || '' },
      { key: 'vendor_name', label: T('أو اسم ورشة غير مسجلة'), def: w.supplier_id ? '' : w.vendor_name }, { key: 'date', label: T('تاريخ الإرسال'), type: 'date', def: todayStr() },
      { key: 'expected_date', label: T('تاريخ العودة المتوقع'), type: 'date' }, { key: 'reason', label: T('المطلوب إصلاحه'), required: true, span: 'all', def: w.before_text || w.materials }],
      onSubmit: d => POST('/api/units/' + d.unit + '/repair', Object.assign({}, d, { wc_id: w.id, job_no: w.no })) });
    if (r) { toast(T('أُرسلت القطعة للإصلاح ({0})', r.ref_no)); navigate(); }
  };
  if ($('#wd-c')) $('#wd-c').onclick = async () => { const r = await confirmBox(T('إلغاء إنجاز العمل؟ يبقى في الأرشيف بحالة «ملغى».'), { input: T('سبب الإلغاء'), danger: true }); if (!r) return; try { await POST('/api/wc/' + w.id + '/cancel', { reason: r }); navigate(); } catch (e) { toastErr(e); } };
}, ['units_view', 'units_manage']);

/* ------------------------------------------------ سجل صرف الآلية (أرشيف مركز الكلفة) */
route('/costs/log', async q => {
  const C = COSTS();
  main().innerHTML = pageHead(T('سجل صرف الآلية'), T('كل ما صُرف للآلية وما أُرجع منها، بالتاريخ، مع الرصيد التراكمي للكلفة')) +
    '<div class="filters card" style="padding:10px 14px"><div class="fld span2"><label>' + T('الآلية') + '</label><div id="ml-m"></div></div><div class="fld"><label>' + T('من تاريخ') + '</label><input type="date" id="ml-f"></div><div class="fld"><label>' + T('إلى تاريخ') + '</label><input type="date" id="ml-t"></div></div><div id="ml-out"><div class="empty-state">' + T('اختر الآلية لعرض سجلها') + '</div></div>';
  let mach = null;
  const load = async () => {
    if (!mach) return;
    const r = await GET('/api/machines/' + mach.id + '/log' + qs({ from: $('#ml-f').value, to: $('#ml-t').value }));
    const cols = [{ key: 'date', label: T('التاريخ') }, { key: 'no', label: T('السند'), cls: 'pn' }, { label: T('النوع'), html: x => vtb(x.type), xget: x => vtl(x.type) }, { key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'item_name', label: T('الصنف') },
      { key: 'qty', label: T('الكمية'), type: 'qty' }, { key: 'net', label: T('الكلفة'), type: 'money' }, { key: 'running', label: T('التراكمي'), type: 'money' }, { key: 'issued_by', label: T('من صرفها') }, { key: 'receiver_name', label: T('المستلم') }, { key: 'reason', label: T('السبب') }].filter(c => C || c.type !== 'money');
    $('#ml-out').innerHTML = card(r.code + ' — ' + TD(r.type || '') + ' ' + (r.model || '') + (C ? ' — ' + T('الإجمالي') + ': ' + money(r.total) : ''), '<div id="ml-tb"></div>', btn(T('طباعة'), 'print', 'id="ml-p"', 'sm primary') + (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="ml-x"', 'sm') : ''), true) +
      (r.repairs.length && C ? card(T('إصلاحات قطع هذه الآلية'), '<div id="ml-r"></div>', '', true) : '');
    renderTable($('#ml-tb'), cols, r.rows, { onRow: x => go('#/vouchers/' + x.voucher_id), empty: T('لا يوجد صرف لهذه الآلية في الفترة') });
    if ($('#ml-r')) renderTable($('#ml-r'), [{ key: 'date', label: T('تاريخ العودة') }, { key: 'ref_no', label: T('رقم الإصلاح'), cls: 'pn' }, { key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'name', label: T('الصنف') }, { key: 'vendor_name', label: T('جهة الإصلاح') }, { key: 'cost', label: T('الكلفة'), type: 'money' }], r.repairs);
    $('#ml-p').onclick = () => printDoc(T('سجل صرف الآلية'), r.code, pInfo([[T('الآلية'), r.code + ' — ' + TD(r.type || '')], [T('الفترة'), periodLabel($('#ml-f').value, $('#ml-t').value)]]) + pTable(cols, r.rows, C ? { net: r.total } : null) + signersHTML(App.user.full_name));
    if ($('#ml-x')) $('#ml-x').onclick = () => exportRows(T('سجل صرف الآلية') + ' ' + r.code, periodLabel($('#ml-f').value, $('#ml-t').value), cols, r.rows);
  };
  pickerField($('#ml-m'), 'machines', { ph: T('رقم الآلية أو اللوحة…'), onChange: m => { mach = m; load(); } });
  ['#ml-f', '#ml-t'].forEach(s => $(s).onchange = load);
  if (q.m) { try { const ms = await GET('/api/machines' + qs({ q: q.m, limit: 1 })); if (ms[0]) { mach = ms[0]; pickerField($('#ml-m'), 'machines', { value: mach, onChange: m => { mach = m; load(); } }); load(); } } catch (e) { } }
}, ['machines_view', 'reports', 'costs_view']);

/* ------------------------------------------------ ترقيم المستندات */
route('/numbering', async () => {
  const r = await GET('/api/numbering');
  const RS = { year: 'يبدأ من 1 كل سنة', month: 'يبدأ من 1 كل شهر', never: 'تسلسل مستمر' };
  main().innerHTML = pageHead(T('ترقيم المستندات'), T('صيغة رقم كل مستند وطريقة تسلسله — لمدير النظام فقط')) +
    card(T('الرموز المتاحة في الصيغة'), '<div class="chips"><span class="chip"><b class="ltr">{YYYY}</b> ' + T('السنة كاملة') + '</span><span class="chip"><b class="ltr">{YY}</b> ' + T('آخر رقمين من السنة') + '</span><span class="chip"><b class="ltr">{MM}</b> ' + T('الشهر') + '</span><span class="chip"><b class="ltr">{N4}</b> ' + T('الرقم التسلسلي بعدد خانات (من {N} إلى {N8})') + '</span></div><div class="hint" style="margin-top:6px">' + T('مثال: PR{YY}{MM}{N2} ← PR261201. تغيير الصيغة لا يغيّر أرقام المستندات القديمة. «الرقم التالي» يُطبّق على الفترة الحالية.') + '</div>') +
    card(T('المستندات'), '<div class="tbl-wrap"><table class="tbl" id="nm-t"><thead><tr><th>' + T('المستند') + '</th><th>' + T('الصيغة') + '</th><th>' + T('التسلسل') + '</th><th>' + T('الرقم التالي') + '</th><th>' + T('معاينة') + '</th></tr></thead><tbody>' +
      r.items.map(x => '<tr data-k="' + x.kind + '"><td><b>' + esc(T(x.label)) + '</b></td><td><input type="text" class="ltr" data-f="pattern" value="' + esc(x.pattern) + '" style="min-width:170px"></td><td><select data-f="reset">' + Object.keys(RS).map(k => '<option value="' + k + '"' + (k === x.reset ? ' selected' : '') + '>' + T(RS[k]) + '</option>').join('') + '</select></td>' +
        '<td><input type="number" min="1" step="1" data-f="next" value="' + x.next + '" style="width:90px"></td><td class="pn ltr" data-pv>' + esc(x.preview) + '</td></tr>').join('') + '</tbody></table></div><div class="err" id="nm-e"></div>' +
      '<div style="margin-top:10px">' + btn(T('حفظ الترقيم'), 'check', 'id="nm-s"', 'primary') + '</div>', '', false);
  const pv = tr => { const p = $('[data-f=pattern]', tr).value, n = Number($('[data-f=next]', tr).value || 1), d = todayStr();
    $('[data-pv]', tr).textContent = p.replace(/\{(YYYY|YY|MM|N[1-8]?)\}/g, (m, t) => t === 'YYYY' ? d.slice(0, 4) : t === 'YY' ? d.slice(2, 4) : t === 'MM' ? d.slice(5, 7) : String(n).padStart(Number(t.slice(1) || 1), '0')); };
  const orig = {}; r.items.forEach(x => orig[x.kind] = x);
  $$('#nm-t tr[data-k]').forEach(tr => $$('input,select', tr).forEach(i => i.oninput = i.onchange = () => pv(tr)));
  $('#nm-s').onclick = async () => {
    const items = $$('#nm-t tr[data-k]').map(tr => { const k = tr.dataset.k, o = orig[k], it = { kind: k, pattern: $('[data-f=pattern]', tr).value.trim(), reset: $('[data-f=reset]', tr).value }; const n = $('[data-f=next]', tr).value; if (String(n) !== String(o.next)) it.next = n; return it; });
    try { await PUT('/api/numbering', { items }); toast(T('تم حفظ الترقيم')); navigate(); } catch (e) { $('#nm-e').textContent = trErr(e.message); }
  };
}, 'admin');
