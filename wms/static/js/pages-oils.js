/* الزيوت والشحوم والسوائل: لوحة النقاط والآليات، النموذج اليومي، صرف البراميل، احتياج الشهر، الإعداد */
const OIL_READ = ['wo_view', 'wo_manage', 'machines_view', 'machines_manage', 'reports', 'issue_create', 'maint_settings'];
const OIL_KIND_CLS = { change: 'ok', repair: 'warn', flush: 'warn', topup: '' };
let OILMETA = null;
async function oilMeta(force) { if (!OILMETA || force) OILMETA = await GET('/api/oils/meta'); return OILMETA; }
function oilTabs(cur) {
  const t = [['/oils', 'لوحة الزيوت', 'chart'], ['/oils/entry', 'النموذج اليومي', 'edit'], ['/oils/waste', 'الزيت العادم', 'recycle'], ['/oils/forecast', 'احتياج الشهر', 'cart']];
  if (can('maint_settings')) t.push(['/oils/setup', 'إعداد الزيوت والحجرات', 'gear']);
  return '<div class="chips pm-tabs no-print">' + t.map(x => '<a class="chip' + (x[0] === cur ? ' on' : '') + '" href="#' + x[0] + '">' + icon(x[2], 14) + ' ' + T(x[1]) + '</a>').join('') + '</div>';
}
const lit = v => v == null || v === '' ? '' : numf(Math.round(v * 10) / 10, 1);
const brl = v => { if (v == null) return ''; const r = Math.round(v * 100) / 100; return numf(r === 0 ? 0 : r, 2); };

/* ------------------------------------------------ اللوحة */
route('/oils', async (q) => {
  const meta = await oilMeta(true);
  const C = COSTS();
  main().innerHTML = pageHead(T('الزيوت والشحوم والسوائل'), T('المستودع ← برميل لنقطة التزويد ← لتر على الآلية ← زيت عادم تقديري. الرصيد في كل نقطة دفتري ويتحدّث فور إدخال النموذج اليومي.'),
    (hasPerm('wo_manage', 'machines_manage') ? btn(T('النموذج اليومي'), 'edit', 'data-go="#/oils/entry"', 'primary') : '') +
    (can('issue_create') ? btn(T('سند صرف من المستودع لنقطة'), 'out', 'data-go="#/vouchers/new/OUT?point="') : '') + btn(T('طباعة نموذج فارغ'), 'print', 'id="oil-blank"') +
    (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="oil-x"') : '')) + oilTabs('/oils') +
    '<div class="filters card" style="padding:10px 14px">' + periodFields(Object.assign({}, periodRange('m'), q)) +
    '<div class="fld"><label>' + T('السائل في الجدول اليومي') + '</label><select id="oil-f">' + selOpts(meta.fluids.filter(f => f.active && f.track_liters).map(f => ({ v: f.id, l: TD(f.name) })), '', T('كل الأنواع')) + '</select></div></div>' +
    '<div id="oil-body"><div class="muted" style="padding:20px">' + T('جارٍ التحميل…') + '</div></div>';
  const draw = async () => {
    const pv = periodVal(), fid = $('#oil-f').value;
    const [d, mx, inc] = await Promise.all([GET('/api/oils/summary' + qs(pv)), GET('/api/oils/matrix' + qs(Object.assign({ fluid_id: fid }, pv))).catch(e => ({ error: e.message })), GET('/api/oils/incoming' + qs(pv))]);
    const fl = d.fluids.filter(f => f.track_liters);
    let h = '';
    if (d.missing.length) h += '<div class="alert warn">' + T('نماذج يومية غير مُدخلة:') + ' ' + d.missing.slice(0, 6).map(m => '<a href="#/oils/entry?point=' + m.point_id + '&date=' + m.date + '"><b>' + esc(TD(m.point)) + '</b> ' + esc(m.date) + '</a>').join('، ') + (d.missing.length > 6 ? ' ' + T('و {0} أخرى', d.missing.length - 6) : '') + '</div>';
    h += '<div class="kpis">' + fl.filter(f => d.totals[f.id]).map(f => kpi(TD(f.name), lit(d.totals[f.id]) + ' <small>' + T('لتر') + '</small>')).join('') +
      (C ? kpi(T('كلفة الزيوت على الآليات'), money(d.cost), '', 'brand') : '') + kpi(T('براميل مصروفة للنقاط'), brl(d.barrels.reduce((s, b) => s + b.barrels, 0))) + '</div>';
    h += '<div class="grid g2">' + d.points.map(p => card(TD(p.name) + (p.site && !p.name.includes(p.site) ? ' — ' + TD(p.site) : ''),
      p.fluids.length ? '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>' + T('السائل') + '</th><th>' + T('مستلم') + '</th><th>' + T('مصروف على الآليات') + '</th><th>' + T('المتبقي (لتر)') + '</th><th>' + T('المتبقي (برميل)') + '</th></tr></thead><tbody>' +
        p.fluids.map(r => r.track ? '<tr class="' + (r.negative ? 'low' : '') + '"><td>' + esc(TD(r.fluid)) + '</td><td>' + brl(r.received_barrels) + ' ' + T('برميل') + '</td><td>' + lit(r.dispensed_l) + '</td><td><b class="' + (r.negative ? 'bad-ink' : '') + '">' + lit(r.closing_l) + '</b></td><td>' + brl(r.closing_barrels) + '</td></tr>'
          : '<tr><td>' + esc(TD(r.fluid)) + '</td><td>' + brl(r.received_barrels) + ' ' + T('برميل') + '</td><td colspan="3" class="muted">' + T('يُتابع بالبرميل فقط — {0} برميل منذ البداية', brl(r.total_barrels)) + '</td></tr>').join('') + '</tbody></table></div>'
        : '<div class="muted">' + T('لم تُصرف براميل لهذه النقطة بعد') + '</div>')).join('') + '</div>';
    h += card(T('وارد من المستودع لكل نقطة خلال الفترة'), '<div id="oil-in"></div>', '', true);
    h += card(T('الجدول اليومي — كل الآليات (لتر)'), mx.error ? '<div class="alert warn">' + esc(trErr(mx.error)) + '</div>' : '<div id="oil-mx" class="tbl-wrap"></div>', '', true);
    h += card(T('خلاصة كل آلية حسب نوع السائل (لتر)'), '<div id="oil-sum"></div>', '', true);
    h += '<div class="grid g2">' + card(T('الزيت العادم التقديري (بعد فاقد {0}%)', numf(d.waste_loss_pct)), '<div id="oil-w"></div>', btn(T('الخزانات'), 'recycle', 'data-go="#/oils/waste"', 'sm'), true) +
      card(T('تزويدات غير مبررة (آخر 30 يوماً)'), '<div id="oil-ab"></div>', '', true) + '</div>';
    $('#oil-body').innerHTML = h;
    if (!mx.error) {
      const ds = mx.dates;
      $('#oil-mx').innerHTML = '<table class="tbl oil-mx"><thead><tr><th>' + T('الآلية') + '</th>' + ds.map(x => '<th class="num">' + x.slice(8) + '</th>').join('') + '<th class="num">' + T('المجموع') + '</th></tr></thead><tbody>' +
        mx.machines.map(m => '<tr><td><a class="pn ltr" href="#/machines/' + m.machine_id + '">' + esc(m.code) + '</a> <span class="muted small">' + esc(TD(m.site)) + '</span></td>' +
          ds.map(x => { const v = m.days[x]; const k = (m.kinds[x] || ''); return '<td class="num ' + (k.includes('topup') || k.includes('repair') || k.includes('flush') ? 'oil-add' : '') + '" title="' + esc(k.split(',').map(z => T(meta.kinds[z] || z)).join('، ')) + '">' + (v ? lit(v) : '') + '</td>'; }).join('') +
          '<td class="num"><b>' + lit(m.total) + '</b></td></tr>').join('') +
        '</tbody><tfoot><tr><td><b>' + T('المجموع اليومي') + '</b></td>' + ds.map(x => '<td class="num">' + (mx.day_totals[x] ? lit(mx.day_totals[x]) : '') + '</td>').join('') + '<td class="num"><b>' + lit(mx.total) + '</b></td></tr></tfoot></table>' +
        (mx.machines.length ? '' : '<div class="muted" style="padding:12px">' + T('لا توجد تزويدات في هذه الفترة') + '</div>') + '<div class="tbl-hint">' + T('الخلايا الملوّنة فيها إضافة أو إصلاح أو فلاشنغ — مرّر المؤشر لترى النوع.') + '</div>';
    }
    renderTable($('#oil-sum'), [{ label: T('الآلية'), html: r => '<a class="pn ltr" href="#/machines/' + r.machine_id + '">' + esc(r.code) + '</a>', xget: r => r.code }, { label: T('الخام'), get: r => TD(r.site || '') }]
      .concat(fl.map(f => ({ label: TD(f.name), type: 'num', get: r => r.by_fluid[f.id] ? Math.round(r.by_fluid[f.id] * 10) / 10 : '' })))
      .concat([{ key: 'liters', label: T('المجموع'), type: 'num' }, { label: T('إضافات/100 ساعة'), get: r => r.topup_per100 == null ? '—' : numf(r.topup_per100, 1) }])
      .concat(C ? [{ key: 'cost', label: T('الكلفة'), type: 'money' }] : []), d.machines, { onRow: r => go('#/oils/entry?machine=' + r.machine_id), empty: T('لا توجد تزويدات في هذه الفترة') });
    $('#oil-in').innerHTML = '<div class="grid g2" style="gap:0"><div id="oil-in1"></div><div id="oil-in2"></div></div>';
    renderTable($('#oil-in1'), [{ label: T('نقطة التزويد'), get: r => TD(r.point) }, { label: T('السائل'), get: r => TD(r.fluid) }, { label: T('براميل'), get: r => brl(r.barrels) }, { label: T('لتر'), get: r => r.liters ? lit(r.liters) : '—' }]
      .concat(C ? [{ key: 'cost', label: T('الكلفة'), type: 'money' }] : []), inc.by_point, { empty: T('لم يصرف المستودع لأي نقطة في هذه الفترة') });
    renderTable($('#oil-in2'), [{ key: 'no', label: T('السند'), cls: 'pn' }, { key: 'date', label: T('التاريخ') }, { label: T('النقطة'), get: r => TD(r.point) }, { label: T('السائل'), get: r => TD(r.fluid) }, { label: T('براميل'), get: r => brl(r.qty) }, { key: 'receiver_name', label: T('المستلم') }],
      inc.rows, { onRow: r => go('#/vouchers/' + r.voucher_id), empty: T('لا توجد سندات') });
    renderTable($('#oil-w'), [{ label: T('الخام'), get: r => TD(r.site) }, { label: T('الخزان الأسود (لتر)'), get: r => lit(r.black) }, { label: T('الخزان غير الأسود (لتر)'), get: r => lit(r.clear) }], d.waste, { empty: T('لا يوجد زيت عادم في الفترة') });
    renderTable($('#oil-ab'), [{ label: T('الآلية'), get: r => r.code, cls: 'pn' }, { label: T('الحجرة'), get: r => TD(r.compartment) }, { label: T('السائل'), get: r => TD(r.fluid) }, { label: T('لتر/100 ساعة'), get: r => numf(r.rate, 1) }, { key: 'why', label: T('السبب') }],
      d.abnormal, { onRow: r => go('#/oils/entry?machine=' + r.machine_id), empty: T('لا توجد تزويدات غير طبيعية') });
  };
  bindPeriod(draw); $('#oil-f').onchange = draw;
  if ($('#oil-x')) $('#oil-x').onclick = () => download('/api/oils/export' + qs(Object.assign({ fluid_id: $('#oil-f').value }, periodVal())));
  $('#oil-blank').onclick = () => oilBlankForm();
  await draw();
}, OIL_READ);

async function oilBlankForm(pointName) {
  const meta = await oilMeta();
  const pt = pointName || '';
  const rows = Array.from({ length: 22 }, (_, i) => '<tr><td>' + (i + 1) + '</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>').join('');
  const html = '<div class="p-info"><div><b>' + T('نقطة التزويد:') + '</b> ' + esc(TD(pt)) + ' ' + '_'.repeat(pt ? 0 : 30) + '</div><div><b>' + T('التاريخ:') + '</b> ____ / ____ / ________</div></div>' +
    '<div class="muted small" style="margin:6px 0">' + T('نوع التزويد: غ = غيار دوري، ص = إصلاح عطل، ف = فلاشنغ، إ = إضافة (اكتب السبب: تسريب، بربيش، عطل…)') + ' — ' + T('السوائل:') + ' ' + meta.fluids.filter(f => f.active && f.track_liters).map(f => esc(TD(f.name))).join('، ') + '</div>' +
    '<table class="p-table oil-paper"><thead><tr><th>#</th><th>' + T('الآلية') + '</th><th>' + T('العداد') + '</th><th>' + T('الحجرة') + '</th><th>' + T('السائل') + '</th><th>' + T('النوع') + '</th><th>' + T('اللترات') + '</th><th>' + T('السبب') + '</th><th>' + T('التوقيع') + '</th></tr></thead><tbody>' + rows + '</tbody></table>' +
    '<!--keep--><div class="sigs4" style="grid-template-columns:repeat(2,1fr);margin-top:20px"><div><div class="t">' + T('عامل الصيانة') + '</div><div class="ln"></div></div><div><div class="t">' + T('مهندس الميكانيك') + '</div><div class="ln"></div></div></div><!--/keep-->';
  printDoc(T('نموذج صرف الزيوت اليومي'), '', html);
}

/* ------------------------------------------------ النموذج اليومي */
route('/oils/entry', async (q) => {
  const meta = await oilMeta(true);
  const E = hasPerm('wo_manage', 'machines_manage');
  const fls = meta.fluids.filter(f => f.active && f.track_liters);
  const pts = meta.points.filter(p => p.active);
  main().innerHTML = pageHead(T('نموذج الزيوت اليومي'), T('أدخل ما سُجّل على الورقة: لكل آلية الحجرة والسائل والنوع واللترات. الإضافة الكبيرة تحتاج سبباً.'),
    btn(T('طباعة نموذج فارغ'), 'print', 'id="oe-blank"')) + oilTabs('/oils/entry') +
    card('', '<div class="form-grid g4f"><div class="fld span2"><label>' + T('نقطة التزويد') + '</label><select id="oe-p">' + pts.map(p => '<option value="' + p.id + '"' + (String(q.point) === String(p.id) ? ' selected' : '') + '>' + esc(TD(p.name)) + '</option>').join('') + '</select></div>' +
      '<div class="fld"><label>' + T('التاريخ') + '</label><input type="date" id="oe-d" value="' + esc(q.date || todayStr()) + '" max="' + todayStr() + '"></div><div class="fld"><label>&nbsp;</label><div id="oe-st"></div></div></div>') +
    (E ? card(T('أسطر جديدة'), '<div class="tbl-wrap"><table class="tbl oil-grid"><thead><tr><th>' + T('الآلية') + '</th><th>' + T('العداد') + '</th><th>' + T('الحجرة') + '</th><th>' + T('السائل') + '</th><th>' + T('النوع') + '</th><th>' + T('اللترات') + '</th><th>' + T('السبب') + '</th><th>' + T('العادم (لتر)') + '</th><th></th></tr></thead><tbody id="oe-rows"></tbody></table></div>' +
      '<datalist id="oe-reasons">' + meta.reasons.map(r => '<option value="' + esc(T(r)) + '">').join('') + '</datalist>' +
      '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px">' + btn(T('سطر جديد'), 'plus', 'id="oe-add"') + btn(T('حفظ النموذج'), 'check', 'id="oe-save"', 'primary') + btn(T('لا يوجد تزويد في هذا اليوم'), 'x', 'id="oe-none"') + '</div><div class="err" id="oe-err"></div>') : '') +
    card(T('المُسجَّل في هذا اليوم'), '<div id="oe-list"></div>', '', true);
  const rows = [];
  const specCache = {};
  const specs = async mid => specCache[mid] || (specCache[mid] = await GET('/api/oils/specs' + qs({ machine_id: mid })).catch(() => []));
  const fluidOpts = sel => fls.map(f => '<option value="' + f.id + '"' + (String(sel) === String(f.id) ? ' selected' : '') + '>' + esc(TD(f.name)) + '</option>').join('');
  const kindOpts = sel => Object.keys(meta.kinds).map(k => '<option value="' + k + '"' + (k === sel ? ' selected' : '') + '>' + esc(T(meta.kinds[k])) + '</option>').join('');
  const drawRow = (r, i) => {
    const tr = document.createElement('tr'); tr.dataset.i = i;
    tr.innerHTML = '<td><div class="oe-m"></div></td><td><input type="number" step="any" min="0" class="oe-hm" style="width:90px"></td><td><input type="text" class="oe-c" list="oe-cl-' + i + '" style="width:130px"><datalist id="oe-cl-' + i + '"></datalist></td>' +
      '<td><select class="oe-f">' + fluidOpts(r.fluid_id) + '</select></td><td><select class="oe-k">' + kindOpts(r.kind || 'topup') + '</select></td><td><input type="number" step="any" min="0" class="oe-l qty-in"></td>' +
      '<td><input type="text" class="oe-r" list="oe-reasons" style="width:120px"></td><td><input type="number" step="any" min="0" class="oe-w qty-in" placeholder="' + T('= اللترات') + '"></td><td><button class="btn ghost sm oe-del" type="button">×</button></td>';
    $('#oe-rows').appendChild(tr);
    r.el = tr;
    const fill = async m => {
      r.machine = m; if (!m) return;
      if (m.hour_meter) $('.oe-hm', tr).placeholder = numf(m.hour_meter);
      const sp = await specs(m.id); r.specs = sp;
      $('datalist', tr).innerHTML = sp.map(s => '<option value="' + esc(s.compartment) + '">' + esc(TD(s.fluid)) + (s.capacity_l ? ' — ' + lit(s.capacity_l) + ' ' + T('لتر') : '') + '</option>').join('') + meta.compartments.filter(c => !sp.some(s => s.compartment === c)).map(c => '<option value="' + esc(c) + '">').join('');
    };
    r.picker = pickerField($('.oe-m', tr), 'machines', { ph: T('الآلية…'), show: m => '<b class="ltr">' + esc(m.code) + '</b>', onChange: fill, value: r.machine || null });
    if (r.machine) fill(r.machine);
    $('.oe-c', tr).onchange = () => { const s = (r.specs || []).find(x => x.compartment === $('.oe-c', tr).value); if (s) { $('.oe-f', tr).value = s.fluid_id; if ($('.oe-k', tr).value === 'change' && !$('.oe-l', tr).value && s.capacity_l) $('.oe-l', tr).value = s.capacity_l; } };
    $('.oe-k', tr).onchange = () => { const s = (r.specs || []).find(x => x.compartment === $('.oe-c', tr).value); if ($('.oe-k', tr).value === 'change' && s && s.capacity_l && !$('.oe-l', tr).value) $('.oe-l', tr).value = s.capacity_l; $('.oe-w', tr).disabled = $('.oe-k', tr).value === 'topup'; };
    $('.oe-w', tr).disabled = $('.oe-k', tr).value === 'topup';
    $('.oe-del', tr).onclick = () => { tr.remove(); r.removed = true; };
  };
  const addRow = r => { rows.push(r); drawRow(r, rows.length - 1); };
  const loadDay = async () => {
    const d = await GET('/api/oils/day' + qs({ point_id: $('#oe-p').value, date: $('#oe-d').value }));
    $('#oe-st').innerHTML = d.entries.length ? badge(T('{0} سطر مُسجَّل', d.entries.length), 'ok') : d.none_marked ? badge(T('لا يوجد تزويد'), '') : badge(T('لم يُدخل بعد'), 'warn');
    renderTable($('#oe-list'), [{ label: T('الآلية'), get: r => r.machine_code, cls: 'pn' }, { key: 'hour_meter', label: T('العداد'), type: 'num' }, { label: T('الحجرة'), get: r => TD(r.compartment) }, { label: T('السائل'), get: r => TD(r.fluid) },
      { label: T('النوع'), html: r => badge(T(r.kind_label), OIL_KIND_CLS[r.kind]) }, { key: 'liters', label: T('اللترات'), type: 'num' }, { key: 'reason', label: T('السبب') }, { key: 'waste_liters', label: T('العادم'), type: 'num' }, { key: 'by_user', label: T('بواسطة') },
      { label: '', html: r => E ? '<button class="btn ghost sm" data-cx="' + r.id + '">' + T('إلغاء') + '</button>' : '', export: false }], d.entries, { empty: T('لا توجد أسطر لهذا اليوم') });
    $$('[data-cx]', $('#oe-list')).forEach(b => b.onclick = async () => { const rs = await confirmBox(T('إلغاء هذا السطر؟'), { input: T('السبب'), danger: true }); if (!rs) return; try { await POST('/api/oils/entries/' + b.dataset.cx + '/cancel', { reason: rs }); toast(T('أُلغي')); loadDay(); } catch (e) { toast(trErr(e.message), 'err'); } });
  };
  $('#oe-p').onchange = loadDay; $('#oe-d').onchange = loadDay;
  $('#oe-blank').onclick = () => oilBlankForm((pts.find(p => String(p.id) === $('#oe-p').value) || {}).name);
  if (E) {
    let pre = null;
    if (q.machine) { const ms = await GET('/api/machines' + qs({ limit: 2000 })).catch(() => []); pre = ms.find(x => String(x.id) === String(q.machine)) || null; }
    for (let i = 0; i < 5; i++) addRow({ machine: i === 0 ? pre : null, fluid_id: fls[0] && fls[0].id });
    $('#oe-add').onclick = () => addRow({ fluid_id: fls[0] && fls[0].id });
    let ref = newRef(), noneRef = newRef();
    const save = async (confirmType, confirmDup) => {
      const out = rows.filter(r => !r.removed).map(r => { const tr = r.el; const m = r.picker.get(); return { machine_id: m ? m.id : '', hour_meter: $('.oe-hm', tr).value, compartment: $('.oe-c', tr).value.trim(), fluid_id: $('.oe-f', tr).value,
        kind: $('.oe-k', tr).value, liters: $('.oe-l', tr).value, reason: $('.oe-r', tr).value.trim(), waste_liters: $('.oe-w', tr).disabled ? '' : $('.oe-w', tr).value, confirm_type: confirmType ? 1 : 0 }; })
        .filter(x => x.machine_id || x.liters);
      try { const r = await POST('/api/oils/entries', { point_id: $('#oe-p').value, date: $('#oe-d').value, rows: out, confirm_dup: confirmDup ? 1 : 0, client_ref: ref }); ref = newRef(); toast(T('حُفظ {0} سطر', r.saved)); navigate(); }
      catch (e) {
        if (/تأخذ/.test(e.message) && await confirmBox(trErr(e.message) + '\n\n' + T('هل أنت متأكد أن النوع صحيح؟'), { danger: true, ok: T('نعم، احفظ') })) return save(true, confirmDup);
        if (e.code === 'dup_entry' && await confirmBox(trErr(e.message) + '\n\n' + T('هل هذا تزويد ثانٍ فعلاً وليس نفس السطر؟'), { danger: true, ok: T('نعم، تزويد ثانٍ') })) return save(confirmType, true);
        $('#oe-err').textContent = trErr(e.message);
      }
    };
    $('#oe-save').onclick = () => busyBtn($('#oe-save'), () => save(false));
    $('#oe-none').onclick = () => busyBtn($('#oe-none'), async () => { try { await POST('/api/oils/none', { point_id: $('#oe-p').value, date: $('#oe-d').value, client_ref: noneRef }); noneRef = newRef(); toast(T('سُجّل: لا يوجد تزويد في هذا اليوم')); loadDay(); } catch (e) { $('#oe-err').textContent = trErr(e.message); } });
  }
  await loadDay();
}, OIL_READ);

/* ------------------------------------------------ احتياج الشهر */
route('/oils/forecast', async () => {
  const f = await GET('/api/oils/forecast?days=30');
  main().innerHTML = pageHead(T('احتياج الزيوت للشهر القادم'), T('غيارات الصيانة المتوقعة حسب ساعات عمل كل آلية + متوسط الإضافات والإصلاحات لآخر 3 أشهر، مقابل رصيد المستودع.'),
    f.shortages.length && can('pr_create') ? btn(T('إنشاء طلب شراء بالعجز ({0})', f.shortages.length), 'cart', 'data-go="#/prs/new?oils=30"', 'primary') : '') + oilTabs('/oils/forecast') +
    card('', '<div id="of-t"></div>', '', true);
  renderTable($('#of-t'), [{ label: T('السائل'), get: r => TD(r.fluid) }, { label: T('المطلوب (لتر)'), get: r => r.need_liters == null ? '—' : lit(r.need_liters) }, { key: 'need_barrels', label: T('المطلوب (برميل)'), type: 'num' },
    { label: T('في المستودع (برميل)'), get: r => r.linked ? brl(r.stock_barrels) : T('غير مربوط بصنف') }, { label: T('العجز (برميل)'), html: r => r.short_barrels > 0 ? '<b class="bad-ink">' + numf(r.short_barrels) + '</b>' : '<span class="ok-ink">✓</span>', xget: r => r.short_barrels }],
    f.rows, { rowClass: r => r.short_barrels > 0 ? 'low' : '', empty: T('لا يوجد احتياج متوقع — عرّف حجرات الموديلات وفترات الغيار، وتأكد من تحديث العدادات') });
}, OIL_READ);

/* ------------------------------------------------ الإعداد */
route('/oils/setup', async (q) => {
  const meta = await oilMeta(true);
  const tab = q.tab || 'specs';
  main().innerHTML = pageHead(T('إعداد الزيوت والحجرات'), T('أنواع السوائل وربطها بأصناف المستودع، نقاط التزويد، وحجرات كل موديل (السائل والسعة وفترة الغيار).')) + oilTabs('/oils/setup') +
    '<div class="chips" style="margin-bottom:10px">' + [['specs', 'حجرات الموديلات'], ['fluids', 'أنواع السوائل'], ['points', 'نقاط التزويد'], ['opts', 'إعدادات الرقابة']].map(x => '<a class="chip' + (x[0] === tab ? ' on' : '') + '" href="#/oils/setup?tab=' + x[0] + '">' + T(x[1]) + '</a>').join('') + '</div><div id="os-b"></div>';
  const B = $('#os-b');
  if (tab === 'fluids') {
    B.innerHTML = card(T('أنواع السوائل'), '<div id="os-f"></div>', btn(T('إضافة سائل'), 'plus', 'id="os-fa"', 'sm primary'), true);
    const form = async f => {
      const r = await formModal({ title: f ? T('تعديل {0}', f.name) : T('إضافة سائل'), fields: [
        { key: 'name', label: T('الاسم'), required: true, def: f ? f.name : '' },
        { key: 'category', label: T('الفئة'), type: 'select', options: Object.keys(meta.categories).map(k => ({ v: k, l: T(meta.categories[k]) })), def: f ? f.category : 'engine' },
        { key: 'part_no', label: T('رقم صنف البرميل في المستودع'), ltr: true, def: f && f.part_no ? f.part_no : '', hint: T('اربط السائل بصنفه في المستودع ليُصرف ويُحسب رصيده وكلفته') },
        { key: 'pack_liters', label: T('سعة العبوة (لتر)'), type: 'number', def: f ? f.pack_liters : 209 },
        { key: 'track_liters', label: T('يُسجَّل باللتر على الآليات'), type: 'checkbox', def: f ? f.track_liters : 1, hint: T('أزل الإشارة للشحم: يُتابع بالبرميل للنقطة فقط') },
        { key: 'waste_tank', label: T('خزان الزيت العادم'), type: 'select', options: Object.keys(meta.tanks).map(k => ({ v: k, l: T(meta.tanks[k]) })), def: f ? f.waste_tank : 'clear' },
        { key: 'sort', label: T('الترتيب'), type: 'number', def: f ? f.sort : 0 }, { key: 'active', label: T('فعال'), type: 'checkbox', def: f ? f.active : 1 }],
        onSubmit: d => f ? PUT('/api/oils/fluids/' + f.id, d) : POST('/api/oils/fluids', d) });
      if (r) { toast(T('تم الحفظ')); navigate(); }
    };
    renderTable($('#os-f'), [{ label: T('الاسم'), get: r => TD(r.name) }, { label: T('الفئة'), get: r => T(r.category_label) }, { label: T('الصنف في المستودع'), get: r => r.item_id ? r.part_no + ' — ' + r.item_name : T('غير مربوط') },
      { key: 'pack_liters', label: T('سعة العبوة'), type: 'num' }, { label: T('المتابعة'), get: r => r.track_liters ? T('باللتر') : T('بالبرميل') }, { label: T('العادم'), get: r => T(r.tank_label) }, { label: T('الحالة'), html: r => r.active ? badge(T('فعال'), 'ok') : badge(T('موقوف')) }],
      meta.fluids, { onRow: form });
    $('#os-fa').onclick = () => form(null);
  } else if (tab === 'points') {
    B.innerHTML = card(T('نقاط التزويد'), '<div id="os-p"></div>', btn(T('إضافة نقطة'), 'plus', 'id="os-pa"', 'sm primary'), true);
    const form = async p => {
      const r = await formModal({ title: p ? T('تعديل {0}', p.name) : T('إضافة نقطة'), fields: [{ key: 'name', label: T('الاسم'), required: true, def: p ? p.name : '' },
        { key: 'kind', label: T('النوع'), type: 'select', options: Object.keys(meta.point_kinds).map(k => ({ v: k, l: T(meta.point_kinds[k]) })), def: p ? p.kind : 'truck' },
        { key: 'site', label: T('الخام / موقع العمل'), list: App.meta.sites || [], def: p ? p.site : '' }, { key: 'active', label: T('فعالة'), type: 'checkbox', def: p ? p.active : 1 }],
        onSubmit: d => p ? PUT('/api/oils/points/' + p.id, d) : POST('/api/oils/points', d) });
      if (r) { toast(T('تم الحفظ')); navigate(); }
    };
    renderTable($('#os-p'), [{ label: T('الاسم'), get: r => TD(r.name) }, { label: T('النوع'), get: r => T(r.kind_label) }, { label: T('الخام'), get: r => TD(r.site) }, { label: T('الحالة'), html: r => r.active ? badge(T('فعالة'), 'ok') : badge(T('موقوفة')) }], meta.points, { onRow: form });
    $('#os-pa').onclick = () => form(null);
  } else if (tab === 'opts') {
    B.innerHTML = card(T('إعدادات الرقابة'), '<div class="form-grid g3f">' + fieldHTML({ key: 'oil_reason_liters', label: T('الإضافة التي تحتاج سبباً (لتر فأكثر)'), type: 'number' }, meta.reason_liters) +
      fieldHTML({ key: 'oil_waste_loss_pct', label: T('نسبة فاقد الزيت العادم %'), type: 'number' }, meta.waste_loss_pct) + fieldHTML({ key: 'oil_abnormal_factor', label: T('معامل التزويد غير المبرر (×)'), type: 'number', hint: T('مثلاً 2: إذا تضاعف معدل الإضافة لكل 100 ساعة') }, meta.abnormal_factor) +
      '</div>' + btn(T('حفظ'), 'check', 'id="os-os"', 'primary'));
    $('#os-os').onclick = async () => { const d = {}; $$('[name]', B).forEach(el => d[el.name] = el.value); try { await PUT('/api/oils/settings', d); toast(T('تم الحفظ')); } catch (e) { toast(trErr(e.message), 'err'); } };
  } else {
    const model = q.model || meta.models[0] || '';
    B.innerHTML = card(T('حجرات الموديل'), '<div class="form-grid g3f"><div class="fld"><label>' + T('الموديل') + '</label><input type="text" id="os-mo" class="ltr-in" list="os-ml" value="' + esc(model) + '"><datalist id="os-ml">' + meta.models.map(m => '<option value="' + esc(m) + '">').join('') + '</datalist></div></div>' +
      '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>' + T('الحجرة') + '</th><th>' + T('السائل') + '</th><th>' + T('سعة الغيار (لتر)') + '</th><th>' + T('فترة الغيار (ساعة)') + '</th><th></th></tr></thead><tbody id="os-sr"></tbody></table></div>' +
      '<datalist id="os-cl">' + meta.compartments.map(c => '<option value="' + esc(c) + '">').join('') + '</datalist>' +
      '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px">' + btn(T('سطر جديد'), 'plus', 'id="os-sa"') + btn(T('حفظ حجرات الموديل'), 'check', 'id="os-ss"', 'primary') + btn(T('نسخ إلى موديلات أخرى'), 'plus', 'id="os-sc"') + '</div><div class="err" id="os-err"></div>' +
      '<div class="tbl-hint">' + T('فترة الغيار تربط السائل بالصيانة الوقائية: كل مستوى صيانة يقبل القسمة على الفترة يشمل غيار هذه الحجرة باللتر، ويظهر في تنبيه توفر المواد.') + '</div>') + '<div id="os-mx"></div>';
    const addSpec = (s, tb) => { const tr = document.createElement('tr'); tr.innerHTML = '<td><input type="text" class="sc" list="os-cl" value="' + esc(s.compartment || '') + '"></td><td><select class="sf"><option value="">—</option>' + meta.fluids.filter(f => f.track_liters).map(f => '<option value="' + f.id + '"' + (String(s.fluid_id) === String(f.id) ? ' selected' : '') + '>' + esc(TD(f.name)) + '</option>').join('') + '</select></td>' +
      '<td><input type="number" step="any" min="0" class="sl qty-in" value="' + esc(s.capacity_l || '') + '"></td><td><input type="number" step="1" min="0" class="si qty-in" value="' + esc(s.interval_h || '') + '"></td><td><button type="button" class="btn ghost sm">×</button></td>'; $('button', tr).onclick = () => tr.remove(); (tb || $('#os-sr')).appendChild(tr); };
    const loadM = async () => { $('#os-sr').innerHTML = ''; const m = $('#os-mo').value.trim(); const rs = m ? await GET('/api/oils/specs' + qs({ model: m })) : []; rs.forEach(r => addSpec(r)); if (!rs.length) [{ compartment: 'المحرك' }, { compartment: 'الهيدروليك' }, { compartment: 'ناقل الحركة / الجير' }, { compartment: 'البكس والجناب' }].forEach(r => addSpec(r)); };
    $('#os-mo').onchange = loadM; $('#os-sa').onclick = () => addSpec({});
    const collect = tb => $$('tr', tb || $('#os-sr')).map(tr => ({ compartment: $('.sc', tr).value.trim(), fluid_id: $('.sf', tr).value, capacity_l: $('.sl', tr).value, interval_h: $('.si', tr).value })).filter(r => r.compartment && r.fluid_id);
    $('#os-ss').onclick = async () => { try { const r = await PUT('/api/oils/specs', { model: $('#os-mo').value.trim(), rows: collect() }); toast(T('حُفظت {0} حجرة للموديل {1}', r.count, r.model)); OILMETA = null; } catch (e) { $('#os-err').textContent = trErr(e.message); } };
    $('#os-sc').onclick = async () => { const src = $('#os-mo').value.trim(); const r = await formModal({ title: T('نسخ حجرات {0} إلى', src), fields: [{ key: 'targets', label: T('الموديلات (افصل بفاصلة)'), ltr: true, required: true }],
      onSubmit: d => POST('/api/oils/specs/copy', { model: src, targets: d.targets.split(/[,،]/).map(x => x.trim()).filter(Boolean) }) }); if (r) toast(T('تم النسخ')); };
    // الحجرات الإضافية لآلية بعينها: حجرة لا تملكها بقية آليات الموديل (مثل مبرّد إضافي ركّب على آلية واحدة)
    $('#os-mx').innerHTML = card(T('حجرات إضافية لآلية بعينها'), '<div class="form-grid g3f"><div class="fld span2"><label>' + T('الآلية') + '</label><div id="os-xm"></div></div></div>' +
      '<div id="os-xb" hidden><div class="tbl-hint" id="os-xh"></div><div class="tbl-wrap"><table class="tbl"><thead><tr><th>' + T('الحجرة') + '</th><th>' + T('السائل') + '</th><th>' + T('سعة الغيار (لتر)') + '</th><th>' + T('فترة الغيار (ساعة)') + '</th><th></th></tr></thead><tbody id="os-xr"></tbody></table></div>' +
      '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px">' + btn(T('سطر جديد'), 'plus', 'id="os-xa"') + btn(T('حفظ حجرات الآلية'), 'check', 'id="os-xs"', 'primary') + '</div><div class="err" id="os-xe"></div></div>' +
      '<div class="tbl-hint">' + T('تظهر هذه الحجرات لهذه الآلية وحدها، بجانب حجرات موديلها: في نموذج الزيوت اليومي، وعينات S.O.S، وغيار الصيانة الوقائية.') + '</div>');
    let xm = null;
    const loadX = async m => { xm = m; $('#os-xb').hidden = !m; $('#os-xr').innerHTML = ''; if (!m) return;
      const [all, ex] = await Promise.all([GET('/api/oils/specs' + qs({ machine_id: m.id })), GET('/api/oils/machine-specs/' + m.id)]);
      const base = all.filter(s => !s.extra).map(s => s.compartment);
      $('#os-xh').textContent = base.length ? T('حجرات الموديل {0}: {1}', m.model || '', base.join('، ')) : T('لا توجد حجرات معرّفة لموديل هذه الآلية بعد.');
      ex.forEach(s => addSpec(s, $('#os-xr'))); };
    pickerField($('#os-xm'), 'machines', { ph: T('رقم الآلية…'), show: m => '<b class="ltr">' + esc(m.code || ('#' + m.id)) + '</b> ' + esc(m.model || ''), onChange: loadX });
    $('#os-xa').onclick = () => addSpec({}, $('#os-xr'));
    $('#os-xs').onclick = async () => { $('#os-xe').textContent = ''; try { const r = await PUT('/api/oils/machine-specs/' + xm.id, { rows: collect($('#os-xr')) }); toast(T('حُفظت {0} حجرة إضافية للآلية {1}', r.count, xm.code)); OILMETA = null; } catch (e) { $('#os-xe').textContent = trErr(e.message); } };
    await loadM();
  }
}, ['maint_settings']);

/* ------------------------------------------------ الزيت العادم: خزانات كل خام، السحب والتفريغ، الأرشيف */
function wasteTankSVG(t) {
  const pct = t.pct == null ? null : Math.max(0, Math.min(100, t.pct));
  const h = 110, fillH = pct == null ? (t.level_l > 0 ? 18 : 0) : Math.round(h * pct / 100), y = 25 + h - fillH;
  const col = t.tank === 'black' ? '#1d1f22' : '#b7791f';
  return '<svg viewBox="0 0 120 150" aria-hidden="true"><rect x="15" y="20" width="90" height="120" rx="10" fill="#eef1f4" stroke="#8a94a0" stroke-width="3"/>' +
    (fillH ? '<rect x="18" y="' + y + '" width="84" height="' + fillH + '" rx="6" fill="' + col + '" opacity="' + (t.tank === 'black' ? '0.92' : '0.8') + '"/>' : '') +
    [25, 52.5, 80, 107.5].map((yy, i) => '<line x1="100" x2="105" y1="' + (yy + 2.5) + '" y2="' + (yy + 2.5) + '" stroke="#8a94a0" stroke-width="2"/>').join('') +
    '<rect x="45" y="8" width="30" height="14" rx="3" fill="#8a94a0"/>' + (pct >= 90 ? '<circle cx="100" cy="20" r="9" fill="#b42318"/><text x="100" y="24" font-size="12" text-anchor="middle" fill="#fff" font-weight="700">!</text>' : '') + '</svg>';
}
route('/oils/waste', async (q) => {
  const E = hasPerm('wo_manage', 'machines_manage'), S = can('maint_settings');
  const year = q.year || todayStr().slice(0, 4);
  const d = await GET('/api/oils/waste' + qs({ year }));
  const k = d.kpi;
  let sel = q.t || (d.tanks[0] ? d.tanks[0].site + '|' + d.tanks[0].tank : '');
  main().innerHTML = pageHead(T('الزيت العادم'), T('خزانا كل خام: زيت محرك محروق (أسود) وزيت عادم غير أسود. المستوى تقديري يزيد مع كل غيار أو إصلاح أو فلاشنغ (بعد فاقد {0}%)، ويُصفَّر أو يُنقص عند تسجيل السحب.', numf(d.loss_pct)),
    (E ? btn(T('تسجيل سحب / تفريغ'), 'out', 'id="wt-pk"', 'primary') : '') + btn(T('طباعة الأرشيف'), 'print', 'id="wt-pr"') + (S ? btn(T('سعات الخزانات'), 'gear', 'id="wt-cap"') : '')) + oilTabs('/oils/waste') +
    '<div class="kpis">' + kpi(T('زيت محرك محروق الآن (تقديري)'), lit(k.level_black) + ' <small>' + T('لتر') + '</small>') + kpi(T('زيت عادم غير أسود الآن (تقديري)'), lit(k.level_clear) + ' <small>' + T('لتر') + '</small>') +
    kpi(T('المسحوب في {0}', year), lit(k.out_year) + ' <small>' + T('لتر') + '</small>', T('{0} عملية سحب', k.pickups)) +
    kpi(T('فرق الفعلي عن التقدير'), k.avg_var_pct == null ? '—' : (k.avg_var_pct > 0 ? '+' : '') + numf(k.avg_var_pct, 1) + '%', T('متوسط عمليات التفريغ الكامل'), k.avg_var_pct != null && Math.abs(k.avg_var_pct) > 20 ? 'warn' : '') + '</div>' +
    card(T('الخزانات'), '<div class="wt-grid">' + d.tanks.map(t => '<div class="wt' + (t.pct >= 90 ? ' full' : '') + '" tabindex="0" role="button" data-wt="' + esc(t.site + '|' + t.tank) + '"><h4>' + esc(TD(t.site)) + '</h4>' + wasteTankSVG(t) +
      '<div class="ctr">' + lit(t.level_l) + ' <small>' + T('لتر') + '</small></div><div class="sub">' + esc(T(t.label)) + '</div><div class="sub">' + (t.capacity_l ? T('{0}% من {1} لتر', numf(t.pct, 0), numf(t.capacity_l)) : T('السعة غير محددة')) + '</div>' +
      '<div class="sub">' + T('{0} إضافة', t.adds_count) + ' — ' + (t.since ? T('منذ التفريغ في {0}', t.since) : T('لم يُفرَّغ بعد')) + '</div></div>').join('') + '</div>' +
      (d.tanks.length ? '' : '<div class="muted">' + T('عرّف نقاط التزويد مع الخام لتظهر الخزانات') + '</div>')) +
    '<div id="wt-det"></div>' +
    card(T('الداخل والمسحوب شهرياً (لتر)'), '<div id="wt-m"></div>', '<select id="wt-y">' + [0, 1, 2].map(i => String(+todayStr().slice(0, 4) - i)).map(y => '<option' + (y === year ? ' selected' : '') + '>' + y + '</option>').join('') + '</select>', true) +
    card(T('أرشيف السحب والتفريغ — {0}', year), '<div id="wt-a"></div>', '', true);
  const showDet = () => {
    $$('[data-wt]').forEach(x => x.classList.toggle('on', x.dataset.wt === sel));
    const t = d.tanks.find(x => x.site + '|' + x.tank === sel); if (!t) { $('#wt-det').innerHTML = ''; return; }
    $('#wt-det').innerHTML = card(TD(t.site) + ' — ' + T(t.label) + ': ' + T('الإضافات منذ آخر تفريغ ({0})', t.adds_count), '<div id="wt-ad"></div>', E ? btn(T('تسجيل سحب من هذا الخزان'), 'out', 'id="wt-pk2"', 'sm') : '', true);
    renderTable($('#wt-ad'), [{ key: 'date', label: T('التاريخ') }, { key: 'code', label: T('الآلية'), cls: 'pn' }, { label: T('الحجرة'), get: r => TD(r.compartment) }, { label: T('السائل'), get: r => TD(r.fluid) },
      { label: T('النوع'), get: r => T((OILMETA && OILMETA.kinds[r.kind]) || r.kind) }, { label: T('العادم (لتر)'), get: r => lit(r.waste_liters) }], t.adds, { empty: T('لا إضافات منذ آخر تفريغ') });
    if ($('#wt-pk2')) $('#wt-pk2').onclick = () => pickup(t);
  };
  $$('[data-wt]').forEach(x => { x.onclick = () => { sel = x.dataset.wt; showDet(); }; x.onkeydown = e => { if (e.key === 'Enter') x.onclick(); }; });
  await oilMeta();
  showDet();
  renderTable($('#wt-m'), [{ label: T('الشهر'), get: r => r.month }, { label: T('أسود — داخل'), get: r => lit(r.in_black) || '' }, { label: T('أسود — مسحوب'), get: r => lit(r.out_black) || '' },
    { label: T('غير أسود — داخل'), get: r => lit(r.in_clear) || '' }, { label: T('غير أسود — مسحوب'), get: r => lit(r.out_clear) || '' }], d.months.filter(r => r.month <= todayStr().slice(0, 7)), {});
  const acols = [{ key: 'date', label: T('التاريخ') }, { label: T('الخام'), get: r => TD(r.site) }, { label: T('الخزان'), get: r => T(d.tanks_labels[r.tank] || r.tank) },
    { label: T('لتر'), get: r => r.liters != null ? lit(r.liters) : '' }, { label: T('كغ'), get: r => r.weight_kg != null ? lit(r.weight_kg) : '' }, { label: T('المعتمد (لتر)'), get: r => lit(r.liters_eff) },
    { label: T('التقدير قبل السحب'), get: r => lit(r.est_before) }, { label: T('الفرق'), get: r => r.full_empty && r.est_before > 0 ? (r.liters_eff >= r.est_before ? '+' : '') + numf((r.liters_eff - r.est_before) / r.est_before * 100, 0) + '%' : '' },
    { label: T('النوع'), get: r => r.full_empty ? T('تفريغ كامل') : T('سحب جزئي') }, { key: 'party', label: T('الجهة المستلمة') }, { key: 'ref', label: T('المرجع') }, { key: 'user_name', label: T('أدخله') },
    { label: '', html: r => r.status === 'cancelled' ? badge(T('ملغى'), 'bad') + ' <span class="muted small">' + esc(r.cancel_reason) + '</span>' : (E ? '<button class="btn ghost sm" data-wx="' + r.id + '">' + T('إلغاء') + '</button>' : '') }];
  renderTable($('#wt-a'), acols, d.pickups, { empty: T('لا يوجد سحب مسجّل في هذه السنة') });
  $$('[data-wx]').forEach(b => b.onclick = async () => { const rs = await confirmBox(T('إلغاء عملية السحب؟'), { input: T('السبب'), danger: true }); if (!rs) return; try { await POST('/api/oils/waste/pickups/' + b.dataset.wx + '/cancel', { reason: rs }); toast(T('أُلغي')); render(); } catch (e) { toast(trErr(e.message), 'err'); } });
  $('#wt-y').onchange = () => go('#/oils/waste?year=' + $('#wt-y').value);
  const render = () => go('#/oils/waste?year=' + year + '&t=' + encodeURIComponent(sel) + '&_=' + Date.now());
  async function pickup(t0) {
    const opts = d.tanks.map(t => ({ v: t.site + '|' + t.tank, l: TD(t.site) + ' — ' + T(t.label) + ' (' + T('تقديرياً {0} لتر', lit(t.level_l)) + ')' }));
    const r = await formModal({ title: T('تسجيل سحب / تفريغ زيت عادم'), cols: 2, values: { tk: t0 ? t0.site + '|' + t0.tank : sel, date: todayStr(), full_empty: 1 }, fields: [
      { key: 'tk', label: T('الخزان'), type: 'select', options: opts, required: true, cls: 'span-all' }, { key: 'date', label: T('التاريخ'), type: 'date', required: true },
      { key: 'full_empty', label: T('تفريغ كامل (يُصفَّر المستوى)'), type: 'checkbox', hint: T('أزل الإشارة إذا سُحب جزء فقط') },
      { key: 'liters', label: T('الكمية المسحوبة (لتر)'), type: 'number', min: 0 }, { key: 'weight_kg', label: T('أو الوزن (كغ)'), type: 'number', min: 0, hint: T('يُحوَّل للتر بكثافة {0} كغ/لتر', numf(d.density, 2)) },
      { key: 'party', label: T('الجهة المستلمة / الشركة'), ph: T('مثال: شركة تدوير الزيوت') }, { key: 'ref', label: T('رقم الوصل / المرجع'), ltr: true }, { key: 'notes', label: T('ملاحظات'), cls: 'span-all' }],
      onSubmit: async v => { const [site, tank] = v.tk.split('|'); return POST('/api/oils/waste/pickups', Object.assign({}, v, { site, tank })); } });
    if (r && r.id) { toast(T('سُجّل السحب: {0} لتر (التقدير كان {1})', lit(r.liters_eff), lit(r.est_before))); render(); }
  }
  if ($('#wt-pk')) $('#wt-pk').onclick = () => pickup(null);
  if ($('#wt-cap')) $('#wt-cap').onclick = async () => {
    const fields = d.tanks.map((t, i) => ({ key: 'c' + i, label: TD(t.site) + ' — ' + T(t.label) + ' (' + T('لتر') + ')', type: 'number', min: 0 })).concat([{ key: 'density', label: T('كثافة الزيت العادم (كغ/لتر)'), type: 'number', step: '0.01', hint: T('لتحويل الوزن إلى لترات — الافتراضي 0.9') }]);
    const vals = { density: d.density }; d.tanks.forEach((t, i) => { vals['c' + i] = t.capacity_l || ''; });
    const r = await formModal({ title: T('سعات خزانات الزيت العادم'), cols: 2, fields, values: vals,
      onSubmit: v => PUT('/api/oils/waste/tanks', { density: v.density, tanks: d.tanks.map((t, i) => ({ site: t.site, tank: t.tank, capacity_l: v['c' + i] })) }) });
    if (r && r.ok) { toast(T('حُفظ')); render(); }
  };
  $('#wt-pr').onclick = () => printDoc(T('أرشيف سحب الزيت العادم — {0}', year), '', '<table class="p-table"><thead><tr>' + acols.slice(0, -1).map(c => '<th>' + esc(c.label) + '</th>').join('') + '</tr></thead><tbody>' +
    d.pickups.filter(p => p.status === 'active').map(p => '<tr>' + acols.slice(0, -1).map(c => '<td>' + esc(c.get ? c.get(p) : (p[c.key] || '')) + '</td>').join('') + '</tr>').join('') + '</tbody></table>');
}, OIL_READ);
