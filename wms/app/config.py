# -*- coding: utf-8 -*-
"""إعدادات التشغيل والمسارات"""
import configparser
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_DIR = os.path.join(BASE_DIR, 'static')
INI_PATH = os.path.join(BASE_DIR, 'config.ini')

_ini = configparser.ConfigParser()
try:
    _ini.read(INI_PATH, encoding='utf-8-sig')
except Exception:
    pass


def _get(section, key, default):
    try:
        v = _ini.get(section, key, fallback=default)
        return v.strip() if isinstance(v, str) else default
    except Exception:
        return default


DATA_DIR = os.environ.get('WMS_DATA') or _get('server', 'data_dir', '') or os.path.join(BASE_DIR, 'data')
if not os.path.isabs(DATA_DIR):
    DATA_DIR = os.path.join(BASE_DIR, DATA_DIR)
DB_PATH = os.path.join(DATA_DIR, 'warehouse.db')
ATTACH_DIR = os.path.join(DATA_DIR, 'attachments')
BACKUP_DIR = os.path.join(DATA_DIR, 'backups')
LOG_PATH = os.path.join(DATA_DIR, 'error.log')

HOST = os.environ.get('WMS_HOST') or _get('server', 'host', '0.0.0.0')
try:
    PORT = int(os.environ.get('WMS_PORT') or _get('server', 'port', '8080'))
except ValueError:
    PORT = 8080
# نسخة التدريب المستقلة: mode = training في config.ini (راجع app/training.py)
MODE = (os.environ.get('WMS_MODE') or _get('server', 'mode', '')).strip().lower()
TRAINING = MODE == 'training'
OPEN_BROWSER = (_get('server', 'open_browser', 'yes').lower() not in ('no', '0', 'false'))

VERSION = '1.0.0-20261216.3'
DEVELOPER = 'Eng. Hamzeh N. Tarawneh'
DEVELOPER_AR = 'برمجة وتطوير: Eng. Hamzeh N. Tarawneh'
MAX_BODY = 40 * 1024 * 1024          # أقصى حجم طلب (للمرفقات)
MAX_ATTACHMENT = 20 * 1024 * 1024    # أقصى حجم مرفق
KEEP_BACKUPS = 30                    # عدد النسخ الاحتياطية المحفوظة
SESSION_DAYS = 30
SSL_CERT = _get('server', 'ssl_cert', '').strip()
SSL_KEY = _get('server', 'ssl_key', '').strip()
if SSL_CERT and not os.path.isabs(SSL_CERT):
    SSL_CERT = os.path.join(BASE_DIR, SSL_CERT)
if SSL_KEY and not os.path.isabs(SSL_KEY):
    SSL_KEY = os.path.join(BASE_DIR, SSL_KEY)
HTTPS = bool(SSL_CERT and SSL_KEY and os.path.isfile(SSL_CERT) and os.path.isfile(SSL_KEY))
LAN_URL = ''


def ensure_dirs():
    for d in (DATA_DIR, ATTACH_DIR, BACKUP_DIR):
        os.makedirs(d, exist_ok=True)
