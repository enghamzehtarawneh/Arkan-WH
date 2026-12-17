"""استيراد تقرير S.O.S من PDF: المعاينة (لا حفظ) ثم الحفظ بعد مراجعة المستخدم.

- القراءة في sosread.py (قالب الجرّار الأردني، أدوات Python المدمجة فقط).
- المطابقة بالرقم التسلسلي فقط (EQUIP NUM غير ثابت): رقم الشاصي، ثم رقم المحرك (قد يحوي رقمين مفصولين بـ /)،
  ثم رقم المكوّن المركّب حالياً في «المكونات الرئيسية». وعند عدم المطابقة يختار المستخدم الآلية.
- الحجرة: حجرات الموديل في «إعداد الزيوت والحجرات». ربط اسم المختبر (مثل FINAL DRIVE LEFT) بالحجرة يُحفظ في الإعدادات
  (sos_comp_map) لكل موديل، فتُربط التقارير التالية تلقائياً. اليسار واليمين حجرتان مستقلتان.
- منع التكرار برقم العينة (lab_no): الموجود يُعرض للتحديث لا للإضافة، والعينات السابقة الموجودة تُتخطى.
"""
import json
import re

from . import oils, pm, sosread
from .core import AppError, audit, need, text
from .db import all_rows, one, scalar

MAP_KEY = 'sos_comp_map'
FORM_FIELDS = ('compartment', 'serial', 'lab_no', 'date', 'lab_date', 'hour_meter', 'oil_hours', 'status', 'recommendation', 'values')


def norm_sn(s):
    return re.sub(r'[^0-9A-Z]', '', (s or '').upper())


# ================================================================ المطابقة
def match_machine(conn, serial):
    """يعيد {machine_id, code, model, by, detail} أو None. by: chassis | engine | component"""
    sn = norm_sn(serial)
    if not sn:
        return None
    ms = all_rows(conn, 'SELECT id, code, model, serial_no, engine_serial FROM machines WHERE active=1 ORDER BY code')
    for m in ms:
        if norm_sn(m['serial_no']) == sn:
            return {'machine_id': m['id'], 'code': m['code'], 'model': m['model'], 'by': 'chassis', 'detail': m['serial_no']}
    for m in ms:
        parts = [p for p in re.split(r'[/\\,;\n]+', m['engine_serial'] or '') if p.strip()]
        for i, p in enumerate(parts):
            if norm_sn(p) == sn:
                return {'machine_id': m['id'], 'code': m['code'], 'model': m['model'], 'by': 'engine', 'detail': p.strip(),
                        'engine_no': i + 1, 'engines': len(parts)}
    # المكوّن المركّب حالياً: machine_components.serial_no يتحدّث عند كل تركيب/تبديل (comp.add_event)
    for c in all_rows(conn, 'SELECT c.id, c.name, c.serial_no, m.id AS mid, m.code, m.model FROM machine_components c '
                            'JOIN machines m ON m.id=c.machine_id WHERE m.active=1 AND c.hidden=0 AND c.serial_no<>\'\''):
        if norm_sn(c['serial_no']) == sn:
            return {'machine_id': c['mid'], 'code': c['code'], 'model': c['model'], 'by': 'component', 'detail': c['name'],
                    'component_id': c['id']}
    return None


# ================================================================ الحجرات وربط اسم المختبر
def comp_map(conn):
    try:
        return json.loads(scalar(conn, 'SELECT value FROM settings WHERE key=?', (MAP_KEY,)) or '{}')
    except ValueError:
        return {}


def map_key(model, lab_text):
    return '%s|%s' % ((model or '').strip().upper(), re.sub(r'\s+', ' ', (lab_text or '').strip().upper()))


def save_map(conn, model, lab_text, compartment):
    m = comp_map(conn)
    m[map_key(model, lab_text)] = compartment
    conn.execute('INSERT OR REPLACE INTO settings(key, value) VALUES (?,?)', (MAP_KEY, json.dumps(m, ensure_ascii=False)))


def compartments_for(conn, machine_id):
    """قائمة الحجرات للاختيار: حجرات الموديل ثم الحجرات الإضافية للآلية، وإن لم يُعرَّف شيء فالقائمة الثابتة القديمة"""
    model = pm.model_compartments(conn, scalar(conn, 'SELECT model FROM machines WHERE id=?', (machine_id,)) or '')
    names = pm.machine_compartments(conn, machine_id)
    if names:
        return [{'key': n, 'label': n, 'source': 'model' if n in model else 'machine'} for n in names]
    return [{'key': k, 'label': v, 'source': 'legacy'} for k, v in pm.COMPARTMENTS.items()]


# كلمات اسم المختبر ← كلمات قد تظهر في أسماء الحجرات (عربي/إنجليزي)
_WORDS = {'ENGINE': ('engine', 'محرك', 'ماتور'), 'TRANSMISSION': ('transmission', 'ناقل', 'جير', 'trans'),
          'HYDRAULIC': ('hydraulic', 'هيدروليك'), 'FINAL': ('final', 'نهائي', 'جناب', 'فاينل'), 'DIFFERENTIAL': ('diff', 'دفرنس', 'تفاضلي', 'بكس'),
          'TORQUE': ('torque', 'عزم'), 'COOLANT': ('coolant', 'تبريد', 'رادياتير'), 'SWING': ('swing', 'دوران'),
          'STEERING': ('steer', 'توجيه'), 'BRAKE': ('brake', 'فرامل'), 'FRONT': ('front', 'أمامي'), 'REAR': ('rear', 'خلفي'),
          'PUMP': ('pump', 'مضخة'), 'DRIVE': ('drive',)}
_SIDES = {'LEFT': ('left', 'أيسر', 'يسار', 'lh'), 'RIGHT': ('right', 'أيمن', 'يمين', 'rh')}
_LEGACY = [('FINAL DRIVE', 'final_drive'), ('TORQUE', 'torque_conv'), ('TRANSMISSION', 'transmission'), ('ENGINE', 'engine'),
           ('HYDRAULIC', 'hydraulic'), ('COOLANT', 'coolant'), ('DIFFERENTIAL FRONT', 'diff_front'), ('DIFFERENTIAL REAR', 'diff_rear')]


def guess_compartment(options, lab_text):
    """اقتراح فقط (يؤكده المستخدم): يطابق كلمات اسم المختبر وجهته (يسار/يمين) مع أسماء الحجرات"""
    lt = (lab_text or '').upper()
    if not options:
        return None
    if options[0]['source'] == 'legacy':
        return next((k for w, k in _LEGACY if all(x in lt for x in w.split())), None)
    words = [w for w in _WORDS if w in lt]
    side = next((s for s in _SIDES if s in lt.split()), None)
    best = None
    for o in options:
        n = o['key'].lower()
        if n.upper() == lt:
            return o['key']
        score = sum(1 for w in words if any(x in n for x in _WORDS[w]))
        if not score:
            continue
        o_side = next((s for s, xs in _SIDES.items() if any(x in n.split() or x in n for x in xs)), None)
        if side and o_side and side != o_side:
            continue                    # اليسار واليمين حجرتان مستقلتان
        score += 2 if side and o_side == side else 0
        if best is None or score > best[0]:
            best = (score, o['key'])
    return best[1] if best else None


# ================================================================ ساعات الزيت
def oil_hours_from_log(conn, machine_id, compartment, date, hour_meter):
    """ساعات الزيت إن كانت فارغة في التقرير: من آخر تغيير زيت مسجّل لنفس الحجرة في سجل الزيوت (حتى تاريخ العينة)"""
    if not (machine_id and compartment and hour_meter):
        return None
    try:
        r = one(conn, "SELECT date, hour_meter FROM lube_entries WHERE status='active' AND machine_id=? AND compartment=? AND kind IN (%s) "
                      "AND date<=? AND hour_meter IS NOT NULL AND hour_meter<=? ORDER BY date DESC, hour_meter DESC LIMIT 1"
                      % ','.join('?' * len(oils.DRAINS)), (machine_id, compartment) + tuple(oils.DRAINS) + (date, hour_meter))
    except Exception:
        return None
    if not r:
        return None
    return {'hours': round(hour_meter - r['hour_meter'], 1), 'date': r['date'], 'hour_meter': r['hour_meter']}


# ================================================================ المعاينة
def _notes(rep, smp, current):
    parts = []
    if current and rep['recommendation']:
        parts.append(rep['recommendation'])
    if current and rep['interp_by']:
        parts.append('Interp By: %s' % rep['interp_by'])
    extra = []
    if smp.get('comp_meter') is not None:
        extra.append('Comp Meter: %g' % smp['comp_meter'])
    for k, lab in (('brand', 'Fluid'), ('weight', 'Grade')):
        if smp.get(k):
            extra.append('%s: %s' % (lab, smp[k]))
    for k, lab in (('water', 'Water'), ('fuel', 'Fuel'), ('glycol', 'Glycol')):
        if smp['flags'].get(k):
            extra.append('%s: %s' % (lab, smp['flags'][k]))
    if smp.get('iso'):
        extra.append('ISO: %s' % smp['iso'])
    if extra:
        parts.append(' | '.join(extra))
    if not current:
        parts.append('أُضيفت من تقرير S.O.S للعينة %s' % (rep['sample_no'] or ''))
    return '\n'.join(parts)


def _form(rep, smp, machine_id, compartment, status, current):
    return {'machine_id': machine_id, 'compartment': compartment, 'date': smp['date'], 'lab_no': smp['lab_no'],
            'hour_meter': smp['hour_meter'], 'oil_hours': smp['oil_hours'], 'status': status, 'result_date': smp['lab_date'] or '',
            'oil_changed': 1 if (smp.get('fluid_change') or '').upper() == 'Y' else 0,
            'values': {k: v for k, v in smp['values'].items() if k in pm.EL_KEYS}, 'notes': _notes(rep, smp, current)}


def preview(conn, user, raw, machine_id=None, compartment=None):
    """يقرأ الملف ويعيد نموذج العينة معبّأ + ما لم يُقرأ + المطابقة + العينات السابقة. لا يحفظ شيئاً."""
    need(user, 'wo_manage', 'machines_manage')
    try:
        rep = sosread.parse(raw)
    except sosread.SosReadError as e:
        raise AppError(str(e))
    except Exception:
        raise AppError('تعذّرت قراءة الملف. تأكد أنه تقرير S.O.S بصيغة PDF من مختبر الجرّار الأردني')
    match = match_machine(conn, rep['serial'])
    mid = int_or_zero(machine_id) or (match['machine_id'] if match else None)
    m = one(conn, 'SELECT id, code, model, hour_meter FROM machines WHERE id=?', (mid,)) if mid else None
    if mid and not m:
        raise AppError('الآلية غير موجودة', 404)
    opts = compartments_for(conn, m['id']) if m else []
    keys = [o['key'] for o in opts]
    mapped = comp_map(conn).get(map_key(m['model'], rep['compartment_text'])) if m else None
    comp, comp_by = None, ''
    if compartment and compartment in keys:
        comp, comp_by = compartment, 'user'
    elif mapped in keys:
        comp, comp_by = mapped, 'map'
    else:
        comp = guess_compartment(opts, rep['compartment_text'])
        comp_by = 'guess' if comp else ''
    cur = rep['samples'][0]
    form = _form(rep, cur, mid, comp, rep['status'], True)
    oil_src = 'report' if cur['oil_hours'] is not None else ''
    if cur['oil_hours'] is None:
        fb = oil_hours_from_log(conn, mid, comp, cur['date'], cur['hour_meter'])
        if fb:
            form['oil_hours'], oil_src = fb['hours'], 'log'
            form['oil_hours_from'] = fb
    missing = list(rep['missing'])
    if oil_src == 'log' and 'oil_hours' in missing:
        missing.remove('oil_hours')
    if not m:
        missing.append('machine')
    if not comp:
        missing.append('compartment_map')
    dup = pm.sample_by_lab_no(conn, cur['lab_no'])
    prev = []
    for i, s in enumerate(rep['samples'][1:]):
        # الحالة للعينة السابقة مباشرة من مربع PREVIOUS SAMPLE، والأقدم لا تُذكر حالتها في التقرير
        known = i == 0 and rep['previous_comment'].upper().startswith('NO PROBLEMS')
        f = _form(rep, s, mid, comp, 'normal', False)
        if i == 0 and rep['previous_comment']:
            f['notes'] = rep['previous_comment'] + '\n' + f['notes']
        ex = pm.sample_by_lab_no(conn, s['lab_no'])
        prev.append({'form': f, 'exists': bool(ex), 'existing_id': ex['id'] if ex else None, 'status_known': known})
    return {'report': {k: rep[k] for k in ('template', 'compartment_text', 'model_raw', 'models', 'serial', 'equip_num', 'sample_no', 'label_no',
                                          'status_text', 'status', 'recommendation', 'interp_by', 'previous_comment', 'warnings')},
            'match': match, 'machine': m, 'compartments': opts, 'compartment_by': comp_by, 'form': form, 'oil_hours_source': oil_src,
            'missing': missing, 'duplicate': dup, 'previous': prev}


def int_or_zero(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


# ================================================================ الحفظ (بعد مراجعة المستخدم)
def commit(conn, user, data):
    """data: {form, update_id?, previous: [form…], remember_map: {model, lab_text}}.
    يعيد {id, previous_added, previous_skipped}. المرفق يُحفظ في web بعد هذا (مسار الملفات خارج المعاملة)."""
    need(user, 'wo_manage', 'machines_manage')
    form = data.get('form') or {}
    upd = int_or_zero(data.get('update_id')) or None
    if upd:
        ex = pm.sample_by_lab_no(conn, form.get('lab_no'))
        if ex and ex['id'] != upd:
            raise AppError('رقم العينة مسجّل لعينة أخرى')
    r = pm.save_sample(conn, user, form, upd)
    rm = data.get('remember_map') or {}
    if rm.get('lab_text') and form.get('compartment'):
        mdl = scalar(conn, 'SELECT model FROM machines WHERE id=?', (int_or_zero(form.get('machine_id')),)) or ''
        save_map(conn, mdl, text(rm.get('lab_text'), 120), text(form.get('compartment'), 60))
    added, skipped = [], []
    for f in data.get('previous') or []:
        if not text(f.get('lab_no'), 60) or pm.sample_by_lab_no(conn, f.get('lab_no')):
            skipped.append(text(f.get('lab_no'), 60))
            continue
        f = dict(f, machine_id=form.get('machine_id'), compartment=form.get('compartment'))
        added.append(pm.save_sample(conn, user, f)['id'])
    return {'id': r['id'], 'updated': bool(upd), 'previous_added': len(added), 'previous_skipped': skipped}


# ================================================================ تحويل العينات القديمة (المفاتيح الثابتة ← أسماء الحجرات)
# المفتاح القديم ← الكلمات التي يجب أن يحويها اسم الحجرة (بأي من مرادفاتها في _WORDS)
_LEGACY_WORDS = {'engine': ['ENGINE'], 'transmission': ['TRANSMISSION'], 'hydraulic': ['HYDRAULIC'], 'final_drive': ['FINAL'],
                 'diff_front': ['DIFFERENTIAL', 'FRONT'], 'diff_rear': ['DIFFERENTIAL', 'REAR'], 'torque_conv': ['TORQUE'],
                 'coolant': ['COOLANT'], 'other': []}


def _legacy_candidates(key, options):
    words = _LEGACY_WORDS.get(key) or []
    if not words:
        return []
    return [o for o in options if all(any(x in o.lower() for x in _WORDS[w]) for w in words)]


def legacy_plan(conn, user):
    """خطة التحويل دون حفظ: auto (حجرة واحدة مطابقة)، review (أكثر من حجرة مثل أيسر/أيمن، أو لا مطابقة)،
    no_model (موديل الآلية بلا حجرات معرّفة بعد: تبقى العينات كما هي)"""
    need(user, 'maint_settings')
    rows = all_rows(conn, 'SELECT o.id, o.machine_id, o.compartment, o.date, o.lab_no, m.code, m.model FROM oil_samples o '
                          'JOIN machines m ON m.id=o.machine_id WHERE o.compartment IN (%s) ORDER BY m.code, o.date, o.id'
                          % ','.join('?' * len(pm.COMPARTMENTS)), tuple(pm.COMPARTMENTS))
    auto, review, no_model, cache = [], [], {}, {}
    for r in rows:
        opts = cache.setdefault(r['machine_id'], pm.machine_compartments(conn, r['machine_id']))
        base = {'id': r['id'], 'code': r['code'], 'model': r['model'], 'date': r['date'], 'lab_no': r['lab_no'], 'from': r['compartment'],
                'from_label': pm.COMPARTMENTS[r['compartment']]}
        if not opts:
            x = no_model.setdefault(r['machine_id'], {'code': r['code'], 'model': r['model'], 'count': 0})
            x['count'] += 1
            continue
        cand = _legacy_candidates(r['compartment'], opts)
        if len(cand) == 1:
            auto.append(dict(base, to=cand[0]))
        else:
            review.append(dict(base, candidates=cand, options=opts))
    return {'auto': auto, 'review': review, 'no_model': list(no_model.values()), 'total': len(rows)}


def legacy_apply(conn, user, changes):
    """يطبّق التحويل المختار: [{id, compartment}]. يقبل فقط عينة ما زالت بمفتاح قديم، وحجرة معرّفة لآليتها"""
    need(user, 'maint_settings')
    done = 0
    for ch in changes or []:
        sid, comp = int_or_zero(ch.get('id')), text(ch.get('compartment'), 60)
        s = one(conn, 'SELECT id, machine_id, compartment, lab_no FROM oil_samples WHERE id=?', (sid,))
        if not s or not comp:
            continue
        if s['compartment'] not in pm.COMPARTMENTS:
            continue                                    # حُوّلت مسبقاً
        if comp not in pm.machine_compartments(conn, s['machine_id']):
            raise AppError('الحجرة «%s» غير معرّفة لآلية العينة %s' % (comp, s['lab_no'] or ('#%d' % sid)))
        conn.execute('UPDATE oil_samples SET compartment=? WHERE id=?', (comp, sid))
        audit(conn, user, 'update', 'sos', sid, 'تحويل الحجرة: %s ← %s' % (comp, pm.COMPARTMENTS[s['compartment']]))
        done += 1
    return {'converted': done}
