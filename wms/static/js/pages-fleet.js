/* بوابة صيانة الأسطول: نظرة شاملة للخامات + شاشة لكل خام (اللوحة والتحليلات، التشغيل اليومي بورديتين، الأعطال،
   المكونات، القطع والتوفر، سجل الآليات، الإعدادات) + تصدير شيت Mining Fleet Maintenance بمعادلاته */
const FLEET_READ = ['wo_view', 'wo_manage', 'machines_view', 'machines_manage', 'reports', 'fleet_entry', 'maint_settings'];
let FLEETMETA = null;
async function fleetMeta(force) { if (!FLEETMETA || force) FLEETMETA = await GET('/api/fleet/meta'); return FLEETMETA; }
const flPct = v => v == null ? '—' : numf(Math.round(v * 10) / 10, 1) + '%';
const flH = v => v == null || v === '' ? '' : numf(Math.round(v * 10) / 10, 1);
const flMoney = v => v == null ? '—' : numf(Math.round(v * 100) / 100, 2);
function flTone(v, target) { if (v == null) return ''; return v >= target ? 'fl-ok' : v >= target - 10 ? 'fl-warn' : 'fl-bad'; }
const FL_PM = { overdue: ['متأخرة', 'bad'], due: ['مستحقة', 'warn'], soon: ['قريبة', 'warn'], ok: ['مجدولة', 'ok'] };
const FL_COMP = { failed: ['تالف', 'bad'], due: ['تجاوز العمر', 'bad'], monitor: ['مراقبة', 'warn'], good: ['جيد', 'ok'] };
const FL_SEV = { critical: 'bad', high: 'warn', medium: 'info', low: '' };
const FL_WO = { open: 'info', in_progress: 'warn', on_hold: 'bad', done: 'ok', cancelled: '' };

/* ------------------------------------------------ رسم خطي بلا مكتبات: نسب مئوية يومية، خط الهدف، تلميح عند المرور */
function fleetLine(dates, series, o) {
  o = o || {};
  if (!dates.length) return '<div class="empty-state">' + T('لا توجد بيانات تشغيل في هذه الفترة') + '</div>';
  const W = o.width || 760, H = o.height || 230, pl = 44, pr = 70, pt = 14, pb = 28;
  const vals = series.flatMap(s => s.values.filter(v => v != null));
  const lo = Math.max(0, Math.floor(Math.min(o.target || 100, ...vals) / 10) * 10 - 10), hi = 100;
  const X = i => pl + (dates.length === 1 ? (W - pl - pr) / 2 : (W - pl - pr) * i / (dates.length - 1));
  const Y = v => pt + (H - pt - pb) * (1 - (v - lo) / (hi - lo));
  let g = '';
  for (let v = lo; v <= hi; v += (hi - lo) / 4) g += '<line class="gl" x1="' + pl + '" x2="' + (W - pr) + '" y1="' + Y(v) + '" y2="' + Y(v) + '"/><text class="ax" x="' + (pl - 6) + '" y="' + (Y(v) + 4) + '" text-anchor="end">' + Math.round(v) + '%</text>';
  if (o.target) g += '<line class="fl-target" x1="' + pl + '" x2="' + (W - pr) + '" y1="' + Y(o.target) + '" y2="' + Y(o.target) + '"/><text class="ax fl-target-t" x="' + (W - pr + 4) + '" y="' + (Y(o.target) + 4) + '">' + esc(T('الهدف {0}%', o.target)) + '</text>';
  const every = Math.ceil(dates.length / 12);
  dates.forEach((d, i) => { if (i % every === 0 || i === dates.length - 1) g += '<text class="ax" x="' + X(i) + '" y="' + (H - 8) + '" text-anchor="middle">' + esc(d.slice(5)) + '</text>'; });
  const ends = [];
  series.forEach((s, k) => {
    let path = '', pen = false;
    s.values.forEach((v, i) => { if (v == null) { pen = false; return; } path += (pen ? 'L' : 'M') + X(i).toFixed(1) + ',' + Y(v).toFixed(1); pen = true; });
    g += '<path class="fl-line fl-s' + (s.slot || k + 1) + '" d="' + path + '"/>';
    s.values.forEach((v, i) => { if (v != null && dates.length <= 40) g += '<circle class="fl-dot fl-s' + (s.slot || k + 1) + '" cx="' + X(i).toFixed(1) + '" cy="' + Y(v).toFixed(1) + '" r="3"/>'; });
    const li = s.values.map((v, i) => v == null ? -1 : i).filter(i => i >= 0).pop();
    if (li != null && li >= 0 && series.length <= 4) ends.push({ x: X(li) + 6, y: Y(s.values[li]) + 4, t: s.name });
  });
  ends.sort((a, b) => a.y - b.y).forEach((e, i, a) => { if (i && e.y - a[i - 1].y < 13) e.y = a[i - 1].y + 13; g += '<text class="fl-end" x="' + e.x + '" y="' + e.y + '">' + esc(e.t) + '</text>'; });
  const slot = (W - pl - pr) / Math.max(1, dates.length - 1);
  dates.forEach((d, i) => {
    const tip = d + '\n' + series.map(s => s.name + ': ' + flPct(s.values[i])).join('\n');
    g += '<rect class="bar-hit" data-tip="' + esc(tip) + '" x="' + (X(i) - slot / 2) + '" y="' + pt + '" width="' + slot + '" height="' + (H - pt - pb) + '"/>';
  });
  const legend = series.length > 1 ? '<div class="fl-legend">' + series.map((s, k) => '<span><i class="fl-sw fl-s' + (s.slot || k + 1) + '"></i>' + esc(s.name) + '</span>').join('') + '</div>' : '';
  return legend + '<svg class="chart fl-chart" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + esc(o.label || '') + '">' + g + '</svg>';
}
function flRank(title, rows, fmt, tone) {
  return card(title, rows.length ? barList(rows.map(r => ({ label: r.code, sub: r.site ? TD(r.site) : '', value: r.v, href: '#/machines/' + r.machine_id })), { fmt }).replace('class="bars"', 'class="bars fl-bars ' + (tone || '') + '"') : '<div class="muted" style="padding:10px">' + T('لا توجد بيانات') + '</div>');
}
function flRankings(rows) {
  const run = rows.filter(r => r.sched_hours > 0);
  const byCost = run.filter(r => r.total_cost_per_hour != null).sort((a, b) => b.total_cost_per_hour - a.total_cost_per_hour).slice(0, 5).map(r => Object.assign({ v: r.total_cost_per_hour }, r));
  const best = run.filter(r => r.avail != null).sort((a, b) => b.avail - a.avail).slice(0, 5).map(r => Object.assign({ v: r.avail }, r));
  const worst = run.filter(r => r.avail != null).sort((a, b) => a.avail - b.avail).slice(0, 5).map(r => Object.assign({ v: r.avail }, r));
  const fails = rows.filter(r => r.failures).sort((a, b) => b.failures - a.failures).slice(0, 5).map(r => Object.assign({ v: r.failures }, r));
  return '<div class="grid g4 fl-ranks">' + (COSTS() ? flRank(T('الأعلى كلفة صيانة/ساعة'), byCost, flMoney, 'fl-r-bad') : '') +
    flRank(T('الأعلى جاهزية'), best, flPct, 'fl-r-ok') + flRank(T('الأقل جاهزية (تحتاج متابعة)'), worst, flPct, 'fl-r-bad') + flRank(T('الأكثر أعطالاً'), fails, v => numf(v), 'fl-r-warn') + '</div>';
}

/* ------------------------------------------------ جدول المراقبة (نسق الشيت) */
function flSheet(d, showSite) {
  const C = COSTS(), t = d.targets;
  const head = [T('رقم الآلية'), T('النوع')].concat(showSite ? [T('الخام')] : []).concat([T('الجاهزية'), T('الاستغلال'), T('ساعات التشغيل'), T('ساعات التوقف'), T('صيانة مخططة'), T('عدد الأعطال'), 'MTBF', 'MTTR', T('لتر/100 ساعة')])
    .concat(C ? [T('قطع/ساعة'), T('زيوت/ساعة'), T('إجمالي الصيانة/ساعة')] : []).concat([T('الصيانة الوقائية')]);
  const maxDown = Math.max(1, ...d.rows.map(r => r.down_hours || 0));
  const rows = d.rows.slice().sort((a, b) => (a.avail == null) - (b.avail == null) || (a.avail || 0) - (b.avail || 0) || a.code.localeCompare(b.code));
  const body = rows.map(r => '<tr><td><a class="pn ltr" href="#/machines/' + r.machine_id + '">' + esc(r.code) + '</a></td><td>' + esc(TD(r.type)) + '</td>' + (showSite ? '<td>' + esc(TD(r.site)) + '</td>' : '') +
    '<td class="num ' + flTone(r.avail, t.avail) + '">' + flPct(r.avail) + '</td><td class="num ' + flTone(r.util, t.util) + '">' + flPct(r.util) + '</td><td class="num">' + flH(r.op_hours) + '</td>' +
    '<td class="num fl-db"><i style="width:' + Math.round((r.down_hours || 0) / maxDown * 100) + '%"></i><span>' + flH(r.down_hours) + '</span></td><td class="num">' + flH(r.pm_hours) + '</td><td class="num">' + (r.failures || '') + '</td>' +
    '<td class="num">' + flH(r.mtbf) + '</td><td class="num">' + flH(r.mttr) + '</td><td class="num">' + flH(r.oil_per100) + '</td>' +
    (C ? '<td class="num">' + flMoney(r.parts_cost_per_hour) + '</td><td class="num">' + flMoney(r.oil_cost_per_hour) + '</td><td class="num"><b>' + flMoney(r.total_cost_per_hour) + '</b></td>' : '') +
    '<td>' + (r.pm_state ? badge(T(FL_PM[r.pm_state][0]), FL_PM[r.pm_state][1]) + (r.pm_left != null ? ' <span class="muted small">' + T('{0} س', flH(r.pm_left)) + '</span>' : '') : '<span class="muted">—</span>') + '</td></tr>').join('');
  const tt = d.totals;
  const foot = '<tr><td colspan="' + (showSite ? 3 : 2) + '"><b>' + T('الإجمالي / المتوسط') + ' (' + d.rows.length + ')</b></td><td class="num"><b>' + flPct(tt.avail) + '</b></td><td class="num"><b>' + flPct(tt.util) + '</b></td><td class="num"><b>' + flH(tt.op_hours) + '</b></td><td class="num"><b>' + flH(tt.down_hours) + '</b></td><td class="num"><b>' + flH(tt.pm_hours) + '</b></td><td class="num"><b>' + (tt.failures || 0) + '</b></td><td class="num"><b>' + flH(tt.mtbf) + '</b></td><td class="num"><b>' + flH(tt.mttr) + '</b></td><td class="num"><b>' + flH(tt.oil_per100) + '</b></td>' +
    (C ? '<td class="num"><b>' + flMoney(tt.parts_cost_per_hour) + '</b></td><td></td><td class="num"><b>' + flMoney(tt.total_cost_per_hour) + '</b></td>' : '') + '<td></td></tr>';
  return '<div class="table-wrap"><table class="tbl fl-sheet"><thead><tr>' + head.map((h, i) => '<th class="' + (i >= (showSite ? 3 : 2) && i < head.length - 1 ? 'num' : '') + '">' + esc(h) + '</th>').join('') + '</tr></thead><tbody>' +
    (body || '<tr><td colspan="' + head.length + '" class="empty">' + T('لا توجد آليات') + '</td></tr>') + '</tbody><tfoot>' + foot + '</tfoot></table></div>' +
    '<div class="tbl-hint">' + T('الخلايا الملوّنة مثل التنسيق الشرطي في Excel: أخضر = بلغ الهدف، برتقالي = تحته بأقل من 10 نقاط، أحمر = تحته بأكثر من 10. الجاهزية = (المجدول − التوقف) ÷ المجدول؛ الصيانة المخططة تُخصم من المجدول.') + '</div>';
}
function flKpis(k, t, tot) {
  const st = Object.entries(k.status || {}).map(([s, n]) => TD(s) + ' ' + n).join(' · ');
  return '<div class="kpis fl-kpis">' + kpi(T('الآليات المسجلة'), numf(k.machines), st) +
    kpi(T('الجاهزية'), flPct(k.avail), T('الهدف {0}%', t.avail), k.avail == null ? '' : k.avail >= t.avail ? 'ok' : k.avail >= t.avail - 10 ? 'warn' : 'bad') +
    kpi(T('الاستغلال'), flPct(k.util), T('ساعات تشغيل {0}', flH(tot.op_hours)), k.util == null ? '' : k.util >= t.util ? 'ok' : 'warn') +
    kpi(T('أعطال مفتوحة'), numf(k.open_wo), T('متوقفة الآن {0} — {1} ساعة', k.down_now, flH(k.down_now_hours)), k.open_wo ? 'bad' : '') +
    kpi(T('صيانات متأخرة'), numf(k.pm_overdue), T('مستحقة أو قريبة: {0}', k.pm_due), k.pm_overdue ? 'warn' : '') +
    kpi(T('مكونات مستحقة / تالفة'), numf(k.comp_due), T('تحت المراقبة: {0}', k.comp_monitor), k.comp_due ? 'warn' : '') +
    (COSTS() && tot.total_cost_per_hour != null ? kpi(T('كلفة الصيانة/ساعة'), flMoney(tot.total_cost_per_hour), T('قطع {0} + زيوت', flMoney(tot.parts_cost_per_hour)), 'brand') : '') + '</div>';
}
function flOpenWo(list) {
  return list.length ? '<div class="table-wrap"><table class="tbl"><thead><tr><th>' + T('الآلية') + '</th><th>' + T('العطل') + '</th><th>' + T('الخطورة') + '</th><th>' + T('الحالة') + '</th><th class="num">' + T('توقف (س)') + '</th></tr></thead><tbody>' +
    list.map(w => '<tr><td class="pn ltr">' + esc(w.code) + '</td><td>' + esc(w.description) + '</td><td>' + badge(T(w.severity_label), FL_SEV[w.severity]) + '</td><td>' + badge(T(w.status_label), FL_WO[w.status]) + '</td><td class="num ' + (w.is_down ? 'fl-bad' : '') + '">' + (w.is_down ? flH(w.downtime_now) : '—') + '</td></tr>').join('') + '</tbody></table></div>'
    : '<div class="muted" style="padding:10px">' + T('لا توجد أعطال مفتوحة') + '</div>';
}

/* ------------------------------------------------ الإطار: شريط الخامات + التبويبات */
function flTabs(site, cur, multi) {
  const t = [['dash', 'اللوحة', 'chart'], ['day', 'التشغيل اليومي', 'edit'], ['wo', 'الأعطال', 'wrench'], ['comp', 'المكونات وعمرها', 'gear'], ['parts', 'القطع والتوفر', 'cart'], ['reg', 'سجل الآليات', 'truck']];
  if (can('maint_settings')) t.push(['settings', 'إعدادات البوابة', 'gear']);
  const list = site || !multi ? t : [['dash', 'النظرة الشاملة', 'chart']].concat(can('maint_settings') ? [['settings', 'إعدادات البوابة', 'gear']] : []);
  return '<div class="chips pm-tabs no-print">' + list.map(x => '<a class="chip' + (x[0] === cur ? ' on' : '') + '" href="#/fleet' + qs({ site: site || undefined, tab: x[0] === 'dash' ? undefined : x[0] }) + '">' + icon(x[2], 14) + ' ' + T(x[1]) + '</a>').join('') + '</div>';
}
function flSiteBar(sites, cur) {
  if (sites.length < 2) return '';
  return '<div class="fl-sitebar no-print"><a class="' + (!cur ? 'on' : '') + '" href="#/fleet">' + T('نظرة شاملة') + '</a>' +
    sites.map((s, i) => '<a class="' + (cur === s ? 'on' : '') + '" href="#/fleet' + qs({ site: s }) + '"><i class="fl-sw fl-s' + (i % 4 + 1) + '"></i>' + esc(TD(s)) + '</a>').join('') + '</div>';
}

route('/fleet', async (q) => {
  const meta = await fleetMeta(true);
  const sites = meta.sites, multi = sites.length > 1;
  const site = q.site || (multi ? '' : (sites[0] || ''));
  const tab = q.tab || 'dash';
  const E = hasPerm('fleet_entry', 'wo_manage');
  main().innerHTML = pageHead(T('بوابة صيانة الأسطول'), site ? T('الخام: {0}', TD(site)) : T('مراقبة كل الخامات من مكان واحد. الخامات من الإعدادات (مواقع العمل).'),
    (E && site ? btn(T('بلاغ عطل'), 'plus', 'id="fl-new-wo"', 'primary') : '') + (can('export') ? btn(T('تصدير الشيت (Excel بمعادلاته)'), 'dl', 'id="fl-x"') : '')) +
    flSiteBar(sites, site) + flTabs(site, tab, multi) + '<div id="fl-body"></div>';
  const body = $('#fl-body');
  if ($('#fl-new-wo')) $('#fl-new-wo').onclick = () => flWoForm(site, null, () => navigate());
  if ($('#fl-x')) $('#fl-x').onclick = () => { const pv = periodVal(); download('/api/fleet/export' + qs({ site: site || undefined, from: pv.from || undefined, to: pv.to || undefined })); };
  const pages = { dash: site || !multi ? flDash : flOverview, day: flDay, wo: flWo, comp: flComp, parts: flParts, reg: flReg, settings: flSettings };
  await (pages[tab] || flDash)(body, site, q, meta);
}, FLEET_READ);

function flPeriodBar(q, onChange, extra) {
  return '<div class="filters card" style="padding:10px 14px">' + periodFields(Object.assign({}, periodRange('m'), q)) + (extra || '') + '</div>';
}

/* ------------------------------------------------ لوحة الخام */
async function flDash(body, site, q, meta) {
  const types = [...new Set((await GET('/api/fleet/register' + qs({ site: site || undefined }))).map(r => r.type).filter(Boolean))];
  body.innerHTML = flPeriodBar(q, null, '<div class="fld"><label>' + T('النوع') + '</label><select id="fl-type">' + selOpts(types.map(x => ({ v: x, l: TD(x) })), q.type || '', T('كل الأنواع')) + '</select></div>') + '<div id="fl-dash"></div>';
  const draw = async () => {
    const pv = periodVal();
    const d = await GET('/api/fleet/dashboard' + qs(Object.assign({ site: site || undefined, type: $('#fl-type').value || undefined }, pv)));
    const t = d.targets;
    let h = flKpis(d.kpis, t, d.totals);
    h += '<div class="grid g2 fl-charts">' + card(T('الجاهزية والاستغلال يومياً'), fleetLine(d.trend.map(x => x.date), [{ name: T('الجاهزية'), values: d.trend.map(x => x.avail), slot: 1 }, { name: T('الاستغلال'), values: d.trend.map(x => x.util), slot: 2 }], { target: t.avail, label: T('الجاهزية والاستغلال يومياً') })) +
      card(T('ساعات التوقف حسب فئة العطل'), barList(d.by_category.map(c => ({ label: T(c.label), sub: T('{0} عطل', c.count), value: c.hours })), { fmt: v => T('{0} ساعة', flH(v)) }).replace('class="bars"', 'class="bars fl-bars fl-r-bad"') +
        (d.by_kind.length ? '<div class="muted small" style="margin-top:8px">' + T('من التشغيل اليومي:') + ' ' + d.by_kind.map(k => T(k.label) + ' ' + flH(k.hours) + ' ' + T('س')).join(' · ') + '</div>' : '')) + '</div>';
    h += flRankings(d.rows);
    h += card(T('جدول المراقبة — أداء الآليات'), flSheet(d, !site), '', true);
    h += '<div class="grid g2">' + card(T('أعطال مفتوحة الآن'), flOpenWo(d.open_wo), btn(T('كل الأعطال'), 'wrench', 'data-go="#/fleet' + qs({ site: site || undefined, tab: 'wo' }) + '"', 'sm'), true) +
      card(T('مكونات قاربت نهاية عمرها'), d.components.length ? tableHTML([{ key: 'code', label: T('الآلية'), cls: 'pn' }, { label: T('المكوّن'), get: r => TD(r.name) }, { key: 'comp_hours', label: T('ساعات المكوّن'), type: 'num' }, { key: 'life_hours', label: T('العمر المتوقع'), type: 'num' }, { key: 'remaining', label: T('المتبقي'), type: 'num' }, { label: T('الحالة'), html: r => badge(T(FL_COMP[r.state][0]), FL_COMP[r.state][1]) }], d.components) : '<div class="muted" style="padding:10px">' + T('لا توجد مكونات مستحقة') + '</div>', '', true) + '</div>';
    $('#fl-dash').innerHTML = h;
  };
  bindPeriod(draw); $('#p-from').onchange = draw; $('#p-to').onchange = draw; $('#fl-type').onchange = draw;
  await draw();
}

/* ------------------------------------------------ النظرة الشاملة */
async function flOverview(body, site, q, meta) {
  body.innerHTML = flPeriodBar(q) + '<div id="fl-ov"></div>';
  const draw = async () => {
    const pv = periodVal();
    const d = await GET('/api/fleet/overview' + qs(pv));
    const t = d.all.targets, C = COSTS();
    let h = '<div class="grid g2 fl-sites">' + d.sites.map((s, i) => {
      const k = s.kpis, tt = s.totals;
      return '<div class="card fl-site"><div class="hd"><h3><i class="fl-sw fl-s' + (i % 4 + 1) + '"></i>' + esc(TD(s.site)) + '</h3><div class="actions">' + btn(T('فتح شاشة الخام'), 'chart', 'data-go="#/fleet' + qs({ site: s.site }) + '"', 'sm') + '</div></div><div class="fl-site-k">' +
        '<div><div class="l">' + T('الجاهزية') + '</div><div class="v ' + flTone(k.avail, t.avail) + '-ink">' + flPct(k.avail) + '</div></div>' +
        '<div><div class="l">' + T('الاستغلال') + '</div><div class="v">' + flPct(k.util) + '</div></div>' +
        '<div><div class="l">' + T('أعطال مفتوحة') + '</div><div class="v ' + (k.open_wo ? 'fl-bad-ink' : '') + '">' + k.open_wo + '</div></div>' +
        '<div><div class="l">' + T('صيانات متأخرة') + '</div><div class="v ' + (k.pm_overdue ? 'fl-warn-ink' : '') + '">' + k.pm_overdue + '</div></div>' +
        (C ? '<div><div class="l">' + T('كلفة الصيانة/ساعة') + '</div><div class="v">' + flMoney(tt.total_cost_per_hour) + '</div></div>' : '<div><div class="l">' + T('الآليات') + '</div><div class="v">' + k.machines + '</div></div>') + '</div></div>';
    }).join('') + '</div>';
    const dates = d.all.trend.map(x => x.date);
    h += card(T('الجاهزية اليومية — مقارنة الخامات'), fleetLine(dates, d.sites.map((s, i) => ({ name: TD(s.site), slot: i % 4 + 1, values: d.all.trend.map(x => (x.by_site[s.site] || {}).avail ?? null) })), { width: 1500, height: 260, target: t.avail, label: T('الجاهزية اليومية — مقارنة الخامات') }));
    h += flRankings(d.all.rows);
    h += card(T('جدول المراقبة الموحّد — كل الخامات'), flSheet(d.all, true), '', true);
    h += card(T('أعطال مفتوحة في كل الخامات'), flOpenWo(d.all.open_wo), '', true);
    $('#fl-ov').innerHTML = h;
  };
  bindPeriod(draw); $('#p-from').onchange = draw; $('#p-to').onchange = draw;
  await draw();
}

/* ------------------------------------------------ التشغيل اليومي (ورديتان) */
async function flDay(body, site, q, meta) {
  const E = hasPerm('fleet_entry', 'wo_manage');
  const date = q.date || todayStr();
  let d;
  try { d = await GET('/api/fleet/day' + qs({ site: site || undefined, date, shift: q.shift || 1 })); } catch (e) { body.innerHTML = '<div class="alert warn">' + esc(trErr(e.message)) + '</div>'; return; }
  const sh = d.shift;
  body.innerHTML = '<div class="filters card" style="padding:10px 14px"><div class="fld"><label>' + T('التاريخ') + '</label><input type="date" id="fd-date" value="' + esc(d.date) + '" max="' + todayStr() + '"></div>' +
    '<div class="fld"><label>' + T('الوردية') + '</label><div class="chips">' + d.shifts.map(s => '<a class="chip' + (s.no === sh.no ? ' on' : '') + '" href="#/fleet' + qs({ site: site || undefined, tab: 'day', date: d.date, shift: s.no }) + '">' + T('الوردية {0}', s.no) + ' <span class="ltr small">' + esc(s.span) + '</span></a>').join('') + '</div></div>' +
    '<div class="fld"><label>&nbsp;</label><div>' + badge(T('محفوظ {0} من {1}', d.saved, d.rows.length), d.saved === d.rows.length && d.rows.length ? 'ok' : 'warn') + ' <span class="muted small">' + T('المجدول الافتراضي {0} ساعة (طول الوردية {1} − نافذة الصيانة {2})', flH(sh.sched_h), flH(sh.length_h), flH(sh.maint_h)) + '</span></div></div></div>' +
    card('', '<div class="table-wrap"><table class="tbl fl-sheet fl-entry"><thead><tr><th>' + T('رقم الآلية') + '</th><th>' + T('النوع') + '</th><th class="num">' + T('العداد الافتتاحي') + '</th><th class="num">' + T('العداد الختامي ✎') + '</th><th class="num">' + T('ساعات التشغيل') + '</th><th class="num">' + T('الساعات المجدولة ✎') + '</th><th class="num">' + T('التوقف (س) ✎') + '</th><th>' + T('نوع التوقف') + '</th><th>' + T('سبب التوقف ✎') + '</th><th class="num">' + T('الجاهزية') + '</th><th class="num">' + T('الاستغلال') + '</th></tr></thead><tbody id="fd-rows"></tbody></table></div>' +
      (E ? '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px">' + btn(T('حفظ الوردية'), 'check', 'id="fd-save"', 'primary') + '</div><div class="err" id="fd-err"></div>' : '') +
      '<div class="tbl-hint">' + T('اكتب العداد الختامي فقط، والتوقف إن وُجد. العداد الافتتاحي = ختامي آخر وردية. «صيانة مخططة» تُخصم من المجدول ولا تُحسب عطلاً. العطل المفتوح يقترح ساعات التوقف تلقائياً. Enter ينقل للخانة التالية.') + '</div>', '', true);
  const kindOpts = sel => '<option value="">—</option>' + Object.keys(d.kinds).map(k => '<option value="' + k + '"' + (k === sel ? ' selected' : '') + '>' + esc(T(d.kinds[k])) + '</option>').join('');
  $('#fd-rows').innerHTML = d.rows.map((r, i) => {
    const sug = r.suggest;
    const dv = r.saved ? r.down_hours : (sug ? sug.hours : ''), kd = r.saved ? r.down_kind : (sug ? 'breakdown' : ''), rs = r.saved ? r.reason : (sug ? sug.wo_no + ' — ' + sug.reason : '');
    const dis = E ? '' : ' disabled';
    return '<tr data-i="' + i + '" class="' + (r.saved ? 'fl-saved' : '') + '"><td class="pn ltr">' + esc(r.code) + '</td><td>' + esc(TD(r.type)) + (r.status !== 'عاملة' ? ' ' + badge(TD(r.status), 'warn') : '') + '</td><td class="num">' + flH(r.open_meter) + '</td>' +
      '<td><input type="number" step="any" min="0" class="fd-close qty-in" value="' + (r.close_meter ?? '') + '"' + dis + '></td><td class="num fd-op">' + flH(r.op_hours) + '</td>' +
      '<td><input type="number" step="any" min="0" class="fd-sched qty-in" value="' + (r.sched_hours ?? r.sched_default) + '"' + dis + '></td>' +
      '<td><input type="number" step="any" min="0" class="fd-down qty-in" value="' + (dv ?? '') + '"' + dis + '></td><td><select class="fd-kind"' + dis + '>' + kindOpts(kd) + '</select></td>' +
      '<td><input type="text" class="fd-reason" value="' + esc(rs || '') + '" data-wo="' + (r.saved ? (r.wo_id || '') : (sug ? sug.wo_id : '')) + '"' + dis + '></td><td class="num fd-av"></td><td class="num fd-ut"></td></tr>';
  }).join('') || '<tr><td colspan="11" class="empty">' + T('لا توجد آليات في هذا الخام') + '</td></tr>';
  const calc = tr => {
    const r = d.rows[+tr.dataset.i]; const cl = $('.fd-close', tr).value, sc = parseFloat($('.fd-sched', tr).value) || 0, dn = parseFloat($('.fd-down', tr).value) || 0, k = $('.fd-kind', tr).value;
    if (dn > 0 && !k) $('.fd-kind', tr).value = 'breakdown';
    const op = cl === '' ? null : Math.max(0, parseFloat(cl) - (r.open_meter || 0));
    $('.fd-op', tr).textContent = op == null ? '' : flH(op);
    const pmh = $('.fd-kind', tr).value === 'pm' ? dn : 0, down = pmh ? 0 : dn, eff = sc - pmh;
    $('.fd-av', tr).textContent = eff > 0 && (op != null || dn) ? flPct((eff - down) / eff * 100) : '';
    $('.fd-ut', tr).textContent = eff > 0 && op != null ? flPct(op / eff * 100) : '';
  };
  $$('#fd-rows tr[data-i]').forEach(tr => { calc(tr); $$('input,select', tr).forEach(x => x.addEventListener('input', () => calc(tr))); });
  const inputs = $$('#fd-rows input');
  inputs.forEach((x, i) => x.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); const n = inputs[i + 1]; if (n) n.focus(); } }));
  $('#fd-date').onchange = () => go('#/fleet' + qs({ site: site || undefined, tab: 'day', date: $('#fd-date').value, shift: sh.no }));
  if (!E) return;
  let ref = newRef();
  $('#fd-save').onclick = () => busyBtn($('#fd-save'), async () => {
    const rows = $$('#fd-rows tr[data-i]').map(tr => { const r = d.rows[+tr.dataset.i]; return { machine_id: r.machine_id, close_meter: $('.fd-close', tr).value, sched_hours: $('.fd-sched', tr).value, down_hours: $('.fd-down', tr).value, down_kind: $('.fd-kind', tr).value, reason: $('.fd-reason', tr).value.trim(), wo_id: $('.fd-reason', tr).dataset.wo || '' }; })
      .filter(r => r.close_meter !== '' || (parseFloat(r.down_hours) || 0) > 0);
    try { const r = await POST('/api/fleet/day', { date: d.date, shift: sh.no, rows, client_ref: ref }); ref = newRef(); toast(T('حُفظ تشغيل {0} آلية', r.saved)); navigate(); }
    catch (e) { $('#fd-err').textContent = trErr(e.message); }
  });
}

/* ------------------------------------------------ الأعطال */
function flNowParts() { const n = new Date(); const p = x => String(x).padStart(2, '0'); return { d: n.getFullYear() + '-' + p(n.getMonth() + 1) + '-' + p(n.getDate()), t: p(n.getHours()) + ':' + p(n.getMinutes()) }; }
async function flWoForm(site, w, after) {
  const meta = await fleetMeta();
  const ms = await GET('/api/fleet/register' + qs({ site: site || undefined }));
  const now = flNowParts();
  const opt = o => Object.keys(o).map(k => ({ v: k, l: T(o[k]) }));
  const ds = w && w.down_start ? w.down_start.split(' ') : [now.d, now.t];
  const fields = [
    { key: 'machine_id', label: T('الآلية'), type: 'select', required: true, options: [{ v: '', l: '—' }].concat(ms.map(m => ({ v: m.id, l: m.code + ' — ' + TD(m.type) }))), disabled: !!w },
    { key: 'description', label: T('وصف العطل'), required: true, span: 2 },
    { key: 'category', label: T('فئة العطل'), type: 'select', options: opt(meta.categories), def: 'other' },
    { key: 'severity', label: T('الخطورة'), type: 'select', options: opt(meta.severity), def: 'medium' },
    { key: 'is_down', label: T('الآلية متوقفة (يبدأ احتساب زمن التوقف)'), type: 'checkbox', def: 1, span: 2 },
    { key: 'down_date', label: T('بداية التوقف — التاريخ'), type: 'date', def: ds[0] }, { key: 'down_time', label: T('الوقت'), type: 'time', def: ds[1] },
    { key: 'hour_meter', label: T('العداد عند العطل'), type: 'number' }, { key: 'shift', label: T('الوردية'), type: 'select', options: [{ v: '', l: '—' }, { v: 1, l: T('الوردية {0}', 1) }, { v: 2, l: T('الوردية {0}', 2) }] },
    { key: 'technician', label: T('الفني / الفنيون'), span: 2 }];
  const vals = w ? Object.assign({}, w) : {};
  await formModal({ title: w ? T('تعديل العطل {0}', w.no) : T('بلاغ عطل جديد'), fields, values: vals, size: 'lg', onSubmit: async x => {
    const b = Object.assign({}, x, { down_start: x.is_down ? (x.down_date + ' ' + (x.down_time || '00:00')) : '' });
    delete b.down_date; delete b.down_time;
    if (w) { delete b.machine_id; return PUT('/api/fleet/wo/' + w.id, b); }
    return POST('/api/fleet/wo', Object.assign(b, { client_ref: newRef() }));
  } }).then(r => { if (r) { toast(T('حُفظ')); after && after(r); } });
}
async function flWoClose(w, after) {
  const now = flNowParts();
  const C = COSTS();
  const fields = [{ key: 'end_date', label: T('العودة للخدمة — التاريخ'), type: 'date', def: now.d }, { key: 'end_time', label: T('الوقت'), type: 'time', def: now.t },
    { key: 'root_cause', label: T('السبب الجذري'), span: 2 }, { key: 'done_notes', label: T('الإجراء التصحيحي (ما الذي أُصلح)'), type: 'textarea', required: true, span: 2 },
    { key: 'followup', label: T('تحتاج متابعة'), type: 'checkbox' }, { key: 'followup_date', label: T('تاريخ المتابعة'), type: 'date' }]
    .concat(C ? [{ key: 'labor_cost', label: T('كلفة العمالة'), type: 'number' }, { key: 'external_cost', label: T('كلفة خارجية'), type: 'number' }] : [])
    .concat([{ key: 'remarks', label: T('دروس / ملاحظات'), span: 2 }]);
  await formModal({ title: T('إغلاق العطل {0} — {1}', w.no, w.code), fields, values: w, size: 'lg', intro: '<div class="muted small" style="margin-bottom:8px">' + T('القطع وكلفتها تُحسب من سندات الصرف المرتبطة بأمر العمل هذا.') + '</div>', onSubmit: x => {
    const b = Object.assign({}, x, { down_end: x.end_date + ' ' + (x.end_time || '00:00') }); delete b.end_date; delete b.end_time;
    return POST('/api/fleet/wo/' + w.id + '/close', b);
  } }).then(r => { if (r) { toast(T('أُغلق العطل')); after && after(); } });
}
async function flWo(body, site, q, meta) {
  const E = hasPerm('fleet_entry', 'wo_manage'), C = COSTS();
  body.innerHTML = '<div class="filters card" style="padding:10px 14px"><div class="fld"><label>' + T('الحالة') + '</label><div class="chips" id="fw-st">' + [['open', 'المفتوحة'], ['', 'الكل'], ['done', 'المنجزة']].map(x => '<button type="button" class="chip' + ((q.status ?? 'open') === x[0] ? ' on' : '') + '" data-s="' + x[0] + '">' + T(x[1]) + '</button>').join('') + '</div></div>' +
    periodFields(q.status === 'open' || q.status == null ? {} : Object.assign({}, periodRange('m'), q)) + '</div><div id="fw-list"></div>';
  let st = q.status ?? 'open';
  const draw = async () => {
    const pv = periodVal();
    const rows = await GET('/api/fleet/wo' + qs(Object.assign({ site: site || undefined, status: st || undefined }, st === 'open' ? {} : pv)));
    renderTable($('#fw-list'), [{ key: 'no', label: T('الرقم'), cls: 'pn' }, { key: 'date_open', label: T('التاريخ') }, { key: 'code', label: T('الآلية'), cls: 'pn' }, { key: 'description', label: T('العطل') },
      { label: T('الفئة'), get: r => T(r.category_label) }, { label: T('الخطورة'), html: r => badge(T(r.severity_label), FL_SEV[r.severity]) }, { label: T('الحالة'), html: r => badge(T(r.status_label), FL_WO[r.status]) },
      { label: T('توقف (س)'), type: 'num', get: r => r.is_down ? Math.round(r.downtime_now * 10) / 10 : '' }, { key: 'technician', label: T('الفني') }, { key: 'parts_text', label: T('القطع المصروفة') }]
      .concat(C ? [{ key: 'total_cost', label: T('الكلفة'), type: 'money' }] : [])
      .concat([{ label: '', export: false, html: r => !E || !['open', 'in_progress', 'on_hold'].includes(r.status) ? '' : '<span class="fl-acts">' +
        (r.status !== 'in_progress' ? '<button class="btn sm" data-a="in_progress" data-id="' + r.id + '">' + T('قيد العمل') + '</button>' : '') +
        (r.status !== 'on_hold' ? '<button class="btn sm" data-a="on_hold" data-id="' + r.id + '">' + T('بانتظار قطع') + '</button>' : '') +
        '<button class="btn sm" data-a="edit" data-id="' + r.id + '">' + T('تعديل') + '</button><button class="btn sm primary" data-a="close" data-id="' + r.id + '">' + T('إغلاق') + '</button>' +
        (can('wo_manage') ? '<button class="btn ghost sm" data-a="cancel" data-id="' + r.id + '">' + T('إلغاء') + '</button>' : '') + '</span>' }]), rows, { empty: T('لا توجد أعطال') });
    $$('[data-a]', $('#fw-list')).forEach(b => b.onclick = async () => {
      const w = rows.find(x => String(x.id) === b.dataset.id);
      try {
        if (b.dataset.a === 'close') return flWoClose(w, draw);
        if (b.dataset.a === 'edit') return flWoForm(site, w, draw);
        if (b.dataset.a === 'cancel') { const rs = await confirmBox(T('إلغاء أمر العمل {0}؟', w.no), { input: T('السبب'), danger: true }); if (!rs) return; await POST('/api/fleet/wo/' + w.id + '/cancel', { reason: rs }); }
        else await PUT('/api/fleet/wo/' + w.id, { status: b.dataset.a });
        toast(T('حُفظ')); draw();
      } catch (e) { toastErr(e); }
    });
  };
  $$('#fw-st .chip').forEach(c => c.onclick = () => { st = c.dataset.s; $$('#fw-st .chip').forEach(x => x.classList.toggle('on', x === c)); draw(); });
  bindPeriod(draw); $('#p-from').onchange = draw; $('#p-to').onchange = draw;
  await draw();
}

/* ------------------------------------------------ المكونات وعمرها */
async function flComp(body, site) {
  const S = can('maint_settings');
  const d = await GET('/api/fleet/components' + qs({ site: site || undefined }));
  body.innerHTML = card(T('المكونات الرئيسية — الساعات منذ آخر تغيير والمتبقي من العمر'), '<div id="fc-list"></div><div class="tbl-hint">' + T('ساعات المكوّن = عداد الآلية الآن − عداد آخر تركيب/استبدال/أوفرهول في سجل المكونات. العمر المتوقع من قالب الفئة، ويمكن تخصيصه لمكوّن بعينه.') + '</div>', btn(T('سجل المكونات'), 'gear', 'data-go="#/components"', 'sm'), true) +
    card(T('العمر المتوقع لكل مكوّن حسب فئة الآليات'), '<div id="fc-tpl"></div>', '', true);
  renderTable($('#fc-list'), [{ key: 'code', label: T('الآلية'), cls: 'pn' }, { label: T('المكوّن'), get: r => TD(r.name) }, { key: 'part_serial', label: T('الرقم التسلسلي') }, { key: 'installed_hm', label: T('عداد التركيب'), type: 'num' },
    { key: 'hour_meter', label: T('عداد الآلية'), type: 'num' }, { key: 'comp_hours', label: T('ساعات المكوّن'), type: 'num' }, { key: 'life_hours', label: T('العمر المتوقع'), type: 'num' }, { key: 'remaining', label: T('المتبقي'), type: 'num' },
    { label: T('الحالة'), html: r => r.state ? badge(T(FL_COMP[r.state][0]), FL_COMP[r.state][1]) : '<span class="muted">—</span>' }, { key: 'last_date', label: T('آخر تغيير') }],
    d.rows, { empty: T('لا توجد مكونات — جهّزها من شاشة المكونات الرئيسية'), onRow: S ? async r => { const v = await formModal({ title: T('العمر المتوقع لـ {0} على {1}', TD(r.name), r.code), fields: [{ key: 'life_hours', label: T('العمر المتوقع (ساعة) — فارغ = حسب قالب الفئة'), type: 'number' }], values: { life_hours: r.own_life || '' }, onSubmit: x => PUT('/api/fleet/life', { component_id: r.id, life_hours: x.life_hours }) }); if (v) navigate(); } : null,
      rowClass: r => r.state === 'failed' || r.state === 'due' ? 'low' : '' });
  renderTable($('#fc-tpl'), [{ label: T('الفئة'), get: r => T(r.class_label) }, { label: T('المكوّن'), get: r => TD(r.name) }, { key: 'life_hours', label: T('العمر المتوقع (ساعة)'), type: 'num' }], d.templates,
    { empty: T('لا توجد قوائم مكونات'), onRow: S ? async r => { const v = await formModal({ title: T('العمر المتوقع لـ {0} — {1}', TD(r.name), T(r.class_label)), fields: [{ key: 'life_hours', label: T('العمر المتوقع (ساعة)'), type: 'number' }], values: r, onSubmit: x => PUT('/api/fleet/life', { equip_class: r.equip_class, name: r.name, life_hours: x.life_hours }) }); if (v) navigate(); } : null });
}

/* ------------------------------------------------ القطع والتوفر */
async function flParts(body, site, q) {
  const days = q.days || 14;
  const d = await GET('/api/fleet/parts' + qs({ site: site || undefined, days }));
  body.innerHTML = '<div class="filters card" style="padding:10px 14px"><div class="fld"><label>' + T('الصيانات المتوقعة خلال') + '</label><div class="chips">' + [7, 14, 30].map(n => '<a class="chip' + (String(n) === String(days) ? ' on' : '') + '" href="#/fleet' + qs({ site: site || undefined, tab: 'parts', days: n }) + '">' + T('{0} يوماً', n) + '</a>').join('') + '</div></div></div>' +
    '<div class="kpis">' + kpi(T('صيانات قادمة'), numf(d.services.length)) + kpi(T('أصناف ناقصة'), numf(d.shortages), '', d.shortages ? 'bad' : 'ok') + kpi(T('أعطال بانتظار قطع'), numf(d.waiting.length), '', d.waiting.length ? 'warn' : '') + '</div>' +
    card(T('المواد المطلوبة للصيانات القادمة مقابل الرصيد'), '<div id="fp-items"></div>', can('pr_create') ? btn(T('طلب شراء جديد'), 'plus', 'data-go="#/prs/new"', 'sm') : '', true) +
    '<div class="grid g2">' + card(T('الصيانات القادمة'), '<div id="fp-sv"></div>', '', true) + card(T('أعطال بانتظار قطع'), '<div id="fp-wait"></div>', '', true) + '</div>';
  renderTable($('#fp-items'), [{ key: 'part_no', label: T('رقم القطعة'), cls: 'pn' }, { label: T('الصنف'), get: r => itemName(r) }, { key: 'need', label: T('المطلوب'), type: 'num' }, { key: 'stock_qty', label: T('الرصيد'), type: 'num' },
    { label: T('النقص'), html: r => r.short > 0 ? '<b class="bad-ink">' + numf(r.short) + '</b>' : badge(T('متوفر'), 'ok') }, { key: 'on_order', label: T('مطلوب بالشراء'), type: 'num' },
    { label: T('طلبات الشراء'), html: r => r.prs.map(p => '<a class="pn" href="#/prs/' + p.pr_id + '">' + esc(p.no) + '</a>').join(' ') || (r.short > 0 ? '<span class="bad-ink small">' + T('لا يوجد طلب') + '</span>' : '') }, { key: 'machines', label: T('للآليات') }],
    d.items, { empty: T('لا توجد صيانات مستحقة في هذه الفترة'), rowClass: r => r.short > 0 ? 'low' : '' });
  renderTable($('#fp-sv'), [{ key: 'code', label: T('الآلية'), cls: 'pn' }, { label: T('الصيانة'), get: r => T('{0} ساعة', r.level) }, { label: T('المتبقي (س)'), type: 'num', get: r => Math.round(r.left_hours) }, { key: 'est_date', label: T('التاريخ المتوقع') }], d.services, { empty: T('لا توجد') });
  renderTable($('#fp-wait'), [{ key: 'no', label: T('الرقم'), cls: 'pn' }, { key: 'code', label: T('الآلية'), cls: 'pn' }, { key: 'description', label: T('العطل') }, { label: T('توقف (س)'), type: 'num', get: r => Math.round(r.downtime_now * 10) / 10 },
    { label: T('طلبات الشراء'), html: r => r.prs.map(p => '<a class="pn" href="#/prs/' + p.id + '">' + esc(p.no) + '</a>').join(' ') || '<span class="bad-ink small">' + T('لا يوجد طلب') + '</span>' }], d.waiting, { empty: T('لا توجد أعطال بانتظار قطع') });
}

/* ------------------------------------------------ سجل الآليات (أعمدة الشيت) */
async function flReg(body, site) {
  const meta = await fleetMeta();
  const rows = await GET('/api/fleet/register' + qs({ site: site || undefined }));
  const M = hasPerm('machines_manage', 'maint_settings');
  body.innerHTML = card(T('سجل الآليات (Equipment Register)'), '<div id="fr-list"></div>', '', true);
  renderTable($('#fr-list'), [{ key: 'code', label: T('رقم الآلية'), cls: 'pn' }, { label: T('النوع'), get: r => TD(r.type) }, { key: 'make', label: T('الصانع') }, { key: 'model', label: T('الموديل') }, { key: 'serial_no', label: T('الرقم التسلسلي') },
    { label: T('الخام'), get: r => TD(r.site) }, { key: 'owner', label: T('المالك / المقاول') }, { key: 'commission_date', label: T('تاريخ بدء التشغيل') }, { key: 'hour_meter', label: T('العداد'), type: 'num' }, { key: 'meter_date', label: T('تاريخ العداد') },
    { key: 'sched_day', label: T('مجدول/يوم'), type: 'num' }, { label: T('الأهمية'), get: r => r.criticality ? T(meta.criticality[r.criticality]) : '' }, { label: T('الحالة'), get: r => TD(r.status) }],
    rows, { onRow: M ? async r => { const v = await formModal({ title: T('بيانات {0} في سجل الأسطول', r.code), fields: [{ key: 'criticality', label: T('الأهمية'), type: 'select', options: [{ v: '', l: '—' }].concat(Object.keys(meta.criticality).map(k => ({ v: k, l: T(meta.criticality[k]) }))) }, { key: 'owner', label: T('المالك / المقاول') }, { key: 'commission_date', label: T('تاريخ بدء التشغيل'), type: 'date' }], values: r, onSubmit: x => PUT('/api/fleet/register/' + r.id, x) }); if (v) navigate(); } : null });
}

/* ------------------------------------------------ إعدادات البوابة: ورديتا كل خام ونافذة صيانته، والأهداف */
async function flSettings(body) {
  if (!can('maint_settings')) { body.innerHTML = '<div class="alert warn">' + T('ليست لديك صلاحية') + '</div>'; return; }
  const s = await GET('/api/fleet/settings');
  const inp = (cls, v, ph) => '<input type="text" class="ltr ' + cls + '" value="' + esc(v || '') + '" placeholder="' + esc(ph) + '" style="width:130px">';
  body.innerHTML = card(T('الورديات ونافذة الصيانة لكل خام'), '<div class="table-wrap"><table class="tbl"><thead><tr><th>' + T('الخام') + '</th><th>' + T('الوردية الأولى') + '</th><th>' + T('الوردية الثانية') + '</th><th>' + T('نافذة الصيانة اليومية') + '</th></tr></thead><tbody>' +
    s.sites.map((x, i) => '<tr data-site="' + esc(x.site) + '"><td><b>' + esc(TD(x.site)) + '</b>' + (x.custom ? '' : ' ' + badge(T('لم تُحفظ بعد'), 'warn')) + '</td><td>' + inp('fs-1', x.shift1, '06:00-18:00') + '</td><td>' + inp('fs-2', x.shift2, '18:00-06:00') + '</td><td>' + inp('fs-m', x.maint, '06:00-07:00') + '</td></tr>').join('') +
    '<tr data-site=""><td class="muted">' + T('آليات بلا خام') + '</td><td>' + inp('fs-1', s.shift1, '06:00-18:00') + '</td><td>' + inp('fs-2', s.shift2, '18:00-06:00') + '</td><td>' + inp('fs-m', s.maint, '06:00-07:00') + '</td></tr></tbody></table></div>' +
    '<div class="tbl-hint">' + T('لكل خام أوقاته. الصيغة 06:00-18:00، والوردية الثانية اختيارية. نافذة الصيانة تُخصم تلقائياً من الساعات المجدولة للوردية التي تقع فيها. الخامات تُضاف من الإعدادات ← مواقع العمل، فيظهر لكل خام شاشة خاصة.') + '</div>', '', true) +
    card(T('أهداف التلوين'), formHTML([{ key: 'target_avail', label: T('هدف الجاهزية %'), type: 'number' }, { key: 'target_util', label: T('هدف الاستغلال %'), type: 'number' }], s, 4)) +
    '<div style="display:flex;gap:8px">' + btn(T('حفظ الإعدادات'), 'check', 'id="fs-save"', 'primary') + '</div><div class="err" id="fs-err"></div>';
  $('#fs-save').onclick = () => busyBtn($('#fs-save'), async () => {
    const rows = $$('tr[data-site]').map(tr => ({ site: tr.dataset.site, shift1: $('.fs-1', tr).value.trim(), shift2: $('.fs-2', tr).value.trim(), maint: $('.fs-m', tr).value.trim() }));
    const g = rows.find(r => r.site === '');
    try { await PUT('/api/fleet/settings', { shift1: g.shift1, shift2: g.shift2, maint: g.maint, target_avail: $('[name="target_avail"]').value, target_util: $('[name="target_util"]').value, sites: rows.filter(r => r.site) }); toast(T('حُفظت الإعدادات')); navigate(); }
    catch (e) { $('#fs-err').textContent = trErr(e.message); }
  });
}
