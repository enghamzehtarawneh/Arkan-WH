# -*- coding: utf-8 -*-
"""التحديث من داخل النظام (الإعدادات ← تحديث النظام، للمبرمج فقط).

الخادم لا يستبدل ملفاته بنفسه: يتحقق من الملف المرفوع (موقّع بمفتاح المبرمج + إصدار أحدث)، يضعه في مجلد البرنامج،
ثم يشغّل برنامج التحديث نفسه (updater.py --from-server) في عملية مستقلة ويتوقف. برنامج التحديث يأخذ نسخة احتياطية،
يستبدل الملفات (ويرجع للسابق عند أي فشل)، ثم يعيد تشغيل النظام ويكتب النتيجة في data/update-status.json.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

from . import config, guard
from .core import AppError

STATUS_NAME = 'update-status.json'
LOG_NAME = 'update-log.txt'
IS_WIN = os.name == 'nt'


def status_path():
    return os.path.join(config.DATA_DIR, STATUS_NAME)


def status():
    try:
        with open(status_path(), encoding='utf-8') as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = {}
    return {'current': config.VERSION, 'last': st or None, 'service': _service(), 'training_copy': training_copy()}


def training_copy():
    """مجلد نسخة التدريب بجانب هذا النظام ('' إن لم توجد، أو إن كان هذا النظام نفسه نسخة التدريب)"""
    if config.TRAINING:
        return ''
    try:
        return _updater().training_dir(config.BASE_DIR) or ''
    except Exception:
        return ''


def _updater():
    """برنامج التحديث المثبّت حالياً (نفس قواعد الفحص والإصدارات)"""
    spec = importlib.util.spec_from_file_location('wms_updater', os.path.join(config.BASE_DIR, 'updater.py'))
    mod = importlib.util.module_from_spec(spec)
    saved = list(sys.argv)
    sys.argv = [sys.argv[0]]                      # لا تُقرأ وسائط تشغيل الخادم كوسائط تحديث
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.argv = saved
    return mod


def _service():
    try:
        return bool(_updater().task_exists())
    except Exception:
        return False


def _signature_required(up):
    return os.path.isfile(os.path.join(config.BASE_DIR, 'MANIFEST.json')) or not os.path.isfile(os.path.join(config.BASE_DIR, up.DEV_FLAG))


def check_upload(raw):
    """يعيد (مسار الملف المؤقت، الإصدار) أو يرفض. لا يُغيّر شيئاً في البرنامج"""
    up = _updater()
    fd, tmp = tempfile.mkstemp(prefix='wms_upd_', suffix='.zip')
    with os.fdopen(fd, 'wb') as f:
        f.write(raw)
    work = tempfile.mkdtemp(prefix='wms_updchk_')
    try:
        info = up.inspect_zip(tmp)
        if not info:
            raise AppError('الملف ليس تحديثاً للنظام (يجب أن يكون ملف ArkanWarehouse-v….zip كما يصلك من المبرمج)')
        if up.vkey(info['version']) <= up.vkey(config.VERSION):
            raise AppError('الإصدار في الملف (%s) ليس أحدث من الإصدار المثبّت (%s). الرجوع لإصدار أقدم يتم من UPDATE-Windows.bat على جهاز الخادم فقط.'
                           % (info['version'], config.VERSION))
        if _signature_required(up):
            root = info['root']
            dest = os.path.join(work, 'r')
            with zipfile.ZipFile(tmp) as z:
                for m in z.infolist():
                    if not m.filename.startswith(root) or m.is_dir():
                        continue
                    rel = m.filename[len(root):]
                    parts = rel.split('/')
                    if not rel or '..' in parts or rel.startswith('/') or ':' in parts[0]:
                        raise AppError('ملف التحديث يحتوي مسارات غير صالحة')
                    out = os.path.join(dest, *parts)
                    os.makedirs(os.path.dirname(out), exist_ok=True)
                    with z.open(m) as src, open(out, 'wb') as dst:
                        shutil.copyfileobj(src, dst)
            ok, msg = guard.verify_folder(dest, guard.PUBLIC_KEY)
            if not ok:
                raise AppError('رُفض التحديث: %s. لا يُقبل إلا إصدار موقّع من المبرمج.' % msg)
        return tmp, info['version']
    except BaseException:
        os.remove(tmp)
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _console_pid():
    """Windows بدون خدمة: نافذة START-Windows التي شغّلت الخادم، لتُغلق قبل استبدال ملف .bat"""
    if not IS_WIN:
        return ''
    try:
        up = _updater()
        return str(up.console_to_close(up.run_text(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                                                   '-Command', up.PS_CHAIN % os.getpid()])) or '')
    except Exception:
        return ''


def command(zip_path, with_training=False):
    py = sys.executable
    if IS_WIN and py.lower().endswith('pythonw.exe'):
        py = py[:-5] + '.exe'
    cmd = [py, os.path.join(config.BASE_DIR, 'updater.py'), '--from-server', '--zip', zip_path, '--status', status_path()]
    if with_training:
        cmd.append('--with-training')
    pid = _console_pid()
    if pid:
        cmd += ['--close-pid', pid]
    return cmd


def launch(zip_path, with_training=False):
    """يشغّل برنامج التحديث في عملية مستقلة عن الخادم (فلا يتوقف بتوقف الخادم)"""
    cmd = command(zip_path, with_training)
    log = os.path.join(config.DATA_DIR, LOG_NAME)
    if IS_WIN and _service():
        # الخادم يعمل كمهمة SYSTEM: مهمة منفصلة لمرة واحدة، خارج شجرة عمليات الخادم
        bat = os.path.join(config.DATA_DIR, 'run-update.bat')
        with open(bat, 'w', encoding='utf-8') as f:
            f.write('@echo off\r\nchcp 65001 >nul\r\ncd /d "%s"\r\n%s > "%s" 2>&1\r\n'
                    % (config.BASE_DIR, subprocess.list2cmdline(cmd), log))
        up = _updater()
        r = subprocess.run(['schtasks', '/Create', '/TN', up.SELF_TASK, '/TR', '"%s"' % bat, '/SC', 'ONCE', '/ST', '23:59',
                            '/RU', 'SYSTEM', '/RL', 'HIGHEST', '/F'], capture_output=True, text=True, errors='replace')
        if r.returncode != 0:
            raise AppError('تعذّر تجهيز مهمة التحديث في ويندوز: %s' % (r.stderr or r.stdout).strip()[:200])
        subprocess.run(['schtasks', '/Run', '/TN', up.SELF_TASK], capture_output=True)
        return
    flags = 0
    if IS_WIN:
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW | 0x01000000   # CREATE_BREAKAWAY_FROM_JOB
    lf = open(log, 'w', encoding='utf-8')
    try:
        try:
            subprocess.Popen(cmd, cwd=config.BASE_DIR, stdin=subprocess.DEVNULL, stdout=lf, stderr=subprocess.STDOUT,
                             creationflags=flags, start_new_session=not IS_WIN, close_fds=True)
        except OSError:
            if not IS_WIN:
                raise
            subprocess.Popen(cmd, cwd=config.BASE_DIR, stdin=subprocess.DEVNULL, stdout=lf, stderr=subprocess.STDOUT,
                             creationflags=flags & ~0x01000000, close_fds=True)
    finally:
        lf.close()


def stop_server():
    """يتوقف الخادم ليحرّر المنفذ والملفات؛ برنامج التحديث يعيد تشغيله"""
    os._exit(0)


def start(raw, user_name='', with_training=True):
    st = status().get('last') or {}
    if st.get('state') == 'running' and time.time() - _age(st) < 600:
        raise AppError('يوجد تحديث قيد التنفيذ الآن. انتظر دقيقة ثم حدّث الصفحة.')
    tmp, version = check_upload(raw)
    dest = os.path.join(config.BASE_DIR, 'ArkanWarehouse-v%s.zip' % version)
    shutil.move(tmp, dest)
    with open(status_path(), 'w', encoding='utf-8') as f:
        json.dump({'state': 'running', 'step': 'start', 'version_from': config.VERSION, 'version_to': version, 'by': user_name,
                   'started': time.strftime('%Y-%m-%d %H:%M:%S'), 'updated': time.strftime('%Y-%m-%d %H:%M:%S'), 'message': ''},
                  f, ensure_ascii=False)
    try:
        launch(dest, bool(with_training and training_copy()))
    except Exception as e:
        try:
            os.remove(dest)
        except OSError:
            pass
        with open(status_path(), 'w', encoding='utf-8') as f:
            json.dump({'state': 'failed', 'message': str(e), 'version_from': config.VERSION, 'version_to': version,
                       'updated': time.strftime('%Y-%m-%d %H:%M:%S')}, f, ensure_ascii=False)
        raise
    threading.Timer(1.5, stop_server).start()       # بعد إرسال الرد للمتصفح
    return {'ok': True, 'version': version, 'current': config.VERSION}


def _age(st):
    try:
        return time.mktime(time.strptime(st.get('updated') or st.get('started') or '', '%Y-%m-%d %H:%M:%S'))
    except (ValueError, TypeError):
        return 0
