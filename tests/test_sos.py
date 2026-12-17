# -*- coding: utf-8 -*-
"""قراءة تقرير S.O.S من PDF (قالب مختبر الجرّار الأردني): القارئ بالمواضع، الفخاخ السبعة، المطابقة، الحجرات وربطها،
ساعات الزيت من سجل الزيوت، منع التكرار، العينات السابقة، والإرفاق التلقائي عبر API.

التقارير في tests/fixtures/sos/ نسخ مموّهة (أرقام تسلسلية وأرقام عينات وأسماء وهمية) صُنعت بـ tools/make_sos_fixture.py
من تقارير حقيقية لم تُرفع إلى المستودع. القيم والتواريخ والتوصيات كما في التقارير الأصلية.
التشغيل: python3 tests/test_sos.py   (stdlib unittest فقط)"""
import base64
import contextlib
import json
import os
import sys
import unittest
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from app import core, db, oils, pm, sosimport, sosread  # noqa: E402
from app.core import AppError  # noqa: E402

DEV = harness.init_db(demo=True)
FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', 'sos')
FD, TR, ENG = 'sos_fd_left_777.pdf', 'sos_trans_992.pdf', 'sos_engine_6030.pdf'


def raw(name):
    with open(os.path.join(FX, name), 'rb') as f:
        return f.read()


def rep(name):
    return sosread.parse(raw(name))


def mini_pdf(content):
    """PDF صغير بصفحة واحدة ومحتوى نصي معطى (لاختبار تتبّع المواضع)"""
    z = zlib.compress(content)
    objs = [b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            b'<< /Type /Page /Parent 2 0 R /Resources << /Font << /F 5 0 R >> >> /Contents 4 0 R >>',
            b'<< /Length %d /Filter /FlateDecode >>\nstream\n' % len(z) + z + b'\nendstream',
            b'<< /Type /Font /Subtype /TrueType /BaseFont /Helvetica /FirstChar 32 /LastChar 126 /Widths [%s] >>' % b' '.join([b'500'] * 95)]
    out = b'%PDF-1.3\n'
    for i, o in enumerate(objs, 1):
        out += b'%d 0 obj\n' % i + o + b'\nendobj\n'
    return out + b'trailer\n<< /Root 1 0 R >>\n%%EOF\n'


# ================================================================ 1) القارئ والفخاخ السبعة
class T1Reader(unittest.TestCase):
    def test_td_offsets_are_relative(self):
        """المواضع إزاحات Td نسبية لبداية السطر السابق: الموضع التراكمي لا ترتيب النصوص في الملف"""
        c = b'BT 1 0 0 -1 100 50 Tm /F 6 Tf (A) Tj 0 -10 Td (B) Tj 20 5 Td (C) Tj ET BT 1 0 0 -1 10 10 Tm (D) Tj ET'
        sp = {s[4]: (s[1], s[2]) for s in sosread.extract_spans(mini_pdf(c))}
        self.assertEqual(sp['A'], (100, 50))
        self.assertEqual(sp['B'], (100, 60))            # d = -1: ty سالب ينزل للأسفل
        self.assertEqual(sp['C'], (120, 55))            # نسبي لبداية سطر B لا لنهاية النص
        self.assertEqual(sp['D'], (10, 10))

    def test_header_and_fields(self):
        r = rep(FD)
        self.assertEqual(r['compartment_text'], 'FINAL DRIVE LEFT')
        self.assertEqual(r['models'], ['777D'])
        self.assertEqual(r['serial'], 'FDX00011')
        self.assertEqual(len(r['samples']), 3)
        c = r['samples'][0]
        self.assertEqual((c['date'], c['lab_date'], c['hour_meter']), ('2026-11-17', '2026-11-25', 92676.0))
        self.assertEqual(c['lab_no'], r['sample_no'])
        self.assertEqual(c['values']['fe'], 96)
        self.assertEqual(c['values']['si'], 63)
        self.assertEqual(c['values']['visc'], 16.5)
        self.assertEqual(len([k for k in c['values'] if k in sosread.WEAR_CODES.values()]), 22)   # 22 عنصراً

    def test_two_line_compartment(self):
        """اسم الحجرة على سطرين في الصفحة الأولى (TRANSMISSION POWER / SHIFT) يُقرأ كاملاً"""
        r = rep(TR)
        self.assertEqual(r['compartment_text'], 'TRANSMISSION POWER SHIFT')
        self.assertEqual(r['samples'][0]['hour_meter'], 78788)
        self.assertEqual(r['samples'][0]['oil_hours'], 1000)

    def test_trap1_recommendation_from_top_not_previous_box(self):
        """الفخ 1: مربع PREVIOUS SAMPLE يقول «لا مشاكل» والتوصية الحالية في أعلى الصفحة «Action Required»"""
        r = rep(ENG)
        self.assertEqual(r['status'], 'action')
        self.assertTrue(r['recommendation'].startswith('6% FUEL DIULITION'))
        self.assertTrue(r['recommendation'].endswith('INTERVAL TO MONITOR'))   # «TO MONITOR» ليست حالة
        self.assertNotIn('NO PROBLEMS', r['recommendation'])
        self.assertTrue(r['previous_comment'].startswith('NO PROBLEMS'))
        self.assertEqual(rep(FD)['status'], 'monitor')

    def test_trap2_empty_cells_by_position(self):
        """الفخ 2: Meter On Fluid فارغة في العمود الحالي و2000 في السابق — لا تنزاح القيمة إلى العمود الحالي"""
        s = rep(FD)['samples']
        self.assertIsNone(s[0]['oil_hours'])
        self.assertEqual(s[1]['oil_hours'], 2000)
        self.assertEqual(s[2]['oil_hours'], 315)
        self.assertIsNone(s[0]['comp_meter'])
        self.assertEqual(s[1]['comp_meter'], 86124)
        self.assertNotIn('cd', s[1]['values'])          # Cd فارغة في العمود الأوسط فقط
        self.assertEqual((s[0]['values']['cd'], s[2]['values']['cd']), (0, 0))
        self.assertEqual(s[2]['filter_change'], '')     # الخلية الفارغة تبقى فارغة
        self.assertIn('oil_hours', rep(FD)['missing'])

    def test_trap3_split_words_joined_by_position(self):
        """الفخ 3: JOPET + ROL و 03- + Feb + -25"""
        s = rep(FD)['samples']
        self.assertEqual(s[0]['brand'], 'JOPETROL')
        self.assertEqual(s[1]['lab_date'], '2025-02-03')

    def test_trap4_dates_from_samples_table_only(self):
        """الفخ 4: رأس تقرير المحرك بصيغة أمريكية 10/21/2026 — التواريخ من جدول العينات فقط"""
        c = rep(ENG)['samples'][0]
        self.assertEqual((c['date'], c['lab_date']), ('2026-10-08', '2026-10-12'))
        self.assertIsNone(sosread.lab_date('10/21/2026'))
        self.assertEqual(sosread.lab_date('27-Dec-18'), '2018-12-27')

    def test_trap5_equip_num_not_used(self):
        """الفخ 5: EQUIP NUM غير ثابت (#91 أو الرقم التسلسلي نفسه) — المطابقة بالرقم التسلسلي فقط"""
        self.assertEqual(rep(FD)['equip_num'], '#91')
        self.assertEqual(rep(ENG)['equip_num'], rep(ENG)['serial'])

    def test_trap6_arabic_location_ignored(self):
        """الفخ 6: الموقع العربي يخرج رموزاً معكوسة — لا يُعتمد عليه ولا يكسر القراءة"""
        r = rep(TR)
        self.assertTrue(any('\u0600' <= ch <= '\u06ff' for s in sosread.extract_spans(raw(TR)) for ch in s[4]))
        for v in (r['compartment_text'], r['serial'], r['recommendation'], r['model_raw']):
            self.assertFalse(any('\u0600' <= ch <= '\u06ff' for ch in v))
        self.assertEqual(r['missing'], [])

    def test_trap7_fuel_flag_per_column_percent_current_only(self):
        """الفخ 7: علامة الوقود P/N لكل عمود، ونسبة PFc للعينة الحالية فقط"""
        s = rep(ENG)['samples']
        self.assertEqual(s[0]['flags']['fuel'], 'P')
        self.assertEqual(s[0]['values']['fuel'], 6.0)
        for x in s[1:]:
            self.assertEqual(x['flags']['fuel'], 'N')
            self.assertNotIn('fuel', x['values'])

    def test_models_split(self):
        self.assertEqual(rep(ENG)['models'], ['6030', 'C27'])

    def test_not_a_report(self):
        with self.assertRaises(sosread.SosReadError):
            sosread.parse(b'not a pdf')
        with self.assertRaises(sosread.SosReadError):
            sosread.parse(mini_pdf(b'BT 1 0 0 -1 10 10 Tm /F 6 Tf (HELLO) Tj ET'))

    def test_status_mapping(self):
        self.assertEqual(sosread.status_of('Monitor Compartment'), 'monitor')
        self.assertEqual(sosread.status_of('Action Required'), 'action')
        self.assertEqual(sosread.status_of('No Action Required'), 'normal')
        self.assertIsNone(sosread.status_of('INTERVAL TO MONITOR'))


# ================================================================ 2) المطابقة والحجرات والحفظ
_n = [0]


def machine(c, **kw):
    _n[0] += 1
    d = {'code': 'SOS-T%02d' % _n[0], 'type': 'قلاب', 'model': 'Z777', 'hour_meter': 1000}
    d.update(kw)
    return core.save_machine(c, DEV, d)['id']


def specs(c, model, names):
    fid = db.scalar(c, 'SELECT id FROM fluids ORDER BY id LIMIT 1')
    oils.save_specs(c, DEV, model, [{'compartment': n, 'fluid_id': fid, 'capacity_l': 10} for n in names])


class _Undo(Exception):
    pass


@contextlib.contextmanager
def scratch():
    """معاملة تُلغى في النهاية: كل اختبار يبدأ من نفس البيانات"""
    try:
        with db.tx() as c:
            yield c
            raise _Undo()
    except _Undo:
        pass


class T2Import(unittest.TestCase):
    def test_match_chassis_engine_component(self):
        with scratch() as c:
            a = machine(c, serial_no='FDX00011')
            b = machine(c, model='Z6030', engine_serial='EN900099 / EN900033')
            m = sosimport.match_machine(c, 'fdx-00011')
            self.assertEqual((m['machine_id'], m['by']), (a, 'chassis'))
            m = sosimport.match_machine(c, 'EN900033')
            self.assertEqual((m['machine_id'], m['by'], m['engine_no'], m['engines']), (b, 'engine', 2, 2))
            cid = c.execute("INSERT INTO machine_components(machine_id, name, sort, serial_no) VALUES (?,?,?,?)", (b, 'محرك أيمن', 1, 'TRX00022')).lastrowid
            m = sosimport.match_machine(c, 'TRX00022')
            self.assertEqual((m['machine_id'], m['by'], m['component_id']), (b, 'component', cid))
            self.assertIsNone(sosimport.match_machine(c, 'NOPE0001'))

    def test_preview_no_match_user_picks(self):
        with scratch() as c:
            p = sosimport.preview(c, DEV, raw(TR))
            self.assertIsNone(p['match'])
            self.assertIn('machine', p['missing'])
            mid = machine(c, model='Z992')
            p = sosimport.preview(c, DEV, raw(TR), machine_id=mid)
            self.assertEqual(p['form']['machine_id'], mid)
            self.assertEqual(p['form']['status'], 'monitor')

    def test_compartments_left_right_and_map(self):
        with scratch() as c:
            specs(c, 'Z777', ['المحرك', 'Final Drive أيسر', 'Final Drive أيمن', 'ناقل الحركة'])
            mid = machine(c, serial_no='FDX00011', model='Z777')
            p = sosimport.preview(c, DEV, raw(FD))
            self.assertEqual(p['form']['machine_id'], mid)
            self.assertEqual([o['source'] for o in p['compartments']][0], 'model')
            self.assertEqual((p['form']['compartment'], p['compartment_by']), ('Final Drive أيسر', 'guess'))   # اليسار لا اليمين
            # المستخدم يختار حجرة أخرى ويحفظ الربط ← التقرير التالي يُربط تلقائياً
            f = dict(p['form'], compartment='Final Drive أيمن')
            sosimport.commit(c, DEV, {'form': f, 'remember_map': {'lab_text': p['report']['compartment_text']}})
            self.assertEqual(sosimport.comp_map(c)['Z777|FINAL DRIVE LEFT'], 'Final Drive أيمن')
            p2 = sosimport.preview(c, DEV, raw(FD))
            self.assertEqual((p2['form']['compartment'], p2['compartment_by']), ('Final Drive أيمن', 'map'))

    def test_legacy_compartments_when_model_has_none(self):
        with scratch() as c:
            machine(c, serial_no='EN900033', model='ZNOSPEC')
            p = sosimport.preview(c, DEV, raw(ENG))
            self.assertEqual(p['compartments'][0]['source'], 'legacy')
            self.assertEqual(p['form']['compartment'], 'engine')

    def test_payload_rejects_unknown_compartment(self):
        with scratch() as c:
            specs(c, 'Z777B', ['المحرك'])
            mid = machine(c, model='Z777B')
            with self.assertRaises(AppError):
                pm.save_sample(c, DEV, {'machine_id': mid, 'compartment': 'حجرة غير معرفة', 'date': '2026-11-17', 'status': 'normal'})
            self.assertTrue(pm.save_sample(c, DEV, {'machine_id': mid, 'compartment': 'المحرك', 'date': '2026-11-17', 'status': 'normal'})['id'])

    def test_oil_hours_from_last_change_in_log(self):
        """الفخ 2 + البند 7: ساعات الزيت فارغة في التقرير ← من آخر تغيير زيت لنفس الحجرة"""
        with scratch() as c:
            specs(c, 'Z777C', ['Final Drive أيسر', 'Final Drive أيمن'])
            mid = machine(c, serial_no='FDX00011', model='Z777C')
            fid = db.scalar(c, 'SELECT id FROM fluids ORDER BY id LIMIT 1')
            ins = ('INSERT INTO lube_entries(date, machine_id, hour_meter, compartment, fluid_id, liters, kind, created_at) '
                   "VALUES (?,?,?,?,?,10,?,'x')")
            c.execute(ins, ('2026-06-01', mid, 91000, 'Final Drive أيسر', fid, 'change'))
            c.execute(ins, ('2026-09-01', mid, 92176, 'Final Drive أيسر', fid, 'change'))
            c.execute(ins, ('2026-10-01', mid, 92400, 'Final Drive أيسر', fid, 'topup'))      # الإضافة ليست تغييراً
            c.execute(ins, ('2026-10-01', mid, 92500, 'Final Drive أيمن', fid, 'change'))     # حجرة أخرى
            c.execute(ins, ('2026-12-01', mid, 92900, 'Final Drive أيسر', fid, 'change'))     # بعد تاريخ العينة
            p = sosimport.preview(c, DEV, raw(FD))
            self.assertEqual(p['form']['oil_hours'], 500)
            self.assertEqual(p['oil_hours_source'], 'log')
            self.assertNotIn('oil_hours', p['missing'])

    def test_duplicate_lab_no_and_previous_samples(self):
        with scratch() as c:
            mid = machine(c, serial_no='EN900033', model='ZENG')
            p = sosimport.preview(c, DEV, raw(ENG))
            self.assertIsNone(p['duplicate'])
            self.assertEqual(len(p['previous']), 3)
            self.assertTrue(p['previous'][0]['status_known'])
            # عينة سابقة مسجّلة مسبقاً ← تُتخطى
            pm.save_sample(c, DEV, dict(p['previous'][1]['form'], machine_id=mid, compartment='engine'))
            p = sosimport.preview(c, DEV, raw(ENG))
            self.assertEqual([x['exists'] for x in p['previous']], [False, True, False])
            r = sosimport.commit(c, DEV, {'form': p['form'], 'previous': [x['form'] for x in p['previous']]})
            self.assertEqual((r['previous_added'], len(r['previous_skipped'])), (2, 1))
            s = pm.get_sample(c, r['id'])
            self.assertEqual((s['status'], s['date'], s['result_date'], s['hour_meter'], s['oil_hours']), ('action', '2026-10-08', '2026-10-12', 8450, 250))
            self.assertEqual(s['values']['fuel'], 6.0)
            self.assertEqual(s['values']['mg'], 850)
            self.assertIn('Interp By: Test Analyst', s['notes'])
            self.assertTrue(s['notes'].startswith('6% FUEL'))
            self.assertEqual(s['oil_changed'], 1)
            # نفس التقرير مرة أخرى: الإضافة ممنوعة، والتحديث مسموح
            p = sosimport.preview(c, DEV, raw(ENG))
            self.assertEqual(p['duplicate']['id'], r['id'])
            with self.assertRaises(AppError) as e:
                sosimport.commit(c, DEV, {'form': p['form']})
            self.assertEqual(e.exception.status, 409)
            self.assertEqual(sosimport.commit(c, DEV, {'form': p['form'], 'update_id': r['id']})['id'], r['id'])
            n = db.scalar(c, 'SELECT COUNT(*) FROM oil_samples WHERE machine_id=?', (mid,))
            self.assertEqual(n, 4)

    def test_machine_extra_compartments(self):
        """حجرة إضافية لآلية واحدة: تظهر لها وحدها بجانب حجرات موديلها (الزيوت اليومية، S.O.S، غيار الصيانة)"""
        with scratch() as c:
            specs(c, 'Z777X', ['المحرك', 'Final Drive أيسر'])
            fid = db.scalar(c, 'SELECT id FROM fluids WHERE track_liters=1 ORDER BY id LIMIT 1')
            a = machine(c, serial_no='FDX00011', model='Z777X')
            b = machine(c, model='Z777X')
            with self.assertRaises(AppError):            # اسم موجود في حجرات الموديل
                oils.save_machine_specs(c, DEV, a, [{'compartment': 'المحرك', 'fluid_id': fid}])
            with self.assertRaises(AppError):            # مكرر
                oils.save_machine_specs(c, DEV, a, [{'compartment': 'مبرّد فرامل', 'fluid_id': fid}, {'compartment': 'مبرّد فرامل', 'fluid_id': fid}])
            self.assertEqual(oils.save_machine_specs(c, DEV, a, [{'compartment': 'مبرّد فرامل', 'fluid_id': fid, 'capacity_l': 40, 'interval_h': 500}])['count'], 1)
            self.assertEqual([x['compartment'] for x in oils.machine_specs(c, a)], ['المحرك', 'Final Drive أيسر', 'مبرّد فرامل'])
            self.assertEqual(len(oils.machine_specs(c, b)), 2)                    # الآلية الأخرى من نفس الموديل لا تراها
            self.assertTrue(any(x['compartment'] == 'مبرّد فرامل' for x in oils.pm_fluids(c, a, 500)))
            self.assertIn('مبرّد فرامل', pm.machine_compartments(c, a))
            self.assertNotIn('مبرّد فرامل', pm.machine_compartments(c, b))
            self.assertTrue(pm.save_sample(c, DEV, {'machine_id': a, 'compartment': 'مبرّد فرامل', 'date': '2026-11-17', 'status': 'normal'})['id'])
            with self.assertRaises(AppError):
                pm.save_sample(c, DEV, {'machine_id': b, 'compartment': 'مبرّد فرامل', 'date': '2026-11-17', 'status': 'normal'})
            opts = sosimport.compartments_for(c, a)
            self.assertEqual([o['source'] for o in opts], ['model', 'model', 'machine'])
            p = sosimport.preview(c, DEV, raw(FD), compartment='مبرّد فرامل')
            self.assertEqual(p['form']['compartment'], 'مبرّد فرامل')
            oils.save_machine_specs(c, DEV, a, [])
            self.assertEqual(len(oils.machine_specs(c, a)), 2)

    def test_legacy_conversion_plan_and_apply(self):
        """تحويل العينات القديمة: الواضح تلقائي، وأيسر/أيمن للمراجعة، والموديل بلا حجرات يبقى كما هو"""
        with scratch() as c:
            specs(c, 'Z777L', ['المحرك', 'ناقل الحركة / الجير', 'Final Drive أيسر', 'Final Drive أيمن'])
            fid = db.scalar(c, 'SELECT id FROM fluids WHERE track_liters=1 ORDER BY id LIMIT 1')
            a = machine(c, model='Z777L')
            oils.save_machine_specs(c, DEV, a, [{'compartment': 'مبرّد فرامل', 'fluid_id': fid}])
            n = machine(c, model='ZNONE')
            ids = {}
            for k in ('engine', 'transmission', 'final_drive', 'other', 'coolant'):
                ids[k] = pm.save_sample(c, DEV, {'machine_id': a, 'compartment': k, 'date': '2026-01-0%d' % (len(ids) + 1), 'status': 'normal',
                                                 'lab_no': 'LG-%s' % k})['id']
            pm.save_sample(c, DEV, {'machine_id': n, 'compartment': 'engine', 'date': '2026-01-01', 'status': 'normal'})
            p = sosimport.legacy_plan(c, DEV)
            auto = {r['id']: r['to'] for r in p['auto']}
            self.assertEqual(auto[ids['engine']], 'المحرك')
            self.assertEqual(auto[ids['transmission']], 'ناقل الحركة / الجير')
            rv = {r['id']: r for r in p['review']}
            self.assertEqual(rv[ids['final_drive']]['candidates'], ['Final Drive أيسر', 'Final Drive أيمن'])   # الجانب لا يُخمَّن
            self.assertIn('مبرّد فرامل', rv[ids['other']]['options'])
            self.assertIn(ids['coolant'], rv)
            self.assertTrue(any(x['count'] == 1 for x in p['no_model']))
            with self.assertRaises(AppError):            # حجرة غير معرّفة لهذه الآلية
                sosimport.legacy_apply(c, DEV, [{'id': ids['final_drive'], 'compartment': 'حجرة وهمية'}])
            ch = [{'id': i, 'compartment': t} for i, t in auto.items() if i in ids.values()] + [{'id': ids['final_drive'], 'compartment': 'Final Drive أيمن'}]
            self.assertEqual(sosimport.legacy_apply(c, DEV, ch)['converted'], 3)
            self.assertEqual(sosimport.legacy_apply(c, DEV, ch)['converted'], 0)        # لا يحوّل مرتين
            self.assertEqual(db.scalar(c, 'SELECT compartment FROM oil_samples WHERE id=?', (ids['final_drive'],)), 'Final Drive أيمن')
            self.assertEqual(db.scalar(c, 'SELECT compartment FROM oil_samples WHERE id=?', (ids['other'],)), 'other')   # لم يُختر: يبقى
            self.assertEqual(pm.get_sample(c, ids['engine'])['compartment_label'], 'المحرك')
            left = sosimport.legacy_plan(c, DEV)
            self.assertNotIn(ids['engine'], [r['id'] for r in left['auto']])

    def test_legacy_needs_settings_permission(self):
        u = dict(DEV)
        u.update(role='custom', perms=json.dumps(core.TEMPLATES['mech_engineer']['perms']), _perms=None)
        u.pop('_perms')
        if 'maint_settings' not in core.TEMPLATES['mech_engineer']['perms']:
            with scratch() as c:
                with self.assertRaises(AppError):
                    sosimport.legacy_plan(c, u)

    def test_rising_uses_new_elements(self):
        self.assertIn('ni', pm.EL_KEYS)
        self.assertIn('b', pm.EL_KEYS)
        self.assertEqual(len(pm.EL_KEYS), len(set(pm.EL_KEYS)))
        for k in sosread.WEAR_CODES.values():
            self.assertIn(k, pm.EL_KEYS)


# ================================================================ 3) عبر API: المعاينة لا تحفظ، والحفظ يرفق الملف
class T3Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h = harness.Server()
        cls.a = cls.h.client('dev', 'dev1234567')

    @classmethod
    def tearDownClass(cls):
        cls.h.stop()

    def test_read_then_import_attaches_file(self):
        with db.tx() as c:
            mid = machine(c, serial_no='TRX00022', model='Z992API')
        data = base64.b64encode(raw(TR)).decode()
        st, p = self.a.call('POST', '/api/pm/sos-read', {'filename': 'x.pdf', 'data': data})
        self.assertEqual(st, 200, p)
        self.assertEqual(p['match']['machine_id'], mid)
        self.assertEqual(p['form']['compartment'], 'transmission')
        with db.read() as c:
            self.assertIsNone(pm.sample_by_lab_no(c, p['form']['lab_no']))            # المعاينة لا تحفظ
        st, r = self.a.call('POST', '/api/pm/sos-import', {'filename': 'report', 'data': data, 'form': p['form'],
                                                           'previous': [x['form'] for x in p['previous']]})
        self.assertEqual(st, 200, r)
        self.assertEqual(r['previous_added'], 3)
        s = self.a.get('/api/pm/samples/%d' % r['id'])
        self.assertEqual(len(s['attachments']), 1)
        self.assertEqual(s['attachments'][0]['filename'], 'report.pdf')
        st, r2 = self.a.call('POST', '/api/pm/sos-import', {'filename': 'x.pdf', 'data': data, 'form': p['form']})
        self.assertEqual(st, 409)

    def test_read_rejects_non_report(self):
        st, r = self.a.call('POST', '/api/pm/sos-read', {'filename': 'x.pdf', 'data': base64.b64encode(b'%PDF-1.3 nothing').decode()})
        self.assertEqual(st, 400)

    def test_permission(self):
        u, pw = harness.make_user(['machines_view'], 'sosview')
        cl = self.h.client(u, pw)
        st, r = cl.call('POST', '/api/pm/sos-read', {'filename': 'x.pdf', 'data': base64.b64encode(raw(FD)).decode()})
        self.assertEqual(st, 403)

    def test_meta_lists_used_compartments(self):
        meta = self.a.get('/api/pm/meta')
        self.assertIn('used_compartments', meta)
        self.assertTrue(any(e['key'] == 'ni' for e in meta['elements']))


if __name__ == '__main__':
    r = unittest.main(exit=False, verbosity=1).result
    print('ALL PASSED' if r.wasSuccessful() else 'FAILED')
    sys.exit(0 if r.wasSuccessful() else 1)
