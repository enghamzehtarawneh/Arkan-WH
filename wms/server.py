# -*- coding: utf-8 -*-
"""
نظام إدارة مستودع الآليات الثقيلة — التشغيل المحلي
برمجة وتطوير: Eng. Hamzeh N. Tarawneh
Run:  python server.py            (opens the browser automatically)
      python server.py --no-browser
"""
import os
import socket
import sys
import threading
import time
import webbrowser
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if sys.version_info < (3, 8):
    print('Python 3.8 or newer is required. Download it from https://www.python.org/downloads/')
    input('Press Enter to exit...')
    sys.exit(1)

from app import config, guard  # noqa: E402
guard.check_and_repair(config.BASE_DIR, config.DATA_DIR)   # قبل تحميل أي ملف آخر: استرجاع الملفات المحذوفة أو المعدّلة
from app import agent, backup, db, integrity, notify, replica, web  # noqa: E402


def safe_print(*a):
    try:
        print(*a, flush=True)
    except Exception:
        try:
            print(' '.join(str(x).encode('ascii', 'replace').decode() for x in a), flush=True)
        except Exception:
            pass


def lan_ip():
    s = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('10.255.255.255', 1))
        return s.getsockname()[0]
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return '127.0.0.1'
    finally:
        if s:
            s.close()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # على ويندوز SO_REUSEADDR يسمح بتشغيل نسختين على نفس المنفذ، لذلك نستخدم المنفذ الحصري هناك.
    # على لينكس/ماك نسمح بإعادة الاستخدام حتى يعمل النظام فوراً بعد إعادة التشغيل.
    allow_reuse_address = os.name != 'nt'

    def server_bind(self):
        if os.name == 'nt' and hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def disable_quick_edit():
    # ويندوز: النقر داخل النافذة السوداء يوقف البرنامج مؤقتاً (QuickEdit) — نعطله لهذه النافذة فقط
    if os.name != 'nt':
        return
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.GetStdHandle(-10)
        mode = ctypes.c_uint32()
        if k.GetConsoleMode(h, ctypes.byref(mode)):
            k.SetConsoleMode(h, (mode.value & ~0x0040) | 0x0080)
    except Exception:
        pass


def main():
    disable_quick_edit()
    no_browser = '--no-browser' in sys.argv or not config.OPEN_BROWSER
    db.init()
    with db.tx() as conn:
        replica.setup(conn)
    if config.TRAINING:      # نسخة التدريب: لا جهاز احتياطي ولا تنبيهات هاتف
        safe_print('  *** TRAINING COPY (mode = training): demo data only — no alerts, no standby, no archive copy ***')
    else:
        if replica.is_standby():
            replica.start()
        notify.start()
    if not backup.check_integrity():
        safe_print('!' * 64)
        safe_print('  WARNING: database integrity check FAILED: %s' % backup.STATE['integrity_msg'])
        safe_print('  Open Settings > Backups in the system and restore the latest good backup.')
        safe_print('!' * 64)

    try:
        if not integrity.check():
            safe_print('  NOTE: %d program file(s) changed since the developer last approved them.' % len(integrity.STATE['changed']))
    except Exception as e:
        web.log_error('integrity check failed: %s' % e)

    def startup_backup():
        try:
            backup.make_backup('startup')
        except Exception as e:
            web.log_error('startup backup failed: %s' % e)
    threading.Thread(target=startup_backup, daemon=True).start()
    try:
        with db.read() as conn:
            agent.warm_up(web.core.get_settings(conn))      # local model (Ollama): load it before the first question
    except Exception as e:
        web.log_error('assistant warm-up failed: %s' % e)
    local_url = 'http://localhost:%d' % config.PORT
    try:
        srv = Server((config.HOST, config.PORT), web.Handler)
    except OSError:
        safe_print('')
        safe_print('Port %d is already in use.' % config.PORT)
        safe_print('If the warehouse system is already running, opening it in the browser...')
        safe_print('Otherwise change the port in config.ini and run again.')
        if not no_browser:
            webbrowser.open(local_url)
        time.sleep(4)
        return
    if config.HTTPS:
        import ssl
        try:
            sctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            sctx.minimum_version = ssl.TLSVersion.TLSv1_2
            sctx.load_cert_chain(config.SSL_CERT, config.SSL_KEY)
            srv.socket = sctx.wrap_socket(srv.socket, server_side=True, do_handshake_on_connect=False)
            local_url = local_url.replace('http://', 'https://')
        except (OSError, ssl.SSLError) as e:
            safe_print('HTTPS certificate could not be loaded (%s) — running without HTTPS.' % e)
            config.HTTPS = False
    ip = lan_ip()
    config.LAN_URL = '%s://%s:%d' % ('https' if config.HTTPS else 'http', ip, config.PORT) if config.HOST in ('0.0.0.0', '') else ''
    safe_print('=' * 64)
    safe_print('  Warehouse Management System (Heavy Equipment) v%s' % config.VERSION)
    safe_print('  Developed by %s' % config.DEVELOPER)
    safe_print('  Open on this computer :  %s' % local_url)
    if config.LAN_URL:
        safe_print('  Other devices (same network): %s' % config.LAN_URL)
    safe_print('  Data folder  : %s' % config.DATA_DIR)
    safe_print('  Backups      : %s' % config.BACKUP_DIR)
    safe_print('  Keep this window open while using the system. Press Ctrl+C to stop.')
    safe_print('=' * 64)
    threading.Thread(target=backup.scheduler_loop, daemon=True).start()
    if not no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(local_url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        safe_print('Stopping...')
    finally:
        srv.server_close()


if __name__ == '__main__':
    main()
