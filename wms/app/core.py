# -*- coding: utf-8 -*-
"""منطق العمل: الأصناف، السندات والتكلفة، طلبات الشراء، الفواتير، أوامر العمل، الجرد"""
import datetime
import hashlib
import json
import re
import secrets

from . import config
from .db import all_rows, norm, one, scalar


class AppError(Exception):
    def __init__(self, message, status=400, code=''):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


EPS = 1e-9
# ---------------------------------------------------------------- الصلاحيات
PERM_GROUPS = [
    ('عام', [('dashboard', 'عرض لوحة التحكم'), ('costs_view', 'عرض التكاليف والأسعار والقيم المالية'),
             ('assistant', 'استخدام المساعد الذكي «عيد»'), ('export', 'التصدير إلى Excel'),
             ('sys_status', 'عرض تفاصيل حالة النظام: الجهاز الاحتياطي والنسخ الاحتياطية')]),
    ('الأصناف والمخزون', [('items_view', 'عرض الأصناف والأرصدة وبطاقة الصنف'),
                           ('items_manage', 'إضافة وتعديل الأصناف والفئات والاستيراد من Excel')]),
    ('الآليات', [('machines_view', 'عرض الآليات ومراكز الكلفة'), ('machines_manage', 'إضافة وتعديل الآليات')]),
    ('حركات المستودع', [('issue_create', 'صرف مواد (سند صرف)'), ('receipt_create', 'إدخال/استلام مواد (سند إدخال)'),
                         ('return_create', 'إرجاع مواد من آلية'), ('adjust_create', 'تسوية مخزنية / إتلاف'),
                         ('vouchers_view', 'عرض كل السندات'), ('vouchers_cancel', 'إلغاء السندات'),
                         ('backdate', 'إدخال سند بتاريخ أو وقت سابق')]),
    ('الصرف لجهات خارجية', [('external_view', 'عرض سندات الصرف لجهات خارجية وتقريرها'),
                            ('external_issue', 'الصرف لمقاول فرعي أو مشروع آخر وتسوية المبالغ')]),
    ('طلبات الشراء', [('pr_view', 'عرض طلبات الشراء'), ('pr_create', 'إنشاء وتعديل ومتابعة طلبات الشراء'),
                      ('pr_approve', 'اعتماد أو رفض طلبات الشراء')]),
    ('الفواتير', [('invoices_view', 'عرض الفواتير'), ('invoices_manage', 'تسجيل وتعديل الفواتير ومرفقاتها'),
                  ('payments', 'تسجيل وحذف الدفعات')]),  # مخفية في الواجهة: السداد من إدارة الشركة
    ('الصيانة الفنية', [('wo_view', 'عرض الصيانة والعينات والإطارات'), ('wo_manage', 'تسجيل الصيانة والعدادات والعينات والإطارات ونماذج الزيوت'),
                        ('maint_settings', 'إعدادات الصيانة: برامج الصيانة، والسوائل وحجرات الموديلات، ونقاط التزويد'),
                        ('fleet_entry', 'إدخال التشغيل اليومي وبلاغات الأعطال (بوابة الأسطول)')]),
    ('الإطارات والقطع المستعملة والإصلاحات', [('units_view', 'عرض سجل الإطارات والقطع المستعملة والإصلاحات'),
                                              ('units_manage', 'تسجيل وتركيب وفك الإطارات والقطع وإرسالها للإصلاح')]),
    ('الجرد', [('stocktake', 'إنشاء الجرد وإدخال الكميات المعدودة'), ('stocktake_approve', 'اعتماد الجرد وترحيل الفروقات')]),
    ('التقارير والبيانات', [('reports', 'عرض التقارير'), ('audit_view', 'عرض سجل العمليات'),
                            ('master_data', 'إدارة الموظفين والموردين')]),
]
PERMS = {k: (g, label) for g, items in PERM_GROUPS for k, label in items}
TEMPLATES = {
    'admin': {'label': 'مدير النظام', 'perms': list(PERMS)},
    'manager': {'label': 'مدير المشروع', 'perms': [
        'dashboard', 'sys_status', 'costs_view', 'assistant', 'export', 'items_view', 'machines_view', 'vouchers_view', 'vouchers_cancel',
        'external_view', 'pr_view', 'pr_approve', 'invoices_view', 'wo_view', 'stocktake_approve', 'reports', 'audit_view', 'units_view']},
    'maint_manager': {'label': 'مدير الصيانة', 'perms': [
        'dashboard', 'sys_status', 'costs_view', 'assistant', 'export', 'items_view', 'machines_view', 'machines_manage', 'vouchers_view',
        'pr_view', 'pr_create', 'pr_approve', 'wo_view', 'wo_manage', 'maint_settings', 'reports', 'master_data', 'units_view', 'units_manage', 'fleet_entry']},
    'mech_engineer': {'label': 'مهندس ميكانيك', 'perms': [
        'dashboard', 'costs_view', 'assistant', 'export', 'items_view', 'machines_view', 'machines_manage', 'vouchers_view',
        'pr_view', 'pr_create', 'wo_view', 'wo_manage', 'maint_settings', 'reports', 'units_view', 'units_manage', 'fleet_entry']},
    'store_manager': {'label': 'مدير مستودع', 'perms': [
        'dashboard', 'costs_view', 'assistant', 'export', 'items_view', 'items_manage', 'machines_view', 'issue_create',
        'receipt_create', 'return_create', 'adjust_create', 'vouchers_view', 'vouchers_cancel', 'backdate', 'external_view',
        'external_issue', 'pr_view', 'pr_create', 'invoices_view', 'wo_view', 'stocktake', 'stocktake_approve', 'reports',
        'audit_view', 'master_data', 'units_view', 'units_manage']},
    'storekeeper': {'label': 'أمين مستودع', 'perms': [
        'dashboard', 'costs_view', 'assistant', 'export', 'items_view', 'items_manage', 'machines_view', 'issue_create',
        'receipt_create', 'return_create', 'vouchers_view', 'pr_view', 'pr_create', 'wo_view', 'stocktake', 'reports',
        'master_data', 'units_view', 'units_manage']},
    'store_assistant': {'label': 'مساعد أمين مستودع', 'perms': [
        'items_view', 'machines_view', 'issue_create', 'return_create', 'stocktake', 'units_view']},
    'maintenance': {'label': 'مشرف صيانة', 'perms': [
        'dashboard', 'assistant', 'items_view', 'machines_view', 'machines_manage', 'vouchers_view', 'pr_view', 'pr_create',
        'wo_view', 'wo_manage', 'reports', 'units_view', 'units_manage', 'fleet_entry']},
    'accountant': {'label': 'محاسب', 'perms': [
        'dashboard', 'costs_view', 'export', 'items_view', 'machines_view', 'vouchers_view', 'pr_view', 'invoices_view',
        'invoices_manage', 'payments', 'reports', 'master_data', 'units_view']},
    'viewer': {'label': 'اطلاع فقط', 'perms': [
        'dashboard', 'items_view', 'machines_view', 'vouchers_view', 'pr_view', 'wo_view', 'reports', 'units_view']},
}
ROLES = dict([('developer', 'المبرمج — مخطط النظام')] + [(k, v['label']) for k, v in TEMPLATES.items()] + [('custom', 'صلاحيات مخصصة')])
SUPER = ('developer', 'admin')
VTYPE_PERM = {'OUT': 'issue_create', 'IN': 'receipt_create', 'RET': 'return_create', 'ADJ': 'adjust_create', 'OPEN': 'items_manage',
              'EXT': 'external_issue', 'CUS': 'issue_create', 'CUR': 'return_create'}
VTYPES = {'IN': 'إدخال', 'OUT': 'إخراج', 'RET': 'إرجاع', 'ADJ': 'تسوية', 'OPEN': 'رصيد افتتاحي', 'EXT': 'صرف لجهة خارجية',
          'CUS': 'تسليم عهدة', 'CUR': 'إرجاع عهدة'}
CUSTODY_COND = {'good': 'سليمة', 'damaged': 'تالفة', 'lost': 'مفقودة'}
PARTY_KINDS = {'subcontractor': 'مقاول فرعي', 'project': 'مشروع آخر', 'other': 'جهة أخرى'}
VPREFIX = {'IN': 'IN', 'OUT': 'OUT', 'RET': 'RET', 'ADJ': 'ADJ', 'OPEN': 'OPN', 'EXT': 'EXT', 'CUS': 'CUS', 'CUR': 'CUR'}
PR_STATUS = {'pending': 'بانتظار الاعتماد', 'approved': 'معتمد', 'rejected': 'مرفوض',
             'ordered': 'تم الطلب من المورد', 'partial': 'مستلم جزئياً', 'received': 'مستلم بالكامل',
             'cancelled': 'ملغى'}
PR_OPEN = ('pending', 'approved', 'ordered', 'partial')
WO_STATUS = {'open': 'مفتوح', 'in_progress': 'قيد التنفيذ', 'waiting_parts': 'بانتظار قطع',
             'done': 'منجز', 'cancelled': 'ملغى'}
WO_OPEN = ('open', 'in_progress', 'waiting_parts')
INV_STATUS = {'unpaid': 'غير مدفوعة', 'partial': 'مدفوعة جزئياً', 'paid': 'مدفوعة', 'cancelled': 'ملغاة'}
PRIORITIES = {'normal': 'عادي', 'urgent': 'عاجل', 'emergency': 'طارئ'}
DEFAULT_CATEGORIES = ['فلاتر', 'زيوت وشحوم وسوائل', 'قطع محرك', 'نظام هيدروليك', 'نقل الحركة والمحاور',
                      'فرامل', 'كهرباء وحساسات', 'أدوات القطع الأرضية (GET)', 'إطارات وجنوط',
                      'سيور وخراطيم', 'براغي وعدد تثبيت', 'مواد استهلاكية', 'عِدد وأدوات الورشة']
CATEGORY_META = {'فلاتر': ('filters', 'Filters'), 'زيوت وشحوم وسوائل': ('oils', 'Oils, Greases & Fluids'),
                 'قطع محرك': ('parts', 'Engine Parts'), 'نظام هيدروليك': ('parts', 'Hydraulic System'),
                 'نقل الحركة والمحاور': ('parts', 'Powertrain & Axles'), 'فرامل': ('parts', 'Brakes'),
                 'كهرباء وحساسات': ('parts', 'Electrical & Sensors'), 'أدوات القطع الأرضية (GET)': ('parts', 'Ground Engaging Tools (GET)'),
                 'إطارات وجنوط': ('tires', 'Tires & Rims'), 'سيور وخراطيم': ('parts', 'Belts & Hoses'),
                 'براغي وعدد تثبيت': ('parts', 'Bolts & Fasteners'), 'مواد استهلاكية': ('consumables', 'Consumables'),
                 'عِدد وأدوات الورشة': ('tools', 'Workshop Tools')}
SECTIONS = {'filters': 'الفلاتر', 'oils': 'الزيوت والشحوم', 'tires': 'الإطارات', 'parts': 'قطع الغيار', 'consumables': 'المواد الاستهلاكية', 'tools': 'العِدد والأدوات'}


# ================================================================ أدوات عامة
def now():
    return datetime.datetime.now()


REF_RX = re.compile(r'^[A-Za-z0-9_-]{8,64}$')


def once(conn, user, ref, kind, payload, fn):
    """منع ازدواج الحفظ: إن وصل نفس مرجع الحفظ (client_ref) مرة ثانية — إعادة ضغط «حفظ» بعد انقطاع الشبكة قبل وصول الرد،
    أو ضغطتان متتاليتان — يُعاد الرد الأول ولا يُدخل شيء جديد. يُحفظ المرجع داخل نفس المعاملة، فإن فشل الحفظ لا يُحفظ المرجع."""
    if not ref:
        return fn()
    ref = str(ref)
    if not REF_RX.match(ref):
        raise AppError('مرجع الحفظ غير صالح')
    h = hashlib.sha1(json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode('utf-8')).hexdigest()
    row = one(conn, 'SELECT kind, body_hash, result FROM request_refs WHERE user_id=? AND ref=?', (user['id'], ref))
    if row:
        if row['kind'] != kind or row['body_hash'] != h:
            raise AppError('هذا الحفظ وصل إلى الخادم سابقاً ثم تغيّرت البيانات. حدّث الصفحة لترى ما حُفظ، ثم أدخل التعديل من جديد.', 409, 'ref_changed')
        res = json.loads(row['result'])
        if isinstance(res, dict):
            res['duplicate'] = True
        return res
    res = fn()
    ts = now_ts()
    conn.execute('INSERT INTO request_refs(user_id, ref, kind, body_hash, result, created_at) VALUES (?,?,?,?,?,?)',
                 (user['id'], ref, kind, h, json.dumps(res, ensure_ascii=False, default=str), ts))
    old = (datetime.datetime.now() - datetime.timedelta(days=30)).strftime('%Y-%m-%d')
    conn.execute('DELETE FROM request_refs WHERE created_at < ?', (old,))
    return res


def now_ts():
    return now().strftime('%Y-%m-%d %H:%M:%S')


def today():
    return now().strftime('%Y-%m-%d')


def r6(x):
    return round(float(x or 0), 6)


def fq(x):
    """تنسيق كمية للرسائل"""
    x = float(x or 0)
    return ('%.3f' % x).rstrip('0').rstrip('.') if abs(x - round(x)) > EPS else str(int(round(x)))


def text(v, maxlen=500):
    return ('' if v is None else str(v)).strip()[:maxlen]


def req_text(v, field, maxlen=500):
    t = text(v, maxlen)
    if not t:
        raise AppError('الحقل "%s" مطلوب' % field)
    return t


def num(v, field, allow_none=False, min_value=None):
    if v is None or (isinstance(v, str) and v.strip() == ''):
        if allow_none:
            return None
        raise AppError('الحقل "%s" مطلوب' % field)
    try:
        x = float(str(v).replace(',', '').translate(str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')))
    except (TypeError, ValueError):
        raise AppError('قيمة غير صحيحة في "%s"' % field)
    if x != x or x in (float('inf'), float('-inf')):
        raise AppError('قيمة غير صحيحة في "%s"' % field)
    if min_value is not None and x < min_value - EPS:
        raise AppError('"%s" يجب ألا يقل عن %s' % (field, fq(min_value)))
    return x


def int_or_none(v):
    try:
        i = int(v)
        return i if i > 0 else None
    except (TypeError, ValueError):
        return None


def int_or(v, default):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def valid_date(v, field='التاريخ', allow_empty=False):
    v = text(v, 10)
    if not v:
        if allow_empty:
            return ''
        raise AppError('"%s" مطلوب' % field)
    if not DATE_RE.match(v):
        raise AppError('صيغة "%s" غير صحيحة (YYYY-MM-DD)' % field)
    try:
        datetime.date(int(v[:4]), int(v[5:7]), int(v[8:10]))
    except ValueError:
        raise AppError('"%s" غير صحيح' % field)
    return v


def valid_time(v):
    v = text(v, 8)
    if not v:
        return now().strftime('%H:%M')
    m = re.match(r'^(\d{1,2}):(\d{2})', v)
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise AppError('صيغة الوقت غير صحيحة')
    return '%02d:%02d' % (int(m.group(1)), int(m.group(2)))


def add_days(d, n):
    return (datetime.date.fromisoformat(d) + datetime.timedelta(days=n)).isoformat()


def like(q):
    return '%' + norm(q) + '%'


# ================================================================ الصلاحيات والمستخدمين
def user_perms(user):
    if not user:
        return set()
    if user.get('role') in SUPER:
        return set(PERMS)
    cached = user.get('_perms')
    if cached is None:
        try:
            cached = set(p for p in json.loads(user.get('perms') or '[]') if p in PERMS)
        except (ValueError, TypeError):
            cached = set()
        user['_perms'] = cached
    return cached


def has(user, *perms):
    up = user_perms(user)
    return any(p in up for p in perms)


def need(user, *perms):
    if not has(user, *perms):
        raise AppError('ليست لديك صلاحية: %s' % ' أو '.join(PERMS[p][1] for p in perms if p in PERMS), 403)


MONEY_KEYS = {
    'avg_cost', 'last_cost', 'value', 'unit_cost', 'total', 'total_value', 'cost_month', 'cost_year', 'cost_all',
    'services_year', 'stock_value', 'month_issues', 'month_receipts', 'unpaid_total', 'est_price', 'est_total', 'est_cost',
    'labor_cost', 'external_cost', 'parts_cost', 'total_cost', 'diff_value', 'amount', 'tax', 'paid', 'remaining',
    'received_value', 'grand_total', 'issued', 'returned', 'net_parts', 'labor', 'external', 'parts', 'cost_per_hour',
    'share', 'aging', 'opening_value', 'estimated_order_cost', 'remaining_total', 'cost_this_month', 'cost_this_year',
    'by_category', 'by_month', 'by_machine', 'by_receiver', 'by_user', 'by_supplier', 'sums', 'monthly', 'top_machines',
    'due_invoices', 'totals', 'move_value', 'pm_cost', 'oil_cost', 'cost_per_meter', 'partial_cost', 'avg_set_cost'}
KEEP_LISTS = {'by_category', 'by_month'}
# قاعدة عامة: أي حقل رقمي يدل اسمه على مبلغ يُعدّ مالياً تلقائياً — فلا تحتاج الوحدات الجديدة لتذكّر إضافته إلى MONEY_KEYS
MONEY_NAME = re.compile(r'(^|_)(cost|costs|value|price|amount|charge|paid|spend|spent)($|_)')
NOT_MONEY = {'total_hours', 'total_in', 'total_out', 'total_barrels', 'total_liters', 'tax_rate', 'balance', 'cost_center'}


def is_money_key(k, v):
    if k in MONEY_KEYS:
        return True
    return (k not in NOT_MONEY and isinstance(k, str) and MONEY_NAME.search(k) is not None
            and (v is None or (isinstance(v, (int, float)) and not isinstance(v, bool))))


def strip_money(obj):
    """يحذف كل الحقول المالية من الاستجابة للمستخدم الذي لا يملك صلاحية عرض التكاليف"""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if is_money_key(k, v) and not (k in KEEP_LISTS and isinstance(v, list) and v and 'qty' in (v[0] or {})):
                continue
            out[k] = strip_money(v)
        return out
    if isinstance(obj, list):
        return [strip_money(x) for x in obj]
    return obj


def must_admin(user):
    if not user or user.get('role') not in SUPER:
        raise AppError('هذه العملية لمدير النظام فقط', 403)


def must_dev(user):
    if not user or user.get('role') != 'developer':
        raise AppError('هذه العملية خاصة بالمبرمج (مخطط النظام) فقط', 403)


def make_recovery_key():
    alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    raw = ''.join(secrets.choice(alphabet) for _ in range(20))
    return '-'.join(raw[i:i + 5] for i in range(0, 20, 5))


def recovery_hash(key, salt):
    return hashlib.pbkdf2_hmac('sha256', re.sub(r'[^A-Z0-9]', '', (key or '').upper()).encode(), bytes.fromhex(salt), 150000).hex()


def recover_developer(conn, username, key, new_password):
    s = get_settings(conn)
    dev = one(conn, "SELECT * FROM users WHERE role='developer' AND username=?", (text(username, 40),))
    salt, h = s.get('dev_recovery_salt') or '', s.get('dev_recovery_hash') or ''
    if not dev or not salt or not secrets.compare_digest(recovery_hash(key, salt), h):
        raise AppError('اسم المستخدم أو مفتاح الاسترداد غير صحيح')
    check_new_password(new_password, dev['username'], developer=True)
    ph, ps = hash_pw(new_password)
    conn.execute('UPDATE users SET pw_hash=?, pw_salt=?, active=1 WHERE id=?', (ph, ps, dev['id']))
    conn.execute('DELETE FROM sessions WHERE user_id=?', (dev['id'],))
    audit(conn, dev, 'recover', 'user', dev['id'], 'استعادة حساب المبرمج بمفتاح الاسترداد')
    return dev


PBKDF2_ITERS = 600000          # توصية OWASP الحالية لـ PBKDF2-SHA256
PBKDF2_OLD = 120000            # كلمات المرور المحفوظة قبل 1.0.0-20261210.4 (تُرقّى تلقائياً عند الدخول)
PW_MIN, PW_MIN_DEV = 8, 10
WEAK_PW = {'12345678', '123456789', '1234567890', '87654321', '0123456789', 'password', 'password1', 'password123',
           'qwerty123', 'qwertyuiop', 'abc12345', 'abcd1234', 'admin123', 'admin1234', 'iloveyou', '11223344', '1q2w3e4r'}


def hash_pw(pw, salt=None):
    """يعيد (البصمة، الملح). الملح يحمل عدد التكرارات: '600000$<hex>'؛ الملح القديم بلا رقم = 120000"""
    if salt and '$' in salt:
        iters, raw = salt.split('$', 1)
        iters = int(iters)
    elif salt:
        iters, raw = PBKDF2_OLD, salt
    else:
        iters, raw = PBKDF2_ITERS, secrets.token_hex(16)
        salt = '%d$%s' % (iters, raw)
    h = hashlib.pbkdf2_hmac('sha256', pw.encode('utf-8'), bytes.fromhex(raw), iters).hex()
    return h, salt


def check_pw(pw, h, salt):
    try:
        return secrets.compare_digest(hash_pw(pw or '', salt)[0], h)
    except Exception:
        return False


def pw_outdated(salt):
    return not (salt and salt.startswith('%d$' % PBKDF2_ITERS))


def check_new_password(pw, username='', developer=False):
    """سياسة كلمات المرور الجديدة (الحالية تبقى صالحة)"""
    pw = pw or ''
    low = pw.lower()
    n = PW_MIN_DEV if developer else PW_MIN
    if len(pw) < n:
        raise AppError('كلمة مرور المبرمج يجب أن تكون 10 أحرف على الأقل' if developer else 'كلمة المرور يجب أن تكون 8 أحرف على الأقل')
    if username and low == (username or '').strip().lower():
        raise AppError('كلمة المرور لا يجوز أن تطابق اسم المستخدم')
    if len(set(pw)) < 3 or low in WEAK_PW or low in '01234567890' or low in '98765432109' or low in 'abcdefghijklmnopqrstuvwxyz':
        raise AppError('كلمة المرور سهلة التخمين، اختر كلمة أخرى')


def public_user(u):
    return {'id': u['id'], 'username': u['username'], 'full_name': u['full_name'], 'role': u['role'],
            'role_label': ROLES.get(u['role'], u['role']), 'active': u['active'], 'perms': sorted(user_perms(dict(u))),
            'is_developer': u['role'] == 'developer', 'is_admin': u['role'] in SUPER,
            'created_at': u.get('created_at')}


def get_settings(conn):
    return {r['key']: r['value'] for r in conn.execute('SELECT key, value FROM settings')}


def set_setting(conn, key, value):
    conn.execute('INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)', (key, '' if value is None else str(value)))


def audit(conn, user, action, entity='', entity_id=None, details=''):
    from . import replica
    if replica.is_standby():        # الاحتياطي لا يكتب في سجل التدقيق؛ سجله يأتي من الرئيسي
        return
    if not isinstance(details, str):
        details = json.dumps(details, ensure_ascii=False)
    conn.execute('INSERT INTO audit_log(ts, user_id, action, entity, entity_id, details) VALUES (?,?,?,?,?,?)',
                 (now_ts(), user['id'] if user else None, action, entity, entity_id, details[:2000]))


def history(conn, user, entity, entity_id, status, note=''):
    conn.execute('INSERT INTO status_history(entity, entity_id, status, note, user_id, ts) VALUES (?,?,?,?,?,?)',
                 (entity, entity_id, status, text(note, 500), user['id'] if user else None, now_ts()))


def next_no(conn, prefix, year=None):
    year = year or now().year
    key = '%s-%s' % (prefix, year)
    row = conn.execute('SELECT value FROM counters WHERE key=?', (key,)).fetchone()
    n = (row[0] if row else 0) + 1
    conn.execute('INSERT OR REPLACE INTO counters(key, value) VALUES (?, ?)', (key, n))
    return '%s-%s-%05d' % (prefix, year, n)


# ---- الترقيم: صيغة لكل نوع مستند يحددها مدير النظام من الإعدادات
NUM_TABLE = {'PR': 'purchase_requests', 'WC': 'work_completions', 'PM': 'pm_services'}
_NUM_TOK = re.compile(r'\{(YYYY|YY|MM|N[1-8]?)\}')


def num_defaults():
    d = {k: {'pattern': VPREFIX[k] + '-{YYYY}-{N5}', 'reset': 'year'} for k in VTYPES}
    d['PR'] = {'pattern': 'PR{YY}{MM}{N2}', 'reset': 'month'}
    d['WC'] = {'pattern': 'WC{YY}{MM}{N2}', 'reset': 'month'}
    d['PM'] = {'pattern': 'PM{YY}{MM}{N3}', 'reset': 'month'}
    return d


def num_labels():
    d = {k: 'سند ' + v for k, v in VTYPES.items()}
    d.update({'OPEN': 'رصيد افتتاحي', 'PR': 'طلب شراء', 'WC': 'إنجاز عمل', 'PM': 'صيانة وقائية'})
    return d


def num_config(conn):
    d = num_defaults()
    try:
        saved = json.loads(scalar(conn, "SELECT value FROM settings WHERE key='numbering'") or '{}')
    except ValueError:
        saved = {}
    for k, v in (saved if isinstance(saved, dict) else {}).items():
        if k in d and isinstance(v, dict):
            d[k].update({x: v[x] for x in ('pattern', 'reset') if isinstance(v.get(x), str)})
    return d


def num_key(kind, reset, date):
    base = {'PR': 'PRM', 'WC': 'WCM', 'PM': 'PMM'}.get(kind) or VPREFIX.get(kind, kind)
    if reset == 'month':
        return '%s-%s%s%s' % (base, '' if kind in ('PR', 'WC', 'PM') else 'M', date[2:4], date[5:7])
    if reset == 'year':
        return '%s-%s' % (base, date[:4])
    return '%s-ALL' % base


def render_no(pattern, date, n):
    def rep(m):
        t = m.group(1)
        if t == 'YYYY':
            return date[:4]
        if t == 'YY':
            return date[2:4]
        if t == 'MM':
            return date[5:7]
        return str(n).zfill(int(t[1:] or 1))
    return _NUM_TOK.sub(rep, pattern)


def doc_no(conn, kind, date):
    """الرقم التالي للمستند حسب صيغة الإعدادات، مع تخطي أي رقم مستخدم"""
    c = num_config(conn)[kind]
    key = num_key(kind, c['reset'], date)
    table = NUM_TABLE.get(kind, 'vouchers')
    row = conn.execute('SELECT value FROM counters WHERE key=?', (key,)).fetchone()
    n = row[0] if row else 0
    for _ in range(100000):
        n += 1
        no = render_no(c['pattern'], date, n)
        if not conn.execute('SELECT 1 FROM %s WHERE no=?' % table, (no,)).fetchone():
            break
    conn.execute('INSERT OR REPLACE INTO counters(key, value) VALUES (?, ?)', (key, n))
    return no


def numbering_info(conn, date=None):
    date = date or today()
    cfg, labels, out = num_config(conn), num_labels(), []
    for k, c in cfg.items():
        if k in ('ADJ', 'OPEN'):
            continue
        key = num_key(k, c['reset'], date)
        last = scalar(conn, 'SELECT value FROM counters WHERE key=?', (key,)) or 0
        out.append({'kind': k, 'label': labels[k], 'pattern': c['pattern'], 'reset': c['reset'], 'last': last,
                    'next': last + 1, 'preview': render_no(c['pattern'], date, last + 1)})
    return out


def save_numbering(conn, user, items):
    if not isinstance(items, list):
        raise AppError('بيانات الترقيم غير صحيحة')
    cfg, labels, date = num_config(conn), num_labels(), today()
    for it in items:
        k = text((it or {}).get('kind'))
        if k not in cfg:
            raise AppError('نوع مستند غير معروف')
        pat = text(it.get('pattern'), 40) or cfg[k]['pattern']
        reset = text(it.get('reset')) or cfg[k]['reset']
        if reset not in ('year', 'month', 'never'):
            raise AppError('طريقة إعادة الترقيم غير صحيحة')
        toks = _NUM_TOK.findall(pat)
        if not any(t.startswith('N') for t in toks):
            raise AppError('%s: يجب أن تحتوي الصيغة على {N} أو {N4} للرقم التسلسلي' % labels[k])
        if re.search(r'[{}]', _NUM_TOK.sub('', pat)):
            raise AppError('%s: رمز غير معروف في الصيغة. المسموح: {YYYY} {YY} {MM} {N} … {N8}' % labels[k])
        if reset == 'month' and 'MM' not in toks:
            raise AppError('%s: عند إعادة الترقيم كل شهر أضف {MM} إلى الصيغة' % labels[k])
        if reset in ('month', 'year') and not ({'YY', 'YYYY'} & set(toks)):
            raise AppError('%s: أضف السنة {YY} أو {YYYY} إلى الصيغة، أو اختر «تسلسل مستمر»' % labels[k])
        cfg[k] = {'pattern': pat, 'reset': reset}
        nxt = it.get('next')
        if nxt not in (None, ''):
            n = int(num(nxt, 'الرقم التالي لـ' + labels[k], min_value=1))
            conn.execute('INSERT OR REPLACE INTO counters(key, value) VALUES (?, ?)', (num_key(k, reset, date), n - 1))
    set_setting(conn, 'numbering', json.dumps(cfg, ensure_ascii=False))
    audit(conn, user, 'update', 'settings', None, 'تعديل ترقيم المستندات')
    return numbering_info(conn)


def setup_system(conn, data):
    """الإعداد الأول: المستخدم المدير وبيانات الشركة"""
    full_name = req_text(data.get('full_name'), 'الاسم الكامل', 100)
    username = req_text(data.get('username'), 'اسم المستخدم', 40)
    password = data.get('password') or ''
    check_new_password(password, username, developer=True)
    set_setting(conn, 'company_name', text(data.get('company_name'), 150))
    set_setting(conn, 'company_name_en', text(data.get('company_name_en'), 150))
    set_setting(conn, 'project_name', text(data.get('project_name'), 150))
    if text(data.get('currency')):
        set_setting(conn, 'currency', text(data.get('currency'), 10))
    if text(data.get('currency_decimals')) in ('0', '1', '2', '3'):
        set_setting(conn, 'currency_decimals', text(data.get('currency_decimals')))
    h, s = hash_pw(password)
    cur = conn.execute('INSERT INTO users(username, full_name, role, perms, pw_hash, pw_salt, active, created_at) '
                       "VALUES (?,?,?,'[]',?,?,1,?)", (username, full_name, 'developer', h, s, now_ts()))
    ensure_default_categories(conn)
    key = make_recovery_key()
    salt = secrets.token_hex(16)
    set_setting(conn, 'dev_recovery_salt', salt)
    set_setting(conn, 'dev_recovery_hash', recovery_hash(key, salt))
    return cur.lastrowid, key


def ensure_default_categories(conn):
    for c in DEFAULT_CATEGORIES:
        sec, en = CATEGORY_META.get(c, ('parts', ''))
        conn.execute('INSERT OR IGNORE INTO categories(name, section, name_en) VALUES (?,?,?)', (c, sec, en))


def session_key(token):
    """تُحفظ بصمة رمز الجلسة فقط (SHA-256): من يحصل على نسخة من القاعدة لا يستطيع الدخول بها"""
    return hashlib.sha256((token or '').encode('utf-8')).hexdigest()


def create_session(conn, user_id):
    token = secrets.token_urlsafe(32)
    ts = now_ts()
    conn.execute('INSERT INTO sessions(token, user_id, created_at, last_seen) VALUES (?,?,?,?)', (session_key(token), user_id, ts, ts))
    old = (now() - datetime.timedelta(days=config.SESSION_DAYS)).strftime('%Y-%m-%d %H:%M:%S')
    conn.execute('DELETE FROM sessions WHERE last_seen < ?', (old,))
    return token


def session_user(conn, token):
    if not token:
        return None
    u = one(conn, 'SELECT u.*, s.last_seen, s.token AS token_key FROM sessions s JOIN users u ON u.id=s.user_id '
                  'WHERE s.token=? AND u.active=1', (session_key(token),))
    if not u:
        return None
    old = (now() - datetime.timedelta(days=config.SESSION_DAYS)).strftime('%Y-%m-%d %H:%M:%S')
    if u['last_seen'] < old:
        return None
    try:   # إنهاء الجلسة بعد مدة من عدم النشاط (الإعدادات، 0 = بدون)
        idle = float(scalar(conn, "SELECT value FROM settings WHERE key='session_idle_hours'") or 8)
    except (TypeError, ValueError):
        idle = 8
    if idle > 0 and u['last_seen'] < (now() - datetime.timedelta(hours=idle)).strftime('%Y-%m-%d %H:%M:%S'):
        return None
    return u


LOGIN_MAX_FAILS, LOGIN_LOCK_MIN, LOGIN_MAX_IP = 5, 15, 25


def login_locked(conn, username, ip):
    """عدد الدقائق المتبقية لقفل الدخول، أو 0"""
    since = (now() - datetime.timedelta(minutes=LOGIN_LOCK_MIN)).strftime('%Y-%m-%d %H:%M:%S')
    by_user = [r['ts'] for r in all_rows(conn, 'SELECT ts FROM login_fails WHERE username=? AND ip=? AND ts>=? ORDER BY ts', (username.lower(), ip, since))]   # القفل لكل جهاز: جهاز آخر لا يستطيع قفل حساب المدير
    by_ip = [r['ts'] for r in all_rows(conn, 'SELECT ts FROM login_fails WHERE ip=? AND ts>=? ORDER BY ts', (ip, since))]
    hit = by_user[-LOGIN_MAX_FAILS] if len(by_user) >= LOGIN_MAX_FAILS else (by_ip[-LOGIN_MAX_IP] if len(by_ip) >= LOGIN_MAX_IP else None)
    if not hit:
        return 0
    until = datetime.datetime.strptime(hit, '%Y-%m-%d %H:%M:%S') + datetime.timedelta(minutes=LOGIN_LOCK_MIN)
    return max(1, int((until - now()).total_seconds() // 60) + 1)


# ---------------------------------------------------------------- المستخدمون
def save_user(conn, actor, data, user_id=None, demo=False):
    must_admin(actor)
    if actor['role'] != 'developer' and get_settings(conn).get('admins_manage_users', '1') == '0':
        raise AppError('إدارة المستخدمين متاحة للمبرمج فقط (حسب إعدادات النظام)', 403)
    target = one(conn, 'SELECT * FROM users WHERE id=?', (user_id,)) if user_id else None
    if target and target['role'] == 'developer':
        if actor['id'] != target['id']:
            raise AppError('حساب المبرمج محمي ولا يمكن تعديله إلا من صاحبه', 403)
        full_name = req_text(data.get('full_name'), 'الاسم الكامل', 100)
        conn.execute('UPDATE users SET full_name=? WHERE id=?', (full_name, target['id']))
        if data.get('password'):
            check_new_password(data['password'], target['username'], developer=True)
            ph, ps = hash_pw(data['password'])
            conn.execute('UPDATE users SET pw_hash=?, pw_salt=? WHERE id=?', (ph, ps, target['id']))
        audit(conn, actor, 'update', 'user', target['id'], 'تعديل حساب المبرمج')
        return {'id': target['id']}
    full_name = req_text(data.get('full_name'), 'الاسم الكامل', 100)
    role = text(data.get('role')) or 'storekeeper'
    if role not in ROLES or role == 'developer':
        raise AppError('نوع المستخدم غير صحيح')
    perms = data.get('perms')
    if role == 'admin':
        perms = []
    else:
        if not isinstance(perms, list):
            perms = list(TEMPLATES[role]['perms']) if role in TEMPLATES else []
        perms = sorted(set(p for p in perms if p in PERMS))
        if role in TEMPLATES and set(perms) != set(TEMPLATES[role]['perms']):
            role = 'custom'
    perms_json = json.dumps(perms)
    active = 0 if str(data.get('active', 1)) in ('0', 'false', 'False') else 1
    password = data.get('password') or ''
    if user_id:
        u = one(conn, 'SELECT * FROM users WHERE id=?', (user_id,))
        if not u:
            raise AppError('المستخدم غير موجود', 404)
        if u['id'] == actor['id'] and (role != 'admin' or not active):
            raise AppError('لا يمكنك إزالة صلاحية المدير أو تعطيل حسابك الحالي')
        conn.execute('UPDATE users SET full_name=?, role=?, perms=?, active=? WHERE id=?', (full_name, role, perms_json, active, user_id))
        if password:
            check_new_password(password, u['username'])
            h, s = hash_pw(password)
            conn.execute('UPDATE users SET pw_hash=?, pw_salt=? WHERE id=?', (h, s, user_id))
            conn.execute('DELETE FROM sessions WHERE user_id=? AND user_id<>?', (user_id, actor['id']))
        if not active:
            conn.execute('DELETE FROM sessions WHERE user_id=?', (user_id,))
        audit(conn, actor, 'update', 'user', user_id, '%s — %s — %d صلاحية' % (full_name, ROLES[role], len(perms) if role != 'admin' else len(PERMS)))
        return {'id': user_id}
    username = req_text(data.get('username'), 'اسم المستخدم', 40)
    if one(conn, 'SELECT id FROM users WHERE username=?', (username,)):
        raise AppError('اسم المستخدم مستخدم مسبقاً')
    if not demo:          # مستخدمو البيانات التجريبية (للتدريب فقط) بكلمات مرور معروفة
        check_new_password(password, username)
    h, s = hash_pw(password)
    cur = conn.execute('INSERT INTO users(username, full_name, role, perms, pw_hash, pw_salt, active, created_at) '
                       'VALUES (?,?,?,?,?,?,?,?)', (username, full_name, role, perms_json, h, s, active, now_ts()))
    audit(conn, actor, 'create', 'user', cur.lastrowid, '%s (%s)' % (full_name, ROLES[role]))
    return {'id': cur.lastrowid}


def change_password(conn, user, old, new):
    u = one(conn, 'SELECT * FROM users WHERE id=?', (user['id'],))
    if not check_pw(old, u['pw_hash'], u['pw_salt']):
        raise AppError('كلمة المرور الحالية غير صحيحة')
    check_new_password(new, u['username'], developer=u['role'] == 'developer')
    h, s = hash_pw(new)
    conn.execute('UPDATE users SET pw_hash=?, pw_salt=? WHERE id=?', (h, s, user['id']))
    conn.execute('DELETE FROM sessions WHERE user_id=? AND token<>?', (user['id'], user.get('token_key') or ''))   # إنهاء الجلسات على الأجهزة الأخرى
    audit(conn, user, 'password', 'user', user['id'], 'تغيير كلمة المرور')


# ================================================================ البيانات الأساسية
def resolve_category(conn, data):
    cid = int_or_none(data.get('category_id'))
    if cid:
        if not one(conn, 'SELECT id FROM categories WHERE id=?', (cid,)):
            raise AppError('الفئة غير موجودة')
        return cid
    name = text(data.get('category'), 80)
    if not name:
        return None
    row = one(conn, 'SELECT id FROM categories WHERE name=?', (name,))
    if row:
        return row['id']
    return conn.execute('INSERT INTO categories(name) VALUES (?)', (name,)).lastrowid


def save_category(conn, user, data, cid=None):
    need(user, 'items_manage')
    name = req_text(data.get('name'), 'اسم الفئة', 80)
    section = text(data.get('section')) or 'parts'
    if section not in SECTIONS:
        section = 'parts'
    dup = one(conn, 'SELECT id FROM categories WHERE name=? AND id<>?', (name, cid or 0))
    if dup:
        raise AppError('الفئة موجودة مسبقاً')
    if cid:
        conn.execute('UPDATE categories SET name=?, section=?, name_en=? WHERE id=?', (name, section, text(data.get('name_en'), 80), cid))
        return {'id': cid}
    return {'id': conn.execute('INSERT INTO categories(name, section, name_en) VALUES (?,?,?)',
                               (name, section, text(data.get('name_en'), 80))).lastrowid}


def delete_category(conn, user, cid):
    need(user, 'items_manage')
    if scalar(conn, 'SELECT COUNT(*) FROM items WHERE category_id=?', (cid,)):
        raise AppError('لا يمكن حذف فئة مرتبطة بأصناف')
    conn.execute('DELETE FROM categories WHERE id=?', (cid,))


def item_payload(conn, data):
    p = {
        'part_no': req_text(data.get('part_no'), 'رقم القطعة', 60).upper(),
        'name': req_text(data.get('name'), 'اسم الصنف', 200),
        'name_en': text(data.get('name_en'), 200),
        'alt_part_nos': text(data.get('alt_part_nos'), 1000).upper(),
        'oem_ref': text(data.get('oem_ref'), 60).upper(),
        'sap_no': text(data.get('sap_no'), 60).upper(),
        'category_id': resolve_category(conn, data),
        'unit': text(data.get('unit'), 20) or 'حبة',
        'location': text(data.get('location'), 60),
        'brand': text(data.get('brand'), 60),
        'models': text(data.get('models'), 300),
        'where_used': text(data.get('where_used'), 6000),
        'min_qty': num(data.get('min_qty') or 0, 'حد إعادة الطلب', min_value=0),
        'max_qty': num(data.get('max_qty') or 0, 'الحد الأعلى', min_value=0),
        'notes': text(data.get('notes'), 1000),
    }
    p['part_no'] = re.sub(r'\s+', ' ', p['part_no'])
    p['group_key'] = norm(p['oem_ref'] or p['part_no'])
    return p


def create_item(conn, user, data):
    need(user, 'items_manage')
    p = item_payload(conn, data)
    if one(conn, 'SELECT id FROM items WHERE part_no=?', (p['part_no'],)):
        raise AppError('رقم القطعة %s موجود مسبقاً' % p['part_no'])
    cols = list(p.keys())
    cur = conn.execute('INSERT INTO items(%s, created_at) VALUES (%s, ?)' % (','.join(cols), ','.join('?' * len(cols))),
                       [p[c] for c in cols] + [now_ts()])
    item_id = cur.lastrowid
    oq = num(data.get('opening_qty') or 0, 'الرصيد الافتتاحي', min_value=0)
    if oq > EPS:
        oc = num(data.get('opening_cost'), 'تكلفة الوحدة للرصيد الافتتاحي', min_value=0)
        create_voucher(conn, user, {'type': 'OPEN', 'notes': 'رصيد افتتاحي عند إضافة الصنف',
                                    'lines': [{'item_id': item_id, 'qty': oq, 'unit_cost': oc}]})
    audit(conn, user, 'create', 'item', item_id, '%s - %s' % (p['part_no'], p['name']))
    return {'id': item_id}


def set_item_xref(conn, user, item_id, data):
    """الأرقام البديلة و Where Used فقط (من SIS) دون لمس بقية بيانات الصنف"""
    need(user, 'items_manage')
    if not one(conn, 'SELECT id FROM items WHERE id=?', (item_id,)):
        raise AppError('الصنف غير موجود', 404)
    alt = re.sub(r'\s*[,،;\n]+\s*', ', ', text(data.get('alt_part_nos'), 1000).upper()).strip(', ')
    wu = text(data.get('where_used'), 6000)
    conn.execute('UPDATE items SET alt_part_nos=?, where_used=? WHERE id=?', (alt, wu, item_id))
    audit(conn, user, 'update', 'item', item_id, 'الأرقام البديلة و Where Used')
    return {'id': item_id, 'fleet_use': fleet_use(conn, wu)}


def update_item(conn, user, item_id, data):
    need(user, 'items_manage')
    if not one(conn, 'SELECT id FROM items WHERE id=?', (item_id,)):
        raise AppError('الصنف غير موجود', 404)
    p = item_payload(conn, data)
    if one(conn, 'SELECT id FROM items WHERE part_no=? AND id<>?', (p['part_no'], item_id)):
        raise AppError('رقم القطعة %s مستخدم لصنف آخر' % p['part_no'])
    p['active'] = 0 if str(data.get('active', 1)) in ('0', 'false', 'False') else 1
    conn.execute('UPDATE items SET %s WHERE id=?' % ','.join('%s=?' % k for k in p), list(p.values()) + [item_id])
    audit(conn, user, 'update', 'item', item_id, '%s - %s' % (p['part_no'], p['name']))
    return {'id': item_id}


def delete_item(conn, user, item_id):
    need(user, 'items_manage')
    it = one(conn, 'SELECT * FROM items WHERE id=?', (item_id,))
    if not it:
        raise AppError('الصنف غير موجود', 404)
    used = (scalar(conn, 'SELECT COUNT(*) FROM voucher_lines WHERE item_id=?', (item_id,)) or 0) + \
           (scalar(conn, 'SELECT COUNT(*) FROM pr_lines WHERE item_id=?', (item_id,)) or 0) + \
           (scalar(conn, 'SELECT COUNT(*) FROM stocktake_lines WHERE item_id=?', (item_id,)) or 0)
    if used:
        if abs(it['qty']) > EPS:
            raise AppError('لا يمكن إيقاف صنف رصيده غير صفري. اصرف أو سوِّ الرصيد أولاً.')
        conn.execute('UPDATE items SET active=0 WHERE id=?', (item_id,))
        audit(conn, user, 'deactivate', 'item', item_id, it['part_no'])
        return {'deactivated': True}
    conn.execute('DELETE FROM items WHERE id=?', (item_id,))
    audit(conn, user, 'delete', 'item', item_id, it['part_no'])
    return {'deleted': True}


def find_item_by_code(conn, code):
    n = norm(code)
    if not n:
        return None
    it = one(conn, 'SELECT * FROM items WHERE norm(part_no)=? ORDER BY active DESC LIMIT 1', (n,))
    if it:
        return it
    for c in all_rows(conn, 'SELECT * FROM items WHERE norm(alt_part_nos) LIKE ? ORDER BY active DESC', (like(code),)):
        alts = [norm(a) for a in re.split(r'[,;،\s]+', c['alt_part_nos'] or '') if a.strip()]
        if n in alts:
            return c
    return None


def list_items(conn, q):
    where, params = ['1=1'], []
    act = str(q.get('active', '1'))
    if act in ('0', '1'):
        where.append('i.active=?')
        params.append(int(act))
    s = text(q.get('q'), 100)
    order_pre, order_params = '', []
    if s:
        p = like(s)
        where.append('(norm(i.part_no) LIKE ? OR norm(i.alt_part_nos) LIKE ? OR norm(i.name) LIKE ? '
                     'OR norm(i.name_en) LIKE ? OR norm(i.models) LIKE ? OR norm(i.location) LIKE ? OR norm(i.oem_ref) LIKE ? '
                     'OR i.group_key IN (SELECT x.group_key FROM items x WHERE norm(x.part_no) LIKE ? OR norm(x.alt_part_nos) LIKE ?))')
        params += [p] * 9
        order_pre = 'CASE WHEN norm(i.part_no)=? THEN 0 WHEN norm(i.part_no) LIKE ? THEN 1 ELSE 2 END, '
        order_params = [norm(s), norm(s) + '%']
    cid = int_or_none(q.get('category_id'))
    if cid:
        where.append('i.category_id=?')
        params.append(cid)
    sec = text(q.get('section'))
    if sec in SECTIONS:
        where.append('i.category_id IN (SELECT id FROM categories WHERE section=?)')
        params.append(sec)
    if str(q.get('low')) in ('1', 'true'):
        where.append('i.min_qty > 0 AND i.qty <= i.min_qty')
    if str(q.get('instock')) in ('1', 'true'):
        where.append('i.qty > 0')
    w = ' AND '.join(where)
    sort = {'part_no': 'i.part_no', 'name': 'i.name', 'qty': 'i.qty DESC', 'value': '(i.qty*i.avg_cost) DESC',
            'location': 'i.location, i.part_no'}.get(q.get('sort'), 'i.part_no')
    limit = max(1, min(int_or(q.get('limit'), 100), 10000 if str(q.get('all')) == '1' else 2000))
    offset = max(0, int_or(q.get('offset'), 0))
    total = scalar(conn, 'SELECT COUNT(*) FROM items i WHERE %s' % w, params)
    value = scalar(conn, 'SELECT COALESCE(SUM(i.qty*i.avg_cost),0) FROM items i WHERE %s' % w, params)
    rows = all_rows(conn, 'SELECT i.*, c.name AS category, c.name_en AS category_en, c.section, i.qty*i.avg_cost AS value, '
                          '(SELECT COALESCE(SUM(x.qty),0) FROM items x WHERE x.group_key=i.group_key AND x.active=1) AS group_qty, '
                          '(SELECT COUNT(*) FROM items x WHERE x.group_key=i.group_key AND x.active=1) AS group_count '
                          'FROM items i LEFT JOIN categories c ON c.id=i.category_id WHERE %s ORDER BY %s%s LIMIT ? OFFSET ?'
                    % (w, order_pre, sort), params + order_params + [limit, offset])
    return {'rows': rows, 'count': total, 'total_value': value}


def on_order_qty(conn, item_id):
    return scalar(conn, 'SELECT COALESCE(SUM(pl.qty - pl.received_qty),0) FROM pr_lines pl '
                        'JOIN purchase_requests p ON p.id=pl.pr_id WHERE pl.item_id=? AND pl.qty > pl.received_qty '
                        "AND p.status IN ('pending','approved','ordered','partial')", (item_id,)) or 0


def get_item_detail(conn, item_id):
    it = one(conn, 'SELECT i.*, c.name AS category, c.name_en AS category_en, c.section, i.qty*i.avg_cost AS value FROM items i '
                   'LEFT JOIN categories c ON c.id=i.category_id WHERE i.id=?', (item_id,))
    if not it:
        raise AppError('الصنف غير موجود', 404)
    ledger = all_rows(conn, 'SELECT l.*, v.no AS voucher_no, v.type AS voucher_type, v.date AS v_date, '
                            'v.time AS v_time, m.code AS machine_code, s.name AS supplier, v.receiver_name, '
                            'u.full_name AS user_name FROM stock_ledger l LEFT JOIN vouchers v ON v.id=l.voucher_id '
                            'LEFT JOIN machines m ON m.id=v.machine_id LEFT JOIN suppliers s ON s.id=v.supplier_id '
                            'LEFT JOIN users u ON u.id=l.user_id WHERE l.item_id=? ORDER BY l.id DESC LIMIT 5000',
                      (item_id,))
    usage = all_rows(conn, "SELECT m.id, m.code, m.type, m.model, "
                           "SUM(CASE WHEN v.type='OUT' THEN vl.qty ELSE -vl.qty END) AS qty, "
                           "SUM(CASE WHEN v.type='OUT' THEN vl.total ELSE -vl.total END) AS total, "
                           "MAX(v.date) AS last_date FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "
                           "JOIN machines m ON m.id=v.machine_id WHERE vl.item_id=? AND v.status='posted' "
                           "AND v.type IN ('OUT','RET') GROUP BY m.id ORDER BY total DESC", (item_id,))
    purchases = all_rows(conn, "SELECT v.id AS voucher_id, v.no, v.date, s.name AS supplier, vl.qty, vl.unit_cost "
                               "FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "
                               "LEFT JOIN suppliers s ON s.id=v.supplier_id WHERE vl.item_id=? AND v.status='posted' "
                               "AND v.type='IN' ORDER BY v.date DESC, v.id DESC LIMIT 30", (item_id,))
    equivalents = all_rows(conn, 'SELECT i.id, i.part_no, i.name, i.brand, i.qty, i.unit, i.location, i.avg_cost, i.active '
                                 'FROM items i WHERE i.group_key=? AND i.id<>? ORDER BY i.active DESC, i.qty DESC', (it['group_key'], item_id))
    tot = one(conn, "SELECT COALESCE(SUM(CASE WHEN v.type='IN' THEN vl.qty END),0) AS in_qty, "
                    "COALESCE(SUM(CASE WHEN v.type='IN' THEN vl.total END),0) AS in_value, "
                    "COALESCE(SUM(CASE WHEN v.type IN ('OUT','EXT') THEN vl.qty END),0) AS out_qty, "
                    "COALESCE(SUM(CASE WHEN v.type IN ('OUT','EXT') THEN vl.total END),0) AS out_value, "
                    "COALESCE(SUM(CASE WHEN v.type='RET' THEN vl.qty END),0) AS ret_qty, "
                    "COUNT(DISTINCT CASE WHEN v.type IN ('OUT','EXT') THEN v.id END) AS out_count, "
                    "MIN(v.date) AS first_date FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "
                    "WHERE vl.item_id=? AND v.status='posted'", (item_id,))
    last_in = one(conn, "SELECT v.id, v.no, v.date, s.name AS supplier, vl.qty FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "
                        "LEFT JOIN suppliers s ON s.id=v.supplier_id WHERE vl.item_id=? AND v.status='posted' AND v.type='IN' "
                        "ORDER BY v.date DESC, v.id DESC LIMIT 1", (item_id,))
    last_out = one(conn, "SELECT v.id, v.no, v.date, COALESCE(m.code, v.party_name) AS machine, vl.qty FROM voucher_lines vl "
                         "JOIN vouchers v ON v.id=vl.voucher_id LEFT JOIN machines m ON m.id=v.machine_id WHERE vl.item_id=? "
                         "AND v.status='posted' AND v.type IN ('OUT','EXT') ORDER BY v.date DESC, v.id DESC LIMIT 1", (item_id,))
    return {'item': it, 'ledger': ledger, 'usage': usage, 'purchases': purchases, 'equivalents': equivalents, 'lots': item_lots(conn, item_id),
            'fleet_use': fleet_use(conn, it.get('where_used') or ''),
            'group_qty': it['qty'] + sum(e['qty'] for e in equivalents if e['active']),
            'on_order': on_order_qty(conn, item_id), 'totals': tot, 'last_in': last_in, 'last_out': last_out,
            'reservations': item_reservations(conn, item_id)}


FLEETS = {'heavy': 'الآليات الثقيلة', 'support': 'الآليات المساندة والسيارات', 'cost_center': 'مراكز الكلفة'}
METER_UNITS = {'hours': 'ساعة', 'km': 'كم'}


def machine_payload(data):
    year = text(data.get('year'), 4)
    fleet = text(data.get('fleet')) or 'heavy'
    if fleet not in FLEETS:
        fleet = 'heavy'
    meter = text(data.get('meter_unit')) or ('km' if fleet == 'support' else 'hours')
    if meter not in METER_UNITS:
        meter = 'hours'
    return {
        'fleet': fleet, 'meter_unit': meter, 'plate_no': text(data.get('plate_no'), 30), 'make': text(data.get('make'), 60),
        'code': req_text(data.get('code'), 'رقم الآلية', 40).upper(),
        'type': text(data.get('type'), 60),
        'model': text(data.get('model'), 60).upper(),
        'serial_no': text(data.get('serial_no'), 60).upper(),
        'engine_serial': text(data.get('engine_serial'), 60).upper(),
        'site': text(data.get('site'), 100),
        'year': int(year) if year.isdigit() else None,
        'hour_meter': num(data.get('hour_meter') or 0, 'عداد الساعات', min_value=0),
        'status': text(data.get('status'), 30) or 'عاملة',
        'notes': text(data.get('notes'), 1000),
    }


def save_machine(conn, user, data, mid=None):
    need(user, 'machines_manage')
    p = machine_payload(data)
    if one(conn, 'SELECT id FROM machines WHERE code=? AND id<>?', (p['code'], mid or 0)):
        raise AppError('رقم الآلية %s موجود مسبقاً' % p['code'])
    if mid:
        if not one(conn, 'SELECT id FROM machines WHERE id=?', (mid,)):
            raise AppError('الآلية غير موجودة', 404)
        p['active'] = 0 if str(data.get('active', 1)) in ('0', 'false', 'False') else 1
        conn.execute('UPDATE machines SET %s WHERE id=?' % ','.join('%s=?' % k for k in p), list(p.values()) + [mid])
        audit(conn, user, 'update', 'machine', mid, p['code'])
        return {'id': mid}
    cols = list(p.keys())
    cur = conn.execute('INSERT INTO machines(%s, created_at) VALUES (%s, ?)' % (','.join(cols), ','.join('?' * len(cols))),
                       [p[c] for c in cols] + [now_ts()])
    audit(conn, user, 'create', 'machine', cur.lastrowid, p['code'])
    return {'id': cur.lastrowid}


def delete_machine(conn, user, mid):
    need(user, 'machines_manage')
    used = (scalar(conn, 'SELECT COUNT(*) FROM vouchers WHERE machine_id=?', (mid,)) or 0) + \
           (scalar(conn, 'SELECT COUNT(*) FROM work_orders WHERE machine_id=?', (mid,)) or 0)
    if used:
        conn.execute('UPDATE machines SET active=0 WHERE id=?', (mid,))
        audit(conn, user, 'deactivate', 'machine', mid, '')
        return {'deactivated': True}
    conn.execute('DELETE FROM machines WHERE id=?', (mid,))
    audit(conn, user, 'delete', 'machine', mid, '')
    return {'deleted': True}


def find_machine_by_code(conn, code):
    n = norm(code)
    if not n:
        return None
    return one(conn, 'SELECT * FROM machines WHERE norm(code)=? ORDER BY active DESC LIMIT 1', (n,)) or \
        one(conn, "SELECT * FROM machines WHERE plate_no<>'' AND norm(plate_no)=? ORDER BY active DESC LIMIT 1", (n,))


def list_machines(conn, q):
    where, params = ['1=1'], []
    act = str(q.get('active', '1'))
    if act in ('0', '1'):
        where.append('m.active=?')
        params.append(int(act))
    s = text(q.get('q'), 100)
    if s:
        p = like(s)
        where.append('(norm(m.code) LIKE ? OR norm(m.type) LIKE ? OR norm(m.model) LIKE ? OR norm(m.serial_no) LIKE ? OR norm(m.engine_serial) LIKE ? '
                     'OR norm(m.site) LIKE ? OR norm(m.plate_no) LIKE ? OR norm(m.make) LIKE ?)')
        params += [p] * 8
    if text(q.get('fleet')) in FLEETS:
        where.append('m.fleet=?')
        params.append(text(q.get('fleet')))
    if text(q.get('type')):
        where.append('m.type=?')
        params.append(text(q.get('type')))
    m0 = today()[:8] + '01'
    y0 = today()[:4] + '-01-01'
    rows = all_rows(conn, "SELECT m.* FROM machines m WHERE %s ORDER BY CASE m.fleet WHEN 'heavy' THEN 0 WHEN 'support' THEN 1 ELSE 2 END, "
                          "m.code LIMIT ?" % ' AND '.join(where), params + [max(1, min(int_or(q.get('limit'), 500), 2000))])
    from .costs import machine_costs
    mids = [r['id'] for r in rows]
    cm, cy = machine_costs(conn, m0, mids=mids), machine_costs(conn, y0, mids=mids)
    for r in rows:
        r['cost_month'] = cm.get(r['id'], {}).get('total', 0.0)
        r['cost_year'] = cy.get(r['id'], {}).get('total', 0.0)
    return rows


def machine_net_cost(conn, mid, date_from='', date_to=''):
    """إجمالي كلفة الآلية (قطع + خدمات خارجية + قطع مصلّحة + زيوت) — التعريف الموحّد في app/costs.py"""
    from .costs import machine_total
    return machine_total(conn, mid, date_from, date_to)


SN_RANGE = re.compile(r'(?<![A-Z0-9])([A-Z0-9]{3})(?:\s*(\d+)\s*-\s*(\d+|UP))?(?=$|[^A-Z0-9])')


def sn_prefix(sn):
    """Prefix الرقم التسلسلي لكاتربيلر = أول 3 خانات (AXG01577 ← AXG)"""
    m = re.match(r'\s*([A-Z0-9]{3})', (sn or '').upper())
    return m.group(1) if m else ''


def _sn_num(sn):
    m = re.match(r'\s*[A-Z0-9]{3}0*(\d+)', (sn or '').upper())
    return int(m.group(1)) if m else None


def fleet_use(conn, where_used):
    """آليات الأسطول التي تطابق Where Used: Prefix الشاصي أو المحرك، ومعه مدى الأرقام إن وُجد (AXG1-UP، AXG1-500)"""
    if not (where_used or '').strip():
        return []
    rng = {}
    for pre, a, b in SN_RANGE.findall(where_used.upper()):
        rng.setdefault(pre, []).append((int(a) if a else None, None if (not b or b == 'UP') else int(b)))
    out = []
    for m in all_rows(conn, "SELECT id, code, type, model, serial_no, engine_serial FROM machines WHERE active=1 ORDER BY code"):
        for which, sn in (('chassis', m['serial_no']), ('engine', m['engine_serial'])):
            pre = sn_prefix(sn)
            if not pre or pre not in rng:
                continue
            n = _sn_num(sn)
            ok = any(lo is None or n is None or (n >= lo and (hi is None or n <= hi)) for lo, hi in rng[pre])
            if ok:
                out.append({'id': m['id'], 'code': m['code'], 'type': m['type'], 'model': m['model'], 'by': which, 'prefix': pre, 'serial': sn})
                break
    return out


def get_machine_detail(conn, mid):
    m = one(conn, 'SELECT * FROM machines WHERE id=?', (mid,))
    if not m:
        raise AppError('الآلية غير موجودة', 404)
    t = today()
    m0, y0 = t[:8] + '01', t[:4] + '-01-01'
    recent = all_rows(conn, "SELECT v.id, v.no, v.type, v.date, v.time, v.total, v.receiver_name, v.reason, "
                            "u.full_name AS issued_by, w.no AS wo_no, (SELECT COUNT(*) FROM voucher_lines WHERE voucher_id=v.id) AS lines "
                            "FROM vouchers v LEFT JOIN users u ON u.id=v.created_by LEFT JOIN work_orders w ON w.id=v.wo_id "
                            "WHERE v.machine_id=? AND v.status='posted' AND v.type IN ('OUT','RET') "
                            "ORDER BY v.date DESC, v.time DESC, v.id DESC LIMIT 20", (mid,))
    lines = all_rows(conn, "SELECT v.id AS voucher_id, v.no, v.type, v.date, v.time, v.site, v.receiver_name, u.full_name AS issued_by, "
                           "i.id AS item_id, i.part_no, i.name, i.name_en, i.unit, c.name AS category, c.name_en AS category_en, "
                           "CASE WHEN v.type='RET' THEN -vl.qty ELSE vl.qty END AS qty, vl.unit_cost, "
                           "CASE WHEN v.type='RET' THEN -vl.total ELSE vl.total END AS total "
                           "FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id JOIN items i ON i.id=vl.item_id "
                           "LEFT JOIN categories c ON c.id=i.category_id LEFT JOIN users u ON u.id=v.created_by "
                           "WHERE v.machine_id=? AND v.status='posted' AND v.type IN ('OUT','RET') "
                           "ORDER BY v.date DESC, v.time DESC, v.id DESC LIMIT 5001", (mid,))
    by_item = {}
    if len(lines) > 5000:   # سجل طويل: يُعرض آخر 5000 سطر، والتجميع حسب الصنف من القاعدة على كامل السجل
        lines = lines[:5000]
        for b in all_rows(conn, "SELECT i.id AS item_id, i.part_no, i.name, i.name_en, i.unit, c.name AS category, c.name_en AS category_en, "
                                "SUM(CASE WHEN v.type='RET' THEN -vl.qty ELSE vl.qty END) AS qty, "
                                "SUM(CASE WHEN v.type='RET' THEN -vl.total ELSE vl.total END) AS total, "
                                "SUM(CASE WHEN v.type='OUT' THEN 1 ELSE 0 END) AS times, MAX(v.date) AS last_date "
                                "FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id JOIN items i ON i.id=vl.item_id "
                                "LEFT JOIN categories c ON c.id=i.category_id "
                                "WHERE v.machine_id=? AND v.status='posted' AND v.type IN ('OUT','RET') GROUP BY i.id", (mid,)):
            by_item[b['item_id']] = b
    for r in (lines if not by_item else []):
        b = by_item.setdefault(r['item_id'], {'item_id': r['item_id'], 'part_no': r['part_no'], 'name': r['name'], 'name_en': r['name_en'],
                                             'unit': r['unit'], 'category': r['category'], 'category_en': r['category_en'],
                                             'qty': 0, 'total': 0, 'times': 0, 'last_date': r['date']})
        b['qty'] += r['qty'] or 0
        b['total'] += r['total'] or 0
        b['times'] += 1 if r['type'] == 'OUT' else 0
    # خدمات خارجية هذه السنة: إنجازات العمل (ورش وإصلاحات) بكلفتها من فواتيرها
    services_year = scalar(conn, "SELECT COALESCE(SUM(cost),0) FROM work_completions WHERE machine_id=? AND status='active' "
                                 "AND repair_event_id IS NULL AND date >= ?", (mid, y0)) or 0
    from . import units as units_mod
    mu = units_mod.machine_units(conn, mid)
    m['chassis_prefix'], m['engine_prefix'] = sn_prefix(m.get('serial_no')), sn_prefix(m.get('engine_serial'))
    return {'machine': m, 'units_mounted': mu['mounted'], 'unit_events': mu['events'],
            'cost_month': machine_net_cost(conn, mid, m0),
            'cost_year': machine_net_cost(conn, mid, y0),
            'cost_all': machine_net_cost(conn, mid),
            'services_year': services_year,
            'recent': recent, 'lines': lines,
            'by_item': sorted(by_item.values(), key=lambda b: -(b['total'] or 0))}


def machine_issued_items(conn, mid):
    """الأصناف المصروفة للآلية وصافي الكمية القابلة للإرجاع"""
    rows = all_rows(conn, "SELECT i.id, i.part_no, i.name, i.unit, "
                          "SUM(CASE WHEN v.type='OUT' THEN vl.qty ELSE -vl.qty END) AS net_qty, MAX(v.date) AS last_date "
                          "FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id JOIN items i ON i.id=vl.item_id "
                          "WHERE v.machine_id=? AND v.status='posted' AND v.type IN ('OUT','RET') "
                          "GROUP BY i.id HAVING net_qty > 0.0000001 ORDER BY last_date DESC", (mid,))
    for r in rows:
        r['last_cost'] = last_issue_cost(conn, mid, r['id'])
    return rows


SUPPLIER_KINDS = ('supplier', 'repair', 'both')  # مورد مواد، جهة إصلاح (ورشة)، الاثنان


def save_simple(conn, user, table, data, rid=None):
    """الموظفون والموردون"""
    need(user, 'master_data')
    if table == 'employees':
        p = {'name': req_text(data.get('name'), 'الاسم', 100), 'job_title': text(data.get('job_title'), 60),
             'department': text(data.get('department'), 60), 'phone': text(data.get('phone'), 30)}
        label = 'employee'
    elif table == 'suppliers':
        p = {'name': req_text(data.get('name'), 'اسم المورد', 150), 'contact': text(data.get('contact'), 100),
             'phone': text(data.get('phone'), 30), 'email': text(data.get('email'), 100),
             'address': text(data.get('address'), 200), 'notes': text(data.get('notes'), 500),
             'kind': data.get('kind') if data.get('kind') in SUPPLIER_KINDS else 'supplier'}
        label = 'supplier'
        if one(conn, 'SELECT id FROM suppliers WHERE name=? AND id<>?', (p['name'], rid or 0)):
            raise AppError('المورد موجود مسبقاً')
    else:
        raise AppError('جدول غير معروف')
    if rid:
        if not one(conn, 'SELECT id FROM %s WHERE id=?' % table, (rid,)):
            raise AppError('السجل غير موجود', 404)
        p['active'] = 0 if str(data.get('active', 1)) in ('0', 'false', 'False') else 1
        conn.execute('UPDATE %s SET %s WHERE id=?' % (table, ','.join('%s=?' % k for k in p)), list(p.values()) + [rid])
        audit(conn, user, 'update', label, rid, p['name'])
        return {'id': rid}
    cols = list(p.keys())
    cur = conn.execute('INSERT INTO %s(%s, created_at) VALUES (%s, ?)' % (table, ','.join(cols), ','.join('?' * len(cols))),
                       [p[c] for c in cols] + [now_ts()])
    audit(conn, user, 'create', label, cur.lastrowid, p['name'])
    return {'id': cur.lastrowid}


def list_simple(conn, table, q):
    where, params = ['1=1'], []
    act = str(q.get('active', '1'))
    if act in ('0', '1'):
        where.append('active=?')
        params.append(int(act))
    s = text(q.get('q'), 100)
    if s:
        where.append('norm(name) LIKE ?')
        params.append(like(s))
    if table == 'suppliers' and q.get('kind') in ('supplier', 'repair'):
        where.append("kind IN (?, 'both')")
        params.append(q.get('kind'))
    return all_rows(conn, 'SELECT * FROM %s WHERE %s ORDER BY name LIMIT 1000' % (table, ' AND '.join(where)), params)


def find_employee(conn, name):
    n = norm(name)
    if not n:
        return None
    e = one(conn, 'SELECT * FROM employees WHERE norm(name)=? AND active=1', (n,))
    if e:
        return e
    rows = all_rows(conn, 'SELECT * FROM employees WHERE norm(name) LIKE ? AND active=1', (like(name),))
    return rows[0] if len(rows) == 1 else None


def find_supplier(conn, name):
    n = norm(name)
    if not n:
        return None
    s = one(conn, 'SELECT * FROM suppliers WHERE norm(name)=?', (n,))
    if s:
        return s
    rows = all_rows(conn, 'SELECT * FROM suppliers WHERE norm(name) LIKE ? AND active=1', (like(name),))
    return rows[0] if len(rows) == 1 else None


# ================================================================ حركة المخزون والتكلفة
def post_move(conn, item_id, delta, unit_cost, voucher_id, line_id, ts, user_id, note=''):
    """
    القيد الوحيد الذي يغيّر رصيد الصنف. التكلفة بطريقة «الوارد أولاً يُصرف أولاً» (FIFO) حسب السعر الإفرادي لكل توريد:
    - الوارد: دفعة جديدة بسعر سطره (الإدخال بسعر فاتورته)
    - الصادر: من أقدم دفعة متبقية بسعرها ثم التي تليها؛ تكلفة السطر = مجموع الأجزاء ÷ الكمية
    - الإلغاء: يعيد الكميات إلى دفعاتها الأصلية بأسعارها
    تُعاد بعده قراءة حركة الصنف كاملة (fifo_replay) فتبقى كل التكاليف متّسقة.
    """
    it = one(conn, 'SELECT id, part_no, name, unit, qty, avg_cost FROM items WHERE id=?', (item_id,))
    if not it:
        raise AppError('الصنف غير موجود')
    q0, a0 = float(it['qty']), float(it['avg_cost'])
    delta = float(delta)
    if abs(delta) < EPS:
        return a0
    if delta < 0 and q0 + delta < -1e-7:
        raise AppError('الرصيد غير كافٍ للصنف %s - %s: المتوفر %s %s والمطلوب %s'
                       % (it['part_no'], it['name'], fq(q0), it['unit'], fq(-delta)))
    c = a0 if unit_cost is None else float(unit_cost)
    new_q = r6(q0 + delta)
    if abs(new_q) < 1e-7:
        new_q = 0.0
    conn.execute('UPDATE items SET qty=? WHERE id=?', (new_q, item_id))
    cur = conn.execute('INSERT INTO stock_ledger(item_id, voucher_id, line_id, ts, qty_in, qty_out, unit_cost, balance, '
                       'avg_cost, note, user_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                       (item_id, voucher_id, line_id, ts, delta if delta > 0 else 0, -delta if delta < 0 else 0, r6(c),
                        new_q, r6(a0), note, user_id))
    res = fifo_replay(conn, item_id)
    return res['cost'].get(cur.lastrowid, c)


ISSUE_TYPES = ('OUT', 'EXT', 'CUS', 'ADJ')


def fifo_replay(conn, item_id, write=True):
    """قراءة حركة الصنف من أولها بطريقة FIFO.
    تعيد: lots (الدفعات وما بقي منها وسعرها ومصدرها)، draws (من أي دفعة أُخذ كل صادر)، cost (تكلفة وحدة كل قيد).
    عند write: تُصحَّح تكلفة أسطر الصرف وإجماليات سنداتها ومتوسط قيمة الرصيد — ولا يُكتب إلا ما تغيّر."""
    rows = all_rows(conn, 'SELECT l.*, v.type AS vtype, v.no AS vno, v.date AS vdate, v.invoice_id, inv.invoice_no, s.name AS supplier '
                          'FROM stock_ledger l LEFT JOIN vouchers v ON v.id=l.voucher_id LEFT JOIN invoices inv ON inv.id=v.invoice_id '
                          'LEFT JOIN suppliers s ON s.id=v.supplier_id WHERE l.item_id=? ORDER BY l.id', (item_id,))
    line_cost = {}
    if rows:
        lids = [r['line_id'] for r in rows if r['line_id']]
        for i in range(0, len(lids), 500):
            chunk = lids[i:i + 500]
            for x in all_rows(conn, 'SELECT id, unit_cost, qty FROM voucher_lines WHERE id IN (%s)' % ','.join('?' * len(chunk)), chunk):
                line_cost[x['id']] = x
    # السند الملغى = كأنه لم يكن: قيده الأصلي وقيد إلغائه يحملان نفس (voucher_id, line_id) فيُستبعدان معاً من الدفعات،
    # فتُحسب كل الحركات اللاحقة من الدفعات الحقيقية فقط (مثل منطق الفاتورة المتأخرة).
    seen_keys, void = {}, set()
    for r in rows:
        if r['voucher_id'] and r['line_id']:
            k = (r['voucher_id'], r['line_id'])
            if k in seen_keys:
                void.add(k)
            else:
                seen_keys[k] = r
    lots, draws, cost = [], {}, {}
    lot_of_row = {}
    short = []          # صادر سبق وارده بعد استبعاد ملغى: [رقم القيد، الكمية الناقصة] يُغطّى من أول دفعة لاحقة
    q = 0.0
    acc = {'head': 0}   # أول دفعة غير فارغة: كل ما قبلها فارغ، فلا حاجة للمرور عليه

    def take(n):
        """يسحب n من أقدم الدفعات ويعيد قائمة (رقم الدفعة، الكمية، السعر)"""
        got = []
        while acc['head'] < len(lots) and lots[acc['head']]['remaining'] <= EPS:
            acc['head'] += 1
        for i in range(acc['head'], len(lots)):
            if n <= EPS:
                break
            L = lots[i]
            if L['remaining'] <= EPS:
                continue
            k = min(L['remaining'], n)
            L['remaining'] -= k
            n -= k
            got.append((i, k, L['unit_cost']))
        return got, n

    def unit_cost_of(got, n_total, fallback):
        return sum(k * uc for _, k, uc in got) / n_total if n_total > EPS else fallback

    for r in rows:
        cin, cout = float(r['qty_in'] or 0), float(r['qty_out'] or 0)
        key = (r['voucher_id'], r['line_id'])
        c = float(r['unit_cost'] or 0)
        if key in void:                                  # قيد ملغى أو قيد إلغائه: لا أثر على الدفعات
            first = seen_keys[key]
            if first['id'] != r['id']:
                c = float(first['_new'][0]) if '_new' in first else float(first['unit_cost'] or 0)
            q += cin - cout
        elif cin > EPS:
            if r['vtype'] in ('IN', 'OPEN') and r['line_id'] in line_cost:
                c = float(line_cost[r['line_id']]['unit_cost'] or 0)
            lots.append({'ledger_id': r['id'], 'ts': r['ts'], 'qty': cin, 'remaining': cin, 'unit_cost': c, 'vtype': r['vtype'],
                         'voucher_id': r['voucher_id'], 'voucher_no': r['vno'], 'date': r['vdate'] or (r['ts'] or '')[:10],
                         'invoice_id': r['invoice_id'], 'invoice_no': r['invoice_no'] or '', 'supplier': r['supplier'] or ''})
            li = len(lots) - 1
            lot_of_row[r['id']] = li
            while short and lots[li]['remaining'] > EPS:  # تغطية صادر سابق لم تكفه الدفعات
                s_ = short[0]
                k = min(s_[1], lots[li]['remaining'])
                lots[li]['remaining'] -= k
                s_[1] -= k
                draws[s_[0]].append((li, k, c))
                if s_[1] <= EPS:
                    short.pop(0)
            q += cin
        elif cout > EPS:
            got, left = take(cout)
            draws[r['id']] = got
            if left > EPS:
                short.append([r['id'], left])
            c = unit_cost_of(got, cout - left, lots[-1]['unit_cost'] if lots else c)
            q -= cout
        cost[r['id']] = c
        while acc['head'] < len(lots) and lots[acc['head']]['remaining'] <= EPS:
            acc['head'] += 1
        active = lots[acc['head']:]          # ما قبل head دفعات فارغة — نفس الجمع ونفس الترتيب
        val = sum(L['remaining'] * L['unit_cost'] for L in active if L['remaining'] > EPS)
        rem = sum(L['remaining'] for L in active if L['remaining'] > EPS)
        unit_val = val / rem if rem > EPS else (lots[-1]['unit_cost'] if lots else c)
        r['_new'] = (r6(c), r6(q) if abs(q) > 1e-7 else 0.0, r6(unit_val))
    # الصادر الذي غُطّي لاحقاً: كلفته من الدفعات التي غطّته؛ وما بقي بلا دفعة (رصيد سالب قديم) بآخر سعر معروف
    last = lots[-1]['unit_cost'] if lots else 0.0
    open_short = {s_[0]: s_[1] for s_ in short}
    for r in rows:
        if r['id'] in draws:
            got = draws[r['id']]
            if r['id'] in open_short:
                got.append((None, open_short[r['id']], last))
            cout = float(r['qty_out'] or 0)
            c = unit_cost_of(got, cout, last)
            cost[r['id']] = c
            r['_new'] = (r6(c),) + r['_new'][1:]
    if write:
        touched = set()
        for r in rows:
            c, bal, uv = r['_new']
            if abs((r['unit_cost'] or 0) - c) > 1e-6 or abs((r['balance'] or 0) - bal) > 1e-6 or abs((r['avg_cost'] or 0) - uv) > 1e-6:
                conn.execute('UPDATE stock_ledger SET unit_cost=?, balance=?, avg_cost=? WHERE id=?', (c, bal, uv, r['id']))
            if r['id'] in draws and r['vtype'] in ISSUE_TYPES and r['line_id'] in line_cost:
                ln = line_cost[r['line_id']]
                if abs((ln['unit_cost'] or 0) - c) > 1e-6:
                    tot = r6(ln['qty'] * c) if r['vtype'] == 'ADJ' else r6(abs(ln['qty']) * c)
                    conn.execute('UPDATE voucher_lines SET unit_cost=?, total=? WHERE id=?', (c, tot, r['line_id']))
                    touched.add(r['voucher_id'])
        if rows:
            uv = rows[-1]['_new'][2]
            conn.execute('UPDATE items SET avg_cost=? WHERE id=? AND ABS(avg_cost-?)>1e-6', (uv, item_id, uv))
        for vid in touched:
            conn.execute('UPDATE vouchers SET total=(SELECT COALESCE(SUM(total),0) FROM voucher_lines WHERE voucher_id=?) WHERE id=?', (vid, vid))
            u = one(conn, 'SELECT id FROM units WHERE id IN (SELECT unit_id FROM unit_events WHERE voucher_id=?) LIMIT 1', (vid,))
            if u:
                conn.execute('UPDATE units SET cost=(SELECT unit_cost FROM voucher_lines WHERE voucher_id=? LIMIT 1) WHERE id=?', (vid, u['id']))
        cost['_touched'] = len(touched)
    return {'lots': lots, 'draws': draws, 'cost': cost}


def item_lots(conn, item_id):
    """دفعات الصنف المتبقية في المستودع: من أي فاتورة/سند، وكم بقي، وبأي سعر إفرادي"""
    res = fifo_replay(conn, item_id, write=False)
    return [{k: L[k] for k in ('voucher_id', 'voucher_no', 'date', 'invoice_id', 'invoice_no', 'supplier', 'vtype', 'qty', 'unit_cost')}
            | {'left_qty': r6(L['remaining'])} for L in res['lots'] if L['remaining'] > EPS]


def voucher_draws(conn, vid):
    """لكل سطر صرف في السند: الأجزاء المأخوذة من كل دفعة (الكمية × السعر الإفرادي ومصدره)"""
    out = {}
    lines = all_rows(conn, 'SELECT DISTINCT item_id FROM stock_ledger WHERE voucher_id=?', (vid,))
    for x in lines:
        res = fifo_replay(conn, x['item_id'], write=False)
        ids = {r['id']: r['line_id'] for r in all_rows(conn, 'SELECT id, line_id FROM stock_ledger WHERE voucher_id=? AND item_id=? AND qty_out>0',
                                                       (vid, x['item_id']))}
        for lid, line_id in ids.items():
            if lid in res['draws'] and line_id not in out:
                parts = []
                for i, k, uc in res['draws'][lid]:
                    L = res['lots'][i] if i is not None else {}
                    parts.append({'qty': r6(k), 'unit_cost': r6(uc), 'voucher_no': L.get('voucher_no', ''), 'voucher_id': L.get('voucher_id'),
                                  'invoice_no': L.get('invoice_no', ''), 'date': L.get('date', ''), 'vtype': L.get('vtype', '')})
                out[line_id] = parts
    return out


def fifo_migrate(conn):
    """ترقية لمرة واحدة: إعادة احتساب كل الحركات السابقة بطريقة FIFO"""
    if scalar(conn, "SELECT value FROM settings WHERE key='costing_method'") == 'fifo':
        return 0
    n = 0
    for r in all_rows(conn, 'SELECT DISTINCT item_id FROM stock_ledger'):
        n += fifo_replay(conn, r['item_id'])['cost'].get('_touched', 0)
    conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('costing_method', 'fifo')")
    return n


def last_issue_cost(conn, machine_id, item_id):
    return scalar(conn, "SELECT vl.unit_cost FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id "
                        "WHERE v.type='OUT' AND v.status='posted' AND v.machine_id=? AND vl.item_id=? "
                        "ORDER BY v.date DESC, v.time DESC, vl.id DESC LIMIT 1", (machine_id, item_id))


def net_issued(conn, machine_id, item_id):
    return scalar(conn, "SELECT COALESCE(SUM(CASE WHEN v.type='OUT' THEN vl.qty ELSE -vl.qty END),0) "
                        "FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id WHERE v.status='posted' "
                        "AND v.type IN ('OUT','RET') AND v.machine_id=? AND vl.item_id=?", (machine_id, item_id)) or 0


def create_voucher(conn, user, data, internal=False):
    vtype = text(data.get('type')).upper()
    if vtype not in VTYPES:
        raise AppError('نوع السند غير صحيح')
    if not internal:
        need(user, VTYPE_PERM[vtype])
    vdate = valid_date(data.get('date') or today(), 'تاريخ السند')
    vtime = valid_time(data.get('time'))
    if vdate > today():
        raise AppError('لا يمكن أن يكون تاريخ السند في المستقبل')
    if not internal and not has(user, 'backdate'):
        if vdate != today():
            raise AppError('ليست لديك صلاحية إدخال سند بتاريخ سابق — يُسجل السند بتاريخ اليوم')
        vtime = now().strftime('%H:%M')
    lines = data.get('lines') or []
    if not isinstance(lines, list) or not lines:
        raise AppError('أضف صنفاً واحداً على الأقل')
    if len(lines) > 1000:
        raise AppError('عدد الأسطر كبير جداً')

    machine_id = supplier_id = employee_id = wo_id = pr_id = None
    receiver_name = text(data.get('receiver_name'), 120)
    hour_meter = num(data.get('hour_meter'), 'عداد الساعات', allow_none=True, min_value=0)
    invoice_no = text(data.get('invoice_no'), 60)
    invoice_date = valid_date(data.get('invoice_date'), 'تاريخ الفاتورة', allow_empty=True)
    # استلام بلا فاتورة: لا قيمة تقديرية، ويُوسم «بانتظار الفاتورة» حتى تُدخل الفاتورة وأسعارها
    awaiting = vtype == 'IN' and not invoice_no and str(data.get('awaiting_invoice')) in ('1', 'true', 'True')
    fx = fx_input(data) if vtype == 'IN' and not awaiting else None
    issue_mid = int_or_none(data.get('issue_machine_id')) if vtype == 'IN' else None

    m = None
    lube_pid = int_or_none(data.get('lube_point_id')) if vtype == 'OUT' else None
    if lube_pid:      # صرف براميل زيوت لنقطة تزويد: لا آلية؛ الكلفة تُحمَّل على الآليات باللتر من النموذج اليومي
        lp = one(conn, 'SELECT * FROM lube_points WHERE id=? AND active=1', (lube_pid,))
        if not lp:
            raise AppError('نقطة التزويد غير موجودة')
        employee_id = int_or_none(data.get('employee_id'))
        if employee_id:
            e = one(conn, 'SELECT * FROM employees WHERE id=?', (employee_id,))
            if not e:
                raise AppError('الموظف غير موجود')
            receiver_name = e['name']
        receiver_name = receiver_name or lp['name']
    elif vtype in ('OUT', 'RET'):
        machine_id = int_or_none(data.get('machine_id'))
        m = one(conn, 'SELECT * FROM machines WHERE id=?', (machine_id,)) if machine_id else None
        if not m:
            raise AppError('اختر الآلية التي ستُحمّل عليها التكلفة')
        if not m['active']:
            raise AppError('الآلية %s غير فعالة' % m['code'])
        employee_id = int_or_none(data.get('employee_id'))
        if employee_id:
            e = one(conn, 'SELECT * FROM employees WHERE id=?', (employee_id,))
            if not e:
                raise AppError('الموظف غير موجود')
            receiver_name = e['name']
        if vtype == 'OUT' and not receiver_name:
            raise AppError('حدد اسم المستلم')
    if (vtype == 'OUT' and machine_id) or issue_mid:
        # الزيوت والشحوم المرتبطة بسائل لا تُصرف من المستودع على آلية: تُصرف لنقطة تزويد، ثم تُسجّل على الآليات من النموذج اليومي
        ids = [int_or_none(ln.get('item_id')) for ln in lines if isinstance(ln, dict)]
        ids = [i for i in ids if i]
        if ids:
            bad = all_rows(conn, 'SELECT f.name FROM fluids f WHERE f.active=1 AND f.item_id IN (%s)' % ','.join('?' * len(ids)), ids)
            if bad:
                raise AppError('«%s» زيت/سائل يُصرف لنقطة تزويد وليس على آلية — اختر «نقطة تزويد زيوت» كجهة صرف' % '، '.join(b['name'] for b in bad))
    custody_id, cus_src = None, {}
    if vtype in ('CUS', 'CUR'):
        employee_id = int_or_none(data.get('employee_id'))
        if employee_id:
            e = one(conn, 'SELECT * FROM employees WHERE id=?', (employee_id,))
            if not e:
                raise AppError('الموظف غير موجود')
            receiver_name = e['name']
        if vtype == 'CUS' and not receiver_name:
            raise AppError('حدد الموظف أو الشخص الذي يستلم العهدة')
        if vtype == 'CUR':
            custody_id = int_or_none(data.get('custody_id'))
            cv = one(conn, "SELECT * FROM vouchers WHERE id=? AND type='CUS'", (custody_id,)) if custody_id else None
            if not cv or cv['status'] != 'posted':
                raise AppError('حدد سند العهدة الذي تُرجَع منه المواد')
            employee_id, receiver_name = cv['employee_id'], cv['receiver_name']
            cus_src = {r['id']: r for r in all_rows(conn, 'SELECT * FROM voucher_lines WHERE voucher_id=?', (custody_id,))}
    party = {'party_kind': '', 'party_name': '', 'party_ref': '', 'ext_machine': '', 'recoverable': 0}
    if vtype == 'EXT':
        pk = text(data.get('party_kind'))
        if pk not in PARTY_KINDS:
            raise AppError('حدد نوع الجهة (مقاول فرعي / مشروع آخر / جهة أخرى)')
        party = {'party_kind': pk, 'party_name': req_text(data.get('party_name'), 'اسم الجهة', 150),
                 'party_ref': text(data.get('party_ref'), 80), 'ext_machine': text(data.get('ext_machine'), 80),
                 'recoverable': 1 if str(data.get('recoverable')) in ('1', 'true', 'True') else 0}
        if not receiver_name:
            raise AppError('حدد اسم المستلم')
    if vtype == 'IN':
        supplier_id = int_or_none(data.get('supplier_id'))
        if supplier_id and not one(conn, 'SELECT id FROM suppliers WHERE id=?', (supplier_id,)):
            raise AppError('المورد غير موجود')
        pr_id = int_or_none(data.get('pr_id'))
        if pr_id:
            pr = one(conn, 'SELECT * FROM purchase_requests WHERE id=?', (pr_id,))
            if not pr:
                raise AppError('طلب الشراء غير موجود')
            if pr['status'] not in ('approved', 'ordered', 'partial'):
                raise AppError('طلب الشراء %s حالته "%s" ولا يمكن الاستلام عليه' % (pr['no'], PR_STATUS[pr['status']]))
        if invoice_no and not supplier_id:
            raise AppError('حدد المورد ليتم ربط رقم الفاتورة')
        if fx and fx['currency'] != BASE_CURRENCY and not invoice_no:
            raise AppError('الاستلام بعملة أجنبية يحتاج رقم الفاتورة')
        if fx and invoice_no:
            fx_check_invoice(conn, supplier_id, invoice_no, fx)

    parsed, fx_prices = [], []
    for i, ln in enumerate(lines, 1):
        if not isinstance(ln, dict):
            raise AppError('السطر %d غير صحيح' % i)
        item_id = int_or_none(ln.get('item_id'))
        it = one(conn, 'SELECT * FROM items WHERE id=?', (item_id,)) if item_id else None
        if not it:
            raise AppError('السطر %d: اختر الصنف' % i)
        qty = num(ln.get('qty'), 'الكمية في السطر %d' % i)
        if vtype == 'ADJ':
            if abs(qty) < EPS:
                raise AppError('السطر %d: كمية التسوية لا يمكن أن تكون صفراً' % i)
        elif qty <= EPS:
            raise AppError('السطر %d: الكمية يجب أن تكون أكبر من صفر' % i)
        cost = None
        if vtype in ('IN', 'OPEN'):
            if awaiting:
                cost = num(ln.get('unit_cost'), 'سعر الوحدة في السطر %d' % i, allow_none=True, min_value=0) or 0.0
            else:
                cost = num(ln.get('unit_cost'), 'سعر الوحدة في السطر %d' % i, min_value=0)
            if fx and fx['currency'] != BASE_CURRENCY:     # السعر المُدخل بعملة الفاتورة: يُحوَّل للدينار ويُحفظ الأصل
                fx_prices.append(cost)
                cost = r6(cost * fx['rate'])
        parsed.append((it, qty, cost, text(ln.get('notes'), 200)))
    cur_meta = []
    if vtype == 'CUR':
        used = {}
        for i, ((it, qty, _, _), ln) in enumerate(zip(parsed, lines), 1):
            src = cus_src.get(int_or_none(ln.get('src_line_id')))
            if not src or src['item_id'] != it['id']:
                raise AppError('السطر %d: الصنف غير موجود في سند العهدة' % i)
            cond = text(ln.get('cond')) or 'good'
            if cond not in CUSTODY_COND:
                raise AppError('السطر %d: حالة المادة غير صحيحة' % i)
            used[src['id']] = used.get(src['id'], 0) + qty
            left = src['qty'] - (src['returned_qty'] or 0) - (src['closed_qty'] or 0)
            if used[src['id']] > left + 1e-7:
                raise AppError('السطر %d: المتبقي في العهدة من %s هو %s فقط' % (i, it['part_no'], fq(left)))
            cur_meta.append((src, cond))

    if vtype == 'RET':
        agg = {}
        for it, qty, _, _ in parsed:
            agg[it['id']] = agg.get(it['id'], 0) + qty
        for it, _, _, _ in parsed:
            avail = net_issued(conn, machine_id, it['id'])
            if agg[it['id']] > avail + 1e-7:
                raise AppError('لا يمكن إرجاع %s من الصنف %s: صافي المصروف لهذه الآلية %s فقط'
                               % (fq(agg[it['id']]), it['part_no'], fq(avail)))

    if vtype in ('OUT', 'EXT', 'CUS'):
        agg, warn = {}, []
        for it, qty, _, _ in parsed:
            agg.setdefault(it['id'], [it, 0.0])[1] += qty
        for item_id, (it, qty) in agg.items():
            others = [r for r in item_reservations(conn, item_id) if not (vtype == 'OUT' and r['machine_id'] and r['machine_id'] == machine_id)]
            held = sum(r['remaining'] for r in others)
            if held > EPS and (it['qty'] or 0) - qty < held - 1e-7:
                warn.append('%s: %s' % (it['part_no'], '، '.join('%s %s لطلب الشراء %s%s' % (fq(r['remaining']), it['unit'], r['no'],
                                                                                            (' — الآلية ' + r['machine']) if r['machine'] else '') for r in others)))
        if warn and str(data.get('override_reserved')) not in ('1', 'true', 'True'):
            raise AppError('⚠️ مواد محجوزة لطلبات شراء لم تُورَّد بعد:\n' + '\n'.join(warn) + '\nهل تريد الصرف رغم ذلك؟', 409, 'reserved')
        if warn:
            data['notes'] = (text(data.get('notes'), 800) + ' — صُرف رغم الحجز: ' + ' | '.join(warn))[:1000]
    tyre_plan = None
    if vtype == 'OUT' and machine_id and not data.get('_skip_tyres'):     # الإطارات: S/N وبيانات كل حبة عند الصرف على آلية
        from . import tyreflow
        tyre_plan = tyreflow.check_voucher_tyres(conn, parsed, lines)
        if not any(tyre_plan):
            tyre_plan = None
    site = ''
    if vtype in ('OUT', 'RET'):
        site = text(data.get('site'), 100) or (m['site'] if m else '') or ''
    no = doc_no(conn, vtype, vdate)
    cur = conn.execute('INSERT INTO vouchers(no, type, date, time, supplier_id, pr_id, machine_id, wo_id, employee_id, '
                       'receiver_name, hour_meter, reason, ref_no, notes, total, status, created_by, created_at, site) '
                       "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,'posted',?,?,?)",
                       (no, vtype, vdate, vtime, supplier_id, pr_id, machine_id, wo_id, employee_id, receiver_name,
                        hour_meter, text(data.get('reason'), 120), text(data.get('ref_no'), 60),
                        text(data.get('notes'), 1000), user['id'], now_ts(), site))
    vid = cur.lastrowid
    if lube_pid:
        conn.execute('UPDATE vouchers SET lube_point_id=? WHERE id=?', (lube_pid, vid))
    if custody_id:
        conn.execute('UPDATE vouchers SET custody_id=? WHERE id=?', (custody_id, vid))
    if vtype == 'EXT':
        conn.execute('UPDATE vouchers SET party_kind=?, party_name=?, party_ref=?, ext_machine=?, recoverable=? WHERE id=?',
                     (party['party_kind'], party['party_name'], party['party_ref'], party['ext_machine'], party['recoverable'], vid))
    move_ts = '%s %s' % (vdate, vtime)
    total = 0.0
    note = '%s %s' % (VTYPES[vtype], no)
    for li, (it, qty, cost, lnotes) in enumerate(parsed):
        avg_now = scalar(conn, 'SELECT avg_cost FROM items WHERE id=?', (it['id'],))
        cond, src = '', None
        if vtype in ('OUT', 'EXT', 'CUS'):
            unit_cost, delta = avg_now, -qty
        elif vtype == 'CUR':
            src, cond = cur_meta[li]
            unit_cost, delta = src['unit_cost'], (qty if cond == 'good' else 0)
        elif vtype == 'RET':
            last = last_issue_cost(conn, machine_id, it['id'])
            unit_cost, delta = (last if last is not None else avg_now), qty
        elif vtype in ('IN', 'OPEN'):
            unit_cost, delta = cost, qty
        else:  # ADJ
            unit_cost, delta = avg_now, qty
        line_total = r6(qty * unit_cost) if vtype == 'ADJ' else r6(abs(qty) * unit_cost)
        lcur = conn.execute('INSERT INTO voucher_lines(voucher_id, item_id, qty, unit_cost, total, notes, cond, src_line_id) VALUES (?,?,?,?,?,?,?,?)',
                            (vid, it['id'], qty, r6(unit_cost), line_total, lnotes, cond, src['id'] if src else None))
        if abs(delta) > EPS:
            c = post_move(conn, it['id'], delta, unit_cost, vid, lcur.lastrowid, move_ts, user['id'], note)
            if delta < 0 and abs(c - unit_cost) > 1e-9:          # الصرف بسعر الدفعات (FIFO)
                unit_cost = c
                line_total = r6(qty * unit_cost) if vtype == 'ADJ' else r6(abs(qty) * unit_cost)
                conn.execute('UPDATE voucher_lines SET unit_cost=?, total=? WHERE id=?', (r6(unit_cost), line_total, lcur.lastrowid))
        if fx_prices:
            conn.execute('UPDATE voucher_lines SET fx_price=?, base_cost=? WHERE id=?', (fx_prices[li], r6(unit_cost), lcur.lastrowid))
        if src:
            conn.execute('UPDATE voucher_lines SET %s=%s+? WHERE id=?' % (('returned_qty',) * 2 if cond == 'good' else ('closed_qty',) * 2), (qty, src['id']))
        if vtype in ('IN', 'OPEN'):
            conn.execute('UPDATE items SET last_cost=? WHERE id=?', (r6(unit_cost), it['id']))
        total += line_total
    conn.execute('UPDATE vouchers SET total=?, awaiting_invoice=? WHERE id=?', (r6(total), 1 if awaiting else 0, vid))

    if vtype == 'IN':
        if pr_id:
            apply_pr_receipt(conn, user, pr_id, [(it['id'], qty) for it, qty, _, _ in parsed], +1)
        if invoice_no:
            inv_link = link_invoice(conn, user, vid, supplier_id, invoice_no, invoice_date or vdate, pr_id, fx)
            allocate_landed(conn, inv_link)
    if vtype == 'OUT' and hour_meter:
        conn.execute('UPDATE machines SET hour_meter=? WHERE id=? AND hour_meter < ?', (hour_meter, machine_id, hour_meter))
        conn.execute("INSERT INTO meter_readings(machine_id, reading, date, source, user_id, created_at, notes) VALUES (?,?,?,'voucher',?,?,?)",
                     (machine_id, hour_meter, vdate, user['id'], now_ts(), no))
    if vtype == 'OUT' and machine_id:          # الصرف للآلية نفسها يستهلك ما حُجز لها في طلبات الشراء
        for it, qty, _, _ in parsed:
            left = qty
            for r in item_reservations(conn, it['id']):
                if left <= EPS:
                    break
                if r['machine_id'] != machine_id:
                    continue
                take = min(r['remaining'], left)
                conn.execute('UPDATE pr_lines SET issued_qty=issued_qty+? WHERE id=?', (take, r['line_id']))
                left -= take
    if vtype == 'OUT':
        from . import units as units_mod
        for (it, qty, _, _), ln in zip(parsed, lines):
            if ln.get('old_part'):
                n = max(1, int(round(qty)))
                for k in range(min(n, 50)):
                    units_mod.register(conn, user, {
                        'kind': 'part', 'item_id': it['id'], 'origin': 'used', 'machine_id': machine_id, 'wo_id': wo_id,
                        'date': vdate, 'hour_meter': hour_meter, 'person': receiver_name,
                        'reason': 'استُبدلت بقطعة جديدة — سند %s' % no, 'condition': text(ln.get('old_condition')) or 'repair',
                        'serial_no': text(ln.get('old_serial'), 60) if k == 0 else '', 'voucher_id': vid}, internal=True)
    if tyre_plan:
        from . import tyreflow
        tyreflow.issue_from_voucher(conn, user, vid, no, machine_id, vdate, tyre_plan, receiver_name)
    audit(conn, user, 'create', 'voucher', vid, '%s %s — القيمة %.3f' % (VTYPES[vtype], no, total))
    out = {'id': vid, 'no': no, 'total': r6(total)}
    if vtype == 'IN' and invoice_no:
        out['invoice_id'] = inv_link
    if issue_mid:       # إدخال ثم صرف مباشر على الآلية بنفس الكميات
        need(user, 'issue_create')
        o = create_voucher(conn, user, {'type': 'OUT', 'machine_id': issue_mid, 'date': vdate, 'time': vtime,
                                        'receiver_name': text(data.get('issue_receiver'), 120) or receiver_name or user['full_name'],
                                        'employee_id': data.get('issue_employee_id'), 'hour_meter': data.get('issue_hour_meter'),
                                        'pr_id': pr_id, 'reason': 'صرف مباشر من سند الإدخال %s' % no, 'notes': text(data.get('notes'), 500),
                                        'lines': [{'item_id': it['id'], 'qty': qty, 'tyres': ln.get('tyres')} for (it, qty, _, _), ln in zip(parsed, lines)]}, internal=True)
        out['out_id'], out['out_no'] = o['id'], o['no']
    return out


def cancel_voucher(conn, user, vid, reason):
    need(user, 'vouchers_cancel')
    v = one(conn, 'SELECT * FROM vouchers WHERE id=?', (vid,))
    if not v:
        raise AppError('السند غير موجود', 404)
    if v['status'] != 'posted':
        raise AppError('السند ملغى مسبقاً')
    if v['stocktake_id']:
        raise AppError('لا يمكن إلغاء تسوية ناتجة عن جرد معتمد')
    reason = req_text(reason, 'سبب الإلغاء', 300)
    ts = now().strftime('%Y-%m-%d %H:%M')
    lines = all_rows(conn, 'SELECT * FROM voucher_lines WHERE voucher_id=? ORDER BY id DESC', (vid,))
    if v['type'] == 'OUT':
        agg = {}
        for ln in lines:
            agg[ln['item_id']] = agg.get(ln['item_id'], 0) + ln['qty']
        for item_id, q in agg.items():
            if net_issued(conn, v['machine_id'], item_id) - q < -1e-7:
                raise AppError('لا يمكن إلغاء سند الصرف لوجود سند إرجاع مرتبط بنفس الأصناف لهذه الآلية — ألغِ سند الإرجاع أولاً')
    if v['type'] == 'OUT':      # إطارات صُرفت بهذا السند: الإلغاء قبل التركيب فقط، وتعود لرصيد المستودع بأرقامها
        from . import tyreflow
        tyreflow.on_voucher_cancel(conn, vid)
    if v['type'] == 'CUS' and scalar(conn, "SELECT COUNT(*) FROM vouchers WHERE type='CUR' AND custody_id=? AND status='posted'", (vid,)):
        raise AppError('لا يمكن إلغاء سند العهدة لوجود سندات إرجاع مرتبطة به — ألغِها أولاً')
    if v['type'] == 'CUR':
        for ln in lines:
            conn.execute('UPDATE voucher_lines SET %s=%s-? WHERE id=?' % (('returned_qty',) * 2 if ln['cond'] == 'good' else ('closed_qty',) * 2),
                         (ln['qty'], ln['src_line_id']))
    # الإلغاء يعكس قيود السند نفسها في دفتر الحركة (لا يُعاد اشتقاقها من نوع السند)؛
    # قيد الإلغاء يحمل نفس (السند، السطر) فتعامله FIFO مع أصله «كأنه لم يكن»
    for mv in all_rows(conn, 'SELECT item_id, line_id, qty_in, qty_out, unit_cost FROM stock_ledger WHERE voucher_id=? ORDER BY id DESC', (vid,)):
        try:
            post_move(conn, mv['item_id'], float(mv['qty_out'] or 0) - float(mv['qty_in'] or 0), mv['unit_cost'], vid, mv['line_id'], ts,
                      user['id'], 'إلغاء %s' % v['no'])
        except AppError as e:
            raise AppError('لا يمكن إلغاء السند — ' + e.message)
    conn.execute("UPDATE vouchers SET status='cancelled', cancelled_by=?, cancelled_at=?, cancel_reason=? WHERE id=?",
                 (user['id'], now_ts(), reason, vid))
    if v['type'] == 'IN' and v['pr_id']:
        apply_pr_receipt(conn, user, v['pr_id'], [(ln['item_id'], ln['qty']) for ln in lines], -1)
    if v['invoice_id']:
        recompute_invoice(conn, v['invoice_id'])
        if v['type'] == 'IN':
            allocate_landed(conn, v['invoice_id'])      # تكاليف الاستيراد تُعاد قسمتها على ما بقي من استلامات الفاتورة
    audit(conn, user, 'cancel', 'voucher', vid, '%s — %s' % (v['no'], reason))
    return {'id': vid}


def settle_external(conn, user, vid, note):
    need(user, 'external_issue')
    v = one(conn, "SELECT * FROM vouchers WHERE id=? AND type='EXT'", (vid,))
    if not v:
        raise AppError('السند غير موجود', 404)
    if not v['recoverable']:
        raise AppError('هذا السند غير مصنف كقابل للاسترداد')
    conn.execute('UPDATE vouchers SET settled=1, settle_note=? WHERE id=?', (req_text(note, 'بيان التسوية', 300), vid))
    audit(conn, user, 'settle', 'voucher', vid, v['no'])
    return {'id': vid}


def list_vouchers(conn, q):
    where, params = ['1=1'], []
    t = text(q.get('type')).upper()
    if t in VTYPES:
        where.append('v.type=?')
        params.append(t)
    if text(q.get('status')) in ('posted', 'cancelled'):
        where.append('v.status=?')
        params.append(text(q.get('status')))
    f = valid_date(q.get('from'), 'من تاريخ', allow_empty=True)
    to = valid_date(q.get('to'), 'إلى تاريخ', allow_empty=True)
    if f:
        where.append('v.date>=?')
        params.append(f)
    if to:
        where.append('v.date<=?')
        params.append(to)
    for key, col in (('machine_id', 'v.machine_id'), ('supplier_id', 'v.supplier_id'), ('employee_id', 'v.employee_id'),
                     ('wo_id', 'v.wo_id'), ('pr_id', 'v.pr_id'), ('invoice_id', 'v.invoice_id')):
        val = int_or_none(q.get(key))
        if val:
            where.append('%s=?' % col)
            params.append(val)
    s = text(q.get('q'), 100)
    if s:
        p = like(s)
        where.append('(norm(v.no) LIKE ? OR norm(v.receiver_name) LIKE ? OR norm(v.notes) LIKE ? OR norm(m.code) LIKE ? '
                     'OR norm(s.name) LIKE ? OR EXISTS (SELECT 1 FROM voucher_lines xl JOIN items xi ON xi.id=xl.item_id '
                     'WHERE xl.voucher_id=v.id AND (norm(xi.part_no) LIKE ? OR norm(xi.name) LIKE ?)))')
        params += [p] * 7
    if q.get('_hide_ext'):
        where.append("v.type<>'EXT'")
    w = ' AND '.join(where)
    limit = max(1, min(int_or(q.get('limit'), 200), 2000))
    offset = max(0, int_or(q.get('offset'), 0))
    base = ('FROM vouchers v LEFT JOIN machines m ON m.id=v.machine_id LEFT JOIN suppliers s ON s.id=v.supplier_id '
            'LEFT JOIN users u ON u.id=v.created_by LEFT JOIN invoices inv ON inv.id=v.invoice_id '
            'LEFT JOIN work_orders w ON w.id=v.wo_id WHERE %s' % w)
    total = scalar(conn, 'SELECT COUNT(*) ' + base, params)
    rows = all_rows(conn, 'SELECT v.*, m.code AS machine_code, m.type AS machine_type, m.plate_no AS machine_plate, s.name AS supplier, '
                          'u.full_name AS created_by_name, inv.invoice_no, w.no AS wo_no, '
                          '(SELECT name FROM lube_points WHERE id=v.lube_point_id) AS lube_point, '
                          '(SELECT COUNT(*) FROM voucher_lines WHERE voucher_id=v.id) AS lines_count ' + base +
                    ' ORDER BY v.date DESC, v.time DESC, v.id DESC LIMIT ? OFFSET ?', params + [limit, offset])
    return {'rows': rows, 'count': total}


def get_voucher_detail(conn, vid):
    v = one(conn, 'SELECT v.*, m.code AS machine_code, m.type AS machine_type, m.model AS machine_model, m.plate_no AS machine_plate, '
                  'm.make AS machine_make, m.meter_unit, '
                  's.name AS supplier, u.full_name AS created_by_name, cu.full_name AS cancelled_by_name, '
                  'inv.invoice_no, inv.date AS invoice_date, w.no AS wo_no, p.no AS pr_no, e.job_title AS receiver_title, lp.name AS lube_point '
                  'FROM vouchers v LEFT JOIN machines m ON m.id=v.machine_id LEFT JOIN suppliers s ON s.id=v.supplier_id '
                  'LEFT JOIN users u ON u.id=v.created_by LEFT JOIN users cu ON cu.id=v.cancelled_by '
                  'LEFT JOIN invoices inv ON inv.id=v.invoice_id LEFT JOIN work_orders w ON w.id=v.wo_id '
                  'LEFT JOIN purchase_requests p ON p.id=v.pr_id LEFT JOIN employees e ON e.id=v.employee_id LEFT JOIN lube_points lp ON lp.id=v.lube_point_id '
                  'WHERE v.id=?', (vid,))
    if not v:
        raise AppError('السند غير موجود', 404)
    v['lines'] = all_rows(conn, 'SELECT vl.*, i.part_no, i.name, i.unit, i.location FROM voucher_lines vl '
                                'JOIN items i ON i.id=vl.item_id WHERE vl.voucher_id=? ORDER BY vl.id', (vid,))
    v['attachments'] = list_attachments(conn, 'voucher', vid)
    v['type_label'] = VTYPES.get(v['type'], v['type'])
    if v['type'] == 'CUS':
        for ln in v['lines']:
            ln['outstanding'] = r6(ln['qty'] - (ln['returned_qty'] or 0) - (ln['closed_qty'] or 0))
        v['outstanding'] = r6(sum(ln['outstanding'] for ln in v['lines']))
        v['returns'] = all_rows(conn, "SELECT id, no, date, status, total FROM vouchers WHERE type='CUR' AND custody_id=? ORDER BY id", (vid,))
    if v['type'] == 'CUR' and v['custody_id']:
        v['custody_no'] = scalar(conn, 'SELECT no FROM vouchers WHERE id=?', (v['custody_id'],))
        for ln in v['lines']:
            ln['cond_label'] = CUSTODY_COND.get(ln['cond'], '')
    if v['type'] in ISSUE_TYPES:
        dr = voucher_draws(conn, vid)
        for ln in v['lines']:
            ln['draws'] = dr.get(ln['id'], [])
    return v


# ================================================================ طلبات الشراء
def pr_lines_payload(conn, lines):
    out = []
    if not isinstance(lines, list):
        raise AppError('أسطر الطلب غير صحيحة')
    for i, ln in enumerate(lines, 1):
        item_id = int_or_none(ln.get('item_id'))
        part_no = text(ln.get('part_no'), 60).upper()
        desc = text(ln.get('description'), 200)
        unit = text(ln.get('unit'), 20)
        it = None
        if item_id:
            it = one(conn, 'SELECT * FROM items WHERE id=?', (item_id,))
            if not it:
                raise AppError('السطر %d: الصنف غير موجود' % i)
        elif part_no:
            it = find_item_by_code(conn, part_no)
        if it:
            item_id, part_no = it['id'], it['part_no']
            desc = desc or it['name']
            unit = unit or it['unit']
        if not desc and not part_no:
            raise AppError('السطر %d: أدخل الصنف أو الوصف' % i)
        qty = num(ln.get('qty'), 'الكمية في السطر %d' % i)
        if qty <= EPS:
            raise AppError('السطر %d: الكمية يجب أن تكون أكبر من صفر' % i)
        est = num(ln.get('est_price') or 0, 'السعر التقديري في السطر %d' % i, min_value=0)
        source = 'stock' if ln.get('source') == 'stock' else 'order'
        if source == 'stock' and not item_id:
            raise AppError('السطر %d: لا يمكن حجز صنف غير معرّف بالنظام' % i)
        out.append({'item_id': item_id, 'part_no': part_no, 'description': desc, 'unit': unit or 'حبة',
                    'qty': qty, 'est_price': est, 'notes': text(ln.get('notes'), 200), 'source': source,
                    'sap_no': text(ln.get('sap_no'), 60).upper() or (it['sap_no'] if it and it.get('sap_no') else ''),
                    'alt_no': text(ln.get('alt_no'), 60).upper(), 'cost_code': text(ln.get('cost_code'), 60)})
    if not out:
        raise AppError('أضف صنفاً واحداً على الأقل')
    return out


def pr_header_payload(conn, data):
    machine_id = int_or_none(data.get('machine_id'))
    if machine_id and not one(conn, 'SELECT id FROM machines WHERE id=?', (machine_id,)):
        raise AppError('الآلية غير موجودة')
    wo_id = None      # أُلغيت أوامر العمل (1.0.2)
    supplier_id = int_or_none(data.get('supplier_id'))
    if supplier_id and not one(conn, 'SELECT id FROM suppliers WHERE id=?', (supplier_id,)):
        raise AppError('المورد غير موجود')
    priority = text(data.get('priority')) or 'normal'
    if priority not in PRIORITIES:
        priority = 'normal'
    m = one(conn, 'SELECT * FROM machines WHERE id=?', (machine_id,)) if machine_id else None
    sup = one(conn, 'SELECT * FROM suppliers WHERE id=?', (supplier_id,)) if supplier_id else None
    hm = data.get('hour_meter')
    return {'site': text(data.get('site'), 100) or (m['site'] if m else ''),
            'serial_no': text(data.get('serial_no'), 80) or (m['serial_no'] if m else ''),
            'hour_meter': num(hm, 'عداد الساعات', allow_none=True, min_value=0) if hm not in (None, '') else (m['hour_meter'] if m else None),
            'dept': text(data.get('dept'), 60), 'confirm_to': text(data.get('confirm_to'), 100),
            'supplier_name': text(data.get('supplier_name'), 150), 'supplier_address': text(data.get('supplier_address'), 200) or (sup['address'] if sup else ''),
            'maint_manager': text(data.get('maint_manager'), 120), 'purpose': text(data.get('purpose'), 300), 'title': text(data.get('title'), 60), 'comment': text(data.get('comment'), 300),
            'date': valid_date(data.get('date') or today(), 'تاريخ الطلب'),
            'requested_by': text(data.get('requested_by'), 100), 'machine_id': machine_id, 'wo_id': wo_id,
            'supplier_id': supplier_id, 'priority': priority,
            'needed_by': valid_date(data.get('needed_by'), 'مطلوب قبل', allow_empty=True),
            'notes': text(data.get('notes'), 1000)}


PR_HEAD = ('site', 'serial_no', 'hour_meter', 'dept', 'confirm_to', 'supplier_name', 'supplier_address', 'maint_manager', 'purpose', 'comment', 'title')
PR_ACTIVE = ('pending', 'approved', 'ordered', 'partial')


def next_pr_no(conn, date):
    """PR + السنة (رقمان) + الشهر + رقم الطلب خلال الشهر، مثل PR260102 — أو حسب صيغة الإعدادات"""
    return doc_no(conn, 'PR', date)


def item_consumption(conn, item_id, year):
    """صافي المصروف من الصنف خلال سنة على كل الآليات والجهات"""
    return scalar(conn, "SELECT COALESCE(SUM(CASE WHEN v.type IN ('OUT','EXT') THEN vl.qty WHEN v.type='RET' THEN -vl.qty ELSE 0 END),0) "
                        "FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id WHERE vl.item_id=? AND v.status='posted' "
                        "AND substr(v.date,1,4)=?", (item_id, str(year))) or 0


def item_reservations(conn, item_id, exclude_pr=None):
    return []  # لا حجز: المواد تدخل الجرد عادياً وتُصرف حسب الطلب لأي آلية
    """كميات محجوزة من الرصيد لطلبات شراء مفتوحة (مواد متوفرة لم تُطلب من المورد)"""
    return all_rows(conn, "SELECT pl.id AS line_id, pl.pr_id, p.no, p.date, p.machine_id, m.code AS machine, pl.qty - pl.issued_qty AS remaining "
                          "FROM pr_lines pl JOIN purchase_requests p ON p.id=pl.pr_id LEFT JOIN machines m ON m.id=p.machine_id "
                          "WHERE pl.item_id=? AND pl.source='stock' AND pl.qty - pl.issued_qty > 1e-9 AND p.status IN ('pending','approved','ordered','partial') "
                          "AND p.id<>? ORDER BY p.date, p.id, pl.id", (item_id, exclude_pr or 0))


def pr_check(conn, item_id, qty=0, exclude_pr=None, date=None):
    """تشييك مادة أثناء كتابة طلب الشراء: الرصيد والمحجوز والمتاح والبدائل والمطلوب في طلبات أخرى والاستهلاك وآخر طلب"""
    it = one(conn, 'SELECT i.*, c.section FROM items i LEFT JOIN categories c ON c.id=i.category_id WHERE i.id=?', (item_id,))
    if not it:
        raise AppError('الصنف غير موجود', 404)
    y = int((date or today())[:4])
    res = item_reservations(conn, item_id, exclude_pr)
    reserved = sum(r['remaining'] for r in res)
    available = max(0.0, (it['qty'] or 0) - reserved)
    group = all_rows(conn, 'SELECT id, part_no, brand, qty, location FROM items WHERE group_key=? AND id<>? AND active=1 AND qty>0 ORDER BY qty DESC',
                     (it['group_key'], item_id)) if it['group_key'] else []
    on_order = scalar(conn, "SELECT COALESCE(SUM(pl.qty - pl.received_qty),0) FROM pr_lines pl JOIN purchase_requests p ON p.id=pl.pr_id "
                            "WHERE pl.item_id=? AND pl.source='order' AND p.status IN ('pending','approved','ordered','partial') AND p.id<>?",
                      (item_id, exclude_pr or 0)) or 0
    open_prs = all_rows(conn, "SELECT DISTINCT p.id, p.no, p.status FROM pr_lines pl JOIN purchase_requests p ON p.id=pl.pr_id "
                              "WHERE pl.item_id=? AND pl.source='order' AND p.status IN ('pending','approved','ordered','partial') AND p.id<>? "
                              "ORDER BY p.id DESC LIMIT 5", (item_id, exclude_pr or 0))
    last = one(conn, "SELECT p.date, p.no FROM pr_lines pl JOIN purchase_requests p ON p.id=pl.pr_id WHERE pl.item_id=? AND pl.source='order' "
                     "AND p.status NOT IN ('rejected','cancelled') AND p.id<>? ORDER BY p.date DESC, p.id DESC LIMIT 1", (item_id, exclude_pr or 0))
    if not last:
        last = one(conn, "SELECT v.date, v.no FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id WHERE vl.item_id=? AND v.type='IN' "
                         "AND v.status='posted' ORDER BY v.date DESC, v.id DESC LIMIT 1", (item_id,))
    qty = float(qty or 0)
    suggest = 'order' if available <= EPS else ('stock' if qty and available >= qty - 1e-9 else 'partial')
    return {'item_id': it['id'], 'part_no': it['part_no'], 'name': it['name'], 'name_en': it['name_en'], 'unit': it['unit'], 'sap_no': it.get('sap_no') or '',
            'alt_no': (it['alt_part_nos'] or '').split(',')[0].strip() if it['alt_part_nos'] else (it['oem_ref'] or ''),
            'stock': it['qty'], 'reserved': reserved, 'available': available, 'reservations': res, 'alternatives': group,
            'on_order': on_order, 'open_prs': open_prs, 'cons_prev': item_consumption(conn, item_id, y - 1), 'cons_cur': item_consumption(conn, item_id, y),
            'year': y, 'last_order': last['date'] if last else '', 'last_order_no': last['no'] if last else '', 'suggest': suggest,
            'location': it['location'], 'last_cost': it['last_cost'], 'avg_cost': it['avg_cost']}


def _insert_pr_lines(conn, pr_id, lines, date=None, machine_code=''):
    y = int((date or today())[:4])
    for ln in lines:
        snap = {'stock_at': None, 'cons_prev': None, 'cons_cur': None, 'last_order': ''}
        if ln['item_id']:
            c = pr_check(conn, ln['item_id'], ln['qty'], pr_id, date)
            snap = {'stock_at': c['stock'], 'cons_prev': c['cons_prev'], 'cons_cur': c['cons_cur'], 'last_order': c['last_order']}
            if ln['source'] == 'stock' and ln['qty'] > c['available'] + 1e-7:
                raise AppError('لا يمكن حجز %s من %s من المستودع: المتاح بعد الحجوزات الأخرى %s فقط' % (fq(ln['qty']), ln['part_no'], fq(c['available'])))
        conn.execute('INSERT INTO pr_lines(pr_id, item_id, part_no, description, unit, qty, est_price, notes, source, sap_no, alt_no, cost_code, '
                     'stock_at, cons_prev, cons_cur, last_order) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                     (pr_id, ln['item_id'], ln['part_no'], ln['description'], ln['unit'], ln['qty'], ln['est_price'], ln['notes'], ln['source'],
                      ln['sap_no'], ln['alt_no'], ln['cost_code'] or machine_code, snap['stock_at'], snap['cons_prev'], snap['cons_cur'], snap['last_order']))


def create_pr(conn, user, data):
    need(user, 'pr_create')
    h = pr_header_payload(conn, data)
    if not h['requested_by']:
        h['requested_by'] = user['full_name']
    lines = pr_lines_payload(conn, data.get('lines'))
    no = next_pr_no(conn, h['date'])
    ts = now_ts()
    cur = conn.execute('INSERT INTO purchase_requests(no, date, requested_by, machine_id, wo_id, supplier_id, priority, '
                       "needed_by, status, notes, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,'pending',?,?,?,?)",
                       (no, h['date'], h['requested_by'], h['machine_id'], h['wo_id'], h['supplier_id'], h['priority'],
                        h['needed_by'], h['notes'], user['id'], ts, ts))
    pr_id = cur.lastrowid
    conn.execute('UPDATE purchase_requests SET %s WHERE id=?' % ','.join('%s=?' % k for k in PR_HEAD), [h[k] for k in PR_HEAD] + [pr_id])
    mc = scalar(conn, 'SELECT code FROM machines WHERE id=?', (h['machine_id'],)) if h['machine_id'] else ''
    _insert_pr_lines(conn, pr_id, lines, h['date'], mc or '')
    history(conn, user, 'pr', pr_id, 'pending', 'إنشاء الطلب')
    audit(conn, user, 'create', 'pr', pr_id, no)
    return {'id': pr_id, 'no': no}


def update_pr(conn, user, pr_id, data):
    need(user, 'pr_create')
    pr = one(conn, 'SELECT * FROM purchase_requests WHERE id=?', (pr_id,))
    if not pr:
        raise AppError('الطلب غير موجود', 404)
    if pr['status'] != 'pending':
        raise AppError('لا يمكن تعديل الطلب بعد اعتماده أو رفضه')
    h = pr_header_payload(conn, data)
    lines = pr_lines_payload(conn, data.get('lines'))
    conn.execute('UPDATE purchase_requests SET date=?, requested_by=?, machine_id=?, wo_id=?, supplier_id=?, priority=?, '
                 'needed_by=?, notes=?, updated_at=? WHERE id=?',
                 (h['date'], h['requested_by'] or pr['requested_by'], h['machine_id'], h['wo_id'], h['supplier_id'],
                  h['priority'], h['needed_by'], h['notes'], now_ts(), pr_id))
    conn.execute('UPDATE purchase_requests SET %s WHERE id=?' % ','.join('%s=?' % k for k in PR_HEAD), [h[k] for k in PR_HEAD] + [pr_id])
    conn.execute('DELETE FROM pr_lines WHERE pr_id=?', (pr_id,))
    mc = scalar(conn, 'SELECT code FROM machines WHERE id=?', (h['machine_id'],)) if h['machine_id'] else ''
    _insert_pr_lines(conn, pr_id, lines, h['date'], mc or '')
    audit(conn, user, 'update', 'pr', pr_id, pr['no'])
    return {'id': pr_id}


PR_FLOW = {'pending': ('approved', 'rejected', 'cancelled'), 'approved': ('ordered', 'received', 'cancelled'),
           'ordered': ('received', 'cancelled'), 'partial': ('received', 'cancelled'),
           'received': (), 'rejected': (), 'cancelled': ()}


def set_pr_status(conn, user, pr_id, status, note=''):
    need(user, 'pr_create', 'pr_approve')
    pr = one(conn, 'SELECT * FROM purchase_requests WHERE id=?', (pr_id,))
    if not pr:
        raise AppError('الطلب غير موجود', 404)
    if status not in PR_STATUS:
        raise AppError('الحالة غير صحيحة')
    if status not in PR_FLOW[pr['status']]:
        raise AppError('لا يمكن تغيير حالة الطلب من "%s" إلى "%s"' % (PR_STATUS[pr['status']], PR_STATUS[status]))
    if status in ('approved', 'rejected'):
        need(user, 'pr_approve')
    if status == 'rejected' and not text(note):
        raise AppError('اكتب سبب الرفض')
    ts = now_ts()
    if status == 'approved':
        conn.execute('UPDATE purchase_requests SET status=?, approved_by=?, approved_at=?, updated_at=? WHERE id=?',
                     (status, user['id'], ts, ts, pr_id))
    else:
        conn.execute('UPDATE purchase_requests SET status=?, updated_at=? WHERE id=?', (status, ts, pr_id))
    history(conn, user, 'pr', pr_id, status, note)
    audit(conn, user, 'status', 'pr', pr_id, '%s ← %s' % (pr['no'], PR_STATUS[status]))
    return {'id': pr_id, 'status': status}


def apply_pr_receipt(conn, user, pr_id, item_qtys, sign):
    for item_id, qty in item_qtys:
        remaining = float(qty)
        for pl in all_rows(conn, "SELECT id, qty, received_qty FROM pr_lines WHERE pr_id=? AND item_id=? AND source='order' ORDER BY id",
                           (pr_id, item_id)):
            if remaining <= EPS:
                break
            if sign > 0:
                take = min(max(pl['qty'] - pl['received_qty'], 0), remaining)
                if take > EPS:
                    conn.execute('UPDATE pr_lines SET received_qty=received_qty+? WHERE id=?', (take, pl['id']))
                    remaining -= take
            else:
                take = min(pl['received_qty'], remaining)
                if take > EPS:
                    conn.execute('UPDATE pr_lines SET received_qty=received_qty-? WHERE id=?', (take, pl['id']))
                    remaining -= take
    refresh_pr_status(conn, user, pr_id)


def refresh_pr_status(conn, user, pr_id):
    pr = one(conn, 'SELECT * FROM purchase_requests WHERE id=?', (pr_id,))
    if not pr or pr['status'] not in ('approved', 'ordered', 'partial', 'received'):
        return
    lines = all_rows(conn, "SELECT qty, received_qty FROM pr_lines WHERE pr_id=? AND source='order'", (pr_id,))
    if not lines:
        return
    if all(l['received_qty'] >= l['qty'] - 1e-7 for l in lines):
        new = 'received'
    elif any(l['received_qty'] > EPS for l in lines):
        new = 'partial'
    else:
        new = 'approved' if pr['status'] == 'approved' else 'ordered'
    if new != pr['status']:
        conn.execute('UPDATE purchase_requests SET status=?, updated_at=? WHERE id=?', (new, now_ts(), pr_id))
        history(conn, user, 'pr', pr_id, new, 'تحديث تلقائي من سندات الإدخال')


def list_prs(conn, q):
    where, params = ['1=1'], []
    st = text(q.get('status'))
    if st == 'open':
        where.append("p.status IN ('pending','approved','ordered','partial')")
    elif st == 'receivable':
        where.append("p.status IN ('approved','ordered','partial')")
    elif st in PR_STATUS:
        where.append('p.status=?')
        params.append(st)
    mid = int_or_none(q.get('machine_id'))
    if mid:
        where.append('p.machine_id=?')
        params.append(mid)
    s = text(q.get('q'), 100)
    if s:
        p = like(s)
        where.append('(norm(p.no) LIKE ? OR norm(p.requested_by) LIKE ? OR norm(p.notes) LIKE ? OR norm(p.title) LIKE ? OR norm(p.purpose) LIKE ? '
                     'OR p.machine_id IN (SELECT id FROM machines WHERE norm(code) LIKE ?) OR EXISTS '
                     '(SELECT 1 FROM pr_lines x WHERE x.pr_id=p.id AND (norm(x.part_no) LIKE ? OR norm(x.description) LIKE ?)))')
        params += [p] * 8
    ym = text(q.get('ym'), 7)
    if re.match(r'^\d{4}(-\d{2})?$', ym or ''):
        where.append('substr(p.date,1,%d)=?' % len(ym))
        params.append(ym)
    return all_rows(conn, 'SELECT p.*, m.code AS machine_code, s.name AS supplier, w.no AS wo_no, u.full_name AS created_by_name, '
                          "(SELECT COUNT(*) FROM pr_lines WHERE pr_id=p.id AND source='stock') AS stock_lines, "
                          '(SELECT COUNT(*) FROM pr_lines WHERE pr_id=p.id) AS lines_count, '
                          '(SELECT COALESCE(SUM(qty*est_price),0) FROM pr_lines WHERE pr_id=p.id) AS est_total '
                          'FROM purchase_requests p LEFT JOIN machines m ON m.id=p.machine_id '
                          'LEFT JOIN suppliers s ON s.id=p.supplier_id LEFT JOIN work_orders w ON w.id=p.wo_id '
                          'LEFT JOIN users u ON u.id=p.created_by WHERE %s ORDER BY p.date DESC, p.id DESC LIMIT ?'
                    % ' AND '.join(where), params + [max(1, min(int_or(q.get('limit'), 300), 2000))])


def get_pr_detail(conn, pr_id):
    p = one(conn, 'SELECT p.*, m.code AS machine_code, m.type AS machine_type, s.name AS supplier, w.no AS wo_no, '
                  'u.full_name AS created_by_name, a.full_name AS approved_by_name FROM purchase_requests p '
                  'LEFT JOIN machines m ON m.id=p.machine_id LEFT JOIN suppliers s ON s.id=p.supplier_id '
                  'LEFT JOIN work_orders w ON w.id=p.wo_id LEFT JOIN users u ON u.id=p.created_by '
                  'LEFT JOIN users a ON a.id=p.approved_by WHERE p.id=?', (pr_id,))
    if not p:
        raise AppError('الطلب غير موجود', 404)
    p['lines'] = all_rows(conn, 'SELECT pl.*, i.qty AS stock_qty, i.location, i.name_en FROM pr_lines pl '
                                'LEFT JOIN items i ON i.id=pl.item_id WHERE pl.pr_id=? ORDER BY pl.id', (pr_id,))
    for l in p['lines']:
        l['remaining_reserved'] = max(0.0, l['qty'] - (l['issued_qty'] or 0)) if l['source'] == 'stock' else 0.0
    if p['machine_id']:
        mm = one(conn, 'SELECT serial_no, hour_meter, site FROM machines WHERE id=?', (p['machine_id'],))
        p['machine_serial'] = mm['serial_no'] if mm else ''
    p['history'] = all_rows(conn, "SELECT h.*, u.full_name AS user_name FROM status_history h LEFT JOIN users u ON u.id=h.user_id "
                                  "WHERE h.entity='pr' AND h.entity_id=? ORDER BY h.id", (pr_id,))
    p['receipts'] = all_rows(conn, 'SELECT v.id, v.no, v.date, v.total, v.status, v.awaiting_invoice, s.name AS supplier, inv.invoice_no '
                                   'FROM vouchers v LEFT JOIN suppliers s ON s.id=v.supplier_id '
                                   'LEFT JOIN invoices inv ON inv.id=v.invoice_id WHERE v.pr_id=? ORDER BY v.id', (pr_id,))
    p['invoices'] = all_rows(conn, 'SELECT i.*, s.name AS supplier FROM invoices i JOIN suppliers s ON s.id=i.supplier_id '
                                   'WHERE i.pr_id=? OR i.id IN (SELECT invoice_id FROM vouchers WHERE pr_id=? AND invoice_id IS NOT NULL)',
                             (pr_id, pr_id))
    p['attachments'] = list_attachments(conn, 'pr', pr_id)
    p['awaiting_invoice'] = sum(1 for r in p['receipts'] if r['status'] == 'posted' and r['awaiting_invoice'])
    p['est_total'] = sum(l['qty'] * l['est_price'] for l in p['lines'])
    return p


def receive_pr(conn, user, pr_id, data):
    need(user, 'receipt_create')
    pr = one(conn, 'SELECT * FROM purchase_requests WHERE id=?', (pr_id,))
    if not pr:
        raise AppError('الطلب غير موجود', 404)
    if pr['status'] not in ('approved', 'ordered', 'partial'):
        raise AppError('الطلب %s حالته "%s" ولا يمكن الاستلام عليه — يجب اعتماده أولاً' % (pr['no'], PR_STATUS[pr['status']]))
    rows = data.get('lines') or []
    in_lines, issue_lines = [], []
    for r in rows:
        pl = one(conn, 'SELECT * FROM pr_lines WHERE id=? AND pr_id=?', (int_or_none(r.get('line_id')), pr_id))
        if not pl:
            raise AppError('سطر غير موجود في الطلب')
        qty = num(r.get('qty') or 0, 'الكمية المستلمة', min_value=0)
        if qty <= EPS:
            continue
        if pl['source'] == 'stock':
            issue_lines.append({'item_id': pl['item_id'], 'qty': qty})
            continue
        if not pl['item_id']:
            raise AppError('المادة "%s" غير معرّفة بالنظام — عرّفها أولاً من زر «تعريف الصنف» في الطلب' % (pl['description'] or pl['part_no']))
        in_lines.append({'item_id': pl['item_id'], 'qty': qty, 'unit_cost': num(r.get('unit_cost') or 0, 'سعر الوحدة', min_value=0)})
        issue_lines.append({'item_id': pl['item_id'], 'qty': qty})
    out = {}
    if in_lines:
        supplier_id = int_or_none(data.get('supplier_id')) or pr['supplier_id']
        if not supplier_id:
            raise AppError('اختر المورد الذي وصلت منه المواد')
        v = create_voucher(conn, user, {'type': 'IN', 'supplier_id': supplier_id, 'pr_id': pr_id, 'date': data.get('date') or today(),
                                        'invoice_no': text(data.get('invoice_no'), 60), 'invoice_date': data.get('invoice_date') or '',
                                        'awaiting_invoice': data.get('awaiting_invoice'),
                                        'notes': 'استلام طلب الشراء %s' % pr['no'], 'lines': in_lines})
        out['in_id'], out['in_no'] = v['id'], v['no']
        out['invoice_id'] = scalar(conn, 'SELECT invoice_id FROM vouchers WHERE id=?', (v['id'],))
    if str(data.get('issue')) in ('1', 'true', 'True'):
        if not pr['machine_id']:
            raise AppError('الطلب غير مرتبط بآلية — لا يمكن الصرف المباشر')
        if issue_lines:
            v2 = create_voucher(conn, user, {'type': 'OUT', 'machine_id': pr['machine_id'], 'employee_id': data.get('employee_id'),
                                             'receiver_name': data.get('receiver_name'), 'hour_meter': data.get('hour_meter'),
                                             'reason': 'طلب الشراء %s' % pr['no'], 'date': data.get('date') or today(),
                                             'notes': text(pr['purpose'], 200), 'lines': issue_lines})
            out['out_id'], out['out_no'] = v2['id'], v2['no']
    if not out:
        raise AppError('ضع ✓ وكمية على مادة واحدة على الأقل')
    audit(conn, user, 'receive', 'pr', pr_id, pr['no'])
    return out


def link_pr_line(conn, user, pr_id, line_id, item_id):
    need(user, 'pr_create', 'receipt_create')
    pl = one(conn, 'SELECT * FROM pr_lines WHERE id=? AND pr_id=?', (line_id, pr_id))
    it = one(conn, 'SELECT * FROM items WHERE id=?', (item_id,))
    if not pl or not it:
        raise AppError('السطر أو الصنف غير موجود', 404)
    conn.execute('UPDATE pr_lines SET item_id=?, part_no=?, unit=? WHERE id=?', (it['id'], it['part_no'], it['unit'], line_id))
    return {'id': line_id}


# ================================================================ الفواتير والدفعات
def link_invoice(conn, user, vid, supplier_id, invoice_no, invoice_date, pr_id=None, fx=None):
    inv = one(conn, 'SELECT * FROM invoices WHERE supplier_id=? AND invoice_no=?', (supplier_id, invoice_no))
    if inv and inv['status'] == 'cancelled':
        raise AppError('الفاتورة %s ملغاة ولا يمكن الربط عليها' % invoice_no)
    if not inv:
        s = get_settings(conn)
        tax_rate = num(s.get('tax_rate') or 0, 'نسبة الضريبة', min_value=0)
        terms = int(num(s.get('payment_terms') or 30, 'مدة السداد', min_value=0))
        cur = conn.execute('INSERT INTO invoices(supplier_id, invoice_no, date, due_date, pr_id, amount, tax_rate, tax, total, '
                           "paid, auto_amount, status, notes, created_by, created_at) VALUES (?,?,?,?,?,0,?,0,0,0,1,'unpaid',?,?,?)",
                           (supplier_id, invoice_no, invoice_date, add_days(invoice_date, terms), pr_id, tax_rate,
                            'أنشئت تلقائياً من سند الإدخال', user['id'], now_ts()))
        inv_id = cur.lastrowid
        if fx and fx['currency'] != BASE_CURRENCY:
            conn.execute('UPDATE invoices SET currency=?, fx_rate=?, fx_date=? WHERE id=?',
                         (fx['currency'], fx['rate'], fx['date'] or invoice_date, inv_id))
        audit(conn, user, 'create', 'invoice', inv_id, invoice_no)
    else:
        inv_id = inv['id']
    conn.execute('UPDATE vouchers SET invoice_id=? WHERE id=?', (inv_id, vid))
    recompute_invoice(conn, inv_id)
    return inv_id


BASE_CURRENCY = 'JOD'
CHARGE_KINDS = {'freight': 'شحن', 'customs': 'رسوم جمركية', 'clearance': 'تخليص', 'import_tax': 'ضريبة مبيعات الاستيراد', 'other': 'أخرى'}


def fx_input(data):
    """عملة الفاتورة وسعر صرفها من بيانات السند. الدينار (الافتراضي) لا يحتاج سعراً"""
    cur = text(data.get('currency'), 10).upper()
    if cur in ('', 'JOD', 'د.أ'):
        return {'currency': BASE_CURRENCY, 'rate': 1.0, 'date': ''}
    if not re.fullmatch(r'[A-Z]{3}', cur):
        raise AppError('رمز العملة يجب أن يكون 3 أحرف إنجليزية مثل INR أو USD')
    rate = num(data.get('fx_rate'), 'سعر الصرف', min_value=0)
    if rate <= EPS:
        raise AppError('سعر الصرف يجب أن يكون أكبر من صفر')
    return {'currency': cur, 'rate': rate, 'date': valid_date(data.get('fx_date'), 'تاريخ سعر الصرف', allow_empty=True)}


def fx_check_invoice(conn, supplier_id, invoice_no, fx):
    """الفاتورة الواحدة بعملة واحدة وسعر صرف واحد: تغيير السعر من صفحة الفاتورة فقط"""
    inv = one(conn, 'SELECT currency, fx_rate FROM invoices WHERE supplier_id=? AND invoice_no=?', (supplier_id, invoice_no))
    if not inv:
        return
    if (inv['currency'] or BASE_CURRENCY) != fx['currency']:
        raise AppError('الفاتورة %s مسجلة بعملة %s — لا يمكن الاستلام عليها بعملة %s' % (invoice_no, inv['currency'], fx['currency']))
    if fx['currency'] != BASE_CURRENCY and abs((inv['fx_rate'] or 0) - fx['rate']) > 1e-9:
        raise AppError('سعر صرف الفاتورة %s مسجل %s — لتغييره استعمل «تصحيح سعر الصرف» في صفحة الفاتورة' % (invoice_no, inv['fx_rate']))


def allocate_landed(conn, inv_id, recost=True):
    """كلفة استلامات الفاتورة بالدينار: السعر الأصلي × سعر الصرف، ثم تكاليف الاستيراد موزعة على الأسطر حسب قيمتها.
    النتيجة في voucher_lines.unit_cost (الذي تقرؤه FIFO)، ثم تُصحَّح تكلفة ما صُرف. تعيد عدد سندات الصرف التي تغيّرت."""
    inv = one(conn, 'SELECT * FROM invoices WHERE id=?', (inv_id,))
    if not inv:
        return 0
    foreign = (inv['currency'] or BASE_CURRENCY) != BASE_CURRENCY
    rate = inv['fx_rate'] or 1.0
    lines = all_rows(conn, "SELECT l.* FROM voucher_lines l JOIN vouchers v ON v.id=l.voucher_id "
                           "WHERE v.invoice_id=? AND v.type='IN' AND v.status='posted' ORDER BY l.id", (inv_id,))
    charges = scalar(conn, "SELECT COALESCE(SUM(amount),0) FROM invoice_charges WHERE invoice_id=? AND (kind<>'import_tax' OR ?=0)",
                     (inv_id, 1 if inv['tax_recoverable'] else 0)) or 0
    if not foreign and charges <= EPS and not any((ln['landed_share'] or 0) > EPS for ln in lines):
        return 0                                   # فاتورة دينار عادية: لا شيء يتغيّر
    base, fx_amount = [], 0.0
    for ln in lines:
        if foreign and ln['fx_price'] is not None:
            b = r6(ln['fx_price'] * rate)
            fx_amount += ln['qty'] * ln['fx_price']
        elif ln['base_cost'] is not None:
            b = ln['base_cost']
        else:
            b = ln['unit_cost']
        base.append(b)
    value = sum(ln['qty'] * b for ln, b in zip(lines, base))
    qty_all = sum(ln['qty'] for ln in lines)
    shares, given = [], 0.0
    for k, (ln, b) in enumerate(zip(lines, base)):
        if k == len(lines) - 1:
            s_ = r6(charges - given)                # فرق التقريب على آخر سطر فيطابق المجموع
        elif value > EPS:
            s_ = r6(charges * ln['qty'] * b / value)
        else:
            s_ = r6(charges * ln['qty'] / qty_all) if qty_all > EPS else 0.0
        given += s_
        shares.append(s_)
    items, vids = set(), set()
    for ln, b, s_ in zip(lines, base, shares):
        uc = r6(b + s_ / ln['qty']) if ln['qty'] > EPS else r6(b)
        tot = r6(ln['qty'] * b + s_)
        if abs((ln['unit_cost'] or 0) - uc) > 1e-9 or abs((ln['total'] or 0) - tot) > 1e-9 or abs((ln['landed_share'] or 0) - s_) > 1e-9 \
                or ln['base_cost'] is None:
            conn.execute('UPDATE voucher_lines SET base_cost=?, landed_share=?, unit_cost=?, total=? WHERE id=?', (b, s_, uc, tot, ln['id']))
            conn.execute('UPDATE items SET last_cost=? WHERE id=?', (uc, ln['item_id']))
            if abs((ln['unit_cost'] or 0) - uc) > 1e-9:
                items.add(ln['item_id'])
            vids.add(ln['voucher_id'])
    for vid in vids:
        conn.execute('UPDATE vouchers SET total=(SELECT COALESCE(SUM(total),0) FROM voucher_lines WHERE voucher_id=?) WHERE id=?', (vid, vid))
    conn.execute('UPDATE invoices SET fx_amount=? WHERE id=?', (r6(fx_amount) if foreign else 0, inv_id))
    recompute_invoice(conn, inv_id)
    fixed = 0
    if recost:
        for item_id in sorted(items):
            fixed += recost_item(conn, item_id)
    return fixed


def _inv_for_edit(conn, user, inv_id):
    need(user, 'invoices_manage')
    inv = one(conn, 'SELECT * FROM invoices WHERE id=?', (inv_id,))
    if not inv:
        raise AppError('الفاتورة غير موجودة', 404)
    if inv['status'] == 'cancelled':
        raise AppError('الفاتورة ملغاة')
    return inv


def set_invoice_fx(conn, user, inv_id, data):
    """تصحيح سعر الصرف (مثلاً بعد التحويل البنكي الفعلي) وخيار استرداد ضريبة الاستيراد، ثم إعادة احتساب الكلفة"""
    inv = _inv_for_edit(conn, user, inv_id)
    rate, fx_date = inv['fx_rate'], inv['fx_date']
    if (inv['currency'] or BASE_CURRENCY) != BASE_CURRENCY:
        rate = num(data.get('fx_rate'), 'سعر الصرف', min_value=0)
        if rate <= EPS:
            raise AppError('سعر الصرف يجب أن يكون أكبر من صفر')
        fx_date = valid_date(data.get('fx_date'), 'تاريخ سعر الصرف', allow_empty=True) or fx_date
    rec = 0 if str(data.get('tax_recoverable')) in ('0', 'false', 'False') else 1
    conn.execute('UPDATE invoices SET fx_rate=?, fx_date=?, tax_recoverable=? WHERE id=?', (rate, fx_date, rec, inv_id))
    fixed = allocate_landed(conn, inv_id)
    audit(conn, user, 'update', 'invoice', inv_id, '%s — سعر الصرف %s (%s) — ضريبة الاستيراد %s — صُحّحت تكلفة %d سند إخراج'
          % (inv['invoice_no'], rate, inv['currency'], 'تُسترد' if rec else 'لا تُسترد', fixed))
    return {'id': inv_id, 'recosted_vouchers': fixed}


def add_invoice_charge(conn, user, inv_id, data):
    inv = _inv_for_edit(conn, user, inv_id)
    kind = text(data.get('kind'))
    if kind not in CHARGE_KINDS:
        raise AppError('اختر نوع التكلفة')
    amount = num(data.get('amount'), 'مبلغ التكلفة', min_value=0)
    if amount <= EPS:
        raise AppError('مبلغ التكلفة يجب أن يكون أكبر من صفر')
    cur = conn.execute('INSERT INTO invoice_charges(invoice_id, kind, amount, ref, date, notes, created_by, created_at) VALUES (?,?,?,?,?,?,?,?)',
                       (inv_id, kind, r6(amount), text(data.get('ref'), 60), valid_date(data.get('date') or today(), 'تاريخ التكلفة'),
                        text(data.get('notes'), 300), user['id'], now_ts()))
    fixed = allocate_landed(conn, inv_id)
    audit(conn, user, 'charge', 'invoice', inv_id, '%s — %s %.3f — صُحّحت تكلفة %d سند إخراج' % (inv['invoice_no'], CHARGE_KINDS[kind], amount, fixed))
    return {'id': cur.lastrowid, 'recosted_vouchers': fixed}


def delete_invoice_charge(conn, user, charge_id):
    c = one(conn, 'SELECT * FROM invoice_charges WHERE id=?', (charge_id,))
    if not c:
        raise AppError('التكلفة غير موجودة', 404)
    inv = _inv_for_edit(conn, user, c['invoice_id'])
    conn.execute('DELETE FROM invoice_charges WHERE id=?', (charge_id,))
    fixed = allocate_landed(conn, c['invoice_id'])
    audit(conn, user, 'delete-charge', 'invoice', c['invoice_id'], '%s — %s %.3f' % (inv['invoice_no'], CHARGE_KINDS.get(c['kind'], c['kind']), c['amount']))
    return {'id': c['invoice_id'], 'recosted_vouchers': fixed}


def recost_item(conn, item_id):
    """بعد تسعير استلام كان بانتظار الفاتورة: إعادة قراءة حركة الصنف بطريقة FIFO،
    فيأخذ كل ما صُرف من تلك الدفعة سعرها الإفرادي من الفاتورة. تعيد عدد سندات الصرف التي تغيّرت تكلفتها."""
    return fifo_replay(conn, item_id)['cost'].get('_touched', 0)


def attach_receipt_invoice(conn, user, vid, data):
    """إدخال فاتورة استلام وصلت متأخرة: أسعار الأسطر + ربط الفاتورة + تصحيح تكلفة ما صُرف منها"""
    need(user, 'receipt_create', 'invoices_manage')
    v = one(conn, "SELECT * FROM vouchers WHERE id=? AND type='IN'", (vid,))
    if not v or v['status'] != 'posted':
        raise AppError('سند الإدخال غير موجود أو ملغى', 404)
    if not v['awaiting_invoice']:
        raise AppError('هذا السند مربوط بفاتورة مسبقاً')
    sid = int_or_none(data.get('supplier_id')) or v['supplier_id']
    if not sid or not one(conn, 'SELECT id FROM suppliers WHERE id=?', (sid,)):
        raise AppError('حدد المورد')
    inv_no = req_text(data.get('invoice_no'), 'رقم الفاتورة', 60)
    inv_date = valid_date(data.get('invoice_date') or today(), 'تاريخ الفاتورة')
    fx = fx_input(data)
    fx_check_invoice(conn, sid, inv_no, fx)
    foreign = fx['currency'] != BASE_CURRENCY
    prices = {int_or_none(x.get('line_id')): x.get('unit_cost') for x in (data.get('lines') or []) if isinstance(x, dict)}
    lines = all_rows(conn, 'SELECT l.*, i.part_no FROM voucher_lines l JOIN items i ON i.id=l.item_id WHERE l.voucher_id=?', (vid,))
    total = 0.0
    for ln in lines:
        c = num(prices.get(ln['id']), 'سعر الوحدة للصنف %s' % ln['part_no'], min_value=0)
        fxp = c if foreign else None
        if foreign:
            c = r6(c * fx['rate'])
        conn.execute('UPDATE voucher_lines SET unit_cost=?, total=?, fx_price=?, base_cost=?, landed_share=0 WHERE id=?',
                     (r6(c), r6(ln['qty'] * c), fxp, r6(c) if foreign else None, ln['id']))
        conn.execute('UPDATE items SET last_cost=? WHERE id=?', (r6(c), ln['item_id']))
        total += ln['qty'] * c
    conn.execute('UPDATE vouchers SET total=?, supplier_id=?, awaiting_invoice=0 WHERE id=?', (r6(total), sid, vid))
    inv_id = link_invoice(conn, user, vid, sid, inv_no, inv_date, v['pr_id'], fx)
    fixed = allocate_landed(conn, inv_id)
    total = scalar(conn, 'SELECT total FROM vouchers WHERE id=?', (vid,)) or 0
    for item_id in {ln['item_id'] for ln in lines}:
        fixed += recost_item(conn, item_id)
    audit(conn, user, 'update', 'voucher', vid, 'إدخال فاتورة متأخرة %s — القيمة %.3f — صُحّحت تكلفة %d سند إخراج' % (inv_no, total, fixed))
    return {'id': vid, 'invoice_id': inv_id, 'total': r6(total), 'recosted_vouchers': fixed}


def pending_invoices(conn):
    """كل ما استُلم ولم تصل فاتورته: سندات إدخال، وقطع عادت من الإصلاح"""
    t = today()
    rec = all_rows(conn, "SELECT v.id, v.no, v.date, s.name AS supplier, p.no AS pr_no, v.pr_id, "
                         "(SELECT COUNT(*) FROM voucher_lines WHERE voucher_id=v.id) AS lines, "
                         "(SELECT GROUP_CONCAT(i.part_no, '، ') FROM voucher_lines l JOIN items i ON i.id=l.item_id WHERE l.voucher_id=v.id) AS parts "
                         "FROM vouchers v LEFT JOIN suppliers s ON s.id=v.supplier_id LEFT JOIN purchase_requests p ON p.id=v.pr_id "
                         "WHERE v.type='IN' AND v.status='posted' AND v.awaiting_invoice=1 ORDER BY v.date, v.id")
    rep = all_rows(conn, "SELECT e.id, e.ref_no, e.return_date AS date, e.vendor_name AS supplier, u.no AS unit_no, u.part_no, u.description, "
                         "u.serial_no, u.status AS unit_status, (SELECT w.id FROM work_completions w WHERE w.repair_event_id=e.id AND w.status='active') AS wc_id, "
                         "(SELECT w.no FROM work_completions w WHERE w.repair_event_id=e.id AND w.status='active') AS wc_no "
                         "FROM unit_events e JOIN units u ON u.id=e.unit_id WHERE e.type='repair_send' AND e.status='returned' "
                         "AND e.awaiting_invoice=1 ORDER BY e.return_date, e.id")
    wcs = all_rows(conn, "SELECT w.id, w.no, w.date, w.title, w.kind, m.code AS machine_code, COALESCE(s.name, w.vendor_name) AS supplier "
                         "FROM work_completions w LEFT JOIN machines m ON m.id=w.machine_id LEFT JOIN suppliers s ON s.id=w.supplier_id "
                         "WHERE w.status='active' AND w.repair_event_id IS NULL AND w.invoice_no='' AND w.invoice_id IS NULL ORDER BY w.date, w.id")
    for r in rec + rep + wcs:
        r['days'] = (datetime.date.fromisoformat(t) - datetime.date.fromisoformat(r['date'])).days if r['date'] else None
    return {'receipts': rec, 'repairs': rep, 'wcs': wcs}


def recompute_invoice(conn, inv_id):
    inv = one(conn, 'SELECT * FROM invoices WHERE id=?', (inv_id,))
    if not inv:
        return
    amount, tax, total = inv['amount'], inv['tax'], inv['total']
    if inv['auto_amount']:
        amount = scalar(conn, "SELECT COALESCE(SUM(total),0) FROM vouchers WHERE invoice_id=? AND status='posted'", (inv_id,)) or 0
        # قيمة المورد فقط: حصص تكاليف الاستيراد (شحن/جمارك/تخليص) في كلفة المخزون وليست ديناً للمورد
        amount -= scalar(conn, "SELECT COALESCE(SUM(l.landed_share),0) FROM voucher_lines l JOIN vouchers v ON v.id=l.voucher_id "
                               "WHERE v.invoice_id=? AND v.status='posted'", (inv_id,)) or 0
        tax = r6(amount * (inv['tax_rate'] or 0) / 100.0)
        total = r6(amount + tax)
    paid = scalar(conn, 'SELECT COALESCE(SUM(amount),0) FROM payments WHERE invoice_id=?', (inv_id,)) or 0
    status = inv['status']
    if status != 'cancelled':
        if total > EPS and paid >= total - 0.0005:
            status = 'paid'
        elif paid > EPS:
            status = 'partial'
        else:
            status = 'unpaid'
    conn.execute('UPDATE invoices SET amount=?, tax=?, total=?, paid=?, status=? WHERE id=?',
                 (r6(amount), r6(tax), r6(total), r6(paid), status, inv_id))


def invoice_payload(conn, data):
    supplier_id = int_or_none(data.get('supplier_id'))
    if not supplier_id or not one(conn, 'SELECT id FROM suppliers WHERE id=?', (supplier_id,)):
        raise AppError('اختر المورد')
    date = valid_date(data.get('date') or today(), 'تاريخ الفاتورة')
    s = get_settings(conn)
    terms = int(num(s.get('payment_terms') or 30, 'مدة السداد', min_value=0))
    pr_id = int_or_none(data.get('pr_id'))
    if pr_id and not one(conn, 'SELECT id FROM purchase_requests WHERE id=?', (pr_id,)):
        raise AppError('طلب الشراء غير موجود')
    amount = num(data.get('amount') or 0, 'قيمة الفاتورة قبل الضريبة', min_value=0)
    rate = num(data.get('tax_rate') if data.get('tax_rate') not in (None, '') else (s.get('tax_rate') or 0),
               'نسبة الضريبة', min_value=0)
    return {'supplier_id': supplier_id, 'invoice_no': req_text(data.get('invoice_no'), 'رقم الفاتورة', 60),
            'date': date, 'due_date': valid_date(data.get('due_date'), 'تاريخ الاستحقاق', allow_empty=True) or add_days(date, terms),
            'pr_id': pr_id, 'amount': amount, 'tax_rate': rate, 'tax': r6(amount * rate / 100.0),
            'total': r6(amount + amount * rate / 100.0), 'notes': text(data.get('notes'), 1000)}


def create_invoice(conn, user, data, internal=False):
    if not internal:
        need(user, 'invoices_manage')
    p = invoice_payload(conn, data)
    if one(conn, 'SELECT id FROM invoices WHERE supplier_id=? AND invoice_no=?', (p['supplier_id'], p['invoice_no'])):
        raise AppError('الفاتورة رقم %s لهذا المورد مسجلة مسبقاً' % p['invoice_no'])
    cols = list(p.keys())
    cur = conn.execute('INSERT INTO invoices(%s, paid, auto_amount, status, created_by, created_at) VALUES (%s, 0, 0, %s, ?, ?)'
                       % (','.join(cols), ','.join('?' * len(cols)), "'unpaid'"), [p[c] for c in cols] + [user['id'], now_ts()])
    fx = fx_input(data)
    if fx['currency'] != BASE_CURRENCY:
        conn.execute('UPDATE invoices SET currency=?, fx_rate=?, fx_date=? WHERE id=?', (fx['currency'], fx['rate'], fx['date'] or p['date'], cur.lastrowid))
    recompute_invoice(conn, cur.lastrowid)
    audit(conn, user, 'create', 'invoice', cur.lastrowid, p['invoice_no'])
    return {'id': cur.lastrowid}


def update_invoice(conn, user, inv_id, data):
    need(user, 'invoices_manage')
    inv = one(conn, 'SELECT * FROM invoices WHERE id=?', (inv_id,))
    if not inv:
        raise AppError('الفاتورة غير موجودة', 404)
    if inv['status'] == 'cancelled':
        raise AppError('الفاتورة ملغاة')
    p = invoice_payload(conn, data)
    if one(conn, 'SELECT id FROM invoices WHERE supplier_id=? AND invoice_no=? AND id<>?', (p['supplier_id'], p['invoice_no'], inv_id)):
        raise AppError('رقم الفاتورة مكرر لنفس المورد')
    if p['total'] < (inv['paid'] or 0) - 0.0005:
        raise AppError('قيمة الفاتورة أقل من المبالغ المدفوعة عليها')
    conn.execute('UPDATE invoices SET %s, auto_amount=0 WHERE id=?' % ','.join('%s=?' % k for k in p), list(p.values()) + [inv_id])
    recompute_invoice(conn, inv_id)
    audit(conn, user, 'update', 'invoice', inv_id, p['invoice_no'])
    return {'id': inv_id}


def add_payment(conn, user, inv_id, data):
    need(user, 'payments')
    inv = one(conn, 'SELECT * FROM invoices WHERE id=?', (inv_id,))
    if not inv:
        raise AppError('الفاتورة غير موجودة', 404)
    if inv['status'] == 'cancelled':
        raise AppError('الفاتورة ملغاة')
    amount = num(data.get('amount'), 'مبلغ الدفعة')
    if amount <= EPS:
        raise AppError('مبلغ الدفعة يجب أن يكون أكبر من صفر')
    remaining = (inv['total'] or 0) - (inv['paid'] or 0)
    if amount > remaining + 0.0005:
        raise AppError('مبلغ الدفعة أكبر من المتبقي على الفاتورة (%.3f)' % remaining)
    cur = conn.execute('INSERT INTO payments(invoice_id, date, amount, method, ref, notes, created_by, created_at) '
                       'VALUES (?,?,?,?,?,?,?,?)', (inv_id, valid_date(data.get('date') or today(), 'تاريخ الدفعة'), amount,
                                                    text(data.get('method'), 30), text(data.get('ref'), 60),
                                                    text(data.get('notes'), 300), user['id'], now_ts()))
    recompute_invoice(conn, inv_id)
    audit(conn, user, 'payment', 'invoice', inv_id, '%s — %.3f' % (inv['invoice_no'], amount))
    return {'id': cur.lastrowid}


def delete_payment(conn, user, pay_id):
    need(user, 'payments')
    p = one(conn, 'SELECT * FROM payments WHERE id=?', (pay_id,))
    if not p:
        raise AppError('الدفعة غير موجودة', 404)
    conn.execute('DELETE FROM payments WHERE id=?', (pay_id,))
    recompute_invoice(conn, p['invoice_id'])
    audit(conn, user, 'delete-payment', 'invoice', p['invoice_id'], '%.3f' % p['amount'])


def cancel_invoice(conn, user, inv_id, reason):
    need(user, 'invoices_manage')
    inv = one(conn, 'SELECT * FROM invoices WHERE id=?', (inv_id,))
    if not inv:
        raise AppError('الفاتورة غير موجودة', 404)
    if (inv['paid'] or 0) > EPS:
        raise AppError('لا يمكن إلغاء فاتورة عليها دفعات. احذف الدفعات أولاً.')
    reason = req_text(reason, 'سبب الإلغاء', 300)
    conn.execute("UPDATE invoices SET status='cancelled', notes=? WHERE id=?",
                 ((inv['notes'] + '\n' if inv['notes'] else '') + 'ملغاة: ' + reason, inv_id))
    audit(conn, user, 'cancel', 'invoice', inv_id, '%s — %s' % (inv['invoice_no'], reason))


def list_invoices(conn, q):
    where, params = ['1=1'], []
    st = text(q.get('status'))
    t = today()
    if st == 'open':
        where.append("i.status IN ('unpaid','partial')")
    elif st == 'overdue':
        where.append("i.status IN ('unpaid','partial') AND i.due_date<>'' AND i.due_date < ?")
        params.append(t)
    elif st in INV_STATUS:
        where.append('i.status=?')
        params.append(st)
    sid = int_or_none(q.get('supplier_id'))
    if sid:
        where.append('i.supplier_id=?')
        params.append(sid)
    f = valid_date(q.get('from'), 'من تاريخ', allow_empty=True)
    to = valid_date(q.get('to'), 'إلى تاريخ', allow_empty=True)
    if f:
        where.append('i.date>=?')
        params.append(f)
    if to:
        where.append('i.date<=?')
        params.append(to)
    s = text(q.get('q'), 100)
    if s:
        where.append('(norm(i.invoice_no) LIKE ? OR norm(s.name) LIKE ?)')
        params += [like(s)] * 2
    rows = all_rows(conn, 'SELECT i.*, s.name AS supplier, p.no AS pr_no, i.total - i.paid AS remaining, '
                          '(SELECT COALESCE(SUM(total),0) FROM vouchers WHERE invoice_id=i.id AND status=\'posted\') AS received_value '
                          'FROM invoices i JOIN suppliers s ON s.id=i.supplier_id LEFT JOIN purchase_requests p ON p.id=i.pr_id '
                          'WHERE %s ORDER BY i.date DESC, i.id DESC LIMIT ?' % ' AND '.join(where),
                    params + [max(1, min(int_or(q.get('limit'), 500), 5000))])
    for r in rows:
        r['overdue'] = r['status'] in ('unpaid', 'partial') and bool(r['due_date']) and r['due_date'] < t
        r['days_overdue'] = (datetime.date.fromisoformat(t) - datetime.date.fromisoformat(r['due_date'])).days if r['overdue'] else 0
    return rows


def get_invoice_detail(conn, inv_id):
    inv = one(conn, 'SELECT i.*, s.name AS supplier, s.phone AS supplier_phone, p.no AS pr_no, u.full_name AS created_by_name '
                    'FROM invoices i JOIN suppliers s ON s.id=i.supplier_id LEFT JOIN purchase_requests p ON p.id=i.pr_id '
                    'LEFT JOIN users u ON u.id=i.created_by WHERE i.id=?', (inv_id,))
    if not inv:
        raise AppError('الفاتورة غير موجودة', 404)
    inv['receipts'] = all_rows(conn, 'SELECT v.id, v.no, v.date, v.total, v.status, p.no AS pr_no FROM vouchers v '
                                     'LEFT JOIN purchase_requests p ON p.id=v.pr_id WHERE v.invoice_id=? ORDER BY v.id', (inv_id,))
    inv['payments'] = all_rows(conn, 'SELECT p.*, u.full_name AS user_name FROM payments p LEFT JOIN users u ON u.id=p.created_by '
                                     'WHERE p.invoice_id=? ORDER BY p.date, p.id', (inv_id,))
    inv['received_value'] = sum(r['total'] for r in inv['receipts'] if r['status'] == 'posted')
    inv['remaining'] = (inv['total'] or 0) - (inv['paid'] or 0)
    inv['attachments'] = list_attachments(conn, 'invoice', inv_id)
    inv['charges'] = all_rows(conn, 'SELECT c.*, u.full_name AS user_name FROM invoice_charges c LEFT JOIN users u ON u.id=c.created_by '
                                    'WHERE c.invoice_id=? ORDER BY c.date, c.id', (inv_id,))
    for c in inv['charges']:
        c['kind_label'] = CHARGE_KINDS.get(c['kind'], c['kind'])
    inv['landed_applied'] = r6(scalar(conn, "SELECT COALESCE(SUM(l.landed_share),0) FROM voucher_lines l JOIN vouchers v ON v.id=l.voucher_id "
                                            "WHERE v.invoice_id=? AND v.status='posted'", (inv_id,)) or 0)
    inv['fx_lines'] = all_rows(conn, "SELECT l.id, v.no AS voucher_no, i.part_no, i.name, i.name_en, i.unit, l.qty, l.fx_price, "
                                     "COALESCE(l.base_cost, l.unit_cost - l.landed_share / l.qty) AS base_cost, l.landed_share, l.unit_cost, l.total "
                                     "FROM voucher_lines l JOIN vouchers v ON v.id=l.voucher_id JOIN items i ON i.id=l.item_id "
                                     "WHERE v.invoice_id=? AND v.type='IN' AND v.status='posted' ORDER BY l.id", (inv_id,)) \
        if (inv['currency'] or BASE_CURRENCY) != BASE_CURRENCY or inv['charges'] else []
    inv.update(invoice_trace(conn, inv_id))
    t = today()
    inv['overdue'] = inv['status'] in ('unpaid', 'partial') and bool(inv['due_date']) and inv['due_date'] < t
    return inv


def invoice_trace(conn, inv_id):
    """أين ذهبت مواد الفاتورة؟ تتبّع تقديري بطريقة «الوارد أولاً يُصرف أولاً» (FIFO):
    ما كان في المستودع قبل الاستلام يُصرف أولاً، ثم كمية هذه الفاتورة. السندات الملغاة لا تُحسب."""
    lots = all_rows(conn, "SELECT sl.id AS lid, sl.item_id, sl.qty_in AS q, sl.balance, v.no AS voucher_no, i.part_no, i.name, i.name_en, i.unit "
                          "FROM stock_ledger sl JOIN vouchers v ON v.id=sl.voucher_id JOIN items i ON i.id=sl.item_id "
                          "WHERE v.invoice_id=? AND v.type='IN' AND v.status='posted' AND sl.qty_in>0 ORDER BY sl.id", (inv_id,))
    issues, out_lots = {}, []
    for lot in lots:
        lo = max(0.0, (lot['balance'] or 0) - lot['q'])
        hi = lo + lot['q']
        cum = used = 0.0
        rows = all_rows(conn, "SELECT sl.qty_in, sl.qty_out, v.id AS vid, v.no, v.type, v.date, v.time, v.receiver_name, v.party_name, "
                              "m.id AS machine_id, m.code AS machine FROM stock_ledger sl JOIN vouchers v ON v.id=sl.voucher_id "
                              "LEFT JOIN machines m ON m.id=v.machine_id WHERE sl.item_id=? AND sl.id>? AND v.status='posted' "
                              "ORDER BY sl.id LIMIT 50000", (lot['item_id'], lot['lid']))
        for r in rows:
            if r['type'] in ('IN', 'OPEN'):
                continue                                   # later deliveries do not consume this one
            if (r['qty_out'] or 0) > EPS:
                c0, c1 = cum, cum + r['qty_out']
                ov = min(c1, hi) - max(c0, lo)
                if ov > EPS:
                    used += ov
                    x = issues.setdefault(r['vid'], {'voucher_id': r['vid'], 'no': r['no'], 'type': r['type'], 'date': r['date'], 'time': r['time'],
                                                     'machine': r['machine'], 'machine_id': r['machine_id'], 'receiver_name': r['receiver_name'],
                                                     'party_name': r['party_name'], 'items': [], 'qty': 0.0})
                    x['items'].append({'item_id': lot['item_id'], 'part_no': lot['part_no'], 'name': lot['name'], 'name_en': lot['name_en'],
                                       'unit': lot['unit'], 'qty': ov})
                    x['qty'] += ov
                cum = c1
                if cum >= hi - EPS:
                    break
            elif (r['qty_in'] or 0) > EPS:                 # returns / positive adjustments put stock back
                cum = max(0.0, cum - r['qty_in'])
        out_lots.append({'item_id': lot['item_id'], 'part_no': lot['part_no'], 'name': lot['name'], 'name_en': lot['name_en'], 'unit': lot['unit'],
                         'voucher_no': lot['voucher_no'], 'received': lot['q'], 'issued': used, 'remaining': max(0.0, lot['q'] - used)})
    for x in issues.values():
        x['items_text'] = '، '.join('%s × %s' % (i['part_no'], fq(i['qty'])) for i in x['items'])
    return {'issues': sorted(issues.values(), key=lambda x: (x['date'] or '', x['time'] or '', x['voucher_id'])), 'lots': out_lots}


# ================================================================ أوامر العمل والإنجازات
def create_stocktake(conn, user, data):
    need(user, 'stocktake')
    cid = int_or_none(data.get('category_id'))
    loc = text(data.get('location'), 60)
    include_zero = str(data.get('include_zero', '1')) not in ('0', 'false', 'False')
    sql, params, scope = 'SELECT i.id, i.qty, i.avg_cost FROM items i WHERE i.active=1', [], []
    if cid:
        cat = one(conn, 'SELECT name FROM categories WHERE id=?', (cid,))
        if not cat:
            raise AppError('الفئة غير موجودة')
        sql += ' AND i.category_id=?'
        params.append(cid)
        scope.append('الفئة: ' + cat['name'])
    if loc:
        sql += ' AND norm(i.location) LIKE ?'
        params.append(norm(loc) + '%')
        scope.append('الموقع يبدأ بـ: ' + loc)
    if not include_zero:
        sql += ' AND i.qty <> 0'
        scope.append('الأصناف ذات الرصيد فقط')
    items = all_rows(conn, sql + ' ORDER BY i.location, i.part_no', params)
    if not items:
        raise AppError('لا توجد أصناف ضمن نطاق الجرد المحدد')
    busy = set(r[0] for r in conn.execute("SELECT sl.item_id FROM stocktake_lines sl JOIN stocktakes s ON s.id=sl.stocktake_id "
                                          "WHERE s.status='open'").fetchall())
    clash = [i for i in items if i['id'] in busy]
    if clash:
        raise AppError('يوجد %d صنف ضمن جرد آخر مفتوح. اعتمد أو ألغِ الجرد المفتوح أولاً.' % len(clash))
    date = valid_date(data.get('date') or today(), 'تاريخ الجرد')
    no = next_no(conn, 'ST', int(date[:4]))
    cur = conn.execute("INSERT INTO stocktakes(no, date, scope, status, notes, created_by, created_at) VALUES (?,?,?,'open',?,?,?)",
                       (no, date, ' — '.join(scope) or 'كل الأصناف', text(data.get('notes'), 500), user['id'], now_ts()))
    st_id = cur.lastrowid
    conn.executemany('INSERT INTO stocktake_lines(stocktake_id, item_id, system_qty, unit_cost) VALUES (?,?,?,?)',
                     [(st_id, i['id'], i['qty'], i['avg_cost']) for i in items])
    audit(conn, user, 'create', 'stocktake', st_id, '%s (%d صنف)' % (no, len(items)))
    return {'id': st_id, 'no': no, 'lines': len(items)}


def save_counts(conn, user, st_id, counts):
    need(user, 'stocktake')
    st = one(conn, 'SELECT * FROM stocktakes WHERE id=?', (st_id,))
    if not st:
        raise AppError('الجرد غير موجود', 404)
    if st['status'] != 'open':
        raise AppError('الجرد مغلق')
    n = 0
    for c in counts or []:
        lid = int_or_none(c.get('line_id'))
        if not lid:
            continue
        cq = num(c.get('counted_qty'), 'الكمية الفعلية', allow_none=True, min_value=0)
        conn.execute('UPDATE stocktake_lines SET counted_qty=?, note=? WHERE id=? AND stocktake_id=?',
                     (cq, text(c.get('note'), 200), lid, st_id))
        n += 1
    return {'saved': n}


def approve_stocktake(conn, user, st_id):
    need(user, 'stocktake_approve')
    st = one(conn, 'SELECT * FROM stocktakes WHERE id=?', (st_id,))
    if not st:
        raise AppError('الجرد غير موجود', 404)
    if st['status'] != 'open':
        raise AppError('الجرد معتمد أو ملغى مسبقاً')
    # الفروقات تُحسب على رصيد النظام لحظة الاعتماد (قد تحدث حركات أثناء العد)
    lines = all_rows(conn, 'SELECT sl.*, i.qty AS current_qty, i.avg_cost AS current_cost FROM stocktake_lines sl '
                           'JOIN items i ON i.id=sl.item_id WHERE sl.stocktake_id=? AND sl.counted_qty IS NOT NULL', (st_id,))
    for l in lines:
        if abs(l['current_qty'] - l['system_qty']) > 1e-9 or abs((l['current_cost'] or 0) - (l['unit_cost'] or 0)) > 1e-9:
            conn.execute('UPDATE stocktake_lines SET system_qty=?, unit_cost=? WHERE id=?', (l['current_qty'], l['current_cost'] or 0, l['id']))
            l['system_qty'] = l['current_qty']
    adj = [{'item_id': l['item_id'], 'qty': r6(l['counted_qty'] - l['system_qty']), 'notes': l['note']}
           for l in lines if abs(l['counted_qty'] - l['system_qty']) > 1e-7]
    vid = None
    value = 0.0
    if adj:
        v = create_voucher(conn, user, {'type': 'ADJ', 'reason': 'جرد', 'notes': 'تسوية فروقات الجرد %s' % st['no'],
                                        'lines': adj}, internal=True)
        vid = v['id']
        value = v['total']
        conn.execute('UPDATE vouchers SET stocktake_id=? WHERE id=?', (st_id, vid))
    conn.execute("UPDATE stocktakes SET status='approved', adj_voucher_id=?, approved_by=?, approved_at=? WHERE id=?",
                 (vid, user['id'], now_ts(), st_id))
    audit(conn, user, 'approve', 'stocktake', st_id, '%s — %d فرق' % (st['no'], len(adj)))
    return {'id': st_id, 'adjusted': len(adj), 'value': value, 'voucher_id': vid}


def cancel_stocktake(conn, user, st_id):
    need(user, 'stocktake', 'stocktake_approve')
    st = one(conn, 'SELECT * FROM stocktakes WHERE id=?', (st_id,))
    if not st or st['status'] != 'open':
        raise AppError('لا يمكن إلغاء هذا الجرد')
    conn.execute("UPDATE stocktakes SET status='cancelled' WHERE id=?", (st_id,))
    audit(conn, user, 'cancel', 'stocktake', st_id, st['no'])


def list_stocktakes(conn):
    return all_rows(conn, 'SELECT s.*, u.full_name AS created_by_name, a.full_name AS approved_by_name, v.no AS adj_no, '
                          '(SELECT COUNT(*) FROM stocktake_lines WHERE stocktake_id=s.id) AS lines_count, '
                          '(SELECT COUNT(*) FROM stocktake_lines WHERE stocktake_id=s.id AND counted_qty IS NOT NULL) AS counted, '
                          '(SELECT COALESCE(SUM((counted_qty-system_qty)*unit_cost),0) FROM stocktake_lines '
                          ' WHERE stocktake_id=s.id AND counted_qty IS NOT NULL) AS diff_value '
                          'FROM stocktakes s LEFT JOIN users u ON u.id=s.created_by LEFT JOIN users a ON a.id=s.approved_by '
                          'LEFT JOIN vouchers v ON v.id=s.adj_voucher_id ORDER BY s.id DESC LIMIT 200')


def get_stocktake_detail(conn, st_id):
    st = one(conn, 'SELECT s.*, u.full_name AS created_by_name, a.full_name AS approved_by_name, v.no AS adj_no '
                   'FROM stocktakes s LEFT JOIN users u ON u.id=s.created_by LEFT JOIN users a ON a.id=s.approved_by '
                   'LEFT JOIN vouchers v ON v.id=s.adj_voucher_id WHERE s.id=?', (st_id,))
    if not st:
        raise AppError('الجرد غير موجود', 404)
    st['lines'] = all_rows(conn, 'SELECT sl.*, i.part_no, i.name, i.unit, i.location, i.qty AS current_qty, c.name AS category '
                                 'FROM stocktake_lines sl JOIN items i ON i.id=sl.item_id LEFT JOIN categories c ON c.id=i.category_id '
                                 'WHERE sl.stocktake_id=? ORDER BY i.location, i.part_no', (st_id,))
    return st


# ================================================================ المرفقات
def list_attachments(conn, entity, entity_id):
    return all_rows(conn, 'SELECT a.id, a.filename, a.size, a.mime, a.uploaded_at, u.full_name AS uploaded_by_name '
                          'FROM attachments a LEFT JOIN users u ON u.id=a.uploaded_by WHERE a.entity=? AND a.entity_id=? '
                          'ORDER BY a.id', (entity, entity_id))


# ================================================================ البحث العام ولوحة التحكم
def global_search(conn, q, full=False):
    """Quick search (top bar: a few results per kind) or the full search screen (full=True: everything that matches)."""
    s = text(q, 100)
    if not s:
        return {}
    p = like(s)
    n = (lambda small, big: big if full else small)
    return {
        'items': all_rows(conn, 'SELECT i.id, i.part_no, i.name, i.name_en, i.qty, i.unit, i.location, i.brand, i.alt_part_nos, i.oem_ref, '
                                'i.models, i.min_qty, c.name AS category, c.name_en AS category_en, c.section '
                                'FROM items i LEFT JOIN categories c ON c.id=i.category_id WHERE i.active=1 AND '
                                '(norm(i.part_no) LIKE ? OR norm(i.alt_part_nos) LIKE ? OR norm(i.name) LIKE ? OR norm(i.name_en) LIKE ? '
                                'OR norm(i.oem_ref) LIKE ? OR norm(i.brand) LIKE ? OR norm(i.models) LIKE ? OR norm(i.location) LIKE ? '
                                'OR norm(c.name) LIKE ?) '
                                'ORDER BY CASE WHEN norm(i.part_no)=? THEN 0 WHEN norm(i.part_no) LIKE ? THEN 1 ELSE 2 END, i.part_no LIMIT ?',
                          (p, p, p, p, p, p, p, p, p, norm(s), norm(s) + '%', n(8, 200))),
        'machines': all_rows(conn, 'SELECT id, code, type, model, plate_no, site, make FROM machines WHERE active=1 AND '
                                   '(norm(code) LIKE ? OR norm(model) LIKE ? OR norm(serial_no) LIKE ? OR norm(type) LIKE ? '
                                   'OR norm(plate_no) LIKE ? OR norm(make) LIKE ? OR norm(site) LIKE ?) '
                                   'ORDER BY code LIMIT ?', (p, p, p, p, p, p, p, n(6, 100))),
        'units': all_rows(conn, 'SELECT u.id, u.no, u.kind, u.serial_no, u.size, u.brand, u.part_no, u.description, u.status, u.location, '
                                'm.code AS machine FROM units u LEFT JOIN machines m ON m.id=u.machine_id WHERE '
                                '(norm(u.no) LIKE ? OR norm(u.serial_no) LIKE ? OR norm(u.part_no) LIKE ? OR norm(u.description) LIKE ? '
                                'OR norm(u.size) LIKE ? OR norm(u.brand) LIKE ?) ORDER BY u.id DESC LIMIT ?', (p, p, p, p, p, p, n(5, 100))),
        'vouchers': all_rows(conn, 'SELECT id, no, type, date, total, receiver_name, party_name FROM vouchers WHERE norm(no) LIKE ? '
                                   'OR norm(ref_no) LIKE ? OR norm(receiver_name) LIKE ? OR norm(party_name) LIKE ? '
                                   'ORDER BY id DESC LIMIT ?', (p, p, p, p, n(5, 60))),
        'prs': all_rows(conn, 'SELECT id, no, date, status FROM purchase_requests WHERE norm(no) LIKE ? ORDER BY id DESC LIMIT ?', (p, n(4, 40))),
        'invoices': all_rows(conn, 'SELECT i.id, i.invoice_no, i.date, i.total, s.name AS supplier FROM invoices i JOIN suppliers s ON s.id=i.supplier_id '
                                   'WHERE norm(i.invoice_no) LIKE ? OR norm(s.name) LIKE ? ORDER BY i.id DESC LIMIT ?', (p, p, n(4, 40))),
        'suppliers': all_rows(conn, 'SELECT id, name, contact, phone, kind FROM suppliers WHERE active=1 AND (norm(name) LIKE ? OR norm(contact) LIKE ? '
                                    'OR norm(phone) LIKE ?) ORDER BY name LIMIT ?', (p, p, p, n(4, 40))),
        'employees': all_rows(conn, 'SELECT id, name, job_title, department, phone FROM employees WHERE active=1 AND (norm(name) LIKE ? '
                                    'OR norm(job_title) LIKE ? OR norm(department) LIKE ? OR norm(phone) LIKE ?) ORDER BY name LIMIT ?',
                              (p, p, p, p, n(4, 40))),
    }


def month_keys(n=12):
    t = now().date().replace(day=1)
    keys = []
    y, m = t.year, t.month
    for _ in range(n):
        keys.append('%04d-%02d' % (y, m))
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    return list(reversed(keys))


def dashboard(conn):
    t = today()
    m0 = t[:8] + '01'
    d30 = add_days(t, -29)
    keys = month_keys(12)
    monthly_rows = all_rows(conn, "SELECT substr(date,1,7) AS month, SUM(CASE WHEN type='OUT' THEN total ELSE -total END) AS total "
                                  "FROM vouchers WHERE status='posted' AND type IN ('OUT','RET') AND date >= ? GROUP BY month",
                            (keys[0] + '-01',))
    mm = {r['month']: r['total'] for r in monthly_rows}
    return {
        'kpis': {
            'stock_value': scalar(conn, 'SELECT COALESCE(SUM(qty*avg_cost),0) FROM items WHERE active=1'),
            'items_count': scalar(conn, 'SELECT COUNT(*) FROM items WHERE active=1'),
            'low_stock': scalar(conn, 'SELECT COUNT(*) FROM items WHERE active=1 AND min_qty>0 AND qty<=min_qty'),
            'out_of_stock': scalar(conn, 'SELECT COUNT(*) FROM items WHERE active=1 AND min_qty>0 AND qty<=0'),
            'month_issues': scalar(conn, "SELECT COALESCE(SUM(CASE WHEN type='OUT' THEN total ELSE -total END),0) FROM vouchers "
                                         "WHERE status='posted' AND type IN ('OUT','RET') AND date>=?", (m0,)),
            'today_issues': scalar(conn, "SELECT COUNT(*) FROM vouchers WHERE status='posted' AND type='OUT' AND date=?", (t,)),
            'month_receipts': scalar(conn, "SELECT COALESCE(SUM(total),0) FROM vouchers WHERE status='posted' AND type='IN' AND date>=?", (m0,)),
            'open_prs': scalar(conn, "SELECT COUNT(*) FROM purchase_requests WHERE status IN ('pending','approved','ordered','partial')"),
            'pending_prs': scalar(conn, "SELECT COUNT(*) FROM purchase_requests WHERE status='pending'"),
            'pending_invoices': (scalar(conn, "SELECT COUNT(*) FROM vouchers WHERE type='IN' AND status='posted' AND awaiting_invoice=1") or 0) + (scalar(conn, "SELECT COUNT(*) FROM unit_events WHERE type='repair_send' AND status='returned' AND awaiting_invoice=1") or 0)
                                + (scalar(conn, "SELECT COUNT(*) FROM work_completions WHERE status='active' AND repair_event_id IS NULL AND invoice_no='' AND invoice_id IS NULL") or 0),
            'open_stocktakes': scalar(conn, "SELECT COUNT(*) FROM stocktakes WHERE status='open'"),
            'repairs_open': scalar(conn, "SELECT COUNT(*) FROM unit_events WHERE type='repair_send' AND status='open'"),
            'repairs_late': scalar(conn, "SELECT COUNT(*) FROM unit_events WHERE type='repair_send' AND status='open' AND date<?", (d30,)),
        },
        'monthly': [{'month': k, 'total': mm.get(k, 0) or 0} for k in keys],
        'by_site': all_rows(conn, "SELECT COALESCE(NULLIF(site,''),'غير محدد') AS site, "
                                  "SUM(CASE WHEN type='OUT' THEN total ELSE -total END) AS total FROM vouchers "
                                  "WHERE status='posted' AND type IN ('OUT','RET') AND date>=? GROUP BY 1 ORDER BY total DESC", (m0,)),
        'top_machines': all_rows(conn, "SELECT m.id, m.code, m.type, m.model, SUM(CASE WHEN v.type='OUT' THEN v.total ELSE -v.total END) AS total "
                                       "FROM vouchers v JOIN machines m ON m.id=v.machine_id WHERE v.status='posted' "
                                       "AND v.type IN ('OUT','RET') AND v.date>=? GROUP BY m.id "
                                       "HAVING SUM(CASE WHEN v.type='OUT' THEN v.total ELSE -v.total END) > 0 "
                                       "ORDER BY total DESC LIMIT 6", (d30,)),
        'low_stock': all_rows(conn, 'SELECT i.id, i.part_no, i.name, i.name_en, i.brand, i.qty, i.min_qty, i.unit, i.location, c.section, '
                                    'c.name AS category, c.name_en AS category_en FROM items i LEFT JOIN categories c ON c.id=i.category_id '
                                    'WHERE i.active=1 AND i.min_qty>0 AND i.qty<=i.min_qty ORDER BY i.qty/i.min_qty, i.part_no LIMIT 30'),
        'recent': all_rows(conn, 'SELECT v.id, v.no, v.type, v.date, v.time, v.total, v.status, v.receiver_name, m.code AS machine_code, '
                                 's.name AS supplier, u.full_name AS created_by_name FROM vouchers v '
                                 'LEFT JOIN machines m ON m.id=v.machine_id LEFT JOIN suppliers s ON s.id=v.supplier_id '
                                 'LEFT JOIN users u ON u.id=v.created_by ORDER BY v.id DESC LIMIT 8'),
        'in_repair': all_rows(conn, "SELECT e.id, e.unit_id, e.date, e.expected_date, e.vendor_name, e.ref_no, e.reason, u.no AS unit_no, u.kind, "
                                    "u.part_no, u.description, u.serial_no, u.size, u.brand FROM unit_events e JOIN units u ON u.id=e.unit_id "
                                    "WHERE e.type='repair_send' AND e.status='open' ORDER BY e.date, e.id LIMIT 30"),
    }
