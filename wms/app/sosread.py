"""قارئ تقارير S.O.S من ملف PDF — قالب مختبر الجرّار الأردني (Crystal Reports).

أدوات Python المدمجة فقط (zlib + re)، دون مكتبات خارجية ودون إنترنت.
المبدأ: يُتتبَّع موضع كل نص على الصفحة (Tm ثم إزاحات Td النسبية) ويُقرأ الحقل من موضعه، لا من ترتيبه في الملف،
لأن الخلايا الفارغة لا تُكتب أصلاً (فترتيب النصوص لا يدل على العمود)، والكلمة الواحدة قد تُقسم بسبب تباعد الحروف.

الإحداثيات المُعادة: x من اليسار، y من أعلى الصفحة إلى الأسفل (كما يرسمها القالب بعد قلب المحور).
"""
import re
import zlib

# ================================================================ 1) قراءة PDF الخام
_OBJ_RE = re.compile(rb'(\d+)\s+0\s+obj(.*?)endobj', re.S)
_STREAM_RE = re.compile(rb'stream\r?\n(.*?)endstream', re.S)


class SosReadError(Exception):
    pass


def _objects(data):
    objs = {}
    for m in _OBJ_RE.finditer(data):
        objs[int(m.group(1))] = m.group(2)
    return objs


def _stream(body):
    m = _STREAM_RE.search(body)
    if not m:
        return b''
    raw = m.group(1)
    if b'FlateDecode' in body[:m.start()]:
        try:
            return zlib.decompressobj().decompress(raw)
        except zlib.error:
            return b''
    return raw


def _ref(body, key):
    m = re.search(rb'/' + key + rb'\s+(\d+)\s+0\s+R', body)
    return int(m.group(1)) if m else None


def _refs(body, key):
    m = re.search(rb'/' + key + rb'\s*\[([^\]]*)\]', body)
    if m:
        return [int(x) for x in re.findall(rb'(\d+)\s+0\s+R', m.group(1))]
    one = _ref(body, key)
    return [one] if one else []


def _cmap(data):
    """ToUnicode: رمز البايت ← النص"""
    out = {}
    for block in re.findall(rb'beginbfchar(.*?)endbfchar', data, re.S):
        for a, b in re.findall(rb'<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>', block):
            out[int(a, 16)] = bytes.fromhex(b.decode()).decode('utf-16-be', 'replace')
    for block in re.findall(rb'beginbfrange(.*?)endbfrange', data, re.S):
        for a, b, c in re.findall(rb'<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>\s*<([0-9a-fA-F]+)>', block):
            lo, hi, base = int(a, 16), int(b, 16), int(c, 16)
            for i in range(lo, min(hi, lo + 512) + 1):
                out[i] = chr(base + i - lo)
    return out


class _Font:
    def __init__(self, objs, num):
        body = objs.get(num, b'')
        self.cmap = {}
        tu = _ref(body, b'ToUnicode')
        if tu and tu in objs:
            self.cmap = _cmap(_stream(objs[tu]))
        fc = re.search(rb'/FirstChar\s+(\d+)', body)
        self.first = int(fc.group(1)) if fc else 32
        self.widths = []
        wref = _ref(body, b'Widths')
        wtxt = objs.get(wref, b'') if wref else (re.search(rb'/Widths\s*\[([^\]]*)\]', body) or [b'', b''])[1]
        self.widths = [float(x) for x in re.findall(rb'-?\d+(?:\.\d+)?', wtxt)]
        self.missing = 500.0

    def decode(self, raw):
        return ''.join(self.cmap.get(b, chr(b)) if self.cmap else chr(b) for b in raw)

    def width(self, raw):
        tot = 0.0
        for b in raw:
            i = b - self.first
            w = self.widths[i] if 0 <= i < len(self.widths) else 0
            tot += w or self.missing
        return tot / 1000.0


_TOKEN_RE = re.compile(rb'\((?:\\.|[^\\)])*\)|<[0-9a-fA-F\s]*>|\[|\]|/[^\s/\[\]()<>]+|-?\d*\.\d+|-?\d+|[A-Za-z\'"*]+', re.S)


def _lit(tok):
    """نص PDF الحرفي (…) ← بايتات، مع الهروب ومع الأقواس المتداخلة"""
    s = tok[1:-1]
    out = bytearray()
    i = 0
    esc = {ord('n'): 10, ord('r'): 13, ord('t'): 9, ord('b'): 8, ord('f'): 12}
    while i < len(s):
        c = s[i]
        if c == 92 and i + 1 < len(s):          # \
            n = s[i + 1]
            if n in esc:
                out.append(esc[n])
                i += 2
            elif 48 <= n <= 55:
                j = i + 1
                while j < len(s) and j < i + 4 and 48 <= s[j] <= 55:
                    j += 1
                out.append(int(s[i + 1:j], 8) & 255)
                i = j
            elif n in (10, 13):
                i += 2
            else:
                out.append(n)
                i += 2
        else:
            out.append(c)
            i += 1
    return bytes(out)


def _tokens(content):
    # الأقواس المتداخلة غير المهرّبة نادرة في هذا القالب؛ يعالجها _TOKEN_RE للحالة المهرّبة \( \)
    for m in _TOKEN_RE.finditer(content):
        yield m.group(0)


def _page_spans(content, fonts, page):
    """يعيد [(page, x, y, size, text, x_end)] بمواضع مطلقة"""
    spans = []
    stack = []
    tm = [1, 0, 0, 1, 0, 0]          # مصفوفة النص الحالية
    lm = [1, 0, 0, 1, 0, 0]          # مصفوفة بداية السطر
    font, size = None, 0.0
    arr = None
    for tok in _tokens(content):
        c = tok[:1]
        if c == b'(':
            v = _lit(tok)
            (arr if arr is not None else stack).append(v)
            continue
        if c == b'<':
            v = bytes.fromhex(re.sub(rb'\s', b'', tok[1:-1]).decode() or '')
            (arr if arr is not None else stack).append(v)
            continue
        if tok == b'[':
            arr = []
            continue
        if tok == b']':
            stack.append(arr)
            arr = None
            continue
        if c == b'/':
            (arr if arr is not None else stack).append(tok)
            continue
        if re.match(rb'-?\d|-?\.', tok):
            v = float(tok)
            (arr if arr is not None else stack).append(v)
            continue
        op = tok
        if op == b'BT':
            tm, lm = [1, 0, 0, 1, 0, 0], [1, 0, 0, 1, 0, 0]
        elif op == b'Tm' and len(stack) >= 6:
            tm = [float(x) for x in stack[-6:]]
            lm = tm[:]
        elif op in (b'Td', b'TD') and len(stack) >= 2:
            tx, ty = stack[-2], stack[-1]
            # الإزاحة نسبية إلى بداية السطر السابق، وتمر عبر مصفوفة النص (القالب يقلب y: d = -1)
            lm = [lm[0], lm[1], lm[2], lm[3], lm[4] + tx * lm[0] + ty * lm[2], lm[5] + tx * lm[1] + ty * lm[3]]
            tm = lm[:]
        elif op == b'Tf' and len(stack) >= 2:
            font = fonts.get(stack[-2][1:].decode('latin-1')) if isinstance(stack[-2], bytes) else None
            size = float(stack[-1])
        elif op in (b'Tj', b"'", b'"', b'TJ') and stack:
            parts = stack[-1] if op == b'TJ' else [stack[-1]]
            if not isinstance(parts, list):
                parts = [parts]
            x0 = tm[4]
            txt, adv = '', 0.0
            for p in parts:
                if isinstance(p, bytes):
                    txt += font.decode(p) if font else p.decode('latin-1')
                    adv += (font.width(p) if font else len(p) * 0.5) * size
                elif isinstance(p, float):
                    adv -= p / 1000.0 * size
            if txt:
                spans.append((page, round(x0, 2), round(tm[5], 2), size, txt, round(x0 + adv * tm[0], 2)))
            tm = [tm[0], tm[1], tm[2], tm[3], tm[4] + adv * tm[0], tm[5] + adv * tm[1]]
        stack = []
    return spans


def extract_spans(data):
    """كل نصوص الملف بمواضعها: [(page, x, y, size, text, x_end)]"""
    if not data.startswith(b'%PDF'):
        raise SosReadError('الملف ليس PDF')
    objs = _objects(data)
    root = next((b for b in objs.values() if re.search(rb'/Type\s*/Pages\b', b) and b'/Parent' not in b), None)
    if root is None:
        raise SosReadError('لم أجد صفحات في ملف PDF')
    pages = []

    def walk(num, depth=0):
        body = objs.get(num, b'')
        if depth > 20:
            return
        if re.search(rb'/Type\s*/Page\b', body):
            pages.append(body)
        else:
            for k in _refs(body, b'Kids'):
                walk(k, depth + 1)
    for k in _refs(root, b'Kids'):
        walk(k)
    out = []
    for i, body in enumerate(pages, 1):
        res = objs.get(_ref(body, b'Resources'), b'') if _ref(body, b'Resources') else body
        fonts = {}
        fm = re.search(rb'/Font\s*<<(.*?)>>', res, re.S)
        if fm:
            for name, num in re.findall(rb'/([^\s/]+)\s+(\d+)\s+0\s+R', fm.group(1)):
                fonts[name.decode('latin-1')] = _Font(objs, int(num))
        content = b'\n'.join(_stream(objs.get(n, b'')) for n in _refs(body, b'Contents'))
        out.extend(_page_spans(content, fonts, i))
    if not out:
        raise SosReadError('لا يوجد نص في الملف (قد يكون صورة ممسوحة)')
    return out


def join_spans(spans, gap=2.5):
    """يجمع أجزاء الكلمة المقسومة بسبب تباعد الحروف (JOPET + ROL، ‏03- + Feb + -25) حسب الموضع لا الترتيب"""
    rows = sorted(spans, key=lambda s: (s[0], round(s[2]), s[1]))
    out = []
    for s in rows:
        if out:
            p = out[-1]
            if p[0] == s[0] and abs(p[2] - s[2]) < 0.6 and -0.5 <= s[1] - p[5] <= gap and abs(p[3] - s[3]) < 0.5:
                out[-1] = (p[0], p[1], p[2], p[3], p[4] + s[4], s[5])
                continue
        out.append(s)
    return [(p, x, y, sz, t.strip(), xe) for p, x, y, sz, t, xe in out if t.strip()]


# ================================================================ 2) قالب مختبر الجرّار الأردني
TEMPLATE = 'jordan_tractor'
MONTHS = {m: i for i, m in enumerate(('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'), 1)}
_DATE_RE = re.compile(r'^(\d{1,2})-([A-Za-z]{3})-(\d{2,4})$')
# رموز العناصر في جدول WEAR LEVELS / ADDITIVES (22 عنصراً) ← مفتاح النظام
WEAR_CODES = {'Cu': 'cu', 'Fe': 'fe', 'Cr': 'cr', 'Al': 'al', 'Pb': 'pb', 'Sn': 'sn', 'Si': 'si', 'Na': 'na', 'K': 'k', 'Mo': 'mo',
              'Ni': 'ni', 'Ag': 'ag', 'Ti': 'ti', 'V': 'v', 'Mn': 'mn', 'Cd': 'cd', 'Ca': 'ca', 'P': 'p', 'Zn': 'zn', 'Mg': 'mg',
              'Ba': 'ba', 'B': 'b'}
# رموز جدول CONDITION / CONTAMINATION (العمود الأيمن)
COND_CODES = {'V100': 'visc', 'ST': 'soot', 'OXI': 'oxi', 'SUL': 'sul', 'NIT': 'nit', 'PFc': 'fuel', 'GLY': 'glycol'}
COND_FLAGS = {'W': 'water', 'F': 'fuel', 'G': 'glycol'}     # علامات لكل عمود (N، P، Y …) لا قيم
INFO_ROWS = {'sampled date': 'date', 'sample id': 'lab_no', 'lab date': 'lab_date', 'meter [hr]': 'hour_meter',
             'comp meter [hr]': 'comp_meter', 'meter on fluid': 'oil_hours', 'fluid brand': 'brand', 'fluid weight': 'weight',
             'fluid type': 'fluid_type', 'fluid change': 'fluid_change', 'filter change': 'filter_change'}
NUM_FIELDS = ('hour_meter', 'comp_meter', 'oil_hours')


def lab_date(s):
    """dd-Mon-yy ← YYYY-MM-DD. أي صيغة أخرى (مثل 10/21/2026 الأمريكية في رأس التقرير) تُرفض عمداً"""
    m = _DATE_RE.match((s or '').strip())
    if not m or m.group(2).lower() not in MONTHS:
        return None
    y = int(m.group(3))
    y = y + 2000 if y < 100 else y
    return '%04d-%02d-%02d' % (y, MONTHS[m.group(2).lower()], int(m.group(1)))


def _num(s):
    s = (s or '').replace(',', '').strip()
    try:
        return float(s)
    except ValueError:
        return None


STATUS_TEXT = {'monitor compartment': 'monitor', 'action required': 'action', 'no action required': 'normal', 'normal': 'normal',
               'acceptable': 'normal'}


def status_of(text):
    """نص حالة المختبر ← حالة النظام. مطابقة كاملة للعبارة، لا بحث عن كلمة (التوصية قد تحوي «TO MONITOR»)"""
    return STATUS_TEXT.get(re.sub(r'\s+', ' ', (text or '').strip().lower()))


def _cx(s):
    return (s[1] + s[5]) / 2.0


def _columns(spans, y, x_lo, x_hi, tol=1.5):
    """مراكز الأعمدة من صف التواريخ: [(center, date)] من اليسار (العمود الأول = العينة الحالية)"""
    row = [s for s in spans if abs(s[2] - y) <= tol and x_lo <= _cx(s) <= x_hi and lab_date(s[4])]
    return [(_cx(s), lab_date(s[4])) for s in sorted(row, key=lambda s: s[1])]


def _col_index(cols, x, tol=24):
    best = None
    for i, (c, _) in enumerate(cols):
        d = abs(c - x)
        if d <= tol and (best is None or d < best[0]):
            best = (d, i)
    return best[1] if best else None


def _row_for(labels, y, dy=0.0, tol=4.0):
    """أقرب سطر عنوان (label_y, key) لنص قيمته على y (dy = فرق خط القاعدة بين القيمة والعنوان في القالب)"""
    best = None
    for ly, key in labels:
        d = abs(y + dy - ly)
        if d <= tol and (best is None or d < best[0]):
            best = (d, key)
    return best[1] if best else None


def parse(data):
    """يقرأ تقرير S.O.S (PDF) ويعيد الحقول. لا يحفظ شيئاً.

    العائد: {template, compartment_text, model_raw, models, serial, equip_num, sample_no, label_no, status_text, status,
             recommendation, interp_by, previous_comment, samples: [العينة الحالية أولاً ثم السابقة], missing, warnings}
    """
    spans = join_spans(extract_spans(data))
    p1 = [s for s in spans if s[0] == 1]
    p2 = [s for s in spans if s[0] == 2]
    out = {'template': TEMPLATE, 'compartment_text': '', 'model_raw': '', 'models': [], 'serial': '', 'equip_num': '', 'sample_no': '',
           'label_no': '', 'status_text': '', 'status': None, 'recommendation': '', 'interp_by': '', 'previous_comment': '',
           'samples': [], 'missing': [], 'warnings': []}

    def find(pg, pred):
        return next((s for s in pg if pred(s)), None)

    def after(prefix, pg=p1):
        s = find(pg, lambda s: s[4].upper().startswith(prefix))
        return s[4][len(prefix):].strip() if s else ''

    if not find(spans, lambda s: 'JORDAN TRACTOR' in s[4].upper() or 'SAMPLE INFORMATION' in s[4].upper()):
        raise SosReadError('الملف ليس تقرير S.O.S من مختبر الجرّار الأردني (القالب غير معروف)')

    sec = find(p1, lambda s: s[4].upper() == 'SAMPLE INFORMATION')
    top_end = sec[2] if sec else 270.0
    out['serial'] = after('SERIAL NUMBER:') or after('SERIAL NUMBER:', p2)
    out['equip_num'] = after('EQUIP NUM:') or after('EQUIP NUM:', p2)
    lab = find(p1, lambda s: s[1] < 60 and re.match(r'^[A-Z]\d{3}-\d{5}-\d{4}$', s[4]) and s[2] < top_end)
    out['sample_no'] = lab[4] if lab else ''
    out['label_no'] = after('LABEL#:')
    out['interp_by'] = after('INTERP BY:')

    # الرأس في الصفحة الثانية سطر واحد لكل حقل (الحجرة لا تنقسم على سطرين كما في الصفحة الأولى)
    h2 = sorted([s for s in p2 if s[1] < 30 and s[2] < 70], key=lambda s: s[2])
    if h2 and not re.match(r'^(SERIAL NUMBER|EQUIP NUM)', h2[0][4].upper()):
        out['compartment_text'] = h2[0][4].upper()
    ser = find(p1, lambda s: s[4].upper().startswith('EQUIP NUM:'))
    if not out['compartment_text'] and ser:
        parts = sorted([s for s in p1 if s[1] < 150 and ser[2] - 2 <= s[2] < (lab[2] if lab else ser[2] + 25) and abs(s[3] - ser[3]) < 0.3],
                       key=lambda s: s[2])
        out['compartment_text'] = ' '.join(s[4] for s in parts).upper()
    if ser:
        mdl = find(p1, lambda s: abs(s[1] - ser[1]) < 1 and 5 < s[2] - ser[2] < 20)
        out['model_raw'] = mdl[4] if mdl else ''
    if not out['model_raw'] and h2:
        out['model_raw'] = h2[-1][4] if not re.match(r'^(SERIAL|EQUIP)', h2[-1][4].upper()) else ''
    out['models'] = [re.sub(r'^CAT\s+', '', m.strip(), flags=re.I).upper() for m in out['model_raw'].split(' - ') if m.strip()]

    # الحالة والتوصية من أعلى الصفحة فقط — مربع PREVIOUS SAMPLE (يمين، تحت SAMPLE INFORMATION) يخص العينة السابقة
    st = [s for s in p1 if s[2] < top_end and 140 <= s[1] < 320 and status_of(s[4])]
    if st:
        out['status_text'] = st[0][4]
        out['status'] = status_of(st[0][4])
    elif find(p2, lambda s: status_of(s[4])):
        s = find(p2, lambda s: status_of(s[4]))
        out['status_text'], out['status'] = s[4], status_of(s[4])
    rec_sz = min([s[3] for s in p1 if s[2] < top_end and 140 <= s[1] < 320] or [0])
    rec = sorted([s for s in p1 if s[2] < top_end and 140 <= s[1] < 320 and abs(s[3] - rec_sz) < 0.2 and not status_of(s[4])],
                 key=lambda s: (s[2], s[1]))
    out['recommendation'] = re.sub(r'\s+', ' ', ' '.join(s[4] for s in rec)).strip()
    pv = find(p1, lambda s: s[4].upper() == 'PREVIOUS SAMPLE')
    if pv:
        box = sorted([s for s in p1 if s[1] >= 300 and pv[2] < s[2] < pv[2] + 30 and abs(s[3] - rec_sz) < 0.2], key=lambda s: s[2])
        out['previous_comment'] = re.sub(r'\s+', ' ', ' '.join(s[4] for s in box)).strip()

    # ---- جدول معلومات العينات (يسار): القراءة بالموضع — الخلية الفارغة لا تُكتب في الملف
    wear = find(p1, lambda s: s[4].upper().startswith('WEAR LEVELS'))
    info_end = wear[2] if wear else 460.0
    labels = [(s[2], INFO_ROWS[s[4].lower()]) for s in p1 if s[1] < 60 and top_end <= s[2] < info_end and s[4].lower() in INFO_ROWS]
    date_row = next((ly for ly, k in labels if k == 'date'), None)
    cols = _columns(p1, date_row, 55, 305, tol=2.0) if date_row is not None else []
    if not cols:
        raise SosReadError('لم أجد جدول العينات (Sampled Date) في التقرير')
    samples = [{'date': d, 'lab_no': '', 'lab_date': None, 'hour_meter': None, 'comp_meter': None, 'oil_hours': None, 'brand': '',
                'weight': '', 'fluid_type': '', 'fluid_change': '', 'filter_change': '', 'values': {}, 'flags': {}, 'iso': ''} for _, d in cols]
    for s in p1:
        if not (top_end <= s[2] < info_end and 55 <= _cx(s) <= 305) or s[1] < 55:
            continue
        key = _row_for(labels, s[2], 0.0, 4.0)
        ci = _col_index(cols, _cx(s))
        if key is None or ci is None or key == 'date':
            continue
        v = s[4].strip()
        if key in NUM_FIELDS:
            samples[ci][key] = _num(v)
        elif key == 'lab_date':
            samples[ci][key] = lab_date(v)
        else:
            samples[ci][key] = v

    # ---- عناصر التآكل والإضافات (يسار، تحت WEAR LEVELS): القيمة أعلى من عنوانها بـ 2.25 نقطة في القالب
    if wear:
        hdr = next((s[2] for s in sorted(p1, key=lambda s: s[2]) if s[2] > wear[2] and lab_date(s[4]) and s[1] < 305), None)
        wcols = _columns(p1, hdr, 90, 305) if hdr else []
        wmap = _map_cols(wcols, cols)
        wl = [(s[2], WEAR_CODES[s[4]]) for s in p1 if s[1] < 25 and s[2] > wear[2] and s[4] in WEAR_CODES]
        for s in p1:
            if s[2] <= (hdr or 9999) or not (90 <= _cx(s) <= 305):
                continue
            key = _row_for(wl, s[2], 2.25, 3.5)
            ci = _col_index(wcols, _cx(s))
            if key and ci is not None and wmap.get(ci) is not None and _num(s[4]) is not None:
                samples[wmap[ci]]['values'][key] = _num(s[4])

    # ---- الحالة والتلوّث (يمين): اللزوجة، السخام، الأكسدة، الكبرتة، النترجة، الماء، الوقود
    cond = find(p1, lambda s: s[4].upper().startswith('CONDITION / CONTAMINATION'))
    if cond:
        hdr = next((s[2] for s in sorted(p1, key=lambda s: s[2]) if s[2] > cond[2] and lab_date(s[4]) and s[1] > 300), None)
        ccols = _columns(p1, hdr, 400, 590) if hdr else []
        cmap = _map_cols(ccols, cols)
        cl = [(s[2], s[4]) for s in p1 if 300 < s[1] < 335 and s[2] > (hdr or 9999) and (s[4] in COND_CODES or s[4] in COND_FLAGS or s[4] == 'ISO')]
        for s in p1:
            if s[2] <= (hdr or 9999) or not (400 <= _cx(s) <= 590):
                continue
            code = _row_for(cl, s[2], 2.25, 3.5)
            ci = _col_index(ccols, _cx(s))
            if not code or ci is None or cmap.get(ci) is None:
                continue
            smp = samples[cmap[ci]]
            if code in COND_CODES and _num(s[4]) is not None:
                smp['values'][COND_CODES[code]] = _num(s[4])
            elif code in COND_FLAGS:
                smp['flags'][COND_FLAGS[code]] = s[4].strip().upper()
            elif code == 'ISO':
                smp['iso'] = s[4].strip()

    # ---- العينة الحالية: العمود الذي رقمه = رقم العينة في الرأس (وإلا فالعمود الأول)
    cur = next((i for i, x in enumerate(samples) if out['sample_no'] and x['lab_no'] == out['sample_no']), 0)
    if out['sample_no'] and samples[cur]['lab_no'] != out['sample_no']:
        out['warnings'].append('رقم العينة في الرأس لا يطابق العمود الأول في جدول العينات')
    samples.insert(0, samples.pop(cur))
    out['samples'] = samples
    c = samples[0]
    for f, ok in (('compartment', out['compartment_text']), ('serial', out['serial']), ('lab_no', c['lab_no']), ('date', c['date']),
                  ('lab_date', c['lab_date']), ('hour_meter', c['hour_meter'] is not None), ('oil_hours', c['oil_hours'] is not None),
                  ('status', out['status']), ('recommendation', out['recommendation']), ('values', c['values'])):
        if not ok:
            out['missing'].append(f)
    return out


def _map_cols(sub, info):
    """يربط أعمدة جدول فرعي بأعمدة جدول العينات بالتاريخ، وإلا بالترتيب"""
    m = {}
    for i, (_, d) in enumerate(sub):
        j = next((k for k, (_, d2) in enumerate(info) if d2 == d and k not in m.values()), None)
        m[i] = j if j is not None else (i if i < len(info) else None)
    return m
