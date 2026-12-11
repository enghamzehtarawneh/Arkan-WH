# -*- coding: utf-8 -*-
"""بصمة ملفات البرنامج: تكشف أي تعديل على ملفات النظام بعد اعتماد المبرمج"""
import hashlib
import json
import os

from . import config, core, db

STATE = {'current': None, 'changed': []}


def _files():
    out = []
    for folder, exts in ((os.path.join(config.BASE_DIR, 'app'), ('.py',)), (config.STATIC_DIR, ('.js', '.css', '.html'))):
        for root, _, files in os.walk(folder):
            for f in files:
                if f.endswith(exts):
                    out.append(os.path.join(root, f))
    for f in os.listdir(config.BASE_DIR):
        p = os.path.join(config.BASE_DIR, f)
        if f.endswith(('.py', '.bat', '.sh')) and os.path.isfile(p):
            out.append(p)
    return sorted(out)


def compute():
    per = {}
    for p in _files():
        with open(p, 'rb') as fh:
            per[os.path.relpath(p, config.BASE_DIR).replace('\\', '/')] = hashlib.sha256(fh.read()).hexdigest()
    total = hashlib.sha256(json.dumps(per, sort_keys=True).encode()).hexdigest()
    STATE['current'] = {'digest': total, 'files': per}
    return STATE['current']


def check():
    cur = compute()
    with db.read() as conn:
        raw = core.get_settings(conn).get('code_seal') or ''
    if not raw:
        STATE['changed'] = []
        return True
    try:
        sealed = json.loads(raw)
    except ValueError:
        sealed = {}
    old = sealed.get('files') or {}
    changed = sorted(set(k for k in set(old) | set(cur['files']) if old.get(k) != cur['files'].get(k)))
    STATE['changed'] = changed
    return not changed


def seal(conn, user):
    cur = compute()
    rec = {'digest': cur['digest'], 'files': cur['files'], 'by': user['full_name'] if user else '', 'at': core.now_ts()}
    core.set_setting(conn, 'code_seal', json.dumps(rec))
    STATE['changed'] = []
    return rec


def info(conn):
    raw = core.get_settings(conn).get('code_seal') or ''
    try:
        sealed = json.loads(raw) if raw else {}
    except ValueError:
        sealed = {}
    cur = STATE['current'] or compute()
    return {'current': cur['digest'], 'sealed': sealed.get('digest'), 'sealed_by': sealed.get('by'), 'sealed_at': sealed.get('at'),
            'changed': STATE['changed'], 'files': len(cur['files'])}
