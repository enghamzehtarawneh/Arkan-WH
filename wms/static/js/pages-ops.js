/* السندات، طلبات الشراء، الفواتير، الجرد، الإطارات والقطع المستعملة والإصلاحات */
'use strict';
const V_TITLE = { OUT: 'سند إخراج مواد (على آلية)', CUS: 'سند تسليم عهدة / عدد', CUR: 'سند إرجاع عهدة', IN: 'سند إدخال (استلام) مواد', RET: 'سند إرجاع مواد', ADJ: 'سند تسوية مخزنية', OPEN: 'سند رصيد افتتاحي', EXT: 'سند صرف لجهة خارجية' };
const V_PERM = { OUT: 'issue_create', IN: 'receipt_create', RET: 'return_create', ADJ: 'adjust_create', EXT: 'external_issue', CUS: 'issue_create' };
/* فواتير الاستيراد: العملة رمز من 3 أحرف، والدينار هو الأساس */
const FX_CURS = ['JOD', 'INR', 'USD', 'EUR', 'CNY', 'AED', 'SAR', 'TRY', 'GBP'];
const curList = id => '<datalist id="' + id + '">' + FX_CURS.map(c => '<option value="' + c + '">').join('') + '</datalist>';
const curOf = v => { const c = String(v || '').trim().toUpperCase(); return c && c !== 'JOD' ? c : ''; };
const CHARGE_KINDS = { freight: 'شحن', customs: 'رسوم جمركية', clearance: 'تخليص', import_tax: 'ضريبة مبيعات الاستيراد', other: 'أخرى' };

/* ================================================ سند جديد */
route('/vouchers/new/:type', async (q, type) => {
  if (!V_PERM[type]) throw new Error(T('نوع السند غير صحيح'));
  if (!can(V_PERM[type])) throw new Error(T('ليست لديك صلاحية لهذه العملية'));
  const C = COSTS(), back = can('backdate');
  const st = { lines: [], machine: null, emp: null };
  let h = pageHead(T(V_TITLE[type]), type === 'OUT' ? T('تُحمّل تكلفة المواد على الآلية أو مركز الكلفة المختار، ويُسجّل تاريخ ووقت الصرف ومن صرف ومن استلم') : type === 'EXT' ? T('تخرج المواد من رصيد المستودع بسعر التكلفة وتُسجّل باسم الجهة الخارجية، ولا تُحمّل على أي آلية من آليات الشركة') : '', '');
  let head = '';
  if (type === 'CUS') head += '<div class="fld span2"><label>' + T('الموظف المستلم للعهدة') + ' <span class="req">*</span></label><div id="v-emp"></div></div>' +
    '<div class="fld span2"><label>' + T('الغرض') + '</label><input type="text" id="v-reason" placeholder="' + T('مثال: عدّة الورشة، عهدة شخصية للفني…') + '"></div>';
  if (type === 'OUT') head += '<div class="fld span-all"><label>' + T('جهة الصرف') + '</label><div class="dest-sel" id="v-dest"><label class="check"><input type="radio" name="v-dest" value="m" checked> ' + T('آلية / مركز كلفة') + '</label>' +
    '<label class="check"><input type="radio" name="v-dest" value="p"> 🛢 ' + T('نقطة تزويد زيوت') + '</label></div></div>' +
    '<div class="fld span2" id="v-pt-f" hidden><label>' + T('نقطة التزويد') + ' <span class="req">*</span></label><select id="v-pt"></select><div class="hint">' + T('الزيوت والشحوم تُصرف بالبرميل لنقطة التزويد، ويتابع قسم الزيوت توزيعها على الآليات باللتر من النموذج اليومي.') + '</div></div>';
  if (type === 'OUT' || type === 'RET') {
    head += '<div class="fld span2" id="v-mach-f"><label>' + T('الآلية / مركز الكلفة (رقمها أو لوحتها)') + ' <span class="req">*</span></label><div id="v-mach"></div></div>' +
      '<div class="fld"><label>' + (type === 'OUT' ? T('المستلم') : T('أرجعها')) + (type === 'OUT' ? ' <span class="req">*</span>' : '') + '</label><div id="v-emp"></div></div>' +
      '<div class="fld"><label>' + T('الخام / موقع العمل') + '</label><select id="v-site">' + siteOpts('') + '</select></div>';
    if (type === 'OUT') head += '<div class="fld" id="v-hm-f"><label id="v-hm-l">' + T('قراءة العداد') + '</label><input type="number" id="v-hm" step="any"></div>' +
      '<div class="fld"><label>' + T('سبب الصرف') + '</label><input type="text" id="v-reason" list="dl-reason"><datalist id="dl-reason">' + ['صيانة دورية', 'إصلاح عطل', 'استبدال قطع', 'طارئ', 'مواد استهلاكية', 'أخرى'].map(x => '<option value="' + esc(T(x)) + '">').join('') + '</datalist></div>';
  }
  if (type === 'IN') {
    head += '<div class="fld"><label>' + T('المورد') + '</label><select id="v-sup"><option value="">—</option></select></div>' +
      '<div class="fld"><label>' + T('رقم الفاتورة') + '</label><input type="text" id="v-inv"></div><div class="fld"><label>' + T('تاريخ الفاتورة') + '</label><input type="date" id="v-invd"></div>' +
      '<div class="fld"><label>' + T('عملة الفاتورة') + '</label><input type="text" id="v-cur" class="ltr-in" list="dl-cur" value="JOD" maxlength="3" autocomplete="off">' + curList('dl-cur') + '</div>' +
      '<div class="fld" id="v-fx-f" hidden><label>' + T('سعر الصرف (دينار لكل وحدة)') + ' <span class="req">*</span></label><input type="number" id="v-fx" step="any" min="0"></div>' +
      '<div class="fld" id="v-fxd-f" hidden><label>' + T('تاريخ سعر الصرف') + '</label><input type="date" id="v-fxd"></div>' +
      '<div class="fld"><label>' + T('على طلب شراء (اختياري)') + '</label><select id="v-pr"><option value="">—</option></select></div>' +
      '<div class="fld span-all"><label class="check"><input type="checkbox" id="v-await"> ' + T('الفاتورة لم تصل بعد — استلام بلا قيمة، ويُوسم «بانتظار الفاتورة»') + '</label></div>' +
      (can('issue_create') ? '<div class="fld span-all"><label class="check"><input type="checkbox" id="v-dir"> ' + T('صرف مباشر على آلية بكامل الكميات بعد الإدخال') + '</label></div>' +
        '<div class="fld span2" id="v-dirm-f" hidden><label>' + T('الآلية') + ' <span class="req">*</span></label><div id="v-dirm"></div></div>' +
        '<div class="fld" id="v-dirr-f" hidden><label>' + T('المستلم') + ' <span class="req">*</span></label><div id="v-dirr"></div></div>' : '');
  }
  if (type === 'ADJ') head += '<div class="fld"><label>' + T('سبب التسوية') + ' <span class="req">*</span></label><input type="text" id="v-reason" list="dl-adj"><datalist id="dl-adj">' + ['إتلاف مواد تالفة', 'فرق جرد', 'تصحيح خطأ إدخال', 'أخرى'].map(x => '<option value="' + esc(T(x)) + '">').join('') + '</datalist></div>';
  if (type === 'EXT') {
    head += '<div class="fld"><label>' + T('نوع الجهة') + ' <span class="req">*</span></label><select id="v-pk">' + Object.keys(PARTY).map(k => '<option value="' + k + '">' + T(PARTY[k]) + '</option>').join('') + '</select></div>' +
      '<div class="fld"><label>' + T('اسم الجهة') + ' <span class="req">*</span></label><input type="text" id="v-pn"></div>' +
      '<div class="fld"><label>' + T('رقم الاتفاقية / المرجع') + '</label><input type="text" id="v-pref"></div>' +
      '<div class="fld"><label>' + T('آلية الجهة / رقم لوحتها') + '</label><input type="text" id="v-pm"></div>' +
      '<div class="fld"><label>' + T('المستلم') + ' <span class="req">*</span></label><input type="text" id="v-rcv"></div>' +
      '<div class="fld span-all muted small">' + T('قيمة المواد تظهر في الكشف الدوري الذي يُرسل لإدارة الشركة لخصمها من مستخلص الجهة.') + '</div>';
  }
  head += '<div class="fld"><label>' + T('التاريخ') + '</label><input type="date" id="v-date" value="' + todayStr() + '"' + (back ? '' : ' disabled') + '></div>' +
    '<div class="fld"><label>' + T('الوقت') + '</label><input type="time" id="v-time" value="' + nowTime() + '"' + (back ? '' : ' disabled') + '></div>' +
    '<div class="fld span-all"><label>' + T('ملاحظات') + '</label><input type="text" id="v-notes"></div>';
  h += card(T('بيانات السند'), '<div class="form-grid g4f">' + head + '</div>' + (back ? '' : '<div class="hint" style="margin-top:6px">' + T('التاريخ والوقت يُسجلان تلقائياً لحظة الحفظ.') + '</div>'));
  if (type === 'RET') h += card(T('المواد المصروفة لهذه الآلية (يمكن إرجاعها)'), '<div id="v-issued"><div class="muted">' + T('اختر الآلية أولاً') + '</div></div>', '', true);
  h += card(T('المواد'), '<div class="scan-row"><div id="v-scan" style="flex:1"></div><span class="muted small">' + T('اكتب رقم القطعة أو اسمها واختر من القائمة، أو اضغط Enter بعد كتابة الرقم كاملاً') + '</span></div><div id="v-lines" class="doc-lines"></div>', '');
  h += '<div class="card"><div class="right-total" id="v-total"></div><div class="bd" style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn primary" id="v-save">' + icon('check', 16) + T('حفظ وترحيل السند') + '</button><button class="btn" id="v-save-print">' + icon('print', 16) + T('حفظ وطباعة') + '</button><div class="form-err" id="v-err"></div></div></div>';
  main().innerHTML = h;

  if (type === 'CUS') st.ep = pickerField($('#v-emp'), 'employees', { ph: T('اسم الموظف…'), freeText: true, show: p => esc(p.name) + (p.job_title ? ' <span class="mini">' + esc(p.job_title) + '</span>' : ''), onChange: p => { st.emp = p; } });
  // الآلية والمستلم
  if (type === 'OUT' || type === 'RET') {
    const mp = pickerField($('#v-mach'), 'machines', { ph: T('رقم الآلية أو رقم اللوحة…'), show: m => '<b>' + esc(m.code) + '</b> — ' + esc(TD(m.type)) + ' ' + esc(m.model || '') + (m.plate_no ? ' · ' + T('لوحة') + ' <b class="ltr">' + esc(m.plate_no) + '</b>' : '') + ' <span class="mini">' + T('العداد') + ': ' + numf(m.hour_meter) + ' ' + meterLbl(m.meter_unit) + '</span>',
      onChange: async m => { st.machine = m; await onMachine(); } });
    const ep = pickerField($('#v-emp'), 'employees', { ph: T('اسم الفني أو المستلم…'), freeText: true, show: p => esc(p.name) + (p.job_title ? ' <span class="mini">' + esc(p.job_title) + '</span>' : ''), onChange: p => { st.emp = p; } });
    st.ep = ep;
    const onMachine = async () => {
      if (st.machine) $('#v-site').innerHTML = siteOpts(st.machine.site || '');
      if (type === 'OUT') {
        $('#v-hm-l').textContent = T('قراءة العداد') + (st.machine ? ' (' + meterLbl(st.machine.meter_unit) + ')' : '');
        $('#v-hm').placeholder = st.machine ? T('آخر قراءة: {0}', numf(st.machine.hour_meter)) : '';
      }
      if (type === 'RET') {
        if (!st.machine) { $('#v-issued').innerHTML = ''; return; }
        const rows = await GET('/api/machines/' + st.machine.id + '/issued-items');
        renderTable($('#v-issued'), [{ key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'name', label: T('الصنف') }, { key: 'net_qty', label: T('صافي المصروف'), type: 'qty' }, { key: 'last_date', label: T('آخر صرف') }, { key: 'last_cost', label: T('تكلفة آخر صرف'), type: 'money' }, { label: '', html: r => '<button class="btn sm" data-add="' + r.id + '">' + T('إضافة') + '</button>' }], rows, { empty: T('لم يُصرف لهذه الآلية أي مواد') });
        $$('[data-add]', $('#v-issued')).forEach(b => b.onclick = () => { const r = rows.find(x => String(x.id) === b.dataset.add); addLine({ id: r.id, part_no: r.part_no, name: r.name, unit: r.unit, qty: r.net_qty, avg_cost: r.last_cost }, 1); });
      }
    };
    if (type === 'OUT') {
      st.oil = { points: [], items: {} };
      const ptSite = () => { const o = $('#v-pt') && $('#v-pt').selectedOptions[0]; if (o) $('#v-site').innerHTML = siteOpts(o.dataset.site || ''); };
      st.setDest = d => {
        if (!$('#v-pt-f')) return;
        st.dest = d; $$('input[name="v-dest"]').forEach(r => { r.checked = r.value === d; });
        $('#v-pt-f').hidden = d !== 'p'; $('#v-mach-f').hidden = $('#v-hm-f').hidden = d === 'p';
        const h1 = $('.page-head h1'), sb = $('.page-head .sub');
        if (h1) h1.textContent = d === 'p' ? T('سند إخراج زيوت لنقطة تزويد') : T(V_TITLE.OUT);
        if (sb) sb.textContent = d === 'p' ? T('تخرج البراميل من رصيد المستودع بكلفتها إلى نقطة التزويد، ويُحمّل قسم الزيوت كلفتها على الآليات باللتر.') : T('تُحمّل تكلفة المواد على الآلية أو مركز الكلفة المختار، ويُسجّل تاريخ ووقت الصرف ومن صرف ومن استلم');
        if (d === 'p') { ptSite(); $('#v-reason').value = $('#v-reason').value || T('صرف زيوت لنقطة التزويد'); }
        if (st._ready) drawLines();
      };
      $$('input[name="v-dest"]').forEach(r => r.onchange = () => st.setDest(r.value));
      $('#v-pt').onchange = ptSite;
      st.setDest(q.point != null ? 'p' : 'm');
      try { const om = await GET('/api/oils/meta'); st.oil.points = om.points.filter(p => p.active); om.fluids.filter(f => f.active && f.item_id).forEach(f => { st.oil.items[f.item_id] = f.name; }); } catch (e) { }
      if (!$('#v-pt')) return;      // غادر المستخدم الصفحة أثناء التحميل
      $('#v-pt').innerHTML = st.oil.points.map(p => '<option value="' + p.id + '" data-site="' + esc(p.site || '') + '">' + esc(TD(p.name)) + '</option>').join('');
      if (q.point) $('#v-pt').value = q.point;
      if (!st.oil.points.length) { $('#v-dest').hidden = true; st.setDest('m'); } else if (st.dest === 'p') ptSite();
    }
    if (q.machine) { try { const m = (await GET('/api/machines' + qs({ q: '', limit: 2000 }))).find(x => String(x.id) === String(q.machine)); if (m) { mp.set(m); st.machine = m; await onMachine(); } } catch (e) { } }
  }
  if (type === 'IN') {
    const curChg = () => { const was = st.cur; st.cur = curOf($('#v-cur').value); $('#v-fx-f').hidden = $('#v-fxd-f').hidden = !st.cur; if (!was && st.cur) st.lines.forEach(l => { l.unit_cost = ''; }); drawLines(); };
    $('#v-cur').addEventListener('change', curChg); $('#v-fx').addEventListener('input', () => calc());
    const aw = $('#v-await'); aw.onchange = () => { st.awaiting = aw.checked; $('#v-inv').disabled = $('#v-invd').disabled = $('#v-cur').disabled = aw.checked; if (aw.checked) { $('#v-inv').value = ''; $('#v-invd').value = ''; $('#v-cur').value = 'JOD'; curChg(); } drawLines(); };
    if ($('#v-dir')) {
      st.dm = pickerField($('#v-dirm'), 'machines', { ph: T('رقم الآلية أو رقم اللوحة…'), show: m => '<b>' + esc(m.code) + '</b> — ' + esc(TD(m.type)) + ' ' + esc(m.model || ''), onChange: m => { st.dirMachine = m; } });
      st.dr = pickerField($('#v-dirr'), 'employees', { ph: T('اسم الفني أو المستلم…'), freeText: true, show: p => esc(p.name), onChange: () => { } });
      $('#v-dir').onchange = () => { const on = $('#v-dir').checked; $('#v-dirm-f').hidden = $('#v-dirr-f').hidden = !on; };
    }
    const sups = await GET('/api/suppliers'); $('#v-sup').innerHTML += sups.map(s => '<option value="' + s.id + '">' + esc(s.name) + '</option>').join('');
    if (can('pr_view', 'pr_create', 'pr_approve', 'receipt_create')) {
      const prs = await GET('/api/prs' + qs({ status: 'receivable' })); $('#v-pr').innerHTML += prs.map(p => '<option value="' + p.id + '">' + esc(p.no + ' — ' + p.date + (p.supplier ? ' — ' + p.supplier : '')) + '</option>').join('');
      $('#v-pr').onchange = async () => {
        const id = $('#v-pr').value; if (!id) return; const p = await GET('/api/prs/' + id);
        if (p.supplier_id && !$('#v-sup').value) $('#v-sup').value = p.supplier_id;
        if (p.machine_id && st.dm && !st.dirMachine) { try { const m = (await GET('/api/machines' + qs({ q: p.machine_code, limit: 20 }))).find(x => x.id === p.machine_id); if (m) { st.dm.set(m); st.dirMachine = m; } } catch (e) { } }
        st.lines = []; p.lines.filter(l => l.item_id && l.qty > l.received_qty).forEach(l => st.lines.push({ item: { id: l.item_id, part_no: l.part_no, name: l.description, unit: l.unit, qty: l.stock_qty }, qty: l.qty - l.received_qty, unit_cost: l.est_price || '' }));
        const nolink = p.lines.filter(l => !l.item_id); if (nolink.length) toast(T('{0} سطر في الطلب غير معرّف كصنف في النظام — أضفه كصنف أولاً ثم استلمه', nolink.length), 'err');
        drawLines();
      };
      if (q.pr) { $('#v-pr').value = q.pr; $('#v-pr').onchange(); }
    }
  }
  // سطر إضافة المواد برقم القطعة أو الاسم
  const scan = pickerField($('#v-scan'), 'items', { ph: T('ابحث برقم القطعة أو الاسم…'), onChange: it => { if (it) { addLine(it); scan.clear(); } },
    onEnter: async (code, set) => {
      const r = await GET('/api/items/lookup' + qs({ code })); if (r.item) { set(r.item); return true; }
      const ls = $('#v-scan .ac-list'); if (!ls || ls.classList.contains('hidden') || $('.ac-empty', ls)) toast(T('لا يوجد صنف بهذا الرقم: {0}', code), 'err');
      return false; } });
  if (q.item) { const it = await GET('/api/items/' + q.item).catch(() => null); if (it) addLine(it.item); }

  function addLine(it, q1) {
    if ((type === 'OUT' || type === 'EXT' || type === 'CUS') && !st.lines.some(l => l.item.id === it.id)) GET('/api/items/' + it.id + '/reservations').then(rs => {
      const others = rs.filter(r => !(type === 'OUT' && st.machine && r.machine_id === st.machine.id));
      if (others.length) toast('⚠️ ' + T('{0} محجوزة لطلب شراء لم يُورَّد بعد: {1}', it.part_no, others.map(r => qty(r.remaining) + ' — ' + r.no + (r.machine ? ' (' + r.machine + ')' : '')).join('، ')), 'err');
    }).catch(() => { });
    if (type === 'OUT' && st.oil && st.oil.items[it.id] && st.dest !== 'p' && st.oil.points.length) { st.setDest('p'); toast(T('«{0}» يُصرف لنقطة تزويد زيوت وليس على آلية — حُوّلت جهة الصرف، اختر النقطة', TD(st.oil.items[it.id]))); }
    const ex = st.lines.find(l => l.item.id === it.id);
    if (ex && type !== 'IN') { ex.qty = Number(ex.qty || 0) + 1; } else st.lines.push({ item: it, qty: q1 || (type === 'ADJ' ? '' : 1), unit_cost: type === 'IN' && !fxOn() ? (it.last_cost || it.avg_cost || '') : '' });
    drawLines();
  }
  const fxOn = () => type === 'IN' && !st.awaiting && !!st.cur;
  const fxRate = () => Number(($('#v-fx') || {}).value || 0);
  const lineCost = l => type === 'IN' ? Number(l.unit_cost || 0) * (fxOn() ? fxRate() : 1) : Number(l.item.avg_cost || 0);
  const lineTotal = l => (type === 'ADJ' ? Number(l.qty || 0) : Math.abs(Number(l.qty || 0))) * lineCost(l);
  const isShort = l => (type === 'OUT' || type === 'EXT' || type === 'CUS') && Number(l.qty) > Number(l.item.qty) + 1e-9;
  // الإطارات: عند الصرف على آلية تُكتب بيانات كل حبة (S/N إلزامي، النوع، المقاس، المواصفة، سنة الصنع)
  const tyreOn = l => type === 'OUT' && st.dest !== 'p' && isTyreItem(l.item);
  const tyreSync = l => { const n = Math.max(0, Math.round(Number(l.qty) || 0)); l.tyres = (l.tyres || []).slice(0, Math.min(n, 50)); while (l.tyres.length < Math.min(n, 50)) l.tyres.push({ serial_no: '', brand: '', size: tyreSize(l.item), spec: '', mfg_year: '' }); };
  function tyreBlock(l, i) {
    tyreSync(l);
    if (!l.tyres.length) return '';
    const f = (k, t, key, ltr) => '<input type="text" data-ty="' + i + ':' + k + ':' + key + '"' + (ltr ? ' class="ltr-in"' : '') + ' value="' + esc(t[key] || '') + '">';
    return '<div class="tyre-box"><b>' + T('بيانات الإطارات ({0})', l.tyres.length) + '</b> <span class="muted small">' + T('بعد الحفظ تظهر للمهندس في «بانتظار التركيب».') + '</span>' +
      '<table class="tbl"><thead><tr><th>#</th><th>S/N <span class="bad-ink">*</span></th><th>' + T('النوع / الماركة') + '</th><th>' + T('المقاس') + '</th><th>' + T('المواصفة') + '</th><th>' + T('سنة الصنع (أو DOT)') + '</th></tr></thead><tbody>' +
      l.tyres.map((t, k) => '<tr><td>' + (k + 1) + '</td><td>' + f(k, t, 'serial_no', 1) + '</td><td>' + f(k, t, 'brand') + '</td><td>' + f(k, t, 'size', 1) + '</td><td>' + f(k, t, 'spec', 1) + '</td><td>' + f(k, t, 'mfg_year', 1) + '</td></tr>').join('') + '</tbody></table></div>';
  }
  function bindTyres(root) {
    $$('[data-ty]', root).forEach(inp => inp.addEventListener('input', () => { const [i, k, key] = inp.dataset.ty.split(':'); const l = st.lines[+i]; if (l && l.tyres && l.tyres[+k]) l.tyres[+k][key] = key === 'brand' ? inp.value : inp.value.toUpperCase(); }));
  }
  function drawLines() {
    const cols = ['#', T('رقم القطعة'), T('الصنف'), T('المتوفر'), type === 'ADJ' ? T('الكمية (+ زيادة / − نقص)') : T('الكمية')];
    if (type === 'IN') cols.push(fxOn() ? T('سعر الوحدة ({0})', st.cur) : T('سعر الوحدة'));
    if (C && type !== 'IN') cols.push(T('تكلفة الوحدة'));
    if (C) cols.push(T('الإجمالي'));
    if (type === 'OUT') cols.push(T('استلام القطعة القديمة'));
    cols.push(T('ملاحظة / رقم تسلسلي'), '');
    const cond = l => '<select data-f="old_condition"><option value="repair">' + T('تحتاج إصلاح') + '</option><option value="good"' + (l.old_condition === 'good' ? ' selected' : '') + '>' + T('صالحة') + '</option><option value="scrap"' + (l.old_condition === 'scrap' ? ' selected' : '') + '>' + T('خردة') + '</option></select>';
    const body = st.lines.map((l, i) => '<tr data-i="' + i + '"><td>' + (i + 1) + '</td><td class="pn">' + esc(l.item.part_no) + '</td><td>' + esc(itemName(l.item)) + (l.item.brand ? ' <span class="muted small">' + esc(l.item.brand) + '</span>' : '') + '<div class="bad-ink small" data-short hidden></div></td>' +
      '<td class="num">' + qty(l.item.qty) + ' ' + esc(TD(l.item.unit || '')) + '</td>' +
      '<td><input class="qty-in" type="number" step="any" data-f="qty" value="' + esc(l.qty) + '"></td>' +
      (type === 'IN' ? '<td>' + (st.awaiting ? '<span class="muted small">' + T('بانتظار الفاتورة') + '</span>' : '<input class="qty-in" type="number" step="any" min="0" data-f="unit_cost" value="' + esc(l.unit_cost) + '">') + '</td>' : '') +
      (C && type !== 'IN' ? '<td class="num">' + money(lineCost(l)) + '</td>' : '') + (C ? '<td class="num" data-lt></td>' : '') +
      (type === 'OUT' && tyreOn(l) ? '<td class="muted small">' + T('يُفك القديم عند تأكيد التركيب') + '</td>' : '') +
      (type === 'OUT' && !tyreOn(l) ? '<td class="line-old"><label class="check"><input type="checkbox" data-f="old_part"' + (l.old_part ? ' checked' : '') + '> ' + T('نعم') + '</label><div class="old-f"' + (l.old_part ? '' : ' hidden') + '>' + cond(l) + '<input type="text" data-f="old_serial" placeholder="S/N" value="' + esc(l.old_serial || '') + '"></div></td>' : '') +
      '<td><input type="text" data-f="notes" value="' + esc(l.notes || '') + '"></td><td><button class="btn ghost sm" data-rm="' + i + '" title="' + esc(T('حذف السطر')) + '">' + icon('x', 14) + '</button></td></tr>' +
      (tyreOn(l) ? '<tr class="tyre-sub" data-ts="' + i + '"><td colspan="' + cols.length + '">' + tyreBlock(l, i) + '</td></tr>' : '')).join('');
    $('#v-lines').innerHTML = st.lines.length ? '<div class="table-wrap"><table class="tbl"><thead><tr>' + cols.map(c => '<th>' + esc(c) + '</th>').join('') + '</tr></thead><tbody>' + body + '</tbody></table></div>' : '<div class="empty-state">' + T('لم تُضف مواد بعد') + '</div>';
    $$('#v-lines tr[data-i]').forEach(tr => {
      const l = st.lines[+tr.dataset.i];
      $$('[data-f]', tr).forEach(inp => {
        const f = inp.dataset.f;
        const upd = () => { l[f] = inp.type === 'checkbox' ? inp.checked : inp.value; if (f === 'old_part') $('.old-f', tr).hidden = !inp.checked; if (f === 'qty' || f === 'unit_cost') calc();
          if (f === 'qty' && tyreOn(l)) { const sub = $('#v-lines tr[data-ts="' + tr.dataset.i + '"] td'); if (sub) { sub.innerHTML = tyreBlock(l, +tr.dataset.i); bindTyres(sub); } } };
        inp.addEventListener(inp.type === 'checkbox' || inp.tagName === 'SELECT' ? 'change' : 'input', upd);
      });
      $('[data-f="qty"]', tr).addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); const sc = $('#v-scan input'); if (sc) sc.focus(); } });
    });
    $$('#v-lines [data-rm]').forEach(b => b.onclick = () => { st.lines.splice(+b.dataset.rm, 1); drawLines(); });
    bindTyres($('#v-lines'));
    calc();
  }
  function calc() {
    let total = 0;
    $$('#v-lines tr[data-i]').forEach(tr => {
      const l = st.lines[+tr.dataset.i]; const lt = lineTotal(l); total += lt;
      const c = $('[data-lt]', tr); if (c) c.textContent = money(lt);
      const sh = $('[data-short]', tr); if (!sh) return;
      const short = isShort(l); sh.hidden = !short;
      if (short) { sh.innerHTML = l._altHTML || esc(T('الرصيد غير كافٍ')); if (!l._altLoaded) loadAlts(l); }
    });
    const fxSum = fxOn() ? st.lines.reduce((a, l) => a + Math.abs(Number(l.qty || 0)) * Number(l.unit_cost || 0), 0) : 0;
    $('#v-total').innerHTML = C && st.lines.length ? T('الإجمالي') + ': ' + money(total, true) + (fxOn() ? ' <span class="muted small">(' + esc(T('بعملة الفاتورة')) + ': <span class="ltr">' + qty(fxSum) + ' ' + esc(st.cur) + '</span>)</span>' : '') : '';
  }
  async function loadAlts(l) {
    l._altLoaded = true;
    try {
      const r = await GET('/api/items' + qs({ q: l.item.oem_ref || l.item.part_no, limit: 10 }));
      l._alts = r.rows.filter(x => x.id !== l.item.id && x.group_key && x.group_key === l.item.group_key && x.qty > 0);
      if (l._alts.length) { l._altHTML = esc(T('الرصيد غير كافٍ')) + ' — ' + T('بدائل متوفرة') + ': ' + l._alts.map(a => '<a href="#" data-sw="' + a.id + '">' + esc(a.part_no) + ' ' + esc(a.brand || '') + ' (' + qty(a.qty) + ')</a>').join('، '); calc(); }
    } catch (e) { }
  }
  $('#v-lines').addEventListener('click', e => {
    const a = e.target.closest('[data-sw]'); if (!a) return; e.preventDefault();
    const l = st.lines[+a.closest('tr[data-i]').dataset.i]; const alt = (l._alts || []).find(z => String(z.id) === a.dataset.sw);
    if (alt) { l.item = alt; l._alts = null; l._altHTML = ''; l._altLoaded = false; drawLines(); toast(T('تم استبدال الصنف بالبديل {0}', alt.part_no)); }
  });
  drawLines(); st._ready = true;
  const save = async (andPrint) => {
    $('#v-err').textContent = '';
    const body = { type, date: $('#v-date').value, time: $('#v-time').value, notes: $('#v-notes').value.trim(),
      lines: st.lines.map(l => Object.assign({ item_id: l.item.id, qty: l.qty, unit_cost: l.unit_cost, notes: l.notes || '', old_part: !!l.old_part, old_condition: l.old_condition || 'repair', old_serial: l.old_serial || '' }, tyreOn(l) ? { tyres: (tyreSync(l), l.tyres) } : {})) };
    if (!back) { delete body.date; delete body.time; }
    if (type === 'OUT' && st.dest === 'p') {
      body.lube_point_id = $('#v-pt').value; body.site = $('#v-site').value;
      const emp = st.ep.get(); if (emp) body.employee_id = emp.id; else body.receiver_name = st.ep.text();
      body.reason = $('#v-reason').value.trim();
      if (!body.lube_point_id) { $('#v-err').textContent = T('اختر نقطة التزويد'); return; }
    } else if (type === 'OUT' || type === 'RET') {
      if (!st.machine) { $('#v-err').textContent = T('اختر الآلية'); return; }
      body.machine_id = st.machine.id; body.site = $('#v-site').value;
      const emp = st.ep.get(); if (emp) body.employee_id = emp.id; else body.receiver_name = st.ep.text();
      if (type === 'OUT') { body.hour_meter = $('#v-hm').value; body.reason = $('#v-reason').value.trim(); }
    }
    if (type === 'CUS') {
      const emp = st.ep.get(); if (emp) body.employee_id = emp.id; else body.receiver_name = st.ep.text();
      if (!body.employee_id && !body.receiver_name) { $('#v-err').textContent = T('حدد الموظف المستلم للعهدة'); return; }
      body.reason = $('#v-reason').value.trim();
    }
    if (type === 'IN') {
      body.supplier_id = $('#v-sup').value; body.invoice_no = $('#v-inv').value.trim(); body.invoice_date = $('#v-invd').value; body.pr_id = $('#v-pr').value;
      if (st.awaiting) { body.awaiting_invoice = 1; body.lines.forEach(l => { l.unit_cost = ''; }); }
      else if (!body.invoice_no) { $('#v-err').textContent = T('أدخل رقم الفاتورة، أو اختر «الفاتورة لم تصل بعد»'); return; }
      if (fxOn()) {
        body.currency = st.cur; body.fx_rate = $('#v-fx').value; body.fx_date = $('#v-fxd').value;
        if (!(Number(body.fx_rate) > 0)) { $('#v-err').textContent = T('أدخل سعر الصرف (كم ديناراً تساوي وحدة واحدة من العملة)'); return; }
      }
      if ($('#v-dir') && $('#v-dir').checked) {
        if (!st.dirMachine) { $('#v-err').textContent = T('اختر الآلية للصرف المباشر'); return; }
        const emp = st.dr.get(); body.issue_machine_id = st.dirMachine.id; if (emp) body.issue_employee_id = emp.id; else body.issue_receiver = st.dr.text();
        if (!body.issue_employee_id && !body.issue_receiver) { $('#v-err').textContent = T('حدد المستلم للصرف المباشر'); return; }
      }
    }
    if (type === 'ADJ') body.reason = $('#v-reason').value.trim();
    if (type === 'EXT') Object.assign(body, { party_kind: $('#v-pk').value, party_name: $('#v-pn').value.trim(), party_ref: $('#v-pref').value.trim(), ext_machine: $('#v-pm').value.trim(), receiver_name: $('#v-rcv').value.trim(), recoverable: 0 });
    const b1 = $('#v-save'), b2 = $('#v-save-print'); b1.disabled = b2.disabled = true;
    try { const r = await POST('/api/vouchers', body); toast(r.out_no ? T('تم حفظ السند {0} وصرفه مباشرة بالسند {1}', r.no, r.out_no) : T('تم حفظ السند {0}', r.no)); if (typeof uxSaved === 'function') uxSaved(r, body);
      if (r.invoice_id && can('invoices_manage')) { go('#/vouchers/' + r.id); setTimeout(() => { if (location.hash === '#/vouchers/' + r.id) invoiceImageModal(r.invoice_id); }, 900); return; } go('#/vouchers/' + r.id + (andPrint ? '?print=1' : (body.type === 'OUT' ? '?get=1' : ''))); }
    catch (e) {
      if (e.code === 'reserved' && await confirmBox(e.message, { danger: true })) { try { body.override_reserved = 1; const r = await POST('/api/vouchers', body); toast(T('تم حفظ السند {0}', r.no)); go('#/vouchers/' + r.id + (andPrint ? '?print=1' : '')); return; } catch (e2) { e = e2; } }
      $('#v-err').textContent = e.message; b1.disabled = b2.disabled = false;
    }
  };
  $('#v-save').onclick = () => save(false); $('#v-save-print').onclick = () => save(true);
});

/* ================================================ قائمة السندات */
route('/vouchers', async (q) => {
  let offset = 0, rows = [], total = 0;
  const types = ['OUT', 'IN', 'RET', 'CUS', 'CUR', 'ADJ', 'OPEN'].concat(can('external_view', 'external_issue') ? ['EXT'] : []);
  main().innerHTML = pageHead(T('السندات'), T('كل حركات المستودع'), (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="vl-x"') : '')) +
    '<div class="filters card" style="padding:10px 14px"><div class="fld"><label>' + T('النوع') + '</label><select id="vl-t"><option value="">' + T('الكل') + '</option>' + types.map(t => '<option value="' + t + '"' + (q.type === t ? ' selected' : '') + '>' + vtl(t) + '</option>').join('') + '</select></div>' +
    '<div class="fld"><label>' + T('من تاريخ') + '</label><input type="date" id="vl-f"></div><div class="fld"><label>' + T('إلى تاريخ') + '</label><input type="date" id="vl-to"></div>' +
    '<div class="fld"><label>' + T('الحالة') + '</label><select id="vl-s"><option value="">' + T('الكل') + '</option><option value="posted">' + T('مرحّل') + '</option><option value="cancelled">' + T('ملغى') + '</option></select></div>' +
    '<div class="fld grow"><label>' + T('بحث') + '</label><input type="search" id="vl-q" placeholder="' + T('رقم السند، الآلية، المستلم، رقم القطعة…') + '"></div></div>' +
    '<div class="card"><div class="hd"><h3 id="vl-c"></h3></div><div class="bd flush" id="vl-tbl"></div><div class="more" id="vl-more"></div></div>';
  const cols = [{ key: 'no', label: T('رقم السند'), cls: 'pn' }, { label: T('النوع'), html: r => vtb(r.type), xget: r => vtl(r.type) }, { key: 'date', label: T('التاريخ') }, { key: 'time', label: T('الوقت') },
    { label: T('الآلية / المورد / الجهة'), get: r => r.machine_code ? r.machine_code + (r.machine_plate ? ' (' + r.machine_plate + ')' : '') : r.lube_point ? '🛢 ' + TD(r.lube_point) : (r.supplier || r.party_name || '') }, { key: 'receiver_name', label: T('المستلم') },
    { key: 'lines_count', label: T('الأصناف'), type: 'num' }, { key: 'total', label: T('القيمة'), type: 'money' }, { key: 'created_by_name', label: T('بواسطة') }, { label: T('الحالة'), html: r => sb('v', r.status), xget: r => stl('v', r.status) }];
  const params = () => ({ type: $('#vl-t').value, from: $('#vl-f').value, to: $('#vl-to').value, status: $('#vl-s').value, q: $('#vl-q').value.trim() });
  const load = async more => {
    if (!more) { offset = 0; rows = []; }
    const r = await GET('/api/vouchers' + qs(Object.assign(params(), { limit: 200, offset }))); rows = rows.concat(r.rows); total = r.count; offset += r.rows.length;
    $('#vl-c').textContent = T('{0} سند', numf(total));
    renderTable($('#vl-tbl'), cols, rows, { onRow: x => go('#/vouchers/' + x.id), rowClass: x => x.status === 'cancelled' ? 'cancelled' : '' });
    $('#vl-more').innerHTML = rows.length < total ? btn(T('عرض المزيد'), '', 'id="vl-mb"') : ''; if ($('#vl-mb')) $('#vl-mb').onclick = () => load(true);
  };
  ['#vl-t', '#vl-f', '#vl-to', '#vl-s'].forEach(s => $(s).onchange = () => load()); $('#vl-q').oninput = debounce(() => load(), 300);
  if ($('#vl-x')) $('#vl-x').onclick = async () => { const r = await GET('/api/vouchers' + qs(Object.assign(params(), { limit: 2000 }))); exportRows(T('السندات'), periodLabel($('#vl-f').value, $('#vl-to').value), cols, r.rows); };
  await load();
}, ['vouchers_view']);

/* ================================================ تفاصيل سند + طباعة */
function voucherInfo(v) {
  return [[T('التاريخ'), v.date], [T('الوقت'), v.time],
    v.machine_code && [T('الآلية / مركز الكلفة'), v.machine_code + ' — ' + TD(v.machine_type) + ' ' + (v.machine_model || '')], v.machine_plate && [T('رقم اللوحة'), v.machine_plate],
    v.site && [T('الخام / موقع العمل'), TD(v.site)],
    v.custody_no && [T('من سند العهدة'), v.custody_no],
    v.lube_point && [T('نقطة التزويد'), v.lube_point],
    v.receiver_name && [v.type === 'RET' || v.type === 'CUR' ? T('أرجعها') : v.type === 'CUS' ? T('صاحب العهدة') : T('المستلم'), v.receiver_name + (v.receiver_title ? ' (' + v.receiver_title + ')' : '')],
    v.hour_meter && [T('قراءة العداد'), numf(v.hour_meter) + ' ' + meterLbl(v.meter_unit)], v.reason && [T('السبب'), v.reason],
    v.supplier && [T('المورد'), v.supplier], v.invoice_no && [T('رقم الفاتورة'), v.invoice_no], v.pr_no && [T('طلب الشراء'), v.pr_no],
    v.party_name && [T('الجهة الخارجية'), T(PARTY[v.party_kind] || '') + ': ' + v.party_name], v.party_ref && [T('رقم الاتفاقية / المرجع'), v.party_ref], v.ext_machine && [T('آلية الجهة'), v.ext_machine],
    [v.type === 'IN' ? T('استلمه') : T('صرفه / أدخله'), v.created_by_name], [T('وقت التسجيل الفعلي'), v.created_at], v.notes && [T('ملاحظات'), trErr(v.notes)]].filter(Boolean);
}
function voucherCols(v) {
  const x = v && v.type === 'CUS' ? [{ key: 'returned_qty', label: T('أُرجع سليماً'), type: 'qty' }, { key: 'closed_qty', label: T('تالف / مفقود'), type: 'qty' }, { key: 'outstanding', label: T('المتبقي بالعهدة'), type: 'qty' }] : v && v.type === 'CUR' ? [{ label: T('الحالة'), get: r => T(CUS_COND[r.cond] || '') }] : [];
  return [{ label: '#', get: r => r._i }, { key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { label: T('الصنف'), get: r => itemName(r) }, { label: T('الوحدة'), get: r => TD(r.unit) },
    { key: 'qty', label: T('الكمية'), type: 'qty' }, { key: 'unit_cost', label: T('سعر الوحدة'), type: 'money' }, { key: 'total', label: T('الإجمالي'), type: 'money' }].concat(
    v && (v.lines || []).some(l => (l.draws || []).length && l.draws.some(d => d.unit_cost != null)) ? [{ label: T('مصدر السعر (الوارد أولاً)'), cost: true, html: drawsHTML, phtml: drawsHTML }] : [], x, [{ key: 'notes', label: T('ملاحظة') }]);
}
/* تفصيل تكلفة سطر الصرف: كم أُخذ من كل فاتورة/سند وبأي سعر إفرادي */
function drawsHTML(l) {
  return (l.draws || []).map(d => '<div class="small" style="white-space:nowrap">' + qty(d.qty) + ' × ' + money(d.unit_cost) + ' — ' +
    (d.invoice_no ? T('فاتورة {0}', esc(d.invoice_no)) : d.vtype === 'OPEN' ? T('رصيد افتتاحي') : esc(d.voucher_no || '')) + (d.date ? ' <span class="muted">' + esc(d.date) + '</span>' : '') + '</div>').join('');
}
function custodyPledge(v) {
  return v.type === 'CUS' ? '<div class="pledge"><p>' + esc(T('أقرّ أنا الموقّع أدناه {0} باستلام المواد المذكورة أعلاه كعهدة شخصية سليمة، وأتعهد بالمحافظة عليها وإعادتها عند الطلب أو عند انتهاء عملي، وتعويض التالف أو المفقود منها حسب أنظمة الشركة.', v.receiver_name || '')) + '</p><div class="pl-s"><span>' + T('اسم المستلم:') + ' <b>' + esc(v.receiver_name || '') + '</b></span><span>' + T('التوقيع:') + ' ..................</span><span>' + T('التاريخ:') + ' ' + esc(v.date) + '</span></div></div>' : '';
}
function printVoucher(v, withCosts) {
  const lines = v.lines.map((l, i) => Object.assign({ _i: i + 1 }, l));
  let cols = voucherCols(v); if (!withCosts) cols = cols.filter(c => c.type !== 'money' && !c.cost);
  const sg = { OUT: ['أمين المستودع', 'المستلم', 'المشرف / المعتمد'], IN: ['أمين المستودع', 'المورد / المندوب', 'المدقق'], RET: ['أمين المستودع', 'المُرجِع', 'المشرف'], EXT: ['أمين المستودع', 'المستلم عن الجهة', 'المدير'], ADJ: ['أمين المستودع', 'المدقق', 'المدير'], OPEN: ['أمين المستودع', 'المدقق', 'المدير'] }[v.type] || [];
  printDoc(T(V_TITLE[v.type]), v.no + (v.status === 'cancelled' ? ' — ' + T('ملغى') : ''), pInfo(voucherInfo(v)) + pTable(cols, lines, withCosts ? { total: v.total } : null) + custodyPledge(v) + signersHTML(v.created_by_name));
  POST('/api/vouchers/' + v.id + '/archive', { html: $('#print-area').innerHTML }).then(r => { if (r.path) toast(T('حُفظت نسخة في أرشيف المستودع: {0}', r.path)); }).catch(() => { });
}
route('/vouchers/:id', async (q, id) => {
  const v = await GET('/api/vouchers/' + id); const C = COSTS();
  const acts = btn(T('طباعة'), 'print', 'id="vd-p"', 'primary') + (C ? btn(T('طباعة بدون أسعار'), 'print', 'id="vd-p2"') : '') +
    (v.type === 'CUS' && v.status === 'posted' && v.outstanding > 0 && can('return_create') ? btn(T('إرجاع العهدة'), 'ret', 'id="vd-cr"', 'primary') : '') +
    (v.type === 'IN' && v.status === 'posted' && v.awaiting_invoice && can('receipt_create', 'invoices_manage') ? btn(T('إدخال الفاتورة'), 'inv', 'id="vd-inv"', 'primary') : '') +
    (v.status === 'posted' && !v.stocktake_id && can('vouchers_cancel') ? btn(T('إلغاء السند'), 'x', 'id="vd-c"', 'danger') : '');
  let h = pageHead(T(V_TITLE[v.type]) + ' ' + v.no, sb('v', v.status) + (v.type === 'IN' && v.status === 'posted' && v.awaiting_invoice ? ' ' + badge(T('بانتظار الفاتورة'), 'warn') : '') + (v.status === 'cancelled' ? ' ' + T('ألغاه {0} في {1} — السبب: {2}', esc(v.cancelled_by_name || ''), esc(v.cancelled_at || ''), esc(v.cancel_reason || '')) : ''), acts);
  h += card('', infoGrid(voucherInfo(v)));
  h += '<div id="vd-get"></div>';
  h += card(T('المواد'), '<div id="vd-l"></div>', '', true);
  if (v.type === 'CUS') h += card(T('سندات إرجاع هذه العهدة'), v.returns && v.returns.length ? '<div class="chips">' + v.returns.map(r => '<a class="chip" href="#/vouchers/' + r.id + '">' + esc(r.no) + ' — ' + esc(r.date) + (r.status === 'cancelled' ? ' (' + T('ملغى') + ')' : '') + '</a>').join('') + '</div>' : '<div class="muted">' + (v.outstanding > 0 ? T('لم يُرجَع شيء بعد — المتبقي بالعهدة: {0}', qty(v.outstanding)) : T('لا يوجد')) + '</div>');
  h += card(T('المرفقات'), '<div id="vd-att"></div>');
  main().innerHTML = h;
  if ($('#vd-cr')) $('#vd-cr').onclick = () => custodyReturn(v);
  if ($('#vd-inv')) $('#vd-inv').onclick = () => receiptInvoiceModal(v);
  const lines = v.lines.map((l, i) => Object.assign({ _i: i + 1 }, l));
  renderTable($('#vd-l'), voucherCols(v), lines, { footer: C ? { total: v.total, _label: T('الإجمالي') } : null, onRow: r => can('items_view') && go('#/items/' + r.item_id) });
  if (typeof getFromVoucher === 'function') getFromVoucher(v, q.get === '1').catch(() => { });
  attachmentsBox($('#vd-att'), 'voucher', v.id, can('issue_create', 'receipt_create', 'return_create', 'vouchers_cancel'));
  $('#vd-p').onclick = () => printVoucher(v, C); if ($('#vd-p2')) $('#vd-p2').onclick = () => printVoucher(v, false);
  if ($('#vd-c')) $('#vd-c').onclick = async () => { const r = await confirmBox(T('إلغاء السند يعكس أثره على الأرصدة والتكاليف. السند يبقى في السجل بحالة "ملغى".'), { input: T('سبب الإلغاء'), danger: true, ok: T('إلغاء السند') }); if (!r) return; try { await POST('/api/vouchers/' + v.id + '/cancel', { reason: r }); toast(T('تم إلغاء السند')); navigate(); } catch (e) { toastErr(e); } };
  if (q.print) setTimeout(() => printVoucher(v, C), 300);
});

/* فاتورة استلام وصلت متأخرة: الأسعار تُدخل الآن، وتُصحّح تكلفة ما صُرف من هذه المواد تلقائياً */
async function receiptInvoiceModal(v) {
  const sups = await GET('/api/suppliers');
  const body = '<div class="form-grid">' +
    '<div class="fld"><label>' + T('المورد') + ' <span class="req">*</span></label><select name="supplier_id"><option value="">—</option>' + sups.map(x => '<option value="' + x.id + '"' + (x.id === v.supplier_id ? ' selected' : '') + '>' + esc(x.name) + '</option>').join('') + '</select></div>' +
    '<div class="fld"><label>' + T('رقم الفاتورة') + ' <span class="req">*</span></label><input name="invoice_no" class="ltr"></div>' +
    '<div class="fld"><label>' + T('تاريخ الفاتورة') + '</label><input type="date" name="invoice_date" value="' + todayStr() + '"></div>' +
    '<div class="fld"><label>' + T('عملة الفاتورة') + '</label><input name="currency" class="ltr-in" list="dl-cur2" value="JOD" maxlength="3" autocomplete="off">' + curList('dl-cur2') + '</div>' +
    '<div class="fld"><label>' + T('سعر الصرف (دينار لكل وحدة)') + '</label><input type="number" name="fx_rate" step="any" min="0"><div class="hint">' + T('فقط إذا كانت العملة غير الدينار') + '</div></div>' +
    '<div class="fld"><label>' + T('تاريخ سعر الصرف') + '</label><input type="date" name="fx_date"></div></div>' +
    '<div class="tbl-wrap" style="margin-top:12px"><table class="tbl"><thead><tr><th>' + T('رقم القطعة') + '</th><th>' + T('الصنف') + '</th><th>' + T('الكمية') + '</th><th>' + T('سعر الوحدة (بعملة الفاتورة)') + ' <span class="req">*</span></th></tr></thead><tbody>' +
    v.lines.map(l => '<tr><td class="pn ltr">' + esc(l.part_no) + '</td><td>' + esc(itemName(l)) + '</td><td class="num">' + qty(l.qty) + '</td><td><input class="qty-in" type="number" step="any" min="0" data-line="' + l.id + '"></td></tr>').join('') +
    '</tbody></table></div><p class="hint">' + T('ما صُرف من هذه المواد قبل وصول الفاتورة تُصحَّح تكلفته تلقائياً على الآليات.') + '</p><div class="err" id="ri-err"></div>';
  modal({ title: T('إدخال فاتورة سند الإدخال {0}', v.no), body, size: 'lg', actions: [{ label: T('حفظ الفاتورة'), cls: 'primary', onClick: async (close, ov) => {
    const d = { supplier_id: $('[name=supplier_id]', ov).value, invoice_no: $('[name=invoice_no]', ov).value.trim(), invoice_date: $('[name=invoice_date]', ov).value,
      currency: $('[name=currency]', ov).value, fx_rate: $('[name=fx_rate]', ov).value, fx_date: $('[name=fx_date]', ov).value,
      lines: $$('[data-line]', ov).map(i => ({ line_id: +i.dataset.line, unit_cost: i.value })) };
    try { const r = await POST('/api/vouchers/' + v.id + '/invoice', d); close(); toast(r.recosted_vouchers ? T('حُفظت الفاتورة، وصُحّحت تكلفة {0} سند إخراج', r.recosted_vouchers) : T('حُفظت الفاتورة'));
      const h0 = location.hash; navigate(); if (r.invoice_id && can('invoices_manage')) setTimeout(() => { if (location.hash === h0) invoiceImageModal(r.invoice_id); }, 900); }
    catch (e) { $('#ri-err', ov).textContent = trErr(e.message); }
  } }, { label: T('إلغاء') }] });
}
async function repairInvoiceModal(ev, done) {
  const r = await formModal({ title: T('فاتورة الإصلاح {0}', ev.ref_no || ''), fields: [
    { key: 'invoice_no', label: T('رقم الفاتورة'), required: true, ltr: true }, { key: 'date', label: T('تاريخ الفاتورة'), type: 'date', def: todayStr() },
    { key: 'cost', label: T('قيمة الفاتورة (قبل الضريبة)'), type: 'number', required: true }],
    onSubmit: d => POST('/api/repairs/' + ev.id + '/invoice', d) });
  if (r) { toast(T('حُفظت فاتورة الإصلاح')); if (done) done(); else navigate(); }
}

function custodyReturn(v) {
  const open = v.lines.filter(l => l.outstanding > 0);
  const rows = open.map(l => '<tr data-id="' + l.id + '"><td class="pn">' + esc(l.part_no) + '</td><td>' + esc(itemName(l)) + '</td><td class="num">' + qty(l.outstanding) + '</td>' +
    ['good', 'damaged', 'lost'].map(c => '<td><input class="qty-in" type="number" min="0" step="any" data-c="' + c + '" value="' + (c === 'good' ? l.outstanding : '') + '"></td>').join('') + '</tr>').join('');
  modal({ title: T('إرجاع العهدة {0} — {1}', v.no, v.receiver_name || ''), size: 'lg',
    body: '<div class="tbl-hint">' + T('السليم يعود إلى رصيد المستودع. التالف والمفقود يُغلقان من العهدة دون أن يعودا للرصيد، ويُسجّلان في سند الإرجاع.') + '</div>' +
      '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>' + T('رقم القطعة') + '</th><th>' + T('الصنف') + '</th><th>' + T('المتبقي') + '</th><th>' + T('سليمة') + '</th><th>' + T('تالفة') + '</th><th>' + T('مفقودة') + '</th></tr></thead><tbody>' + rows + '</tbody></table></div>' +
      '<div class="fld" style="margin-top:10px"><label>' + T('ملاحظات') + '</label><input type="text" id="cr-n"></div><div class="err" id="cr-e"></div>',
    actions: [{ label: T('حفظ سند الإرجاع'), cls: 'primary', onClick: async (close, box) => {
      const lines = [];
      $$('tr[data-id]', box).forEach(tr => { const l = open.find(x => String(x.id) === tr.dataset.id); $$('input[data-c]', tr).forEach(inp => { const q = Number(inp.value || 0); if (q > 0) lines.push({ item_id: l.item_id, qty: q, src_line_id: l.id, cond: inp.dataset.c }); }); });
      if (!lines.length) { $('#cr-e', box).textContent = T('أدخل كمية واحدة على الأقل'); return; }
      try { const r = await POST('/api/vouchers', { type: 'CUR', custody_id: v.id, lines, notes: $('#cr-n', box).value.trim() }); close(); toast(T('تم حفظ السند {0}', r.no)); go('#/vouchers/' + r.id); } catch (e) { $('#cr-e', box).textContent = trErr(e.message); }
    } }] });
}

/* ================================================ طلبات الشراء */
const PR_MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر'];
route('/prs', async (q) => {
  const chips = [['open', 'المفتوحة'], ['pending', 'بانتظار الاعتماد'], ['approved', 'معتمد'], ['ordered', 'تم الطلب من المورد'], ['partial', 'مستلم جزئياً'], ['received', 'مستلم بالكامل'], ['rejected', 'مرفوض'], ['', 'الكل']];
  let status = q.status != null ? q.status : (q.ym ? '' : 'open'), ym = q.ym || '';
  const all = await GET('/api/prs' + qs({ status: '', limit: 2000 }));
  const years = {}; all.forEach(p => { const y = p.date.slice(0, 4), m = p.date.slice(5, 7); years[y] = years[y] || {}; years[y][m] = (years[y][m] || 0) + 1; });
  const tree = Object.keys(years).sort().reverse().map(y => '<div class="pa-year' + (ym.slice(0, 4) === y ? ' open' : '') + '"><button class="pa-y" data-ym="' + y + '">' + icon('box', 15) + '<b>' + y + '</b><span class="badge">' + Object.values(years[y]).reduce((a, b) => a + b, 0) + '</span></button><div class="pa-ms">' +
    Object.keys(years[y]).sort().reverse().map(m => '<button class="pa-m' + (ym === y + '-' + m ? ' on' : '') + '" data-ym="' + y + '-' + m + '">' + m + ' — ' + T(PR_MONTHS[+m - 1]) + ' <span class="badge">' + years[y][m] + '</span></button>').join('') + '</div></div>').join('');
  main().innerHTML = pageHead(T('طلبات الشراء'), T('الترقيم حسب «ترقيم المستندات» في الإعدادات'), (can('pr_create') ? btn(T('طلب شراء جديد'), 'plus', 'data-go="#/prs/new"', 'primary') + btn(T('طلب للأصناف الناقصة'), 'cart', 'data-go="#/prs/new?low=1"') : '')) +
    '<div class="pr-layout"><aside class="card pr-arch"><div class="hd"><h3>' + T('الأرشيف') + '</h3></div><div class="bd"><button class="pa-m' + (ym ? '' : ' on') + '" data-ym="">' + T('كل الطلبات') + ' <span class="badge">' + all.length + '</span></button>' + (tree || '<div class="muted small">' + T('لا توجد طلبات بعد') + '</div>') + '</div></aside><div>' +
    '<div class="chips" id="pr-ch" style="margin-bottom:10px">' + chips.map(c => '<button class="chip' + (c[0] === status ? ' on' : '') + '" data-s="' + c[0] + '">' + T(c[1]) + '</button>').join('') + '</div>' +
    '<div class="filters"><div class="fld grow"><input type="search" id="pr-q" placeholder="' + T('رقم الطلب أو الصنف أو الآلية أو مقدم الطلب') + '"></div></div><div class="card"><div class="bd flush" id="pr-tbl"></div></div></div></div>';
  const cols = [{ key: 'no', label: T('رقم الطلب'), cls: 'pn' }, { label: T('الآلية / الجهة'), cls: 'pn', get: r => r.machine_code || r.site || r.dept || T('مخزون عام') }, { label: T('اسم الطلب'), html: r => '<b>' + esc(r.title || '') + '</b>', xget: r => r.title },
    { key: 'date', label: T('التاريخ') }, { key: 'serial_no', label: T('رقم الشصي'), cls: 'pn' }, { key: 'purpose', label: T('الغرض') },
    { label: T('الأولوية'), html: r => sb('prio', r.priority), xget: r => stl('prio', r.priority) }, { label: T('الحالة'), html: r => sb('pr', r.status), xget: r => stl('pr', r.status) }, { key: 'lines_count', label: T('الأصناف'), type: 'num' },
    { label: T('متوفرة لم تُطلب'), get: r => r.stock_lines || '', type: 'num' }, { key: 'est_total', label: T('القيمة التقديرية'), type: 'money' }, { key: 'supplier', label: T('المورد') }];
  const load = async () => { const r = await GET('/api/prs' + qs({ status, ym, q: $('#pr-q').value.trim() })); renderTable($('#pr-tbl'), cols, r, { onRow: x => go('#/prs/' + x.id), empty: T('لا توجد طلبات') }); };
  $$('#pr-ch .chip').forEach(c => c.onclick = () => { status = c.dataset.s; $$('#pr-ch .chip').forEach(x => x.classList.toggle('on', x === c)); load(); });
  $$('.pr-arch [data-ym]').forEach(b => b.onclick = () => { ym = b.dataset.ym; $$('.pr-arch .on').forEach(x => x.classList.remove('on')); if (b.classList.contains('pa-y')) b.parentElement.classList.toggle('open'); else b.classList.add('on'); if (status === 'open' && ym) { status = ''; $$('#pr-ch .chip').forEach(x => x.classList.toggle('on', x.dataset.s === '')); } load(); });
  $('#pr-q').oninput = debounce(load, 300); await load();
}, ['pr_view', 'pr_create', 'pr_approve']);

/* نموذج طلب الشراء — نفس ترتيب نموذج الشركة (PURCHASE REQUISITION) مع تشييك تلقائي لكل مادة */
async function prForm(q, pr) {
  const sups = await GET('/api/suppliers' + qs({ kind: 'supplier' })).catch(() => []), D = App.settings.pr_defaults || {};
  const sites = (App.meta.work_sites || App.settings.work_sites || []);
  const st = { lines: [], machine: null };
  const L = l => Object.assign({ item_id: null, part_no: '', sap_no: '', alt_no: '', description: '', unit: 'حبة', qty: 1, cost_code: '', source: 'order', est_price: '', notes: '', chk: null, force: false }, l);
  if (pr) st.lines = pr.lines.map(l => L({ item_id: l.item_id, part_no: l.part_no, sap_no: l.sap_no, alt_no: l.alt_no, description: l.description, unit: l.unit, qty: l.qty, cost_code: l.cost_code, source: l.source, est_price: l.est_price, notes: l.notes, force: l.source === 'order' }));
  else if (q.item) { const d = await GET('/api/items/' + q.item); st.lines.push(L({ item_id: d.item.id, part_no: d.item.part_no, sap_no: d.item.sap_no, description: d.item.name, unit: d.item.unit, qty: Math.max(d.item.max_qty - d.item.qty, d.item.min_qty, 1), est_price: d.item.last_cost || d.item.avg_cost })); }
  else if (q.oils) { const f = await GET('/api/oils/forecast' + qs({ days: q.oils })).catch(() => ({ shortages: [] })); for (const x of f.shortages) { if (!x.item_id) continue; const it = await GET('/api/items/' + x.item_id).catch(() => null); if (it) st.lines.push(L({ item_id: it.item.id, part_no: it.item.part_no, description: it.item.name, unit: it.item.unit, qty: x.short_barrels, force: true })); } }
  else if (q.pm) { const f = await GET('/api/pm/forecast' + qs({ days: q.pm })).catch(() => ({ items: [] })); f.items.forEach(x => { if (x.short > 0) st.lines.push(L({ item_id: x.item_id, part_no: x.part_no, description: x.name, unit: x.unit, qty: x.short, force: true })); }); }
  else if (q.low) { const r = await GET('/api/reports/low-stock').catch(() => ({ rows: [] })); r.rows.forEach(x => { if (x.suggested > 0) st.lines.push(L({ item_id: x.id, part_no: x.part_no, description: x.name, unit: x.unit, qty: x.suggested, est_price: x.last_cost || x.avg_cost, force: true })); }); }
  const v = (k, d) => esc(pr ? (pr[k] == null ? '' : pr[k]) : (d || ''));
  main().innerHTML = pageHead(pr ? T('تعديل طلب الشراء') + ' ' + pr.no : T('طلب شراء جديد'), T('بنفس ترتيب نموذج PURCHASE REQUISITION. المواد المتوفرة بالمستودع تُحجز للآلية ولا تُرسل للمورد.'), '') +
    '<div class="card prf"><div class="prf-head"><div class="prf-col">' +
      '<label>RECOMMENDED SUPPLIER</label><select id="p-sup"><option value="">—</option>' + sups.map(x => '<option value="' + x.id + '" data-addr="' + esc(x.address || '') + '"' + (pr && pr.supplier_id === x.id ? ' selected' : '') + '>' + esc(x.name) + '</option>').join('') + '</select>' +
      '<label>SUPPLIER ADDRESS</label><input type="text" id="p-addr" value="' + v('supplier_address') + '">' +
      '<label>CONFIRM TO</label><input type="text" id="p-conf" value="' + v('confirm_to', D.confirm_to) + '"></div>' +
    '<div class="prf-col"><label>Site</label><input type="text" id="p-site" list="p-sites" value="' + v('site', D.site) + '"><datalist id="p-sites">' + sites.map(x => '<option value="' + esc(x) + '">').join('') + '<option value="' + esc(D.site || 'AL-HASA') + '"></datalist>' +
      '<label>Machine</label><div id="p-m"></div><label>Serial No. (' + T('رقم الشصي') + ')</label><input type="text" id="p-ser" class="ltr-in" value="' + v('serial_no') + '"><label>Hours</label><input id="p-hm" type="number" value="' + v('hour_meter') + '"></div>' +
    '<div class="prf-col"><label>NO</label><div>' + (pr ? '<div class="prf-no">' + esc(pr.no) + '</div>' : '<div class="prf-no">PR' + todayStr().slice(2, 4) + todayStr().slice(5, 7) + '··</div><div class="mini">' + T('يُعطى الرقم تلقائياً عند الحفظ') + '</div>') + '</div>' +
      '<label>DEPT SUPT</label><input type="text" id="p-dept" value="' + v('dept', D.dept) + '"><label>DATE</label><input type="date" id="p-date" value="' + esc(pr ? pr.date : todayStr()) + '">' +
      '<label>Maintenance Manager</label><input type="text" id="p-mm" value="' + v('maint_manager', D.maint_manager) + '"></div></div>' +
    '<div class="prf-lines-h"><div id="p-scan" style="flex:1"></div>' + btn(T('مادة غير معرّفة بالنظام'), 'plus', 'id="p-free"', 'sm') + '</div><div id="p-lines"></div>' +
    '<div class="prf-foot"><label>' + T('اسم الطلب') + ' <span class="req">*</span></label><input type="text" id="p-title" maxlength="60" class="ltr-in" value="' + v('title') + '" placeholder="' + T('وصف قصير يُحفظ به الطلب، مثل: Sensor') + '">' +
    '<label>PURPOSE</label><input type="text" id="p-purpose" value="' + v('purpose') + '" placeholder="' + T('مثال: D9R-09 طلبية مخدات بلدوزر SUSPENSION GP-BOGIE') + '">' +
      '<label>COMMENT</label><div style="display:flex;gap:8px"><input type="text" id="p-comment" value="' + v('comment') + '" placeholder="URGENT"><select id="p-pr" style="max-width:170px">' + ['normal', 'urgent', 'emergency'].map(x => '<option value="' + x + '"' + ((pr ? pr.priority : '') === x ? ' selected' : '') + '>' + stl('prio', x) + '</option>').join('') + '</select></div>' +
      '<label>' + T('مقدم الطلب') + '</label><input type="text" id="p-by" value="' + esc(pr ? pr.requested_by : App.user.full_name) + '"></div></div>' +
    '<div class="card" id="p-stockbox"></div>' +
    '<div class="card"><div class="bd"><button class="btn primary" id="p-save">' + icon('check', 16) + T('حفظ الطلب') + '</button> <span class="form-err" id="p-err"></span></div></div>';
  const mp = pickerField($('#p-m'), 'machines', { ph: T('رقم الآلية…'), show: m => '<b>' + esc(m.code) + '</b> ' + esc(TD(m.type)), onChange: m => { st.machine = m; if (m) { if (m.serial_no) $('#p-ser').value = m.serial_no; if (m.hour_meter) $('#p-hm').value = m.hour_meter; if (m.site && !$('#p-site').value) $('#p-site').value = m.site; st.lines.forEach(l => { if (!l.cost_code) l.cost_code = m.code; }); draw(); } } });
  if (pr && pr.machine_id) { const m = { id: pr.machine_id, code: pr.machine_code, type: pr.machine_type }; mp.set(m); st.machine = m; }
  if (q.machine) { const m = (await GET('/api/machines' + qs({ limit: 2000 }))).find(x => String(x.id) === String(q.machine)); if (m) { mp.set(m); st.machine = m; if (m.serial_no) $('#p-ser').value = m.serial_no; if (m.hour_meter) $('#p-hm').value = m.hour_meter; } }
  $('#p-sup').onchange = () => { const o = $('#p-sup').selectedOptions[0]; if (o && o.dataset.addr && !$('#p-addr').value) $('#p-addr').value = o.dataset.addr; };
  const check = async l => { if (!l.item_id) { l.chk = null; return; } try { l.chk = await GET('/api/prs/check' + qs({ item_id: l.item_id, qty: l.qty, pr: pr ? pr.id : '', date: $('#p-date').value })); if (!l.sap_no) l.sap_no = l.chk.sap_no || ''; if (!l.alt_no) l.alt_no = l.chk.alt_no || ''; } catch (e) { l.chk = null; } };
  const pscan = pickerField($('#p-scan'), 'items', { ph: T('اكتب CAT Part No أو اسم المادة — يُشيّك بالنظام تلقائياً…'), onChange: async it => { if (!it) return; const l = L({ item_id: it.id, part_no: it.part_no, description: it.name, unit: it.unit, qty: 1, cost_code: st.machine ? st.machine.code : '', est_price: it.last_cost || it.avg_cost }); st.lines.push(l); pscan.clear(); await check(l); draw(); } });
  $('#p-free').onclick = () => { st.lines.push(L({ cost_code: st.machine ? st.machine.code : '' })); draw(); };
  // القرار لكل سطر: يُحجز من المستودع، أو يُطلب، أو يُقسم (المتاح يُحجز والباقي يُطلب)
  const plan = l => { const c = l.chk; if (!c || l.force) return { stock: 0, order: Number(l.qty || 0) }; const qn = Number(l.qty || 0), av = Math.max(0, c.available); return { stock: Math.min(qn, av), order: Math.max(0, qn - av) }; };
  const draw = () => {
    const C = COSTS(), y = Number(($('#p-date').value || todayStr()).slice(0, 4));
    const rows = st.lines.map((l, i) => {
      const c = l.chk, pl = plan(l);
      const status = !l.item_id ? '<span class="badge">' + T('غير معرّفة بالنظام') + '</span>' : !c ? '' :
        l.force ? '<span class="badge info">' + T('تُطلب من المورد (اخترت ذلك)') + '</span>' :
        pl.stock && !pl.order ? '<span class="badge ok">' + T('متوفرة: تُحجز {0} ولا تُطلب', qty(pl.stock)) + '</span>' :
        pl.stock ? '<span class="badge warn">' + T('تُحجز {0} ويُطلب {1}', qty(pl.stock), qty(pl.order)) + '</span>' : '<span class="badge bad">' + T('غير متوفرة: تُطلب') + '</span>';
      const extra = c ? [c.reserved ? T('محجوز لطلبات أخرى: {0}', qty(c.reserved)) : '', c.on_order ? T('مطلوب في طلبات مفتوحة: {0} ({1})', qty(c.on_order), c.open_prs.map(x => x.no).join('، ')) : '', c.alternatives.length ? T('بدائل متوفرة: {0}', c.alternatives.map(x => x.part_no + ' (' + qty(x.qty) + ')').join('، ')) : ''].filter(Boolean).join(' · ') : '';
      return '<tr data-i="' + i + '"><td>' + (i + 1) + '</td><td><input type="number" data-f="qty" value="' + esc(l.qty) + '" class="qty-in"></td>' +
        '<td>' + (l.item_id ? '<b class="pn">' + esc(l.part_no) + '</b>' : '<input type="text" data-f="part_no" class="ltr-in" value="' + esc(l.part_no) + '">') + '</td><td><input type="text" data-f="sap_no" class="ltr-in" value="' + esc(l.sap_no) + '"></td><td><input type="text" data-f="alt_no" class="ltr-in" value="' + esc(l.alt_no) + '"></td>' +
        '<td>' + (l.item_id ? esc(l.description) : '<input type="text" data-f="description" value="' + esc(l.description) + '">') + (extra ? '<div class="mini">' + esc(extra) + '</div>' : '') + '<div style="margin-top:3px">' + status + (c && pl.stock ? ' <label class="check mini"><input type="checkbox" data-force' + (l.force ? ' checked' : '') + '> ' + T('اطلبها رغم التوفر') + '</label>' : '') + '</div></td>' +
        '<td class="num">' + (c ? qty(c.stock) : '') + '</td><td class="num">' + (c ? qty(c.cons_prev) : '') + '</td><td class="num">' + (c ? qty(c.cons_cur) : '') + '</td><td class="nw">' + (c ? esc(c.last_order || '—') : '') + '</td>' +
        '<td><input type="text" data-f="cost_code" class="ltr-in" value="' + esc(l.cost_code) + '" style="min-width:80px"></td>' + (C ? '<td><input type="number" data-f="est_price" value="' + esc(l.est_price) + '" style="min-width:80px"></td>' : '') +
        '<td><button class="btn ghost sm" data-rm="' + i + '">' + icon('x', 14) + '</button></td></tr>';
    }).join('');
    $('#p-lines').innerHTML = '<div class="table-wrap"><table class="tbl prf-tbl"><thead><tr><th>ITEM</th><th>QTY</th><th>CAT Part NO</th><th>SAP Part NO</th><th>Part No</th><th>PART DESCRIPTION</th><th class="num">QTY IN STOCK</th><th class="num">Consumption ' + (y - 1) + '</th><th class="num">Consumption ' + y + '</th><th>Date Of Last Order</th><th>COST CODE</th>' + (C ? '<th>' + T('سعر تقديري') + '</th>' : '') + '<th></th></tr></thead><tbody>' +
      (rows || '<tr><td colspan="13" class="empty">' + T('أضف المواد من الخانة أعلاه') + '</td></tr>') + '</tbody></table></div>';
    $$('#p-lines tr[data-i]').forEach(tr => { const l = st.lines[+tr.dataset.i];
      $$('[data-f]', tr).forEach(inp => inp.oninput = () => { l[inp.dataset.f] = inp.value; if (inp.dataset.f === 'qty' && l.item_id) { clearTimeout(l._t); l._t = setTimeout(async () => { await check(l); draw(); const f = $('#p-lines tr[data-i="' + tr.dataset.i + '"] [data-f="qty"]'); if (f) { f.focus(); f.setSelectionRange && f.select(); } }, 400); } });
      const fc = $('[data-force]', tr); if (fc) fc.onchange = () => { l.force = fc.checked; draw(); }; });
    $$('#p-lines [data-rm]').forEach(b => b.onclick = () => { st.lines.splice(+b.dataset.rm, 1); draw(); });
    const stockL = st.lines.filter(l => plan(l).stock > 0);
    $('#p-stockbox').innerHTML = stockL.length ? '<div class="hd"><h3>' + icon('box', 16) + ' ' + T('مواد متوفرة بالمستودع — لن تُرسل بالطلب، وتُحجز للآلية') + '</h3></div><div class="bd"><div class="chips">' + stockL.map(l => '<span class="chip">' + esc(l.part_no) + ' — ' + esc(l.description) + ': <b>' + qty(plan(l).stock) + '</b> ' + esc(TD(l.unit)) + '</span>').join('') + '</div><p class="hint">' + T('عند صرف هذه المواد لآلية أخرى قبل توريد الطلب يظهر تنبيه ⚠️ أنها تابعة لهذا الطلب.') + '</p></div>' : '';
  };
  await Promise.all(st.lines.map(check)); draw();
  $('#p-date').onchange = async () => { await Promise.all(st.lines.map(check)); draw(); };
  $('#p-save').onclick = async () => {
    const lines = [];
    st.lines.forEach(l => { const pl = plan(l), base = { item_id: l.item_id, part_no: l.part_no, sap_no: l.sap_no, alt_no: l.alt_no, description: l.description, unit: l.unit, cost_code: l.cost_code, est_price: l.est_price, notes: l.notes };
      if (pl.stock > 0) lines.push(Object.assign({}, base, { qty: pl.stock, source: 'stock' })); if (pl.order > 0 || (!l.item_id && Number(l.qty) > 0)) lines.push(Object.assign({}, base, { qty: l.item_id ? pl.order : l.qty, source: 'order' })); });
    const body = { date: $('#p-date').value, requested_by: $('#p-by').value.trim(), priority: $('#p-pr').value, supplier_id: $('#p-sup').value, supplier_address: $('#p-addr').value.trim(), confirm_to: $('#p-conf').value.trim(),
      site: $('#p-site').value.trim(), serial_no: $('#p-ser').value.trim(), hour_meter: $('#p-hm').value, dept: $('#p-dept').value.trim(), maint_manager: $('#p-mm').value.trim(), title: $('#p-title').value.trim(), purpose: $('#p-purpose').value.trim(), comment: $('#p-comment').value.trim(),
      machine_id: st.machine ? st.machine.id : '', lines };
    if (!body.title) { toast(T('اكتب اسم الطلب (وصف قصير مثل Sensor)'), 'err'); $('#p-title').focus(); return; }
    try { const r = pr ? await PUT('/api/prs/' + pr.id, body) : await POST('/api/prs', body); toast(pr ? T('تم حفظ الطلب') : T('تم حفظ الطلب برقم {0}', r.no)); go('#/prs/' + (pr ? pr.id : r.id)); } catch (e) { $('#p-err').textContent = e.message; }
  };
}

/* طباعة طلب الشراء بنفس شكل نموذج الشركة (أفقي) */
function prPrintHTML(p) {
  const order = p.lines.filter(l => l.source !== 'stock'), inStock = p.lines.filter(l => l.source === 'stock'), y = Number(p.date.slice(0, 4)), rows = Math.max(inStock.length ? 6 : 10, order.length);
  const dt = new Date(p.date + 'T00:00:00').toLocaleDateString('en-GB', { day: '2-digit', month: 'long', year: 'numeric' });
  const logo = '<img src="/logo.png" alt="">';
  const cell = x => esc(x == null || x === '' ? '' : x);
  let body = '';
  for (let i = 0; i < rows; i++) { const l = order[i];
    body += '<tr><td class="c">' + (i + 1) + '</td><td class="c b">' + (l ? qty(l.qty) : '') + '</td><td class="c b">' + (l ? cell(l.part_no) : '') + '</td><td class="c">' + (l ? cell(l.sap_no) : '') + '</td><td class="c">' + (l ? cell(l.alt_no) : '') + '</td><td class="b">' + (l ? cell(l.description) : '') + '</td>' +
      '<td class="c">' + (l && l.stock_at != null ? qty(l.stock_at) : '') + '</td><td class="c">' + (l && l.cons_prev != null ? qty(l.cons_prev) : '') + '</td><td class="c">' + (l && l.cons_cur != null ? qty(l.cons_cur) : '') + '</td><td class="c">' + (l ? cell(l.last_order) : '') + '</td><td class="c">' + (l ? cell(l.cost_code) : '') + '</td></tr>'; }
  const sg = (App.settings.pr_signers || []).map(x => '<div><div class="t">' + esc(x.t) + '</div><div class="n">' + esc(x.n === '{user}' ? (p.created_by_name || '') : (x.n || '')) + '</div></div>').join('');
  return '<div class="prp" dir="ltr"><div class="prp-top">' + logo + '<div class="co"><div>' + esc(App.settings.company_name || '') + '</div><div>' + esc(App.settings.company_name_en || '') + '</div></div>' + logo + '</div>' +
    '<div class="prp-title">PURCHASE REQUISITION</div>' +
    '<table class="prp-h"><tr><td class="l" rowspan="1">RECOMMENDED SUPPLIER:</td><td class="v" colspan="2">' + cell(p.supplier || p.supplier_name) + '</td><td class="l">Site</td><td class="v">' + cell(p.site) + '</td><td class="l">NO:</td><td class="v b big">' + cell(p.no) + '</td></tr>' +
    '<tr><td class="l">SUPPLIER ADDRESS :</td><td class="v" colspan="2">' + cell(p.supplier_address) + '</td><td class="l">Machine</td><td class="v b">' + cell(p.machine_code) + '</td><td class="l">DEPT SUPT:</td><td class="v">' + cell(p.dept) + '</td></tr>' +
    '<tr><td class="l">CONFIRM TO:</td><td class="v" colspan="2">' + cell(p.confirm_to) + '</td><td class="l">Serial No.</td><td class="v b">' + cell(p.serial_no) + '</td><td class="l">DATE:</td><td class="v">' + cell(dt) + '</td></tr>' +
    '<tr><td class="l"></td><td class="v" colspan="2"></td><td class="l">Hours</td><td class="v">' + (p.hour_meter != null ? cell(numf(p.hour_meter)) : '') + '</td><td class="l">Maintenance Manager :</td><td class="v">' + cell(p.maint_manager) + '</td></tr></table>' +
    '<table class="prp-l"><thead><tr><th>ITEM NO</th><th>QTY</th><th>CAT Part NO</th><th>SAP Part NO</th><th>Part No</th><th class="w">PART DESCRIPTION</th><th>QTY<br>IN STOCK</th><th>Consumption<br>at ' + (y - 1) + '</th><th>Consumption<br>at ' + y + '</th><th>Date Of Last Order</th><th>COST CODE</th></tr></thead><tbody>' + body + '</tbody></table>' +
    '<table class="prp-f"><tr><td class="l">PURPOSE:</td><td class="v b">' + cell(p.purpose) + '</td></tr><tr><td class="l">COMMENT</td><td class="v b">' + cell(p.comment || (p.priority !== 'normal' ? stl('prio', p.priority) : '')) + '</td></tr></table>' +
    (inStock.length ? '<div class="prp-st"><div class="prp-st-h"><span>ITEMS AVAILABLE IN STOCK — NOT ORDERED FROM SUPPLIER</span><span dir="rtl">مواد متوفرة بالمستودع — لم تُطلب من المورد، ومحجوزة للآلية</span></div>' +
      '<table class="prp-l"><thead><tr><th>ITEM NO</th><th>QTY</th><th>CAT Part NO</th><th class="w">PART DESCRIPTION</th><th>QTY<br>IN STOCK</th><th>LOCATION</th><th>NOTE</th></tr></thead><tbody>' +
      inStock.map((l, i) => '<tr><td class="c">' + (i + 1) + '</td><td class="c b">' + qty(l.qty) + '</td><td class="c b">' + cell(l.part_no) + '</td><td class="b">' + cell(l.description) + '</td><td class="c">' + (l.stock_qty != null ? qty(l.stock_qty) : '') + '</td><td class="c">' + cell(l.location) + '</td><td class="c">' + (p.machine_code ? 'Reserved for ' + cell(p.machine_code) : 'Reserved') + '</td></tr>').join('') +
      '</tbody></table></div>' : '') +
    '<!--keep--><div class="prp-s" dir="ltr" style="grid-template-columns:repeat(' + Math.max(1, (App.settings.pr_signers || []).length) + ',1fr)">' + sg + '</div><!--/keep--></div>';
}
function printPR(p) {
  const html = maskDev(prPrintHTML(p));
  const area = $('#print-area'); area.setAttribute('dir', 'ltr'); area.className = 'pr-landscape'; area.innerHTML = html;
  let pg = document.getElementById('pr-page-style'); if (!pg) { pg = document.createElement('style'); pg.id = 'pr-page-style'; document.head.appendChild(pg); }
  pg.textContent = '@media print { @page { size: A4 landscape; margin: 7mm; } }';
  document.body.classList.add('printing');
  POST('/api/prs/' + p.id + '/archive', { html }).then(r => { if (r.path) toast(T('حُفظت نسخة في أرشيف المستودع: {0}', r.path)); }).catch(() => { });
  const done = () => { document.body.classList.remove('printing'); area.innerHTML = ''; area.className = ''; pg.textContent = ''; window.removeEventListener('afterprint', done); };
  window.addEventListener('afterprint', done);
  const img = $('img', area); const go_ = () => window.print();
  if (img && !img.complete) { img.onload = go_; img.onerror = go_; } else setTimeout(go_, 60);
}
route('/prs/new', q => prForm(q, null), ['pr_create']);
route('/prs/:id/edit', async (q, id) => prForm(q, await GET('/api/prs/' + id)), ['pr_create']);
route('/prs/:id', async (q, id) => {
  const p = await GET('/api/prs/' + id); const s = p.status;
  const orderL = p.lines.filter(l => l.source !== 'stock'), stockL = p.lines.filter(l => l.source === 'stock');
  const acts = [];
  if (s === 'pending' && can('pr_approve')) acts.push(btn(T('اعتماد'), 'check', 'data-st="approved"', 'primary'), btn(T('رفض'), 'x', 'data-st="rejected"', 'danger'));
  if (s === 'pending' && can('pr_create')) acts.push(btn(T('تعديل'), 'edit', 'data-go="#/prs/' + p.id + '/edit"'));
  if (s === 'approved' && can('pr_create', 'pr_approve')) acts.push(btn(T('تم الطلب من المورد'), 'cart', 'data-st="ordered"', 'primary'));
  if (['approved', 'ordered', 'partial'].includes(s) && can('receipt_create')) acts.push(btn(T('وصلت المواد: ✓ استلام'), 'in', 'id="pd-rcv"', 'primary'));
  if (['approved', 'ordered', 'partial'].includes(s) && can('pr_create', 'pr_approve')) acts.push(btn(T('إغلاق كمستلم'), 'check', 'data-st="received"'));
  if (['pending', 'approved', 'ordered', 'partial'].includes(s) && can('pr_create', 'pr_approve')) acts.push(btn(T('إلغاء الطلب'), 'x', 'data-st="cancelled"', 'danger'));
  acts.push(btn(T('طباعة النموذج'), 'print', 'id="pd-p"'));
  let h = pageHead(T('طلب شراء') + ' ' + p.no + (p.machine_code ? ' — ' + p.machine_code : '') + (p.title ? ' — ' + p.title : ''), sb('pr', s) + ' ' + sb('prio', p.priority) + (p.awaiting_invoice ? ' ' + badge(T('بانتظار الفاتورة'), 'warn') : '') + (p.purpose ? ' · ' + esc(p.purpose) : ''), acts.join(''));
  h += '<div class="card prf prf-view"><div class="prf-head">' +
    '<div class="prf-col">' + [['RECOMMENDED SUPPLIER', p.supplier || p.supplier_name], ['SUPPLIER ADDRESS', p.supplier_address], ['CONFIRM TO', p.confirm_to]].map(x => '<label>' + x[0] + '</label><div class="v">' + esc(x[1] || '—') + '</div>').join('') + '</div>' +
    '<div class="prf-col">' + [['Site', p.site], ['Machine', p.machine_code], ['Serial No. (' + T('رقم الشصي') + ')', p.serial_no], ['Hours', p.hour_meter != null ? numf(p.hour_meter) : '']].map(x => '<label>' + x[0] + '</label><div class="v' + (x[0] === 'Machine' ? ' pn' : '') + '">' + esc(x[1] || '—') + '</div>').join('') + '</div>' +
    '<div class="prf-col">' + [['NO', p.no], ['DEPT SUPT', p.dept], ['DATE', p.date], ['Maintenance Manager', p.maint_manager]].map(x => '<label>' + x[0] + '</label><div class="v' + (x[0] === 'NO' ? ' prf-no' : '') + '">' + esc(x[1] || '—') + '</div>').join('') + '</div></div>' +
    '<div class="prf-foot"><label>PURPOSE</label><div class="v">' + esc(p.purpose || '—') + '</div><label>COMMENT</label><div class="v">' + esc(p.comment || '—') + '</div><label>' + T('مقدم الطلب') + '</label><div class="v">' + esc(p.requested_by || '') + '</div></div></div>';
  h += card(T('المواد المطلوبة من المورد'), '<div id="pd-l"></div>', '', true);
  if (stockL.length) h += card(T('مواد متوفرة بالمستودع — لم تُرسل بالطلب (محجوزة للآلية)'), '<div class="tbl-hint">' + T('عند صرف هذه المواد لآلية أخرى قبل توريد الطلب يظهر تنبيه ⚠️ أنها تابعة لهذا الطلب. صرفها لنفس الآلية يُنهي الحجز.') + '</div><div id="pd-s"></div>',
    can('issue_create') && p.machine_id && stockL.some(l => l.remaining_reserved > 0) ? btn(T('صرفها للآلية الآن'), 'out', 'data-go="#/vouchers/new/OUT?machine=' + p.machine_id + '"', 'sm') : '', true);
  h += '<div class="grid g2">' + card(T('سندات الاستلام والفواتير'), '<div id="pd-r"></div>', '', true) + card(T('سجل الحالات'), '<div id="pd-h"></div>', '', true) + '</div>';
  h += card(T('نسخة الطلب الموقّعة والمرفقات'), '<div id="pd-att"></div>');
  main().innerHTML = h;
  const C = COSTS();
  const lcols = [{ label: '✓', html: r => r.received_qty >= r.qty - 1e-9 ? '<span class="ok-ink">✓</span>' : r.received_qty > 0 ? '<span class="warn-ink">◐</span>' : '', xget: r => r.received_qty >= r.qty - 1e-9 ? '✓' : '' },
    { key: 'qty', label: 'QTY', type: 'qty' }, { label: 'CAT Part NO', html: r => r.item_id ? '<a class="pn ltr" href="#/items/' + r.item_id + '">' + esc(r.part_no) + '</a>' : '<span class="pn ltr">' + esc(r.part_no) + '</span>', xget: r => r.part_no },
    { key: 'sap_no', label: 'SAP Part NO', cls: 'pn' }, { key: 'alt_no', label: 'Part No', cls: 'pn' }, { label: 'PART DESCRIPTION', html: r => esc(r.description) + (r.item_id ? '' : ' <span class="badge">' + T('غير معرّفة') + '</span>'), xget: r => r.description },
    { key: 'stock_at', label: 'QTY IN STOCK', type: 'qty' }, { key: 'cons_prev', label: 'Consumption ' + (Number(p.date.slice(0, 4)) - 1), type: 'qty' }, { key: 'cons_cur', label: 'Consumption ' + p.date.slice(0, 4), type: 'qty' },
    { key: 'last_order', label: 'Date Of Last Order' }, { key: 'cost_code', label: 'COST CODE', cls: 'pn' }, { key: 'received_qty', label: T('المستلم'), type: 'qty' }, { key: 'est_price', label: T('سعر تقديري'), type: 'money' },
    { label: '', html: r => !r.item_id && can('items_manage') ? '<button class="btn sm" data-def="' + r.id + '">' + T('تعريف الصنف') + '</button>' : '', export: false }];
  renderTable($('#pd-l'), lcols, orderL, { footer: C ? { est_price: p.est_total, _label: T('القيمة التقديرية') } : null, empty: T('لا توجد مواد مطلوبة من المورد — كل المواد متوفرة بالمستودع') });
  if ($('#pd-s')) renderTable($('#pd-s'), [{ label: 'CAT Part NO', html: r => '<a class="pn ltr" href="#/items/' + r.item_id + '">' + esc(r.part_no) + '</a>' }, { key: 'description', label: 'PART DESCRIPTION' }, { key: 'qty', label: T('المحجوز'), type: 'qty' },
    { key: 'issued_qty', label: T('صُرف للآلية'), type: 'qty' }, { key: 'remaining_reserved', label: T('ما زال محجوزاً'), type: 'qty' }, { key: 'stock_qty', label: T('الرصيد الآن'), type: 'qty' }, { key: 'location', label: T('الموقع') }], stockL, { rowClass: r => r.remaining_reserved > 0 && r.stock_qty < r.remaining_reserved ? 'low' : '' });
  renderTable($('#pd-h'), [{ key: 'ts', label: T('الوقت') }, { label: T('الحالة'), html: r => sb('pr', r.status) }, { key: 'user_name', label: T('بواسطة') }, { key: 'note', label: T('ملاحظة') }], p.history);
  renderTable($('#pd-r'), [{ key: 'no', label: T('السند'), cls: 'pn' }, { key: 'date', label: T('التاريخ') }, { key: 'invoice_no', label: T('الفاتورة') }, { key: 'total', label: T('القيمة'), type: 'money' }, { label: T('الحالة'), html: r => sb('v', r.status) + (r.status === 'posted' && r.awaiting_invoice ? ' ' + badge(T('بانتظار الفاتورة'), 'warn') : '') }], p.receipts, { onRow: r => go('#/vouchers/' + r.id), empty: T('لم يُستلم شيء بعد') });
  attachmentsBox($('#pd-att'), 'pr', p.id, can('pr_create', 'pr_approve'));
  $$('[data-def]').forEach(b => b.onclick = async () => { const l = orderL.find(x => String(x.id) === b.dataset.def); const r = await itemForm({ part_no: l.part_no, name: l.description, unit: l.unit, sap_no: l.sap_no }, null, true); if (r && r.id) { await POST('/api/prs/' + p.id + '/lines/' + l.id + '/link', { item_id: r.id }); navigate(); } });
  $$('[data-st]').forEach(b => b.onclick = async () => {
    const stt = b.dataset.st; let note = '';
    if (stt === 'rejected' || stt === 'cancelled') { note = await confirmBox(T('اكتب السبب'), { input: T('السبب'), danger: true }); if (!note) return; }
    else if (!await confirmBox(T('تأكيد تغيير الحالة إلى: {0}', stl('pr', stt)))) return;
    try { await POST('/api/prs/' + p.id + '/status', { status: stt, note }); toast(T('تم')); navigate(); } catch (e) { toastErr(e); }
  });
  if ($('#pd-rcv')) $('#pd-rcv').onclick = () => prReceive(p);
  $('#pd-p').onclick = () => printPR(p);
  if (q.print) printPR(p);
}, ['pr_view', 'pr_create', 'pr_approve', 'receipt_create']);

/* وصول المواد: ✓ على ما وصل + الفاتورة + سند إدخال تلقائي + (اختياري) سند إخراج للآلية */
async function prReceive(p) {
  const sups = await GET('/api/suppliers').catch(() => []), C = COSTS();
  const open = p.lines.filter(l => l.source !== 'stock' && l.qty - l.received_qty > 1e-9), res = p.lines.filter(l => l.source === 'stock' && l.remaining_reserved > 1e-9);
  const body = document.createElement('div');
  body.innerHTML = '<div class="form-grid g4f"><div class="fld span2"><label>' + T('المورد') + '</label><select name="supplier_id">' + sups.map(x => '<option value="' + x.id + '"' + (x.id === p.supplier_id ? ' selected' : '') + '>' + esc(x.name) + '</option>').join('') + '</select></div>' +
    '<div class="fld"><label>' + T('رقم الفاتورة') + '</label><input name="invoice_no" class="ltr-in"></div><div class="fld"><label>' + T('تاريخ الفاتورة') + '</label><input type="date" name="invoice_date" value="' + todayStr() + '"></div></div>' + '<label class="check" style="margin-top:8px"><input type="checkbox" name="awaiting"> ' + T('الفاتورة لم تصل بعد — استلام بلا قيمة، ويُوسم «بانتظار الفاتورة»') + '</label>' +
    '<div class="table-wrap" style="margin-top:12px"><table class="tbl"><thead><tr><th>✓</th><th>CAT Part NO</th><th>' + T('الوصف') + '</th><th class="num">' + T('المتبقي') + '</th><th>' + T('الكمية الواصلة') + '</th>' + (C ? '<th>' + T('سعر الوحدة') + '</th>' : '') + '</tr></thead><tbody>' +
    (open.map(l => '<tr><td><input type="checkbox" data-ck="' + l.id + '" checked' + (l.item_id ? '' : ' disabled') + '></td><td class="pn">' + esc(l.part_no) + '</td><td>' + esc(l.description) + (l.item_id ? '' : ' <span class="badge bad">' + T('عرّفها أولاً') + '</span>') + '</td><td class="num">' + qty(l.qty - l.received_qty) + '</td>' +
      '<td><input type="number" class="qty-in" data-q="' + l.id + '" value="' + (l.qty - l.received_qty) + '"></td>' + (C ? '<td><input type="number" data-c="' + l.id + '" value="' + esc(l.est_price || '') + '" style="max-width:110px"></td>' : '') + '</tr>').join('') || '<tr><td colspan="6" class="empty">' + T('لا توجد مواد متبقية من المورد') + '</td></tr>') + '</tbody></table></div>' +
    (p.machine_id ? '<div style="margin-top:12px"><label class="check"><input type="checkbox" name="issue" checked> ' + T('اصرفها مباشرة للآلية {0} (سند إخراج)', esc(p.machine_code)) + (res.length ? ' ' + T('مع المواد المحجوزة من المستودع ({0})', res.length) : '') + '</label>' +
      '<div class="form-grid" style="margin-top:8px" id="rc-who"><div class="fld"><label>' + T('المستلم') + '</label><div id="rc-emp"></div></div><div class="fld"><label>' + T('قراءة العداد') + '</label><input type="number" name="hour_meter" value="' + esc(p.hour_meter || '') + '"></div></div></div>' : '') +
    '<div class="form-err" id="rc-err"></div>';
  let ep = null;
  modal({ title: T('استلام طلب الشراء {0}', p.no), size: 'wide', body, onOpen: () => { if ($('#rc-emp', body)) ep = pickerField($('#rc-emp', body), 'employees', { ph: T('اسم المستلم…'), freeText: true }); },
    actions: [{ label: icon('check', 16) + T('حفظ: سند إدخال + فاتورة') + (p.machine_id ? ' + ' + T('سند إخراج') : ''), cls: 'primary', onClick: async close => {
      const lines = open.filter(l => $('[data-ck="' + l.id + '"]', body).checked).map(l => ({ line_id: l.id, qty: $('[data-q="' + l.id + '"]', body).value, unit_cost: C ? $('[data-c="' + l.id + '"]', body).value : (l.est_price || 0) }));
      const issue = $('[name=issue]', body) && $('[name=issue]', body).checked;
      if (issue) res.forEach(l => lines.push({ line_id: l.id, qty: l.remaining_reserved }));
      const emp = ep && ep.get ? ep.get() : null;
      const aw = $('[name=awaiting]', body).checked; if (aw) lines.forEach(l => { l.unit_cost = 0; });
      if (!aw && !$('[name=invoice_no]', body).value.trim()) { $('#rc-err', body).textContent = T('أدخل رقم الفاتورة، أو اختر «الفاتورة لم تصل بعد»'); return; }
      const b = { awaiting_invoice: aw ? 1 : 0, supplier_id: $('[name=supplier_id]', body).value, invoice_no: aw ? '' : $('[name=invoice_no]', body).value.trim(), invoice_date: $('[name=invoice_date]', body).value, lines, issue: issue ? 1 : 0,
        employee_id: emp ? emp.id : '', receiver_name: emp ? '' : (ep && ep.text ? ep.text() : ''), hour_meter: $('[name=hour_meter]', body) ? $('[name=hour_meter]', body).value : '' };
      try { const r = await POST('/api/prs/' + p.id + '/receive', b); close(); toast(T('تم: {0}', [r.in_no, r.out_no].filter(Boolean).join(' + '))); if (r.invoice_id) go('#/invoices/' + r.invoice_id); else navigate(); }
      catch (e) { $('#rc-err', body).textContent = e.message; } } }, { label: T('إلغاء') }] });
}

/* ================================================ الفواتير */
route('/invoices', async (q) => {
  // متابعة السداد والاستحقاق تتم في إدارة الشركة، لا في الموقع
  const status = '';
  const sups = await GET('/api/suppliers');
  main().innerHTML = pageHead(T('الفواتير'), T('فواتير الموردين ومطابقتها مع المواد المستلمة'), (can('invoices_manage') ? btn(T('تسجيل فاتورة'), 'plus', 'id="iv-add"', 'primary') : '') + (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="iv-x"') : '')) +
    '<div class="filters"><div class="fld"><select id="iv-sup"><option value="">' + T('كل الموردين') + '</option>' + sups.map(s => '<option value="' + s.id + '">' + esc(s.name) + '</option>').join('') + '</select></div><div class="fld grow"><input type="search" id="iv-q" placeholder="' + T('رقم الفاتورة أو المورد') + '"></div></div><div class="card"><div class="bd flush" id="iv-tbl"></div></div>';
  const cols = [{ key: 'supplier', label: T('المورد') }, { key: 'invoice_no', label: T('رقم الفاتورة'), cls: 'pn' }, { key: 'date', label: T('التاريخ') }, { key: 'pr_no', label: T('طلب الشراء'), cls: 'pn' },
    { key: 'total', label: T('الإجمالي'), type: 'money' },
    { label: T('مطابقة الاستلام'), html: r => r.received_value === undefined ? '' : Math.abs((r.received_value || 0) - (r.amount || 0)) < 0.01 ? '<span class="ok-ink">✓</span>' : '<span class="warn-ink">' + money((r.received_value || 0) - (r.amount || 0)) + '</span>', export: false },
    { label: T('الحالة'), html: r => r.status === 'cancelled' ? sb('inv', r.status) : '', xget: r => r.status === 'cancelled' ? stl('inv', r.status) : '' }];
  let rows = [];
  const load = async () => { rows = await GET('/api/invoices' + qs({ status, supplier_id: $('#iv-sup').value, q: $('#iv-q').value.trim() }));
    const live = rows.filter(r => r.status !== 'cancelled');
    renderTable($('#iv-tbl'), cols, rows, { onRow: x => go('#/invoices/' + x.id), rowClass: x => x.status === 'cancelled' ? 'cancelled' : '', footer: { _label: T('الإجمالي'), total: live.reduce((a, r) => a + (r.total || 0), 0) } }); };
  $('#iv-sup').onchange = load; $('#iv-q').oninput = debounce(load, 300);
  if ($('#iv-add')) $('#iv-add').onclick = () => invoiceForm(null, sups);
  if ($('#iv-x')) $('#iv-x').onclick = () => exportRows(T('الفواتير'), todayStr(), cols, rows);
  await load();
}, ['invoices_view', 'invoices_manage', 'payments']);
async function invoiceForm(inv, sups) {
  sups = sups || await GET('/api/suppliers');
  const r = await formModal({ title: inv ? T('تعديل فاتورة') : T('تسجيل فاتورة'), fields: [
    { key: 'supplier_id', label: T('المورد'), type: 'select', required: true, options: [{ v: '', l: '—' }].concat(sups.map(s => ({ v: s.id, l: s.name }))) },
    { key: 'invoice_no', label: T('رقم الفاتورة'), required: true, ltr: true }, { key: 'date', label: T('تاريخ الفاتورة'), type: 'date', def: todayStr() },
    { key: 'amount', label: T('القيمة قبل الضريبة'), type: 'number', required: true },
    { key: 'tax_rate', label: T('نسبة الضريبة %'), type: 'number', def: App.settings.tax_rate || 0 }].concat(inv ? [] : [
    { key: 'currency', label: T('عملة الفاتورة'), def: 'JOD', ltr: true, list: FX_CURS }, { key: 'fx_rate', label: T('سعر الصرف (دينار لكل وحدة)'), type: 'number', hint: T('فقط إذا كانت العملة غير الدينار') },
    { key: 'fx_date', label: T('تاريخ سعر الصرف'), type: 'date' }]).concat([{ key: 'notes', label: T('ملاحظات'), type: 'textarea', span: 'all' }]),
    values: inv || {}, onSubmit: d => inv ? PUT('/api/invoices/' + inv.id, d) : POST('/api/invoices', d) });
  if (r) { toast(T('تم الحفظ')); go('#/invoices/' + (inv ? inv.id : r.id)); }
}
route('/invoices/:id', async (q, id) => {
  const v = await GET('/api/invoices/' + id); const open = v.status !== 'cancelled';
  let h = pageHead(T('فاتورة') + ' ' + v.invoice_no + ' — ' + v.supplier, open ? '' : sb('inv', v.status),
    (open && can('invoices_manage') ? btn(T('تعديل'), 'edit', 'id="ivd-e"') + btn(T('إلغاء الفاتورة'), 'x', 'id="ivd-c"', 'danger') : ''));
  const fxc = curOf(v.currency);
  h += '<div class="kpis">' + kpi(T('القيمة قبل الضريبة'), money(v.amount)) + kpi(T('الضريبة'), money(v.tax)) + kpi(T('الإجمالي'), money(v.total), '', 'brand') +
    (fxc ? kpi(T('بعملة الفاتورة'), '<span class="ltr">' + qty(v.fx_amount) + ' ' + esc(fxc) + '</span>', T('سعر الصرف {0} — {1}', v.fx_rate, v.fx_date || v.date)) : '') +
    ((v.landed_applied || 0) > 0.0005 ? kpi(T('تكاليف الاستيراد على المواد'), money(v.landed_applied)) : '') + '</div>';
  h += card(T('صورة الفاتورة'), '<div id="ivd-att"></div>');
  const canFx = open && can('invoices_manage');
  if (fxc || (v.charges || []).length || canFx) {
    const st = (fxc ? T('العملة {0} — سعر الصرف {1} دينار — بتاريخ {2}', fxc, v.fx_rate, v.fx_date || v.date) + ' · ' : '') + (v.tax_recoverable ? T('ضريبة الاستيراد تُسترد (لا تدخل في الكلفة)') : T('ضريبة الاستيراد لا تُسترد (تدخل في الكلفة)'));
    h += card(T('العملة وتكاليف الاستيراد'), '<div class="tbl-hint">' + esc(st) + '</div><div class="tbl-hint">' + T('الشحن والجمارك والتخليص تُضاف إلى كلفة المواد موزعة حسب قيمة كل سطر، وتُصحَّح تكلفة ما صُرف منها تلقائياً. لا تدخل في المبلغ المستحق للمورد.') + '</div><div id="ivd-ch"></div><div id="ivd-fx"></div>',
      canFx ? btn(T('إضافة تكلفة استيراد'), 'plus', 'id="ivd-cha"', 'sm') + btn(fxc ? T('تصحيح سعر الصرف') : T('خيار ضريبة الاستيراد'), 'edit', 'id="ivd-fxe"', 'sm') : '', true);
  }
  const diff = (v.received_value || 0) - (v.landed_applied || 0) - (v.amount || 0);
  h += card(T('مطابقة الفاتورة مع المواد المستلمة'), '<div class="alert ' + (Math.abs(diff) < 0.01 ? 'ok' : 'warn') + '">' + (Math.abs(diff) < 0.01 ? T('قيمة المواد المستلمة على هذه الفاتورة تطابق قيمتها.') : T('قيمة المواد المستلمة {0} وقيمة الفاتورة قبل الضريبة {1} — الفرق {2}', money(v.received_value), money(v.amount), money(diff))) + '</div><div id="ivd-r"></div>');
  h += card(T('سندات الإخراج: أين صُرفت مواد هذه الفاتورة'), '<div class="tbl-hint">' + T('تتبّع تقديري بطريقة «الوارد أولاً يُصرف أولاً»: ما كان في المستودع قبل الاستلام يُصرف أولاً ثم كميات هذه الفاتورة.') + '</div><div id="ivd-o"></div>',
    (v.issues || []).length ? btn('Excel', 'dl', 'id="ivd-ox"', 'sm') + btn(T('طباعة'), 'print', 'id="ivd-op"', 'sm') : '', true);
  h += card(T('مواد الفاتورة: المستلم والمصروف والمتبقي'), '<div id="ivd-l"></div>', '', true);
  h += card(T('بيانات الفاتورة'), infoGrid([[T('التاريخ'), v.date], [T('طلب الشراء'), v.pr_no], [T('أنشأها'), v.created_by_name], [T('ملاحظات'), trErr(v.notes)]]));

  main().innerHTML = h;
  renderTable($('#ivd-r'), [{ key: 'no', label: T('سند الإدخال'), cls: 'pn' }, { key: 'date', label: T('التاريخ') }, { key: 'pr_no', label: T('طلب الشراء') }, { key: 'total', label: T('القيمة'), type: 'money' }, { label: T('الحالة'), html: r => sb('v', r.status) }], v.receipts, { onRow: r => go('#/vouchers/' + r.id), empty: T('لا توجد سندات استلام مرتبطة') });
  invoiceDocsBox($('#ivd-att'), v, can('invoices_manage') && open);
  if ($('#ivd-ch')) invoiceFxBox(v, fxc, canFx);
  const oCols = [{ label: T('سند الإخراج'), html: r => '<a class="pn ltr" href="#/vouchers/' + r.voucher_id + '">' + esc(r.no) + '</a>', xget: r => r.no }, { label: T('النوع'), html: r => vtb(r.type), xget: r => vtl(r.type) }, { key: 'date', label: T('التاريخ') }, { key: 'time', label: T('الوقت') },
    { label: T('الآلية / الجهة'), get: r => r.machine || r.party_name || '' }, { key: 'receiver_name', label: T('المستلم') }, { label: T('المواد من هذه الفاتورة'), get: r => r.items_text, cls: 'ltr' }, { key: 'qty', label: T('الكمية'), type: 'qty' }];
  renderTable($('#ivd-o'), oCols, v.issues || [], { onRow: r => go('#/vouchers/' + r.voucher_id), footer: (v.issues || []).length ? { _label: T('المجموع ({0} سند)', v.issues.length), qty: v.issues.reduce((a, r) => a + r.qty, 0) } : null, empty: T('لم يُصرف شيء من مواد هذه الفاتورة بعد') });
  const lCols = [{ label: T('رقم القطعة'), html: r => '<a class="pn ltr" href="#/items/' + r.item_id + '">' + esc(r.part_no) + '</a>', xget: r => r.part_no }, { label: T('الصنف'), get: r => itemName(r) }, { key: 'voucher_no', label: T('سند الإدخال'), cls: 'pn' },
    { key: 'received', label: T('المستلم'), type: 'qty' }, { key: 'issued', label: T('المصروف'), type: 'qty' }, { key: 'remaining', label: T('المتبقي في المستودع'), type: 'qty' }, { label: T('الوحدة'), get: r => TD(r.unit) }];
  renderTable($('#ivd-l'), lCols, v.lots || [], { onRow: r => go('#/items/' + r.item_id), rowClass: r => r.remaining > 0.0005 ? '' : 'muted-row', empty: T('لا توجد مواد مستلمة على هذه الفاتورة') });
  const otitle = T('سندات الإخراج لمواد الفاتورة') + ' ' + v.invoice_no + ' — ' + v.supplier;
  if ($('#ivd-ox')) $('#ivd-ox').onclick = () => exportRows(otitle, todayStr(), oCols, v.issues);
  if ($('#ivd-op')) $('#ivd-op').onclick = () => printDoc(otitle, v.date, '<div class="p-sec">' + T('سندات الإخراج') + '</div>' + pTable(oCols, v.issues) + '<div class="p-sec">' + T('مواد الفاتورة') + '</div>' + pTable(lCols, v.lots || []));
  if ($('#ivd-e')) $('#ivd-e').onclick = () => invoiceForm(v);
  if ($('#ivd-c')) $('#ivd-c').onclick = async () => { const r = await confirmBox(T('إلغاء الفاتورة؟'), { input: T('السبب'), danger: true }); if (!r) return; try { await POST('/api/invoices/' + v.id + '/cancel', { reason: r }); navigate(); } catch (e) { toastErr(e); } };
}, ['invoices_view', 'invoices_manage', 'payments']);

/* العملة وتكاليف الاستيراد في صفحة الفاتورة */
function invoiceFxBox(v, fxc, canFx) {
  renderTable($('#ivd-ch'), [{ label: T('نوع التكلفة'), get: r => T(CHARGE_KINDS[r.kind] || r.kind) }, { key: 'amount', label: T('المبلغ'), type: 'money' }, { key: 'date', label: T('التاريخ') },
    { key: 'ref', label: T('المرجع'), cls: 'ltr' }, { key: 'notes', label: T('ملاحظات') }, { key: 'user_name', label: T('أدخلها') }]
    .concat(canFx ? [{ label: '', html: r => '<button class="btn ghost sm" data-chd="' + r.id + '" title="' + esc(T('حذف')) + '">' + icon('x', 14) + '</button>' }] : []),
    v.charges || [], { empty: T('لا توجد تكاليف استيراد على هذه الفاتورة') });
  if ((v.fx_lines || []).length) renderTable($('#ivd-fx'), [{ label: T('رقم القطعة'), get: r => r.part_no, cls: 'pn ltr' }, { label: T('الصنف'), get: r => itemName(r) }, { key: 'voucher_no', label: T('سند الإدخال'), cls: 'pn' },
    { key: 'qty', label: T('الكمية'), type: 'qty' }].concat(fxc ? [{ label: T('سعر الوحدة ({0})', fxc), get: r => r.fx_price == null ? '' : qty(r.fx_price), cls: 'num ltr' }] : [])
    .concat([{ key: 'base_cost', label: T('سعر الوحدة بالدينار'), type: 'money' }, { key: 'landed_share', label: T('حصة تكاليف الاستيراد'), type: 'money' }, { key: 'unit_cost', label: T('الكلفة النهائية للوحدة'), type: 'money' }, { key: 'total', label: T('الإجمالي'), type: 'money' }]),
    v.fx_lines, { footer: { _label: T('الإجمالي'), landed_share: v.fx_lines.reduce((a, r) => a + (r.landed_share || 0), 0), total: v.fx_lines.reduce((a, r) => a + (r.total || 0), 0) } });
  const done = r => { toast(r.recosted_vouchers ? T('تم الحفظ، وصُحّحت تكلفة {0} سند إخراج', r.recosted_vouchers) : T('تم الحفظ')); navigate(); };
  $('#ivd-ch').addEventListener('click', async e => {
    const b = e.target.closest('[data-chd]'); if (!b) return;
    if (!await confirmBox(T('حذف هذه التكلفة؟ تُعاد كلفة المواد بدونها.'), { danger: true })) return;
    try { done(await DEL('/api/invoice-charges/' + b.dataset.chd)); } catch (er) { toastErr(er); }
  });
  if ($('#ivd-cha')) $('#ivd-cha').onclick = async () => {
    const r = await formModal({ title: T('إضافة تكلفة استيراد'), fields: [
      { key: 'kind', label: T('نوع التكلفة'), type: 'select', required: true, options: Object.keys(CHARGE_KINDS).map(k => ({ v: k, l: T(CHARGE_KINDS[k]) })) },
      { key: 'amount', label: T('المبلغ بالدينار'), type: 'number', required: true }, { key: 'date', label: T('التاريخ'), type: 'date', def: todayStr() },
      { key: 'ref', label: T('المرجع (رقم البيان الجمركي أو فاتورة الشحن)'), ltr: true }, { key: 'notes', label: T('ملاحظات'), span: 'all' }],
      onSubmit: d => POST('/api/invoices/' + v.id + '/charges', d) });
    if (r) done(r);
  };
  if ($('#ivd-fxe')) $('#ivd-fxe').onclick = async () => {
    const r = await formModal({ title: fxc ? T('تصحيح سعر الصرف') : T('خيار ضريبة الاستيراد'), values: { fx_rate: v.fx_rate, fx_date: v.fx_date, tax_recoverable: v.tax_recoverable },
      intro: fxc ? '<p class="hint">' + esc(T('مثلاً بعد التحويل البنكي الفعلي. تُعاد كلفة المواد وكل ما صُرف منها بالسعر الجديد.')) + '</p>' : '',
      fields: (fxc ? [{ key: 'fx_rate', label: T('سعر الصرف (دينار لكل وحدة)'), type: 'number', required: true }, { key: 'fx_date', label: T('تاريخ سعر الصرف'), type: 'date' }] : [])
        .concat([{ key: 'tax_recoverable', label: T('ضريبة مبيعات الاستيراد تُسترد (لا تدخل في كلفة المواد)'), type: 'checkbox', span: 'all' }]),
      onSubmit: d => POST('/api/invoices/' + v.id + '/fx', d) });
    if (r) done(r);
  };
}

/* ================================================ الجرد */
route('/stocktakes', async () => {
  const rows = await GET('/api/stocktakes');
  main().innerHTML = pageHead(T('الجرد الفعلي (عدّ المخزون)'), T('جرد كامل أو دوري حسب الفئة أو الموقع، مع اعتماد الفروقات'), can('stocktake') ? btn(T('جرد جديد'), 'plus', 'id="st-add"', 'primary') : '') + '<div class="card"><div class="bd flush" id="st-tbl"></div></div>';
  renderTable($('#st-tbl'), [{ key: 'no', label: T('رقم الجرد'), cls: 'pn' }, { key: 'date', label: T('التاريخ') }, { label: T('النطاق'), get: r => trScope(r.scope) }, { label: T('الحالة'), html: r => sb('st', r.status) }, { key: 'lines_count', label: T('الأصناف'), type: 'num' }, { key: 'counted', label: T('المعدود'), type: 'num' }, { key: 'diff_value', label: T('قيمة الفروقات'), type: 'money' }, { key: 'created_by_name', label: T('أنشأه') }, { key: 'approved_by_name', label: T('اعتمده') }], rows, { onRow: r => go('#/stocktakes/' + r.id) });
  if ($('#st-add')) $('#st-add').onclick = async () => {
    const r = await formModal({ title: T('جرد جديد'), fields: [{ key: 'category_id', label: T('الفئة (اتركها فارغة لكل الأصناف)'), type: 'select', options: [{ v: '', l: T('كل الفئات') }].concat(App.meta.categories.map(c => ({ v: c.id, l: catName({ category: c.name, category_en: c.name_en }) }))), span: 'all' },
      { key: 'location', label: T('الموقع يبدأ بـ (اختياري)'), ph: 'A-01' }, { key: 'include_zero', label: T('تضمين الأصناف ذات الرصيد صفر'), type: 'checkbox', def: 1 }, { key: 'notes', label: T('ملاحظات'), span: 'all' }],
      onSubmit: d => POST('/api/stocktakes', d) });
    if (r) go('#/stocktakes/' + r.id);
  };
}, ['stocktake', 'stocktake_approve']);
route('/stocktakes/:id', async (q, id) => {
  const s = await GET('/api/stocktakes/' + id); const open = s.status === 'open'; const C = COSTS();
  let blind = false;
  const acts = (open && can('stocktake') ? btn(T('حفظ الكميات'), 'check', 'id="sd-save"', 'primary') : '') + btn(T('طباعة ورقة العد'), 'print', 'id="sd-sheet"') + btn(T('طباعة تقرير الفروقات'), 'print', 'id="sd-var"') +
    (open && can('stocktake_approve') ? btn(T('اعتماد وترحيل الفروقات'), 'check', 'id="sd-ap"') : '') + (open && can('stocktake', 'stocktake_approve') ? btn(T('إلغاء الجرد'), 'x', 'id="sd-c"', 'danger') : '');
  main().innerHTML = pageHead(T('جرد') + ' ' + s.no, sb('st', s.status) + ' · ' + esc(trScope(s.scope)) + ' · ' + esc(s.date) + (s.adj_no ? ' · ' + T('سند التسوية') + ': ' + esc(s.adj_no) : ''), acts) +
    '<div class="filters"><div class="fld grow"><input type="search" id="sd-q" placeholder="' + T('بحث في الأصناف') + '"></div><div class="fld"><label class="check"><input type="checkbox" id="sd-diff"> ' + T('الفروقات فقط') + '</label></div><div class="fld"><label class="check"><input type="checkbox" id="sd-unc"> ' + T('غير المعدود فقط') + '</label></div>' + (open ? '<div class="fld"><label class="check"><input type="checkbox" id="sd-blind"> ' + T('جرد أعمى (إخفاء رصيد النظام)') + '</label></div>' : '') + '</div><div class="card"><div class="bd flush" id="sd-tbl"></div></div><div id="sd-sum"></div>';
  const lines = s.lines;
  if (open) lines.forEach(l => { l._moved = Math.abs((l.current_qty || 0) - l.system_qty) > 1e-9; l.system_qty = l.current_qty || 0; });
  const moved = lines.filter(l => l._moved).length;
  if (moved) $('#sd-sum').insertAdjacentHTML('beforebegin', '<div class="alert warn">' + esc(T('حدثت حركات على {0} صنف بعد بدء الجرد. رصيد النظام المعروض هو الرصيد الحالي، والفروقات تُحسب عليه لحظة الاعتماد.', moved)) + '</div>');
  const diffOf = l => l.counted_qty == null ? null : l.counted_qty - l.system_qty;
  const updRow = (tr, l) => {
    const d = diffOf(l), dc = $('[data-d]', tr), vc = $('[data-dv]', tr);
    if (dc) { dc.textContent = d == null ? '—' : qty(d); dc.className = 'num ' + (d ? (d < 0 ? 'bad-ink' : 'ok-ink') : ''); }
    if (vc) vc.textContent = d == null ? '—' : money(d * l.unit_cost);
  };
  const summary = () => {
    const counted = lines.filter(l => l.counted_qty != null), diffs = counted.filter(l => Math.abs(l.counted_qty - l.system_qty) > 1e-9);
    $('#sd-sum').innerHTML = '<div class="kpis">' + kpi(T('الأصناف'), numf(lines.length)) + kpi(T('المعدود'), numf(counted.length), T('{0} غير معدود', lines.length - counted.length)) + kpi(T('أصناف بها فروقات'), numf(diffs.length), '', diffs.length ? 'warn' : 'ok') + (C ? kpi(T('صافي قيمة الفروقات'), money(diffs.reduce((a, l) => a + (l.counted_qty - l.system_qty) * l.unit_cost, 0))) : '') + '</div>';
  };
  const save = async () => { const counts = lines.filter(l => l._dirty).map(l => ({ line_id: l.id, counted_qty: l.counted_qty, note: l.note || '' })); if (!counts.length) return; counts.forEach(c => { lines.find(l => l.id === c.line_id)._dirty = false; }); try { await PUT('/api/stocktakes/' + s.id + '/counts', { counts }); } catch (e) { counts.forEach(c => { lines.find(l => l.id === c.line_id)._dirty = true; }); throw e; } };
  const autosave = debounce(async () => { const el = $('#sd-status'); if (!el) return; try { await save(); el.textContent = T('حُفظ تلقائياً') + ' ' + nowTime(); el.className = 'muted small'; } catch (e) { el.textContent = e.message; el.className = 'bad-ink small'; } }, 2000);
  const draw = () => {
    const qq = ($('#sd-q').value || '').trim().toLowerCase(), od = $('#sd-diff').checked, ou = $('#sd-unc').checked;
    const vis = lines.filter(l => (!qq || (l.part_no + ' ' + l.name + ' ' + l.location).toLowerCase().includes(qq)) && (!od || (l.counted_qty != null && Math.abs(l.counted_qty - l.system_qty) > 1e-9)) && (!ou || l.counted_qty == null));
    $('#sd-tbl').innerHTML = '<div class="table-wrap"><table class="tbl"><thead><tr><th>' + T('الموقع') + '</th><th>' + T('رقم القطعة') + '</th><th>' + T('الصنف') + '</th><th>' + T('الوحدة') + '</th>' + (blind ? '' : '<th class="num">' + T('رصيد النظام') + '</th>') + '<th>' + T('الكمية الفعلية') + '</th>' + (blind ? '' : '<th class="num">' + T('الفرق') + '</th>' + (C ? '<th class="num">' + T('قيمة الفرق') + '</th>' : '')) + '<th>' + T('ملاحظة') + '</th></tr></thead><tbody>' +
      vis.map(l => '<tr data-id="' + l.id + '"><td>' + esc(l.location) + '</td><td class="pn">' + esc(l.part_no) + '</td><td>' + esc(l.name) + '</td><td>' + esc(TD(l.unit)) + '</td>' + (blind ? '' : '<td class="num">' + qty(l.system_qty) + '</td>') +
        '<td>' + (open ? '<input class="qty-in" type="number" step="any" min="0" data-c value="' + (l.counted_qty == null ? '' : l.counted_qty) + '">' : qty(l.counted_qty)) + '</td>' + (blind ? '' : '<td class="num" data-d></td>' + (C ? '<td class="num" data-dv></td>' : '')) +
        '<td>' + (open ? '<input type="text" data-n value="' + esc(l.note || '') + '">' : esc(l.note || '')) + '</td></tr>').join('') + '</tbody></table></div>' + (vis.length ? '' : '<div class="empty-state">' + T('لا توجد بيانات') + '</div>');
    $$('#sd-tbl tr[data-id]').forEach(tr => {
      const l = lines.find(x => String(x.id) === tr.dataset.id); const c = $('[data-c]', tr), n = $('[data-n]', tr);
      updRow(tr, l);
      if (c) {
        c.addEventListener('input', () => { l.counted_qty = c.value === '' ? null : Number(c.value); l._dirty = true; updRow(tr, l); summary(); autosave(); });
        c.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); const all = $$('#sd-tbl [data-c]'); const nx = all[all.indexOf(c) + 1]; if (nx) { nx.focus(); nx.select(); } } });
      }
      if (n) n.addEventListener('input', () => { l.note = n.value; l._dirty = true; autosave(); });
    });
    summary();
  };
  $('#sd-q').oninput = debounce(draw, 200); ['#sd-diff', '#sd-unc'].forEach(x => $(x).onchange = draw);
  if ($('#sd-blind')) $('#sd-blind').onchange = () => { blind = $('#sd-blind').checked; draw(); };
  draw();
  if ($('#sd-save')) { $('#sd-save').insertAdjacentHTML('afterend', ' <span id="sd-status" class="muted small"></span>'); $('#sd-save').onclick = async () => { try { await save(); toast(T('تم حفظ الكميات')); $('#sd-status').textContent = ''; } catch (e) { toastErr(e); } }; }
  if ($('#sd-ap')) $('#sd-ap').onclick = async () => {
    const unc = lines.filter(l => l.counted_qty == null).length;
    if (!await confirmBox(T('سيتم ترحيل الفروقات بسند تسوية وتعديل الأرصدة.') + (unc ? '\n' + T('تنبيه: {0} صنف غير معدود وسيُعتبر مطابقاً.', unc) : ''), { ok: T('اعتماد') })) return;
    try { await save(); const r = await POST('/api/stocktakes/' + s.id + '/approve'); toast(T('تم الاعتماد — {0} فرق', r.adjusted)); navigate(); } catch (e) { toastErr(e); }
  };
  if ($('#sd-c')) $('#sd-c').onclick = async () => { if (!await confirmBox(T('إلغاء الجرد؟'), { danger: true })) return; try { await POST('/api/stocktakes/' + s.id + '/cancel'); navigate(); } catch (e) { toastErr(e); } };
  $('#sd-sheet').onclick = () => printDoc(T('ورقة جرد'), s.no, pInfo([[T('النطاق'), trScope(s.scope)], [T('التاريخ'), s.date]]) + pTable([{ key: 'location', label: T('الموقع') }, { key: 'part_no', label: T('رقم القطعة') }, { key: 'name', label: T('الصنف') }, { label: T('الوحدة'), get: r => TD(r.unit) }, { label: T('الكمية الفعلية'), get: () => '' }, { label: T('ملاحظة'), get: () => '' }], lines) + sigs([T('العدّاد'), T('أمين المستودع'), T('المراقب')]));
  $('#sd-var').onclick = () => { const dl = lines.filter(l => l.counted_qty != null && Math.abs(l.counted_qty - l.system_qty) > 1e-9).map(l => Object.assign({ diff: l.counted_qty - l.system_qty, dv: (l.counted_qty - l.system_qty) * l.unit_cost }, l));
    printDoc(T('تقرير فروقات الجرد'), s.no, pInfo([[T('النطاق'), trScope(s.scope)], [T('التاريخ'), s.date], [T('الحالة'), stl('st', s.status)]]) + pTable([{ key: 'location', label: T('الموقع') }, { key: 'part_no', label: T('رقم القطعة') }, { key: 'name', label: T('الصنف') }, { key: 'system_qty', label: T('رصيد النظام'), type: 'qty' }, { key: 'counted_qty', label: T('الفعلي'), type: 'qty' }, { key: 'diff', label: T('الفرق'), type: 'qty' }, { key: 'dv', label: T('قيمة الفرق'), type: 'money' }, { key: 'note', label: T('ملاحظة') }], dl, C ? { dv: dl.reduce((a, l) => a + l.dv, 0) } : null) + sigs([T('أمين المستودع'), T('المدقق'), T('المدير')])); };
}, ['stocktake', 'stocktake_approve']);

/* ================================================ الإطارات */
const EV = { register: 'تسجيل', mount: 'تركيب', dismount: 'فك', repair_send: 'إرسال للإصلاح', repair_return: 'عودة من الإصلاح', scrap: 'إتلاف', edit: 'تعديل', issue: 'صرف على آلية', reject: 'اعتراض: ليس لهذه الآلية', unissue: 'إرجاع قبل التركيب' };
route('/tires', async (q) => {
  let tab = q.tab || 'map';
  const canU = can('units_view', 'units_manage');
  const sec = can('items_view') ? await GET('/api/sections/tires') : null;
  const life = canU ? await GET('/api/tires/life') : null;
  const s = sec && sec.units_summary ? sec.units_summary : { in_stock: 0, mounted: 0, in_repair: 0, scrapped: 0 };
  let h = pageHead(T('الإطارات'), T('سجل كل إطار برقمه التسلسلي: المقاس، النوع، سنة الصنع، التركيب والفك بعداد ساعات الآلية'),
    (can('issue_create') ? btn(T('صرف إطار مسجّل (مُصلَّح / مستعمل)'), 'out', 'id="t-yard"', 'primary') : '') +
    (can('units_manage') ? btn(T('تسجيل إطارات جديدة من المستودع'), 'plus', 'id="t-new"', can('issue_create') ? '' : 'primary') + btn(T('تسجيل إطار مركّب سابقاً'), 'plus', 'id="t-old"') + btn(T('استيراد شيت الإطارات'), 'up', 'id="t-imp"') : ''));
  h += '<div class="kpis">' + (sec ? kpi(T('إطارات جديدة بالمستودع (رصيد)'), qty(sec.kpis.qty)) : '') + kpi(T('مركّبة على الآليات'), numf(s.mounted), '', 'ok') + kpi(T('في المستودع (مسجلة)'), numf(s.in_stock)) + kpi(T('في الإصلاح'), numf(s.in_repair), '', s.in_repair ? 'warn' : '') + kpi(T('أُتلفت'), numf(s.scrapped)) + '</div>';
  const pend = (canU || can('issue_create')) ? await GET('/api/tires/pending').catch(() => null) : null;
  const np = pend ? pend.rows.length : 0;
  if (!q.tab && np && can('units_manage')) tab = 'pending';
  const tabs = [['pending', 'بانتظار التركيب'], ['map', 'خريطة الإطارات'], ['report', 'التقرير'], ['needs', 'الاحتياج حسب المقاس'], ['mounted', 'المركّبة حالياً'], ['stock', 'في المستودع والإصلاح'], ['life', 'عمر الإطارات وتكلفة الساعة'], ['all', 'السجل الكامل'], ['items', 'أرصدة الإطارات الجديدة']];
  h += '<div class="tabs" id="t-tabs">' + tabs.map(t => '<button data-t="' + t[0] + '" class="' + (t[0] === tab ? 'on' : '') + '">' + T(t[1]) + (t[0] === 'pending' && np ? ' ' + badge(String(np), pend.late || pend.rejected ? 'bad' : 'warn') : '') + '</button>').join('') + '</div><div id="t-body"></div>';
  main().innerHTML = h;
  const ucols = [{ key: 'serial_no', label: 'S/N', cls: 'pn' }, { key: 'size', label: T('المقاس') }, { key: 'brand', label: T('النوع / الماركة') }, { key: 'mfg_year', label: T('سنة الصنع') }, { label: T('الحالة'), html: r => sb('unit', r.status), xget: r => stl('unit', r.status) }, { label: T('الوضع'), html: r => sb('cond', r.condition), xget: r => stl('cond', r.condition) },
    { key: 'machine_code', label: T('الآلية') }, { label: T('الموقع'), get: r => TD(r.position) }, { key: 'mount_date', label: T('تاريخ التركيب') }, { key: 'mount_hour_meter', label: T('عداد التركيب'), type: 'num' }, { key: 'life_hours', label: T('ساعات العمل'), type: 'num' }, { key: 'cost', label: T('التكلفة'), type: 'money' }, { key: 'cost_per_hour', label: T('تكلفة الساعة'), type: 'money' }];
  const body = async t => {
    const el = $('#t-body'); el.innerHTML = loading();
    if (t === 'pending' && pend) return tyrePending(el, () => go('#/tires?tab=pending&r=' + Date.now()));
    if (t === 'report' && canU) return tyreReport(el);
    if (t === 'map' && canU) return tiresMap(el, q.cls);
    if (t === 'needs' && canU) return tiresNeeds(el);
    if (t === 'mounted' && life) {
      const by = {}; life.mounted.forEach(u => (by[u.machine_code] = by[u.machine_code] || []).push(u));
      el.innerHTML = Object.keys(by).length ? Object.keys(by).sort().map(code => card(code + (by[code][0].machine_plate ? ' — ' + by[code][0].machine_plate : ''), '<div class="pos-grid">' + by[code].map(u => '<a class="pos-card" href="#/units/' + u.id + '"><div class="mini">' + esc(TD(u.position)) + '</div><div class="pn ltr">' + esc(u.serial_no) + '</div><div>' + esc(u.size + ' · ' + u.brand) + (u.mfg_year ? ' · ' + esc(u.mfg_year) : '') + '</div><div class="mini">' + T('ركّب') + ' ' + esc(u.mount_date) + ' @ ' + numf(u.mount_hour_meter) + ' — ' + T('يعمل منذ {0} ساعة', numf(u.running_hours)) + '</div></a>').join('') + '</div>')).join('') : '<div class="empty-state">' + T('لا توجد إطارات مركبة مسجلة') + '</div>';
    } else if (t === 'stock' && canU) {
      const rows = (await GET('/api/units' + qs({ kind: 'tire', limit: 2000 }))).filter(r => r.status === 'in_stock' || r.status === 'in_repair');
      el.innerHTML = card('', '<div id="t-tb"></div>', '', true); renderTable($('#t-tb'), ucols, rows, { onRow: r => go('#/units/' + r.id) });
    } else if (t === 'life' && life) {
      el.innerHTML = card(T('متوسط العمر وتكلفة الساعة حسب النوع والمقاس'), '<div id="t-lf"></div>', '', true) + card(T('ساعات العمل لكل إطار'), barList(life.rows.filter(r => r.life_hours).sort((a, b) => b.life_hours - a.life_hours).slice(0, 25).map(r => ({ label: r.serial_no, sub: r.brand + ' ' + r.size, value: r.life_hours, href: '#/units/' + r.id })), { fmt: v => numf(v) + ' ' + T('ساعة') }));
      renderTable($('#t-lf'), [{ key: 'brand', label: T('النوع / الماركة') }, { key: 'size', label: T('المقاس') }, { key: 'count', label: T('العدد'), type: 'num' }, { key: 'mounted', label: T('مركّب حالياً'), type: 'num' }, { key: 'scrapped', label: T('أُتلف'), type: 'num' }, { key: 'hours', label: T('مجموع ساعات العمل'), type: 'num' }, { key: 'avg_life_scrapped', label: T('متوسط عمر التالف (ساعة)'), type: 'num' }, { key: 'cost', label: T('مجموع التكلفة'), type: 'money' }, { key: 'cost_per_hour', label: T('تكلفة الساعة'), type: 'money' }], life.by_type);
    } else if (t === 'all' && life) {
      el.innerHTML = card('', '<div id="t-all"></div>', can('export') ? btn('Excel', 'dl', 'id="t-x"', 'sm') : '', true); renderTable($('#t-all'), ucols, life.rows, { onRow: r => go('#/units/' + r.id) });
      if ($('#t-x')) $('#t-x').onclick = () => exportRows(T('سجل الإطارات'), todayStr(), ucols, life.rows);
    } else if (t === 'items' && sec) {
      el.innerHTML = card('', '<div id="t-it"></div>', '', true); renderTable($('#t-it'), [{ key: 'part_no', label: T('رقم الصنف'), cls: 'pn' }, { label: T('الصنف'), get: r => itemName(r) }, { key: 'qty', label: T('الرصيد'), type: 'qty' }, { key: 'min_qty', label: T('حد الطلب'), type: 'qty' }, { key: 'avg_cost', label: T('متوسط التكلفة'), type: 'money' }, { key: 'location', label: T('الموقع') }], sec.items, { onRow: r => go('#/items/' + r.id) });
    } else el.innerHTML = '<div class="empty-state">' + T('ليست لديك صلاحية لعرض هذا القسم') + '</div>';
  };
  $$('#t-tabs button').forEach(b => b.onclick = () => { $$('#t-tabs button').forEach(x => x.classList.toggle('on', x === b)); body(b.dataset.t); });
  if ($('#t-new')) $('#t-new').onclick = () => registerUnits('tire', 'new', sec ? sec.items : []);
  if ($('#t-old')) $('#t-old').onclick = () => registerUnits('tire', 'other', sec ? sec.items : []);
  if ($('#t-imp')) $('#t-imp').onclick = () => tiresImport();
  if ($('#t-yard')) $('#t-yard').onclick = () => tyreYardModal(() => go('#/tires?tab=pending&r=' + Date.now()));
  await body(tab);
}, ['items_view', 'units_view', 'issue_create']);

async function registerUnits(kind, origin, tireItems) {
  const tire = kind === 'tire';
  const fields = [];
  if (tire) {
    fields.push({ key: 'item_id', label: T('صنف الإطار (المقاس)'), type: 'select', required: origin === 'new', options: [{ v: '', l: '—' }].concat((tireItems || []).map(i => ({ v: i.id, l: i.part_no + ' — ' + itemName(i) + ' (' + T('الرصيد') + ' ' + qty(i.qty) + ')' }))) },
      { key: 'size', label: T('المقاس'), required: true, ph: '27.00R49', ltr: true }, { key: 'brand', label: T('النوع / الماركة / النقشة'), required: true, list: ['Michelin XDR2', 'Bridgestone VRLS', 'Goodyear RL-4H', 'Triangle', 'Techking'] },
      { key: 'mfg_year', label: T('سنة الصنع (أو DOT)') }, { key: 'serials', label: T('الأرقام التسلسلية S/N (رقم في كل سطر)'), type: 'textarea', required: true, span: 'all' });
  } else {
    fields.push({ key: 'part_no', label: T('رقم القطعة'), ltr: true }, { key: 'description', label: T('وصف القطعة'), required: true }, { key: 'serials', label: T('الرقم التسلسلي S/N (اختياري، رقم في كل سطر)'), type: 'textarea', span: 'all' },
      { key: 'machine_code', label: T('فُكّت من الآلية (رقمها)'), ltr: true }, { key: 'hour_meter', label: T('عداد الآلية عند الفك'), type: 'number' }, { key: 'date', label: T('تاريخ الفك'), type: 'date', def: todayStr() },
      { key: 'reason', label: T('سبب الفك'), span: 'all' }, { key: 'person', label: T('سلّمها (الفني)') }, { key: 'condition', label: T('حالتها'), type: 'select', options: [{ v: 'repair', l: T('تحتاج إصلاح') }, { v: 'good', l: T('صالحة للاستخدام') }, { v: 'scrap', l: T('تالفة / خردة') }] }, { key: 'location', label: T('مكان حفظها') });
  }
  fields.push({ key: 'notes', label: T('ملاحظات'), span: 'all' });
  const r = await formModal({ title: tire ? (origin === 'new' ? T('تسجيل إطارات جديدة من المستودع') : T('تسجيل إطار مركّب سابقاً أو من مصدر آخر')) : T('تسجيل قطعة مستعملة'), size: 'wide', fields,
    intro: tire && origin === 'new' ? '<div class="alert info">' + T('يُسجل الرقم التسلسلي لإطارات موجودة في رصيد المستودع. عند تركيبها على آلية يُنشأ سند صرف تلقائياً وتُحمّل تكلفتها على الآلية.') + '</div>' : '',
    onSubmit: async d => {
      const body = Object.assign({}, d, { kind, origin: tire ? origin : 'used', serials: (d.serials || '').split(/\n|,|،/).map(x => x.trim()).filter(Boolean) });
      if (!tire && !body.serials.length) body.serials = [''];
      if (d.machine_code) { const m = (await GET('/api/machines' + qs({ q: d.machine_code }))).find(x => x.code.toUpperCase() === d.machine_code.toUpperCase() || (x.plate_no || '') === d.machine_code) || null; if (!m) throw new Error(T('الآلية غير موجودة')); body.machine_id = m.id; }
      return POST('/api/units', body);
    } });
  if (r) { toast(T('تم التسجيل: {0}', r.created.map(x => x.no).join('، '))); navigate(); }
}

/* ================================================ القطع المستعملة */
route('/used', async (q) => {
  const rows = await GET('/api/units' + qs({ kind: 'part', limit: 3000 }));
  main().innerHTML = pageHead(T('القطع المستعملة'), T('القطع المفكوكة من الآليات: مصدرها وحالتها وإصلاحها وإعادة تركيبها'), can('units_manage') ? btn(T('تسجيل قطعة مستعملة'), 'plus', 'id="u-add"', 'primary') : '') +
    '<div class="chips" id="u-ch" style="margin-bottom:10px">' + [['active', 'الحالية'], ['in_stock', 'في المستودع'], ['in_repair', 'في الإصلاح'], ['mounted', 'مركّبة'], ['scrapped', 'أُتلفت'], ['', 'الكل']].map((c, i) => '<button class="chip' + (i === 0 ? ' on' : '') + '" data-s="' + c[0] + '">' + T(c[1]) + '</button>').join('') + '</div><div class="card"><div class="bd flush" id="u-tbl"></div></div>';
  const cols = [{ key: 'no', label: T('رقم السجل'), cls: 'pn' }, { key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'description', label: T('الوصف') }, { key: 'serial_no', label: 'S/N', cls: 'pn' }, { key: 'source_machine', label: T('فُكّت من') }, { key: 'reg_date', label: T('التاريخ') }, { key: 'reg_reason', label: T('السبب') },
    { label: T('الحالة'), html: r => sb('unit', r.status) }, { label: T('الوضع'), html: r => sb('cond', r.condition) }, { key: 'machine_code', label: T('مركّبة على') }, { key: 'repair_cost', label: T('تكلفة الإصلاحات'), type: 'money' }];
  const draw = s => renderTable($('#u-tbl'), cols, rows.filter(r => !s || (s === 'active' ? r.status !== 'scrapped' : r.status === s)), { onRow: r => go('#/units/' + r.id) });
  $$('#u-ch .chip').forEach(c => c.onclick = () => { $$('#u-ch .chip').forEach(x => x.classList.toggle('on', x === c)); draw(c.dataset.s); });
  if ($('#u-add')) $('#u-add').onclick = () => registerUnits('part', 'used');
  draw('active');
}, ['units_view', 'units_manage']);

/* ================================================ الإصلاحات وجودتها */
route('/repairs', async (q) => {
  const r = await GET('/api/repairs'); const C = COSTS(), today = todayStr();
  const late = x => x.status === 'open' && ((x.expected_date && x.expected_date < today) || daysSince(x.date) > 30);
  main().innerHTML = pageHead(T('الإصلاحات'), T('القطع والإطارات المرسلة للإصلاح: الآلية، تاريخ الإرسال والعودة، الفاتورة، عداد الساعات، والملاحظات'),
    (can('master_data') ? btn(T('إضافة جهة إصلاح'), 'plus', 'data-go="#/master?tab=suppliers&kind=repair&add=1"') : '') +
    (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="r-x"') : '') + btn(T('طباعة'), 'print', 'id="r-p"')) +
    '<div class="kpis">' + kpi(T('في الإصلاح الآن'), numf(r.open), '', r.open ? 'warn' : '') + kpi(T('متأخرة'), numf(r.rows.filter(late).length), T('تجاوزت الموعد المتوقع أو أكثر من 30 يوماً'), r.rows.some(late) ? 'bad' : 'ok') +
    kpi(T('عادت مُصلّحة'), numf(r.rows.filter(x => x.status === 'returned').length)) + (C ? kpi(T('إجمالي تكاليف الإصلاح'), money(r.total_cost)) : '') + '</div>' +
    '<div class="filters card" style="padding:10px 14px;align-items:center"><div class="fld grow"><input type="search" id="r-q" value="' + esc(q.q || '') + '" placeholder="' + T('ابحث: اسم القطعة، رقمها، الرقم التسلسلي، الآلية، الورشة، الفاتورة، الملاحظات') + '"></div>' +
    '<div class="chips" id="r-ch">' + [['', 'الكل'], ['open', 'في الإصلاح'], ['late', 'متأخرة'], ['returned', 'عادت مُصلّحة'], ['failed', 'غير قابلة للإصلاح']].map(c => '<button class="chip' + ((q.status || '') === c[0] ? ' on' : '') + '" data-s="' + c[0] + '">' + T(c[1]) + '</button>').join('') + '</div></div>' +
    card(T('سجل الإصلاحات'), '<div id="r-cnt" class="tbl-hint"></div><div id="r-tbl"></div>', '', true) +
    card(T('جودة الإصلاح حسب الورشة'), '<div id="r-v"></div>', '', true);
  renderTable($('#r-v'), [{ key: 'vendor', label: T('الورشة / المورد') }, { key: 'count', label: T('عدد الإصلاحات'), type: 'num' }, { key: 'returned', label: T('عادت مُصلّحة'), type: 'num' }, { key: 'failed', label: T('غير قابلة للإصلاح'), type: 'num' }, { key: 'ended', label: T('تعطلت بعد الإصلاح'), type: 'num' }, { key: 'avg_life', label: T('متوسط العمر بعد الإصلاح (ساعة)'), type: 'num' }, { key: 'running', label: T('ما زالت تعمل'), type: 'num' }, { key: 'cost', label: T('التكلفة'), type: 'money' }], r.by_vendor);
  const name = x => x.kind === 'tire' ? [T('إطار'), x.size, x.brand].filter(Boolean).join(' ') : (x.description || x.part_no || x.unit_no);
  const num = x => [x.part_no && x.kind !== 'tire' ? x.part_no : '', x.serial_no ? 'S/N ' + x.serial_no : ''].filter(Boolean).join(' · ') || x.unit_no || '';
  const hm = x => [x.source_hm != null ? T('عند الفك') + ' ' + numf(x.source_hm) : '', x.install_hm != null ? T('عند التركيب') + ' ' + numf(x.install_hm) : ''].filter(Boolean).join(' / ');
  const ret = x => x.status === 'open' ? (daysSince(x.date) ? T('لم تعد — منذ {0}', daysPhrase(daysSince(x.date))) : T('أُرسلت اليوم')) : (x.return_date || '—');
  const inv = x => [x.invoice_no, C && x.cost ? money(x.cost) : ''].filter(Boolean).join(' — ');
  const life = x => x.life_hours == null ? (x.life_state === 'not_installed' ? T('لم تُركّب بعد') : '') : numf(x.life_hours) + ' ' + T('ساعة') + (x.life_state === 'running' ? ' (' + T('ما زالت تعمل') + ')' : '');
  const cols = [{ label: T('اسم المادة'), html: x => '<b>' + esc(name(x)) + '</b>', xget: name }, { label: T('الرقم'), get: num, cls: 'pn' }, { key: 'source_machine', label: T('الآلية'), cls: 'pn' },
    { key: 'vendor_name', label: T('جهة الإصلاح') }, { key: 'date', label: T('تاريخ الإرسال') },
    { label: T('تاريخ العودة'), cls: 'nw', html: x => x.status === 'open' ? '<span class="' + (late(x) ? 'bad-ink' : 'warn-ink') + '">' + esc(ret(x)) + '</span>' + (x.expected_date ? '<div class="mini">' + T('المتوقع') + ' ' + esc(x.expected_date) + '</div>' : '') : esc(ret(x)), xget: ret },
    { label: T('الحالة'), html: x => sb('rep', x.status), xget: x => stl('rep', x.status) },
    { label: T('الفاتورة'), html: x => x.awaiting_invoice ? badge(T('بانتظار الفاتورة'), 'warn') + (can('units_manage') ? ' <button class="btn sm" data-ri="' + x.id + '">' + T('إدخال الفاتورة') + '</button>' : '') : esc(x.invoice_no || '') + (C && x.cost ? '<div class="mini">' + money(x.cost) + '</div>' : ''), xget: x => x.awaiting_invoice ? T('بانتظار الفاتورة') : inv(x) },
    { label: T('عداد الساعات'), get: hm }, { label: T('ملاحظات'), get: x => [trErr(x.reason || ''), trErr(x.notes || '')].filter(Boolean).join(' — ') },
    { label: T('إنجاز العمل'), html: x => x.wc_id ? '<a class="pn" href="#/wc/' + x.wc_id + '">' + esc(x.wc_no) + '</a>' : (x.status === 'returned' && can('units_manage') ? '<a class="btn sm" href="#/wc/new?repair=' + x.id + '">' + T('تسجيل إنجاز') + '</a>' : ''), xget: x => x.wc_no || '' },
    { label: '', html: x => x.status === 'open' && can('units_manage') ? '<button class="btn sm primary" data-rc="' + x.id + '">' + T('استلام') + '</button>' : '', export: false }];
  const xcols = cols.filter(c => c.export !== false).concat([{ key: 'ref_no', label: T('رقم الإصلاح') }, { key: 'job_no', label: T('رقم إنجاز العمل') }, { key: 'install_machine', label: T('رُكّبت على') }, { key: 'fail_hm', label: T('عداد العطل التالي'), type: 'num' }, { label: T('عمر الإصلاح'), get: life }]);
  const norm_ = v => String(v || '').toLowerCase();
  let st = q.status || '', shown = [];
  const draw = () => {
    const t = norm_($('#r-q').value.trim());
    shown = r.rows.filter(x => (!st || (st === 'late' ? late(x) : x.status === st)) && (!t || [name(x), x.part_no, x.serial_no, x.unit_no, x.source_machine, x.install_machine, x.vendor_name, x.invoice_no, x.job_no, x.ref_no, x.notes, x.reason].some(v => norm_(v).includes(t))));
    $('#r-cnt').textContent = T('{0} إصلاح', shown.length) + ' — ' + T('اضغط على الصف لفتح سجل القطعة');
    renderTable($('#r-tbl'), cols, shown, { onRow: x => go('#/units/' + x.unit_id), rowClass: x => late(x) ? 'low' : '', empty: T('لا توجد إصلاحات مطابقة') });
    $$('[data-rc]').forEach(b => b.onclick = () => receiveRepair(r.rows.find(x => String(x.id) === b.dataset.rc)));
    $$('[data-ri]').forEach(b => b.onclick = e => { e.stopPropagation(); repairInvoiceModal(r.rows.find(x => String(x.id) === b.dataset.ri)); });
  };
  $$('#r-ch .chip').forEach(c => c.onclick = () => { st = c.dataset.s; $$('#r-ch .chip').forEach(x => x.classList.toggle('on', x === c)); draw(); });
  $('#r-q').oninput = debounce(draw, 150);
  if ($('#r-x')) $('#r-x').onclick = () => exportRows(T('سجل الإصلاحات'), todayStr(), xcols, shown);
  $('#r-p').onclick = () => printDoc(T('سجل الإصلاحات'), todayStr(), pTable(cols.filter(c => c.export !== false), shown));
  draw();
}, ['units_view', 'units_manage']);
async function receiveRepair(rep) {
  const C = COSTS();
  const res = await formModal({ title: T('استلام من الإصلاح') + ' — ' + rep.ref_no, fields: [
    { key: 'result', label: T('النتيجة'), type: 'select', options: [{ v: 'returned', l: T('عادت مُصلّحة') }, { v: 'failed', l: T('غير قابلة للإصلاح') }] }, { key: 'date', label: T('تاريخ العودة'), type: 'date', def: todayStr() },
    { key: 'job_no', label: T('رقم إنجاز العمل'), def: rep.job_no, ltr: true }, { key: 'awaiting_invoice', label: T('الفاتورة لم تصل بعد — تُدخل لاحقاً'), type: 'checkbox' }, { key: 'invoice_no', label: T('رقم الفاتورة'), ltr: true },
    { key: 'cost', label: T('تكلفة الإصلاح'), type: 'number', hidden: !C, def: 0 }, { key: 'warranty', label: T('الكفالة') }, { key: 'notes', label: T('ملاحظات'), span: 'all' }],
    intro: '<div class="alert info">' + T('إذا أُدخل رقم الفاتورة والتكلفة ومورد معرّف تُسجل الفاتورة تلقائياً للمتابعة. تكلفة الإصلاح تُحمّل على الآلية التي تُركّب عليها القطعة لاحقاً.') + '</div>',
    onSubmit: d => POST('/api/repairs/' + rep.id + '/receive', d).then(r => Object.assign({ _result: d.result }, r)) });
  if (!res) return;
  toast(T('تم'));
  if (res._result === 'returned' && can('units_manage') && await confirmBox(T('عادت القطعة من الإصلاح. هل تريد تسجيل «إنجاز عمل إصلاح مواد» لها الآن؟ يُعبّأ النموذج تلقائياً.'), { ok: T('تسجيل إنجاز العمل') })) go('#/wc/new?repair=' + rep.id); else navigate();
}

/* ================================================ تفاصيل قطعة / إطار */
route('/units/:id', async (q, id) => {
  const u = await GET('/api/units/' + id); const tire = u.kind === 'tire'; const M = can('units_manage');
  const acts = [];
  const okCond = !['repair', 'scrap'].includes(u.condition);
  if (tire && can('issue_create') && u.status === 'in_stock' && okCond) acts.push(btn(T('صرف على آلية'), 'out', 'id="u-issue"', 'primary'));
  if (!tire && M && u.status === 'in_stock' && okCond) acts.push(btn(T('تركيب على آلية'), 'in', 'id="u-mount"', 'primary'));
  if (tire && M && u.status === 'issued') acts.push(btn(T('تأكيد التركيب'), 'check', 'id="u-fit"', 'primary') + btn(T('ليس لهذه الآلية'), 'x', 'id="u-rej"'));
  if (tire && can('issue_create', 'return_create') && u.status === 'issued') acts.push(btn(T('إرجاع للمستودع'), 'ret', 'id="u-un"'));
  if (tire && M && u.status === 'mounted') acts.push(btn(T('نقل / تبديل موقع'), 'recycle', 'id="u-tr"'));
  if (M && u.status === 'mounted') acts.push(btn(T('فك من الآلية'), 'out', 'id="u-dis"', 'primary'));
  if (M && u.status === 'in_stock' && u.condition !== 'scrap') acts.push(btn(T('إرسال للإصلاح'), 'wrench', 'id="u-rep"'));
  const openRep = u.events.find(e => e.type === 'repair_send' && e.status === 'open');
  if (M && openRep) acts.push(btn(T('استلام من الإصلاح'), 'check', 'id="u-recv"', 'primary'));
  if (M && u.status === 'in_stock') acts.push(btn(T('إتلاف'), 'x', 'id="u-scrap"', 'danger'));
  if (M) acts.push(btn(T('تعديل'), 'edit', 'id="u-edit"'));
  let h = pageHead((tire ? T('إطار') : T('قطعة مستعملة')) + ' ' + (u.serial_no || u.no), sb('unit', u.status) + ' ' + sb('cond', u.condition) + ' · ' + esc(u.no), acts.join(''));
  h += '<div class="kpis">' + kpi(T('ساعات العمل الكلية'), numf(u.life_hours), u.running_hours != null ? T('منها {0} في التركيب الحالي', numf(u.running_hours)) : '') + (COSTS() ? kpi(T('التكلفة'), money(u.cost)) + kpi(T('تكاليف الإصلاحات'), money(u.repair_cost)) + (u.pending_charge > 0 ? kpi(T('تكلفة إصلاح تُحمّل عند التركيب'), money(u.pending_charge), '', 'warn') : '') : '') + '</div>';
  h += card('', infoGrid([[T('رقم السجل'), u.no], ['S/N', u.serial_no], tire && [T('المقاس'), u.size], [T('النوع / الماركة'), u.brand], tire && [T('المواصفة'), u.spec], tire && [T('سنة الصنع'), u.mfg_year], [T('رقم القطعة'), u.part_no], [T('الوصف'), u.description], [T('الآلية الحالية'), u.machine_code ? u.machine_code + (u.position ? ' — ' + TD(u.position) : '') : ''], [T('تاريخ التركيب'), u.mount_date], [T('عداد التركيب'), u.mount_hour_meter != null ? numf(u.mount_hour_meter) : ''], [T('المكان'), u.location], [T('ملاحظات'), u.notes]].filter(Boolean)));
  if (tire) h += '<div id="u-depth"></div>';
  h += card(T('سجل الأحداث'), '<div id="u-ev"></div>', '', true) + card(T('المرفقات'), '<div id="u-att"></div>');
  main().innerHTML = h;
  if (tire && typeof tireDepthCard === 'function') tireDepthCard(u).catch(() => { });
  renderTable($('#u-ev'), [{ key: 'date', label: T('التاريخ') }, { label: T('الحدث'), get: e => T(EV[e.type] || e.type) }, { key: 'ref_no', label: T('المرجع'), cls: 'pn' }, { key: 'machine_code', label: T('الآلية') }, { label: T('الموقع'), get: e => TD(e.position) }, { key: 'hour_meter', label: T('العداد'), type: 'num' }, { key: 'hours', label: T('ساعات العمل'), type: 'num' },
    { key: 'vendor_name', label: T('الورشة') }, { key: 'job_no', label: T('رقم إنجاز العمل') }, { key: 'invoice_no', label: T('رقم الفاتورة') }, { key: 'cost', label: T('التكلفة'), type: 'money' }, { label: T('السبب / ملاحظة'), get: e => [TD(e.reason), trErr(e.notes)].filter(Boolean).join(' — ') }, { key: 'person', label: T('الفني') }, { key: 'voucher_no', label: T('السند') }, { key: 'user_name', label: T('بواسطة') }], u.events);
  attachmentsBox($('#u-att'), 'unit', u.id, M);
  const reload = () => navigate();
  const pendRow = async () => ((await GET('/api/tires/pending' + qs({ machine_id: u.machine_id }))).rows.map(r => r).find(r => r.id === u.id) || null);
  if ($('#u-issue')) $('#u-issue').onclick = async () => { const y = (await GET('/api/tires/yard' + qs({ q: u.serial_no }))).find(r => r.id === u.id); if (y) tyreYardModal(reload, y); };
  if ($('#u-fit')) $('#u-fit').onclick = async () => { const p = await GET('/api/tires/pending' + qs({ machine_id: u.machine_id })); const r = p.rows.find(x => x.id === u.id); if (r) tyreFitModal(Object.assign(r, { _reasons: p.fit_reasons }), reload); };
  if ($('#u-rej')) $('#u-rej').onclick = async () => { const r = await pendRow(); if (r) tyreRejectModal(r, reload); };
  if ($('#u-un')) $('#u-un').onclick = async () => { const r = await pendRow(); if (r) tyreUnissue(r, reload); };
  if ($('#u-tr')) $('#u-tr').onclick = () => tyreTransferModal(u, reload);
  if ($('#u-mount')) $('#u-mount').onclick = async () => {
    const r = await formModal({ title: T('تركيب على آلية'), fields: [{ key: 'machine', label: T('الآلية (رقمها أو لوحتها)'), required: true, ltr: true }, tire && { key: 'position', label: T('موقع الإطار'), required: true, type: 'select', options: [{ v: '', l: '—' }].concat((App.meta.tire_positions || []).map(x => ({ v: x, l: TD(x) }))) }, { key: 'hour_meter', label: T('عداد ساعات الآلية عند التركيب'), type: 'number', required: true }, { key: 'date', label: T('التاريخ'), type: 'date', def: todayStr() }, { key: 'person', label: T('الفني') }, { key: 'notes', label: T('ملاحظات'), span: 'all' }].filter(Boolean),
      intro: u.never_mounted && u.origin === 'new' && u.item_id ? '<div class="alert info">' + T('إطار جديد: سيُنشأ سند صرف تلقائياً ويُحمّل سعره على الآلية.') + '</div>' : (u.pending_charge > 0 ? '<div class="alert warn">' + T('ستُحمّل تكلفة الإصلاح {0} على الآلية.', money(u.pending_charge)) + '</div>' : ''),
      onSubmit: async d => { const m = (await GET('/api/machines' + qs({ q: d.machine }))).find(x => x.code.toUpperCase() === d.machine.toUpperCase() || x.plate_no === d.machine); if (!m) throw new Error(T('الآلية غير موجودة')); return POST('/api/units/' + u.id + '/mount', Object.assign(d, { machine_id: m.id })); } });
    if (r) { toast(T('تم التركيب')); reload(); }
  };
  if ($('#u-dis')) $('#u-dis').onclick = async () => { const r = await formModal({ title: T('فك من الآلية') + ' ' + (u.machine_code || ''), fields: [{ key: 'hour_meter', label: T('عداد ساعات الآلية عند الفك'), type: 'number', required: true }, { key: 'date', label: T('التاريخ'), type: 'date', def: todayStr() }, { key: 'reason', label: T('سبب الفك'), required: true, list: (App.meta.dismount_reasons || []).map(TD), span: 'all' }, tire && { key: 'depth', label: T('عمق المداس عند الفك (ملم)'), type: 'number' }, { key: 'condition', label: T('حالتها بعد الفك'), type: 'select', options: [{ v: 'good', l: T('صالحة للاستخدام') }, { v: 'repair', l: T('تحتاج إصلاح') }, { v: 'scrap', l: T('تالفة / خردة') }] }, { key: 'person', label: T('الفني') }, { key: 'location', label: T('مكان الحفظ') }, { key: 'notes', label: T('ملاحظات'), span: 'all' }].filter(Boolean), onSubmit: d => POST('/api/units/' + u.id + '/dismount', d) }); if (r) { toast(T('تم الفك — ساعات العمل: {0}', numf(r.hours))); reload(); } };
  if ($('#u-rep')) $('#u-rep').onclick = async () => { const sups = (await GET('/api/suppliers')).sort((a, b) => (a.kind === 'supplier') - (b.kind === 'supplier') || String(a.name).localeCompare(String(b.name))); const r = await formModal({ title: T('إرسال للإصلاح'), fields: [{ key: 'supplier_id', label: T('جهة الإصلاح / الورشة'), type: 'select', options: [{ v: '', l: '—' }].concat(sups.map(s => ({ v: s.id, l: s.name + (s.kind && s.kind !== 'supplier' ? ' — ' + T('جهة إصلاح') : '') }))) }, { key: 'vendor_name', label: T('أو اسم ورشة غير مسجلة') }, { key: 'date', label: T('تاريخ الإرسال'), type: 'date', def: todayStr() }, { key: 'expected_date', label: T('تاريخ العودة المتوقع'), type: 'date' }, { key: 'reason', label: T('المطلوب إصلاحه'), required: true, span: 'all' }, { key: 'job_no', label: T('رقم إنجاز العمل (إن وُجد)'), ltr: true }, { key: 'notes', label: T('ملاحظات'), span: 'all' }], onSubmit: d => POST('/api/units/' + u.id + '/repair', d) }); if (r) { toast(T('تم الإرسال — {0}', r.ref_no)); reload(); } };
  if ($('#u-recv')) $('#u-recv').onclick = () => receiveRepair(Object.assign({}, openRep));
  if ($('#u-scrap')) $('#u-scrap').onclick = async () => { const r = await confirmBox(T('إتلاف القطعة؟'), { input: T('سبب الإتلاف'), danger: true }); if (!r) return; try { await POST('/api/units/' + u.id + '/scrap', { reason: r }); reload(); } catch (e) { toastErr(e); } };
  if ($('#u-edit')) $('#u-edit').onclick = async () => { const r = await formModal({ title: T('تعديل'), fields: [{ key: 'serial_no', label: 'S/N', ltr: true }, tire && { key: 'size', label: T('المقاس'), ltr: true }, { key: 'brand', label: T('النوع / الماركة') }, tire && { key: 'spec', label: T('المواصفة'), ltr: true }, tire && { key: 'mfg_year', label: T('سنة الصنع') }, { key: 'description', label: T('الوصف') }, { key: 'location', label: T('المكان') }, u.status === 'in_stock' && { key: 'condition', label: T('الوضع'), type: 'select', options: [{ v: 'good', l: T('صالحة للاستخدام') }, { v: 'repair', l: T('تحتاج إصلاح') }, { v: 'scrap', l: T('تالفة / خردة') }] }, { key: 'notes', label: T('ملاحظات'), span: 'all' }].filter(Boolean), values: u, onSubmit: d => PUT('/api/units/' + u.id, d) }); if (r) reload(); };
}, ['units_view', 'units_manage']);

/* ================================================ الصرف لجهات خارجية */
route('/external', async (q) => {
  let last = null;
  const draw = async () => {
    const pv = periodVal(), party = $('#ex-party').value;
    const r = last = await GET('/api/reports/external' + qs(Object.assign({}, pv, { party })));
    r.pv = pv; r.party = party;
    const sel = $('#ex-party'); if (sel.options.length <= 1) { r.parties.forEach(n => { const o = document.createElement('option'); o.value = o.textContent = n; sel.appendChild(o); }); if (q.party) sel.value = q.party; }
    $('#ex-k').innerHTML = capNote(r) + '<div class="kpis">' + (COSTS() ? kpi(T('قيمة المواد المصروفة لجهات خارجية'), money(r.total)) : '') + kpi(T('عدد السندات'), numf(r.truncated ? r.by_party.reduce((a, x) => a + x.vouchers, 0) : new Set(r.rows.map(x => x.voucher_id)).size)) + kpi(T('عدد الأسطر'), numf(r.truncated ? r.row_count : r.rows.length)) + '</div>';
    renderTable($('#ex-p'), [{ key: 'name', label: T('الجهة') }, { label: T('النوع'), get: x => T(PARTY[x.kind] || '') }, { key: 'vouchers', label: T('عدد السندات'), type: 'num' }, { key: 'total', label: T('القيمة'), type: 'money' }], r.by_party,
      { onRow: x => { $('#ex-party').value = x.name; draw(); } });
    const cols = [{ key: 'date', label: T('التاريخ') }, { key: 'no', label: T('السند'), cls: 'pn' }, { label: T('نوع الجهة'), get: x => T(PARTY[x.party_kind] || '') }, { key: 'party_name', label: T('الجهة') }, { key: 'ext_machine', label: T('آلية الجهة') }, { key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { key: 'name', label: T('الصنف') }, { key: 'qty', label: T('الكمية'), type: 'qty' }, { key: 'unit_cost', label: T('سعر الوحدة'), type: 'money' }, { key: 'total', label: T('القيمة'), type: 'money' }, { key: 'receiver_name', label: T('المستلم') }];
    renderTable($('#ex-t'), cols, r.rows, { onRow: x => go('#/vouchers/' + x.voucher_id) });
    $('#ex-x') && ($('#ex-x').onclick = () => exportRows(T('كشف الصرف لجهات خارجية') + (party ? ' — ' + party : ''), periodLabel(pv.from, pv.to), cols, r.rows, { total: r.total }));
  };
  main().innerHTML = pageHead(T('الصرف لجهات خارجية'), T('مواد صُرفت لمقاولين فرعيين أو مشاريع أخرى. يُطبع كشف أسبوعي أو شهري أو سنوي بالمواد وتواريخها وسنداتها وقيمتها ويُرسل لإدارة الشركة، وهي تتولى الخصم من مستخلص الجهة.'),
    (can('external_issue') ? btn(T('صرف لجهة خارجية'), 'ext', 'data-go="#/vouchers/new/EXT"', 'primary') : '') + btn(T('طباعة الكشف'), 'print', 'id="ex-pr"', 'primary') + (can('export') ? btn(T('تصدير Excel'), 'dl', 'id="ex-x"') : '')) +
    '<div class="filters card" style="padding:10px 14px">' + periodFields(q) + '<div class="fld"><label>' + T('الجهة') + '</label><select id="ex-party"><option value="">' + T('جميع الجهات') + '</option></select></div></div><div id="ex-k"></div>' +
    card(T('حسب الجهة'), '<div id="ex-p"></div>', '', true) + card(T('التفاصيل'), '<div id="ex-t"></div>', '', true);
  bindPeriod(draw); $('#ex-party').onchange = draw; await draw();
  $('#ex-pr').onclick = () => { if (!last || !last.rows.length) { toast(T('لا توجد حركات في هذه الفترة'), 'err'); return; } printExtStatement(last); };
}, ['external_view', 'external_issue']);

/* كشف دوري لإدارة الشركة: لكل جهة سنداتها وموادها وقيمتها */
function printExtStatement(r) {
  const C = COSTS(), groups = {};
  r.rows.slice().sort((a, b) => (a.date + a.no).localeCompare(b.date + b.no)).forEach(x => { (groups[x.party_name] = groups[x.party_name] || []).push(x); });
  const head = '<tr><th>' + T('التاريخ') + '</th><th>' + T('السند') + '</th><th>' + T('رقم القطعة') + '</th><th>' + T('الصنف') + '</th><th>' + T('الكمية') + '</th><th>' + T('الوحدة') + '</th>' + (C ? '<th>' + T('سعر الوحدة') + '</th><th>' + T('القيمة') + '</th>' : '') + '<th>' + T('آلية الجهة') + '</th><th>' + T('المستلم') + '</th></tr>';
  let html = '<div class="muted" style="margin:4px 0 10px">' + esc(periodLabel(r.pv.from, r.pv.to)) + ' — ' + T('إلى: إدارة الشركة — لخصم قيمة المواد من مستخلص الجهة') + '</div>';
  Object.keys(groups).forEach(name => {
    const rows = groups[name], tot = rows.reduce((s, x) => s + (x.total || 0), 0);
    html += '<h3 style="margin:12px 0 6px">' + esc(name) + ' <span class="muted small">(' + T(PARTY[rows[0].party_kind] || '') + (rows[0].party_ref ? ' — ' + esc(rows[0].party_ref) : '') + ')</span></h3><table class="p-table"><thead>' + head + '</thead><tbody>' +
      rows.map(x => '<tr><td>' + esc(x.date) + '</td><td class="ltr">' + esc(x.no) + '</td><td class="ltr">' + esc(x.part_no) + '</td><td>' + esc(x.name) + '</td><td>' + qty(x.qty) + '</td><td>' + esc(TD(x.unit || '')) + '</td>' + (C ? '<td>' + money(x.unit_cost) + '</td><td>' + money(x.total) + '</td>' : '') + '<td>' + esc(x.ext_machine || '') + '</td><td>' + esc(x.receiver_name || '') + '</td></tr>').join('') +
      '</tbody>' + (C ? '<tfoot><tr><td colspan="7"><b>' + T('إجمالي {0}', esc(name)) + '</b></td><td><b>' + money(tot) + '</b></td><td colspan="2"></td></tr></tfoot>' : '') + '</table>';
  });
  if (C && Object.keys(groups).length > 1) html += '<div style="margin-top:10px;font-size:15px"><b>' + T('الإجمالي العام: {0}', money(r.total)) + '</b></div>';
  const sg = (App.settings.voucher_signers || []).filter(x => x && x.t).slice(0, 3);
  html += '<!--keep--><div class="sigs4" style="grid-template-columns:repeat(' + Math.max(sg.length, 1) + ',1fr);margin-top:24px">' + sg.map(x => '<div><div class="t">' + esc(x.t) + '</div><div class="n">' + esc(x.n || '') + '</div><div class="ln"></div></div>').join('') + '</div><!--/keep-->';
  printDoc(T('كشف المواد المصروفة لجهات خارجية') + (r.party ? ' — ' + r.party : ''), '', html);
  POST('/api/reports/external/archive', { html: $('#print-area').innerHTML, from: r.pv.from || '', to: r.pv.to || '', party: r.party }).then(x => { if (x.path) toast(T('حُفظت نسخة في أرشيف المستودع: {0}', x.path)); }).catch(() => { });
}

/* ================================================ بانتظار الفاتورة: استلامات وإصلاحات بلا فاتورة */
route('/pending-invoices', async () => {
  const d = await GET('/api/pending-invoices');
  const age = r => r.days == null ? '' : badge(T('{0} يوم', r.days), r.days >= 15 ? 'bad' : r.days >= 7 ? 'warn' : '');
  main().innerHTML = pageHead(T('بانتظار الفاتورة'), T('مواد استُلمت وقطع عادت من الإصلاح ولم تصل فاتورتها بعد. تُدخل الفاتورة متى وصلت، فتُحسب التكلفة وتُصحّح على الآليات.')) +
    '<div class="kpis">' + kpi(T('سندات إدخال'), numf(d.receipts.length), '', d.receipts.length ? 'warn' : 'ok') + kpi(T('إصلاحات'), numf(d.repairs.length), '', d.repairs.length ? 'warn' : 'ok') + kpi(T('إنجازات عمل'), numf((d.wcs || []).length), '', (d.wcs || []).length ? 'warn' : 'ok') + '</div>' +
    card(T('سندات إدخال بانتظار الفاتورة'), '<div id="pi-r"></div>', '', true) + card(T('إصلاحات بانتظار الفاتورة'), '<div id="pi-p"></div>', '', true) +
    card(T('إنجازات عمل بانتظار الفاتورة (ورش في الموقع وطلبات إصلاح)'), '<div id="pi-w"></div>', '', true);
  renderTable($('#pi-w'), [{ key: 'no', label: T('رقم الإنجاز'), cls: 'pn' }, { key: 'machine_code', label: T('الآلية'), cls: 'pn' }, { key: 'title', label: T('اسم الإنجاز') }, { key: 'date', label: T('التاريخ') },
    { key: 'supplier', label: T('جهة الإصلاح') }, { label: T('منذ'), html: age }], d.wcs || [], { onRow: r => go('#/wc/' + r.id), empty: T('لا توجد إنجازات عمل بانتظار الفاتورة') });
  renderTable($('#pi-r'), [{ key: 'no', label: T('سند الإدخال'), cls: 'pn' }, { key: 'date', label: T('تاريخ الاستلام') }, { key: 'supplier', label: T('المورد') }, { key: 'pr_no', label: T('طلب الشراء'), cls: 'pn' },
    { key: 'parts', label: T('المواد'), cls: 'ltr' }, { label: T('منذ'), html: age }, { label: '', html: r => can('receipt_create', 'invoices_manage') ? '<button class="btn sm primary" data-v="' + r.id + '">' + T('إدخال الفاتورة') + '</button>' : '', export: false }],
    d.receipts, { onRow: r => go('#/vouchers/' + r.id), empty: T('لا توجد استلامات بانتظار الفاتورة') });
  renderTable($('#pi-p'), [{ key: 'ref_no', label: T('رقم الإصلاح'), cls: 'pn' }, { key: 'wc_no', label: T('إنجاز العمل'), cls: 'pn' }, { key: 'date', label: T('تاريخ العودة') }, { key: 'supplier', label: T('جهة الإصلاح') },
    { label: T('القطعة'), get: r => [r.part_no, r.description, r.serial_no && ('S/N ' + r.serial_no)].filter(Boolean).join(' — ') }, { label: T('منذ'), html: age },
    { label: '', html: r => can('units_manage') ? '<button class="btn sm primary" data-e="' + r.id + '">' + T('إدخال الفاتورة') + '</button>' : '', export: false }],
    d.repairs, { onRow: r => go(r.wc_id ? '#/wc/' + r.wc_id : '#/repairs'), empty: T('لا توجد إصلاحات بانتظار الفاتورة') });
  $$('[data-v]').forEach(b => b.onclick = async e => { e.stopPropagation(); receiptInvoiceModal(await GET('/api/vouchers/' + b.dataset.v)); });
  $$('[data-e]').forEach(b => b.onclick = e => { e.stopPropagation(); repairInvoiceModal(d.repairs.find(x => String(x.id) === b.dataset.e)); });
}, ['receipt_create', 'invoices_view', 'invoices_manage', 'units_view', 'units_manage']);
