/* ================================================ أدوات القطع الأرضية (GET): الأظافر، بتات الحفر، الشفرات والقرون — عمر كل طقم بالساعات وكلفته */
let GET_META = null;
async function getMeta() { if (!GET_META) GET_META = await GET('/api/get/meta'); return GET_META; }
const GW = () => can('issue_create', 'wo_manage', 'machines_manage', 'units_manage');
const GK_TONE = { teeth: 'brand', bit: 'info', dozer_edge: 'warn', grader_edge: 'ok', end_bit: '' };
const hrs = v => v == null ? '—' : numf(Math.round(v)) + ' ' + T('ساعة');

function getTabs(cur, kind) {
  return '<div class="filters card" style="padding:10px 14px"><div class="seg" id="gt-v">' + [['active', 'المركّب حالياً'], ['history', 'السجل'], ['analysis', 'التحليل والمقارنة']]
    .map(x => '<button data-v="' + x[0] + '"' + (x[0] === cur ? ' class="on"' : '') + '>' + T(x[1]) + '</button>').join('') + '</div>' +
    '<div class="chips" id="gt-k"><button class="chip' + (!kind ? ' on' : '') + '" data-k="">' + T('الكل') + '</button>' +
    Object.entries(GET_META.short).map(([k, l]) => '<button class="chip' + (k === kind ? ' on' : '') + '" data-k="' + k + '">' + T(l) + '</button>').join('') + '</div></div>';
}

route('/get', async q => {
  await getMeta();
  let view = q.view || 'active', kind = q.kind || '';
  main().innerHTML = pageHead(T('أدوات القطع الأرضية (GET)'), T('الأظافر وبتات الحفر وشفرات البلدوزر والجريدر وقرونها: عداد كل تركيب ونوعه ومورده، وعمره بالساعات وكلفته لكل ساعة'),
    (GW() ? btn(T('تسجيل تركيب'), 'plus', 'id="gt-new"', 'primary') : '')) + '<div id="gt-tabs"></div><div id="gt-out"></div>';
  const draw = async () => {
    $('#gt-tabs').innerHTML = getTabs(view, kind);
    $$('#gt-v button').forEach(b => b.onclick = () => { view = b.dataset.v; draw(); });
    $$('#gt-k .chip').forEach(b => b.onclick = () => { kind = b.dataset.k; draw(); });
    history.replaceState(null, '', '#/get' + qs({ view: view === 'active' ? '' : view, kind }));
    if (view === 'active') return getActive(kind, draw);
    if (view === 'history') return getHistory(kind, draw);
    return getAnalysis(kind);
  };
  if ($('#gt-new')) $('#gt-new').onclick = () => getInstallForm({ kind }, draw);
  await draw();
}, ['items_view', 'machines_view', 'wo_view', 'units_view']);

async function getActive(kind, reload) {
  const rows = await GET('/api/get/active' + qs({ kind }));
  const C = COSTS(), al = rows.filter(r => r.alert);
  const cols = [{ key: 'code', label: T('الآلية'), cls: 'pn' }, { label: T('النوع'), html: r => badge(T(GET_META.short[r.kind]), GK_TONE[r.kind]), xget: r => T(GET_META.short[r.kind]) },
    { label: T('الصنف'), html: r => '<b class="ltr">' + esc(r.part_no) + '</b> ' + esc(r.description) + (r.brand ? ' <span class="muted small">' + esc(r.brand) + '</span>' : ''), xget: r => r.part_no + ' ' + r.description },
    { key: 'supplier', label: T('المورد') }, { key: 'qty', label: T('الكمية'), type: 'qty' }, { key: 'install_date', label: T('تاريخ التركيب') }, { key: 'install_hm', label: T('عداد التركيب'), type: 'num' },
    { key: 'running', label: T('ساعات العمل حتى الآن'), type: 'num' }, { key: 'avg_life', label: T('متوسط العمر السابق'), type: 'num' },
    { label: T('من العمر'), html: r => r.pct == null ? '—' : '<div class="bar-cell"><div class="bar"><i style="width:' + Math.min(100, r.pct) + '%;background:' + (r.pct >= 90 ? 'var(--bad)' : r.pct >= 70 ? 'var(--warn)' : 'var(--ok)') + '"></i></div><b class="' + (r.pct >= 90 ? 'bad-ink' : '') + '">' + r.pct + '%</b></div>', xget: r => r.pct },
    { label: T('قُلبت'), get: r => r.flips ? T('{0} مرة', r.flips) : '' }, { key: 'total_cost', label: T('الكلفة'), type: 'money' }].filter(c => C || c.type !== 'money');
  if (GW()) cols.push({ label: '', html: r => '<span class="no-print" style="white-space:nowrap">' + btn(T('فك'), 'x', 'data-rm="' + r.id + '"', 'sm') + (['dozer_edge', 'grader_edge', 'end_bit'].includes(r.kind) ? ' ' + btn(T('قلب'), 'ret', 'data-fl="' + r.id + '"', 'sm') : '') + '</span>' });
  $('#gt-out').innerHTML = (al.length ? '<div class="alert warn">' + icon('alert', 16) + ' ' + T('{0} طقم تجاوز 90% من متوسط عمره — جهّز البديل قبل أن تتلف القاعدة أو حافة القادوس', al.length) + '</div>' : '') +
    card(T('الأطقم المركّبة الآن ({0})', rows.length), '<div id="gt-t"></div>', can('export') ? btn(T('تصدير Excel'), 'dl', 'id="gt-x"', 'sm') : '', true) +
    '<div class="tbl-hint">' + T('«من العمر» = ساعات عمل الطقم الحالي ÷ متوسط عمر الأطقم المفكوكة لنفس النوع على نفس موديل الآلية.') + '</div>';
  renderTable($('#gt-t'), cols, rows, { empty: T('لا توجد أطقم مركّبة مسجلة') });
  $$('#gt-t [data-rm]').forEach(b => b.onclick = e => { e.stopPropagation(); getRemoveForm(rows.find(r => r.id == b.dataset.rm), reload); });
  $$('#gt-t [data-fl]').forEach(b => b.onclick = e => { e.stopPropagation(); getFlipForm(rows.find(r => r.id == b.dataset.fl), reload); });
  if ($('#gt-x')) $('#gt-x').onclick = () => exportRows(T('أدوات القطع المركّبة'), todayStr(), cols.filter(c => c.label), rows);
}

async function getHistory(kind, reload) {
  const rows = await GET('/api/get/history' + qs({ kind })), C = COSTS();
  const cols = [{ key: 'install_date', label: T('تاريخ التركيب') }, { key: 'code', label: T('الآلية'), cls: 'pn' }, { label: T('النوع'), get: r => T(GET_META.short[r.kind]) + (r.full_set ? '' : ' — ' + T('استبدال جزئي')) },
    { key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'brand', label: T('الماركة') }, { key: 'supplier', label: T('المورد') }, { key: 'qty', label: T('الكمية'), type: 'qty' },
    { key: 'install_hm', label: T('عداد التركيب'), type: 'num' }, { key: 'remove_hm', label: T('عداد الفك'), type: 'num' }, { label: T('العمر (ساعة)'), get: r => r.status === 'installed' ? T('مركّب — {0}', numf(r.running || 0)) : numf(r.life_hours), xget: r => r.life_hours },
    { key: 'meters', label: T('أمتار محفورة'), type: 'num' }, { key: 'remove_reason', label: T('سبب الفك') }, { key: 'total_cost', label: T('الكلفة'), type: 'money' }, { key: 'cost_per_hour', label: T('الكلفة / ساعة'), type: 'money' },
    { label: T('السند'), html: r => r.voucher_id ? '<a href="#/vouchers/' + r.voucher_id + '" class="ltr">' + esc(r.voucher_no) + '</a>' : '—', xget: r => r.voucher_no }].filter(c => C || c.type !== 'money');
  if (can('machines_manage', 'wo_manage')) cols.push({ label: '', html: r => '<span class="no-print">' + btn(T('تعديل'), 'edit', 'data-ed="' + r.id + '"', 'sm') + '</span>' });
  $('#gt-out').innerHTML = card(T('سجل التركيب والفك ({0})', rows.length), '<div id="gt-t"></div>', btn(T('طباعة'), 'print', 'id="gt-p"', 'sm') + (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="gt-x"', 'sm') : ''), true);
  renderTable($('#gt-t'), cols, rows, { empty: T('لا يوجد سجل') });
  $$('#gt-t [data-ed]').forEach(b => b.onclick = e => { e.stopPropagation(); getEditForm(rows.find(r => r.id == b.dataset.ed), reload); });
  const pc = cols.filter(c => c.label);
  $('#gt-p').onclick = () => printDoc(T('سجل أدوات القطع الأرضية'), kind ? T(GET_META.kinds[kind]) : '', pTable(pc, rows));
  if ($('#gt-x')) $('#gt-x').onclick = () => exportRows(T('سجل أدوات القطع الأرضية'), todayStr(), pc, rows);
}

async function getAnalysis(kind) {
  const a = await GET('/api/get/analysis' + qs({ kind })), C = COSTS(), t = a.summary;
  const mk = keyLabel => [{ label: T('النوع'), get: r => T(GET_META.short[r.kind]) }, { key: 'key', label: T(keyLabel), cls: 'pn' }, { key: 'sets', label: T('أطقم منتهية'), type: 'num' },
    { key: 'avg_life', label: T('متوسط العمر (ساعة)'), type: 'num' }, { label: T('أقل / أعلى'), get: r => numf(r.min) + ' / ' + numf(r.max) }, { key: 'avg_meters', label: T('متوسط الأمتار'), type: 'num' },
    { key: 'avg_cost', label: T('متوسط كلفة الطقم'), type: 'money' }, { key: 'cost_per_hour', label: T('الكلفة / ساعة'), type: 'money' }, { key: 'cost_per_meter', label: T('الكلفة / متر'), type: 'money' },
    { key: 'breaks', label: T('كسر / سقوط'), type: 'num' }].filter(c => C || c.type !== 'money');
  const tabs = [['part', 'حسب رقم القطعة', 'رقم القطعة'], ['brand', 'حسب الماركة', 'الماركة'], ['supplier', 'حسب المورد', 'المورد'], ['model', 'حسب موديل الآلية', 'الموديل'], ['site', 'حسب الموقع (الخام)', 'الموقع'], ['machine', 'حسب الآلية', 'الآلية']];
  let cur = 'brand';
  $('#gt-out').innerHTML = '<div class="kpis">' + kpi(T('أطقم منتهية في التحليل'), numf(t.sets)) + kpi(T('مجموع ساعات العمل'), numf(Math.round(t.life))) +
    (C ? kpi(T('الكلفة الكلية'), money(t.cost), '', 'brand') + kpi(T('متوسط الكلفة / ساعة'), money(t.cost_per_hour)) : '') + '</div>' +
    '<div class="filters card" style="padding:10px 14px"><div class="seg" id="ga-g">' + tabs.map(x => '<button data-g="' + x[0] + '"' + (x[0] === cur ? ' class="on"' : '') + '>' + T(x[1]) + '</button>').join('') + '</div></div>' +
    card(T('مقارنة الأعمار والكلف'), '<div id="ga-t"></div>', btn(T('طباعة'), 'print', 'id="ga-p"', 'sm') + (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="ga-x"', 'sm') : ''), true) +
    '<div class="tbl-hint">' + T('تُحسب من الأطقم الكاملة المفكوكة فقط. الكلفة تشمل الاستبدالات الجزئية والبراغي والمسامير المصروفة معها. قارن الموردين بالكلفة لكل ساعة (أو لكل متر للبتات) لا بسعر الشراء.') + '</div>';
  const show = () => { const tb = tabs.find(x => x[0] === cur); renderTable($('#ga-t'), mk(tb[2]), a[cur], { empty: T('لا توجد أطقم منتهية بعد — يظهر التحليل بعد أول استبدال') }); };
  $$('#ga-g button').forEach(b => b.onclick = () => { cur = b.dataset.g; $$('#ga-g button').forEach(x => x.classList.toggle('on', x === b)); show(); });
  $('#ga-p').onclick = () => { const tb = tabs.find(x => x[0] === cur); printDoc(T('تحليل أدوات القطع الأرضية') + ' — ' + T(tb[1]), '', pTable(mk(tb[2]), a[cur])); };
  if ($('#ga-x')) $('#ga-x').onclick = () => { const tb = tabs.find(x => x[0] === cur); exportRows(T('تحليل أدوات القطع الأرضية'), T(tb[1]), mk(tb[2]), a[cur]); };
  show();
}

function getKindSelect(id, v) { return '<select id="' + id + '">' + Object.entries(GET_META.kinds).map(([k, l]) => '<option value="' + k + '"' + (k === v ? ' selected' : '') + '>' + T(l) + '</option>').join('') + '</select>'; }

async function getInstallForm(pre, done) {
  await getMeta(); pre = pre || {};
  modal({ title: T('تسجيل تركيب أداة قطع'), size: 'lg', body:
    '<div class="form-grid"><div class="fld span2"><label>' + T('الآلية') + ' *</label><div id="gi-m"></div></div><div class="fld"><label>' + T('النوع') + ' *</label>' + getKindSelect('gi-k', pre.kind || 'teeth') + '</div>' +
    '<div class="fld"><label>' + T('التاريخ') + '</label><input type="date" id="gi-d" value="' + todayStr() + '"></div><div class="fld"><label>' + T('عداد الآلية عند التركيب') + ' *</label><input type="number" id="gi-h" min="0"></div>' +
    '<div class="fld span2"><label>' + T('الصنف من المستودع (اختياري)') + '</label><div id="gi-i"></div></div><div class="fld"><label>' + T('رقم القطعة') + '</label><input id="gi-pn"></div>' +
    '<div class="fld"><label>' + T('الماركة / النوع') + '</label><input id="gi-b" placeholder="' + T('مثال: Caterpillar, ESCO, Sandvik') + '"></div><div class="fld"><label>' + T('المورد') + '</label><input id="gi-s"></div>' +
    '<div class="fld"><label>' + T('الكمية') + '</label><input type="number" id="gi-q" value="1" min="0" step="any"></div><div class="fld"><label>' + T('الكلفة') + '</label><input type="number" id="gi-c" min="0" step="any"></div>' +
    '<div class="fld span2"><label class="chk"><input type="checkbox" id="gi-f" checked> ' + T('طقم كامل (يُغلق الطقم السابق من نفس النوع تلقائياً بهذا العداد)') + '</label><div class="hint">' + T('ألغِ التحديد عند تبديل حبات قليلة من الأظافر — تُضاف لكلفة الطقم الحالي دون إغلاقه.') + '</div></div>' +
    '<div class="fld span-all"><label>' + T('ملاحظات') + '</label><input id="gi-n"></div></div><div class="err" id="gi-e"></div>',
    actions: [{ label: T('حفظ التركيب'), cls: 'primary', onClick: async (close, box) => {
      const m = mp.get(); if (!m) { $('#gi-e', box).textContent = T('اختر الآلية'); return; }
      const it = ip.get();
      try { await POST('/api/get/install', { machine_id: m.id, kind: $('#gi-k', box).value, date: $('#gi-d', box).value, hour_meter: $('#gi-h', box).value, item_id: it ? it.id : null,
        part_no: $('#gi-pn', box).value.trim(), brand: $('#gi-b', box).value.trim(), supplier: $('#gi-s', box).value.trim(), qty: $('#gi-q', box).value, cost: $('#gi-c', box).value || 0,
        full_set: $('#gi-f', box).checked ? 1 : 0, notes: $('#gi-n', box).value.trim() }); close(); toast(T('تم تسجيل التركيب')); done && done(); } catch (e) { $('#gi-e', box).textContent = trErr(e.message); }
    } }] });
  const box = $$('.overlay').pop();
  const mp = pickerField($('#gi-m', box), 'machines', { show: m => '<b class="ltr">' + esc(m.code) + '</b> ' + esc(TD(m.type)) + ' ' + esc(m.model || ''), onChange: m => { if (m) $('#gi-h', box).value = m.hour_meter || ''; } });
  const ip = pickerField($('#gi-i', box), 'items', { show: it => '<b class="ltr">' + esc(it.part_no) + '</b> ' + esc(itemName(it)), onChange: it => { if (it) { $('#gi-pn', box).value = it.part_no; if (!$('#gi-b', box).value) $('#gi-b', box).value = it.brand || ''; if (!$('#gi-c', box).value && it.avg_cost) $('#gi-c', box).value = (it.avg_cost * Number($('#gi-q', box).value || 1)).toFixed(3); } } });
}

function getRemoveForm(r, done) {
  modal({ title: T('فك {0} — {1}', T(GET_META.short[r.kind]), r.code), body:
    '<div class="form-grid"><div class="fld"><label>' + T('التاريخ') + '</label><input type="date" id="gr-d" value="' + todayStr() + '"></div><div class="fld"><label>' + T('عداد الآلية عند الفك') + ' *</label><input type="number" id="gr-h" value="' + (r.machine_hm || '') + '"></div>' +
    '<div class="fld"><label>' + T('سبب الفك') + '</label><select id="gr-r">' + GET_META.reasons.map(x => '<option>' + esc(T(x)) + '</option>').join('') + '</select></div>' +
    (r.kind === 'bit' ? '<div class="fld"><label>' + T('الأمتار المحفورة بهذا البت') + '</label><input type="number" id="gr-m" min="0"></div>' : '') +
    '<div class="fld span-all"><label>' + T('ملاحظات') + '</label><input id="gr-n"></div></div><div class="muted small">' + T('عداد التركيب: {0}', numf(r.install_hm)) + '</div><div class="err" id="gr-e"></div>',
    actions: [{ label: T('حفظ الفك'), cls: 'primary', onClick: async (close, box) => {
      try { await POST('/api/get/' + r.id + '/remove', { date: $('#gr-d', box).value, hour_meter: $('#gr-h', box).value, reason: GET_META.reasons[$('#gr-r', box).selectedIndex], meters: $('#gr-m', box) ? $('#gr-m', box).value : null, notes: $('#gr-n', box).value.trim() });
        close(); toast(T('تم تسجيل الفك')); done && done(); } catch (e) { $('#gr-e', box).textContent = trErr(e.message); }
    } }] });
}

function getFlipForm(r, done) {
  modal({ title: T('قلب {0} — {1}', T(GET_META.short[r.kind]), r.code), body:
    '<div class="form-grid"><div class="fld"><label>' + T('التاريخ') + '</label><input type="date" id="gf-d" value="' + todayStr() + '"></div><div class="fld"><label>' + T('عداد الآلية') + ' *</label><input type="number" id="gf-h" value="' + (r.machine_hm || '') + '"></div>' +
    '<div class="fld span-all"><label>' + T('ملاحظات') + '</label><input id="gf-n"></div></div><div class="hint">' + T('القلب لا يُنهي عمر الشفرة؛ يُسجَّل حتى لا يُقارن عمر شفرة مقلوبة بشفرة لم تُقلب.') + '</div><div class="err" id="gf-e"></div>',
    actions: [{ label: T('حفظ'), cls: 'primary', onClick: async (close, box) => {
      try { await POST('/api/get/' + r.id + '/flip', { date: $('#gf-d', box).value, hour_meter: $('#gf-h', box).value, notes: $('#gf-n', box).value.trim() }); close(); toast(T('تم التسجيل')); done && done(); } catch (e) { $('#gf-e', box).textContent = trErr(e.message); }
    } }] });
}

function getEditForm(r, done) {
  modal({ title: T('تعديل {0} — {1}', T(GET_META.short[r.kind]), r.code), body:
    '<div class="form-grid"><div class="fld"><label>' + T('تاريخ التركيب') + '</label><input type="date" id="ge-d" value="' + esc(r.install_date) + '"></div><div class="fld"><label>' + T('عداد التركيب') + '</label><input type="number" id="ge-h" value="' + (r.install_hm ?? '') + '"></div>' +
    (r.status === 'removed' ? '<div class="fld"><label>' + T('عداد الفك') + '</label><input type="number" id="ge-r" value="' + (r.remove_hm ?? '') + '"></div>' : '') +
    '<div class="fld"><label>' + T('الماركة / النوع') + '</label><input id="ge-b" value="' + esc(r.brand) + '"></div><div class="fld"><label>' + T('المورد') + '</label><input id="ge-s" value="' + esc(r.supplier) + '"></div>' +
    '<div class="fld"><label>' + T('الكمية') + '</label><input type="number" id="ge-q" value="' + r.qty + '"></div><div class="fld"><label>' + T('الكلفة') + '</label><input type="number" id="ge-c" value="' + (r.cost || 0) + '"></div>' +
    (r.kind === 'bit' ? '<div class="fld"><label>' + T('الأمتار المحفورة') + '</label><input type="number" id="ge-m" value="' + (r.meters ?? '') + '"></div>' : '') +
    '<div class="fld span-all"><label>' + T('ملاحظات') + '</label><input id="ge-n" value="' + esc(r.notes) + '"></div></div><div class="err" id="ge-e"></div>',
    actions: [{ label: T('إلغاء هذا التسجيل'), cls: 'danger', onClick: async close => { if (await confirmBox(T('إلغاء تسجيل هذا التركيب؟ يُعاد فتح الطقم السابق إن كان هذا التركيب قد أغلقه.'), { danger: true })) { try { await POST('/api/get/' + r.id + '/cancel', {}); close(); done && done(); } catch (e) { toast(trErr(e.message), 'bad'); } } } },
      { label: T('حفظ'), cls: 'primary', onClick: async (close, box) => {
        try { await PUT('/api/get/' + r.id, { install_date: $('#ge-d', box).value, install_hm: $('#ge-h', box).value, remove_hm: $('#ge-r', box) ? $('#ge-r', box).value : null, brand: $('#ge-b', box).value.trim(), supplier: $('#ge-s', box).value.trim(),
          qty: $('#ge-q', box).value, cost: $('#ge-c', box).value || 0, meters: $('#ge-m', box) ? $('#ge-m', box).value || null : null, notes: $('#ge-n', box).value.trim() }); close(); toast(T('تم الحفظ')); done && done(); } catch (e) { $('#ge-e', box).textContent = trErr(e.message); }
      } }] });
}

/* بعد سند إخراج فيه أدوات قطع لآلية: نافذة تسجيل التركيب بعداد السند */
async function getFromVoucher(v, auto) {
  if (v.type !== 'OUT' || !v.machine_id || v.status !== 'posted' || !GW()) return;
  const s = await GET('/api/get/from-voucher/' + v.id); if (!s.rows || !s.rows.length) return;
  await getMeta();
  const host = $('#vd-get'); if (host) host.innerHTML = '<div class="alert info no-print">' + icon('alert', 16) + ' ' + T('هذا السند فيه أدوات قطع أرضية لم يُسجَّل تركيبها بعد.') + ' ' + btn(T('تسجيل التركيب'), 'check', 'id="vd-get-b"', 'sm primary') + '</div>';
  const open = () => modal({ title: T('تسجيل تركيب أدوات القطع — {0}', s.code), size: 'lg', body:
    '<p class="muted">' + T('من السند {0}. عداد التركيب يؤخذ من السند ويمكن تعديله. الطقم الكامل يُغلق الطقم السابق من نفس النوع ويُحسب عمره.', '<b class="ltr">' + esc(s.voucher_no) + '</b>') + '</p>' +
    '<div class="form-grid"><div class="fld"><label>' + T('عداد الآلية عند التركيب') + ' *</label><input type="number" id="gv-h" value="' + (s.hour_meter ?? '') + '"></div></div>' +
    '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>' + T('الصنف') + '</th><th>' + T('النوع') + '</th><th>' + T('الكمية') + '</th><th>' + T('الماركة / النوع') + '</th><th>' + T('المورد') + '</th><th>' + T('طقم كامل') + '</th></tr></thead><tbody>' +
    s.rows.map((r, i) => '<tr data-i="' + i + '"><td><b class="ltr">' + esc(r.part_no) + '</b> ' + esc(r.description) + (r.hardware_cost ? '<div class="muted small">' + T('+ براغي ومسامير السند') + '</div>' : '') + '</td><td>' + getKindSelect('gv-k' + i, r.kind) + '</td><td class="num">' + numf(r.qty) + '</td>' +
      '<td><input data-b value="' + esc(r.brand) + '"></td><td><input data-s value="' + esc(r.supplier) + '"></td><td><input type="checkbox" data-f' + (r.full_set ? ' checked' : '') + '></td></tr>').join('') + '</tbody></table></div><div class="err" id="gv-e"></div>',
    actions: [{ label: T('لاحقاً'), onClick: close => close() }, { label: T('حفظ التركيب'), cls: 'primary', onClick: async (close, box) => {
      const hm = $('#gv-h', box).value;
      const rows = s.rows.map((r, i) => { const tr = $('tr[data-i="' + i + '"]', box); return Object.assign({}, r, { kind: $('#gv-k' + i, box).value, brand: $('[data-b]', tr).value.trim(), supplier: $('[data-s]', tr).value.trim(), full_set: $('[data-f]', tr).checked ? 1 : 0, hour_meter: hm }); });
      try { await POST('/api/get/from-voucher/' + v.id, { rows }); close(); toast(T('تم تسجيل التركيب')); if (host) host.innerHTML = ''; } catch (e) { $('#gv-e', box).textContent = trErr(e.message); }
    } }] });
  if ($('#vd-get-b')) $('#vd-get-b').onclick = open;
  if (auto) open();
}
