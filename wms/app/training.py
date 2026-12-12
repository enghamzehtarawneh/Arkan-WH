# -*- coding: utf-8 -*-
"""نسخة التدريب المستقلة (config.ini: mode = training).

نسخة كاملة من البرنامج في مجلد خاص بها، بقاعدة بيانات ومرفقات منفصلة. في هذا الوضع:
- الإعداد الأول يحمّل البيانات التجريبية دائماً، وينشئ حسابات التدريب الثلاثة، ويحفظ «نقطة البداية».
- الدخول ببطاقة الدور (بلا كلمة مرور) لحسابات التدريب فقط.
- «إعادة ضبط البيانات» تعيد القاعدة إلى نقطة البداية وتمسح المرفقات.
- لا تنبيهات هاتف، ولا جهاز احتياطي، ولا نسخ إلى المجلد الإضافي أو الأرشيف، ولا قيود الجهاز المعتمد."""
import os
import secrets
import shutil
import sqlite3

from . import config, core, db
from .core import AppError

ACCOUNTS = (('store.t', 'أمين مستودع (تدريب)', 'storekeeper'),
            ('mech.t', 'مهندس ميكانيك (تدريب)', 'mech_engineer'),
            ('mgr.t', 'مدير صيانة (تدريب)', 'maint_manager'))
BASE_NAME = 'training-base.db'


def base_path():
    return os.path.join(config.DATA_DIR, BASE_NAME)


def need():
    if not config.TRAINING:
        raise AppError('هذه العملية متاحة في نسخة التدريب فقط', 404)


def create_accounts(conn, actor):
    """حسابات التدريب بكلمات مرور عشوائية لا يحتاجها أحد: الدخول ببطاقة الدور"""
    for username, full_name, role in ACCOUNTS:
        if not conn.execute('SELECT 1 FROM users WHERE username=?', (username,)).fetchone():
            core.save_user(conn, actor, {'username': username, 'full_name': full_name, 'role': role,
                                         'password': secrets.token_urlsafe(18) + 'aA1!'})


def save_base():
    """نسخة من القاعدة بعد الإعداد الأول = نقطة البداية لإعادة الضبط"""
    config.ensure_dirs()
    tmp = base_path() + '.tmp'
    with db.WRITE_LOCK:
        src, dst = db.connect(), sqlite3.connect(tmp)
        try:
            src.backup(dst)
            dst.execute('DELETE FROM sessions')
            dst.commit()
        finally:
            dst.close()
            src.close()
    os.replace(tmp, base_path())


def roles():
    """بطاقات الدخول: الحسابات الموجودة والفعّالة فقط"""
    if not config.TRAINING:
        return []
    with db.read() as conn:
        rows = db.all_rows(conn, 'SELECT username, role FROM users WHERE active=1 AND username IN (%s)'
                           % ','.join('?' * len(ACCOUNTS)), tuple(a[0] for a in ACCOUNTS))
    have = {r['username'] for r in rows}
    return [{'role': a[2]} for a in ACCOUNTS if a[0] in have]


def login(conn, role):
    need()
    acc = next((a for a in ACCOUNTS if a[2] == role), None)
    if not acc:
        raise AppError('دور غير معروف')
    u = db.one(conn, 'SELECT * FROM users WHERE username=? AND active=1', (acc[0],))
    if not u:
        raise AppError('حساب التدريب غير موجود. أعد ضبط بيانات التدريب.', 404)
    token = core.create_session(conn, u['id'])
    core.audit(conn, u, 'login', 'user', u['id'], 'دخول تدريب ببطاقة الدور')
    return u, token


def reset(user):
    """إعادة القاعدة إلى نقطة البداية ومسح المرفقات. كل الجلسات تنتهي (القاعدة الأصلية بلا جلسات)."""
    need()
    if not user or user['role'] not in core.SUPER:
        raise AppError('إعادة الضبط لمدير النظام فقط', 403)
    if not os.path.isfile(base_path()):
        raise AppError('نقطة البداية غير موجودة. احذف مجلد data في نسخة التدريب وأعد الإعداد الأول.')
    with db.WRITE_LOCK:
        src, dst = sqlite3.connect(base_path()), db.connect()
        try:
            src.backup(dst)
        finally:
            src.close()
            dst.close()
    db.init()
    if os.path.isdir(config.ATTACH_DIR):
        for n in os.listdir(config.ATTACH_DIR):
            p = os.path.join(config.ATTACH_DIR, n)
            shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
    return {'ok': True}
