# -*- coding: utf-8 -*-
"""الخادم المحلي: واجهة برمجية JSON + ملفات الواجهة"""
import base64
import datetime
import gzip
import hashlib
import http.cookies
import json
import os
import re
import secrets
import sqlite3
import tempfile
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, quote, urlparse

from . import agent, backup, health, ux, comp, fleet, fleetxlsx, getools, notify, replica, selfupdate, tires, tyreflow, config, core, db, demo, extra, importer, oils, pm, integrity, readiness, reports, scanner, sosimport, training, units, xlsx
from .core import AppError, int_or_none, text

ROUTES = []
COOKIE = 'wms_sid'
DEVICE_COOKIE = 'wms_device'
DEVICE_FREE = {'/api/login', '/api/logout', '/api/setup', '/api/me/password', '/api/ai/chat', '/api/export',
               '/api/dev/recover', '/api/devices/register', '/api/notify/me', '/api/notify/me/reset', '/api/notify/me/test',
               '/api/pm/meters', '/api/oils/entries', '/api/oils/none', '/api/fleet/day', '/api/fleet/wo',
               '/api/shift-notes', '/api/shift-notes/ack', '/api/me/prefs/dash_widgets', '/api/me/prefs/tours'}  # العدادات ونموذج الزيوت مسموحة من أي جهاز (الهاتف)؛ الصرف والاعتماد من الجهاز المعتمد فقط
STOCK_PREFIX = ('/api/vouchers', '/api/units', '/api/stocktakes', '/api/import', '/api/repairs', '/api/tyres')
MIME = {'.html': 'text/html; charset=utf-8', '.js': 'application/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
        '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.ico': 'image/x-icon',
        '.json': 'application/json; charset=utf-8', '.webp': 'image/webp', '.gif': 'image/gif', '.pdf': 'application/pdf',
        '.txt': 'text/plain; charset=utf-8', '.woff2': 'font/woff2', '.webmanifest': 'application/manifest+json'}
SECURITY_HEADERS = (
    ('X-Frame-Options', 'DENY'),
    ('Referrer-Policy', 'same-origin'),
    ('X-Content-Type-Options', 'nosniff'),
    ('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; media-src 'self' blob:; "
                                "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"),
)
ATTACH_EXT = {'.pdf', '.jpg', '.jpeg', '.png', '.gif', '.webp', '.xlsx', '.xls', '.docx', '.doc', '.csv', '.txt', '.heic'}
ATTACH_ENTITIES = {'sos': 'oil_samples', 'voucher': 'vouchers', 'pr': 'purchase_requests', 'invoice': 'invoices', 'unit': 'units', 'wc': 'work_completions'}
XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
ITEM_READ = ('items_view', 'issue_create', 'receipt_create', 'return_create', 'adjust_create', 'pr_create', 'stocktake')
MACH_READ = ('machines_view', 'issue_create', 'return_create', 'wo_view', 'wo_manage', 'pr_create', 'reports')
EMP_READ = ('master_data', 'issue_create', 'return_create', 'wo_manage', 'reports')
SUP_READ = ('master_data', 'receipt_create', 'invoices_view', 'invoices_manage', 'pr_create', 'pr_view', 'reports', 'units_manage')
PR_READ = ('pr_view', 'pr_create', 'pr_approve', 'receipt_create')
INV_READ = ('invoices_view', 'invoices_manage', 'payments')
ST_READ = ('stocktake', 'stocktake_approve')
ATT_VIEW = {'voucher': ('vouchers_view', 'issue_create', 'receipt_create', 'return_create'), 'pr': ('pr_view', 'pr_create', 'pr_approve'),
            'invoice': INV_READ, 'unit': ('units_view', 'units_manage'), 'wc': ('units_view', 'units_manage'), 'sos': ('machines_view', 'wo_view', 'wo_manage', 'machines_manage')}
ATT_EDIT = {'voucher': ('issue_create', 'receipt_create', 'return_create', 'vouchers_cancel'), 'pr': ('pr_create', 'pr_approve'),
            'invoice': ('invoices_manage',), 'unit': ('units_manage',), 'wc': ('units_manage',), 'sos': ('wo_manage', 'machines_manage')}


def log_error(msg):
    try:
        with open(config.LOG_PATH, 'a', encoding='utf-8') as f:
            f.write('[%s] %s\n' % (datetime.datetime.now().isoformat(timespec='seconds'), msg))
    except Exception:
        pass


def route(method, pattern, perm='auth'):
    rx = re.compile('^' + re.sub(r':(\w+)', r'(?P<\1>[^/]+)', pattern) + '$')

    def deco(fn):
        ROUTES.append((method, rx, perm, fn))
        return fn
    return deco


class FileResponse:
    def __init__(self, data, filename, mime, inline=False):
        self.data, self.filename, self.mime, self.inline = data, filename, mime, inline


class Ctx:
    def __init__(self, handler, user, params, query, body):
        self.handler, self.user, self.params, self.query, self.body = handler, user, params, query, body
        self.headers = []
        self.status = 200

    def pid(self, key='id'):
        v = int_or_none(self.params.get(key))
        if not v:
            raise AppError('معرّف غير صحيح', 404)
        return v

    def set_cookie(self, token, max_age=None):
        age = config.SESSION_DAYS * 86400 if max_age is None else max_age
        self.headers.append(('Set-Cookie', '%s=%s; Path=/; HttpOnly; SameSite=Lax; Max-Age=%d%s' % (COOKIE, token, age, '; Secure' if config.HTTPS else '')))


def localize_en(obj):
    """الواجهة الإنجليزية: إظهار الاسم الإنجليزي للأصناف والفئات في الجداول والتقارير (عند توفره)"""
    if not isinstance(obj, (dict, list)):
        return obj
    try:
        with db.read() as conn:
            names = {r['part_no']: r['name_en'] for r in db.all_rows(conn, "SELECT part_no, name_en FROM items WHERE COALESCE(name_en,'')<>''")}
            cats = {r['name']: r['name_en'] for r in db.all_rows(conn, "SELECT name, name_en FROM categories WHERE COALESCE(name_en,'')<>''")}
    except Exception:
        return obj

    def walk(o):
        if isinstance(o, list):
            for x in o:
                walk(x)
        elif isinstance(o, dict):
            if 'part_no' in o and 'name_en' not in o:
                en = names.get(o.get('part_no'))
                if en:
                    for k in ('name', 'item_name'):
                        if isinstance(o.get(k), str):
                            o[k] = en
            if isinstance(o.get('category'), str) and 'category_en' not in o and o['category'] in cats:
                o['category'] = cats[o['category']]
            for v in o.values():
                if isinstance(v, (list, dict)):
                    walk(v)
    walk(obj)
    return obj


class Handler(BaseHTTPRequestHandler):
    server_version = 'WMS/' + config.VERSION
    sys_version = ''

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        self._handle('GET')

    def do_POST(self):
        self._handle('POST')

    def do_PUT(self):
        self._handle('PUT')

    def do_DELETE(self):
        self._handle('DELETE')

    def end_headers(self):
        for k, v in SECURITY_HEADERS:
            self.send_header(k, v)
        super().end_headers()

    def _same_origin(self):
        """طلبات التعديل يجب أن تأتي من صفحة النظام نفسها (حماية من صفحات خارجية تستغل جلسة المستخدم)"""
        src = self.headers.get('Origin') or self.headers.get('Referer') or ''
        if not src or src == 'null':
            return not self.headers.get('Origin')      # بدون Origin/Referer: عملاء غير المتصفح (الاختبارات والتحديث)
        return urlparse(src).netloc.lower() == (self.headers.get('Host') or '').lower()

    def _handle(self, method):
        try:
            u = urlparse(self.path)
            if method != 'GET' and u.path.startswith('/api/') and not self._same_origin():
                return self._send_json({'error': 'طلب مرفوض: مصدره ليس صفحة النظام'}, 403)
            if u.path.startswith('/api/'):
                self._api(method, u)
            elif method == 'GET':
                self._static(u.path)
            else:
                self._send_json({'error': 'غير موجود'}, 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            log_error(traceback.format_exc())
            try:
                self._send_json({'error': 'خطأ داخلي'}, 500)
            except Exception:
                pass

    # ------------------------------------------------------------ API
    def _current_user(self):
        c = http.cookies.SimpleCookie()
        try:
            c.load(self.headers.get('Cookie') or '')
        except http.cookies.CookieError:
            return None
        tok = c.get(COOKIE)
        if not tok:
            return None
        with db.read() as conn:
            u = core.session_user(conn, tok.value)
        # فحص مؤشر الاتصال الدوري لا يُعد نشاطاً، حتى لا تبقى الجلسة مفتوحة للأبد على جهاز متروك
        if u and urlparse(self.path).path != '/api/health':
            if u['last_seen'] < (datetime.datetime.now() - datetime.timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M:%S'):
                try:
                    with db.tx() as conn:
                        conn.execute('UPDATE sessions SET last_seen=? WHERE token=?', (core.now_ts(), u['token_key']))
                except Exception:
                    pass
        return u

    def _is_local(self):
        """طلب من نفس الجهاز فعلاً — وليس عبر نفق أو وسيط على نفس الجهاز (Cloudflare Tunnel وغيره)"""
        if self.client_address[0] not in ('127.0.0.1', '::1'):
            return False
        return not any(self.headers.get(h) for h in ('X-Forwarded-For', 'Forwarded', 'X-Real-IP', 'Cf-Connecting-Ip',
                                                     'Cf-Ray', 'True-Client-Ip', 'X-Forwarded-Host'))

    def _device(self):
        """الجهاز الرئيسي (الذي يعمل عليه النظام) معتمد دائماً، وباقي الأجهزة تُعتمد بالتسجيل من الإعدادات"""
        if self._is_local():
            return {'id': 0, 'name': 'الجهاز الرئيسي (الخادم)'}
        c = http.cookies.SimpleCookie()
        try:
            c.load(self.headers.get('Cookie') or '')
        except http.cookies.CookieError:
            return None
        tok = c.get(DEVICE_COOKIE)
        if not tok:
            return None
        h = hashlib.sha256(tok.value.encode()).hexdigest()
        with db.read() as conn:
            d = db.one(conn, 'SELECT id, name, last_seen FROM devices WHERE token_hash=? AND active=1', (h,))
        if d and d['last_seen'] < (datetime.datetime.now() - datetime.timedelta(minutes=30)).strftime('%Y-%m-%d %H:%M:%S'):
            try:
                with db.tx() as conn:
                    conn.execute('UPDATE devices SET last_seen=?, last_ip=? WHERE id=?', (core.now_ts(), self.client_address[0], d['id']))
            except Exception:
                pass
        return d

    def device_mode(self):
        with db.read() as conn:
            return core.get_settings(conn).get('ops_device_mode') or 'all'

    def _read_body(self):
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            n = 0
        if n > config.MAX_BODY:
            raise AppError('حجم البيانات كبير جداً', 413)
        if n <= 0:
            return {}
        raw = self.rfile.read(n)
        try:
            data = json.loads(raw.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            raise AppError('بيانات غير صالحة')
        return data if isinstance(data, dict) else {'_list': data}

    def _api(self, method, u):
        query = {k: v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}
        body = {}
        try:
            if method in ('POST', 'PUT', 'DELETE'):
                body = self._read_body()
        except AppError as e:
            return self._send_json({'error': e.message}, e.status)
        if method in ('POST', 'PUT', 'DELETE') and u.path not in STANDBY_FREE and replica.is_standby():
            return self._send_json({'error': 'هذا جهاز احتياطي للقراءة فقط. العمليات تتم على الجهاز الرئيسي — أو رقِّ هذا الجهاز إلى رئيسي من الإعدادات إذا تعطل الرئيسي.', 'code': 'standby'}, 409)
        for m, rx, perm, fn in ROUTES:
            if m != method:
                continue
            mo = rx.match(u.path)
            if not mo:
                continue
            user = self._current_user() if perm != 'public' else None
            if perm != 'public':
                if not user:
                    return self._send_json({'error': 'انتهت الجلسة، سجّل الدخول من جديد'}, 401)
                if perm == 'admin' and user['role'] not in core.SUPER:
                    return self._send_json({'error': 'هذه العملية لمدير النظام فقط'}, 403)
                if perm == 'developer' and user['role'] != 'developer':
                    return self._send_json({'error': 'هذه العملية خاصة بالمبرمج (مخطط النظام) فقط'}, 403)
                if perm not in ('auth', 'admin', 'developer'):
                    perms = perm if isinstance(perm, tuple) else (perm,)
                    if not core.has(user, *perms):
                        return self._send_json({'error': 'ليست لديك صلاحية: %s' % ' أو '.join(
                            core.PERMS[p][1] for p in perms if p in core.PERMS)}, 403)
            if method in ('POST', 'PUT', 'DELETE') and user and user['role'] != 'developer' and u.path not in DEVICE_FREE and not config.TRAINING:
                mode = self.device_mode()
                if (mode == 'all' or (mode == 'stock' and u.path.startswith(STOCK_PREFIX))) and not self._device():
                    return self._send_json({'error': 'هذا الجهاز مخصص للمتابعة فقط. تتم العمليات من جهاز المستودع المعتمد.'}, 403)
            if method in ('POST', 'PUT', 'DELETE') and self.headers.get('Content-Length') not in (None, '0') \
                    and 'application/json' not in (self.headers.get('Content-Type') or ''):
                return self._send_json({'error': 'نوع المحتوى غير مدعوم'}, 415)
            ctx = Ctx(self, user, mo.groupdict(), query, body)
            try:
                result = fn(ctx)
            except AppError as e:
                return self._send_json(dict({'error': e.message}, **({'code': e.code} if getattr(e, 'code', '') else {})), e.status, ctx.headers)
            except sqlite3.IntegrityError as e:
                log_error(traceback.format_exc())
                return self._send_json({'error': 'تعارض في البيانات (قد يكون السجل مكرراً): %s' % e}, 400)
            except sqlite3.OperationalError:
                ref = secrets.token_hex(3)
                log_error('[ref %s] %s' % (ref, traceback.format_exc()))
                return self._send_json({'error': 'قاعدة البيانات مشغولة أو حدث خطأ. أعد المحاولة بعد لحظات (المرجع %s)' % ref}, 503)
            except Exception:
                ref = secrets.token_hex(3)
                log_error('[ref %s] %s' % (ref, traceback.format_exc()))
                return self._send_json({'error': 'خطأ داخلي في النظام (المرجع %s في سجل الأخطاء)' % ref}, 500)
            if isinstance(result, FileResponse):
                return self._send_file(result, ctx.headers)
            if result is None:
                result = {'ok': True}
            if user and not core.has(user, 'costs_view'):
                result = core.strip_money(result)
            if method == 'GET' and self.headers.get('X-Lang') == 'en':
                result = localize_en(result)
            return self._send_json(result, ctx.status, ctx.headers)
        return self._send_json({'error': 'المسار غير موجود'}, 404)

    def _send_json(self, obj, status=200, headers=()):
        data = json.dumps(obj, ensure_ascii=False, default=str).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _send_file(self, fr, headers=()):
        self.send_response(200)
        self.send_header('Content-Type', fr.mime)
        self.send_header('Content-Length', str(len(fr.data)))
        safe = re.sub(r'[^A-Za-z0-9._-]', '_', fr.filename) or 'file'
        disp = 'inline' if fr.inline else 'attachment'
        self.send_header('Content-Disposition', "%s; filename=\"%s\"; filename*=UTF-8''%s" % (disp, safe, quote(fr.filename)))
        self.send_header('Cache-Control', 'no-store')
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(fr.data)

    # ------------------------------------------------------------ الملفات الثابتة
    def _static(self, path):
        if path == '/logo.png':
            path = '/img/logo.png'
            custom = logo_path()
            if custom:
                with open(custom, 'rb') as f:
                    data = f.read()
                self.send_response(200)
                self.send_header('Content-Type', MIME.get(os.path.splitext(custom)[1].lower(), 'image/png'))
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Cache-Control', 'no-cache')
                self.end_headers()
                self.wfile.write(data)
                return
        if path in ('', '/'):
            path = '/index.html'
        rel = os.path.normpath(path.lstrip('/'))
        if rel.startswith('..') or os.path.isabs(rel):
            return self._send_json({'error': 'غير موجود'}, 404)
        full = os.path.join(config.STATIC_DIR, rel)
        if not os.path.isfile(full):
            return self._send_json({'error': 'غير موجود'}, 404)
        ext = os.path.splitext(full)[1].lower()
        gz = ext in GZIP_EXT and 'gzip' in (self.headers.get('Accept-Encoding') or '').lower()
        data, etag = static_body(full, gz, rel.replace(os.sep, '/') == 'sw.js')
        inm = self.headers.get('If-None-Match') or ''
        if etag in [t.strip() for t in inm.split(',')]:
            self.send_response(304)          # الملف لم يتغير: لا حاجة لإعادة تنزيله (يوفّر البيانات على Starlink و VPN)
            self.send_header('ETag', etag)
            self.send_header('Cache-Control', 'no-cache')
            self.send_header('Vary', 'Accept-Encoding')
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', MIME.get(ext, 'application/octet-stream'))
        self.send_header('Content-Length', str(len(data)))
        if gz:
            self.send_header('Content-Encoding', 'gzip')
        self.send_header('Vary', 'Accept-Encoding')
        self.send_header('ETag', etag)
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        self.wfile.write(data)


LOGO_EXT = ('.png', '.jpg', '.jpeg', '.webp')
GZIP_EXT = {'.html', '.js', '.css', '.json', '.svg', '.txt', '.webmanifest'}
_STATIC_CACHE = {}


def static_body(full, gz, is_sw=False):
    """محتوى الملف الثابت (مضغوطاً عند الطلب) مع ETag، ويُحفظ في الذاكرة حتى يتغير الملف.
    عامل الخدمة sw.js يُكتب فيه رقم البناء الحالي حتى يُحدَّث التخزين المؤقت على الهواتف مع كل إصدار."""
    st = os.stat(full)
    key = (full, gz)
    hit = _STATIC_CACHE.get(key)
    if hit and hit[0] == (st.st_mtime_ns, st.st_size, config.VERSION):
        return hit[1], hit[2]
    with open(full, 'rb') as f:
        raw = f.read()
    if is_sw:
        raw = raw.replace(b'__BUILD__', config.VERSION.encode('ascii'))
    etag = '"%s%s"' % (hashlib.sha1(raw).hexdigest()[:20], '-gz' if gz else '')
    data = gzip.compress(raw, 6, mtime=0) if gz else raw
    _STATIC_CACHE[key] = ((st.st_mtime_ns, st.st_size, config.VERSION), data, etag)
    return data, etag


def logo_path():
    for ext in LOGO_EXT:
        p = os.path.join(config.DATA_DIR, 'logo' + ext)
        if os.path.isfile(p):
            return p
    return None


def work_sites(conn):
    """الخامات / مواقع العمل: القائمة المعرّفة في الإعدادات ثم أي موقع آخر مسجل على الآليات"""
    s = core.get_settings(conn)
    out = [x.strip() for x in (s.get('work_sites') or '').split('\n') if x.strip()]
    for r in db.all_rows(conn, "SELECT DISTINCT site FROM machines WHERE site<>'' ORDER BY site"):
        if r['site'] not in out:
            out.append(r['site'])
    return out


DEFAULT_PR_SIGNERS = [{'t': 'مدير المشروع', 'n': 'م. محمود الموالي'}, {'t': 'المستودع', 'n': ''},
                      {'t': 'مدير الصيانة', 'n': 'م. حمزة الطراونة'}, {'t': 'رئيس القسم', 'n': 'م. معتصم السحيمات'}]
DEFAULT_SIGNERS = [{'t': 'أمين المستودع', 'n': '{user}'}, {'t': 'رئيس قسم الصيانة', 'n': ''},
                   {'t': 'مدير الصيانة', 'n': 'م. حمزة الطراونة'}, {'t': 'مدير المشروع', 'n': 'م. محمود الموالي'}]


def voucher_signers(s):
    try:
        v = json.loads(s.get('voucher_signers') or 'null')
    except ValueError:
        v = None
    return v if isinstance(v, list) and v else DEFAULT_SIGNERS


def pr_signers(s):
    try:
        v = json.loads(s.get('pr_signers') or 'null')
    except ValueError:
        v = None
    return v if isinstance(v, list) and v else DEFAULT_PR_SIGNERS


def public_settings(conn):
    s = core.get_settings(conn)
    return {'voucher_signers': voucher_signers(s), 'pr_signers': pr_signers(s),
            'pr_defaults': {'confirm_to': s.get('pr_confirm_to', 'Eng. Osama'), 'maint_manager': s.get('pr_maint_manager', 'Eng. Motasem / Eng. Hamzah'),
                            'dept': s.get('pr_dept', 'MAINTENANCE'), 'site': s.get('pr_site', 'AL-HASA')},
            'pr_dir': s.get('pr_dir', ''), 'archive_dir': s.get('archive_dir', ''), 'scanner_ready': scanner.available(), 'scanner_name': s.get('scanner_name', ''),
            'scanner_device': s.get('scanner_device', ''), 'scanner_dpi': s.get('scanner_dpi') or '200', 'scanner_color': s.get('scanner_color') or 'color',
            'scanner_mode': s.get('scanner_mode') or 'direct', 'scanner_copy': s.get('scanner_copy', '1') != '0', 'scanner_copy_dir': s.get('scanner_copy_dir', ''),
            'scanner_copy_default': '',
            'company_name': s.get('company_name', ''), 'company_name_en': s.get('company_name_en', ''),
            'project_name': s.get('project_name', ''),
            'company_info': s.get('company_info', ''), 'currency': s.get('currency', ''),
            'currency_decimals': int(s.get('currency_decimals') or 3), 'tax_rate': float(s.get('tax_rate') or 0),
            'payment_terms': int(float(s.get('payment_terms') or 30)), 'ai_enabled': (s.get('ai_provider') or 'none') != 'none', 'ai_local': (s.get('ai_provider') or 'none') == 'openai',
            'version': config.VERSION, 'lan_url': config.LAN_URL, 'developer': config.DEVELOPER,
            'admins_manage_users': s.get('admins_manage_users', '1') != '0',
            'work_sites': [x for x in (s.get('work_sites') or '').split('\n') if x.strip()],
            # أسماء تُخفى من المطبوعات وملفات Excel (اسم المبرمج لا يظهر في المطبوعات)
            'print_mask': sorted({n for n in [config.DEVELOPER, getattr(config, 'DEVELOPER_AR', '')] +
                                  [r['full_name'] for r in db.all_rows(conn, "SELECT full_name FROM users WHERE role='developer'")]
                                  if n and len(n.strip()) >= 3}, key=len, reverse=True)}


# ================================================================ الجلسة والإعداد
@route('GET', '/api/status', 'public')
def r_status(ctx):
    with db.read() as conn:
        n = db.scalar(conn, 'SELECT COUNT(*) FROM users')
        s = public_settings(conn)
    return {'setup_needed': n == 0, 'company_name': s['company_name'], 'company_name_en': s['company_name_en'],
            'project_name': s['project_name'], 'version': config.VERSION, 'developer': config.DEVELOPER,
            'training': config.TRAINING, 'training_roles': training.roles() if config.TRAINING and n else []}


@route('POST', '/api/setup', 'public')
def r_setup(ctx):
    if not ctx.handler._is_local():
        raise AppError('الإعداد الأول يتم من الجهاز الذي يعمل عليه النظام فقط', 403)
    with db.tx() as conn:
        if db.scalar(conn, 'SELECT COUNT(*) FROM users'):
            raise AppError('تم إعداد النظام مسبقاً')
        uid, recovery_key = core.setup_system(conn, ctx.body)
        dev = db.one(conn, 'SELECT * FROM users WHERE id=?', (uid,))
        if ctx.body.get('demo') or config.TRAINING:      # نسخة التدريب: البيانات التجريبية دائماً
            demo.load(conn, dev)
        if config.TRAINING:
            training.create_accounts(conn, dev)
        integrity.seal(conn, dev)
        core.audit(conn, dev, 'setup', 'system', None, 'إعداد النظام' + (' مع بيانات تجريبية' if ctx.body.get('demo') or config.TRAINING else ''))
    if config.TRAINING:
        training.save_base()                             # نقطة البداية لإعادة الضبط (قبل أي جلسة)
    with db.tx() as conn:
        token = core.create_session(conn, uid)
    ctx.set_cookie(token)
    return {'ok': True, 'recovery_key': recovery_key}


@route('POST', '/api/training/login', 'public')
def r_training_login(ctx):
    """نسخة التدريب: دخول ببطاقة الدور، لحسابات التدريب فقط"""
    with db.tx() as conn:
        u, token = training.login(conn, core.text(ctx.body.get('role'), 40))
    ctx.set_cookie(token)
    return {'user': core.public_user(u)}


@route('POST', '/api/training/reset', 'admin')
def r_training_reset(ctx):
    return training.reset(ctx.user)


@route('POST', '/api/dev/recover', 'public')
def r_dev_recover(ctx):
    time.sleep(1.0)
    with db.tx() as conn:
        core.recover_developer(conn, ctx.body.get('username'), ctx.body.get('recovery_key'), ctx.body.get('new_password'))
    return {'ok': True}


@route('GET', '/api/dev/fingerprint', 'developer')
def r_fingerprint(ctx):
    integrity.check()
    with db.read() as conn:
        return integrity.info(conn)


@route('POST', '/api/dev/fingerprint', 'developer')
def r_fingerprint_seal(ctx):
    with db.tx() as conn:
        rec = integrity.seal(conn, ctx.user)
        core.audit(conn, ctx.user, 'seal', 'system', None, 'اعتماد بصمة ملفات البرنامج')
    return {'digest': rec['digest']}


@route('POST', '/api/login', 'public')
def r_login(ctx):
    username = text(ctx.body.get('username'), 40)
    password = ctx.body.get('password') or ''
    ip = ctx.handler.client_address[0]
    with db.read() as conn:
        mins = core.login_locked(conn, username, ip)
    if mins:
        raise AppError('تم إيقاف الدخول مؤقتاً بسبب محاولات خاطئة متكررة. حاول بعد %d دقيقة.' % mins, 429, 'locked')
    with db.tx() as conn:
        u = db.one(conn, 'SELECT * FROM users WHERE username=? AND active=1', (username,))
        ok = bool(u) and core.check_pw(password, u['pw_hash'], u['pw_salt'])
        if not ok:
            conn.execute('INSERT INTO login_fails(username, ip, ts) VALUES (?,?,?)', (username.lower(), ip, core.now_ts()))
            conn.execute('DELETE FROM login_fails WHERE ts < ?', ((datetime.datetime.now() - datetime.timedelta(days=2)).strftime('%Y-%m-%d %H:%M:%S'),))
            core.audit(conn, u, 'login_fail', 'user', u['id'] if u else None, 'محاولة دخول خاطئة: %s من %s' % (username, ip))
    if not ok:
        time.sleep(0.6)
        raise AppError('اسم المستخدم أو كلمة المرور غير صحيحة')
    with db.tx() as conn:
        conn.execute('DELETE FROM login_fails WHERE username=?', (username.lower(),))
        if core.pw_outdated(u['pw_salt']):          # ترقية تجزئة كلمة المرور القديمة بصمت
            ph, ps = core.hash_pw(password)
            conn.execute('UPDATE users SET pw_hash=?, pw_salt=? WHERE id=?', (ph, ps, u['id']))
        token = core.create_session(conn, u['id'])
        core.audit(conn, u, 'login', 'user', u['id'], 'تسجيل دخول')
    ctx.set_cookie(token)
    return {'user': core.public_user(u)}


@route('POST', '/api/logout')
def r_logout(ctx):
    with db.tx() as conn:
        conn.execute('DELETE FROM sessions WHERE token=?', (ctx.user['token_key'],))
    ctx.set_cookie('', 0)
    return {'ok': True}


@route('GET', '/api/health')
def r_health(ctx):
    """مؤشر الاتصال أعلى الشاشة: يُستدعى كل 30 ثانية من كل جهاز، لذا هو خفيف جداً"""
    return health.status(ctx.user, wait=ctx.query.get('wait') == '1')


@route('GET', '/api/ux/tasks')
def r_ux_tasks(ctx):
    """«مهامي» والإشعارات حسب صلاحيات المستخدم (شريط المهام أسفل الشاشة)"""
    with db.read() as conn:
        return ux.tasks(conn, ctx.user)


@route('GET', '/api/ux/calendar')
def r_ux_calendar(ctx):
    with db.read() as conn:
        return ux.calendar(conn, ctx.user, ctx.query.get('month'))


@route('GET', '/api/ux/trends', 'dashboard')
def r_ux_trends(ctx):
    with db.read() as conn:
        return ux.trends(conn, ctx.user)


@route('GET', '/api/shift-notes')
def r_shift_notes(ctx):
    with db.read() as conn:
        rows = ux.list_notes(conn, ctx.user)
    if ctx.query.get('unread') == '1':
        rows = [r for r in rows if not r['read_at'] and r['author_id'] != ctx.user['id']]
    return rows


@route('POST', '/api/shift-notes')
def r_shift_note_add(ctx):
    with db.tx() as conn:
        return ux.add_note(conn, ctx.user, ctx.body)


@route('POST', '/api/shift-notes/ack')
def r_shift_note_ack(ctx):
    with db.tx() as conn:
        return ux.ack_notes(conn, ctx.user, ctx.body)


@route('DELETE', '/api/shift-notes/:id')
def r_shift_note_del(ctx):
    with db.tx() as conn:
        return ux.cancel_note(conn, ctx.user, int(ctx.params['id']))


@route('GET', '/api/me/prefs/:key')
def r_pref_get(ctx):
    with db.read() as conn:
        return ux.get_pref(conn, ctx.user, ctx.params['key'])


@route('PUT', '/api/me/prefs/:key')
def r_pref_set(ctx):
    with db.tx() as conn:
        return ux.set_pref(conn, ctx.user, ctx.params['key'], ctx.body)


@route('GET', '/api/me')
def r_me(ctx):
    with db.read() as conn:
        out = {'user': core.public_user(ctx.user), 'settings': public_settings(conn)}
    rs = replica.state()
    out['replica'] = {'role': rs['role'], 'enabled': rs['enabled']}
    if rs['role'] == 'standby':
        ok = replica.RUN['last_ok']
        out['replica'].update({'last_sync_ago': round(time.time() - ok) if ok else None, 'error': replica.RUN['last_error'][:160]})
    elif rs['enabled'] and ctx.user['role'] in core.SUPER:
        seen = replica.RUN['standby_seen']
        out['replica']['standby_seen_ago'] = round(time.time() - seen) if seen else None
    dev = ctx.handler._device()
    out['device'] = {'authorized': bool(dev) or ctx.user['role'] == 'developer', 'name': dev['name'] if dev else '',
                     'mode': ctx.handler.device_mode(), 'client_ip': ctx.handler.client_address[0]}
    if ctx.user['role'] in core.SUPER:
        try:
            out['system_warnings'] = backup.status()['warnings']
        except Exception:
            out['system_warnings'] = []
        if not config.HTTPS and config.HOST not in ('127.0.0.1', 'localhost', '::1'):
            out['system_warnings'].append('الاتصال بالنظام غير مشفّر (HTTP) ومفتوح لأجهزة الشبكة: كلمات المرور تمر عبر الشبكة كما هي. فعّل HTTPS في config.ini (راجع README، قسم HTTPS)')
        if integrity.STATE['changed']:
            out['system_warnings'].insert(0, 'تنبيه: تم تعديل %d من ملفات البرنامج منذ آخر اعتماد من المبرمج' % len(integrity.STATE['changed']))
        from . import guard
        for w in (guard.STATE.get('message'), guard.system_drive_warning(config.DATA_DIR)):
            if w:
                out['system_warnings'].insert(0, w)
        try:
            with db.read() as conn:
                ss = core.get_settings(conn)
            if not archive_root(ss):
                out['system_warnings'].append('لم يُحدد مجلد أرشيف المستودع (السندات والفواتير وطلبات الشراء وإنجازات العمل): الإعدادات ← أرشيف المستودع والماسح الضوئي')
        except Exception:
            pass
    return out


@route('POST', '/api/me/password')
def r_password(ctx):
    with db.tx() as conn:
        core.change_password(conn, ctx.user, ctx.body.get('old'), ctx.body.get('new'))
    return {'ok': True}


# ================================================================ لوحة التحكم والبحث
@route('GET', '/api/dashboard', 'dashboard')
def r_dashboard(ctx):
    with db.read() as conn:
        d = core.dashboard(conn)
    if not core.has(ctx.user, 'units_view', 'units_manage'):
        d.pop('in_repair', None)
        for k in ('repairs_open', 'repairs_late'):
            d['kpis'].pop(k, None)
    if core.has(ctx.user, *PM_READ):
        with db.read() as conn:
            d['pm_due'] = [r for r in pm.due_board(conn) if r['state'] in ('overdue', 'due')][:30]
            d['pm_pending'] = pm.pending_samples(conn)
    return d


@route('GET', '/api/search')
def r_search(ctx):
    with db.read() as conn:
        res = core.global_search(conn, ctx.query.get('q'), full=str(ctx.query.get('full')) == '1')
    u = ctx.user
    if 'vouchers' in res and not core.has(u, 'external_view', 'external_issue'):
        res['vouchers'] = [v for v in res['vouchers'] if v['type'] != 'EXT']
    for key, perms in (('items', ('items_view',)), ('machines', ('machines_view',)), ('vouchers', ('vouchers_view',)),
                       ('prs', PR_READ), ('invoices', INV_READ),
                       ('units', ('units_view', 'units_manage')),
                       ('suppliers', ('master_data', 'invoices_view', 'invoices_manage', 'receipt_create', 'pr_view')),
                       ('employees', ('master_data', 'issue_create', 'vouchers_view'))):
        if key in res and not core.has(u, *perms):
            res.pop(key)
    return res


@route('GET', '/api/meta')
def r_meta(ctx):
    with db.read() as conn:
        return {'categories': db.all_rows(conn, 'SELECT * FROM categories ORDER BY name'),
                'perms_note': 'units_view/units_manage',
                'units': [r['unit'] for r in db.all_rows(conn, "SELECT DISTINCT unit FROM items WHERE unit<>'' ORDER BY unit")]
                or ['حبة', 'طقم', 'لتر', 'كغم', 'متر'],
                'machine_types': [r['type'] for r in db.all_rows(conn, "SELECT DISTINCT type FROM machines WHERE type<>'' ORDER BY type")],
                'sites': work_sites(conn),
                'users': [{'id': r['id'], 'full_name': r['full_name']} for r in db.all_rows(conn, 'SELECT id, full_name FROM users ORDER BY full_name')],
                'vtypes': core.VTYPES, 'pr_status': core.PR_STATUS,
                'inv_status': core.INV_STATUS, 'priorities': core.PRIORITIES, 'roles': core.ROLES, 'party_kinds': core.PARTY_KINDS,
                'perm_groups': [{'group': g, 'perms': [{'key': k, 'label': l} for k, l in items]} for g, items in core.PERM_GROUPS],
                'templates': [{'key': k, 'label': v['label'], 'perms': v['perms']} for k, v in core.TEMPLATES.items()],
                'sections': core.SECTIONS, 'fleets': core.FLEETS, 'meter_units': core.METER_UNITS,
                'unit_status': units.UNIT_STATUS, 'conditions': units.CONDITIONS, 'repair_status': units.REPAIR_STATUS,
                'tire_positions': tires.ALL_POSITIONS, 'dismount_reasons': units.DISMOUNT_REASONS_TIRE,
                'makes': [r['make'] for r in db.all_rows(conn, "SELECT DISTINCT make FROM machines WHERE make<>'' ORDER BY make")],
                'brands': [r['brand'] for r in db.all_rows(conn, "SELECT DISTINCT brand FROM items WHERE brand<>'' ORDER BY brand")]}


# ================================================================ الفئات والأصناف
@route('GET', '/api/categories')
def r_categories(ctx):
    with db.read() as conn:
        return db.all_rows(conn, 'SELECT c.*, (SELECT COUNT(*) FROM items WHERE category_id=c.id) AS items FROM categories c ORDER BY name')


@route('POST', '/api/categories', 'items_manage')
def r_category_add(ctx):
    with db.tx() as conn:
        return core.save_category(conn, ctx.user, ctx.body)


@route('PUT', '/api/categories/:id', 'items_manage')
def r_category_upd(ctx):
    with db.tx() as conn:
        return core.save_category(conn, ctx.user, ctx.body, ctx.pid())


@route('DELETE', '/api/categories/:id', 'items_manage')
def r_category_del(ctx):
    with db.tx() as conn:
        core.delete_category(conn, ctx.user, ctx.pid())


@route('GET', '/api/items', ITEM_READ)
def r_items(ctx):
    with db.read() as conn:
        return core.list_items(conn, ctx.query)


@route('GET', '/api/items/lookup', ITEM_READ)
def r_item_lookup(ctx):
    with db.read() as conn:
        it = core.find_item_by_code(conn, ctx.query.get('code'))
        if it:
            it['section'] = db.scalar(conn, 'SELECT section FROM categories WHERE id=?', (it.get('category_id'),))
    return {'item': it}


@route('GET', '/api/items/:id', 'items_view')
def r_item(ctx):
    with db.read() as conn:
        return core.get_item_detail(conn, ctx.pid())


@route('GET', '/api/items/:id/card', ('items_view',))
def r_item_card(ctx):
    with db.read() as conn:
        return reports.item_card(conn, dict(ctx.query, item_id=ctx.pid()))


@route('POST', '/api/items', 'items_manage')
def r_item_add(ctx):
    with db.tx() as conn:
        return core.create_item(conn, ctx.user, ctx.body)


@route('PUT', '/api/items/:id/xref', 'items_manage')
def r_item_xref(ctx):
    with db.tx() as conn:
        return core.set_item_xref(conn, ctx.user, ctx.pid(), ctx.body)


@route('PUT', '/api/items/:id', 'items_manage')
def r_item_upd(ctx):
    with db.tx() as conn:
        return core.update_item(conn, ctx.user, ctx.pid(), ctx.body)


@route('DELETE', '/api/items/:id', 'items_manage')
def r_item_del(ctx):
    with db.tx() as conn:
        return core.delete_item(conn, ctx.user, ctx.pid())


# ================================================================ الآليات والموظفون والموردون
@route('GET', '/api/machines', MACH_READ)
def r_machines(ctx):
    with db.read() as conn:
        return core.list_machines(conn, ctx.query)


@route('GET', '/api/machines/:id', 'machines_view')
def r_machine(ctx):
    with db.read() as conn:
        return core.get_machine_detail(conn, ctx.pid())


@route('GET', '/api/machines/:id/issued-items', ('return_create', 'machines_view'))
def r_machine_issued(ctx):
    with db.read() as conn:
        return core.machine_issued_items(conn, ctx.pid())


@route('POST', '/api/machines', 'machines_manage')
def r_machine_add(ctx):
    with db.tx() as conn:
        return core.save_machine(conn, ctx.user, ctx.body)


@route('PUT', '/api/machines/:id', 'machines_manage')
def r_machine_upd(ctx):
    with db.tx() as conn:
        return core.save_machine(conn, ctx.user, ctx.body, ctx.pid())


@route('DELETE', '/api/machines/:id', 'machines_manage')
def r_machine_del(ctx):
    with db.tx() as conn:
        return core.delete_machine(conn, ctx.user, ctx.pid())


def _simple_routes(name, table, read):
    @route('GET', '/api/%s' % name, read)
    def _list(ctx):
        with db.read() as conn:
            return core.list_simple(conn, table, ctx.query)

    @route('POST', '/api/%s' % name, 'master_data')
    def _add(ctx):
        with db.tx() as conn:
            return core.save_simple(conn, ctx.user, table, ctx.body)

    @route('PUT', '/api/%s/:id' % name, 'master_data')
    def _upd(ctx):
        with db.tx() as conn:
            return core.save_simple(conn, ctx.user, table, ctx.body, ctx.pid())


_simple_routes('employees', 'employees', EMP_READ)
_simple_routes('suppliers', 'suppliers', SUP_READ)


# ================================================================ السندات
@route('GET', '/api/vouchers', 'vouchers_view')
def r_vouchers(ctx):
    q = dict(ctx.query)
    if not core.has(ctx.user, 'external_view', 'external_issue'):
        q['_hide_ext'] = 1
    with db.read() as conn:
        return core.list_vouchers(conn, q)


@route('POST', '/api/vouchers/:id/settle', 'external_issue')
def r_voucher_settle(ctx):
    with db.tx() as conn:
        return core.settle_external(conn, ctx.user, ctx.pid(), ctx.body.get('note'))


@route('GET', '/api/vouchers/:id')
def r_voucher(ctx):
    with db.read() as conn:
        v = core.get_voucher_detail(conn, ctx.pid())
    if not core.has(ctx.user, 'vouchers_view') and v['created_by'] != ctx.user['id']:
        raise AppError('ليست لديك صلاحية عرض هذا السند', 403)
    if v['type'] == 'EXT' and not core.has(ctx.user, 'external_view', 'external_issue') and v['created_by'] != ctx.user['id']:
        raise AppError('ليست لديك صلاحية عرض هذا السند', 403)
    return v


@route('POST', '/api/vouchers')
def r_voucher_add(ctx):
    with db.tx() as conn:
        return core.create_voucher(conn, ctx.user, ctx.body)


@route('POST', '/api/vouchers/:id/cancel', 'vouchers_cancel')
def r_voucher_cancel(ctx):
    with db.tx() as conn:
        return core.cancel_voucher(conn, ctx.user, ctx.pid(), ctx.body.get('reason'))


# ================================================================ طلبات الشراء
@route('GET', '/api/prs', PR_READ)
def r_prs(ctx):
    with db.read() as conn:
        return core.list_prs(conn, ctx.query)


@route('GET', '/api/prs/check', ('pr_create', 'pr_view', 'pr_approve', 'receipt_create'))
def r_pr_check(ctx):
    with db.read() as conn:
        return core.pr_check(conn, int_or_none(ctx.query.get('item_id')) or 0, core.num(ctx.query.get('qty') or 0, 'الكمية', min_value=0),
                             int_or_none(ctx.query.get('pr')), ctx.query.get('date') or None)


@route('GET', '/api/prs/:id', PR_READ)
def r_pr(ctx):
    with db.read() as conn:
        return core.get_pr_detail(conn, ctx.pid())


@route('POST', '/api/prs', 'pr_create')
def r_pr_add(ctx):
    with db.tx() as conn:
        return core.create_pr(conn, ctx.user, ctx.body)


@route('PUT', '/api/prs/:id', 'pr_create')
def r_pr_upd(ctx):
    with db.tx() as conn:
        return core.update_pr(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/prs/:id/receive', 'receipt_create')
def r_pr_receive(ctx):
    with db.tx() as conn:
        return core.receive_pr(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/prs/:id/lines/:lid/link', ('pr_create', 'receipt_create'))
def r_pr_link(ctx):
    with db.tx() as conn:
        return core.link_pr_line(conn, ctx.user, ctx.pid(), int_or_none(ctx.params['lid']), int_or_none(ctx.body.get('item_id')))


@route('GET', '/api/items/:id/reservations', ITEM_READ)
def r_item_res(ctx):
    with db.read() as conn:
        return core.item_reservations(conn, ctx.pid())


@route('POST', '/api/prs/:id/archive', ('pr_create', 'pr_view', 'pr_approve'))
def r_pr_archive(ctx):
    html = text(ctx.body.get('html'), 3000000)
    if not html:
        raise AppError('لا يوجد محتوى للحفظ')
    with db.read() as conn:
        p = db.one(conn, 'SELECT p.no, m.code AS machine FROM purchase_requests p LEFT JOIN machines m ON m.id=p.machine_id WHERE p.id=?', (ctx.pid(),))
    if not p:
        raise AppError('الطلب غير موجود', 404)
    return {'path': archive_print('pr', ctx.pid(), html, 'ltr', 'pr-landscape')}


@route('POST', '/api/prs/:id/status', ('pr_create', 'pr_approve'))
def r_pr_status(ctx):
    with db.tx() as conn:
        return core.set_pr_status(conn, ctx.user, ctx.pid(), text(ctx.body.get('status')), ctx.body.get('note'))


# ================================================================ الفواتير
@route('GET', '/api/invoices', INV_READ)
def r_invoices(ctx):
    with db.read() as conn:
        return core.list_invoices(conn, ctx.query)


@route('GET', '/api/invoices/:id', INV_READ)
def r_invoice(ctx):
    with db.read() as conn:
        return core.get_invoice_detail(conn, ctx.pid())


@route('POST', '/api/invoices', 'invoices_manage')
def r_invoice_add(ctx):
    with db.tx() as conn:
        return core.create_invoice(conn, ctx.user, ctx.body)


@route('PUT', '/api/invoices/:id', 'invoices_manage')
def r_invoice_upd(ctx):
    with db.tx() as conn:
        return core.update_invoice(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/invoices/:id/payments', 'payments')
def r_payment_add(ctx):
    with db.tx() as conn:
        return core.add_payment(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/invoices/:id/cancel', 'invoices_manage')
def r_invoice_cancel(ctx):
    with db.tx() as conn:
        core.cancel_invoice(conn, ctx.user, ctx.pid(), ctx.body.get('reason'))


@route('POST', '/api/invoices/:id/fx', 'invoices_manage')
def r_invoice_fx(ctx):
    with db.tx() as conn:
        return core.set_invoice_fx(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/invoices/:id/charges', 'invoices_manage')
def r_invoice_charge_add(ctx):
    with db.tx() as conn:
        return core.add_invoice_charge(conn, ctx.user, ctx.pid(), ctx.body)


@route('DELETE', '/api/invoice-charges/:id', 'invoices_manage')
def r_invoice_charge_del(ctx):
    with db.tx() as conn:
        return core.delete_invoice_charge(conn, ctx.user, ctx.pid())


@route('DELETE', '/api/payments/:id', 'payments')
def r_payment_del(ctx):
    with db.tx() as conn:
        core.delete_payment(conn, ctx.user, ctx.pid())


# ================================================================ الإطارات والقطع المستعملة والإصلاحات
UNITS_READ = ('units_view', 'units_manage')


@route('GET', '/api/units', UNITS_READ)
def r_units(ctx):
    with db.read() as conn:
        return units.list_units(conn, ctx.query)


@route('GET', '/api/units/summary', UNITS_READ)
def r_units_summary(ctx):
    with db.read() as conn:
        return units.summary(conn)


@route('GET', '/api/units/:id', UNITS_READ)
def r_unit(ctx):
    with db.read() as conn:
        return units.unit_detail(conn, ctx.pid())


@route('POST', '/api/units', 'units_manage')
def r_unit_add(ctx):
    with db.tx() as conn:
        return units.register(conn, ctx.user, ctx.body)


@route('PUT', '/api/units/:id', 'units_manage')
def r_unit_upd(ctx):
    with db.tx() as conn:
        return units.update(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/units/:id/:action', 'units_manage')
def r_unit_action(ctx):
    fn = {'mount': units.mount, 'dismount': units.dismount, 'repair': units.send_repair, 'scrap': units.scrap}.get(ctx.params['action'])
    if not fn:
        raise AppError('العملية غير معروفة', 404)
    with db.tx() as conn:
        return fn(conn, ctx.user, ctx.pid(), ctx.body)


@route('GET', '/api/repairs', UNITS_READ)
def r_repairs(ctx):
    with db.read() as conn:
        return units.repairs(conn, ctx.query)


@route('POST', '/api/repairs/:id/invoice', 'units_manage')
def r_repair_invoice(ctx):
    with db.tx() as conn:
        return units.attach_repair_invoice(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/vouchers/:id/invoice', ('receipt_create', 'invoices_manage'))
def r_voucher_invoice(ctx):
    with db.tx() as conn:
        return core.attach_receipt_invoice(conn, ctx.user, ctx.pid(), ctx.body)


@route('GET', '/api/pending-invoices', ('receipt_create', 'invoices_view', 'invoices_manage', 'units_view', 'units_manage'))
def r_pending_invoices(ctx):
    with db.read() as conn:
        return core.pending_invoices(conn)


@route('POST', '/api/repairs/:id/receive', 'units_manage')
def r_repair_receive(ctx):
    with db.tx() as conn:
        return units.receive_repair(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/repairs/:id/cancel', 'units_manage')
def r_repair_cancel(ctx):
    with db.tx() as conn:
        units.cancel_repair(conn, ctx.user, ctx.pid())


@route('GET', '/api/tires/life', UNITS_READ)
def r_tire_life(ctx):
    with db.read() as conn:
        return units.tire_life(conn, ctx.query)


@route('GET', '/api/sections/:key', ('items_view',))
def r_section(ctx):
    with db.read() as conn:
        return reports.section(conn, dict(ctx.query, section=ctx.params['key']))


# ================================================================ الجرد
@route('GET', '/api/stocktakes', ST_READ)
def r_sts(ctx):
    with db.read() as conn:
        return core.list_stocktakes(conn)


@route('GET', '/api/stocktakes/:id', ST_READ)
def r_st(ctx):
    with db.read() as conn:
        return core.get_stocktake_detail(conn, ctx.pid())


@route('POST', '/api/stocktakes', 'stocktake')
def r_st_add(ctx):
    with db.tx() as conn:
        return core.create_stocktake(conn, ctx.user, ctx.body)


@route('PUT', '/api/stocktakes/:id/counts', 'stocktake')
def r_st_counts(ctx):
    with db.tx() as conn:
        return core.save_counts(conn, ctx.user, ctx.pid(), ctx.body.get('counts'))


@route('POST', '/api/stocktakes/:id/approve', 'stocktake_approve')
def r_st_approve(ctx):
    with db.tx() as conn:
        return core.approve_stocktake(conn, ctx.user, ctx.pid())


@route('POST', '/api/stocktakes/:id/cancel', ST_READ)
def r_st_cancel(ctx):
    with db.tx() as conn:
        core.cancel_stocktake(conn, ctx.user, ctx.pid())


# ================================================================ التقارير والتصدير
@route('GET', '/api/reports/:name', ('reports', 'audit_view', 'items_view', 'external_view', 'external_issue'))
def r_report(ctx):
    fn = reports.REPORTS.get(ctx.params['name'])
    if not fn:
        raise AppError('التقرير غير موجود', 404)
    name = ctx.params['name']
    core.need(ctx.user, *(('audit_view',) if name == 'audit' else ('items_view', 'reports') if name == 'item-card'
                          else ('external_view', 'external_issue') if name == 'external' else ('reports',)))
    if name == 'cost-center':
        core.need(ctx.user, 'costs_view')
    with db.read() as conn:
        return fn(conn, ctx.query)


@route('POST', '/api/export', 'export')
def r_export(ctx):
    b = ctx.body
    cols = b.get('columns') or []
    rows = b.get('rows') or []
    multi = [x for x in (b.get('sheets') or []) if isinstance(x, dict) and x.get('columns')][:10]   # ملف واحد بعدة أوراق
    if not cols and not multi:
        raise AppError('لا توجد أعمدة للتصدير')
    with db.read() as conn:
        st = core.get_settings(conn)
    company = ' — '.join(x for x in (st.get('company_name', ''), st.get('project_name', '')) if x)
    title = text(b.get('title'), 120) or 'تقرير'
    subtitle = [s for s in [company, st.get('company_name_en', ''), text(b.get('subtitle'), 300),
                            'تاريخ الطباعة: %s — بواسطة: %s' % (core.now().strftime('%Y-%m-%d %H:%M'), ctx.user['full_name'])] if s]
    if multi:
        data = xlsx.build([{'name': (text(x.get('title'), 120) or title)[:31], 'title': '%s — %s' % (title, text(x.get('title'), 120)), 'subtitle': subtitle,
                            'columns': [{'label': text(c.get('label'), 80), 'type': c.get('type', 'text')} for c in x['columns']],
                            'rows': (x.get('rows') or [])[:100000], 'footer': None} for x in multi])
    else:
        data = xlsx.build([{'name': title[:31], 'title': title, 'subtitle': subtitle,
                            'columns': [{'label': text(c.get('label'), 80), 'type': c.get('type', 'text')} for c in cols],
                            'rows': rows[:100000], 'footer': b.get('footer')}])
    return FileResponse(data, '%s %s.xlsx' % (title, core.today()), XLSX_MIME)


@route('GET', '/api/template/:kind', ('items_manage', 'machines_manage'))
def r_template(ctx):
    kind = ctx.params['kind']
    return FileResponse(importer.template(kind), 'قالب استيراد %s.xlsx' % ('الآليات' if kind == 'machines' else 'الأصناف'), XLSX_MIME)


def _decode_upload(body, limit):
    data = body.get('data') or ''
    if ',' in data[:100] and data.startswith('data:'):
        data = data.split(',', 1)[1]
    try:
        raw = base64.b64decode(data)
    except Exception:
        raise AppError('الملف غير صالح')
    if not raw:
        raise AppError('الملف فارغ')
    if len(raw) > limit:
        raise AppError('حجم الملف أكبر من المسموح (%d ميجابايت)' % (limit // (1024 * 1024)))
    return raw


@route('POST', '/api/import/:kind', ('items_manage', 'machines_manage'))
def r_import(ctx):
    core.need(ctx.user, 'machines_manage' if ctx.params['kind'] == 'machines' else 'items_manage')
    raw = _decode_upload(ctx.body, 25 * 1024 * 1024)
    fname = text(ctx.body.get('filename'), 200)
    with db.tx() as conn:
        if ctx.params['kind'] == 'machines':
            return importer.import_machines(conn, ctx.user, fname, raw)
        if ctx.params['kind'] == 'items':
            return importer.import_items(conn, ctx.user, fname, raw, str(ctx.body.get('update', '1')) != '0')
    raise AppError('نوع الاستيراد غير معروف', 404)


@route('POST', '/api/import/items/preview', 'items_manage')
def r_import_items_preview(ctx):
    """معاينة استيراد الأصناف: نفس منطق الاستيراد داخل معاملة يُتراجع عنها كاملة (لا حفظ ولا رصيد افتتاحي)"""
    raw = _decode_upload(ctx.body, 25 * 1024 * 1024)
    fname = text(ctx.body.get('filename'), 200)
    with db.tx() as conn:
        return importer.import_items(conn, ctx.user, fname, raw, str(ctx.body.get('update', '1')) != '0', dry_run=True)


# ================================================================ جاهزية البيانات (قراءة فقط)
@route('GET', '/api/readiness', ('items_manage', 'machines_manage'))
def r_readiness(ctx):
    with db.read() as conn:
        return readiness.report(conn, str(ctx.query.get('ignored', '0')) == '1')


@route('POST', '/api/readiness/ignore', ('items_manage', 'machines_manage'))
def r_readiness_ignore(ctx):
    with db.tx() as conn:
        return readiness.set_ignored(conn, ctx.user, ctx.body)


# ================================================================ المرفقات
@route('GET', '/api/attachments')
def r_attachments(ctx):
    core.need(ctx.user, *ATT_VIEW.get(text(ctx.query.get('entity')), ('dashboard',)))
    with db.read() as conn:
        return core.list_attachments(conn, text(ctx.query.get('entity')), int_or_none(ctx.query.get('entity_id')) or 0)


def _store_attachment(user, entity, eid, fname, raw, ext):
    stored = uuid.uuid4().hex + ext
    config.ensure_dirs()
    with db.tx() as conn:
        if not db.one(conn, 'SELECT id FROM %s WHERE id=?' % ATTACH_ENTITIES[entity], (eid,)):
            raise AppError('السجل غير موجود', 404)
        with open(os.path.join(config.ATTACH_DIR, stored), 'wb') as f:
            f.write(raw)
        cur = conn.execute('INSERT INTO attachments(entity, entity_id, filename, stored, size, mime, uploaded_by, uploaded_at) '
                           'VALUES (?,?,?,?,?,?,?,?)', (entity, eid, fname, stored, len(raw), MIME.get(ext, 'application/octet-stream'),
                                                       user['id'], core.now_ts()))
        core.audit(conn, user, 'attach', entity, eid, fname)
    return cur.lastrowid


MONTHS_AR = ['كانون الثاني', 'شباط', 'آذار', 'نيسان', 'أيار', 'حزيران', 'تموز', 'آب', 'أيلول', 'تشرين الأول', 'تشرين الثاني', 'كانون الأول']
# أرشيف المستودع: مجلد واحد يحدده المدير، وبداخله لكل نوع مجلد ← السنة ← الشهر
ARCHIVE_SUB = {'invoice': 'الفواتير', 'voucher': 'السندات', 'pr': 'طلبات الشراء', 'wc': 'إنجازات العمل',
               'sos': 'عينات الزيت', 'unit': 'القطع المستعملة والمصلحة', 'ext': 'كشوف الصرف لجهات خارجية'}
LEGACY_DIR_KEY = {'invoice': 'scanner_copy_dir', 'pr': 'pr_dir', 'wc': 'wc_dir'}


def _safe(x):
    return re.sub(r'[\\/:*?"<>|\r\n\t]+', ' ', str(x or '')).strip(' .')[:90] or '-'


def archive_root(s):
    return (s.get('archive_dir') or '').strip()


def archive_folder(s, kind, date):
    """<أرشيف المستودع>/<النوع>/<السنة>/<الشهر> — أو المجلد القديم لهذا النوع إن حُدد قبل توحيد الأرشيف. فارغ: لم يُحدد"""
    if kind == 'invoice' and str(s.get('scanner_copy', '1')) == '0':
        return ''
    root = archive_root(s)
    base = os.path.join(root, ARCHIVE_SUB.get(kind, 'مرفقات أخرى')) if root else (s.get(LEGACY_DIR_KEY.get(kind, '')) or '').strip()
    if not base:
        return ''
    d = date or core.today()
    try:
        mi = int(d[5:7])
    except ValueError:
        d = core.today()
        mi = int(d[5:7])
    return os.path.join(base, d[:4], '%02d %s' % (mi, MONTHS_AR[mi - 1]))


def archive_write(kind, date, name, ext, raw, replace=False):
    """يكتب الملف في الأرشيف ويعيد مساره. replace: نسخة مطبوعة تُحدَّث (نفس المستند)، وإلا صفحة جديدة. أي خطأ لا يُفشل العملية الأصلية."""
    try:
        with db.read() as conn:
            s = core.get_settings(conn)
        folder = archive_folder(s, kind, date)
        if not folder:
            return ''
        os.makedirs(folder, exist_ok=True)
        root = _safe(name)
        target, n = os.path.join(folder, root + ext), 2
        while os.path.exists(target) and not replace:
            target, n = os.path.join(folder, '%s - صفحة %d%s' % (root, n, ext)), n + 1
        with open(target, 'wb') as f:
            f.write(raw)
        return target
    except Exception:
        traceback.print_exc()
        return ''


def archive_name(kind, eid):
    """اسم الملف في الأرشيف حسب نوع المستند — والتاريخ لاختيار مجلد السنة والشهر"""
    with db.read() as conn:
        if kind == 'invoice':
            r = db.one(conn, 'SELECT i.date, i.invoice_no AS no, s.name AS who FROM invoices i JOIN suppliers s ON s.id=i.supplier_id WHERE i.id=?', (eid,))
            return (r['date'], '%s - %s - %s' % (r['who'], r['no'], r['date'])) if r else (None, None)
        if kind == 'voucher':
            r = db.one(conn, "SELECT v.date, v.no, v.type, COALESCE(m.code, s.name, v.party_name, v.receiver_name, '') AS who FROM vouchers v "
                             'LEFT JOIN machines m ON m.id=v.machine_id LEFT JOIN suppliers s ON s.id=v.supplier_id WHERE v.id=?', (eid,))
            return (r['date'], ' - '.join(x for x in (r['no'], core.VTYPES.get(r['type'], r['type']), r['who'], r['date']) if x)) if r else (None, None)
        if kind == 'pr':
            r = db.one(conn, "SELECT p.no, p.date, m.code AS who, COALESCE(NULLIF(p.title,''), substr(p.purpose,1,40), '') AS title "
                             'FROM purchase_requests p LEFT JOIN machines m ON m.id=p.machine_id WHERE p.id=?', (eid,))
            return (r['date'], ' - '.join(x for x in (r['no'], r['who'], r['title']) if x)) if r else (None, None)
        if kind == 'wc':
            r = db.one(conn, "SELECT w.no, w.date, m.code AS who, COALESCE(NULLIF(w.title,''), substr(w.materials,1,40), '') AS title "
                             'FROM work_completions w LEFT JOIN machines m ON m.id=w.machine_id WHERE w.id=?', (eid,))
            return (r['date'], ' - '.join(x for x in (r['no'], r['who'], r['title']) if x)) if r else (None, None)
        if kind == 'sos':
            r = db.one(conn, 'SELECT o.date, o.lab_no, o.compartment, m.code AS who FROM oil_samples o JOIN machines m ON m.id=o.machine_id WHERE o.id=?', (eid,))
            return (r['date'], ' - '.join(x for x in (r['who'], r['compartment'], r['lab_no'], r['date']) if x)) if r else (None, None)
        if kind == 'unit':
            r = db.one(conn, 'SELECT no, part_no, serial_no, substr(created_at,1,10) AS date FROM units WHERE id=?', (eid,))
            return (r['date'], ' - '.join(x for x in (r['no'], r['part_no'], r['serial_no']) if x)) if r else (None, None)
    return (None, None)


def archive_attachment(kind, eid, fname, raw):
    try:
        date, name = archive_name(kind, eid)
    except Exception:
        traceback.print_exc()
        return ''
    if not name:
        return ''
    return archive_write(kind, date, name, os.path.splitext(fname)[1].lower() or '.bin', raw)


def invoice_copy(inv_id, fname, raw):
    return archive_attachment('invoice', inv_id, fname, raw)


def archive_print(kind, eid, html, dir_='rtl', cls='', eid_name=(None, None)):
    """النسخة المطبوعة من المستند (HTML) في الأرشيف — تُستبدل عند إعادة الطباعة"""
    css = ''
    try:
        with open(os.path.join(config.STATIC_DIR, 'css', 'app.css'), encoding='utf-8') as f:
            css = f.read()
    except OSError:
        pass
    date, name = archive_name(kind, eid) if eid is not None else eid_name
    if not name:
        raise AppError('المستند غير موجود', 404)
    doc = ('<!DOCTYPE html><html dir="%s"><head><meta charset="utf-8"><title>%s</title><style>%s\nbody{background:#fff}#print-area{display:block!important}</style></head>'
           '<body class="printing"><div id="print-area" class="%s">%s</div></body></html>') % (dir_, name, css, cls, html)
    return archive_write(kind, date, name, '.html', doc.encode('utf-8'), replace=True)


@route('POST', '/api/reports/external/archive', ('external_view', 'external_issue'))
def r_ext_archive(ctx):
    """نسخة الكشف المطبوع في الأرشيف: كشف <الجهة> - <من> إلى <إلى>"""
    html = text(ctx.body.get('html'), 5000000)
    if not html:
        raise AppError('لا يوجد محتوى للحفظ')
    f, t = text(ctx.body.get('from'), 10), text(ctx.body.get('to'), 10) or core.today()
    who = text(ctx.body.get('party'), 120) or 'جميع الجهات'
    name = 'كشف %s - %s إلى %s' % (who, f or 'البداية', t)
    return {'path': archive_print('ext', None, html, eid_name=(t, name))}


@route('POST', '/api/vouchers/:id/archive', ('vouchers_view', 'issue_create', 'receipt_create', 'return_create'))
def r_voucher_archive(ctx):
    html = text(ctx.body.get('html'), 3000000)
    if not html:
        raise AppError('لا يوجد محتوى للحفظ')
    return {'path': archive_print('voucher', ctx.pid(), html)}


@route('POST', '/api/attachments')
def r_attach_add(ctx):
    entity = text(ctx.body.get('entity'))
    eid = int_or_none(ctx.body.get('entity_id'))
    if entity not in ATTACH_ENTITIES or not eid:
        raise AppError('جهة المرفق غير صحيحة')
    core.need(ctx.user, *ATT_EDIT[entity])
    fname = os.path.basename(text(ctx.body.get('filename'), 200).replace('\\', '/')) or 'file'
    ext = os.path.splitext(fname)[1].lower()
    if ext not in ATTACH_EXT:
        raise AppError('نوع الملف غير مسموح. المسموح: PDF، صور، Excel، Word')
    raw = _decode_upload(ctx.body, config.MAX_ATTACHMENT)
    att_id = _store_attachment(ctx.user, entity, eid, fname, raw, ext)
    return {'id': att_id, 'copy': archive_attachment(entity, eid, fname, raw)}


@route('POST', '/api/invoices/:id/scan', 'invoices_manage')
def r_invoice_scan(ctx):
    iid = ctx.pid()
    with db.read() as conn:
        settings = core.get_settings(conn)
        inv = db.one(conn, 'SELECT i.*, s.name AS supplier FROM invoices i JOIN suppliers s ON s.id=i.supplier_id WHERE i.id=?', (iid,))
        if not inv:
            raise AppError('الفاتورة غير موجودة', 404)
        pages = db.scalar(conn, "SELECT COUNT(*) FROM attachments WHERE entity='invoice' AND entity_id=? AND stored LIKE '%.jpg'", (iid,)) or 0
    raw = scanner.scan(settings)                    # outside any transaction: the scan can take a while
    fname = 'فاتورة %s — %s — %s — صفحة %d.jpg' % (inv['invoice_no'], inv['supplier'], inv['date'], pages + 1)
    att_id = _store_attachment(ctx.user, 'invoice', iid, fname, raw, '.jpg')
    return {'id': att_id, 'filename': fname, 'copy': invoice_copy(iid, fname, raw)}


@route('GET', '/api/scanner/devices', 'admin')
def r_scanner_devices(ctx):
    if not scanner.available():
        return {'available': False, 'devices': []}
    return {'available': True, 'devices': scanner.list_devices()}


@route('POST', '/api/scanner/test', 'admin')
def r_scanner_test(ctx):
    with db.read() as conn:
        s = core.get_settings(conn)
    for k in ('scanner_device', 'scanner_dpi', 'scanner_color', 'scanner_mode'):
        if ctx.body.get(k) not in (None, ''):
            s[k] = str(ctx.body.get(k))
    raw = scanner.scan(s)
    return {'size': len(raw), 'preview': 'data:image/jpeg;base64,' + base64.b64encode(raw).decode('ascii')}


@route('GET', '/api/attachments/:id/file')
def r_attach_file(ctx):
    with db.read() as conn:
        a = db.one(conn, 'SELECT * FROM attachments WHERE id=?', (ctx.pid(),))
    if not a:
        raise AppError('المرفق غير موجود', 404)
    core.need(ctx.user, *ATT_VIEW.get(a['entity'], ('dashboard',)))
    p = os.path.join(config.ATTACH_DIR, a['stored'])
    if not os.path.isfile(p):
        raise AppError('ملف المرفق مفقود من المجلد', 404)
    with open(p, 'rb') as f:
        data = f.read()
    ext = os.path.splitext(a['stored'])[1].lower()
    return FileResponse(data, a['filename'], MIME.get(ext, 'application/octet-stream'),
                        inline=ext in ('.pdf', '.png', '.jpg', '.jpeg', '.gif', '.webp'))


@route('DELETE', '/api/attachments/:id')
def r_attach_del(ctx):
    with db.tx() as conn:
        a = db.one(conn, 'SELECT * FROM attachments WHERE id=?', (ctx.pid(),))
        if not a:
            raise AppError('المرفق غير موجود', 404)
        core.need(ctx.user, *ATT_EDIT.get(a['entity'], ('vouchers_cancel',)))
        conn.execute('DELETE FROM attachments WHERE id=?', (a['id'],))
        core.audit(conn, ctx.user, 'detach', a['entity'], a['entity_id'], a['filename'])
    try:
        os.remove(os.path.join(config.ATTACH_DIR, a['stored']))
    except OSError:
        pass


# ================================================================ المساعد الذكي
@route('POST', '/api/ai/chat', 'assistant')
def r_ai_chat(ctx):
    with db.read() as conn:
        settings = core.get_settings(conn)
    msgs = ctx.body.get('messages') or []
    if not isinstance(msgs, list):
        raise AppError('صيغة المحادثة غير صحيحة')
    res = agent.Agent(ctx.user, settings, lang='en' if ctx.body.get('lang') == 'en' else 'ar').chat(msgs)
    with db.tx() as conn:
        core.audit(conn, ctx.user, 'ai', 'assistant', None, (msgs[-1].get('content') if msgs and isinstance(msgs[-1], dict) else '')[:300])
    return res


@route('GET', '/api/ai/status', 'assistant')
def r_ai_status(ctx):
    with db.read() as conn:
        settings = core.get_settings(conn)
    return agent.net_status(settings, max_age=5 if str(ctx.query.get('fresh')) == '1' else 30)


@route('POST', '/api/ai/test', 'developer')
def r_ai_test(ctx):
    with db.read() as conn:
        settings = core.get_settings(conn)
    res = agent.Agent(ctx.user, settings).chat([{'role': 'user', 'content': 'اختبار اتصال: كم عدد الأصناف في المستودع؟ أجب بجملة واحدة.'}])
    return {'reply': res['reply']}


# ================================================================ الإعدادات والمستخدمون والنسخ الاحتياطي
SETTING_KEYS = ('company_name', 'company_name_en', 'project_name', 'company_info', 'currency', 'currency_decimals', 'tax_rate', 'payment_terms',
                'ai_provider', 'ai_model', 'ai_base_url', 'ai_api_key', 'backup_dir_extra', 'backup_interval_hours', 'session_idle_hours', 'admins_manage_users',
                'ops_device_mode', 'work_sites', 'voucher_signers', 'scanner_device', 'scanner_name', 'scanner_dpi', 'scanner_color',
                'scanner_mode', 'scanner_copy', 'scanner_copy_dir', 'pr_signers', 'pr_confirm_to', 'pr_maint_manager', 'pr_dept', 'pr_site', 'pr_dir', 'archive_dir')
DEV_KEYS = {'company_name', 'company_name_en', 'project_name', 'company_info', 'currency', 'currency_decimals', 'ai_provider', 'ai_model',
            'ai_base_url', 'ai_api_key', 'admins_manage_users', 'ops_device_mode'}


@route('GET', '/api/settings', 'admin')
def r_settings(ctx):
    with db.read() as conn:
        s = core.get_settings(conn)
    key = s.get('ai_api_key') or ''
    out = {k: s.get(k, '') for k in SETTING_KEYS}
    out['ai_api_key'] = ''
    out['ai_api_key_set'] = bool(key)
    out['ai_api_key_hint'] = ('••••' + key[-4:]) if len(key) > 8 else ('••••' if key else '')
    out['lan_url'] = config.LAN_URL
    out['data_dir'] = config.DATA_DIR
    return out


@route('PUT', '/api/settings', 'admin')
def r_settings_upd(ctx):
    b = ctx.body
    if ctx.user['role'] != 'developer':
        blocked = [k for k in b if k in DEV_KEYS]
        if blocked:
            raise AppError('هذه الإعدادات خاصة بالمبرمج (مخطط النظام) فقط', 403)
    with db.tx() as conn:
        for k in SETTING_KEYS:
            if k not in b:
                continue
            v = b[k]
            if k == 'admins_manage_users':
                v = '0' if str(v) in ('0', 'false', 'False') else '1'
            if k == 'ops_device_mode' and v not in ('off', 'stock', 'all'):
                raise AppError('وضع الأجهزة غير صحيح')
            if k == 'work_sites':
                seen = []
                for x in re.split(r'[\n,،]+', str(v or '')):
                    x = text(x, 60)
                    if x and x not in seen:
                        seen.append(x)
                v = '\n'.join(seen[:30])
            if k in ('pr_dir', 'archive_dir', 'scanner_copy_dir') and text(v):
                p = os.path.abspath(os.path.expanduser(text(v, 400)))
                try:
                    os.makedirs(p, exist_ok=True)
                except OSError as e:
                    raise AppError('لا يمكن إنشاء المجلد "%s": %s' % (p, e))
                v = p
            if k == 'voucher_signers' or k == 'pr_signers':
                rows = v if isinstance(v, list) else []
                clean = [{'t': text(x.get('t'), 60), 'n': text(x.get('n'), 80)} for x in rows[:6] if isinstance(x, dict) and text(x.get('t'))]
                if not clean:
                    raise AppError('أضف توقيعاً واحداً على الأقل (المسمى الوظيفي مطلوب)')
                v = json.dumps(clean, ensure_ascii=False)
            if k == 'scanner_dpi' and str(v) not in ('150', '200', '300', '400', '600'):
                raise AppError('دقة المسح غير صحيحة')
            if k == 'scanner_color' and v not in ('color', 'gray', 'bw'):
                raise AppError('نوع الألوان غير صحيح')
            if k == 'scanner_mode' and v not in ('direct', 'dialog'):
                raise AppError('طريقة المسح غير صحيحة')
            if k == 'scanner_copy':
                v = '0' if str(v) in ('0', 'false', 'False') else '1'
            if k == 'scanner_copy_dir' and text(v):
                p = os.path.abspath(os.path.expanduser(text(v, 400)))
                try:
                    os.makedirs(p, exist_ok=True)
                    probe = os.path.join(p, '.wms_write_test')
                    with open(probe, 'w') as f:
                        f.write('ok')
                    os.remove(probe)
                except OSError as e:
                    raise AppError('لا يمكن الكتابة في المجلد "%s": %s' % (p, e))
                v = p
            if k == 'ai_api_key':
                if b.get('ai_api_key_clear'):
                    core.set_setting(conn, k, '')
                elif text(v):
                    core.set_setting(conn, k, text(v, 400))
                continue
            if k == 'currency_decimals' and str(v) not in ('0', '1', '2', '3'):
                raise AppError('عدد المنازل العشرية بين 0 و 3')
            if k in ('tax_rate', 'payment_terms'):
                core.num(v or 0, 'القيمة', min_value=0)
            if k == 'ai_provider' and v not in ('none', 'anthropic', 'gemini', 'openai'):
                raise AppError('مزود الذكاء الاصطناعي غير صحيح')
            if k == 'session_idle_hours':
                try:
                    hv = float(v or 0)
                except ValueError:
                    raise AppError('مدة إنهاء الجلسة غير صحيحة')
                if hv < 0 or hv > 720:
                    raise AppError('مدة إنهاء الجلسة بين 0 و720 ساعة (0 = بدون)')
            if k == 'backup_interval_hours':
                if core.num(v or 4, 'فترة النسخ', min_value=0.5) > 168:
                    raise AppError('فترة النسخ التلقائي يجب ألا تزيد عن 168 ساعة')
            if k == 'backup_dir_extra' and text(v):
                p = os.path.abspath(os.path.expanduser(text(v, 400)))
                if os.path.normcase(p).startswith(os.path.normcase(os.path.abspath(config.DATA_DIR))):
                    raise AppError('اختر مجلداً خارج مجلد بيانات النظام (يفضل قرصاً آخر أو فلاشة أو مجلداً سحابياً)')
                try:
                    os.makedirs(p, exist_ok=True)
                    probe = os.path.join(p, '.wms_write_test')
                    with open(probe, 'w') as f:
                        f.write('ok')
                    os.remove(probe)
                except OSError as e:
                    raise AppError('لا يمكن الكتابة في المجلد "%s": %s' % (p, e))
                v = p
            core.set_setting(conn, k, text(v, 1000))
        core.audit(conn, ctx.user, 'settings', 'system', None, 'تعديل الإعدادات')
        out = public_settings(conn)
    if any(k in b for k in ('ai_provider', 'ai_model', 'ai_base_url')):
        with db.read() as conn:
            agent.warm_up(core.get_settings(conn))      # local model: load it now, not at the first question
    return out


@route('GET', '/api/users', 'admin')
def r_users(ctx):
    with db.read() as conn:
        return [core.public_user(u) for u in db.all_rows(conn, "SELECT * FROM users ORDER BY CASE role WHEN 'developer' THEN 0 WHEN 'admin' THEN 1 ELSE 2 END, id")]


@route('POST', '/api/users', 'admin')
def r_user_add(ctx):
    with db.tx() as conn:
        return core.save_user(conn, ctx.user, ctx.body)


@route('PUT', '/api/users/:id', 'admin')
def r_user_upd(ctx):
    with db.tx() as conn:
        return core.save_user(conn, ctx.user, ctx.body, ctx.pid())


@route('GET', '/api/devices', 'admin')
def r_devices(ctx):
    with db.read() as conn:
        return db.all_rows(conn, 'SELECT d.id, d.name, d.created_at, d.last_seen, d.last_ip, d.active, u.full_name AS created_by_name '
                                 'FROM devices d LEFT JOIN users u ON u.id=d.created_by ORDER BY d.id DESC')


@route('POST', '/api/devices/pair-code', 'developer')
def r_pair_code(ctx):
    """رمز مؤقت (30 دقيقة) يعطيه المبرمج لمدير النظام لاعتماد جهاز جديد للعمليات"""
    code = '%06d' % secrets.randbelow(10 ** 6)
    exp = (datetime.datetime.now() + datetime.timedelta(minutes=30)).strftime('%Y-%m-%d %H:%M:%S')
    with db.tx() as conn:
        core.set_setting(conn, 'device_pair', '%s|%s' % (hashlib.sha256(code.encode()).hexdigest(), exp))
    return {'code': code, 'expires': exp}


@route('POST', '/api/devices/register', 'admin')
def r_device_register(ctx):
    name = core.req_text(ctx.body.get('name'), 'اسم الجهاز', 80)
    token = secrets.token_urlsafe(32)
    if ctx.user['role'] != 'developer':
        time.sleep(0.5)
        with db.read() as conn:
            pair = core.get_settings(conn).get('device_pair') or ''
        h, _, exp = pair.partition('|')
        code = text(ctx.body.get('code'), 10)
        if not h or exp < core.now_ts() or not secrets.compare_digest(hashlib.sha256(code.encode()).hexdigest(), h):
            raise AppError('رمز اعتماد الجهاز غير صحيح أو منتهي. اطلب رمزاً جديداً من المبرمج.', 403)
    with db.tx() as conn:
        if ctx.user['role'] != 'developer':
            core.set_setting(conn, 'device_pair', '')
        did = conn.execute('INSERT INTO devices(name, token_hash, created_by, created_at, last_seen, last_ip) VALUES (?,?,?,?,?,?)',
                           (name, hashlib.sha256(token.encode()).hexdigest(), ctx.user['id'], core.now_ts(), core.now_ts(),
                            ctx.handler.client_address[0])).lastrowid
        core.audit(conn, ctx.user, 'device', 'system', did, 'اعتماد جهاز عمليات: %s (%s)' % (name, ctx.handler.client_address[0]))
    ctx.headers.append(('Set-Cookie', '%s=%s; Path=/; HttpOnly; SameSite=Lax; Max-Age=%d%s' % (DEVICE_COOKIE, token, 5 * 365 * 86400, '; Secure' if config.HTTPS else '')))
    return {'id': did}


@route('POST', '/api/devices/:id/revoke', 'admin')
def r_device_revoke(ctx):
    with db.tx() as conn:
        conn.execute('UPDATE devices SET active=0 WHERE id=?', (ctx.pid(),))
        core.audit(conn, ctx.user, 'device', 'system', ctx.pid(), 'إلغاء اعتماد جهاز')
    return {'ok': True}


@route('GET', '/api/backups', 'admin')
def r_backups(ctx):
    return {'status': backup.status(), 'backups': backup.list_files(config.BACKUP_DIR, 'zip'),
            'excel': backup.list_files(backup.excel_dir(), 'xlsx')}


@route('POST', '/api/backups', 'admin')
def r_backup_now(ctx):
    res = backup.make_backup('manual')
    with db.tx() as conn:
        core.audit(conn, ctx.user, 'backup', 'system', None, (res or {}).get('name') or '')
    return res


@route('GET', '/api/backups/file/:name', 'admin')
def r_backup_download(ctx):
    p = backup.file_path(ctx.params['name'], 'zip')
    if not p:
        raise AppError('النسخة غير موجودة', 404)
    with open(p, 'rb') as f:
        return FileResponse(f.read(), ctx.params['name'], 'application/zip')


@route('GET', '/api/backups/excel/:name', 'admin')
def r_backup_excel(ctx):
    p = backup.file_path(ctx.params['name'], 'xlsx')
    if not p:
        raise AppError('الملف غير موجود', 404)
    with open(p, 'rb') as f:
        return FileResponse(f.read(), ctx.params['name'], XLSX_MIME)


@route('GET', '/api/export/full', 'export')
def r_export_full(ctx):
    core.need(ctx.user, 'costs_view')
    return FileResponse(backup.excel_snapshot(), 'نسخة كاملة من بيانات المستودع %s.xlsx' % core.today(), XLSX_MIME)


@route('POST', '/api/backups/restore', 'developer')
def r_restore(ctx):
    if text(ctx.body.get('confirm')).lower() not in ('استعادة', 'restore'):
        raise AppError('اكتب كلمة "استعادة" للتأكيد')
    p = backup.file_path(text(ctx.body.get('name')), 'zip')
    if not p:
        raise AppError('النسخة غير موجودة', 404)
    return backup.restore(p, ctx.user)


@route('GET', '/api/system/update', 'developer')
def r_sysupdate_status(ctx):
    return selfupdate.status()


@route('POST', '/api/system/update', 'developer')
def r_sysupdate(ctx):
    """تحديث البرنامج من ملف موقّع يرفعه المبرمج — يتطلب كلمة المرور مرة أخرى"""
    ip = ctx.handler.client_address[0]
    with db.read() as conn:
        mins = core.login_locked(conn, ctx.user['username'], ip)
    if mins:
        raise AppError('تم إيقاف الدخول مؤقتاً بسبب محاولات خاطئة متكررة. حاول بعد %d دقيقة.' % mins, 429, 'locked')
    with db.tx() as conn:
        u = db.one(conn, 'SELECT * FROM users WHERE id=?', (ctx.user['id'],))
        ok = core.check_pw(ctx.body.get('password') or '', u['pw_hash'], u['pw_salt'])
        if not ok:
            conn.execute('INSERT INTO login_fails(username, ip, ts) VALUES (?,?,?)', (u['username'].lower(), ip, core.now_ts()))
            core.audit(conn, u, 'update_fail', 'system', None, 'كلمة مرور خاطئة عند تحديث النظام من %s' % ip)
    if not ok:
        time.sleep(0.6)
        raise AppError('كلمة المرور غير صحيحة')
    raw = _decode_upload(ctx.body, config.MAX_BODY)
    try:
        res = selfupdate.start(raw, ctx.user['full_name'], ctx.body.get('with_training', True) not in (False, 0, '0', 'false'))
    except AppError as e:
        with db.tx() as conn:
            core.audit(conn, ctx.user, 'update_fail', 'system', None, 'رُفض ملف التحديث %s: %s' % (text(ctx.body.get('filename'), 120), e.message))
        raise
    with db.tx() as conn:
        core.audit(conn, ctx.user, 'update', 'system', None, 'تحديث النظام من %s إلى %s (من الإعدادات)' % (res['current'], res['version']))
    return res


@route('POST', '/api/backups/restore-upload', 'developer')
def r_restore_upload(ctx):
    if text(ctx.body.get('confirm')).lower() not in ('استعادة', 'restore'):
        raise AppError('اكتب كلمة "استعادة" للتأكيد')
    raw = _decode_upload(ctx.body, config.MAX_BODY)
    fd, tmp = tempfile.mkstemp(suffix='.upload')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(raw)
        return backup.restore(tmp, ctx.user)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


@route('POST', '/api/backups/open-folder', 'admin')
def r_open_folder(ctx):
    if not ctx.handler._is_local():
        raise AppError('فتح المجلد يعمل فقط من الجهاز الذي يعمل عليه النظام. المسار: %s' % config.BACKUP_DIR)
    which = text(ctx.body.get('which')) or 'backups'
    st = backup.status()
    path = {'backups': config.BACKUP_DIR, 'excel': backup.excel_dir(), 'data': config.DATA_DIR,
            'extra': st['extra_dir']}.get(which) or config.BACKUP_DIR
    backup.open_folder(path)
    return {'ok': True, 'path': path}


@route('POST', '/api/settings/logo', 'developer')
def r_logo_upload(ctx):
    ext = os.path.splitext(text(ctx.body.get('filename')).lower())[1]
    if ext not in LOGO_EXT:
        raise AppError('الشعار يجب أن يكون صورة PNG أو JPG')
    raw = _decode_upload(ctx.body, 3 * 1024 * 1024)
    old = logo_path()
    if old:
        os.remove(old)
    with open(os.path.join(config.DATA_DIR, 'logo' + ('.jpg' if ext == '.jpeg' else ext)), 'wb') as f:
        f.write(raw)
    with db.tx() as conn:
        core.audit(conn, ctx.user, 'logo', 'system', None, 'تغيير الشعار')
    return {'ok': True}


@route('DELETE', '/api/settings/logo', 'developer')
def r_logo_reset(ctx):
    old = logo_path()
    if old:
        os.remove(old)
    return {'ok': True}


BUSINESS_TABLES = ['fleet_ops', 'request_refs', 'waste_pickups', 'lube_entries', 'lube_days', 'model_compartments', 'machine_compartments', 'tire_depths', 'tire_specs', 'get_events', 'get_sets', 'comp_events', 'machine_components', 'comp_templates', 'oil_samples', 'pm_services', 'pm_plan_items', 'pm_plans', 'meter_readings', 'work_completions', 'login_fails', 'devices', 'unit_events', 'units', 'stock_ledger', 'voucher_lines', 'invoice_charges', 'payments', 'pr_lines', 'stocktake_lines', 'status_history', 'attachments',
                   'vouchers', 'invoices', 'purchase_requests', 'work_orders', 'stocktakes', 'items', 'machines', 'employees',
                   'suppliers', 'categories', 'counters', 'audit_log']


@route('POST', '/api/reset', 'developer')
def r_reset(ctx):
    if text(ctx.body.get('confirm')).lower() not in ('مسح', 'reset'):
        raise AppError('اكتب كلمة "مسح" للتأكيد')
    name = (backup.make_backup('before-reset') or {}).get('name')
    with db.tx() as conn:
        files = [r['stored'] for r in db.all_rows(conn, 'SELECT stored FROM attachments')]
        conn.execute('PRAGMA defer_foreign_keys=ON')
        conn.execute('UPDATE fluids SET item_id=NULL')       # تبقى تعريفات السوائل ونقاط التزويد، ويُفك ربطها بالأصناف
        for t in BUSINESS_TABLES:
            conn.execute('DELETE FROM %s' % t)
        conn.execute("DELETE FROM sessions WHERE user_id NOT IN (SELECT id FROM users WHERE role='developer')")
        conn.execute("DELETE FROM users WHERE role<>'developer'")
        conn.execute("DELETE FROM sqlite_sequence WHERE name<>'users'")
        core.ensure_default_categories(conn)
        core.audit(conn, ctx.user, 'reset', 'system', None, 'إعادة ضبط النظام — نسخة احتياطية: %s' % name)
    for f in files:
        try:
            os.remove(os.path.join(config.ATTACH_DIR, f))
        except OSError:
            pass
    return {'ok': True, 'backup': name}


# ================================================================ الترقيم، العهد، إنجازات العمل، سجل الصرف اليومي
@route('GET', '/api/numbering', 'admin')
def r_numbering(ctx):
    with db.read() as conn:
        return {'items': core.numbering_info(conn)}


@route('PUT', '/api/numbering', 'admin')
def r_numbering_save(ctx):
    with db.tx() as conn:
        return {'items': core.save_numbering(conn, ctx.user, ctx.body.get('items'))}


@route('GET', '/api/custody', ('vouchers_view', 'issue_create', 'return_create'))
def r_custody(ctx):
    with db.read() as conn:
        return extra.list_custody(conn, ctx.query)


@route('GET', '/api/employees/:id/custody', ('vouchers_view', 'issue_create', 'return_create', 'master_data'))
def r_emp_custody(ctx):
    with db.read() as conn:
        return extra.employee_custody(conn, ctx.pid())


WC_READ = ('units_view', 'units_manage')


@route('GET', '/api/wc/repairs', WC_READ)
def r_wc_repairs(ctx):
    with db.read() as conn:
        return extra.repairs_for_wc(conn)


@route('GET', '/api/wc/prefill', WC_READ)
def r_wc_prefill(ctx):
    with db.read() as conn:
        return extra.wc_prefill(conn, int_or_none(ctx.query.get('repair')) or 0)


@route('GET', '/api/wc', WC_READ)
def r_wc_list(ctx):
    with db.read() as conn:
        return extra.list_wc(conn, ctx.query)


@route('POST', '/api/wc', 'units_manage')
def r_wc_create(ctx):
    with db.tx() as conn:
        return extra.create_wc(conn, ctx.user, ctx.body)


@route('GET', '/api/wc/:id', WC_READ)
def r_wc_get(ctx):
    with db.read() as conn:
        return extra.get_wc(conn, ctx.pid())


@route('PUT', '/api/wc/:id', 'units_manage')
def r_wc_update(ctx):
    with db.tx() as conn:
        return extra.update_wc(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/wc/:id/cancel', 'units_manage')
def r_wc_cancel(ctx):
    with db.tx() as conn:
        return extra.cancel_wc(conn, ctx.user, ctx.pid(), ctx.body.get('reason'))


# ================================================================ بوابة صيانة الأسطول
FLEET_READ = ('wo_view', 'wo_manage', 'machines_view', 'machines_manage', 'reports', 'fleet_entry', 'maint_settings')
FLEET_ENTRY = ('fleet_entry', 'wo_manage')


@route('GET', '/api/fleet/meta', FLEET_READ)
def r_fleet_meta(ctx):
    with db.read() as conn:
        return fleet.meta(conn)


@route('GET', '/api/fleet/dashboard', FLEET_READ)
def r_fleet_dash(ctx):
    with db.read() as conn:
        return fleet.dashboard(conn, ctx.query)


@route('GET', '/api/fleet/overview', FLEET_READ)
def r_fleet_overview(ctx):
    with db.read() as conn:
        return fleet.overview(conn, ctx.query)


@route('GET', '/api/fleet/day', FLEET_READ)
def r_fleet_day(ctx):
    with db.read() as conn:
        return fleet.day_sheet(conn, ctx.query)


@route('POST', '/api/fleet/day', FLEET_ENTRY)
def r_fleet_day_save(ctx):
    with db.tx() as conn:
        return core.once(conn, ctx.user, ctx.body.get('client_ref'), 'fleet_day', _ref_payload(ctx.body), lambda: fleet.save_day(conn, ctx.user, ctx.body))


@route('DELETE', '/api/fleet/ops/:id', FLEET_ENTRY)
def r_fleet_op_del(ctx):
    with db.tx() as conn:
        return fleet.delete_op(conn, ctx.user, ctx.pid())


@route('GET', '/api/fleet/wo', FLEET_READ)
def r_fleet_wo_list(ctx):
    with db.read() as conn:
        return fleet.list_wo(conn, ctx.query)


@route('GET', '/api/fleet/wo/:id', FLEET_READ)
def r_fleet_wo_get(ctx):
    with db.read() as conn:
        return fleet.get_wo(conn, ctx.pid())


@route('POST', '/api/fleet/wo', FLEET_ENTRY)
def r_fleet_wo_new(ctx):
    with db.tx() as conn:
        return core.once(conn, ctx.user, ctx.body.get('client_ref'), 'fleet_wo', _ref_payload(ctx.body), lambda: fleet.create_wo(conn, ctx.user, ctx.body))


@route('PUT', '/api/fleet/wo/:id', FLEET_ENTRY)
def r_fleet_wo_upd(ctx):
    with db.tx() as conn:
        return fleet.update_wo(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/fleet/wo/:id/close', FLEET_ENTRY)
def r_fleet_wo_close(ctx):
    with db.tx() as conn:
        return fleet.close_wo(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/fleet/wo/:id/cancel', 'wo_manage')
def r_fleet_wo_cancel(ctx):
    with db.tx() as conn:
        return fleet.cancel_wo(conn, ctx.user, ctx.pid(), ctx.body.get('reason'))


@route('GET', '/api/fleet/register', FLEET_READ)
def r_fleet_register(ctx):
    with db.read() as conn:
        return fleet.register(conn, ctx.query)


@route('PUT', '/api/fleet/register/:id', ('machines_manage', 'maint_settings'))
def r_fleet_register_save(ctx):
    with db.tx() as conn:
        return fleet.save_register(conn, ctx.user, ctx.pid(), ctx.body)


@route('GET', '/api/fleet/components', FLEET_READ)
def r_fleet_comps(ctx):
    with db.read() as conn:
        return {'rows': fleet.components(conn, ctx.query), 'templates': fleet.life_templates(conn)}


@route('PUT', '/api/fleet/life', 'maint_settings')
def r_fleet_life(ctx):
    with db.tx() as conn:
        return fleet.save_life(conn, ctx.user, ctx.body)


@route('GET', '/api/fleet/parts', FLEET_READ)
def r_fleet_parts(ctx):
    with db.read() as conn:
        return fleet.parts_availability(conn, ctx.query)


@route('GET', '/api/fleet/settings', FLEET_READ)
def r_fleet_settings(ctx):
    with db.read() as conn:
        return fleet.get_settings(conn)


@route('PUT', '/api/fleet/settings', 'maint_settings')
def r_fleet_settings_save(ctx):
    with db.tx() as conn:
        return fleet.save_settings(conn, ctx.user, ctx.body)


@route('GET', '/api/fleet/export', FLEET_READ)
def r_fleet_export(ctx):
    core.need(ctx.user, 'export')
    with db.read() as conn:
        data, name = fleetxlsx.export(conn, ctx.query, costs=core.has(ctx.user, 'costs_view'))
    return FileResponse(data, name, XLSX_MIME)


# ================================================================ الزيوت والشحوم والسوائل
OIL_READ = ('wo_view', 'wo_manage', 'machines_view', 'machines_manage', 'reports', 'issue_create', 'maint_settings')


@route('GET', '/api/oils/meta', OIL_READ)
def r_oil_meta(ctx):
    with db.read() as conn:
        return oils.meta(conn)


@route('GET', '/api/oils/summary', OIL_READ)
def r_oil_summary(ctx):
    with db.read() as conn:
        return oils.summary(conn, ctx.query)


@route('GET', '/api/oils/matrix', OIL_READ)
def r_oil_matrix(ctx):
    with db.read() as conn:
        return oils.matrix(conn, ctx.query)


@route('GET', '/api/oils/export', OIL_READ)
def r_oil_export(ctx):
    with db.read() as conn:
        data, name = oils.export_xlsx(conn, ctx.query)
    return FileResponse(data, name, XLSX_MIME)


@route('GET', '/api/oils/entries', OIL_READ)
def r_oil_entries(ctx):
    with db.read() as conn:
        return oils.list_entries(conn, ctx.query)


@route('GET', '/api/oils/day', OIL_READ)
def r_oil_day(ctx):
    with db.read() as conn:
        return oils.day_sheet(conn, int(ctx.query.get('point_id') or 0), ctx.query.get('date') or core.today())


def _ref_payload(body):
    """محتوى الحفظ بدون مرجعه — للتأكد أن إعادة الإرسال بنفس المرجع تحمل نفس البيانات"""
    return {k: v for k, v in (body or {}).items() if k != 'client_ref'}


@route('POST', '/api/oils/entries', ('wo_manage', 'machines_manage'))
def r_oil_save(ctx):
    with db.tx() as conn:
        return core.once(conn, ctx.user, ctx.body.get('client_ref'), 'oils', _ref_payload(ctx.body), lambda: oils.save_entries(conn, ctx.user, ctx.body))


@route('POST', '/api/oils/none', ('wo_manage', 'machines_manage'))
def r_oil_none(ctx):
    with db.tx() as conn:
        return core.once(conn, ctx.user, ctx.body.get('client_ref'), 'oils_none', _ref_payload(ctx.body), lambda: oils.mark_none(conn, ctx.user, ctx.body))


@route('POST', '/api/oils/entries/:id/cancel', ('wo_manage', 'machines_manage'))
def r_oil_cancel(ctx):
    with db.tx() as conn:
        return oils.cancel_entry(conn, ctx.user, ctx.pid(), ctx.body.get('reason'))


@route('POST', '/api/oils/issue', 'issue_create')
def r_oil_issue(ctx):
    with db.tx() as conn:
        return oils.issue_to_point(conn, ctx.user, ctx.body)


@route('GET', '/api/oils/forecast', OIL_READ)
def r_oil_forecast(ctx):
    with db.read() as conn:
        return oils.forecast(conn, int(ctx.query.get('days') or 30))


@route('GET', '/api/oils/specs', OIL_READ)
def r_oil_specs(ctx):
    with db.read() as conn:
        if ctx.query.get('machine_id'):
            return oils.machine_specs(conn, int(ctx.query['machine_id']))
        return oils.list_specs(conn, ctx.query.get('model') or None)


@route('PUT', '/api/oils/specs', 'maint_settings')
def r_oil_specs_save(ctx):
    with db.tx() as conn:
        return oils.save_specs(conn, ctx.user, ctx.body.get('model'), ctx.body.get('rows'))


@route('GET', '/api/oils/machine-specs/:id', OIL_READ)
def r_oil_machine_specs(ctx):
    with db.read() as conn:
        return oils.machine_extra_specs(conn, ctx.pid())


@route('PUT', '/api/oils/machine-specs/:id', 'maint_settings')
def r_oil_machine_specs_save(ctx):
    with db.tx() as conn:
        return oils.save_machine_specs(conn, ctx.user, ctx.pid(), ctx.body.get('rows'))


@route('POST', '/api/oils/specs/copy', 'maint_settings')
def r_oil_specs_copy(ctx):
    with db.tx() as conn:
        return oils.copy_specs(conn, ctx.user, ctx.body.get('model') or '', ctx.body.get('targets'))


@route('POST', '/api/oils/fluids', 'maint_settings')
def r_oil_fluid_add(ctx):
    with db.tx() as conn:
        return oils.save_fluid(conn, ctx.user, ctx.body)


@route('PUT', '/api/oils/fluids/:id', 'maint_settings')
def r_oil_fluid_upd(ctx):
    with db.tx() as conn:
        return oils.save_fluid(conn, ctx.user, ctx.body, ctx.pid())


@route('POST', '/api/oils/points', 'maint_settings')
def r_oil_point_add(ctx):
    with db.tx() as conn:
        return oils.save_point(conn, ctx.user, ctx.body)


@route('PUT', '/api/oils/points/:id', 'maint_settings')
def r_oil_point_upd(ctx):
    with db.tx() as conn:
        return oils.save_point(conn, ctx.user, ctx.body, ctx.pid())


@route('GET', '/api/oils/incoming', OIL_READ)
def r_oil_incoming(ctx):
    with db.read() as conn:
        return oils.incoming(conn, ctx.query)


@route('GET', '/api/oils/waste', OIL_READ)
def r_oil_waste(ctx):
    with db.read() as conn:
        return oils.waste_overview(conn, ctx.query)


@route('POST', '/api/oils/waste/pickups', ('wo_manage', 'machines_manage'))
def r_oil_pickup(ctx):
    with db.tx() as conn:
        return oils.save_pickup(conn, ctx.user, ctx.body)


@route('POST', '/api/oils/waste/pickups/:id/cancel', ('wo_manage', 'machines_manage'))
def r_oil_pickup_cancel(ctx):
    with db.tx() as conn:
        return oils.cancel_pickup(conn, ctx.user, ctx.pid(), ctx.body.get('reason'))


@route('PUT', '/api/oils/waste/tanks', 'maint_settings')
def r_oil_wtanks(ctx):
    with db.tx() as conn:
        return oils.save_waste_tanks(conn, ctx.user, ctx.body)


@route('PUT', '/api/oils/settings', 'maint_settings')
def r_oil_settings(ctx):
    with db.tx() as conn:
        for k in oils.SETTINGS:
            if k in ctx.body:
                v = core.num(ctx.body[k], k, min_value=0)
                conn.execute('INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)', (k, ('%g' % v)))
        core.audit(conn, ctx.user, 'update', 'settings', None, 'إعدادات الزيوت')
    return {'ok': True}


@route('POST', '/api/wc/:id/invoice', 'units_manage')
def r_wc_invoice(ctx):
    with db.tx() as conn:
        return extra.attach_wc_invoice(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/wc/:id/after', 'units_manage')
def r_wc_after(ctx):
    with db.tx() as conn:
        return extra.set_wc_after(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/wc/:id/archive', WC_READ)
def r_wc_archive(ctx):
    html = text(ctx.body.get('html'), 3000000)
    if not html:
        raise AppError('لا يوجد محتوى للحفظ')
    return {'path': archive_print('wc', ctx.pid(), html)}


DAILY_READ = ('vouchers_view', 'reports')


@route('GET', '/api/daily-log', DAILY_READ)
def r_daily(ctx):
    with db.read() as conn:
        return extra.daily_log(conn, ctx.query)


@route('GET', '/api/daily-log/rows', DAILY_READ)
def r_daily_rows(ctx):
    with db.read() as conn:
        return extra.daily_rows_range(conn, ctx.query)


@route('GET', '/api/repaired', ('units_view', 'units_manage', 'items_view'))
def r_repaired(ctx):
    with db.read() as conn:
        return extra.repaired_parts(conn, ctx.query)


@route('GET', '/api/machines/:id/log', ('machines_view', 'reports', 'costs_view'))
def r_machine_log(ctx):
    with db.read() as conn:
        return extra.machine_log(conn, ctx.pid(), ctx.query)


# ================================================================ الصيانة الوقائية
PM_READ = ('machines_view', 'wo_view', 'wo_manage', 'machines_manage', 'issue_create')


@route('GET', '/api/pm/meta', PM_READ)
def r_pm_meta(ctx):
    with db.read() as conn:
        return pm.meta(conn)


@route('GET', '/api/pm/due', PM_READ)
def r_pm_due(ctx):
    with db.read() as conn:
        return pm.due_board(conn)


@route('GET', '/api/pm/forecast', PM_READ)
def r_pm_forecast(ctx):
    with db.read() as conn:
        return pm.forecast(conn, ctx.query.get('days') or 14)


@route('GET', '/api/pm/plans/:id', PM_READ)
def r_pm_plans(ctx):
    with db.read() as conn:
        return pm.get_plans(conn, ctx.pid())


@route('PUT', '/api/pm/plans/:id', 'maint_settings')
def r_pm_plans_save(ctx):
    with db.tx() as conn:
        return pm.save_plans(conn, ctx.user, ctx.pid(), ctx.body.get('plans'))


@route('POST', '/api/pm/plans/:id/copy', 'maint_settings')
def r_pm_plans_copy(ctx):
    with db.tx() as conn:
        return pm.copy_plans(conn, ctx.user, ctx.pid(), ctx.body.get('targets'))


@route('GET', '/api/pm/kit-fluids/:id', PM_READ)
def r_pm_kit_fluids(ctx):
    with db.read() as conn:
        return {'fluids': oils.pm_fluids(conn, ctx.pid(), int_or_none(ctx.query.get('level')) or 0), 'points': oils.list_points(conn, active_only=True)}


@route('GET', '/api/pm/kit/:id', PM_READ)
def r_pm_kit(ctx):
    with db.read() as conn:
        return pm.kit(conn, ctx.pid(), int_or_none(ctx.query.get('level')) or 0)


@route('POST', '/api/pm/meters', ('machines_manage', 'wo_manage', 'issue_create'))
def r_pm_meters(ctx):
    with db.tx() as conn:
        return core.once(conn, ctx.user, ctx.body.get('client_ref'), 'meters', _ref_payload(ctx.body), lambda: pm.save_readings(conn, ctx.user, ctx.body.get('readings')))


@route('GET', '/api/pm/services', PM_READ)
def r_pm_services(ctx):
    with db.read() as conn:
        return pm.list_services(conn, ctx.query)


@route('POST', '/api/pm/services', ('issue_create', 'machines_manage', 'wo_manage'))
def r_pm_service_add(ctx):
    with db.tx() as conn:
        return pm.create_service(conn, ctx.user, ctx.body)


@route('POST', '/api/pm/services/:id/cancel', ('machines_manage', 'wo_manage'))
def r_pm_service_cancel(ctx):
    with db.tx() as conn:
        return pm.cancel_service(conn, ctx.user, ctx.pid(), ctx.body.get('reason'))


@route('GET', '/api/pm/samples', PM_READ)
def r_pm_samples(ctx):
    with db.read() as conn:
        return pm.list_samples(conn, ctx.query)


@route('POST', '/api/pm/samples', ('wo_manage', 'machines_manage'))
def r_pm_sample_add(ctx):
    with db.tx() as conn:
        return pm.save_sample(conn, ctx.user, ctx.body)


@route('GET', '/api/pm/samples/:id', PM_READ)
def r_pm_sample(ctx):
    with db.read() as conn:
        return pm.get_sample(conn, ctx.pid())


@route('PUT', '/api/pm/samples/:id', ('wo_manage', 'machines_manage'))
def r_pm_sample_save(ctx):
    with db.tx() as conn:
        return pm.save_sample(conn, ctx.user, ctx.body, ctx.pid())


@route('DELETE', '/api/pm/samples/:id', ('wo_manage', 'machines_manage'))
def r_pm_sample_del(ctx):
    with db.tx() as conn:
        return pm.delete_sample(conn, ctx.user, ctx.pid())


@route('POST', '/api/pm/sos-read', ('wo_manage', 'machines_manage'))
def r_pm_sos_read(ctx):
    """قراءة تقرير S.O.S (PDF) ← نموذج معبّأ للمعاينة. لا يحفظ شيئاً"""
    raw = _decode_upload(ctx.body, config.MAX_ATTACHMENT)
    with db.read() as conn:
        r = sosimport.preview(conn, ctx.user, raw, ctx.body.get('machine_id'), text(ctx.body.get('compartment'), 60))
    r['filename'] = os.path.basename(text(ctx.body.get('filename'), 200).replace('\\', '/')) or 'sos.pdf'
    return r


@route('POST', '/api/pm/sos-import', ('wo_manage', 'machines_manage'))
def r_pm_sos_import(ctx):
    """حفظ العينة بعد مراجعة المستخدم، ثم إرفاق ملف التقرير بها تلقائياً"""
    raw = _decode_upload(ctx.body, config.MAX_ATTACHMENT)
    fname = os.path.basename(text(ctx.body.get('filename'), 200).replace('\\', '/')) or 'sos.pdf'
    if os.path.splitext(fname)[1].lower() != '.pdf':
        fname += '.pdf'
    with db.tx() as conn:
        r = sosimport.commit(conn, ctx.user, ctx.body)
    r['attachment_id'] = _store_attachment(ctx.user, 'sos', r['id'], fname, raw, '.pdf')
    r['copy'] = archive_attachment('sos', r['id'], fname, raw)
    return r


@route('GET', '/api/pm/sos-legacy', 'maint_settings')
def r_pm_sos_legacy(ctx):
    """خطة تحويل العينات القديمة (المفاتيح الثابتة) إلى أسماء الحجرات — بلا حفظ"""
    with db.read() as conn:
        return sosimport.legacy_plan(conn, ctx.user)


@route('POST', '/api/pm/sos-legacy', 'maint_settings')
def r_pm_sos_legacy_apply(ctx):
    with db.tx() as conn:
        return sosimport.legacy_apply(conn, ctx.user, ctx.body.get('changes'))


@route('GET', '/api/pm/samples-pending', PM_READ)
def r_pm_samples_pending(ctx):
    with db.read() as conn:
        return pm.pending_samples(conn)


# ================================================================ المكونات الرئيسية
COMP_READ = ('machines_view', 'wo_view', 'wo_manage', 'machines_manage', 'units_view', 'units_manage')
COMP_EDIT = ('machines_manage', 'wo_manage', 'units_manage')


@route('GET', '/api/comp/meta', COMP_READ)
def r_comp_meta(ctx):
    with db.read() as conn:
        out = comp.classes_summary(conn)
    out['kinds'] = comp.KINDS
    out['class_labels'] = comp.CLASSES
    return out


@route('GET', '/api/comp/matrix', COMP_READ)
def r_comp_matrix(ctx):
    with db.read() as conn:
        return comp.matrix(conn, text(ctx.query.get('class')))


@route('GET', '/api/comp/analysis', COMP_READ)
def r_comp_analysis(ctx):
    with db.read() as conn:
        return comp.analysis(conn, text(ctx.query.get('class')))


@route('GET', '/api/comp/templates', COMP_READ)
def r_comp_templates(ctx):
    with db.read() as conn:
        return comp.templates(conn, text(ctx.query.get('class')))


@route('POST', '/api/comp/parts', 'machines_manage')
def r_comp_part_add(ctx):
    with db.tx() as conn:
        return comp.add_part(conn, ctx.user, text(ctx.body.get('class')), ctx.body.get('name'), int_or_none(ctx.body.get('machine_id')))


@route('POST', '/api/comp/parts/remove', 'machines_manage')
def r_comp_part_remove(ctx):
    with db.tx() as conn:
        return comp.remove_part(conn, ctx.user, text(ctx.body.get('class')), ctx.body.get('name'), int_or_none(ctx.body.get('machine_id')))


@route('POST', '/api/comp/parts/rename', 'machines_manage')
def r_comp_part_rename(ctx):
    with db.tx() as conn:
        return comp.rename_part(conn, ctx.user, text(ctx.body.get('class')), ctx.body.get('old'), ctx.body.get('new'))


# ================================================================ الجهاز الاحتياطي اللحظي
STANDBY_FREE = {'/api/login', '/api/logout', '/api/replica/promote', '/api/replica/resync', '/api/replica/join', '/api/system/update'}


def _repl_auth(ctx):
    if not replica.check_token(ctx.handler.headers.get('X-Replica-Token')):
        raise AppError('مفتاح الربط غير صحيح أو التزامن غير مفعّل على هذا الجهاز', 403)


@route('GET', '/api/replica/ping', 'public')
def r_repl_ping(ctx):
    _repl_auth(ctx)
    return {'ok': True, 'version': config.VERSION, 'role': replica.role()}


@route('GET', '/api/replica/changes', 'public')
def r_repl_changes(ctx):
    _repl_auth(ctx)
    since = core.int_or_none(ctx.query.get('since')) or 0
    upto = core.int_or_none(ctx.query.get('upto'))
    return replica.changes(since, upto, client_ip=ctx.handler.client_address[0])


@route('GET', '/api/replica/snapshot', 'public')
def r_repl_snapshot(ctx):
    _repl_auth(ctx)
    data, seq = replica.snapshot_file()
    ctx.headers += [('X-Repl-Seq', str(seq)), ('X-Repl-Epoch', replica.state()['epoch'])]
    return FileResponse(data, 'snapshot.db', 'application/octet-stream')


@route('GET', '/api/replica/file', 'public')
def r_repl_file(ctx):
    _repl_auth(ctx)
    data, h = replica.file_bytes(ctx.query.get('name'))
    if data is None:
        raise AppError('الملف غير موجود', 404)
    ctx.headers.append(('X-SHA256', h))
    return FileResponse(data, 'file.bin', 'application/octet-stream')


@route('GET', '/api/replica/digest', 'public')
def r_repl_digest(ctx):
    _repl_auth(ctx)
    return replica.primary_digest()


# ================================================================ تنبيهات الهاتف (ntfy)
@route('GET', '/api/notify/me')
def r_notify_me(ctx):
    with db.read() as conn:
        return notify.my(conn, ctx.user)


@route('POST', '/api/notify/me')
def r_notify_me_save(ctx):
    with db.tx() as conn:
        return notify.save_my(conn, ctx.user, ctx.body)


@route('POST', '/api/notify/me/reset')
def r_notify_me_reset(ctx):
    with db.tx() as conn:
        return notify.reset_topic(conn, ctx.user)


@route('POST', '/api/notify/me/test')
def r_notify_me_test(ctx):
    with db.read() as conn:
        return notify.send_test(conn, ctx.user)


@route('GET', '/api/notify/settings', 'admin')
def r_notify_settings(ctx):
    with db.read() as conn:
        return notify.admin_get(conn)


@route('POST', '/api/notify/settings', 'admin')
def r_notify_settings_save(ctx):
    with db.tx() as conn:
        return notify.admin_save(conn, ctx.user, ctx.body)


@route('POST', '/api/notify/run', 'admin')
def r_notify_run(ctx):
    n = notify.run_once(force_daily=bool(ctx.body.get('daily')))
    with db.read() as conn:
        out = notify.admin_get(conn)
    out['sent_now'] = n
    return out


@route('GET', '/api/replica/status', 'admin')
def r_repl_status(ctx):
    return replica.status()


def _repl_call(fn, *a):
    try:
        return fn(*a)
    except replica.db_error as e:
        raise AppError(str(e))


@route('POST', '/api/replica/enable', 'admin')
def r_repl_enable(ctx):
    with db.tx() as conn:
        core.audit(conn, ctx.user, 'update', 'replica', None, 'تفعيل التزامن مع جهاز احتياطي')
    return _repl_call(replica.enable, ctx.user)


@route('POST', '/api/replica/token', 'admin')
def r_repl_token(ctx):
    with db.tx() as conn:
        core.audit(conn, ctx.user, 'update', 'replica', None, 'مفتاح ربط جديد')
    return replica.new_token()


@route('POST', '/api/replica/disable', 'admin')
def r_repl_disable(ctx):
    with db.tx() as conn:
        core.audit(conn, ctx.user, 'update', 'replica', None, 'إيقاف التزامن')
    return replica.disable()


@route('POST', '/api/replica/join', 'admin')
def r_repl_join(ctx):
    if (ctx.body.get('confirm') or '').strip() != 'احتياطي':
        raise AppError('اكتب كلمة «احتياطي» للتأكيد — ستُستبدل بيانات هذا الجهاز ببيانات الجهاز الرئيسي')
    try:
        backup.make_backup('before-standby', excel=False)
    except Exception as e:
        log_error('backup before standby: %s' % e)
    return _repl_call(replica.join, ctx.body.get('primary_url'), ctx.body.get('token'))


@route('POST', '/api/replica/resync', 'admin')
def r_repl_resync(ctx):
    if not replica.is_standby():
        raise AppError('هذا الجهاز ليس احتياطياً')
    try:
        replica.full_sync()
    except Exception as e:
        raise AppError('تعذّرت المزامنة الكاملة: %s' % e)
    return replica.status()


@route('POST', '/api/replica/promote', 'admin')
def r_repl_promote(ctx):
    if (ctx.body.get('confirm') or '').strip() != 'رئيسي':
        raise AppError('اكتب كلمة «رئيسي» للتأكيد')
    st = _repl_call(replica.promote, bool(ctx.body.get('force')))
    with db.tx() as conn:
        core.audit(conn, ctx.user, 'update', 'replica', None, 'ترقية الجهاز الاحتياطي إلى رئيسي')
    return st


@route('GET', '/api/tires/map', tires.READ)
def r_tires_map(ctx):
    with db.read() as conn:
        return tires.fleet_map(conn, ctx.query)


@route('GET', '/api/tires/needs', tires.READ)
def r_tires_needs(ctx):
    with db.read() as conn:
        return tires.needs(conn, ctx.query)


@route('GET', '/api/tires/positions/:id', tires.READ)
def r_tires_positions(ctx):
    with db.read() as conn:
        m = db.one(conn, 'SELECT * FROM machines WHERE id=?', (ctx.pid(),))
        if not m:
            raise core.AppError('الآلية غير موجودة', 404)
        return {'positions': tires.positions_for(m), 'class': tires.class_of(m)}


@route('POST', '/api/tires/specs', 'units_manage')
def r_tires_specs(ctx):
    with db.tx() as conn:
        return tires.save_specs(conn, ctx.user, ctx.body.get('rows'))


@route('POST', '/api/tires/depths', ('units_manage', 'machines_manage', 'wo_manage'))
def r_tires_depths(ctx):
    with db.tx() as conn:
        return tires.add_depths(conn, ctx.user, ctx.body)


@route('GET', '/api/tires/depths/:id', tires.READ)
def r_tires_unit_depths(ctx):
    with db.read() as conn:
        return tires.unit_depths(conn, ctx.pid())


@route('DELETE', '/api/tires/depths/:id', 'units_manage')
def r_tires_depth_del(ctx):
    with db.tx() as conn:
        return tires.delete_depth(conn, ctx.user, ctx.pid())


@route('POST', '/api/tires/import/preview', 'units_manage')
def r_tires_imp_prev(ctx):
    with db.read() as conn:
        return tires.import_preview(conn, ctx.body)


@route('POST', '/api/tires/import', 'units_manage')
def r_tires_imp(ctx):
    with db.tx() as conn:
        return tires.import_commit(conn, ctx.user, ctx.body)


# ---- الإطارات على خطوتين: المستودع يصرف (/api/tyres — من الجهاز المعتمد)، والمهندس يؤكد التركيب (/api/tyre-fit)
TYRE_PEND_READ = tires.READ + ('issue_create',)


@route('GET', '/api/tires/pending', TYRE_PEND_READ)
def r_tyre_pending(ctx):
    with db.read() as conn:
        return tyreflow.pending(conn, ctx.query)


@route('GET', '/api/tires/yard', ('issue_create', 'units_view', 'units_manage'))
def r_tyre_yard(ctx):
    with db.read() as conn:
        return tyreflow.yard(conn, ctx.query)


@route('GET', '/api/tires/report', tires.READ)
def r_tyre_report(ctx):
    with db.read() as conn:
        return tyreflow.report(conn, ctx.query)


@route('POST', '/api/tyres/:id/issue', 'issue_create')
def r_tyre_issue(ctx):
    with db.tx() as conn:
        return tyreflow.issue_registered(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/tyres/:id/unissue', ('issue_create', 'return_create'))
def r_tyre_unissue(ctx):
    with db.tx() as conn:
        return tyreflow.unissue(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/tyre-fit/:id/:action', 'units_manage')
def r_tyre_fit(ctx):
    fn = {'fit': tyreflow.fit, 'reject': tyreflow.reject, 'transfer': tyreflow.transfer}.get(ctx.params['action'])
    if not fn:
        raise AppError('العملية غير معروفة', 404)
    with db.tx() as conn:
        return fn(conn, ctx.user, ctx.pid(), ctx.body)


@route('GET', '/api/get/meta', getools.READ)
def r_get_meta(ctx):
    return getools.meta()


@route('GET', '/api/get/active', getools.READ)
def r_get_active(ctx):
    with db.read() as conn:
        return getools.active(conn, ctx.query)


@route('GET', '/api/get/history', getools.READ)
def r_get_history(ctx):
    with db.read() as conn:
        return getools.history(conn, ctx.query)


@route('GET', '/api/get/analysis', getools.READ)
def r_get_analysis(ctx):
    with db.read() as conn:
        return getools.analysis(conn, ctx.query)


@route('GET', '/api/get/from-voucher/:id', getools.READ)
def r_get_fromv(ctx):
    with db.read() as conn:
        return getools.from_voucher(conn, ctx.pid())


@route('POST', '/api/get/from-voucher/:id', getools.WRITE)
def r_get_fromv_post(ctx):
    with db.tx() as conn:
        return getools.install_from_voucher(conn, ctx.user, ctx.pid(), ctx.body.get('rows'))


@route('POST', '/api/get/install', getools.WRITE)
def r_get_install(ctx):
    with db.tx() as conn:
        return getools.install(conn, ctx.user, ctx.body)


@route('POST', '/api/get/:id/remove', getools.WRITE)
def r_get_remove(ctx):
    with db.tx() as conn:
        return getools.remove(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/get/:id/flip', getools.WRITE)
def r_get_flip(ctx):
    with db.tx() as conn:
        return getools.flip(conn, ctx.user, ctx.pid(), ctx.body)


@route('PUT', '/api/get/:id', getools.WRITE)
def r_get_update(ctx):
    with db.tx() as conn:
        return getools.update(conn, ctx.user, ctx.pid(), ctx.body)


@route('POST', '/api/get/:id/cancel', ('machines_manage', 'wo_manage'))
def r_get_cancel(ctx):
    with db.tx() as conn:
        return getools.cancel(conn, ctx.user, ctx.pid())


@route('POST', '/api/comp/class', 'machines_manage')
def r_comp_class(ctx):
    with db.tx() as conn:
        return comp.set_class(conn, ctx.user, int_or_none(ctx.body.get('machine_id')), text(ctx.body.get('class')))


@route('GET', '/api/comp/components/:id', COMP_READ)
def r_comp_get(ctx):
    with db.read() as conn:
        return comp.component(conn, ctx.pid())


@route('POST', '/api/comp/components/:id/events', COMP_EDIT)
def r_comp_event_add(ctx):
    with db.tx() as conn:
        return comp.add_event(conn, ctx.user, ctx.pid(), ctx.body)


@route('PUT', '/api/comp/components/:id/serial', COMP_EDIT)
def r_comp_serial(ctx):
    with db.tx() as conn:
        return comp.set_serial(conn, ctx.user, ctx.pid(), ctx.body.get('serial_no'))


@route('PUT', '/api/comp/events/:id', COMP_EDIT)
def r_comp_event_save(ctx):
    with db.tx() as conn:
        return comp.update_event(conn, ctx.user, ctx.pid(), ctx.body)


@route('DELETE', '/api/comp/events/:id', 'machines_manage')
def r_comp_event_del(ctx):
    with db.tx() as conn:
        return comp.delete_event(conn, ctx.user, ctx.pid())


def _comp_sheets(ctx):
    raw = _decode_upload(ctx.body, 30 * 1024 * 1024)
    try:
        return xlsx.read_xlsx_all(raw)
    except Exception:
        raise AppError('تعذّرت قراءة ملف Excel (xlsx)')


@route('POST', '/api/comp/import/preview', 'machines_manage')
def r_comp_import_preview(ctx):
    sheets = _comp_sheets(ctx)
    with db.read() as conn:
        return comp.import_preview(conn, sheets)


@route('POST', '/api/comp/import', 'machines_manage')
def r_comp_import(ctx):
    sheets = _comp_sheets(ctx)
    with db.tx() as conn:
        return comp.import_commit(conn, ctx.user, sheets)


@route('GET', '/api/pm/report', PM_READ)
def r_pm_report(ctx):
    with db.read() as conn:
        return pm.report(conn, ctx.query)
