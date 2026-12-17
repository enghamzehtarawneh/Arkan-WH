# -*- coding: utf-8 -*-
"""بوابة صيانة الأسطول: إعدادات الورديات لكل خام ونافذة الصيانة، التشغيل اليومي والجاهزية والاستغلال وترحيل العداد،
الأعطال وحالة الآلية وزمن التوقف، عمر المكونات، «أو كل X أشهر» في الصيانة، اللوحة والنظرة الشاملة، وتصدير الشيت بمعادلاته.
التشغيل: python3 tests/test_fleet.py   (stdlib unittest فقط)"""
import datetime
import io
import json
import os
import re
import sys
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from app import core, db, fleet, fleetxlsx, pm  # noqa: E402
from app.core import AppError  # noqa: E402

DEV = harness.init_db(demo=True)


def as_role(role, extra=()):
    u = dict(DEV)
    u.update(role='custom', perms=json.dumps(core.TEMPLATES[role]['perms'] + list(extra)), _perms=None)
    u.pop('_perms')
    return u


ENG, VIEW = as_role('mech_engineer'), as_role('viewer')


def only(*perms):
    u = dict(DEV)
    u.update(role='custom', perms=json.dumps(list(perms)))
    u.pop('_perms', None)
    return u
DAY = datetime.date.today().isoformat()   # البيانات التجريبية تنتهي أمس


def machines(c, n=2, site=None):
    q = "SELECT * FROM machines WHERE active=1 AND status<>'خارج الخدمة'" + (' AND site=?' if site else '') + ' ORDER BY code LIMIT ?'
    return db.all_rows(c, q, ((site, n) if site else (n,)))


class T01Settings(unittest.TestCase):
    def test_shift_overlap_and_per_site(self):
        with db.tx() as c:
            s = fleet.get_settings(c)
            site = s['sites'][0]['site'] if s['sites'] else 'خام 14'
            out = fleet.save_settings(c, DEV, {'shift1': '06:00-18:00', 'shift2': '18:00-06:00', 'maint': '05:00-07:00', 'target_avail': 90, 'target_util': 70,
                                               'sites': [{'site': site, 'shift1': '07:00-17:00', 'shift2': '', 'maint': '07:00-08:00'}]})
            g = out['global']['shifts']
            self.assertEqual(g[0]['sched_h'], 11.0)        # 06-18 مع نافذة 05-07 ← تداخل ساعة
            self.assertEqual(g[1]['sched_h'], 11.0)        # 18-06 مع نافذة 05-07 ← تداخل ساعة بعد منتصف الليل
            sc = fleet.site_config(c, site)
            self.assertEqual([x['sched_h'] for x in sc['shifts']], [9.0])   # وردية واحدة 10 ساعات − ساعة صيانة
            self.assertRaises(AppError, fleet.save_settings, c, DEV, {'shift1': '25:00-06:00'})
            self.assertRaises(AppError, fleet.save_settings, c, only('wo_view'), {'shift1': '06:00-18:00'})
            fleet.save_settings(c, DEV, {'shift1': '06:00-18:00', 'shift2': '18:00-06:00', 'maint': '', 'sites': []})


class T02Daily(unittest.TestCase):
    def test_day_save_availability_and_meter(self):
        with db.tx() as c:
            m1, m2 = machines(c, 2)
            d = fleet.day_sheet(c, {'date': DAY, 'shift': 1})
            self.assertTrue(any(r['machine_id'] == m1['id'] for r in d['rows']))
            start = m1['hour_meter'] or 0
            fleet.save_day(c, ENG, {'date': DAY, 'shift': 1, 'rows': [
                {'machine_id': m1['id'], 'close_meter': start + 10, 'sched_hours': 12, 'down_hours': 1.5, 'down_kind': 'breakdown', 'reason': 'تسريب'},
                {'machine_id': m2['id'], 'close_meter': (m2['hour_meter'] or 0) + 8, 'sched_hours': 12, 'down_hours': 2, 'down_kind': 'pm'}]})
            o = db.one(c, 'SELECT * FROM fleet_ops WHERE machine_id=? AND date=? AND shift=1', (m1['id'], DAY))
            self.assertEqual(o['op_hours'], 10)
            self.assertEqual(db.one(c, 'SELECT hour_meter FROM machines WHERE id=?', (m1['id'],))['hour_meter'], start + 10)
            o2 = db.one(c, 'SELECT * FROM fleet_ops WHERE machine_id=? AND date=? AND shift=1', (m2['id'], DAY))
            self.assertEqual((o2['pm_hours'], o2['down_hours']), (2, 0))
            # الوردية الثانية تبدأ من العداد الختامي للأولى
            d2 = fleet.day_sheet(c, {'date': DAY, 'shift': 2})
            r = next(x for x in d2['rows'] if x['machine_id'] == m1['id'])
            self.assertEqual(r['open_meter'], start + 10)
            # إعادة الحفظ تعدّل ولا تكرر
            fleet.save_day(c, ENG, {'date': DAY, 'shift': 1, 'rows': [{'machine_id': m1['id'], 'close_meter': start + 11, 'sched_hours': 12, 'down_hours': 1, 'reason': 'تسريب'}]})
            self.assertEqual(db.scalar(c, 'SELECT COUNT(*) FROM fleet_ops WHERE machine_id=? AND date=? AND shift=1', (m1['id'], DAY)), 1)
            dash = fleet.dashboard(c, {'from': DAY, 'to': DAY})
            row = next(x for x in dash['rows'] if x['machine_id'] == m1['id'])
            self.assertAlmostEqual(row['avail'], (12 - 1) / 12 * 100, 4)
            self.assertAlmostEqual(row['util'], 11 / 12 * 100, 4)
            row2 = next(x for x in dash['rows'] if x['machine_id'] == m2['id'])
            self.assertAlmostEqual(row2['avail'], 100.0, 4)      # الصيانة المخططة تُخصم من المجدول ولا تُحسب توقفاً
            self.assertAlmostEqual(row2['util'], 8 / 10 * 100, 4)

    def test_validation(self):
        with db.tx() as c:
            m = machines(c, 3)[2]
            hm = m['hour_meter'] or 0
            bad = [{'close_meter': hm - 5}, {'close_meter': hm + 30}, {'close_meter': hm + 5, 'down_hours': 3}, {'close_meter': hm + 2, 'sched_hours': 14}]
            for b in bad:
                b.update(machine_id=m['id'])
                self.assertRaises(AppError, fleet.save_day, c, ENG, {'date': DAY, 'shift': 1, 'rows': [b]})
            future = (datetime.date.today() + datetime.timedelta(days=2)).isoformat()
            self.assertRaises(AppError, fleet.save_day, c, ENG, {'date': future, 'shift': 1, 'rows': [{'machine_id': m['id'], 'close_meter': hm + 1}]})
            self.assertRaises(AppError, fleet.save_day, c, VIEW, {'date': DAY, 'shift': 1, 'rows': [{'machine_id': m['id'], 'close_meter': hm + 1}]})


class T03Breakdowns(unittest.TestCase):
    def test_open_close_status_downtime(self):
        with db.tx() as c:
            m = machines(c, 4)[3]
            start = (datetime.datetime.now() - datetime.timedelta(hours=5)).strftime('%Y-%m-%d %H:%M')
            w = fleet.create_wo(c, ENG, {'machine_id': m['id'], 'description': 'ارتفاع حرارة المحرك', 'category': 'engine', 'severity': 'critical',
                                         'is_down': 1, 'down_start': start})
            self.assertTrue(w['no'].startswith('WO-'))
            self.assertEqual(db.one(c, 'SELECT status FROM machines WHERE id=?', (m['id'],))['status'], fleet.DOWN_STATUS)
            self.assertGreater(fleet.get_wo(c, w['id'])['downtime_now'], 4.9)
            today = datetime.date.today().isoformat()
            sh = fleet.site_config(c, m['site'])['shifts'][0]
            sug = fleet._down_suggest(c, m['id'], today, sh)
            self.assertTrue(sug is None or sug['wo_id'] == w['id'])
            fleet.update_wo(c, ENG, w['id'], {'status': 'on_hold'})
            self.assertEqual(len(fleet.parts_availability(c, {})['waiting']) >= 1, True)
            self.assertRaises(AppError, fleet.close_wo, c, ENG, w['id'], {})            # الإجراء التصحيحي إلزامي
            end = (datetime.datetime.now() - datetime.timedelta(hours=1)).strftime('%Y-%m-%d %H:%M')
            x = fleet.close_wo(c, ENG, w['id'], {'down_end': end, 'done_notes': 'تنظيف الرديتر', 'root_cause': 'انسداد'})
            self.assertEqual(x['status'], 'done')
            self.assertAlmostEqual(x['downtime_hours'], 4.0, 1)
            self.assertEqual(db.one(c, 'SELECT status FROM machines WHERE id=?', (m['id'],))['status'], fleet.RUN_STATUS)
            self.assertRaises(AppError, fleet.update_wo, c, ENG, x['id'], {'description': 'x'})
            w2 = fleet.create_wo(c, ENG, {'machine_id': m['id'], 'description': 'فحص', 'is_down': 0})
            self.assertRaises(AppError, fleet.cancel_wo, c, ENG, w2['id'], '')
            fleet.cancel_wo(c, ENG, w2['id'], 'بلاغ مكرر')
            # البلاغ يُؤرَّخ بيوم بداية التوقف (قبل 5 ساعات): قبل الساعة 5 صباحاً يكون أمس، فالمدى من يوم البداية حتى اليوم
            dash = fleet.dashboard(c, {'from': start[:10], 'to': today})
            self.assertTrue(any(b['category'] == 'engine' for b in dash['by_category']))


class T04Components(unittest.TestCase):
    def test_life_and_remaining(self):
        with db.tx() as c:
            comp = db.one(c, 'SELECT c.id, c.machine_id FROM machine_components c JOIN machines m ON m.id=c.machine_id WHERE c.hidden=0 AND m.active=1 LIMIT 1')
            if not comp:
                mid = machines(c, 1)[0]['id']
                cid = c.execute("INSERT INTO machine_components(machine_id, name, sort) VALUES (?, 'المحرك', 1)", (mid,)).lastrowid
                comp = {'id': cid, 'machine_id': mid}
            hm = db.one(c, 'SELECT hour_meter FROM machines WHERE id=?', (comp['machine_id'],))['hour_meter'] or 0
            c.execute("INSERT INTO comp_events(component_id, machine_id, date, machine_hm, kind, created_at) VALUES (?,?,?,?, 'install', ?)",
                      (comp['id'], comp['machine_id'], '2026-01-01', max(0, hm - 950), core.now_ts()))
            fleet.save_life(c, DEV, {'component_id': comp['id'], 'life_hours': 1000})
            r = next(x for x in fleet.components(c, {}) if x['id'] == comp['id'])
            self.assertEqual(r['life_hours'], 1000)
            self.assertAlmostEqual(r['remaining'], 1000 - (hm - max(0, hm - 950)), 4)
            self.assertEqual(r['state'], 'monitor' if hm >= 950 else r['state'])
            self.assertRaises(AppError, fleet.save_life, c, only('wo_view'), {'component_id': comp['id'], 'life_hours': 5})


class T05PmMonths(unittest.TestCase):
    def test_months_whichever_first(self):
        with db.tx() as c:
            m = db.one(c, 'SELECT m.* FROM machines m WHERE EXISTS (SELECT 1 FROM pm_plans p WHERE p.machine_id=m.id) LIMIT 1')
            if not m:
                self.skipTest('لا توجد برامج صيانة')
            plans = pm.get_plans(c, m['id'])['plans']
            payload = [{'interval': p['interval'], 'active': p['active'], 'label': p['label'], 'months': 6 if i == 0 else 0,
                        'items': [{'item_id': it['item_id'], 'qty': it['qty']} for it in p['items']]} for i, p in enumerate(plans)]
            pm.save_plans(c, DEV, m['id'], payload)
            self.assertEqual(pm.get_plans(c, m['id'])['plans'][0]['months'], 6)
            old = (datetime.date.today() - datetime.timedelta(days=400)).isoformat()
            iv = plans[0]['interval']
            c.execute("INSERT INTO pm_services(no, machine_id, date, hour_meter, level, intervals, status, created_by, created_at) VALUES (?,?,?,?,?,?, 'active', ?, ?)",
                      ('PM-T-1', m['id'], old, m['hour_meter'] or 0, iv, str(iv), DEV['id'], core.now_ts()))
            d = pm.machine_due(c, db.one(c, 'SELECT * FROM machines WHERE id=?', (m['id'],)))
            self.assertTrue(d['due_date'])
            self.assertEqual(d['state'], 'overdue')      # مرّت المدة رغم أن الساعات لم تكتمل
            self.assertRaises(AppError, pm.save_plans, c, DEV, m['id'], [dict(payload[0], months=99)])


class T06Export(unittest.TestCase):
    def test_export_same_template_with_formulas(self):
        with db.tx() as c:
            data, name = fleetxlsx.export(c, {'from': DAY, 'to': datetime.date.today().isoformat()})
        self.assertTrue(name.endswith('.xlsx'))
        z = zipfile.ZipFile(io.BytesIO(data))
        names = z.namelist()
        self.assertNotIn('xl/calcChain.xml', names)
        wb = z.read('xl/workbook.xml').decode()
        for s in ('Dashboard', 'Equipment Register', 'Daily Operations', 'Major Parts', 'Planned Maintenance', 'Unplanned Maintenance'):
            self.assertIn('name="%s"' % s, wb)
        self.assertIn('fullCalcOnLoad="1"', wb)
        daily = z.read('xl/worksheets/sheet3.xml').decode()
        self.assertIn('<f>IF(OR(E5="",F5=""),"",MAX(0,F5-E5))</f>', daily)     # معادلة الشيت الأصلية حية
        self.assertIn('t="inlineStr"', daily)
        reg = z.read('xl/worksheets/sheet2.xml').decode()
        with db.read() as c:
            n = db.scalar(c, 'SELECT COUNT(*) FROM machines WHERE active=1')
        self.assertEqual(len(re.findall(r'<c r="A\d+"[^>]*t="inlineStr"', reg)), n)
        self.assertNotIn('Eng.Hamzeh', wb)

    def test_ranges_grow(self):
        rows = [{'A': datetime.date(2026, 12, 1), 'B': 'X-%d' % i, 'E': 1, 'F': 2, 'H': 10, 'I': 0} for i in range(700)]
        z = zipfile.ZipFile(io.BytesIO(fleetxlsx.build({'daily': rows}, 45)))
        daily = z.read('xl/worksheets/sheet3.xml').decode()
        self.assertIn('MAX(0,F704-E704)', daily)
        dash = z.read('xl/worksheets/sheet1.xml').decode()
        self.assertIn("'Daily Operations'!$B$5:$B$724", dash)
        self.assertIn("'Equipment Register'!A40", dash)                     # صف لكل آلية في اللوحة (45 آلية)
        self.assertEqual(fleetxlsx.shift_formula('IF(A5="B5",$C$5,D5)', 3), 'IF(A8="B5",$C$5,D8)')


class T07Api(unittest.TestCase):
    def test_http(self):
        h = harness.Server()
        a = h.client('dev', 'dev1234567')
        for p in ('/api/fleet/meta', '/api/fleet/dashboard', '/api/fleet/overview', '/api/fleet/day?shift=1', '/api/fleet/wo', '/api/fleet/register',
                  '/api/fleet/components', '/api/fleet/parts', '/api/fleet/settings'):
            st, d = a.call('GET', p)
            self.assertEqual(st, 200, (p, d))
        st, d = a.call('GET', '/api/fleet/export')
        self.assertEqual(st, 200)
        self.assertEqual(d[:2], b'PK')
        h.stop()


if __name__ == '__main__':
    r = unittest.main(exit=False, verbosity=1).result
    print('\nALL PASSED' if r.wasSuccessful() else '\nFAILED')
    sys.exit(0 if r.wasSuccessful() else 1)
