# -*- coding: utf-8 -*-
"""
المساعد الذكي (Agent) للمستودع.
- يقرأ البيانات عبر أدوات (Tools) آمنة.
- أي عملية كتابة (صرف/إدخال/إرجاع/طلب شراء) تُجهَّز كمسودة فقط، ولا تُنفَّذ إلا بعد ضغط المستخدم على "تأكيد".
- يدعم Claude API (إنترنت) أو أي خادم محلي متوافق مع OpenAI مثل Ollama / LM Studio (بدون إنترنت).
"""
import datetime
import json
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from . import core, db, reports
from .core import AppError, fq

MAX_STEPS = 10
LOCAL_CONTEXT = 16384          # tokens the local model keeps in view (Eid's instructions + tools + the question + results)
LOCAL_RESULT_CHARS = 6000      # keep tool results short for small local models
LOCAL_KEEP_ALIVE = '24h'       # keep the local model (and its cached instructions) in memory between questions
LOCAL_MAX_OUTPUT = 1024        # longest reply a local model may write (a runaway answer takes minutes on a CPU)
LOCAL_HISTORY = 6              # earlier messages sent to a local model
LOCAL_MSG_CHARS = 2000
LOCAL_MAX_STEPS = 6
GEMINI_URL = 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
GEMINI_MODEL = 'gemini-3.5-flash-lite'   # Google's free tier: fast, thinks only minimally by default
WEEKDAYS = ['الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت', 'الأحد']

S = lambda d='': {'type': 'string', 'description': d}
N = lambda d='': {'type': 'number', 'description': d}

TOOLS = [
    {'name': 'search_items', 'description': 'ابحث عن أصناف/قطع غيار برقم القطعة أو الاسم أو الموديل. يعيد الرصيد والوحدة ومتوسط التكلفة والموقع وحد الطلب.',
     'parameters': {'type': 'object', 'properties': {'query': S('رقم القطعة أو جزء من الاسم أو الموديل')}, 'required': ['query']}},
    {'name': 'get_item_details', 'description': 'تفاصيل صنف واحد برقم القطعة: الرصيد، آخر الحركات، استهلاكه حسب الآليات، آخر أسعار الشراء، الكمية تحت الطلب.',
     'parameters': {'type': 'object', 'properties': {'part_no': S('رقم القطعة')}, 'required': ['part_no']}},
    {'name': 'search_machines', 'description': 'ابحث عن آلية برقمها أو نوعها أو موديلها. يعيد تكلفة الشهر والسنة.',
     'parameters': {'type': 'object', 'properties': {'query': S('رقم الآلية أو النوع أو الموديل')}, 'required': ['query']}},
    {'name': 'machine_cost_report', 'description': 'تقرير مصاريف آلية برقمها خلال فترة: إجمالي القطع المصروفة والمرتجعة والخدمات والعمالة، تكلفة الساعة، التوزيع حسب الفئة والشهر، وأعلى القطع تكلفة، وآخر السندات.',
     'parameters': {'type': 'object', 'properties': {'machine_code': S('رقم الآلية'), 'date_from': S('YYYY-MM-DD (اختياري)'),
                                                     'date_to': S('YYYY-MM-DD (اختياري)')}, 'required': ['machine_code']}},
    {'name': 'machines_cost_ranking', 'description': 'ترتيب الآليات حسب إجمالي التكلفة خلال فترة مع تكلفة الساعة.',
     'parameters': {'type': 'object', 'properties': {'date_from': S('YYYY-MM-DD'), 'date_to': S('YYYY-MM-DD'),
                                                     'machine_type': S('نوع الآلية (اختياري)'), 'limit': N('عدد النتائج')}}},
    {'name': 'low_stock_items', 'description': 'الأصناف التي وصلت إلى حد إعادة الطلب أو أقل، مع الكمية تحت الطلب والكمية المقترحة والاستهلاك الشهري.',
     'parameters': {'type': 'object', 'properties': {}}},
    {'name': 'stock_summary', 'description': 'ملخص المخزون: عدد الأصناف وقيمة المخزون الإجمالية وحسب الفئة.',
     'parameters': {'type': 'object', 'properties': {}}},
    {'name': 'list_vouchers', 'description': 'قائمة السندات مع فلاتر. الأنواع: OUT صرف، IN إدخال، RET إرجاع، ADJ تسوية، OPEN رصيد افتتاحي.',
     'parameters': {'type': 'object', 'properties': {'type': {'type': 'string', 'enum': ['OUT', 'IN', 'RET', 'ADJ', 'OPEN', 'EXT']},
                                                     'date_from': S('YYYY-MM-DD'), 'date_to': S('YYYY-MM-DD'),
                                                     'machine_code': S('رقم الآلية'), 'search': S('نص بحث'), 'limit': N('الحد الأقصى')}}},
    {'name': 'get_voucher', 'description': 'تفاصيل سند برقمه مثل OUT-2026-00012: التاريخ والوقت ومن صرف ومن استلم والأصناف والتكلفة.',
     'parameters': {'type': 'object', 'properties': {'no': S('رقم السند')}, 'required': ['no']}},
    {'name': 'list_purchase_requests', 'description': 'طلبات الشراء. status: open (كل المفتوحة) أو pending أو approved أو ordered أو partial أو received أو rejected أو cancelled.',
     'parameters': {'type': 'object', 'properties': {'status': S('الحالة'), 'search': S('نص بحث')}}},
    {'name': 'list_invoices', 'description': 'سجل فواتير الموردين (للمطابقة مع الاستلام؛ السداد يتابع من إدارة الشركة). status: all أو cancelled.',
     'parameters': {'type': 'object', 'properties': {'status': S('الحالة'), 'supplier': S('اسم المورد')}}},
    {'name': 'search_people', 'description': 'ابحث عن موظف/فني (مستلم) أو مورد بالاسم.',
     'parameters': {'type': 'object', 'properties': {'name': S('الاسم'), 'kind': {'type': 'string', 'enum': ['employee', 'supplier']}},
                    'required': ['name', 'kind']}},
    {'name': 'prepare_issue', 'description': 'جهّز مسودة سند صرف مواد على آلية (تُحمّل التكلفة على الآلية). لا يُنفذ إلا بعد تأكيد المستخدم.',
     'parameters': {'type': 'object', 'properties': {
         'machine_code': S('رقم الآلية'), 'receiver_name': S('اسم المستلم'),
         'lines': {'type': 'array', 'items': {'type': 'object', 'properties': {'part_no': S('رقم القطعة'), 'qty': N('الكمية')},
                                              'required': ['part_no', 'qty']}},
         'reason': S('سبب الصرف مثل صيانة دورية أو إصلاح عطل'),
         'hour_meter': N('قراءة عداد الساعات (اختياري)'), 'notes': S('ملاحظات')},
         'required': ['machine_code', 'receiver_name', 'lines']}},
    {'name': 'prepare_return', 'description': 'جهّز مسودة سند إرجاع مواد من آلية إلى المستودع (تُخصم من تكلفة الآلية).',
     'parameters': {'type': 'object', 'properties': {
         'machine_code': S('رقم الآلية'), 'returned_by': S('اسم من أرجع المواد'),
         'lines': {'type': 'array', 'items': {'type': 'object', 'properties': {'part_no': S(), 'qty': N()}, 'required': ['part_no', 'qty']}},
         'notes': S('سبب الإرجاع')}, 'required': ['machine_code', 'lines']}},
    {'name': 'prepare_receipt', 'description': 'جهّز مسودة سند إدخال (استلام) مواد من مورد مع رقم الفاتورة.',
     'parameters': {'type': 'object', 'properties': {
         'supplier_name': S('اسم المورد'), 'invoice_no': S('رقم الفاتورة (اختياري)'), 'invoice_date': S('YYYY-MM-DD'),
         'purchase_request_no': S('رقم طلب الشراء (اختياري)'),
         'lines': {'type': 'array', 'items': {'type': 'object', 'properties': {'part_no': S(), 'qty': N(), 'unit_cost': N('سعر الوحدة')},
                                              'required': ['part_no', 'qty', 'unit_cost']}},
         'notes': S()}, 'required': ['lines']}},
    {'name': 'prepare_purchase_request', 'description': 'جهّز مسودة طلب شراء. الأسطر برقم القطعة إن كانت معرفة أو بوصف لصنف جديد.',
     'parameters': {'type': 'object', 'properties': {
         'lines': {'type': 'array', 'items': {'type': 'object', 'properties': {'part_no': S(), 'description': S('وصف إن لم يكن الصنف معرّفاً'),
                                                                               'qty': N(), 'est_price': N('سعر تقديري')}, 'required': ['qty']}},
         'machine_code': S('الآلية المطلوب لها (اختياري)'), 'priority': {'type': 'string', 'enum': ['normal', 'urgent', 'emergency']},
         'notes': S()}, 'required': ['lines']}},
]


ITEM_READ = ('items_view', 'issue_create', 'receipt_create', 'return_create', 'pr_create', 'stocktake')
TOOL_PERMS = {
    'search_items': ITEM_READ, 'get_item_details': ('items_view',),
    'search_machines': ('machines_view', 'issue_create', 'return_create', 'wo_manage', 'reports'),
    'machine_cost_report': ('reports',), 'machines_cost_ranking': ('reports',), 'low_stock_items': ('reports', 'items_view'),
    'stock_summary': ('reports', 'items_view'), 'list_vouchers': ('vouchers_view',), 'get_voucher': ('vouchers_view',),
    'list_purchase_requests': ('pr_view', 'pr_create', 'pr_approve'), 'list_invoices': ('invoices_view', 'invoices_manage', 'payments'),
    'search_people': ('master_data', 'issue_create', 'receipt_create', 'reports'),
    'prepare_issue': ('issue_create',), 'prepare_return': ('return_create',), 'prepare_receipt': ('receipt_create',),
    'prepare_purchase_request': ('pr_create',),
}


def tools_for(user):
    return [t for t in TOOLS if core.has(user, *TOOL_PERMS.get(t['name'], ('dashboard',)))]


def context_line(user, settings, lang='ar'):
    """What changes between questions: date/time, the user and his limits (kept out of a local model's fixed instructions)."""
    t = datetime.datetime.now()
    today = t.strftime('%Y-%m-%d')
    line = ('اليوم %s %s، الساعة %s. المستخدم: %s — صلاحيته: %s. "هذا الشهر" من %s إلى %s، "هذه السنة" من %s-01-01.'
            % (WEEKDAYS[t.weekday()], today, t.strftime('%H:%M'), user.get('full_name') or '', core.ROLES.get(user['role'], user['role']),
               today[:8] + '01', today, today[:4]))
    if not core.has(user, 'costs_view'):
        line += ' هذا المستخدم لا يملك صلاحية عرض التكاليف: لا تذكر أي أسعار أو تكاليف أو قيم مالية.'
    if lang == 'en':
        line += ' The user interface is in English: reply in clear professional English (keep part numbers and machine codes as they are).'
    return line


def system_prompt(user, settings, local=False):
    t = datetime.datetime.now()
    today = t.strftime('%Y-%m-%d')
    dec = settings.get('currency_decimals') or '3'
    head = ('اسمك "عيد" (وبالإنجليزية "Eid")، وأنت المساعد الذكي داخل نظام إدارة مستودع المشروع لقطع غيار ومواد الآليات الثقيلة (كاتربلر) لدى "%s"%s.\n'
            'المستودع مستودع مشروع غير ربحي: لا يوجد بيع؛ كل صرف هو استهلاك داخلي يُحمّل بسعر التكلفة الفعلي (المتوسط المرجّح) على الآلية أو مركز الكلفة.\n'
            % (settings.get('company_name') or 'الشركة', (' — ' + settings['project_name']) if settings.get('project_name') else ''))
    if local:
        who = 'العملة: %s.\n\n' % (settings.get('currency') or '')
        rule5 = '5. التواريخ بصيغة YYYY-MM-DD. التاريخ والوقت واسم المستخدم وصلاحيته مكتوبة بين [ ] في بداية آخر رسالة من المستخدم.\n'
        tail = ''
    else:
        who = 'اليوم %s %s، الساعة %s. المستخدم: %s — صلاحيته: %s. العملة: %s.\n\n' % (
            WEEKDAYS[t.weekday()], today, t.strftime('%H:%M'), user['full_name'], core.ROLES.get(user['role'], user['role']), settings.get('currency') or '')
        rule5 = '5. التواريخ بصيغة YYYY-MM-DD. "هذا الشهر" من %s إلى %s، "هذه السنة" من %s-01-01.\n' % (today[:8] + '01', today, today[:4])
        tail = '' if core.has(user, 'costs_view') else '\n9. هذا المستخدم لا يملك صلاحية عرض التكاليف: لا تذكر أي أسعار أو تكاليف أو قيم مالية.'
    return (head + who +
            'مهامك: الإجابة عن الأرصدة والأصناف ومواقعها وأسعارها، تقارير مصاريف الآليات حسب رقمها ومقارنتها، الأصناف تحت حد الطلب، '
            'الفواتير وطلبات الشراء وإنجازات العمل، وتجهيز مسودات السندات والطلبات.\n\n'
            'قواعد ملزمة:\n'
            '1. اعتمد فقط على نتائج الأدوات. لا تخترع أرصدة أو أسعاراً أو أرقام قطع أو أسماء.\n'
            '2. عمليات الكتابة تتم فقط عبر أدوات prepare_*، والنظام يعرض المسودة للمستخدم ليؤكدها بنفسه. بعد التجهيز قل إنها "جاهزة للتأكيد" ولا تقل إنها نُفذت.\n'
            '3. إذا وُجد أكثر من صنف أو آلية مطابقة، اعرض الخيارات باختصار واسأل المستخدم.\n'
            '4. سند الصرف يحتاج: رقم الآلية، اسم المستلم، الأصناف والكميات. إن نقص شيء فاسأل عنه قبل التجهيز.\n'
            + rule5 +
            '6. اكتب المبالغ بـ %s منازل عشرية مع العملة، وكن مختصراً ومنظماً (نقاط أو جدول صغير بصيغة Markdown).\n'
            '7. إن كانت صلاحية المستخدم "اطلاع فقط" فلا تجهّز أي عملية كتابة.\n'
            '8. أجب بلغة المستخدم (العربية أو الإنجليزية). عرّف نفسك باسم "عيد" بالعربية و"Eid" بالإنجليزية.' % dec + tail)


def _clean(obj):
    """تقليل حجم النتائج المرسلة للنموذج"""
    if isinstance(obj, float):
        return round(obj, 4)
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items() if v not in (None, '') and k not in ('pw_hash', 'pw_salt')}
    if isinstance(obj, list):
        return [_clean(x) for x in obj]
    return obj


class Agent:
    def __init__(self, user, settings, caller=None, lang='ar'):
        self.user = user
        self.lang = lang
        self.settings = settings
        self.actions = []
        self.caller = caller  # للاختبار: دالة بديلة عن الاتصال الحقيقي

    # ------------------------------------------------------------ أدوات البحث
    def _find_item(self, conn, code):
        code = (code or '').strip()
        if not code:
            return None, 'رقم القطعة فارغ'
        it = core.find_item_by_code(conn, code)
        if it:
            return it, None
        res = core.list_items(conn, {'q': code, 'limit': 6})['rows']
        if len(res) == 1:
            return res[0], None
        if not res:
            return None, 'لا يوجد صنف يطابق "%s"' % code
        return None, 'أكثر من صنف يطابق "%s": %s' % (code, '، '.join('%s (%s)' % (r['part_no'], r['name']) for r in res))

    def _find_machine(self, conn, code):
        code = (code or '').strip()
        if not code:
            return None, 'رقم الآلية فارغ'
        m = core.find_machine_by_code(conn, code)
        if m:
            return m, None
        res = core.list_machines(conn, {'q': code, 'limit': 6})
        if len(res) == 1:
            return res[0], None
        if not res:
            return None, 'لا توجد آلية تطابق "%s"' % code
        return None, 'أكثر من آلية تطابق "%s": %s' % (code, '، '.join('%s (%s %s)' % (r['code'], r['type'], r['model']) for r in res))

    def run_tool(self, name, a):
        a = a or {}
        fn = getattr(self, 't_' + (name or ''), None)
        if not fn:
            return {'error': 'أداة غير معروفة: %s' % name}
        if not core.has(self.user, *TOOL_PERMS.get(name, ('dashboard',))):
            return {'error': 'المستخدم لا يملك صلاحية هذه العملية'}
        try:
            out = _clean(fn(a))
            return out if core.has(self.user, 'costs_view') else core.strip_money(out)
        except AppError as e:
            return {'error': e.message}
        except Exception as e:
            return {'error': 'خطأ أثناء تنفيذ الأداة: %s' % e}

    def t_search_items(self, a):
        with db.read() as conn:
            rows = core.list_items(conn, {'q': a.get('query', ''), 'limit': 15})['rows']
        return {'count': len(rows), 'items': [{'part_no': r['part_no'], 'name': r['name'], 'category': r['category'], 'qty': r['qty'],
                                               'unit': r['unit'], 'avg_cost': r['avg_cost'], 'location': r['location'],
                                               'min_qty': r['min_qty'], 'models': r['models']} for r in rows]}

    def t_get_item_details(self, a):
        with db.read() as conn:
            it, err = self._find_item(conn, a.get('part_no'))
            if err:
                return {'error': err}
            d = core.get_item_detail(conn, it['id'])
        i = d['item']
        return {'item': {k: i[k] for k in ('part_no', 'name', 'name_en', 'category', 'unit', 'qty', 'avg_cost', 'last_cost', 'value',
                                           'location', 'min_qty', 'max_qty', 'models', 'alt_part_nos', 'brand', 'oem_ref')},
                'equivalents_in_stock': [{'part_no': e['part_no'], 'brand': e['brand'], 'qty': e['qty'], 'location': e['location']}
                                         for e in d['equivalents'] if e['active']],
                'group_total_qty': d['group_qty'],
                'on_order': d['on_order'],
                'recent_movements': [{'date': l['v_date'] or l['ts'][:10], 'voucher': l['voucher_no'], 'in': l['qty_in'], 'out': l['qty_out'],
                                      'balance': l['balance'], 'machine': l['machine_code'], 'note': l['note']} for l in d['ledger'][:12]],
                'usage_by_machine': d['usage'][:10], 'last_purchases': d['purchases'][:6]}

    def t_search_machines(self, a):
        with db.read() as conn:
            rows = core.list_machines(conn, {'q': a.get('query', ''), 'limit': 15})
        return {'machines': [{'code': r['code'], 'plate_no': r['plate_no'], 'fleet': r['fleet'], 'make': r['make'], 'meter_unit': r['meter_unit'],
                              'type': r['type'], 'model': r['model'], 'site': r['site'], 'status': r['status'],
                              'hour_meter': r['hour_meter'], 'cost_this_month': r['cost_month'], 'cost_this_year': r['cost_year']} for r in rows]}

    def t_machine_cost_report(self, a):
        with db.read() as conn:
            m, err = self._find_machine(conn, a.get('machine_code'))
            if err:
                return {'error': err}
            r = reports.machine_cost(conn, {'machine_id': m['id'], 'from': a.get('date_from') or '', 'to': a.get('date_to') or ''})
        return {'machine': {k: r['machine'][k] for k in ('code', 'type', 'model', 'serial_no', 'site', 'hour_meter', 'status')},
                'period': {'from': r['from'] or 'البداية', 'to': r['to'] or 'اليوم'}, 'summary': r['summary'],
                'by_category': r['by_category'], 'by_month': r['by_month'], 'top_items': r['top_items'][:10],
                'last_lines': [{'date': l['date'], 'time': l['time'], 'voucher': l['no'], 'part_no': l['part_no'], 'item': l['item_name'],
                                'qty': l['qty'], 'total': l['total'], 'issued_by': l['issued_by'], 'receiver': l['receiver_name']}
                               for l in r['lines'][-15:]],
                'link': '#/reports/machine-cost?machine=%d' % m['id']}

    def t_machines_cost_ranking(self, a):
        with db.read() as conn:
            r = reports.machines_cost(conn, {'from': a.get('date_from') or '', 'to': a.get('date_to') or '',
                                             'type': a.get('machine_type') or ''})
        lim = int(a.get('limit') or 10)
        return {'period': {'from': r['from'] or 'البداية', 'to': r['to'] or 'اليوم'}, 'totals': r['totals'],
                'machines': [{'code': x['code'], 'type': x['type'], 'model': x['model'], 'parts': x['parts'],
                              'external': x['external'], 'total': x['total'], 'share_percent': x['share'],
                              'hours': x['hours'], 'cost_per_hour': x['cost_per_hour']} for x in r['rows'][:lim]]}

    def t_low_stock_items(self, a):
        with db.read() as conn:
            r = reports.low_stock(conn, {})
        return {'count': r['count'], 'estimated_order_cost': r['est_total'],
                'items': [{k: x[k] for k in ('part_no', 'name', 'qty', 'min_qty', 'unit', 'on_order', 'suggested', 'monthly_use', 'location')}
                          for x in r['rows'][:40]]}

    def t_stock_summary(self, a):
        with db.read() as conn:
            r = reports.stock(conn, {})
            low = core.scalar(conn, 'SELECT COUNT(*) FROM items WHERE active=1 AND min_qty>0 AND qty<=min_qty')
        return {'items_count': r['count'], 'total_value': r['total_value'], 'low_stock_count': low, 'by_category': r['by_category']}

    def t_list_vouchers(self, a):
        with db.read() as conn:
            q = {'type': a.get('type') or '', 'from': a.get('date_from') or '', 'to': a.get('date_to') or '',
                 'q': a.get('search') or '', 'limit': int(a.get('limit') or 20)}
            if a.get('machine_code'):
                m, err = self._find_machine(conn, a.get('machine_code'))
                if err:
                    return {'error': err}
                q['machine_id'] = m['id']
            if not core.has(self.user, 'external_view', 'external_issue'):
                q['_hide_ext'] = 1
            r = core.list_vouchers(conn, q)
        return {'total_found': r['count'], 'vouchers': [{'no': v['no'], 'type': core.VTYPES[v['type']], 'date': v['date'], 'time': v['time'],
                                                         'machine': v['machine_code'], 'supplier': v['supplier'], 'receiver': v['receiver_name'],
                                                         'by': v['created_by_name'], 'total': v['total'], 'status': v['status']} for v in r['rows']]}

    def t_get_voucher(self, a):
        with db.read() as conn:
            v = core.one(conn, 'SELECT id FROM vouchers WHERE norm(no)=?', (db.norm(a.get('no')),))
            if not v:
                return {'error': 'لا يوجد سند بهذا الرقم'}
            d = core.get_voucher_detail(conn, v['id'])
        return {'no': d['no'], 'type': d['type_label'], 'date': d['date'], 'time': d['time'], 'status': d['status'],
                'machine': d['machine_code'], 'supplier': d['supplier'], 'invoice_no': d['invoice_no'], 'receiver': d['receiver_name'],
                'issued_or_entered_by': d['created_by_name'], 'reason': d['reason'], 'notes': d['notes'],
                'total': d['total'], 'lines': [{'part_no': l['part_no'], 'name': l['name'], 'qty': l['qty'], 'unit_cost': l['unit_cost'],
                                                'total': l['total']} for l in d['lines']]}

    def t_list_purchase_requests(self, a):
        with db.read() as conn:
            rows = core.list_prs(conn, {'status': a.get('status') or 'open', 'q': a.get('search') or '', 'limit': 40})
        return {'requests': [{'no': r['no'], 'date': r['date'], 'status': core.PR_STATUS.get(r['status']), 'priority': core.PRIORITIES.get(r['priority']),
                              'machine': r['machine_code'], 'requested_by': r['requested_by'], 'lines': r['lines_count'],
                              'est_total': r['est_total']} for r in rows]}

    def t_list_invoices(self, a):
        st = a.get('status') or 'all'
        if st not in ('all', 'cancelled'):
            st = 'all'
        with db.read() as conn:
            q = {'status': '' if st == 'all' else st, 'limit': 60}
            if a.get('supplier'):
                s = core.find_supplier(conn, a['supplier'])
                if not s:
                    return {'error': 'لم أجد مورداً بهذا الاسم'}
                q['supplier_id'] = s['id']
            rows = core.list_invoices(conn, q)
        return {'invoices': [{'supplier': r['supplier'], 'invoice_no': r['invoice_no'], 'date': r['date'], 'pr': r['pr_no'],
                              'total': r['total'], 'received_value': r['received_value'], 'cancelled': r['status'] == 'cancelled'} for r in rows]}

    def t_search_people(self, a):
        table = 'suppliers' if a.get('kind') == 'supplier' else 'employees'
        with db.read() as conn:
            rows = core.list_simple(conn, table, {'q': a.get('name', '')})
        return {'results': [{'name': r['name'], 'job_title': r.get('job_title'), 'phone': r.get('phone')} for r in rows[:10]]}

    # ------------------------------------------------------------ مسودات العمليات (تحتاج تأكيد المستخدم)
    def _guard(self):
        pass

    def _action(self, kind, title, endpoint, body, header, columns, rows, total=None, open_prefix=''):
        act = {'id': uuid.uuid4().hex[:10], 'kind': kind, 'title': title, 'endpoint': endpoint, 'method': 'POST', 'body': body,
               'preview': {'header': header, 'columns': columns, 'rows': rows, 'total': total}, 'open': open_prefix}
        self.actions.append(act)
        return {'ok': True, 'status': 'المسودة جاهزة وتظهر للمستخدم الآن مع زر "تأكيد وتنفيذ". لم تُنفذ بعد.', 'total': total}

    def _stock_lines(self, conn, lines, check_stock=True):
        errors, body, rows, total, agg = [], [], [], 0.0, {}
        for ln in lines or []:
            it, err = self._find_item(conn, ln.get('part_no'))
            if err:
                errors.append(err)
                continue
            try:
                qty = float(ln.get('qty'))
            except (TypeError, ValueError):
                qty = 0
            if qty <= 0:
                errors.append('كمية غير صحيحة للصنف %s' % it['part_no'])
                continue
            agg[it['id']] = agg.get(it['id'], 0) + qty
            if check_stock and agg[it['id']] > it['qty'] + 1e-7:
                errors.append('الرصيد غير كافٍ للصنف %s (%s): المتوفر %s %s' % (it['part_no'], it['name'], fq(it['qty']), it['unit']))
                continue
            body.append({'item_id': it['id'], 'qty': qty})
            rows.append([it['part_no'], it['name'], fq(qty) + ' ' + it['unit'], it['avg_cost'], qty * it['avg_cost'], fq(it['qty'])])
            total += qty * it['avg_cost']
        if not lines:
            errors.append('لا توجد أصناف')
        return errors, body, rows, total

    def t_prepare_issue(self, a):
        self._guard()
        with db.read() as conn:
            m, err = self._find_machine(conn, a.get('machine_code'))
            if err:
                return {'ok': False, 'error': err}
            receiver = (a.get('receiver_name') or '').strip()
            if not receiver:
                return {'ok': False, 'error': 'اسم المستلم مطلوب — اسأل المستخدم عنه'}
            emp = core.find_employee(conn, receiver)
            errors, body_lines, rows, total = self._stock_lines(conn, a.get('lines'))
        if errors:
            return {'ok': False, 'errors': errors}
        body = {'type': 'OUT', 'machine_id': m['id'], 'employee_id': emp['id'] if emp else None,
                'receiver_name': emp['name'] if emp else receiver, 'reason': a.get('reason') or '',
                'hour_meter': a.get('hour_meter'), 'notes': a.get('notes') or '',
                'lines': body_lines}
        header = [['الآلية', '%s — %s %s' % (m['code'], m['type'], m['model'])], ['المستلم', body['receiver_name']],
                  ['السبب', body['reason'] or '—']]
        return self._action('issue', 'سند صرف مواد', '/api/vouchers', body, header,
                            ['رقم القطعة', 'الصنف', 'الكمية', 'تكلفة الوحدة', 'الإجمالي', 'الرصيد الحالي'], rows, total, '#/vouchers/')

    def t_prepare_return(self, a):
        self._guard()
        with db.read() as conn:
            m, err = self._find_machine(conn, a.get('machine_code'))
            if err:
                return {'ok': False, 'error': err}
            errors, body_lines, rows, total = self._stock_lines(conn, a.get('lines'), check_stock=False)
            for bl in body_lines:
                avail = core.net_issued(conn, m['id'], bl['item_id'])
                if bl['qty'] > avail + 1e-7:
                    errors.append('الكمية المرتجعة أكبر من صافي المصروف لهذه الآلية (%s)' % fq(avail))
            emp = core.find_employee(conn, a.get('returned_by') or '')
        if errors:
            return {'ok': False, 'errors': errors}
        body = {'type': 'RET', 'machine_id': m['id'], 'employee_id': emp['id'] if emp else None,
                'receiver_name': emp['name'] if emp else (a.get('returned_by') or ''), 'notes': a.get('notes') or '', 'lines': body_lines}
        return self._action('return', 'سند إرجاع مواد', '/api/vouchers', body,
                            [['الآلية', '%s — %s %s' % (m['code'], m['type'], m['model'])], ['أرجعها', body['receiver_name'] or '—']],
                            ['رقم القطعة', 'الصنف', 'الكمية', 'تكلفة تقريبية', 'الإجمالي', 'الرصيد الحالي'], rows, total, '#/vouchers/')

    def t_prepare_receipt(self, a):
        self._guard()
        with db.read() as conn:
            sup = None
            errors = []
            if a.get('supplier_name'):
                sup = core.find_supplier(conn, a['supplier_name'])
                if not sup:
                    errors.append('لم أجد المورد "%s" — أضفه من شاشة الموردين أو اختر اسماً موجوداً' % a['supplier_name'])
            if a.get('invoice_no') and not sup:
                errors.append('ربط رقم الفاتورة يحتاج المورد')
            pr = None
            if a.get('purchase_request_no'):
                pr = core.one(conn, 'SELECT * FROM purchase_requests WHERE norm(no)=?', (db.norm(a['purchase_request_no']),))
                if not pr:
                    errors.append('طلب الشراء غير موجود')
            body_lines, rows, total = [], [], 0.0
            for ln in a.get('lines') or []:
                it, err = self._find_item(conn, ln.get('part_no'))
                if err:
                    errors.append(err)
                    continue
                try:
                    qty, cost = float(ln.get('qty')), float(ln.get('unit_cost'))
                except (TypeError, ValueError):
                    errors.append('الكمية أو السعر غير صحيح للصنف %s' % it['part_no'])
                    continue
                if qty <= 0 or cost < 0:
                    errors.append('الكمية أو السعر غير صحيح للصنف %s' % it['part_no'])
                    continue
                body_lines.append({'item_id': it['id'], 'qty': qty, 'unit_cost': cost})
                rows.append([it['part_no'], it['name'], fq(qty) + ' ' + it['unit'], cost, qty * cost, fq(it['qty'])])
                total += qty * cost
            if not body_lines and not errors:
                errors.append('لا توجد أصناف')
        if errors:
            return {'ok': False, 'errors': errors}
        body = {'type': 'IN', 'supplier_id': sup['id'] if sup else None, 'invoice_no': a.get('invoice_no') or '',
                'invoice_date': a.get('invoice_date') or '', 'pr_id': pr['id'] if pr else None, 'notes': a.get('notes') or '',
                'lines': body_lines}
        header = [['المورد', sup['name'] if sup else '—'], ['رقم الفاتورة', a.get('invoice_no') or '—']]
        if pr:
            header.append(['طلب الشراء', pr['no']])
        return self._action('receipt', 'سند إدخال مواد', '/api/vouchers', body, header,
                            ['رقم القطعة', 'الصنف', 'الكمية', 'سعر الوحدة', 'الإجمالي', 'الرصيد الحالي'], rows, total, '#/vouchers/')

    def t_prepare_purchase_request(self, a):
        self._guard()
        with db.read() as conn:
            errors, lines, rows = [], [], []
            for ln in a.get('lines') or []:
                try:
                    qty = float(ln.get('qty'))
                except (TypeError, ValueError):
                    qty = 0
                if qty <= 0:
                    errors.append('كمية غير صحيحة')
                    continue
                it = None
                if ln.get('part_no'):
                    it, err = self._find_item(conn, ln.get('part_no'))
                    if err and not ln.get('description'):
                        errors.append(err)
                        continue
                if it:
                    lines.append({'item_id': it['id'], 'qty': qty, 'est_price': ln.get('est_price') or it['last_cost'] or it['avg_cost']})
                    rows.append([it['part_no'], it['name'], fq(qty) + ' ' + it['unit'], fq(it['qty'])])
                else:
                    lines.append({'part_no': ln.get('part_no') or '', 'description': ln.get('description') or '', 'qty': qty,
                                  'est_price': ln.get('est_price') or 0})
                    rows.append([ln.get('part_no') or '—', ln.get('description') or '', fq(qty), 'صنف جديد'])
            m = None
            if a.get('machine_code'):
                m, err = self._find_machine(conn, a['machine_code'])
                if err:
                    errors.append(err)
        if errors or not lines:
            return {'ok': False, 'errors': errors or ['لا توجد أصناف']}
        body = {'machine_id': m['id'] if m else None, 'priority': a.get('priority') or 'normal', 'notes': a.get('notes') or '',
                'requested_by': self.user['full_name'], 'lines': lines}
        return self._action('pr', 'طلب شراء', '/api/prs', body,
                            [['الآلية', m['code'] if m else '—'], ['الأولوية', core.PRIORITIES.get(body['priority'], 'عادي')]],
                            ['رقم القطعة', 'الصنف', 'الكمية', 'الرصيد الحالي'], rows, None, '#/prs/')

    def _post(self, url, body, headers, timeout):
        if self.caller:
            return self.caller(url, body, headers)
        req = urllib.request.Request(url, data=json.dumps(body).encode('utf-8'), headers=headers, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            detail = e.read().decode('utf-8', 'replace')[:800]
            try:
                j = json.loads(detail)
                msg = (j.get('error') or {}).get('message') if isinstance(j.get('error'), dict) else (j.get('error') or j.get('message'))
            except Exception:
                msg = detail
            low = str(msg or detail or '').lower()
            if 'generativelanguage' in url:
                if e.code == 429 or 'resource_exhausted' in low or 'quota' in low:
                    raise AppError('انتهى الحد المجاني لـ Gemini مؤقتاً (عدد الطلبات في الدقيقة أو في اليوم). انتظر دقيقة ثم أعد السؤال؛ وإذا تكررت الرسالة فقد انتهى حد اليوم، ويتجدد يومياً قرابة الساعة 10–11 صباحاً بتوقيت الأردن.')
                if 'api key not valid' in low or 'api_key_invalid' in low or 'api key expired' in low:
                    raise AppError('مفتاح Gemini غير صحيح أو منتهٍ. انسخه من جديد من aistudio.google.com وضعه في الإعدادات.')
                if 'location is not supported' in low or 'user location' in low:
                    raise AppError('خدمة Gemini المجانية غير متاحة من موقع اتصال الإنترنت الحالي.')
            if 'memory' in str(msg or '').lower() and 'anthropic' not in url:
                raise AppError('ذاكرة الكمبيوتر لا تكفي لهذا النموذج المحلي. استخدم نموذجاً أصغر مثل qwen3.5:4b أو qwen3.5:2b.')
            if 'workspace' in str(msg or '').lower():
                raise AppError('مفتاح API غير مرتبط بـ Workspace. أنشئ مفتاحاً جديداً من platform.claude.com واختر Workspace عند إنشائه، ثم ضعه في الإعدادات.')
            if e.code in (401, 403):
                raise AppError('مفتاح API غير صحيح أو لا يملك صلاحية (%s)' % e.code)
            if e.code == 404:
                raise AppError('النموذج أو العنوان غير موجود — راجع اسم النموذج وعنوان الخادم في الإعدادات. %s' % (msg or ''))
            if e.code == 429:
                raise AppError('تم تجاوز حد الاستخدام لدى مزود الخدمة، حاول بعد قليل')
            raise AppError('خطأ من خدمة الذكاء الاصطناعي (%s): %s' % (e.code, msg))
        except (urllib.error.URLError, socket.timeout, ConnectionError) as e:
            reason = getattr(e, 'reason', e)
            raise AppError('تعذر الاتصال بخدمة الذكاء الاصطناعي. تأكد من الاتصال بالإنترنت (أو من تشغيل Ollama إن كان محلياً). التفاصيل: %s' % reason)

    def chat(self, history):
        provider = self.settings.get('ai_provider') or 'none'
        if provider == 'none':
            raise AppError('المساعد الذكي «عيد» غير مفعّل. يفعّله المبرمج من: الإعدادات ← المساعد الذكي «عيد».')
        msgs = []
        for m in history or []:
            role = m.get('role')
            content = str(m.get('content') or '').strip()
            if role not in ('user', 'assistant') or not content:
                continue
            if msgs and msgs[-1]['role'] == role:
                msgs[-1]['content'] += '\n' + content
            else:
                msgs.append({'role': role, 'content': content[:8000]})
        while msgs and msgs[0]['role'] != 'user':
            msgs.pop(0)
        if not msgs or msgs[-1]['role'] != 'user':
            raise AppError('اكتب سؤالك')
        msgs = msgs[-20:]
        while msgs and msgs[0]['role'] != 'user':
            msgs.pop(0)
        if provider == 'anthropic':
            sp = system_prompt(self.user, self.settings)
            if self.lang == 'en':
                sp += '\nThe user interface is in English: reply in clear professional English (keep part numbers and machine codes as they are).'
            reply = self._loop_anthropic(sp, msgs)
        elif provider == 'gemini':
            sp = system_prompt(self.user, self.settings)
            if self.lang == 'en':
                sp += '\nThe user interface is in English: reply in clear professional English (keep part numbers and machine codes as they are).'
            reply = self._loop_gemini(sp, msgs)
        else:
            # a local model on an ordinary PC: fixed instructions (cached by Ollama between questions) and a short history
            msgs = [dict(m, content=m['content'][:LOCAL_MSG_CHARS]) for m in msgs[-LOCAL_HISTORY:]]
            while msgs and msgs[0]['role'] != 'user':
                msgs.pop(0)
            msgs[-1]['content'] = '[%s]\n%s' % (context_line(self.user, self.settings, self.lang), msgs[-1]['content'])
            reply = self._loop_openai(system_prompt(self.user, self.settings, local=True), msgs)
        reply = re.sub(r'<think>.*?</think>', '', reply or '', flags=re.S).strip()
        return {'reply': reply or 'تم.', 'actions': self.actions}

    def _loop_anthropic(self, sp, msgs):
        key = (self.settings.get('ai_api_key') or '').strip()
        if not key:
            raise AppError('أدخل مفتاح Claude API في الإعدادات ← المساعد الذكي «عيد»')
        model = (self.settings.get('ai_model') or '').strip() or 'claude-sonnet-5-5'
        tools = [{'name': t['name'], 'description': t['description'], 'input_schema': t['parameters']} for t in tools_for(self.user)]
        conv = [dict(m) for m in msgs]
        headers = {'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'}
        for _ in range(MAX_STEPS):
            # current Claude models think before answering, and the thinking counts toward max_tokens: leave room for both
            resp = self._post('https://api.anthropic.com/v1/messages',
                              {'model': model, 'max_tokens': 16000, 'system': sp, 'messages': conv, 'tools': tools}, headers, 300)
            content = resp.get('content') or []
            conv.append({'role': 'assistant', 'content': content})   # thinking blocks go back unchanged (required with tools)
            uses = [b for b in content if b.get('type') == 'tool_use']
            text = ''.join(b.get('text', '') for b in content if b.get('type') == 'text')
            if resp.get('stop_reason') == 'max_tokens':
                if text.strip() and not uses:
                    return text
                raise AppError('السؤال احتاج تفكيراً أطول من الحد المسموح. اسأل بصيغة أبسط أو قسّمه إلى أسئلة أصغر.')
            if not uses:
                return text
            results = []
            for u in uses:
                out = self.run_tool(u.get('name'), u.get('input') or {})
                results.append({'type': 'tool_result', 'tool_use_id': u.get('id'),
                                'content': json.dumps(out, ensure_ascii=False, default=str)[:24000]})
            conv.append({'role': 'user', 'content': results})
        return 'توقفت بعد عدة خطوات دون إجابة نهائية. حاول صياغة السؤال بشكل أبسط.'

    def local_tools(self):
        return [{'type': 'function', 'function': {'name': t['name'], 'description': t['description'], 'parameters': t['parameters']}}
                for t in tools_for(self.user)]

    def _loop_openai(self, sp, msgs):
        model = (self.settings.get('ai_model') or '').strip()
        if not model:
            raise AppError('حدد اسم النموذج المحلي في الإعدادات (مثال: qwen3.5:4b)')
        url, native = local_endpoint(self.settings)
        headers = {'Content-Type': 'application/json'}
        key = (self.settings.get('ai_api_key') or '').strip()
        if key:
            headers['Authorization'] = 'Bearer ' + key

        def body(conv, tools):
            if native:
                return {'model': model, 'messages': conv, 'tools': tools, 'stream': False, 'think': False, 'keep_alive': LOCAL_KEEP_ALIVE,
                        'options': {'num_ctx': LOCAL_CONTEXT, 'temperature': 0.2, 'num_predict': LOCAL_MAX_OUTPUT}}
            return {'model': model, 'messages': conv, 'tools': tools, 'temperature': 0.2, 'stream': False, 'max_tokens': LOCAL_MAX_OUTPUT}
        return self._oai_loop(url, headers, body, sp, msgs, LOCAL_MAX_STEPS, LOCAL_RESULT_CHARS, 600, native,
                              'استجابة غير متوقعة من الخادم المحلي')

    def _loop_gemini(self, sp, msgs):
        key = (self.settings.get('ai_api_key') or '').strip()
        if not key:
            raise AppError('أدخل مفتاح Gemini في الإعدادات ← المساعد الذكي «عيد» (مفتاح مجاني من aistudio.google.com)')
        model = (self.settings.get('ai_model') or '').strip()
        if not model.startswith(('gemini', 'gemma')):
            model = GEMINI_MODEL      # e.g. a local model name left in the field from before
        headers = {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key}

        def body(conv, tools):    # Gemini's own defaults for temperature and thinking (lowering them can hurt Gemini 3 models)
            return {'model': model, 'messages': conv, 'tools': tools, 'stream': False, 'max_tokens': 8192}
        return self._oai_loop(GEMINI_URL, headers, body, sp, msgs, MAX_STEPS, 16000, 120, False,
                              'استجابة غير متوقعة من Gemini')

    def _oai_loop(self, url, headers, make_body, sp, msgs, steps, result_chars, timeout, native, unexpected):
        tools = self.local_tools()
        conv = [{'role': 'system', 'content': sp}] + [dict(m) for m in msgs]
        for _ in range(steps):
            resp = self._post(url, make_body(conv, tools), headers, timeout)
            try:
                msg = resp['message'] if native else resp['choices'][0]['message']
            except (KeyError, IndexError, TypeError):
                raise AppError(unexpected)
            calls = msg.get('tool_calls') or []
            entry = {'role': 'assistant', 'content': msg.get('content') or ''}
            if calls:
                entry['tool_calls'] = calls          # passed back as received (Gemini keeps its thought signatures in them)
            conv.append(entry)
            if not calls:
                return msg.get('content') or ''
            for c in calls:
                fn = c.get('function') or {}
                args = fn.get('arguments') or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args or '{}')
                    except ValueError:
                        args = {}
                out = self.run_tool(fn.get('name'), args)
                res = {'role': 'tool', 'content': json.dumps(out, ensure_ascii=False, default=str)[:result_chars]}
                if native:
                    res['tool_name'] = fn.get('name') or ''
                else:
                    res.update({'tool_call_id': c.get('id') or '', 'name': fn.get('name') or ''})
                conv.append(res)
        return 'توقفت بعد عدة خطوات دون إجابة نهائية. حاول صياغة السؤال بشكل أبسط.'


def local_endpoint(settings):
    """Ollama (port 11434) is used through its own API, which sets the context size and turns thinking off —
    both needed on an ordinary PC. Other local servers (LM Studio…) use the OpenAI format."""
    base = (settings.get('ai_base_url') or 'http://localhost:11434/v1').strip().rstrip('/')
    parts = urllib.parse.urlsplit(base)
    native = parts.port == 11434 or 'ollama' in (parts.hostname or '')
    return (('%s://%s/api/chat' % (parts.scheme or 'http', parts.netloc)) if native else base + '/chat/completions'), native


def warm_up(settings, caller=None, attempts=6, wait=20):
    """Ollama only: load the model and Eid's fixed instructions + tools into memory in the background (at start-up and
    after the settings are saved), so a question only waits for itself. Errors are ignored: the question reports them."""
    if (settings.get('ai_provider') or 'none') != 'openai' or not (settings.get('ai_model') or '').strip():
        return None
    url, native = local_endpoint(settings)
    if not native:
        return None
    user = {'id': 0, 'role': 'developer', 'full_name': ''}
    a = Agent(user, settings, caller=caller)
    body = {'model': settings['ai_model'].strip(), 'stream': False, 'think': False, 'keep_alive': LOCAL_KEEP_ALIVE,
            'messages': [{'role': 'system', 'content': system_prompt(user, settings, local=True)}, {'role': 'user', 'content': '.'}],
            'tools': a.local_tools(), 'options': {'num_ctx': LOCAL_CONTEXT, 'temperature': 0.2, 'num_predict': 1}}

    def go():
        for i in range(attempts):
            try:
                a._post(url, body, {'Content-Type': 'application/json'}, 900)
                return
            except AppError as e:
                if 'تعذر الاتصال' not in str(e):      # Ollama answered with an error: retrying will not help
                    return
            except Exception:
                return
            time.sleep(wait)
    th = threading.Thread(target=go, daemon=True)
    th.start()
    return th



# ---------------------------------------------------------------- هل «عيد» يستطيع الوصول إلى خدمته الآن؟
_NET = {'key': None, 'at': 0.0, 'res': None}
_NET_LOCK = threading.Lock()
CLOUD_HOSTS = {'anthropic': 'api.anthropic.com', 'gemini': 'generativelanguage.googleapis.com'}


def _reachable(host, port, timeout=3.0):
    try:
        socket.create_connection((host, port), timeout=timeout).close()
        return True
    except (OSError, socket.timeout):
        return False


def net_status(settings, max_age=30):
    """Cloud providers: can this computer reach the internet service (directly or through the system proxy)?
    Local model: is the local server (Ollama / LM Studio) running? Cached for a few seconds; never raises."""
    provider = settings.get('ai_provider') or 'none'
    out = {'provider': provider, 'enabled': provider != 'none', 'local': provider == 'openai', 'online': None, 'local_up': None}
    if provider == 'none':
        return out
    if provider == 'openai':
        url = local_endpoint(settings)[0]
        parts = urllib.parse.urlsplit(url)
        target = (parts.hostname or 'localhost', parts.port or (443 if parts.scheme == 'https' else 80))
    else:
        target = None
        try:
            px = urllib.request.getproxies().get('https') or ''
        except Exception:
            px = ''
        if px:
            pp = urllib.parse.urlsplit(px if '://' in px else 'http://' + px)
            if pp.hostname:
                target = (pp.hostname, pp.port or 8080)
        target = target or (CLOUD_HOSTS.get(provider, 'api.anthropic.com'), 443)
    key = (provider, target)
    now = time.time()
    with _NET_LOCK:
        if _NET['key'] == key and now - _NET['at'] < max_age:
            res = _NET['res']
        else:
            res = None
    if res is None:
        res = _reachable(*target)
        with _NET_LOCK:
            _NET.update(key=key, at=time.time(), res=res)
    if provider == 'openai':
        out['local_up'] = res
    else:
        out['online'] = res
    return out
