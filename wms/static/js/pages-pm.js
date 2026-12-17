/* ================================================ الصيانة الوقائية: الاستحقاق، الإعداد، العدادات، التنفيذ، السجل، عينات الزيت S.O.S */
const PM_STATE = { overdue: ['متأخرة', 'bad'], due: ['مستحقة الآن', 'warn'], soon: ['قريبة', 'info'], ok: ['ضمن الموعد', 'ok'] };
let PM_META = null;
async function pmMeta() { if (!PM_META) PM_META = await GET('/api/pm/meta'); return PM_META; }
function pmState(s) { const x = PM_STATE[s] || [s, '']; return badge(T(x[0]), x[1]); }
function pmTabs(cur) {
  const t = [['/pm', 'لوحة الاستحقاق', 'clip'], ['/pm/meters', 'تحديث العدادات', 'gear'], ['/pm/service', 'تنفيذ صيانة', 'wrench'], ['/pm/history', 'سجل الصيانات', 'doc'], ['/pm/sos', 'عينات الزيت S.O.S', 'drop'], ['/pm/reports', 'تقارير الصيانة والاستهلاك', 'chart'], ['/pm/setup', 'إعداد الصيانات', 'edit']];
  return '<div class="chips pm-tabs no-print">' + t.map(x => '<a class="chip' + (x[0] === cur ? ' on' : '') + '" href="#' + x[0] + '">' + icon(x[2], 14) + ' ' + T(x[1]) + '</a>').join('') + '</div>';
}

/* ------------------------------------------------ لوحة الاستحقاق + توفر المواد */
route('/pm', async q => {
  const [rows, pend] = await Promise.all([GET('/api/pm/due'), GET('/api/pm/samples-pending')]); let days = Number(q.days || 14);
  const n = s => rows.filter(r => r.state === s).length;
  main().innerHTML = pageHead(T('الصيانة الوقائية'), T('مواعيد الصيانة حسب عداد كل آلية، وتوفر الفلاتر والزيوت قبل موعدها')) + pmTabs('/pm') +
    '<div class="kpis">' + kpi(T('متأخرة'), numf(n('overdue')), T('تجاوزت موعدها'), n('overdue') ? 'bad' : 'ok') + kpi(T('مستحقة الآن'), numf(n('due')), '', n('due') ? 'warn' : '') +
    kpi(T('قريبة'), numf(n('soon')), '', '') + kpi(T('عينات زيت بانتظار النتيجة'), numf(pend.length), pend.some(x => x.late) ? T('{0} تأخرت أكثر من {1} يوماً', pend.filter(x => x.late).length, (pend[0] || {}).late_days || 10) : '', pend.some(x => x.late) ? 'warn' : '', '#/pm/sos') + '</div>' +
    (rows.length ? '' : '<div class="alert info">' + T('لم يُعدّ برنامج صيانة لأي آلية بعد. ابدأ من «إعداد الصيانات»: اختر الآلية، وفعّل فتراتها، واكتب الفلاتر والزيوت لكل فترة.') + '</div>') +
    card(T('مواعيد الصيانة'), '<div id="pm-t"></div>', '', true) +
    (pend.length ? card(T('عينات زيت بانتظار نتيجة المختبر'), '<div id="pm-sp"></div>', '', true) : '') +
    card(T('توفر المواد للصيانات القادمة'), '<div class="filters" style="padding:0 0 8px"><div class="fld"><label>' + T('خلال') + '</label><select id="pm-d">' + [7, 14, 30, 60].map(d => '<option value="' + d + '"' + (d === days ? ' selected' : '') + '>' + T('{0} يوماً', d) + '</option>').join('') + '</select></div></div><div id="pm-f"></div>', '<span id="pm-pr"></span>');
  const cols = [{ key: 'code', label: T('الآلية'), cls: 'pn' }, { label: T('النوع'), get: r => TD(r.type) + ' ' + (r.model || '') }, { key: 'hour_meter', label: T('العداد الحالي'), type: 'num' }, { key: 'meter_date', label: T('آخر تحديث للعداد') },
    { label: T('الصيانة القادمة'), html: r => '<b>' + numf(r.next_level) + '</b> ' + T('ساعة'), xget: r => r.next_level }, { key: 'due_at', label: T('عند العداد'), type: 'num' },
    { label: T('المتبقي (ساعة)'), html: r => '<b class="' + (r.left_hours < 0 ? 'bad-ink' : r.state === 'due' ? 'warn-ink' : '') + '">' + numf(r.left_hours) + '</b>', xget: r => r.left_hours },
    { key: 'est_date', label: T('التاريخ المتوقع') }, { label: T('الحالة'), html: r => pmState(r.state), xget: r => T((PM_STATE[r.state] || [''])[0]) },
    { label: T('آخر صيانة'), get: r => r.last_level ? numf(r.last_level) + ' — ' + r.last_date : '—' },
    { label: '', html: r => can('issue_create', 'machines_manage') ? '<a class="btn sm primary" href="#/pm/service?m=' + r.machine_id + '&level=' + r.next_level + '">' + T('تنفيذ') + '</a>' : '', export: false }];
  if (pend.length) renderTable($('#pm-sp'), [{ key: 'code', label: T('الآلية'), cls: 'pn' }, { label: T('الحجرة'), get: r => T(r.compartment_label) }, { key: 'lab_no', label: T('رقم العينة'), cls: 'pn' }, { key: 'date', label: T('تاريخ العينة') },
    { label: T('الانتظار'), html: r => '<b class="' + (r.late ? 'bad-ink' : '') + '">' + T('{0} يوم', r.waiting_days) + '</b>', xget: r => r.waiting_days },
    { label: '', html: r => can('wo_manage', 'machines_manage') ? '<a class="btn sm primary" href="#/pm/sos/' + r.id + '?result=1">' + T('إدخال النتيجة') + '</a>' : '', export: false }], pend, { onRow: r => go('#/pm/sos/' + r.id), rowClass: r => r.late ? 'low' : '' });
  renderTable($('#pm-t'), cols, rows, { onRow: r => go('#/pm/setup?m=' + r.machine_id), rowClass: r => r.state === 'overdue' ? 'low' : '', empty: T('لا توجد آليات ببرنامج صيانة') });
  const loadF = async () => {
    const f = await GET('/api/pm/forecast' + qs({ days }));
    $('#pm-pr').innerHTML = f.shortages && can('pr_create') ? btn(T('طلب شراء بالنواقص ({0})', f.shortages), 'cart', 'data-go="#/prs/new?pm=' + days + '"', 'sm primary') : '';
    $('#pm-f').innerHTML = (f.services.length ? '<div class="tbl-hint">' + T('صيانات متوقعة خلال {0} يوماً:', days) + ' ' + f.services.map(s => '<b>' + esc(s.code) + '</b> (' + numf(s.level) + ')').join('، ') + '</div>' : '') + '<div id="pm-ft"></div>';
    renderTable($('#pm-ft'), [{ key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { label: T('الصنف'), get: r => itemName(r) }, { key: 'need', label: T('المطلوب'), type: 'qty' }, { key: 'stock_qty', label: T('الرصيد'), type: 'qty' },
      { label: T('النقص'), html: r => r.short > 0 ? '<b class="bad-ink">' + qty(r.short) + '</b>' : '<span class="ok-ink">✓</span>', xget: r => r.short }, { label: T('الوحدة'), get: r => TD(r.unit) }, { key: 'machines', label: T('للآليات') }],
      f.items, { rowClass: r => r.short > 0 ? 'low' : '', empty: T('لا توجد صيانات مستحقة في هذه الفترة') });
    if ((f.fluids || []).length) { $('#pm-f').insertAdjacentHTML('beforeend', '<div class="tbl-hint" style="margin-top:10px"><b>' + T('زيوت الصيانات المتوقعة (لتر)') + '</b></div><div id="pm-ff"></div>');
      renderTable($('#pm-ff'), [{ label: T('السائل'), get: r => TD(r.fluid) }, { key: 'liters', label: T('المطلوب (لتر)'), type: 'num' }, { label: T('في المستودع (لتر)'), get: r => r.stock_liters == null ? T('غير مربوط بصنف') : numf(r.stock_liters) },
        { label: T('النقص'), html: r => r.short > 0 ? '<b class="bad-ink">' + numf(r.short) + '</b>' : r.short === 0 ? '<span class="ok-ink">✓</span>' : '', xget: r => r.short }, { key: 'machines', label: T('للآليات') }], f.fluids, { rowClass: r => r.short > 0 ? 'low' : '' }); }
  };
  $('#pm-d').onchange = () => { days = Number($('#pm-d').value); loadF(); };
  await loadF();
}, ['machines_view', 'wo_view', 'wo_manage', 'machines_manage', 'issue_create']);

/* ------------------------------------------------ إعداد الصيانات لكل آلية */
route('/pm/setup', async q => {
  const meta = await pmMeta(), E = can('maint_settings');
  main().innerHTML = pageHead(T('إعداد الصيانات'), T('لكل آلية: الفترات (250، 500، 1000…) وفلاتر وزيوت كل فترة. الصيانة الأكبر تشمل مواد الأصغر تلقائياً: صيانة 1000 = مواد 250 + 500 + 1000.')) + pmTabs('/pm/setup') +
    '<div class="filters card" style="padding:10px 14px"><div class="fld span2"><label>' + T('الآلية') + '</label><div id="ps-m"></div></div><div id="ps-info" class="fld grow"></div></div><div id="ps-body"></div>';
  let mach = null, plans = [];
  const draw = () => {
    const ivs = Array.from(new Set(meta.intervals.concat(plans.map(p => p.interval)))).sort((a, b) => a - b);
    $('#ps-body').innerHTML = ivs.map(iv => { const p = plans.find(x => x.interval === iv) || { interval: iv, active: 0, items: [] }; const on = !!p.active;
      return '<div class="card pm-iv' + (on ? ' on' : '') + '" data-iv="' + iv + '"><div class="hd"><h3><label class="check"><input type="checkbox" data-on' + (on ? ' checked' : '') + (E ? '' : ' disabled') + '> ' + T('صيانة {0} ساعة', numf(iv)) + '</label></h3><div class="actions">' + (on ? '<label class="small pm-months">' + T('أو كل') + ' <input type="number" min="0" max="60" step="1" data-months value="' + esc(p.months || '') + '" placeholder="—" style="width:58px"' + (E ? '' : ' disabled') + '> ' + T('شهر، أيهما أسبق') + '</label> <span class="muted small">' + T('{0} صنف', p.items.length) + '</span>' : '') + '</div></div>' +
        '<div class="bd"' + (on ? '' : ' hidden') + '><div class="tbl-wrap"><table class="tbl"><thead><tr><th>' + T('رقم القطعة') + '</th><th>' + T('الصنف') + '</th><th>' + T('الكمية') + '</th><th>' + T('الوحدة') + '</th><th>' + T('الرصيد') + '</th><th>' + T('ملاحظة') + '</th><th></th></tr></thead><tbody>' +
        p.items.map((it, i) => '<tr data-i="' + i + '"><td class="pn">' + esc(it.part_no) + '</td><td>' + esc(itemName(it)) + '</td><td><input class="qty-in" type="number" min="0" step="any" data-f="qty" value="' + esc(it.qty) + '"' + (E ? '' : ' disabled') + '></td><td>' + esc(TD(it.unit)) + '</td><td>' + qty(it.stock_qty) + '</td><td><input type="text" data-f="notes" value="' + esc(it.notes || '') + '"' + (E ? '' : ' disabled') + '></td><td>' + (E ? '<button class="btn ghost sm" data-del="' + i + '">×</button>' : '') + '</td></tr>').join('') +
        '</tbody></table></div>' + (E ? '<div class="pm-add"><input type="text" data-add placeholder="' + T('أضف فلتراً أو زيتاً: رقم القطعة أو الاسم…') + '"></div>' : '') + '</div></div>'; }).join('') +
      (E ? '<div class="card"><div class="bd" style="display:flex;gap:8px;flex-wrap:wrap">' + btn(T('حفظ برنامج الصيانة'), 'check', 'id="ps-save"', 'primary') + btn(T('نسخ إلى آليات أخرى'), 'doc', 'id="ps-copy"') + btn(T('إضافة فترة أخرى'), 'plus', 'id="ps-add"') +
        btn(T('تسجيل آخر صيانة سابقة'), 'clip', 'data-go="#/pm/service?m=' + mach.id + '&record=1"') + '<div class="err" id="ps-e"></div></div></div>' : '');
    $$('.pm-iv').forEach(c => {
      const iv = Number(c.dataset.iv); const get = () => { let p = plans.find(x => x.interval === iv); if (!p) { p = { interval: iv, active: 1, items: [] }; plans.push(p); } return p; };
      $('[data-on]', c).onchange = e => { get().active = e.target.checked ? 1 : 0; draw(); };
      const mo = $('[data-months]', c); if (mo) mo.oninput = () => { get().months = Number(mo.value) || 0; };
      $$('input[data-f]', c).forEach(inp => inp.oninput = () => { get().items[Number(inp.closest('tr').dataset.i)][inp.dataset.f] = inp.value; });
      $$('[data-del]', c).forEach(b => b.onclick = () => { get().items.splice(Number(b.dataset.del), 1); draw(); });
      const a = $('[data-add]', c); if (a) autocomplete(a, { source: src.items, render: rnd.item, pick: it => { const p = get(); if (!p.items.some(x => x.item_id === it.id)) p.items.push({ item_id: it.id, part_no: it.part_no, name: it.name, name_en: it.name_en, unit: it.unit, stock_qty: it.qty, qty: 1, notes: '' }); draw(); const na = $('.pm-iv[data-iv="' + iv + '"] [data-add]'); if (na) na.focus(); } });
    });
    if (!E) return;
    $('#ps-add').onclick = async () => { const r = await confirmBox(T('عدد ساعات الفترة الجديدة (مثال: 3000)'), { input: T('الساعات') }); const v = Number(r); if (v > 0 && !plans.some(p => p.interval === v)) { plans.push({ interval: v, active: 1, items: [] }); draw(); } };
    $('#ps-save').onclick = async () => {
      try { const r = await PUT('/api/pm/plans/' + mach.id, { plans: plans.filter(p => p.active || p.items.length).map(p => ({ interval: p.interval, active: p.active, label: p.label || '', months: p.months || 0, items: p.items.map(i => ({ item_id: i.item_id, qty: i.qty, notes: i.notes || '' })) })) });
        plans = r.plans; toast(T('تم حفظ برنامج صيانة {0}', mach.code)); draw(); } catch (e) { $('#ps-e').textContent = trErr(e.message); }
    };
    $('#ps-copy').onclick = async () => {
      const ms = (await GET('/api/machines' + qs({ limit: 500 }))).filter(x => x.id !== mach.id && x.active !== 0);
      modal({ title: T('نسخ برنامج صيانة {0} إلى…', mach.code), size: 'lg', body: '<div class="tbl-hint">' + T('يُستبدل برنامج الصيانة في الآليات المختارة ببرنامج هذه الآلية. الآليات من نفس الموديل محددة مسبقاً. احفظ هنا أولاً قبل النسخ.') + '</div><div class="pm-copy">' +
        ms.map(x => '<label class="check"><input type="checkbox" value="' + x.id + '"' + (x.model && x.model === mach.model ? ' checked' : '') + '> <b class="ltr">' + esc(x.code) + '</b> ' + esc(TD(x.type)) + ' ' + esc(x.model || '') + '</label>').join('') + '</div><div class="err" id="pc-e"></div>',
        actions: [{ label: T('نسخ'), cls: 'primary', onClick: async (close, box) => { const t = $$('input:checked', box).map(i => i.value); if (!t.length) { $('#pc-e', box).textContent = T('اختر آلية واحدة على الأقل'); return; }
          try { const r = await POST('/api/pm/plans/' + mach.id + '/copy', { targets: t }); close(); toast(T('نُسخ البرنامج إلى {0} آلية', r.copied)); } catch (e) { $('#pc-e', box).textContent = trErr(e.message); } } }] });
    };
  };
  const load = async m => { mach = m; if (!m) { $('#ps-body').innerHTML = '<div class="empty-state">' + T('اختر الآلية لعرض برنامج صيانتها') + '</div>'; $('#ps-info').innerHTML = ''; return; }
    const r = await GET('/api/pm/plans/' + m.id); mach = r; plans = r.plans;
    $('#ps-info').innerHTML = '<label>&nbsp;</label><div><b class="ltr">' + esc(r.code) + '</b> — ' + esc(TD(r.type)) + ' ' + esc(r.model || '') + ' · ' + T('العداد') + ': <b>' + numf(r.hour_meter) + '</b></div>'; draw(); };
  pickerField($('#ps-m'), 'machines', { ph: T('رقم الآلية أو اللوحة…'), onChange: load });
  if (q.m) { const r = await GET('/api/pm/plans/' + q.m); pickerField($('#ps-m'), 'machines', { value: r, show: m => '<b class="ltr">' + esc(m.code) + '</b>', onChange: load }); await load(r); } else load(null);
}, ['machines_view', 'wo_view', 'wo_manage', 'machines_manage', 'issue_create']);

/* ------------------------------------------------ تحديث العدادات */
route('/pm/meters', async () => {
  const ms = (await GET('/api/machines' + qs({ limit: 500 }))).filter(m => m.active !== 0 && (m.fleet || 'heavy') !== 'cost_center');
  main().innerHTML = pageHead(T('تحديث العدادات'), T('أدخل قراءات العدادات الجديدة لكل الآليات دفعة واحدة. القراءة لا يمكن أن تكون أقل من الحالية. تُسجّل القراءة تلقائياً أيضاً مع كل سند إخراج فيه عداد.')) + pmTabs('/pm/meters') +
    '<div class="filters card" style="padding:10px 14px"><div class="fld grow"><input type="search" id="mt-q" placeholder="' + T('ابحث برقم الآلية أو الموديل') + '"></div></div>' +
    '<div class="card"><div class="bd flush"><div class="tbl-wrap"><table class="tbl" id="mt-t"><thead><tr><th>' + T('الآلية') + '</th><th>' + T('النوع') + '</th><th>' + T('القراءة الحالية') + '</th><th>' + T('القراءة الجديدة') + '</th><th>' + T('التاريخ') + '</th></tr></thead><tbody>' +
    ms.map(m => '<tr data-id="' + m.id + '"><td class="pn">' + esc(m.code) + '</td><td class="mt-ty">' + esc(TD(m.type)) + ' ' + esc(m.model || '') + '</td><td class="num">' + numf(m.hour_meter) + ' <span class="mini">' + esc(meterLbl(m.meter_unit)) + '</span></td><td><input class="qty-in" type="number" min="0" step="any" data-r placeholder="' + numf(m.hour_meter) + '"></td><td><input type="date" data-d value="' + todayStr() + '"></td></tr>').join('') +
    '</tbody></table></div></div><div class="bd mt-save"><div class="err" id="mt-e"></div>' + btn(T('حفظ القراءات'), 'check', 'id="mt-s"', 'primary') + '</div></div>';
  $('#mt-q').oninput = () => { const f = $('#mt-q').value.trim().toUpperCase(); $$('#mt-t tr[data-id]').forEach(tr => { tr.style.display = !f || tr.textContent.toUpperCase().includes(f) ? '' : 'none'; }); };
  let ref = newRef();
  $('#mt-s').onclick = () => busyBtn($('#mt-s'), async () => {
    const readings = $$('#mt-t tr[data-id]').map(tr => ({ machine_id: tr.dataset.id, reading: $('[data-r]', tr).value, date: $('[data-d]', tr).value })).filter(r => r.reading !== '');
    if (!readings.length) { $('#mt-e').textContent = T('لم تُدخل أي قراءة'); return; }
    try { const r = await POST('/api/pm/meters', { readings, client_ref: ref }); ref = newRef(); $('#mt-e').innerHTML = r.errors.map(x => esc(trErr(x))).join('<br>'); toast(T('حُفظت {0} قراءة', r.saved)); if (!r.errors.length) go('#/pm'); } catch (e) { $('#mt-e').textContent = trErr(e.message); }
  });
}, ['machines_manage', 'wo_manage', 'issue_create']);

/* ------------------------------------------------ تنفيذ صيانة */
route('/pm/service', async q => {
  const rec = String(q.record) === '1';
  main().innerHTML = pageHead(rec ? T('تسجيل صيانة سابقة') : T('تنفيذ صيانة وقائية'), rec ? T('لتثبيت نقطة البداية: سجّل آخر صيانة نُفذت ومستواها وعدادها، بدون صرف مواد.') : T('تُصرف مواد الصيانة بسند إخراج واحد على الآلية، ويُحدَّث موعد الصيانة القادمة تلقائياً.')) + pmTabs('/pm/service') +
    card(T('بيانات الصيانة'), '<div class="form-grid g4f"><div class="fld span2"><label>' + T('الآلية') + ' <span class="req">*</span></label><div id="sv-m"></div></div>' +
      '<div class="fld"><label>' + T('مستوى الصيانة (ساعة)') + ' <span class="req">*</span></label><select id="sv-l"></select></div><div class="fld"><label>' + T('العداد عند الصيانة') + ' <span class="req">*</span></label><input type="number" step="any" id="sv-hm"></div>' +
      '<div class="fld"><label>' + T('التاريخ') + '</label><input type="date" id="sv-d" value="' + todayStr() + '"></div><div class="fld span2"><label>' + (rec ? T('الفني') : T('المستلم / الفني')) + (rec ? '' : ' <span class="req">*</span>') + '</label><div id="sv-e"></div></div>' +
      '<div class="fld"><label>&nbsp;</label><label class="check"><input type="checkbox" id="sv-rec"' + (rec ? ' checked' : '') + '> ' + T('تسجيل فقط بدون صرف مواد') + '</label></div>' +
      '<div class="fld span-all"><label>' + T('ملاحظات') + '</label><input type="text" id="sv-n"></div></div>') +
    '<div id="sv-kit"></div><div id="sv-fl"></div><div class="card"><div class="bd"><div class="err" id="sv-err"></div>' + btn(T('حفظ'), 'check', 'id="sv-s"', 'primary') + '</div></div>';
  const st = { m: null, kit: [], fl: [], points: [] };
  const drawFl = () => {
    if ($('#sv-rec').checked || !st.fl.length) { $('#sv-fl').innerHTML = ''; return; }
    const pts = st.points.filter(p => !st.m || !st.m.site || !p.site || p.site === st.m.site);
    $('#sv-fl').innerHTML = card(T('زيوت الصيانة باللتر (غيار دوري)'), '<div class="form-grid g3f" style="padding:10px 14px 0"><div class="fld span2"><label>' + T('نقطة التزويد التي صُرفت منها') + ' <span class="req">*</span></label><select id="sv-pt">' +
      (pts.length ? pts : st.points).map(p => '<option value="' + p.id + '">' + esc(TD(p.name)) + '</option>').join('') + '</select></div></div>' +
      '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>' + T('الحجرة') + '</th><th>' + T('السائل') + '</th><th>' + T('اللترات') + '</th><th>' + T('في المستودع (لتر)') + '</th><th></th></tr></thead><tbody>' +
      st.fl.map((f, i) => '<tr data-f="' + i + '" class="' + (f.available === false ? 'low' : '') + '"><td>' + esc(TD(f.compartment)) + '</td><td>' + esc(TD(f.fluid)) + '</td><td><input class="qty-in" type="number" min="0" step="any" value="' + esc(f.liters) + '"></td><td>' +
        (f.stock_liters == null ? '<span class="muted">' + T('غير مربوط بصنف') + '</span>' : numf(f.stock_liters)) + '</td><td>' + (f.available === false ? '<b class="bad-ink">' + T('ناقص') + '</b>' : f.available ? '<span class="ok-ink">✓</span>' : '') + '</td></tr>').join('') +
      '</tbody></table></div><div class="tbl-hint">' + T('تُسجَّل كغيار دوري على الآلية وتُخصم من رصيد النقطة، ويُحسب منها الزيت العادم — لا حاجة لإدخالها مرة أخرى في النموذج اليومي.') + '</div>', '', true);
    $$('#sv-fl tr[data-f] input').forEach(inp => inp.oninput = () => { st.fl[Number(inp.closest('tr').dataset.f)].liters = inp.value; });
  };
  const ep = pickerField($('#sv-e'), 'employees', { ph: T('اسم الفني…'), freeText: true });
  const drawKit = () => {
    if ($('#sv-rec').checked) { $('#sv-kit').innerHTML = ''; return; }
    $('#sv-kit').innerHTML = card(T('مواد الصيانة'), '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>' + T('رقم القطعة') + '</th><th>' + T('الصنف') + '</th><th>' + T('من فترة') + '</th><th>' + T('الكمية') + '</th><th>' + T('الرصيد') + '</th><th></th></tr></thead><tbody>' +
      st.kit.map((k, i) => '<tr data-i="' + i + '" class="' + (Number(k.qty) > Number(k.stock_qty) ? 'low' : '') + '"><td class="pn">' + esc(k.part_no) + '</td><td>' + esc(itemName(k)) + '</td><td>' + esc((k.intervals || []).join('، ')) + '</td><td><input class="qty-in" type="number" min="0" step="any" value="' + esc(k.qty) + '"></td><td>' + qty(k.stock_qty) + ' ' + esc(TD(k.unit)) + '</td><td><button class="btn ghost sm" data-del="' + i + '">×</button></td></tr>').join('') +
      '</tbody></table></div><div class="pm-add"><input type="text" id="sv-add" placeholder="' + T('أضف مادة أخرى…') + '"></div>' + (st.kit.length ? '' : '<div class="muted">' + T('لا توجد مواد معرّفة لهذه الصيانة — أضفها من «إعداد الصيانات».') + '</div>'));
    $$('#sv-kit tr[data-i] input').forEach(inp => inp.oninput = () => { st.kit[Number(inp.closest('tr').dataset.i)].qty = inp.value; });
    $$('#sv-kit [data-del]').forEach(b => b.onclick = () => { st.kit.splice(Number(b.dataset.del), 1); drawKit(); });
    autocomplete($('#sv-add'), { source: src.items, render: rnd.item, pick: it => { st.kit.push({ item_id: it.id, part_no: it.part_no, name: it.name, name_en: it.name_en, unit: it.unit, stock_qty: it.qty, qty: 1, intervals: [] }); drawKit(); } });
  };
  const loadKit = async () => {
    if (!st.m || !$('#sv-l').value) { st.kit = []; st.fl = []; drawKit(); drawFl(); return; }
    st.kit = await GET('/api/pm/kit/' + st.m.id + qs({ level: $('#sv-l').value })); drawKit();
    try { const r = await GET('/api/pm/kit-fluids/' + st.m.id + qs({ level: $('#sv-l').value })); st.fl = r.fluids; st.points = r.points; } catch (e) { st.fl = []; }
    drawFl();
  };
  const onM = async m => {
    st.m = m; const sel = $('#sv-l'); sel.innerHTML = '';
    if (!m) { loadKit(); return; }
    const p = await GET('/api/pm/plans/' + m.id); const ivs = p.plans.filter(x => x.active).map(x => x.interval);
    const due = (await GET('/api/pm/due')).find(x => x.machine_id === m.id);
    sel.innerHTML = ivs.length ? ivs.map(iv => '<option value="' + iv + '"' + (String(q.level || (due && due.next_level)) === String(iv) ? ' selected' : '') + '>' + numf(iv) + '</option>').join('') : '<option value="">' + T('لا يوجد برنامج صيانة') + '</option>';
    $('#sv-hm').value = q.hm || p.hour_meter || ''; loadKit();
  };
  pickerField($('#sv-m'), 'machines', { ph: T('رقم الآلية…'), onChange: onM });
  if (q.m) { const p = await GET('/api/pm/plans/' + q.m); pickerField($('#sv-m'), 'machines', { value: p, show: m => '<b class="ltr">' + esc(m.code) + '</b>', onChange: onM }); await onM(p); }
  $('#sv-l').onchange = loadKit; $('#sv-rec').onchange = () => { drawKit(); drawFl(); }; drawKit();
  $('#sv-s').onclick = async () => {
    if (!st.m) { $('#sv-err').textContent = T('اختر الآلية'); return; }
    const e = ep.get(), b = { machine_id: st.m.id, level: $('#sv-l').value, hour_meter: $('#sv-hm').value, date: $('#sv-d').value, notes: $('#sv-n').value.trim(), record_only: $('#sv-rec').checked ? 1 : 0,
      employee_id: e ? e.id : '', receiver_name: e ? e.name : ep.text(), technician: e ? e.name : ep.text(), lines: st.kit.map(k => ({ item_id: k.item_id, qty: k.qty })) };
    if (!b.record_only && st.fl.length && $('#sv-pt')) { b.point_id = $('#sv-pt').value; b.fluids = st.fl.map(f => ({ compartment: f.compartment, fluid_id: f.fluid_id, liters: f.liters })); }
    if (!b.record_only && !b.receiver_name) { $('#sv-err').textContent = T('حدد المستلم / الفني'); return; }
    const done = async r => { toast(T('تم تسجيل الصيانة {0}', r.no) + (r.voucher_no ? ' — ' + r.voucher_no : ''));
      if (await confirmBox(T('هل أخذت عينة زيت S.O.S في هذه الصيانة؟ يمكنك تسجيلها وإرفاق التقرير الآن أو لاحقاً.'), { ok: T('تسجيل عينة') })) go('#/pm/sos?new=1&m=' + st.m.id + '&service=' + r.id + '&hm=' + b.hour_meter); else go('#/pm'); };
    try { await done(await POST('/api/pm/services', b)); }
    catch (er) { if (er.code === 'reserved' && await confirmBox(er.message, { danger: true })) { try { b.override_reserved = 1; await done(await POST('/api/pm/services', b)); return; } catch (e2) { er = e2; } } $('#sv-err').textContent = trErr(er.message); }
  };
}, ['issue_create', 'machines_manage', 'wo_manage']);

/* ------------------------------------------------ سجل الصيانات */
route('/pm/history', async q => {
  main().innerHTML = pageHead(T('سجل الصيانات الوقائية'), '') + pmTabs('/pm/history') + '<div class="filters card" style="padding:10px 14px"><div class="fld span2"><label>' + T('الآلية') + '</label><div id="ph-m"></div></div></div><div class="card"><div class="bd flush" id="ph-t"></div></div>';
  let mid = q.m || '';
  const cols = [{ key: 'no', label: T('الرقم'), cls: 'pn' }, { key: 'date', label: T('التاريخ') }, { key: 'code', label: T('الآلية'), cls: 'pn' }, { label: T('المستوى'), get: r => numf(r.level) }, { key: 'intervals', label: T('الفترات المنفذة') },
    { key: 'hour_meter', label: T('العداد'), type: 'num' }, { label: T('سند الإخراج'), html: r => r.voucher_id ? '<a class="pn" href="#/vouchers/' + r.voucher_id + '">' + esc(r.voucher_no) + '</a>' : '<span class="muted">' + T('تسجيل فقط') + '</span>', xget: r => r.voucher_no || '' },
    { key: 'cost', label: T('الكلفة'), type: 'money' }, { key: 'technician', label: T('الفني') }, { label: T('عينات زيت'), get: r => r.samples || '' }, { label: T('الحالة'), html: r => r.status === 'cancelled' ? badge(T('ملغاة'), 'bad') : badge(T('منفذة'), 'ok'), xget: r => r.status },
    { label: '', html: r => r.status === 'active' && can('machines_manage', 'wo_manage') ? '<button class="btn ghost sm" data-c="' + r.id + '">' + T('إلغاء') + '</button>' : '', export: false }];
  const load = async () => { const rows = await GET('/api/pm/services' + qs({ machine_id: mid })); renderTable($('#ph-t'), COSTS() ? cols : cols.filter(c => c.type !== 'money'), rows, { rowClass: r => r.status === 'cancelled' ? 'cancelled' : '', empty: T('لا توجد صيانات مسجلة') });
    $$('#ph-t [data-c]').forEach(b => b.onclick = async e => { e.stopPropagation(); const r = await confirmBox(T('إلغاء تسجيل الصيانة؟ إن كان لها سند إخراج فألغِه أولاً.'), { input: T('سبب الإلغاء'), danger: true }); if (!r) return; try { await POST('/api/pm/services/' + b.dataset.c + '/cancel', { reason: r }); load(); } catch (er) { toastErr(er); } }); };
  pickerField($('#ph-m'), 'machines', { ph: T('كل الآليات'), onChange: m => { mid = m ? m.id : ''; load(); } });
  await load();
}, ['machines_view', 'wo_view', 'wo_manage', 'machines_manage', 'issue_create']);

/* ------------------------------------------------ عينات الزيت S.O.S */
function trendChart(points, label) {
  // نقاط [{x:التاريخ, y:القيمة, s:الحالة}] — خط واحد بعلامات، وآخر قيمة مكتوبة
  const W = 300, H = 120, pl = 34, pr = 12, pt = 14, pb = 20, ys = points.map(p => p.y), mx = Math.max(...ys), mn = Math.min(...ys, 0), rg = (mx - mn) || 1;
  const X = i => pl + (points.length === 1 ? (W - pl - pr) / 2 : i * (W - pl - pr) / (points.length - 1)), Y = v => pt + (H - pt - pb) * (1 - (v - mn) / rg);
  const path = points.map((p, i) => (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(p.y).toFixed(1)).join(' '), last = points[points.length - 1];
  return '<div class="trend"><div class="trend-h">' + esc(label) + ' <b>' + numf(last.y, 2) + '</b></div><svg viewBox="0 0 ' + W + ' ' + H + '" class="trend-svg" role="img" aria-label="' + esc(label) + '">' +
    '<line x1="' + pl + '" y1="' + Y(mn) + '" x2="' + (W - pr) + '" y2="' + Y(mn) + '" class="ax"/><text x="' + (pl - 4) + '" y="' + (Y(mx) + 4) + '" class="tk" text-anchor="end">' + numf(mx, 1) + '</text><text x="' + (pl - 4) + '" y="' + (Y(mn) + 4) + '" class="tk" text-anchor="end">' + numf(mn, 1) + '</text>' +
    '<path d="' + path + '" class="ln"/>' + points.map((p, i) => '<circle cx="' + X(i).toFixed(1) + '" cy="' + Y(p.y).toFixed(1) + '" r="' + (i === points.length - 1 ? 5 : 4) + '" class="pt ' + (p.s || '') + '"><title>' + esc(p.x + ' — ' + numf(p.y, 2)) + '</title></circle>').join('') +
    '<text x="' + pl + '" y="' + (H - 5) + '" class="tk">' + esc(points[0].x.slice(2)) + '</text>' + (points.length > 1 ? '<text x="' + (W - pr) + '" y="' + (H - 5) + '" class="tk" text-anchor="end">' + esc(last.x.slice(2)) + '</text>' : '') + '</svg></div>';
}
async function sosForm(s, pre) {
  const meta = await pmMeta(); s = s || {}; pre = pre || {}; const v = s.values || {};
  return new Promise(res => modal({ title: s.id ? T('تعديل عينة الزيت {0}', s.lab_no || '') : T('عينة زيت S.O.S جديدة'), size: 'lg',
    body: '<div class="form-grid g4f"><div class="fld span2"><label>' + T('الآلية') + ' <span class="req">*</span></label><div id="so-m"></div></div><div class="fld"><label>' + T('الحجرة') + ' <span class="req">*</span></label><select id="so-c">' + Object.keys(meta.compartments).map(k => '<option value="' + k + '"' + ((s.compartment || pre.compartment || 'engine') === k ? ' selected' : '') + '>' + T(meta.compartments[k]) + '</option>').join('') + '</select></div>' +
      '<div class="fld"><label>' + T('تاريخ العينة') + '</label><input type="date" id="so-d" value="' + esc(s.date || todayStr()) + '"></div><div class="fld"><label>' + T('رقم العينة في المختبر') + '</label><input type="text" id="so-l" class="ltr-in" value="' + esc(s.lab_no || '') + '"></div>' +
      '<div class="fld"><label>' + T('عداد الآلية') + '</label><input type="number" step="any" id="so-h" value="' + esc(s.hour_meter != null ? s.hour_meter : (pre.hm || '')) + '"></div><div class="fld"><label>' + T('ساعات الزيت') + '</label><input type="number" step="any" id="so-oh" value="' + esc(s.oil_hours != null ? s.oil_hours : '') + '"></div>' +
      '<div class="fld"><label>' + T('نتيجة المختبر') + '</label><select id="so-s">' + Object.keys(meta.status).map(k => '<option value="' + k + '"' + ((s.status || (pre.service ? 'pending' : 'normal')) === k ? ' selected' : '') + '>' + T(meta.status[k]) + '</option>').join('') + '</select></div>' +
      '<div class="fld" id="so-rdf"><label>' + T('تاريخ وصول النتيجة') + '</label><input type="date" id="so-rd" value="' + esc(s.result_date || todayStr()) + '"></div>' +
      '<div class="fld"><label>&nbsp;</label><label class="check"><input type="checkbox" id="so-oc"' + (s.oil_changed || (!s.id && pre.service) ? ' checked' : '') + '> ' + T('تم تغيير الزيت') + '</label></div></div>' +
      '<div class="alert info" id="so-ph">' + T('سجّل العينة الآن بحالة «بانتظار النتيجة». عند وصول تقرير المختبر افتح العينة واضغط «إدخال النتيجة» لتكمل القيم وترفق التقرير.') + '</div>' +
      '<div id="so-vals"><h4 style="margin:14px 0 6px">' + T('قيم التحليل (اكتب الموجود في التقرير فقط)') + '</h4><div class="sos-grid">' + meta.elements.map(e => '<div class="fld"><label class="ltr">' + esc(e.label) + '</label><input type="number" step="any" min="0" data-el="' + e.key + '" value="' + esc(v[e.key] != null ? v[e.key] : '') + '"></div>').join('') + '</div>' +
      '<div class="fld" style="margin-top:10px"><label>' + T('توصية المختبر / ملاحظات') + '</label><textarea id="so-n" rows="2">' + esc(s.notes || '') + '</textarea></div></div><div class="err" id="so-e"></div>',
    onOpen: ov => { const tg = () => { const pd = $('#so-s', ov).value === 'pending'; $('#so-ph', ov).hidden = !pd; $('#so-vals', ov).hidden = pd; $('#so-rdf', ov).hidden = pd; }; $('#so-s', ov).onchange = tg; tg(); ov._mp = pickerField($('#so-m', ov), 'machines', { ph: T('رقم الآلية…'), value: s.machine_id ? { id: s.machine_id, code: s.code } : pre.m ? { id: Number(pre.m), code: pre.mcode || '' } : null, show: m => '<b class="ltr">' + esc(m.code || ('#' + m.id)) + '</b>' }); },
    actions: [{ label: T('حفظ'), cls: 'primary', onClick: async (close, box) => {
      const m = box._mp.get(); if (!m) { $('#so-e', box).textContent = T('اختر الآلية'); return; }
      const values = {}; $$('[data-el]', box).forEach(i => { if (i.value !== '') values[i.dataset.el] = i.value; });
      const b = { machine_id: m.id, compartment: $('#so-c', box).value, date: $('#so-d', box).value, lab_no: $('#so-l', box).value.trim(), hour_meter: $('#so-h', box).value, oil_hours: $('#so-oh', box).value, status: $('#so-s', box).value, result_date: $('#so-rd', box).value, oil_changed: $('#so-oc', box).checked ? 1 : 0, notes: $('#so-n', box).value.trim(), values, service_id: s.service_id || pre.service || '' };
      try { const r = s.id ? await PUT('/api/pm/samples/' + s.id, b) : await POST('/api/pm/samples', b); close(); res(r); } catch (e) { $('#so-e', box).textContent = trErr(e.message); }
    } }] }));
}
/* ------------------------------------------------ قراءة تقرير S.O.S من PDF (قالب مختبر الجرّار الأردني)
   المعاينة أولاً: نموذج معبّأ، والحقول غير المقروءة مميزة. لا حفظ دون مراجعة المستخدم، والملف يُرفق تلقائياً بعد الحفظ. */
function pickFiles(accept) {
  return new Promise(ok => { const i = document.createElement('input'); i.type = 'file'; i.multiple = true; if (accept) i.accept = accept; i.onchange = () => ok(Array.from(i.files || [])); i.click(); });
}
const SOS_MISS = { compartment: 'اسم الحجرة', serial: 'الرقم التسلسلي', lab_no: 'رقم العينة', date: 'تاريخ العينة', lab_date: 'تاريخ المختبر', hour_meter: 'عداد الآلية', oil_hours: 'ساعات الزيت', status: 'حالة المختبر', recommendation: 'التوصية', values: 'قيم التحليل', machine: 'الآلية', compartment_map: 'ربط الحجرة' };
function sosMatchText(p) {
  const m = p.match;
  if (!m) return '<div class="alert warn">' + T('لم تُطابق أي آلية بالرقم التسلسلي {0}. اختر الآلية من القائمة.', '<b class="ltr">' + esc(p.report.serial || '—') + '</b>') + '</div>';
  const by = m.by === 'chassis' ? T('رقم الشاصي') : m.by === 'engine' ? T('رقم المحرك') + (m.engines > 1 ? ' (' + T('المحرك {0} من {1}', m.engine_no, m.engines) + ')' : '') : T('رقم المكوّن المركّب «{0}»', esc(m.detail));
  return '<div class="alert info">' + T('تمت مطابقة الآلية {0} بـ {1}', '<b class="ltr">' + esc(m.code) + '</b>', by) + '</div>';
}
async function sosPreview(p, data, filename) {
  const meta = await pmMeta(); let cur = p;
  return new Promise(res => modal({ title: T('معاينة تقرير S.O.S') + ' — ' + (p.report.sample_no || filename), size: 'lg', noFocus: true,
    body: '<div class="sos-src small muted ltr">' + esc([p.report.compartment_text, p.report.model_raw, 'S/N ' + (p.report.serial || '—'), p.report.status_text].filter(Boolean).join(' · ')) + '</div><div id="sp-top"></div>' +
      '<div class="form-grid g4f"><div class="fld span2" data-f="machine"><label>' + T('الآلية') + ' <span class="req">*</span></label><div id="sp-m"></div></div>' +
      '<div class="fld span2" data-f="compartment_map"><label>' + T('الحجرة') + ' <span class="req">*</span></label><select id="sp-c"></select><label class="check small" id="sp-rmw"><input type="checkbox" id="sp-rm"> <span id="sp-rml"></span></label></div>' +
      '<div class="fld" data-f="date"><label>' + T('تاريخ العينة') + '</label><input type="date" id="sp-d"></div><div class="fld" data-f="lab_no"><label>' + T('رقم العينة في المختبر') + '</label><input type="text" id="sp-l" class="ltr-in"></div>' +
      '<div class="fld" data-f="hour_meter"><label>' + T('عداد الآلية') + '</label><input type="number" step="any" id="sp-h"></div><div class="fld" data-f="oil_hours"><label>' + T('ساعات الزيت') + '</label><input type="number" step="any" id="sp-oh"><div class="hint" id="sp-ohh"></div></div>' +
      '<div class="fld" data-f="status"><label>' + T('نتيجة المختبر') + '</label><select id="sp-s">' + Object.keys(meta.status).filter(k => k !== 'pending').map(k => '<option value="' + k + '">' + T(meta.status[k]) + '</option>').join('') + '</select></div>' +
      '<div class="fld" data-f="lab_date"><label>' + T('تاريخ وصول النتيجة') + '</label><input type="date" id="sp-rd"></div><div class="fld"><label>&nbsp;</label><label class="check"><input type="checkbox" id="sp-oc"> ' + T('تم تغيير الزيت') + '</label></div></div>' +
      '<div data-f="values"><h4 style="margin:14px 0 6px">' + T('قيم التحليل') + '</h4><div class="sos-grid">' + meta.elements.map(e => '<div class="fld"><label class="ltr">' + esc(e.label) + '</label><input type="number" step="any" min="0" data-el="' + e.key + '"></div>').join('') + '</div></div>' +
      '<div class="fld" data-f="recommendation" style="margin-top:10px"><label>' + T('توصية المختبر / ملاحظات') + '</label><textarea id="sp-n" rows="4" dir="auto"></textarea></div><div id="sp-prev"></div><div class="err" id="sp-e"></div>',
    onOpen: (ov, close) => {
      const fill = q => {
        cur = q; const f = q.form, miss = q.missing || [];
        $('#sp-top', ov).innerHTML = sosMatchText(q) + (q.duplicate ? '<div class="alert warn">' + T('رقم العينة {0} مسجّل مسبقاً (عينة بتاريخ {1}). الحفظ يحدّث العينة الموجودة ولا يضيف عينة جديدة.', '<b class="ltr">' + esc(f.lab_no) + '</b>', esc(q.duplicate.date)) + '</div>' : '') +
          (miss.length ? '<div class="alert warn">' + T('لم يُقرأ من التقرير: {0}. راجع الحقول المميزة قبل الحفظ.', miss.map(k => T(SOS_MISS[k] || k)).join('، ')) + '</div>' : '') +
          (q.report.warnings || []).map(w => '<div class="alert warn">' + esc(T(w)) + '</div>').join('');
        $$('[data-f]', ov).forEach(el => el.classList.toggle('sos-miss', miss.includes(el.dataset.f)));
        $('#sp-c', ov).innerHTML = '<option value="">' + T('— اختر الحجرة —') + '</option>' + q.compartments.map(o => '<option value="' + esc(o.key) + '"' + (o.key === f.compartment ? ' selected' : '') + '>' + esc(o.source === 'legacy' ? T(o.label) : o.label) + '</option>').join('');
        const lt = q.report.compartment_text, mdl = q.machine ? q.machine.model : '';
        $('#sp-rmw', ov).hidden = !lt || !q.machine; $('#sp-rml', ov).textContent = T('تذكّر أن «{0}» في تقارير الموديل {1} هي هذه الحجرة', lt, mdl || '—');
        $('#sp-rm', ov).checked = q.compartment_by !== 'map';
        $('#sp-d', ov).value = f.date || ''; $('#sp-l', ov).value = f.lab_no || ''; $('#sp-h', ov).value = f.hour_meter != null ? f.hour_meter : ''; $('#sp-oh', ov).value = f.oil_hours != null ? f.oil_hours : '';
        $('#sp-ohh', ov).textContent = q.oil_hours_source === 'log' ? T('محسوبة من آخر تغيير زيت لنفس الحجرة في سجل الزيوت: {0} عند العداد {1}', f.oil_hours_from.date, numf(f.oil_hours_from.hour_meter)) : '';
        if (f.status) $('#sp-s', ov).value = f.status; $('#sp-rd', ov).value = f.result_date || ''; $('#sp-oc', ov).checked = !!f.oil_changed; $('#sp-n', ov).value = f.notes || '';
        $$('[data-el]', ov).forEach(i => { const v = f.values[i.dataset.el]; i.value = v != null ? v : ''; });
        const pv = q.previous || [], nw = pv.filter(x => !x.exists).length;
        $('#sp-prev', ov).innerHTML = pv.length ? '<h4 style="margin:14px 0 6px">' + T('العينات السابقة في التقرير') + '</h4><label class="check"><input type="checkbox" id="sp-ap"' + (nw ? '' : ' disabled') + '> ' + T('إضافة العينات السابقة غير المسجّلة ({0} من {1})', nw, pv.length) + '</label>' +
          '<table class="tbl"><thead><tr><th>' + T('التاريخ') + '</th><th>' + T('رقم العينة') + '</th><th>' + T('العداد') + '</th><th>' + T('ساعات الزيت') + '</th><th></th></tr></thead><tbody>' +
          pv.map(x => '<tr><td>' + esc(x.form.date) + '</td><td class="ltr">' + esc(x.form.lab_no) + '</td><td>' + (x.form.hour_meter != null ? numf(x.form.hour_meter) : '—') + '</td><td>' + (x.form.oil_hours != null ? numf(x.form.oil_hours) : '—') + '</td><td>' + (x.exists ? badge(T('مسجّلة — تُتخطى'), 'info') : x.status_known ? '' : '<span class="muted small">' + T('حالتها غير مذكورة في التقرير: تُحفظ «طبيعي»') + '</span>') + '</td></tr>').join('') + '</tbody></table>' : '';
      };
      const refresh = async (mid, comp) => { try { fill(await POST('/api/pm/sos-read', { filename, data, machine_id: mid || '', compartment: comp || '' })); } catch (e) { $('#sp-e', ov).textContent = trErr(e.message); } };
      ov._mp = pickerField($('#sp-m', ov), 'machines', { ph: T('رقم الآلية…'), value: p.machine ? { id: p.machine.id, code: p.machine.code } : null, show: m => '<b class="ltr">' + esc(m.code || ('#' + m.id)) + '</b>', onChange: m => { if (m) refresh(m.id); } });
      $('#sp-c', ov).onchange = () => { const m = ov._mp.get(); if (m) refresh(m.id, $('#sp-c', ov).value); };
      fill(p);
    },
    actions: [{ label: T('حفظ العينة وإرفاق التقرير'), cls: 'primary', onClick: async (close, box) => {
      const m = box._mp.get(), comp = $('#sp-c', box).value; $('#sp-e', box).textContent = '';
      if (!m) { $('#sp-e', box).textContent = T('اختر الآلية'); return; }
      if (!comp) { $('#sp-e', box).textContent = T('اختر الحجرة'); return; }
      const values = {}; $$('[data-el]', box).forEach(i => { if (i.value !== '') values[i.dataset.el] = i.value; });
      const form = { machine_id: m.id, compartment: comp, date: $('#sp-d', box).value, lab_no: $('#sp-l', box).value.trim(), hour_meter: $('#sp-h', box).value, oil_hours: $('#sp-oh', box).value,
        status: $('#sp-s', box).value, result_date: $('#sp-rd', box).value, oil_changed: $('#sp-oc', box).checked ? 1 : 0, notes: $('#sp-n', box).value.trim(), values };
      const ap = $('#sp-ap', box), previous = ap && ap.checked ? cur.previous.filter(x => !x.exists).map(x => x.form) : [];
      const body = { filename, data, form, previous, update_id: cur.duplicate ? cur.duplicate.id : '', remember_map: $('#sp-rm', box).checked && !$('#sp-rmw', box).hidden ? { lab_text: cur.report.compartment_text } : null };
      try { const r = await POST('/api/pm/sos-import', body); close(); res(r); } catch (e) { $('#sp-e', box).textContent = trErr(e.message); }
    } }, { label: T('تخطي هذا الملف'), onClick: close => { close(); res(null); } }] }));
}
async function sosUpload() {
  const files = await pickFiles('application/pdf,.pdf'); if (!files.length) return;
  let last = null, saved = 0;
  for (const f of files) {
    let data, p;
    try { data = await fileToB64(f); p = await POST('/api/pm/sos-read', { filename: f.name, data }); }
    catch (e) { toast(f.name + ': ' + trErr(e.message), 'bad'); continue; }
    const r = await sosPreview(p, data, f.name);
    if (r) { saved++; last = r; toast(T('حُفظت العينة وأُرفق التقرير') + (r.previous_added ? ' — ' + T('أُضيفت {0} عينات سابقة', r.previous_added) : '') + (r.previous_skipped && r.previous_skipped.length ? ' — ' + T('تُخطيت {0} مسجّلة', r.previous_skipped.length) : '')); }
  }
  if (saved === 1 && files.length === 1) go('#/pm/sos/' + last.id); else if (saved) navigate();
}
/* تحويل العينات القديمة (المفاتيح الثابتة: المحرك، الدفرنس النهائي…) إلى أسماء حجرات الموديل/الآلية.
   الواضح يُعرض للتأكيد، والمجهول (أيسر أم أيمن؟) يختاره المستخدم سطراً سطراً، ولا يُحفظ شيء قبل الضغط على «تحويل». */
async function sosLegacy() {
  const p = await GET('/api/pm/sos-legacy');
  if (!p.total) { toast(T('لا توجد عينات بالحجرات القديمة')); return; }
  const opt = (r, sel) => '<select data-lg="' + r.id + '"><option value="">' + T('— تبقى كما هي —') + '</option>' + r.options.map(o => '<option value="' + esc(o) + '"' + (o === sel ? ' selected' : '') + '>' + esc(o) + '</option>').join('') + '</select>';
  const row = (r, cell) => '<tr><td class="ltr">' + esc(r.code) + '</td><td>' + esc(r.date) + '</td><td class="ltr">' + esc(r.lab_no || '—') + '</td><td>' + esc(T(r.from_label)) + '</td><td>' + cell + '</td></tr>';
  const head = '<table class="tbl"><thead><tr><th>' + T('الآلية') + '</th><th>' + T('التاريخ') + '</th><th>' + T('رقم العينة') + '</th><th>' + T('الحجرة القديمة') + '</th><th>' + T('الحجرة الجديدة') + '</th></tr></thead><tbody>';
  const body = '<div class="alert info">' + T('العينات المسجّلة قبل ربط الحجرات بالموديل محفوظة بأسماء ثابتة. التحويل يضعها تحت حجرات الآلية نفسها، فتُقارن مع العينات الجديدة. لا يُحذف شيء.') + '</div>' +
    (p.auto.length ? '<h4 style="margin:12px 0 6px">' + T('تحويل واضح ({0})', p.auto.length) + '</h4>' + head + p.auto.map(r => row(r, '<input type="hidden" data-la="' + r.id + '" value="' + esc(r.to) + '"><b>' + esc(r.to) + '</b>')).join('') + '</tbody></table>' : '') +
    (p.review.length ? '<h4 style="margin:12px 0 6px">' + T('يحتاج اختيارك ({0}): الجانب أو الحجرة غير معروفة', p.review.length) + '</h4>' + head + p.review.map(r => row(r, opt(r, ''))).join('') + '</tbody></table>' : '') +
    (p.no_model.length ? '<div class="alert warn" style="margin-top:12px">' + T('آليات بلا حجرات معرّفة لموديلها بعد، فتبقى عيناتها كما هي حتى تعرّفها في «إعداد الزيوت والحجرات»: {0}', p.no_model.map(x => x.code + ' (' + x.count + ')').join('، ')) + '</div>' : '') + '<div class="err" id="lg-e"></div>';
  modal({ title: T('تحويل العينات القديمة'), size: 'lg', body, actions: [{ label: T('تحويل'), cls: 'primary', onClick: async (close, box) => {
    const changes = $$('[data-la]', box).map(i => ({ id: Number(i.dataset.la), compartment: i.value })).concat($$('[data-lg]', box).filter(s => s.value).map(s => ({ id: Number(s.dataset.lg), compartment: s.value })));
    if (!changes.length) { $('#lg-e', box).textContent = T('لا يوجد ما يُحوَّل'); return; }
    try { const r = await POST('/api/pm/sos-legacy', { changes }); close(); toast(T('حُوّلت {0} عينة', r.converted)); PM_META = null; navigate(); } catch (e) { $('#lg-e', box).textContent = trErr(e.message); }
  } }, { label: T('إلغاء') }] });
}
route('/pm/sos', async q => {
  const meta = await pmMeta(), E = can('wo_manage', 'machines_manage');
  let f = { machine: null, compartment: q.c || '', status: '' };
  main().innerHTML = pageHead(T('عينات الزيت S.O.S'), T('أرشيف تقارير تحليل الزيت لكل آلية وحجرة، مع مقارنة القيم عبر الزمن وتنبيه عند الارتفاع المفاجئ'), (can('maint_settings') ? btn(T('تحويل العينات القديمة'), 'recycle', 'id="so-lg"') : '') + (E ? btn(T('رفع تقرير S.O.S (PDF)'), 'up', 'id="so-pdf"') + btn(T('عينة جديدة'), 'plus', 'id="so-new"', 'primary') : '')) + pmTabs('/pm/sos') +
    '<div class="filters card" style="padding:10px 14px"><div class="fld span2"><label>' + T('الآلية') + '</label><div id="sf-m"></div></div><div class="fld"><label>' + T('الحجرة') + '</label><select id="sf-c"><option value="">' + T('الكل') + '</option>' + Object.keys(meta.compartments).map(k => '<option value="' + k + '"' + (f.compartment === k ? ' selected' : '') + '>' + T(meta.compartments[k]) + '</option>').join('') + (meta.used_compartments || []).map(k => '<option value="' + esc(k) + '"' + (f.compartment === k ? ' selected' : '') + '>' + esc(k) + '</option>').join('') + '</select></div>' +
    '<div class="fld"><label>' + T('النتيجة') + '</label><select id="sf-s"><option value="">' + T('الكل') + '</option>' + Object.keys(meta.status).map(k => '<option value="' + k + '">' + T(meta.status[k]) + '</option>').join('') + '</select></div></div><div id="so-trend"></div><div class="card"><div class="bd flush" id="so-t"></div></div>';
  const SB = { pending: 'info', normal: 'ok', monitor: 'warn', action: 'bad' };
  const cols = [{ key: 'date', label: T('التاريخ') }, { key: 'code', label: T('الآلية'), cls: 'pn' }, { label: T('الحجرة'), get: r => T(r.compartment_label) }, { key: 'lab_no', label: T('رقم العينة'), cls: 'pn' }, { key: 'hour_meter', label: T('العداد'), type: 'num' }, { key: 'oil_hours', label: T('ساعات الزيت'), type: 'num' },
    { label: T('النتيجة'), html: r => badge(T(meta.status[r.status]), SB[r.status]) + (r.status === 'pending' ? ' <span class="' + (r.late ? 'bad-ink' : 'muted') + ' small">' + T('منذ {0} يوم', r.waiting_days) + '</span>' : ''), xget: r => T(meta.status[r.status]) }, { label: T('ارتفاع عن العينة السابقة'), html: r => r.rising.map(x => '<span class="badge bad">' + esc(x.label.split(' ')[0]) + ' ' + numf(x.from, 1) + '→' + numf(x.to, 1) + '</span>').join(' '), xget: r => r.rising.map(x => x.label + ' ' + x.from + '→' + x.to).join('، ') },
    { label: T('التقرير'), html: r => r.files ? icon('doc', 16) + ' ' + r.files : '<span class="muted">—</span>', xget: r => r.files }, { key: 'notes', label: T('التوصية') }];
  const load = async () => {
    const rows = await GET('/api/pm/samples' + qs({ machine_id: f.machine ? f.machine.id : '', compartment: f.compartment, status: f.status }));
    renderTable($('#so-t'), cols, rows, { onRow: r => go('#/pm/sos/' + r.id), rowClass: r => r.status === 'action' ? 'low' : '', empty: T('لا توجد عينات') });
    const tr = $('#so-trend');
    if (f.machine && f.compartment && rows.length) {
      const asc = rows.slice().reverse(); const keys = meta.elements.filter(e => asc.filter(r => r.values[e.key] != null).length >= 1);
      tr.innerHTML = card(T('مقارنة العينات: {0} — {1}', f.machine.code, T(meta.compartments[f.compartment] || f.compartment)), '<div class="trend-grid">' + keys.map(e => trendChart(asc.filter(r => r.values[e.key] != null).map(r => ({ x: r.date, y: Number(r.values[e.key]), s: r.status })), e.label)).join('') + '</div>');
    } else tr.innerHTML = rows.length ? '<div class="tbl-hint">' + T('اختر الآلية والحجرة لعرض رسوم المقارنة بين العينات.') + '</div>' : '';
  };
  const mp = pickerField($('#sf-m'), 'machines', { ph: T('كل الآليات'), onChange: m => { f.machine = m; load(); } });
  if (q.m && !q.new) { try { const p = await GET('/api/pm/plans/' + q.m); f.machine = p; pickerField($('#sf-m'), 'machines', { value: p, show: m => '<b class="ltr">' + esc(m.code) + '</b>', onChange: m => { f.machine = m; load(); } }); } catch (e) { } }
  $('#sf-c').onchange = () => { f.compartment = $('#sf-c').value; load(); }; $('#sf-s').onchange = () => { f.status = $('#sf-s').value; load(); };
  const add = async pre => { const r = await sosForm(null, pre); if (r) { toast(T('حُفظت العينة — أرفق تقرير S.O.S')); go('#/pm/sos/' + r.id); } };
  if ($('#so-new')) $('#so-new').onclick = () => add({});
  if ($('#so-pdf')) $('#so-pdf').onclick = sosUpload;
  if ($('#so-lg')) $('#so-lg').onclick = sosLegacy;
  await load();
  if (q.new && E) { let mcode = ''; try { mcode = (await GET('/api/pm/plans/' + q.m)).code; } catch (e) { } add({ m: q.m, mcode, service: q.service, hm: q.hm }); }
}, ['machines_view', 'wo_view', 'wo_manage', 'machines_manage', 'issue_create']);
route('/pm/sos/:id', async (q, id) => {
  const meta = await pmMeta(), s = await GET('/api/pm/samples/' + id), E = can('wo_manage', 'machines_manage');
  const SB = { pending: 'info', normal: 'ok', monitor: 'warn', action: 'bad' };
  const P = s.status === 'pending';
  main().innerHTML = pageHead(T('عينة زيت') + ' ' + (s.lab_no || '#' + s.id), badge(T(meta.status[s.status]), SB[s.status]) + ' ' + esc(s.code) + ' — ' + esc(T(s.compartment_label)),
    (E && P ? btn(T('إدخال النتيجة'), 'check', 'id="sd-r"', 'primary') : '') + (E ? btn(T('تعديل'), 'edit', 'id="sd-e"') + btn(T('حذف'), 'x', 'id="sd-x"', 'danger') : '') + btn(T('مقارنة عينات هذه الحجرة'), 'chart', 'data-go="#/pm/sos?m=' + s.machine_id + '&c=' + s.compartment + '"', 'primary')) + pmTabs('/pm/sos') +
    card('', infoGrid([[T('التاريخ'), s.date], [T('الآلية'), s.code + ' — ' + TD(s.type || '') + ' ' + (s.model || '')], [T('الحجرة'), T(s.compartment_label)], [T('رقم العينة'), s.lab_no], [T('العداد'), s.hour_meter != null ? numf(s.hour_meter) : ''],
      [T('ساعات الزيت'), s.oil_hours != null ? numf(s.oil_hours) : ''], [T('تاريخ وصول النتيجة'), s.result_date], [T('تم تغيير الزيت'), s.oil_changed ? T('نعم') : T('لا')], s.service_no && [T('الصيانة'), s.service_no + ' (' + numf(s.level) + ')'], [T('التوصية'), s.notes]])) +
    (P ? '<div class="alert ' + (s.late ? 'bad' : 'info') + '">' + T('العينة أُرسلت للمختبر في {0} وما زالت بانتظار النتيجة منذ {1} يوم.', esc(s.date), s.waiting_days) + (s.late ? ' ' + T('تأخرت النتيجة — تابع مع المختبر.') : '') + '</div>' : '') +
    (s.rising.length ? '<div class="alert warn">' + T('ارتفاع لافت مقارنة بالعينة السابقة لنفس الحجرة:') + ' ' + s.rising.map(x => '<b>' + esc(x.label) + '</b> ' + numf(x.from, 2) + ' → ' + numf(x.to, 2)).join('، ') + '</div>' : '') +
    card(T('قيم التحليل'), '<div class="sos-vals">' + meta.elements.filter(e => s.values[e.key] != null).map(e => '<div class="' + (s.rising.some(x => x.key === e.key) ? 'up' : '') + '"><span class="ltr">' + esc(e.label) + '</span><b>' + numf(s.values[e.key], 2) + '</b></div>').join('') + '</div>' + (Object.keys(s.values).length ? '' : '<div class="muted">' + T('لم تُدخل قيم') + '</div>')) +
    card(T('تقرير S.O.S والمرفقات'), '<div id="sd-att"></div>');
  attachmentsBox($('#sd-att'), 'sos', s.id, E);
  if ($('#sd-e')) $('#sd-e').onclick = async () => { if (await sosForm(s)) navigate(); };
  const enterResult = async () => { if (await sosForm(Object.assign({}, s, { status: 'normal', result_date: todayStr() }))) { toast(T('حُفظت النتيجة — أرفق تقرير S.O.S')); go('#/pm/sos/' + s.id); } };
  if ($('#sd-r')) { $('#sd-r').onclick = enterResult; if (q.result) enterResult(); }
  if ($('#sd-x')) $('#sd-x').onclick = async () => { if (!await confirmBox(T('حذف العينة نهائياً؟'), { danger: true })) return; await DEL('/api/pm/samples/' + s.id); go('#/pm/sos'); };
}, ['machines_view', 'wo_view', 'wo_manage', 'machines_manage', 'issue_create']);

/* ------------------------------------------------ تقارير الصيانة واستهلاكاتها */
route('/pm/reports', async q => {
  const C = COSTS(); const d0 = new Date(); const iso = x => x.toISOString().slice(0, 10);
  const pre = { m1: [iso(new Date(d0.getFullYear(), d0.getMonth(), 1)), todayStr()], m3: [iso(new Date(d0.getTime() - 90 * 864e5)), todayStr()], y: [d0.getFullYear() + '-01-01', todayStr()] };
  main().innerHTML = pageHead(T('تقارير الصيانة والاستهلاك'), T('كلفة الصيانة الوقائية لكل آلية، والالتزام بالمواعيد، واستهلاك الزيوت والفلاتر')) + pmTabs('/pm/reports') +
    '<div class="filters card" style="padding:10px 14px"><div class="seg" id="pr-p"><button data-p="m1">' + T('هذا الشهر') + '</button><button data-p="m3" class="on">' + T('آخر 3 أشهر') + '</button><button data-p="y">' + T('هذه السنة') + '</button></div>' +
    '<div class="fld"><label>' + T('من تاريخ') + '</label><input type="date" id="pr-f" value="' + pre.m3[0] + '"></div><div class="fld"><label>' + T('إلى تاريخ') + '</label><input type="date" id="pr-t" value="' + pre.m3[1] + '"></div></div><div id="pr-out"></div>';
  const load = async () => {
    const r = await GET('/api/pm/report' + qs({ from: $('#pr-f').value, to: $('#pr-t').value })), t = r.summary;
    const mc = [{ key: 'code', label: T('الآلية'), cls: 'pn' }, { label: T('النوع'), get: x => TD(x.type) + ' ' + (x.model || '') }, { key: 'services', label: T('صيانات منفذة'), type: 'num' }, { key: 'pm_cost', label: T('كلفة الصيانة الوقائية'), type: 'money' },
      { key: 'hours', label: T('ساعات التشغيل في الفترة'), type: 'num' }, { key: 'cost_per_hour', label: T('كلفة الصيانة / ساعة'), type: 'money' }, { label: T('في الموعد'), html: x => x.on_time_pct == null ? '—' : '<b class="' + (x.on_time_pct >= 80 ? 'ok-ink' : x.on_time_pct >= 50 ? 'warn-ink' : 'bad-ink') + '">' + x.on_time_pct + '%</b>', xget: x => x.on_time_pct },
      { key: 'avg_late', label: T('متوسط التأخير (ساعة)'), type: 'num' }, { key: 'oil_l', label: T('زيوت مصروفة (لتر)'), type: 'num' }, { key: 'oil_per_100h', label: T('لتر / 100 ساعة'), type: 'num' }, { key: 'oil_cost', label: T('كلفة الزيوت'), type: 'money' }, { key: 'filters', label: T('فلاتر (حبة)'), type: 'num' }].filter(c => C || c.type !== 'money');
    const ic = [{ key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { label: T('الصنف'), get: x => itemName(x) }, { label: T('القسم'), get: x => T((typeof SECTION_T === 'object' && SECTION_T[x.section]) || x.section || '') }, { key: 'qty', label: T('الكمية المصروفة'), type: 'qty' },
      { key: 'pm_qty', label: T('منها في صيانات وقائية'), type: 'qty' }, { label: T('الوحدة'), get: x => TD(x.unit) }, { key: 'cost', label: T('الكلفة'), type: 'money' }, { key: 'machines', label: T('الآليات') }].filter(c => C || c.type !== 'money');
    $('#pr-out').innerHTML = '<div class="kpis">' + kpi(T('صيانات منفذة'), numf(t.services)) + (C ? kpi(T('كلفة الصيانة الوقائية'), money(t.pm_cost), '', 'brand') : '') + kpi(T('الالتزام بالمواعيد'), t.on_time_pct == null ? '—' : t.on_time_pct + '%', T('{0} في الموعد، {1} متأخرة', t.on_time, t.late), t.on_time_pct != null && t.on_time_pct < 70 ? 'warn' : 'ok') +
      kpi(T('زيوت مصروفة'), numf(t.oil_l) + ' ' + T('لتر'), C ? money(t.oil_cost) : '') + kpi(T('فلاتر مصروفة'), numf(t.filters)) + '</div>' +
      card(T('حسب الآلية'), '<div id="pr-m"></div>', btn(T('طباعة'), 'print', 'id="pr-pp"', 'sm') + (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="pr-x"', 'sm') : ''), true) +
      card(T('استهلاك الزيوت والفلاتر ومواد الصيانة حسب الصنف'), '<div id="pr-i"></div>', can('export') ? btn(T('تصدير Excel'), 'dl', 'id="pr-xi"', 'sm') : '', true) +
      '<div class="tbl-hint">' + T('«في الموعد»: نُفذت الصيانة خلال 10% من فترتها بعد موعدها. «لتر / 100 ساعة»: كل الزيوت المصروفة للآلية (صيانة وتعبئة) مقسومة على ساعات تشغيلها — ارتفاعها عن آليات نفس الموديل مؤشر على تسرّب أو استهلاك داخلي.') + '</div>';
    renderTable($('#pr-m'), mc, r.machines, { onRow: x => go('#/pm/history?m=' + x.machine_id), empty: T('لا توجد بيانات في الفترة') });
    renderTable($('#pr-i'), ic, r.items, { empty: T('لا يوجد استهلاك في الفترة') });
    const per = periodLabel(r.from, r.to);
    $('#pr-pp').onclick = () => printDoc(T('تقرير الصيانة الوقائية والاستهلاك'), per, pTable(mc, r.machines) + pTable(ic, r.items));
    if ($('#pr-x')) $('#pr-x').onclick = () => exportRows(T('الصيانة الوقائية حسب الآلية'), per, mc, r.machines);
    if ($('#pr-xi')) $('#pr-xi').onclick = () => exportRows(T('استهلاك مواد الصيانة'), per, ic, r.items);
  };
  $$('#pr-p button').forEach(b => b.onclick = () => { const p = pre[b.dataset.p]; $('#pr-f').value = p[0]; $('#pr-t').value = p[1]; $$('#pr-p button').forEach(x => x.classList.toggle('on', x === b)); load(); });
  ['#pr-f', '#pr-t'].forEach(x => $(x).onchange = load);
  await load();
}, ['machines_view', 'wo_view', 'wo_manage', 'machines_manage', 'issue_create']);
