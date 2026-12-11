/* ================================================ متابعة الإطارات: خريطة الأسطول، قراءات عمق المداس، الاحتياج حسب المقاس، استيراد الشيت */
const TS_TONE = { ok: 'ok', near: 'warn', due: 'bad', unknown: '' };
const TS_LABEL = { ok: 'جيد', near: 'قريب من الاستبدال', due: 'مستحق الاستبدال', unknown: 'بلا قراءة' };
const TW = () => can('units_manage', 'machines_manage', 'wo_manage');

/* رسم الآلية من الأعلى: المقدمة للأعلى، ويمين الآلية على يمين الشاشة */
function tireCell(p) {
  const t = p.tire;
  const col = 4 - p.x, row = p.y === 0 ? 1 : p.y < 2.3 ? 2 : 3;
  if (!t) return '<div class="ty empty" style="grid-column:' + col + ';grid-row:' + row + '"><div class="pos">' + esc(T(p.position)) + '</div><div class="muted small">' + T('فارغ / غير مسجل') + '</div></div>';
  return '<a class="ty ' + t.state + '" href="#/units/' + t.id + '" style="grid-column:' + col + ';grid-row:' + row + '" title="' + esc(T(TS_LABEL[t.state])) + '">' +
    '<div class="pos">' + esc(T(p.position)) + '</div><div class="sn ltr">' + esc(t.serial_no) + '</div><div class="br">' + esc(t.brand || '') + '</div>' +
    '<div class="dp"><b>' + (t.depth == null ? '—' : numf(t.depth)) + '</b> ' + T('ملم') + (t.pct != null ? ' · ' + t.pct + '%' : '') + '</div>' +
    (t.pct != null ? '<div class="bar"><i style="width:' + Math.max(3, Math.min(100, t.pct)) + '%"></i></div>' : '') +
    '<div class="muted small">' + (t.running_hours != null ? T('{0} ساعة عمل', numf(Math.round(t.running_hours))) : T('عداد التركيب غير معروف')) + (t.remaining_hours != null && t.state !== 'due' ? ' · ' + T('متبقٍ ≈ {0} س', numf(t.remaining_hours)) : '') + '</div></a>';
}
function tireMachineCard(m) {
  const head = '<b class="ltr">' + esc(m.code) + '</b> <span class="muted">' + esc(TD(m.type)) + ' ' + esc(m.model || '') + (m.site ? ' — ' + esc(TD(m.site)) : '') + ' · ' + T('العداد {0}', numf(m.hour_meter)) + '</span>';
  const badges = (m.due ? badge(T('{0} مستحق', m.due), 'bad') + ' ' : '') + (m.near ? badge(T('{0} قريب', m.near), 'warn') + ' ' : '') + (m.empty ? badge(T('{0} موقع غير مسجل', m.empty), '') : '');
  return '<div class="card tm-card"><div class="hd"><h3>' + head + '</h3><div class="actions no-print">' + badges + (TW() ? btn(T('قراءة الأعماق'), 'edit', 'data-dp="' + m.id + '"', 'sm') : '') + '</div></div>' +
    '<div class="bd"><div class="tm-grid tm-' + m.class + '"><div class="tm-body"><span>' + T('المقدمة') + ' ▲</span></div>' + seatMark(m.class) + m.layout.map(tireCell).join('') + '</div>' +
    '<div class="tm-hint">' + T('اليمين واليسار حسب يد السائق وهو جالس في مقعده — للأمامي والخلفي.') + '</div>' +
    (m.extra.length ? '<div class="muted small">' + T('إطارات أخرى مسجلة على الآلية: {0}', m.extra.map(t => esc(t.serial_no) + ' (' + esc(T(t.position)) + ')').join('، ')) + '</div>' : '') + '</div></div>';
}

async function tiresMap(el, cls) {
  const r = await GET('/api/tires/map' + qs({ class: cls }));
  const avail = r.classes.filter(c => c.count); cls = cls || (avail[0] || {}).key || 'dump_truck';
  if (!r.machines.length && avail.length && !r.machines.some(m => m.class === cls)) return tiresMap(el, avail[0].key);
  const ms = r.machines.filter(m => m.class === cls);
  const tot = { due: 0, near: 0, ok: 0, unknown: 0 }; ms.forEach(m => m.layout.forEach(p => p.tire && tot[p.tire.state]++));
  el.innerHTML = '<div class="filters card" style="padding:10px 14px"><div class="chips" id="tm-c">' + r.classes.map(c => '<button class="chip' + (c.key === cls ? ' on' : '') + '" data-c="' + c.key + '">' + esc(T(c.label)) + ' (' + c.count + ')</button>').join('') + '</div>' +
    '<div class="fld" style="min-width:200px"><input id="tm-q" placeholder="' + T('ابحث برقم الآلية أو S/N') + '"></div></div>' +
    '<div class="kpis">' + kpi(T('مستحق الاستبدال'), numf(tot.due), T('عند أو تحت عمق الاستبدال'), tot.due ? 'bad' : 'ok') + kpi(T('قريب من الاستبدال'), numf(tot.near), T('ضمن {0} ملم أو 15% من المداس', r.near_mm), tot.near ? 'warn' : '') +
    kpi(T('جيد'), numf(tot.ok), '', 'ok') + kpi(T('بلا قراءة عمق'), numf(tot.unknown)) + '</div>' +
    '<div class="tm-legend">' + ['ok', 'near', 'due', 'unknown'].map(s => '<span class="ty-dot ' + s + '"></span>' + T(TS_LABEL[s])).join(' ') + '</div><div id="tm-l" class="tm-list"></div>';
  const draw = () => {
    const f = ($('#tm-q').value || '').trim().toUpperCase();
    const list = ms.filter(m => !f || m.code.toUpperCase().includes(f) || m.layout.some(p => p.tire && (p.tire.serial_no || '').toUpperCase().includes(f)));
    const withT = list.filter(m => m.empty < m.layout.length || m.extra.length), none = list.filter(m => !(m.empty < m.layout.length || m.extra.length));
    $('#tm-l').innerHTML = (withT.length ? withT.map(tireMachineCard).join('') : '<div class="empty-state">' + T('لا توجد آليات') + '</div>') +
      (none.length ? '<div class="card" style="grid-column:1/-1"><div class="bd muted">' + T('آليات بلا إطارات مسجلة ({0}): {1}', none.length, none.map(m => '<b class="ltr">' + esc(m.code) + '</b>').join('، ')) + '</div></div>' : '');
    $$('#tm-l [data-dp]').forEach(b => b.onclick = () => tireDepthForm(ms.find(m => m.id == b.dataset.dp), () => tiresMap(el, cls)));
  };
  $('#tm-q').oninput = draw;
  $$('#tm-c [data-c]').forEach(b => b.onclick = () => tiresMap(el, b.dataset.c));
  draw();
}

function tireDepthForm(m, done) {
  const rows = m.layout.filter(p => p.tire).concat(m.extra.map(t => ({ position: t.position, tire: t })));
  modal({ title: T('قراءة عمق المداس — {0}', m.code), size: 'lg', body:
    '<div class="form-grid"><div class="fld"><label>' + T('التاريخ') + '</label><input type="date" id="td-d" value="' + todayStr() + '"></div><div class="fld"><label>' + T('عداد الآلية الآن') + '</label><input type="number" id="td-h" value="' + (m.hour_meter || '') + '"></div></div>' +
    '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>' + T('الموقع') + '</th><th>S/N</th><th>' + T('آخر قراءة') + '</th><th>' + T('العمق الآن (ملم)') + '</th></tr></thead><tbody>' +
    rows.map(p => '<tr><td>' + esc(T(p.position)) + '</td><td class="ltr">' + esc(p.tire.serial_no) + '</td><td>' + (p.tire.depth == null ? '—' : numf(p.tire.depth) + ' <span class="muted small">' + esc(p.tire.depth_date || '') + '</span>') + '</td>' +
      '<td><input type="number" step="0.1" min="0" inputmode="decimal" data-u="' + p.tire.id + '" style="max-width:110px"></td></tr>').join('') + '</tbody></table></div>' +
    '<div class="hint">' + T('اترك الخانة فارغة للإطار الذي لم يُقس. يُحسب معدل التآكل والعمر المتبقي من القراءات المتتالية بعداد الآلية.') + '</div><div class="err" id="td-e"></div>',
    actions: [{ label: T('حفظ القراءات'), cls: 'primary', onClick: async (close, box) => {
      const readings = $$('[data-u]', box).filter(i => i.value !== '').map(i => ({ unit_id: +i.dataset.u, depth: i.value }));
      try { const r = await POST('/api/tires/depths', { machine_id: m.id, date: $('#td-d', box).value, hour_meter: $('#td-h', box).value || null, readings }); close(); toast(T('تم حفظ {0} قراءة', r.count)); done && done(); } catch (e) { $('#td-e', box).textContent = trErr(e.message); }
    } }] });
}

async function tiresNeeds(el) {
  const r = await GET('/api/tires/needs'), t = r.summary, M = can('units_manage');
  const cols = [{ key: 'size', label: T('المقاس'), cls: 'pn' }, { key: 'machines', label: T('الآليات'), type: 'num' }, { key: 'mounted', label: T('مركّب'), type: 'num' },
    { label: T('مستحق الآن'), html: x => x.due ? '<b class="bad-ink">' + x.due + '</b>' : '0', xget: x => x.due }, { label: T('قريب'), html: x => x.near ? '<b class="warn-ink">' + x.near + '</b>' : '0', xget: x => x.near },
    { key: 'soon', label: T('خلال {0} ساعة (حسب التآكل)', r.hours), type: 'num' }, { key: 'required', label: T('الاحتياج'), type: 'num' }, { key: 'stock', label: T('موجود المستودع'), type: 'num' },
    { label: T('للشراء'), html: x => x.to_buy ? '<b class="bad-ink">' + numf(x.to_buy) + '</b>' : '0', xget: x => x.to_buy },
    { label: T('عمق المداس الجديد (ملم)'), html: x => M ? '<input type="number" step="0.5" data-nd="' + esc(x.size) + '" value="' + (x.new_depth ?? '') + '" placeholder="' + (x.new_depth_obs ? numf(x.new_depth_obs) : '') + '" style="max-width:90px">' : (x.new_depth ?? '—'), xget: x => x.new_depth },
    { label: T('عمق الاستبدال (ملم)'), html: x => M ? '<input type="number" step="0.5" data-md="' + esc(x.size) + '" value="' + (x.spec_set ? x.min_depth : '') + '" placeholder="' + numf(x.min_depth) + '" style="max-width:90px">' : numf(x.min_depth), xget: x => x.min_depth }];
  el.innerHTML = '<div class="kpis">' + kpi(T('إطارات مركّبة'), numf(t.mounted)) + kpi(T('مستحق الآن'), numf(t.due), '', t.due ? 'bad' : 'ok') + kpi(T('قريب'), numf(t.near), '', t.near ? 'warn' : '') +
    kpi(T('موجود المستودع'), numf(t.stock)) + kpi(T('الاحتياج للشراء'), numf(t.to_buy), '', t.to_buy ? 'bad' : 'ok') + '</div>' +
    card(T('احتياج الآليات حسب المقاس مقابل رصيد المستودع'), '<div id="tn-t"></div>', (M ? btn(T('حفظ مواصفات المداس'), 'check', 'id="tn-s"', 'sm primary') : '') + btn(T('طباعة'), 'print', 'id="tn-p"', 'sm') + (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="tn-x"', 'sm') : ''), true) +
    '<div class="tbl-hint">' + T('«مستحق»: آخر قراءة عند عمق الاستبدال أو أقل. «قريب»: ضمن {0} ملم منه أو بقي 15% من المداس أو أقل. «خلال {1} ساعة»: حسب معدل تآكل الإطار الفعلي. عمق الاستبدال الافتراضي {2} ملم حتى تحدده لكل مقاس حسب توصية المصنّع وسياسة المشروع.', r.near_mm, r.hours, r.default_min) + '</div>';
  renderTable($('#tn-t'), cols, r.rows, { empty: T('لا توجد إطارات مركّبة') });
  const pc = cols.slice(0, 9);
  $('#tn-p').onclick = () => printDoc(T('احتياج الإطارات حسب المقاس'), todayStr(), pTable(pc, r.rows));
  if ($('#tn-x')) $('#tn-x').onclick = () => exportRows(T('احتياج الإطارات حسب المقاس'), todayStr(), pc.concat(cols.slice(9)), r.rows);
  if ($('#tn-s')) $('#tn-s').onclick = async () => {
    const rows = r.rows.map(x => ({ size: x.size, new_depth: $('[data-nd="' + CSS.escape(x.size) + '"]').value || null, min_depth: $('[data-md="' + CSS.escape(x.size) + '"]').value || null })).filter(x => x.new_depth || x.min_depth);
    try { await POST('/api/tires/specs', { rows }); toast(T('تم الحفظ')); tiresNeeds(el); } catch (e) { toastErr(e); }
  };
}

async function tiresImport() {
  const f = await pickFile('.xlsx'); if (!f) return;
  const data = await fileToB64(f);
  let p; try { p = await POST('/api/tires/import/preview', { filename: f.name, data }); } catch (e) { toastErr(e); return; }
  const machines = await GET('/api/machines' + qs({ limit: 2000 }));
  const opt = r => '<select data-map="' + esc(r.code) + '"><option value="">' + (r.match ? T('مطابقة: {0}', esc(r.match.code)) : T('إنشاء آلية جديدة')) + '</option>' + (r.match ? '<option value="new">' + T('إنشاء آلية جديدة') + '</option>' : '') +
    '<option value="skip">' + T('تجاهل') + '</option><optgroup label="' + T('ربط بآلية موجودة') + '">' + machines.map(m => '<option value="' + m.id + '">' + esc(m.code) + ' — ' + esc(TD(m.type)) + ' ' + esc(m.model || '') + '</option>').join('') + '</optgroup></select>';
  modal({ title: T('استيراد شيت الإطارات — معاينة'), size: 'xl', body:
    '<div class="kpis">' + kpi(T('آليات'), numf(p.machines)) + kpi(T('إطارات'), numf(p.tires)) + kpi(T('مطابقة لآليات موجودة'), numf(p.matched)) + kpi(T('ملاحظات على البيانات'), numf(p.issues.length), '', p.issues.length ? 'warn' : 'ok') + '</div>' +
    '<div class="tbl-hint">' + T('كل إطار يُسجَّل مركّباً في موقعه برقمه التسلسلي وماركته ومقاسه، وعمق المداس يصبح أول قراءة بتاريخ الاستيراد. «W.HOURS» = عداد الآلية عند تركيب الإطار جديداً، و«-» = راكب منذ توريده (عداد التركيب غير معروف)، و«***» = بلا رقم تسلسلي فيُعطى رقماً مؤقتاً يمكن تعديله. اربط كل آلية في الشيت بآليتها في النظام إن كان رقمها مكتوباً بشكل مختلف.') + '</div>' +
    '<div class="form-grid"><div class="fld"><label>' + T('تاريخ قراءة الأعماق في الشيت') + '</label><input type="date" id="ti-d" value="' + todayStr() + '"></div></div>' +
    card(T('ربط الآليات'), '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>' + T('في الشيت') + '</th><th>' + T('الفئة') + '</th><th>' + T('إطارات') + '</th><th>' + T('في النظام') + '</th></tr></thead><tbody>' +
      p.rows.map(r => '<tr><td class="ltr"><b>' + esc(r.code) + '</b></td><td>' + esc(T(p.classes[r.class])) + '</td><td class="num">' + r.tires.length + '</td><td>' + opt(r) + '</td></tr>').join('') + '</tbody></table></div>', '', true) +
    (p.issues.length ? card(T('ملاحظات على بيانات الشيت ({0})', p.issues.length), '<div id="ti-i"></div>', '', true) : ''),
    onOpen: ov => { if (p.issues.length) renderTable($('#ti-i', ov), [{ key: 'code', label: T('الآلية'), cls: 'pn' }, { label: T('الموقع'), get: x => T(x.position) }, { key: 'serial', label: 'S/N', cls: 'pn' }, { label: T('الملاحظة'), get: x => T(x.issue) }], p.issues); },
    actions: [{ label: T('استيراد {0} إطار', p.tires), cls: 'primary', onClick: async (close, box) => {
      const mapping = {}; $$('[data-map]', box).forEach(s => { if (s.value) mapping[s.dataset.map] = s.value; });
      try { const r = await POST('/api/tires/import', { filename: f.name, data, mapping, date: $('#ti-d', box).value }); close();
        toast(T('تم: {0} آلية جديدة، {1} إطار، {2} قراءة عمق', r.machines_created, r.tires_created, r.readings));
        if (r.skipped.length) modal({ title: T('إطارات لم تُستورد ({0})', r.skipped.length), body: '<div id="ti-s"></div>', onOpen: ov => renderTable($('#ti-s', ov), [{ key: 'code', label: T('الآلية') }, { label: T('الموقع'), get: x => T(x.position) }, { key: 'serial', label: 'S/N' }, { label: T('السبب'), get: x => trErr(x.reason) }], r.skipped), actions: [{ label: T('إغلاق'), onClick: c => c() }] });
        navigate(); } catch (e) { toastErr(e); }
    } }] });
}

/* بطاقة أعماق المداس في صفحة الإطار */
async function tireDepthCard(u) {
  const host = $('#u-depth'); if (!host) return;
  const r = await GET('/api/tires/depths/' + u.id);
  host.innerHTML = card(T('عمق المداس ومعدل التآكل'),
    '<div class="kpis">' + kpi(T('آخر عمق'), r.depth == null ? '—' : numf(r.depth) + ' ' + T('ملم'), r.state ? T(TS_LABEL[r.state]) : '', TS_TONE[r.state]) +
    kpi(T('المتبقي من المداس'), r.pct == null ? '—' : r.pct + '%', T('جديد {0} — استبدال {1} ملم', r.new_depth == null ? '—' : numf(r.new_depth), numf(r.min_depth))) +
    kpi(T('معدل التآكل'), r.wear_rate == null ? '—' : numf(r.wear_rate) + ' ' + T('ملم / 100 ساعة')) + kpi(T('العمر المتبقي المتوقع'), r.remaining_hours == null ? '—' : numf(r.remaining_hours) + ' ' + T('ساعة')) + '</div><div id="u-dt"></div>',
    u.status === 'mounted' && TW() ? btn(T('إضافة قراءة'), 'plus', 'id="u-dadd"', 'sm') : '', false);
  renderTable($('#u-dt'), [{ key: 'date', label: T('التاريخ') }, { key: 'depth', label: T('العمق (ملم)'), type: 'num' }, { key: 'machine_code', label: T('الآلية') }, { label: T('الموقع'), get: x => T(x.position) }, { key: 'hour_meter', label: T('عداد الآلية'), type: 'num' }, { key: 'user_name', label: T('بواسطة') }, { key: 'notes', label: T('ملاحظات') }], r.rows, { empty: T('لا توجد قراءات') });
  if ($('#u-dadd')) $('#u-dadd').onclick = async () => {
    const x = await formModal({ title: T('قراءة عمق المداس'), fields: [{ key: 'depth', label: T('العمق (ملم)'), type: 'number', required: true }, { key: 'hour_meter', label: T('عداد الآلية'), type: 'number' }, { key: 'date', label: T('التاريخ'), type: 'date', def: todayStr() }],
      onSubmit: d => POST('/api/tires/depths', { machine_id: u.machine_id, date: d.date, hour_meter: d.hour_meter || null, readings: [{ unit_id: u.id, depth: d.depth }] }) });
    if (x) tireDepthCard(u);
  };
}

/* ================================================ الإطارات على خطوتين: المستودع يصرف، والمهندس يؤكد التركيب */
function seatMark(cls) { return '<div class="tm-seat' + (cls === 'dump_truck' ? '' : ' c') + '">🪑 ' + T('مقعد السائق') + '</div>'; }
const TY_KIND_TONE = { 'جديد': 'ok', 'مُصلَّح': 'info', 'مستعمل': '' };
const tyKind = k => k === 'جديد' ? T('جديد') : k === 'مُصلَّح' ? T('مُصلَّح') : T('مستعمل');
const tyTitle = (r, m) => r.scope === 'machine' ? T('تقرير إطارات الآلية {0}', (r.machines[0] || {}).code || '') : r.scope === 'class' ? T('تقرير إطارات {0}', m) : T('تقرير إطارات كل الآليات');

/* رسم الآلية لاختيار الموقع: يُظهر الإطارات الحالية ويُعلّم المختار */
function tyrePickGrid(m, sel, skipId) {
  const cell = p => {
    const col = 4 - p.x, row = p.y === 0 ? 1 : p.y < 2.3 ? 2 : 3, t = p.tire && p.tire.id !== skipId ? p.tire : null;
    return '<div class="ty pick-able ' + (p.position === sel ? 'picked' : (t ? t.state : 'empty')) + '" data-pos="' + esc(p.position) + '" style="grid-column:' + col + ';grid-row:' + row + '">' +
      '<div class="pos">' + esc(T(p.position)) + '</div>' + (t ? '<div class="sn ltr">' + esc(t.serial_no) + '</div><div class="dp"><b>' + (t.depth == null ? '—' : numf(t.depth)) + '</b> ' + T('ملم') + '</div>' : '<div class="muted small">' + T('فارغ / غير مسجل') + '</div>') + '</div>';
  };
  return '<div class="tm-grid tm-' + m.class + '" style="max-width:560px;margin:0 auto"><div class="tm-body"><span>' + T('المقدمة') + ' ▲</span></div>' + seatMark(m.class) + m.layout.map(cell).join('') + '</div>' +
    '<div class="tm-hint">' + T('اليمين واليسار حسب يد السائق وهو جالس في مقعده — للأمامي والخلفي.') + '</div>';
}

/* حقول الموقع + فك الإطار الموجود فيه — مشتركة بين تأكيد التركيب والنقل */
async function tyrePositionUI(machineId, skipId) {
  const rep = await GET('/api/tires/report' + qs({ scope: 'machine', machine_id: machineId })).catch(() => null);
  const m = rep && rep.map && rep.map[0];
  const pos = m ? m.layout.map(p => p.position).concat(['احتياط']) : (await GET('/api/tires/positions/' + machineId)).positions;
  const busyOf = p => { if (!m || p === 'احتياط') return null; const c = m.layout.find(x => x.position === p); return c && c.tire && c.tire.id !== skipId ? c.tire : null; };
  return { m, pos, busyOf };
}
function tyreRepHTML() {
  return '<div id="ty-rep" class="alert warn" hidden><b id="ty-rep-t"></b><div class="form-grid" style="margin-top:6px">' +
    '<div class="fld"><label>' + T('سبب فك الإطار القديم') + ' <span class="bad-ink">*</span></label><input id="ty-rr" list="dl_ty_rr"><datalist id="dl_ty_rr">' + (App.meta.dismount_reasons || []).map(x => '<option value="' + esc(TD(x)) + '">').join('') + '</datalist></div>' +
    '<div class="fld"><label>' + T('حالته بعد الفك') + '</label><select id="ty-rc"><option value="repair">' + T('تحتاج إصلاح') + '</option><option value="good">' + T('صالحة للاستخدام') + '</option><option value="scrap">' + T('تالفة / خردة') + '</option></select></div>' +
    '<div class="fld"><label>' + T('عمق الإطار المفكوك (ملم)') + '</label><input id="ty-rd" type="number" step="0.1" min="0"></div>' +
    '<div class="fld"><label>' + T('ملاحظة') + '</label><input id="ty-rn"></div></div></div>';
}
function tyreBindPos(ov, ui, skipId) {
  const sel = $('#ty-pos', ov), grid = $('#ty-grid', ov);
  const draw = () => {
    if (grid && ui.m) { grid.innerHTML = tyrePickGrid(ui.m, sel.value, skipId); $$('[data-pos]', grid).forEach(c => c.onclick = () => { sel.value = c.dataset.pos; draw(); }); }
    const b = ui.busyOf(sel.value);
    $('#ty-rep', ov).hidden = !b;
    if (b) $('#ty-rep-t', ov).textContent = T('الموقع مشغول بالإطار {0} — سيُفك في نفس الخطوة.', b.serial_no);
  };
  sel.onchange = draw; draw();
  return () => { const b = ui.busyOf(sel.value); return b ? { reason: $('#ty-rr', ov).value.trim(), condition: $('#ty-rc', ov).value, depth: $('#ty-rd', ov).value, notes: $('#ty-rn', ov).value.trim() } : null; };
}

async function tyreFitModal(r, done) {
  const ui = await tyrePositionUI(r.machine_id, r.id);
  let getRep = () => null;
  const res = await formModal({ title: T('تأكيد تركيب الإطار {0} على {1}', r.serial_no, r.machine_code), size: 'wide',
    intro: '<div class="alert info">' + esc([r.brand, r.size, r.spec].filter(Boolean).join(' · ')) + (r.voucher_no ? ' — ' + T('سند {0}', r.voucher_no) : '') + ' — ' + esc(tyKind(r.kind_label)) + '</div>',
    fields: [{ key: 'confirm', type: 'checkbox', label: T('أؤكد أن هذا الإطار رُكّب فعلاً على الآلية {0}', r.machine_code), span: 'all' },
      { key: 'hour_meter', label: T('عداد ساعات الآلية عند التركيب'), type: 'number', required: true, def: r.machine_hm || '' },
      { key: 'date', label: T('تاريخ التركيب'), type: 'date', def: todayStr() },
      { key: 'depth', label: T('عمق المداس عند التركيب (ملم)'), type: 'number' },
      { key: 'reason', label: T('سبب التركيب'), list: (r._reasons || []).map(TD) },
      { key: 'pos_html', type: 'html', span: 'all', html: '<div class="fld"><label>' + T('الموقع (حسب يد السائق)') + ' <span class="bad-ink">*</span></label><select id="ty-pos">' + ui.pos.map(p => '<option value="' + esc(p) + '">' + esc(T(p)) + '</option>').join('') + '</select></div><div id="ty-grid"></div>' + tyreRepHTML() },
      { key: 'notes', label: T('ملاحظات'), span: 'all' }],
    onOpen: ov => { const sel = $('#ty-pos', ov); const free = ui.pos.find(p => p !== 'احتياط' && !ui.busyOf(p)); if (free) sel.value = free; getRep = tyreBindPos(ov, ui, r.id); },
    submit: T('تأكيد التركيب'),
    onSubmit: (d, ov) => { if (!d.confirm) throw new Error(T('أكّد أن الإطار رُكّب فعلاً على هذه الآلية')); delete d.pos_html; d.position = $('#ty-pos', ov).value; d.replace = getRep(); return POST('/api/tyre-fit/' + r.id + '/fit', d); } });
  if (res) { toast(T('تم تأكيد التركيب') + (res.dismounted ? ' — ' + T('فُك الإطار {0}', res.dismounted.serial_no) : '')); done && done(); }
}

async function tyreRejectModal(r, done) {
  const res = await formModal({ title: T('ليس لهذه الآلية — {0}', r.serial_no), fields: [{ key: 'notes', label: T('ملاحظة لأمين المستودع (أين رُكّب فعلاً، أو لماذا لم يُركّب)'), type: 'textarea', required: true, span: 'all' }],
    submit: T('إرسال الاعتراض'), onSubmit: d => POST('/api/tyre-fit/' + r.id + '/reject', d) });
  if (res) { toast(T('أُعيد لأمين المستودع')); done && done(); }
}

async function tyreUnissue(r, done) {
  if (!await confirmBox(T('إرجاع الإطار {0} إلى المستودع؟', r.serial_no) + (r.voucher_no ? '\n' + T('يُنشأ سند إرجاع على الآلية {0}.', r.machine_code) : ''), { ok: T('إرجاع للمستودع') })) return;
  try { const x = await POST('/api/tyres/' + r.id + '/unissue', {}); toast(T('أُرجع للمستودع') + (x.voucher_no ? ' — ' + x.voucher_no : '')); done && done(); } catch (e) { toastErr(e); }
}

/* أمين المستودع: صرف إطار مسجّل من الساحة (مُصلَّح أو مستعمل أو جديد مسجّل برقمه) */
async function tyreYardModal(done, unit) {
  const rows = unit ? [unit] : await GET('/api/tires/yard');
  if (!rows.length) return toast(T('لا توجد إطارات مسجّلة صالحة في الساحة'), 'err');
  let mp = null;
  const res = await formModal({ title: T('صرف إطار مسجّل على آلية'), size: 'wide',
    fields: [{ key: 'm_html', type: 'html', html: '<div class="fld"><label>' + T('الآلية') + ' <span class="bad-ink">*</span></label><div id="ty-m"></div></div>' },
      { key: 'date', label: T('التاريخ'), type: 'date', def: todayStr() },
      { key: 'u_html', type: 'html', span: 'all', html: '<div class="fld"><label>' + T('ابحث بالـ S/N أو المقاس') + '</label><input id="ty-q"></div><div class="table-wrap"><table class="tbl"><thead><tr><th></th><th>S/N</th><th>' + T('المقاس / النوع') + '</th><th>' + T('الحالة') + '</th><th>' + T('المصدر') + '</th><th>' + T('ساعات سابقة') + '</th><th>' + T('آخر عمق') + '</th>' + (COSTS() ? '<th>' + T('الكلفة على الآلية') + '</th>' : '') + '</tr></thead><tbody id="ty-rows"></tbody></table></div>' },
      { key: 'notes', label: T('ملاحظات'), span: 'all' }],
    onOpen: ov => {
      mp = pickerField($('#ty-m', ov), 'machines', { ph: T('رقم الآلية…'), show: m => '<b>' + esc(m.code) + '</b> ' + esc(TD(m.type)) });
      const draw = () => { const f = ($('#ty-q', ov).value || '').trim().toUpperCase();
        $('#ty-rows', ov).innerHTML = rows.filter(r => !f || (r.serial_no + ' ' + r.size + ' ' + r.brand).toUpperCase().includes(f)).map((r, i) => '<tr><td><input type="radio" name="ty-u" value="' + r.id + '"' + (rows.length === 1 || i === 0 ? ' checked' : '') + '></td><td class="pn">' + esc(r.serial_no) + '</td><td class="ltr">' + esc(r.size + ' ' + (r.brand || '')) + '</td><td>' + badge(tyKind(r.kind_label), TY_KIND_TONE[r.kind_label]) + (r.awaiting_invoice ? ' ' + badge(T('بانتظار فاتورة الإصلاح'), 'warn') : '') + '</td><td>' + esc(r.from_machine ? T('فُك من {0}', r.from_machine) + (r.from_reason ? ' — ' + TD(r.from_reason) : '') : (r.kind_label === 'جديد' ? T('رصيد المستودع') : '—')) + '</td><td class="num">' + numf(r.total_hours || 0) + '</td><td class="num">' + (r.last_depth == null ? '—' : numf(r.last_depth)) + '</td>' +
          (COSTS() ? '<td>' + (r.charge == null ? T('سعر الصنف (FIFO)') : r.charge > 0 ? money(r.charge) + ' ' + T('(كلفة الإصلاح)') : (r.awaiting_invoice ? T('تُضاف عند وصول الفاتورة') : '0 ' + T('(مستعمل بلا كلفة)'))) + '</td>' : '') + '</tr>').join(''); };
      $('#ty-q', ov).oninput = draw; draw();
    },
    submit: T('صرف — بانتظار تأكيد المهندس'),
    onSubmit: (d, ov) => { const m = mp && mp.get(); if (!m) throw new Error(T('اختر الآلية')); const u = $('input[name="ty-u"]:checked', ov); if (!u) throw new Error(T('اختر الإطار'));
      return POST('/api/tyres/' + u.value + '/issue', { machine_id: m.id, date: d.date, notes: d.notes }); } });
  if (res) { toast(T('صُرف الإطار — يظهر للمهندس في «بانتظار التركيب»') + (res.voucher_no ? ' — ' + res.voucher_no : '')); done && done(); }
}

/* المهندس: نقل إطار من آلية لآلية مباشرة، أو تبديل موقعه على نفس الآلية */
async function tyreTransferModal(u, done) {
  let mp = null, ui = null, getRep = () => null;
  const res = await formModal({ title: T('نقل الإطار {0}', u.serial_no), size: 'wide',
    intro: '<div class="alert info">' + T('من: {0} — {1}', u.machine_code, TD(u.position)) + '. ' + T('يبقى نفس سجل الإطار: ساعاته السابقة تُجمع مع الجديدة، وقراءات العمق تستمر، ولا كلفة جديدة على الآلية الأخرى.') + '</div>',
    fields: [{ key: 'from_hour_meter', label: T('عداد {0} عند الفك', u.machine_code), type: 'number', required: true, def: u.machine_meter || '' },
      { key: 'depth', label: T('عمق المداس عند النقل (ملم)'), type: 'number' },
      { key: 'reason', label: T('سبب النقل'), required: true, span: 'all' },
      { key: 'm_html', type: 'html', html: '<div class="fld"><label>' + T('إلى الآلية') + ' <span class="bad-ink">*</span></label><div id="ty-m"></div></div>' },
      { key: 'hour_meter', label: T('عداد الآلية الجديدة عند التركيب'), type: 'number', required: true },
      { key: 'date', label: T('تاريخ النقل'), type: 'date', def: todayStr() },
      { key: 'pos_html', type: 'html', span: 'all', html: '<div id="ty-pw"><div class="muted">' + T('اختر الآلية أولاً') + '</div></div>' }],
    onOpen: ov => {
      mp = pickerField($('#ty-m', ov), 'machines', { ph: T('رقم الآلية…'), show: m => '<b>' + esc(m.code) + '</b> ' + esc(TD(m.type)), onChange: async m => {
        if (!m) return; ui = await tyrePositionUI(m.id, u.id);
        if (m.id === u.machine_id) $('[name="hour_meter"]', ov).value = $('[name="from_hour_meter"]', ov).value; else if (m.hour_meter) $('[name="hour_meter"]', ov).value = m.hour_meter;
        $('#ty-pw', ov).innerHTML = '<div class="fld"><label>' + T('الموقع (حسب يد السائق)') + ' <span class="bad-ink">*</span></label><select id="ty-pos">' + ui.pos.map(p => '<option value="' + esc(p) + '">' + esc(T(p)) + '</option>').join('') + '</select></div><div id="ty-grid"></div>' + tyreRepHTML();
        getRep = tyreBindPos(ov, ui, u.id); } });
    },
    submit: T('تنفيذ النقل'),
    onSubmit: (d, ov) => { const m = mp && mp.get(); if (!m || !$('#ty-pos', ov)) throw new Error(T('اختر الآلية')); delete d.m_html; delete d.pos_html; d.machine_id = m.id; d.position = $('#ty-pos', ov).value; d.replace = getRep();
      return POST('/api/tyre-fit/' + u.id + '/transfer', d); } });
  if (res) { toast(T('تم النقل')); done && done(); }
}

/* قائمة «بانتظار التركيب» — للمهندس (تأكيد/اعتراض) ولأمين المستودع (إرجاع/متابعة) */
async function tyrePending(el, reload) {
  const p = await GET('/api/tires/pending');
  const fitter = can('units_manage');
  const store = can('issue_create', 'return_create');
  const rows = p.rows.map(r => Object.assign(r, { _reasons: p.fit_reasons }));
  el.innerHTML = card(T('إطارات صُرفت وتنتظر تأكيد التركيب') + ' (' + rows.length + ')', rows.length ? rows.map((r, i) =>
    '<div class="pend' + (r.late || r.issue_flag ? ' late' : '') + '"><div><b class="ltr">' + esc(r.machine_code) + '</b> · S/N <b class="ltr">' + esc(r.serial_no) + '</b> · ' + esc(r.brand || '') + ' · <span class="ltr">' + esc([r.size, r.spec].filter(Boolean).join(' ')) + '</span> ' + badge(tyKind(r.kind_label), TY_KIND_TONE[r.kind_label]) +
      '<div class="muted small">' + (r.voucher_no ? T('سند {0}', r.voucher_no) + ' · ' : '') + T('صُرف {0}', r.issue_date || '') + (r.issued_by ? ' · ' + esc(r.issued_by) : '') + (r.late ? ' · <span class="bad-ink">' + T('تجاوز {0} ساعة دون تأكيد', p.alert_hours) + '</span>' : '') + '</div>' +
      (r.issue_flag === 'rejected' ? '<div class="bad-ink small">' + T('اعتراض المهندس: {0}', esc(r.reject_note || '')) + '</div>' : '') + '</div><div class="acts">' +
      (fitter ? btn(T('تأكيد التركيب'), 'check', 'data-fit="' + i + '"', 'primary sm') + btn(T('ليس لهذه الآلية'), 'x', 'data-rej="' + i + '"', 'sm') : '') +
      (store ? btn(T('إرجاع للمستودع'), 'ret', 'data-un="' + i + '"', 'sm') : '') + '</div></div>').join('') : '<div class="empty-state">' + T('لا توجد إطارات بانتظار التركيب') + '</div>',
    can('issue_create') ? btn(T('صرف إطار مسجّل (مُصلَّح / مستعمل)'), 'out', 'id="ty-yard"', 'sm') : '');
  $$('[data-fit]', el).forEach(b => b.onclick = () => tyreFitModal(rows[+b.dataset.fit], reload));
  $$('[data-rej]', el).forEach(b => b.onclick = () => tyreRejectModal(rows[+b.dataset.rej], reload));
  $$('[data-un]', el).forEach(b => b.onclick = () => tyreUnissue(rows[+b.dataset.un], reload));
  if ($('#ty-yard', el)) $('#ty-yard', el).onclick = () => tyreYardModal(reload);
}

/* التقرير: آلية واحدة / نوع آليات / الكل — طباعة وExcel بثلاث أوراق */
const TY_EV = () => ({ issue: T('صرف على آلية'), mount: T('تركيب'), dismount: T('فك'), reject: T('اعتراض: ليس لهذه الآلية'), unissue: T('إرجاع قبل التركيب') });
async function tyreReport(el) {
  const classes = [['dump_truck', T('القلابات')], ['wheel_loader', T('اللوادر')], ['grader', T('الجريدرات')]];
  el.innerHTML = card(T('تقرير الإطارات'), '<div class="form-grid g4f"><div class="fld"><label>' + T('النطاق') + '</label><select id="tr-s"><option value="machine">' + T('آلية واحدة') + '</option><option value="class">' + T('نوع آليات') + '</option><option value="all">' + T('الكل') + '</option></select></div>' +
    '<div class="fld" id="tr-mf"><label>' + T('الآلية') + '</label><div id="tr-m"></div></div><div class="fld" id="tr-cf" hidden><label>' + T('نوع الآليات') + '</label><select id="tr-c">' + classes.map(c => '<option value="' + c[0] + '">' + c[1] + '</option>').join('') + '</select></div>' +
    '<div class="fld"><label>' + T('من') + '</label><input type="date" id="tr-f"></div><div class="fld"><label>' + T('إلى') + '</label><input type="date" id="tr-t" value="' + todayStr() + '"></div></div>' +
    '<div style="margin-top:10px">' + btn(T('عرض'), 'search', 'id="tr-go"', 'primary') + ' ' + btn(T('طباعة'), 'print', 'id="tr-p"') + ' ' + (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="tr-x"') : '') + '</div>') + '<div id="tr-out"></div>';
  const mp = pickerField($('#tr-m', el), 'machines', { ph: T('رقم الآلية…'), show: m => '<b>' + esc(m.code) + '</b> ' + esc(TD(m.type)) });
  $('#tr-s', el).onchange = () => { const v = $('#tr-s', el).value; $('#tr-mf', el).hidden = v !== 'machine'; $('#tr-cf', el).hidden = v !== 'class'; };
  const C1 = [{ key: 'machine_code', label: T('الآلية') }, { label: T('الموقع (حسب يد السائق)'), get: r => TD(r.position) }, { key: 'serial_no', label: 'S/N', cls: 'pn' }, { key: 'brand', label: T('النوع / الماركة') }, { key: 'size', label: T('المقاس') }, { key: 'spec', label: T('المواصفة') },
    { key: 'mount_date', label: T('تاريخ التركيب') }, { key: 'mount_hour_meter', label: T('عداد التركيب'), type: 'num' }, { key: 'running_hours', label: T('ساعات على الآلية'), type: 'num' }, { key: 'depth', label: T('آخر عمق (ملم)'), type: 'num' }, { key: 'depth_date', label: T('تاريخ القراءة') },
    { key: 'wear_rate', label: T('ملم / 100 ساعة'), type: 'num' }, { key: 'remaining_hours', label: T('متبقٍ ≈ (ساعة)'), type: 'num' }, { label: T('الحالة'), get: r => r.state ? T(TS_LABEL[r.state]) : '' }];
  const C2 = [{ key: 'date', label: T('التاريخ') }, { key: 'machine_code', label: T('الآلية') }, { label: T('العملية'), get: r => TY_EV()[r.type] || r.type }, { label: T('الموقع'), get: r => TD(r.position || '') }, { key: 'serial_no', label: 'S/N', cls: 'pn' }, { key: 'size', label: T('المقاس') },
    { key: 'hour_meter', label: T('العداد'), type: 'num' }, { key: 'hours', label: T('ساعات العمل'), type: 'num' }, { label: T('السبب / الملاحظة'), get: r => [TD(r.reason || ''), r.notes].filter(Boolean).join(' — ') }, { key: 'voucher_no', label: T('السند') }, { key: 'user_name', label: T('بواسطة') }];
  const C3 = [{ key: 'date', label: T('التاريخ') }, { key: 'machine_code', label: T('الآلية') }, { label: T('الموقع'), get: r => TD(r.position || '') }, { key: 'serial_no', label: 'S/N', cls: 'pn' }, { key: 'size', label: T('المقاس') }, { key: 'depth', label: T('العمق (ملم)'), type: 'num' }, { key: 'hour_meter', label: T('العداد'), type: 'num' }, { key: 'notes', label: T('ملاحظات') }, { key: 'user_name', label: T('بواسطة') }];
  let last = null;
  const load = async () => {
    const s = $('#tr-s', el).value, m = mp.get();
    if (s === 'machine' && !m) throw new Error(T('اختر الآلية'));
    last = await GET('/api/tires/report' + qs({ scope: s, machine_id: m ? m.id : '', class: $('#tr-c', el).value, from: $('#tr-f', el).value, to: $('#tr-t', el).value }));
    return last;
  };
  const sub = r => (r.from || r.to ? T('من {0} إلى {1}', r.from || '—', r.to || '—') : '');
  const ttl = r => tyTitle(r, (classes.find(c => c[0] === $('#tr-c', el).value) || [])[1]);
  $('#tr-go', el).onclick = async () => { try { const r = await load(); const o = $('#tr-out', el);
    o.innerHTML = (r.map.length ? card(T('خريطة الإطارات'), tireMachineCard(r.map[0])) : '') + (r.pending.length ? '<div class="alert warn">' + T('{0} إطار صُرف وينتظر تأكيد التركيب', r.pending.length) + '</div>' : '') +
      card(T('الإطارات الحالية') + ' (' + r.current.length + ')', '<div id="tr-1"></div>', '', true) + card(T('سجل التركيب والفك') + ' (' + r.history.length + ')', '<div id="tr-2"></div>', '', true) + card(T('قراءات العمق') + ' (' + r.depths.length + ')', '<div id="tr-3"></div>', '', true);
    renderTable($('#tr-1', o), C1, r.current, { onRow: x => go('#/units/' + x.id) }); renderTable($('#tr-2', o), C2, r.history); renderTable($('#tr-3', o), C3, r.depths); } catch (e) { toastErr(e); } };
  $('#tr-p', el).onclick = async () => { try { const r = await load();
    printDoc(ttl(r), todayStr(), (sub(r) ? '<div class="muted">' + esc(sub(r)) + '</div>' : '') + (r.map.length ? '<div class="p-map">' + tireMachineCard(r.map[0]) + '</div>' : '') +
      '<h3>' + T('الإطارات الحالية') + '</h3>' + pTable(C1, r.current) + '<h3>' + T('سجل التركيب والفك') + '</h3>' + pTable(C2, r.history) + (r.scope === 'machine' ? '<h3>' + T('قراءات العمق') + '</h3>' + pTable(C3, r.depths) : '')); } catch (e) { toastErr(e); } };
  if ($('#tr-x', el)) $('#tr-x', el).onclick = async () => { try { const r = await load();
    const sh = (title, cols, rows) => { cols = visCols(cols); return { title, columns: cols.map(c => ({ label: c.label, type: isNumCol(c) ? 'number' : 'text' })), rows: rows.map(x => cols.map(c => { const v = c.get ? c.get(x) : x[c.key]; return v == null ? '' : v; })) }; };
    await download('/api/export', { method: 'POST', body: { title: ttl(r), subtitle: sub(r), sheets: [sh(T('الإطارات الحالية'), C1, r.current), sh(T('سجل التركيب والفك'), C2, r.history), sh(T('قراءات العمق'), C3, r.depths)] } }); } catch (e) { toastErr(e); } };
}
