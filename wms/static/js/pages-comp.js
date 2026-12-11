/* ================================================ المكونات الرئيسية (Major Components): المصفوفة، سجل الجزء، إدارة الأجزاء، الاستيراد، التحليل */
const CK_TONE = { failure: 'bad', overhaul: 'info', midlife: 'info', repair: 'warn', replace: 'brand', install: 'ok', removal: '', transfer: '', purchase: 'ok', inspection: '', last_change: '', note: '' };
let COMP_META = null;
async function compMeta(force) { if (!COMP_META || force) COMP_META = await GET('/api/comp/meta'); return COMP_META; }
const CE = () => can('machines_manage', 'wo_manage', 'units_manage'), CA = () => can('machines_manage');

route('/components', async q => {
  const meta = await compMeta(true);
  const avail = meta.classes.filter(c => c.machines > 0);
  let cls = q.class || (avail[0] || {}).key || 'dump_truck', view = q.view || 'matrix', filt = '';
  main().innerHTML = pageHead(T('المكونات الرئيسية'), T('آخر تغيير لكل جزء رئيسي بعداد الآلية، وسجل كامل لكل جزء: الأعطال والإصلاحات والأوفرهول والنقل ومكان التنفيذ'),
    (CA() ? btn(T('استيراد من Excel'), 'up', 'id="cm-imp"') + btn(T('إدارة الأجزاء'), 'edit', 'id="cm-parts"') : '') + btn(T('تصدير Excel'), 'dl', 'id="cm-x"')) +
    '<div class="chips" id="cm-cls">' + meta.classes.filter(c => c.machines || c.key === cls).map(c => '<button class="chip' + (c.key === cls ? ' on' : '') + '" data-c="' + c.key + '">' + T(c.label) + ' <span class="badge">' + c.machines + '</span></button>').join('') + '</div>' +
    (meta.unclassified.length && CA() ? '<div class="alert info" id="cm-unc"><b>' + T('آليات بدون فئة ({0}):', meta.unclassified.length) + '</b> ' + T('حدد فئة كل آلية لتظهر أجزاؤها.') + '<div class="cm-unc">' + meta.unclassified.map(m => '<label><b class="ltr">' + esc(m.code) + '</b> ' + esc(TD(m.type)) + ' <select data-m="' + m.id + '"><option value="">—</option>' + Object.keys(meta.class_labels).map(k => '<option value="' + k + '"' + (m.guess === k ? ' selected' : '') + '>' + T(meta.class_labels[k]) + '</option>').join('') + '</select></label>').join('') + '</div>' + btn(T('حفظ الفئات'), 'check', 'id="cm-unc-s"', 'sm primary') + '</div>' : '') +
    '<div class="filters card" style="padding:10px 14px"><div class="seg" id="cm-v"><button data-v="matrix"' + (view === 'matrix' ? ' class="on"' : '') + '>' + T('المصفوفة') + '</button><button data-v="analysis"' + (view === 'analysis' ? ' class="on"' : '') + '>' + T('التحليل') + '</button></div>' +
    '<div class="fld grow"><input type="search" id="cm-q" placeholder="' + T('فلترة الآليات: رقم الأسطول أو الموديل…') + '"></div><div class="cm-leg">' + ['failure', 'overhaul', 'repair', 'replace', 'install'].map(k => '<span class="badge ' + CK_TONE[k] + '">' + T(meta.kinds[k]) + '</span>').join('') + '</div></div><div id="cm-body"></div>';
  let data = null;
  const draw = () => {
    if (!data) return;
    const ms = data.machines.filter(m => !filt || (m.code + ' ' + m.model).toLowerCase().includes(filt));
    let h = '<div class="cm-wrap"><table class="cm-mx"><thead><tr><th class="pn">' + T('الجزء') + '</th>' + ms.map(m => '<th><a href="#/machines/' + m.id + '" class="ltr">' + esc(m.code) + '</a><div class="mini">' + esc(m.model || '') + '</div><div class="mini ltr" title="' + T('العداد الحالي') + '">' + numf(m.hour_meter) + (m.meter_replaced ? ' <span class="bad-ink" title="' + T('عداد مستبدل') + '">*</span>' : '') + '</div></th>').join('') + '</tr></thead><tbody>';
    data.part_names.forEach(p => {
      h += '<tr><th class="pn">' + esc(p) + '</th>' + ms.map(m => { const c = data.cells[m.id + '|' + p]; if (!c) return '<td class="na"></td>';
        return '<td class="cm-c ' + (c.kind ? 'k-' + c.kind : '') + '" data-id="' + c.id + '" title="' + esc((c.date || '') + ' ' + (c.vendor || '')) + '">' + (c.hm != null ? '<b class="ltr">' + numf(c.hm) + (c.meter_note === 'عداد مستبدل' ? '*' : '') + '</b>' : (c.events ? '<b>•</b>' : '<span class="add">+</span>')) +
          (c.vendor ? '<div class="v">' + esc(c.vendor) + '</div>' : '') + (c.events > 1 ? '<span class="n">' + c.events + '</span>' : '') + '</td>'; }).join('') + '</tr>';
    });
    $('#cm-body').innerHTML = (ms.length ? h + '</tbody></table></div><div class="tbl-hint">' + T('الرقم = عداد الآلية عند آخر تغيير للجزء. الرقم الصغير في الزاوية = عدد الأحداث المسجلة. اضغط أي خانة لفتح سجل الجزء وإضافة إصلاح.') + '</div>' : '<div class="empty-state">' + T('لا توجد آليات في هذه الفئة') + '</div>');
    $$('#cm-body .cm-c').forEach(td => td.onclick = () => compCard(Number(td.dataset.id), () => load()));
  };
  const load = async () => {
    if (view === 'analysis') {
      const a = await GET('/api/comp/analysis' + qs({ class: cls }));
      $('#cm-body').innerHTML = card(T('تحليل أجزاء {0}', T(meta.class_labels[cls])), '<div id="cm-an"></div>', '', true) + '<div class="tbl-hint">' + T('متوسط الساعات بين التغييرات يُحسب من فرق عداد الآلية بين تغييرين متتاليين لنفس الجزء، ويتحسن كلما اكتمل تسجيل الأحداث.') + '</div>';
      renderTable($('#cm-an'), [{ key: 'name', label: T('الجزء'), cls: 'pn' }, { key: 'events', label: T('الأحداث'), type: 'num' }, { key: 'failures', label: T('الأعطال'), type: 'num' }, { key: 'overhauls', label: T('أوفرهول'), type: 'num' },
        { key: 'avg_hours_between', label: T('متوسط الساعات بين التغييرات'), type: 'num' }, { key: 'samples', label: T('عدد الفترات المحسوبة'), type: 'num' }, { key: 'top_vendors', label: T('أكثر الجهات تنفيذاً') }, { key: 'cost', label: T('الكلفة المسجلة'), type: 'money' }], a, { empty: T('لا توجد أحداث') });
      return;
    }
    data = await GET('/api/comp/matrix' + qs({ class: cls })); draw();
  };
  $$('#cm-cls .chip').forEach(b => b.onclick = () => { cls = b.dataset.c; $$('#cm-cls .chip').forEach(x => x.classList.toggle('on', x === b)); load(); });
  $$('#cm-v button').forEach(b => b.onclick = () => { view = b.dataset.v; $$('#cm-v button').forEach(x => x.classList.toggle('on', x === b)); load(); });
  $('#cm-q').oninput = debounce(() => { filt = $('#cm-q').value.trim().toLowerCase(); draw(); }, 200);
  $('#cm-x').onclick = async () => { const d = data || await GET('/api/comp/matrix' + qs({ class: cls }));
    const cols = [{ key: 'part', label: T('الجزء') }].concat(d.machines.map(m => ({ label: m.code + ' (' + (m.model || '') + ')', get: r => { if (r.smu) return m.hour_meter + (m.meter_replaced ? '*' : ''); const c = d.cells[m.id + '|' + r.part]; return c && c.hm != null ? c.hm + (c.vendor ? ' — ' + c.vendor : '') : ''; } })));
    exportRows(T('المكونات الرئيسية') + ' — ' + T(meta.class_labels[cls]), todayStr(), cols, [{ part: 'SMU', smu: 1 }].concat(d.part_names.map(p => ({ part: p })))); };
  if ($('#cm-unc-s')) $('#cm-unc-s').onclick = async () => { for (const s of $$('#cm-unc select')) if (s.value) await POST('/api/comp/class', { machine_id: s.dataset.m, class: s.value }); toast(T('تم')); navigate(); };
  if ($('#cm-parts')) $('#cm-parts').onclick = () => compParts(cls, meta, () => load());
  if ($('#cm-imp')) $('#cm-imp').onclick = () => compImport();
  await load();
}, ['machines_view', 'wo_view', 'wo_manage', 'machines_manage', 'units_view', 'units_manage']);

/* ------------------------------------------------ سجل الجزء وإضافة الأحداث */
async function compCard(cid, onChange) {
  const meta = await compMeta(); let c = await GET('/api/comp/components/' + cid);
  const m = modal({ title: c.code + ' — ' + c.name, size: 'xl', body: '<div id="cc-b"></div>' });
  const draw = () => {
    const b = $('#cc-b', m.el);
    b.innerHTML = '<div class="cc-head">' + infoGrid([[T('الآلية'), c.code + ' — ' + TD(c.type || '') + ' ' + (c.model || '')], [T('عداد الآلية الحالي'), numf(c.hour_meter) + (c.meter_replaced ? ' (' + T('عداد مستبدل') + ')' : '')],
      [T('ساعات الجزء منذ آخر تغيير'), c.hours_since_change != null ? numf(c.hours_since_change) : '—'], [T('الرقم التسلسلي للجزء'), (CE() ? '<input type="text" id="cc-sn" class="ltr-in" value="' + esc(c.serial_no || '') + '" style="max-width:180px"> ' + btn(T('حفظ'), '', 'id="cc-sns"', 'sm') : esc(c.serial_no || '—')), true]]) + '</div>' +
      (CE() ? '<div class="cc-add card"><div class="hd"><h3>' + T('إضافة حدث / إصلاح') + '</h3></div><div class="bd">' + compForm(meta, {}) + '<div class="err" id="cc-e"></div>' + btn(T('حفظ الحدث'), 'check', 'id="cc-s"', 'primary') + '</div></div>' : '') +
      '<h4 style="margin:14px 0 6px">' + T('سجل الجزء ({0})', c.events.length) + ' ' + btn(T('طباعة السجل'), 'print', 'id="cc-p"', 'sm') + '</h4><div id="cc-t"></div>';
    const cols = [{ key: 'date', label: T('التاريخ') }, { key: 'machine_hm', label: T('عداد الآلية'), type: 'num' }, { label: T('ساعات منذ الحدث السابق'), get: e => e.hours_since_prev != null ? numf(e.hours_since_prev) : '' },
      { label: T('النوع'), html: e => badge(T(e.kind_label), CK_TONE[e.kind]), xget: e => T(e.kind_label) }, { label: T('الوصف'), html: e => esc(e.description) + (e.cause ? '<div class="mini">' + T('السبب') + ': ' + esc(e.cause) + '</div>' : '') + (e.source === 'import' ? ' <span class="badge" title="' + esc(e.raw || '') + '">' + T('مستورد') + '</span>' : ''), xget: e => e.description },
      { label: T('مكان الإصلاح / الجهة'), get: e => e.vendor || e.supplier || '' }, { key: 'from_to', label: T('نقل من / إلى') }, { key: 'part_serial', label: T('رقم الجزء'), cls: 'pn' }, { key: 'cost', label: T('الكلفة'), type: 'money' },
      { label: T('ملاحظات'), get: e => [e.status, e.meter_note, e.downtime_hours ? T('توقف {0} ساعة', numf(e.downtime_hours)) : '', e.invoice_no ? T('فاتورة') + ' ' + e.invoice_no : ''].filter(Boolean).join(' · ') },
      { label: '', html: e => CE() ? '<button class="btn ghost sm" data-ed="' + e.id + '">' + icon('edit', 14) + '</button>' + (CA() ? '<button class="btn ghost sm" data-dl="' + e.id + '">×</button>' : '') : '', export: false }];
    renderTable($('#cc-t', b), COSTS() ? cols : cols.filter(x => x.type !== 'money'), c.events, { empty: T('لا توجد أحداث مسجلة لهذا الجزء') });
    const reload = async () => { c = await GET('/api/comp/components/' + cid); draw(); if (onChange) onChange(); };
    if ($('#cc-s', b)) $('#cc-s', b).onclick = async () => { try { await POST('/api/comp/components/' + cid + '/events', compFormRead($('.cc-add', b))); toast(T('تم حفظ الحدث')); reload(); } catch (e) { $('#cc-e', b).textContent = trErr(e.message); } };
    if ($('#cc-sns', b)) $('#cc-sns', b).onclick = async () => { await PUT('/api/comp/components/' + cid + '/serial', { serial_no: $('#cc-sn', b).value.trim() }); toast(T('تم')); reload(); };
    $$('[data-dl]', b).forEach(x => x.onclick = async () => { if (!await confirmBox(T('حذف هذا الحدث من سجل الجزء؟'), { danger: true })) return; await DEL('/api/comp/events/' + x.dataset.dl); reload(); });
    $$('[data-ed]', b).forEach(x => x.onclick = () => { const e = c.events.find(y => String(y.id) === x.dataset.ed);
      modal({ title: T('تعديل الحدث'), size: 'lg', body: compForm(meta, e) + (e.raw ? '<details style="margin-top:8px"><summary>' + T('النص الأصلي من الشيت') + '</summary><div class="pre small">' + esc(e.raw) + '</div></details>' : '') + '<div class="err" id="ce-e"></div>',
        actions: [{ label: T('حفظ'), cls: 'primary', onClick: async (close, box) => { try { await PUT('/api/comp/events/' + e.id, compFormRead(box)); close(); reload(); } catch (er) { $('#ce-e', box).textContent = trErr(er.message); } } }] }); });
    $('#cc-p', b).onclick = () => printDoc(T('سجل جزء رئيسي'), c.code + ' — ' + c.name, pInfo([[T('الآلية'), c.code + ' ' + (c.model || '')], [T('الجزء'), c.name], [T('الرقم التسلسلي'), c.serial_no], [T('عداد الآلية الحالي'), numf(c.hour_meter)]]) + pTable(cols.filter(x => x.export !== false && x.type !== 'money'), c.events));
  };
  draw();
}
function compForm(meta, e) {
  e = e || {};
  return '<div class="form-grid g4f"><div class="fld"><label>' + T('النوع') + '</label><select data-f="kind">' + Object.keys(meta.kinds).filter(k => k !== 'last_change' || e.kind === 'last_change').map(k => '<option value="' + k + '"' + ((e.kind || 'repair') === k ? ' selected' : '') + '>' + T(meta.kinds[k]) + '</option>').join('') + '</select></div>' +
    '<div class="fld"><label>' + T('التاريخ') + '</label><input type="date" data-f="date" value="' + esc(e.date || (e.id ? '' : todayStr())) + '"></div><div class="fld"><label>' + T('عداد الآلية') + '</label><input type="number" step="any" data-f="machine_hm" value="' + esc(e.machine_hm != null ? e.machine_hm : '') + '"></div>' +
    '<div class="fld"><label>' + T('مكان الإصلاح / الجهة') + '</label><input type="text" data-f="vendor" list="dl-vendors" value="' + esc(e.vendor || '') + '"><datalist id="dl-vendors">' + ['الحايك', 'الجرارات الاردنية', 'BCM', 'خام 8', 'مشغل الافرهول في الموقع', 'CAT', 'السوق المحلي'].map(v => '<option value="' + esc(v) + '">').join('') + '</datalist></div>' +
    '<div class="fld span-all"><label>' + T('الوصف: ما الذي حدث وما الذي تم') + '</label><textarea data-f="description" rows="2">' + esc(e.description || '') + '</textarea></div>' +
    '<div class="fld span2"><label>' + T('سبب العطل') + '</label><input type="text" data-f="cause" value="' + esc(e.cause || '') + '" placeholder="' + T('مثال: تلوث بالغبار، تأخر صيانة، سوء تشغيل، تآكل طبيعي…') + '"></div><div class="fld"><label>' + T('نقل من / إلى') + '</label><input type="text" data-f="from_to" value="' + esc(e.from_to || '') + '" placeholder="' + T('مثال: من دنبر 777-04') + '"></div>' +
    '<div class="fld"><label>' + T('الرقم التسلسلي للجزء المركّب') + '</label><input type="text" class="ltr-in" data-f="part_serial" value="' + esc(e.part_serial || '') + '"></div>' +
    '<div class="fld"><label>' + T('الكلفة') + '</label><input type="number" step="any" min="0" data-f="cost" value="' + esc(e.cost || '') + '"></div><div class="fld"><label>' + T('ساعات التوقف') + '</label><input type="number" step="any" min="0" data-f="downtime_hours" value="' + esc(e.downtime_hours != null ? e.downtime_hours : '') + '"></div>' +
    '<div class="fld"><label>' + T('رقم الفاتورة') + '</label><input type="text" data-f="invoice_no" value="' + esc(e.invoice_no || '') + '"></div><div class="fld"><label>' + T('الحالة / ملاحظة العداد') + '</label><input type="text" data-f="status" value="' + esc([e.status, e.meter_note].filter(Boolean).join(' — ')) + '" placeholder="' + T('مثال: يحتاج إصلاح، عداد مستبدل') + '"></div></div>';
}
function compFormRead(box) { const o = {}; $$('[data-f]', box).forEach(i => o[i.dataset.f] = i.value.trim()); if (/عداد/.test(o.status || '')) { o.meter_note = o.status; o.status = ''; } return o; }

/* ------------------------------------------------ إدارة الأجزاء (للفئة أو لآلية واحدة) */
async function compParts(cls, meta, done) {
  const tp = await GET('/api/comp/templates' + qs({ class: cls })), mx = await GET('/api/comp/matrix' + qs({ class: cls }));
  const m = modal({ title: T('أجزاء {0}', T(meta.class_labels[cls])), size: 'lg', body: '<div class="seg" id="cp-sc"><button data-s="class" class="on">' + T('لكل آليات الفئة') + '</button><button data-s="machine">' + T('لآلية واحدة') + '</button></div>' +
    '<div class="fld" id="cp-mf" hidden style="margin-top:10px"><label>' + T('الآلية') + '</label><select id="cp-m">' + mx.machines.map(x => '<option value="' + x.id + '">' + esc(x.code + ' — ' + (x.model || '')) + '</option>').join('') + '</select></div>' +
    '<div class="pm-add" style="margin:10px 0"><input type="text" id="cp-n" placeholder="' + T('اسم جزء جديد، مثال: Alternator') + '"></div>' + btn(T('إضافة الجزء'), 'plus', 'id="cp-a"', 'sm primary') + '<div class="err" id="cp-e"></div><div id="cp-l" style="margin-top:12px"></div>' +
    '<div class="tbl-hint">' + T('حذف جزء له سجل أحداث يخفيه فقط ولا يحذف تاريخه.') + '</div>' });
  let scope = 'class';
  const list = () => { const names = scope === 'class' ? tp.map(t => t.name) : mx.part_names.filter(p => mx.cells[$('#cp-m', m.el).value + '|' + p]);
    $('#cp-l', m.el).innerHTML = '<div class="cp-list">' + names.map(n => '<div><span>' + esc(n) + '</span>' + (scope === 'class' ? '<button class="btn ghost sm" data-rn="' + esc(n) + '">' + icon('edit', 14) + '</button>' : '') + '<button class="btn ghost sm" data-rm="' + esc(n) + '">×</button></div>').join('') + '</div>';
    $$('[data-rm]', m.el).forEach(b => b.onclick = async () => { if (!await confirmBox(T('حذف الجزء «{0}»؟', b.dataset.rm), { danger: true })) return; await POST('/api/comp/parts/remove', { class: cls, name: b.dataset.rm, machine_id: scope === 'machine' ? $('#cp-m', m.el).value : '' }); m.close(); done(); compParts(cls, meta, done); });
    $$('[data-rn]', m.el).forEach(b => b.onclick = async () => { const v = await confirmBox(T('الاسم الجديد للجزء «{0}»', b.dataset.rn), { input: T('الاسم') }); if (!v) return; await POST('/api/comp/parts/rename', { class: cls, old: b.dataset.rn, new: v }); m.close(); done(); compParts(cls, meta, done); }); };
  $$('#cp-sc button', m.el).forEach(b => b.onclick = () => { scope = b.dataset.s; $$('#cp-sc button', m.el).forEach(x => x.classList.toggle('on', x === b)); $('#cp-mf', m.el).hidden = scope !== 'machine'; list(); });
  $('#cp-m', m.el).onchange = list;
  $('#cp-a', m.el).onclick = async () => { try { await POST('/api/comp/parts', { class: cls, name: $('#cp-n', m.el).value.trim(), machine_id: scope === 'machine' ? $('#cp-m', m.el).value : '' }); toast(T('تمت الإضافة')); m.close(); done(); compParts(cls, meta, done); } catch (e) { $('#cp-e', m.el).textContent = trErr(e.message); } };
  list();
}

/* ------------------------------------------------ استيراد الشيت */
async function compImport() {
  const f = await pickFile('.xlsx'); if (!f) return;
  const data = await fileToB64(f);
  let p; try { p = await POST('/api/comp/import/preview', { filename: f.name, data }); } catch (e) { toastErr(e); return; }
  modal({ title: T('استيراد المكونات الرئيسية — معاينة'), size: 'xl', body: '<div class="tbl-hint">' + T('كل خانة فيها عداد تصبح حدث «آخر تغيير»، وكل تعليق (Comment) يُقسم إلى أحداث منفصلة بتاريخها وعدادها ومكان الإصلاح، ويبقى نصه الأصلي محفوظاً. إعادة الاستيراد تستبدل الأحداث المستوردة سابقاً فقط، ولا تمس ما أضفته يدوياً.') + '</div><div id="ci-t"></div>',
    onOpen: ov => renderTable($('#ci-t', ov), [{ key: 'sheet', label: T('الورقة') }, { label: T('الفئة'), get: r => T(r.class_label) }, { key: 'machines', label: T('الآليات'), type: 'num' }, { key: 'new', label: T('جديدة'), type: 'num' }, { key: 'existing', label: T('موجودة'), type: 'num' },
      { key: 'parts', label: T('الأجزاء'), type: 'num' }, { key: 'events', label: T('الأحداث'), type: 'num' }, { label: T('ملاحظات'), html: r => [r.renamed.length ? T('أرقام أسطول مكررة أُعيدت تسميتها: {0}', esc(r.renamed.join('، '))) : '', r.star.length ? T('عداد مستبدل (*): {0}', esc(r.star.join('، '))) : '', r.dup_serials.length ? '<span class="bad-ink">' + T('رقم تسلسلي مكرر: {0}', esc(r.dup_serials.join(' | '))) + '</span>' : ''].filter(Boolean).join('<br>') }], p.sheets),
    actions: [{ label: T('استيراد {0} آلية و{1} حدث', p.machines, p.events), cls: 'primary', onClick: async close => { try { const r = await POST('/api/comp/import', { filename: f.name, data }); close(); toast(T('تم: {0} آلية جديدة، {1} محدّثة، {2} حدث', r.machines_new, r.machines_updated, r.events)); navigate(); } catch (e) { toastErr(e); } } }] });
}
