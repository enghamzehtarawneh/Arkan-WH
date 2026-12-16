#!/usr/bin/env python3
"""مزامنة ملفات المشروع مع GitHub — keep Claude project files and the repo identical.

Run from the repo root.

  python3 tools/sync_project_files.py            # push: repo (main) -> project files
  python3 tools/sync_project_files.py --collect  # pull: new/changed project files -> repo/project-files/
  python3 tools/sync_project_files.py --root DIR # use another project-files root (tests)

Mapping (repo -> project files root, default /mnt/project-files):
  project-files/<path>          -> <root>/<path>          (training, reviews, previews, shots…)
  handover/HANDOVER-AR.md       -> <root>/HANDOVER-AR.md
  handover/PROJECT-INSTRUCTIONS.md -> <root>/PROJECT-INSTRUCTIONS.md
  everything else               -> <root>/Arkan-WH/<path> (code mirror; stale files removed)

Build archives (*.zip, *.patch, *.diff) are mirrored like any other project
file (GitHub Releases uploads are blocked from Claude's sandbox). uploads/ is
never collected.

Safety: refuses if any tracked or collected file looks like a secret (*.key,
.env, PEM, or a single 64-hex line like arkan-release.key), and warns about
secret-looking files anywhere under the root. SHA-256 is verified for every
file except images, which project-files storage re-encodes after upload
(presence only). Exit 0 = identical.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys

DEFAULT_ROOT = '/mnt/project-files'
MIRROR = 'Arkan-WH'
ASSETS = 'project-files/'
ROOT_DOCS = {'handover/HANDOVER-AR.md': 'HANDOVER-AR.md',
             'handover/PROJECT-INSTRUCTIONS.md': 'PROJECT-INSTRUCTIONS.md'}
SECRET_NAME = re.compile(r'(\.key|\.pem|\.p12|\.pfx)$|(^|/)\.env(\.|$)', re.I)
HEX64 = re.compile(rb'^\s*[0-9a-fA-F]{64}\s*$')
# published SHA-256 of the Python download used by the installer: a public hash, not a key
PUBLIC_HASH = re.compile(r'(^|/)python-[0-9.]+-embed-amd64\.sha256$')
IMAGES = re.compile(r'\.(png|jpe?g|gif|webp)$', re.I)
NOT_COLLECTED = (MIRROR + '/', 'uploads/')


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 16), b''):
            h.update(chunk)
    return h.hexdigest()


def looks_secret(path, rel):
    if SECRET_NAME.search(rel):
        return True
    try:
        if os.path.getsize(path) <= 200:
            data = open(path, 'rb').read()
            if (HEX64.match(data) and not PUBLIC_HASH.search(rel)) or b'PRIVATE KEY' in data:
                return True
    except OSError:
        pass
    return False


def git(repo, *args):
    return subprocess.run(['git', '-C', repo, *args], check=True,
                          capture_output=True, text=True).stdout


def target(rel):
    if rel.startswith(ASSETS):
        return rel[len(ASSETS):]
    if rel in ROOT_DOCS:
        return ROOT_DOCS[rel]
    return MIRROR + '/' + rel


def same(a, b, rel):
    if not os.path.exists(b):
        return False
    return IMAGES.search(rel) is not None or sha256(a) == sha256(b)


def walk(root):
    for d, _, names in os.walk(root):
        for n in names:
            p = os.path.join(d, n)
            yield p, os.path.relpath(p, root).replace(os.sep, '/')


def push(repo, root):
    if git(repo, 'status', '--porcelain').strip():
        print('REFUSED: working tree has uncommitted changes. Commit/merge first.')
        return 2
    head = git(repo, 'rev-parse', '--short', 'HEAD').strip()
    files = sorted(p for p in git(repo, 'ls-files', '-z').split('\0') if p)
    bad = [f for f in files if looks_secret(os.path.join(repo, f), f)]
    if bad:
        print('REFUSED: secret-looking files are tracked in git:\n    ' + '\n    '.join(bad))
        return 3

    mirror = os.path.join(root, MIRROR)
    os.makedirs(mirror, exist_ok=True)
    wanted = {target(f) for f in files} | {MIRROR + '/MANIFEST.sha256'}
    removed = 0
    for p, rel in list(walk(mirror)):
        if MIRROR + '/' + rel not in wanted:
            os.remove(p)
            removed += 1
    for d, _, _ in sorted(os.walk(mirror), reverse=True):
        if d != mirror and not os.listdir(d):
            os.rmdir(d)

    copied, lines, failed = 0, [], []
    for f in files:
        src, dst = os.path.join(repo, f), os.path.join(root, target(f))
        if not same(src, dst, f):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            copied += 1
        if not same(src, dst, f):
            failed.append(f)
        lines.append(f'{sha256(src)}  {target(f)}')
    with open(os.path.join(mirror, 'MANIFEST.sha256'), 'w', encoding='utf-8') as m:
        m.write(f'# Arkan-WH main @ {head} (paths relative to project-files root)\n'
                + '\n'.join(lines) + '\n')
    if failed:
        print('FAILED: files differ after copy: ' + ', '.join(failed[:10]))
        return 1

    extra = [rel for _, rel in walk(root)
             if not rel.startswith(NOT_COLLECTED) and rel not in wanted]
    print(f'OK  {head}: {len(files)} files, {copied} updated, {removed} removed -> {root}')
    if extra:
        print(f'NOTE: {len(extra)} project file(s) not in git yet — run --collect, commit, PR:')
        for rel in extra[:20]:
            print('   ', rel)
    return warn_secrets(root)


def collect(repo, root):
    tracked = set(p for p in git(repo, 'ls-files', '-z').split('\0') if p)
    by_target = {target(f): f for f in tracked}
    dirty = {l[3:] for l in git(repo, 'status', '--porcelain').splitlines() if l[:2] != '??'}
    added, changed, bad, kept = [], [], [], []
    for p, rel in walk(root):
        if rel.startswith(NOT_COLLECTED):
            continue
        if looks_secret(p, rel):
            bad.append(rel)
            continue
        src_rel = by_target.get(rel, ASSETS + rel)
        dst = os.path.join(repo, src_rel)
        if os.path.exists(dst):
            if same(p, dst, rel):
                continue
            if src_rel in dirty:  # edited in the repo: never overwrite with project files
                kept.append(src_rel)
                continue
            changed.append(src_rel)
        else:
            added.append(src_rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(p, dst)
    if bad:
        print('SKIPPED secret-looking files (delete them from project files):\n    ' + '\n    '.join(bad))
    if kept:
        print('KEPT repo version (uncommitted edits; project-files copy differs):\n    ' + '\n    '.join(kept))
    print(f'COLLECTED: {len(added)} new, {len(changed)} changed. Review with git status, then commit + PR.')
    for f in (added + changed)[:30]:
        print('   ', f)
    return 4 if bad else 0


def warn_secrets(root):
    hits = [p for p, rel in walk(root) if looks_secret(p, rel)]
    if hits:
        print('WARNING: secret-looking files in project files (delete them):\n    ' + '\n    '.join(hits))
        return 4
    return 0


def main(argv):
    root = DEFAULT_ROOT
    if '--root' in argv:
        root = argv[argv.index('--root') + 1]
    root = os.path.abspath(root)
    repo = subprocess.run(['git', 'rev-parse', '--show-toplevel'], check=True,
                          capture_output=True, text=True).stdout.strip()
    return collect(repo, root) if '--collect' in argv else push(repo, root)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
