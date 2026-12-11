# Extract Arabic UI strings from JS and Python sources -> strings.tsv (id \t kind \t text)
import re, glob, json, sys
AR = re.compile(r'[\u0600-\u06FF]')
seen = {}
def add(t, kind):
    t = t.strip() if kind != 'js' else t
    if not t or not AR.search(t): return
    if t not in seen: seen[t] = kind
    elif kind == 'pyfmt': seen[t] = 'pyfmt'
JS_STR = re.compile(r"'((?:[^'\\\n]|\\.)*)'")
for f in sorted(glob.glob('/home/claude/wms/static/js/*.js')):
    if f.endswith('i18n.js'): continue
    src = open(f, encoding='utf-8').read()
    src = re.sub(r'/\*.*?\*/', '', src, flags=re.S)           # block comments
    src = re.sub(r'(?m)^\s*//.*$', '', src)                     # line comments
    for m in JS_STR.finditer(src):
        s = m.group(1).replace("\\'", "'").replace('\\n', '\n')
        if '<' in s and '>' in s: continue                       # html fragments
        add(s, 'js')
# python: string literals (single/double quoted, optional f prefix)
PY_STR = re.compile(r"""(?<![\w])([fF]?)('(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*")""")
skip_files = ('demo.py',)
for f in sorted(glob.glob('/home/claude/wms/app/*.py')) + ['/home/claude/wms/server.py']:
    if f.endswith(skip_files): continue
    for ln in open(f, encoding='utf-8'):
        code = ln.split('#')[0] if not ("'" in ln.split('#')[0] and ln.count("'") % 2) else ln
        if ln.strip().startswith('#') or ln.strip().startswith('"""'): continue
        if 'SELECT ' in ln or ' FROM ' in ln or 'CASE ' in ln: continue
        for m in PY_STR.finditer(ln):
            fpre, lit = m.group(1), m.group(2)
            s = lit[1:-1].replace("\\'", "'").replace('\\"', '"').replace('\\n', '\n')
            if f.endswith('agent.py') and len(s) > 60 and 'AppError(' not in ln: continue
            kind = 'pyfmt' if (fpre or re.search(r'%(\(\w+\))?[-.\d]*[sdf]|\{\w*\}', s)) else 'py'
            if fpre: s = re.sub(r'\{[^}]*\}', '{}', s)
            add(s, kind)
rows = list(seen.items())
with open('/home/claude/i18n/strings.tsv', 'w', encoding='utf-8') as o:
    for i, (t, k) in enumerate(rows, 1):
        o.write('%d\t%s\t%s\n' % (i, k, t.replace('\n', '\\n').replace('\t', ' ')))
print(len(rows), 'strings;', sum(1 for _, k in rows if k == 'js'), 'js', sum(1 for _, k in rows if k == 'py'), 'py', sum(1 for _, k in rows if k == 'pyfmt'), 'pyfmt')
print('chars', sum(len(t) for t, _ in rows))
