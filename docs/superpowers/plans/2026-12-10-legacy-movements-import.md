# استيراد الحركات التاريخية (أرشيف) — خطة التنفيذ

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** استيراد إدخالات وإخراجات ما قبل تاريخ التحوّل من Excel/CSV كأرشيف **للاطلاع فقط**، يظهر في بطاقة كل مادة وسجل كل آلية، دون أي أثر على الرصيد أو الكلفة.

**Architecture:** وحدة مستقلة `app/legacy.py` بجدولين خاصين (`legacy_batches`, `legacy_moves`) لا يلمسان `stock_ledger` ولا `items.qty/avg_cost` ولا FIFO. الاستيراد بخطوتين (معاينة ← اعتماد) على نمط `tires.import_preview/import_commit`، وكل دفعة قابلة للحذف كاملة.

**Tech Stack:** Python stdlib + sqlite3 (WAL)، `app/xlsx.read_table`، `importer._map_header/_val`، واجهة Vanilla JS (`formModal`, `renderTable`).

**Spec:** بطاقة «الحركات القديمة (أرشيف)» في `static/js/pages-stock.js:455` + طلب المستخدم 2026-12-10. **عيّنة ملف المستخدم لم تصل بعد** — Task 1 يبدأ بأسماء أعمدة عامة، وتُضاف أسماء أعمدة العيّنة عند وصولها (خطوة 1.0).

## Global Constraints

- لا مكتبات خارجية؛ Python ≥ 3.8.
- الأرشيف لا يغيّر: `stock_ledger`, `items.qty`, `items.avg_cost`, `item_lots`, تقارير الكلفة، التنبيهات.
- كل تاريخ حركة يجب أن يكون **قبل** تاريخ التحوّل `legacy_cutover_date` (إعداد؛ الافتراضي = أقدم تاريخ سند `OPEN`، وإلا اليوم).
- رقم القطعة أو الآلية غير المطابق **يُحفظ كنص** ولا يُسقط السطر.
- الصلاحية: `items_manage` للاستيراد والحذف؛ العرض لمن يرى بطاقة المادة (`items_view`) أو الآلية (`machines_view`).
- كل النصوص الجديدة عربية في الكود وتُترجم في `i18n/tm.json`؛ النسخة القادمة **1.2.0**.
- المشروع ليس git: «Commit» = تشغيل الاختبارات كاملة بنجاح ثم متابعة.

## Review Focus

1. **إعادة استيراد نفس الملف** → يُرفض مع رسالة «هذا الملف مستورد سابقاً (الدفعة N)» عبر بصمة SHA-256 للمحتوى. (Task 1)
2. **التواريخ بصيغ مختلفة** (رقم Excel التسلسلي، `dd/mm/yyyy`، `yyyy-mm-dd`، نص مع وقت) → تُقرأ كلها؛ غير المقروء يظهر كخطأ سطر في المعاينة. (Task 1)
3. **رقم قطعة بشرطات/مسافات مختلفة** (`1R-0750` مقابل `1R0750`) → يطابق الصنف عبر `find_item_by_code` (norm). (Task 1)
4. **حركة بتاريخ ≥ تاريخ التحوّل** → ترفضها المعاينة كخطأ سطر ولا تُستورد. (Task 1)
5. **الكمية سالبة أو عمودا وارد/صادر منفصلان** → الاتجاه يُستنتج: عمود النوع أولاً، ثم إشارة الكمية، ثم أي العمودين فيه قيمة. (Task 1)

---

### Task 1: النواة — الجداول، القراءة، المعاينة، الاعتماد، الحذف

**Files:**
- Create: `app/legacy.py`
- Modify: `app/db.py` (استدعاء `legacy.setup(conn)` بعد `oils.setup`)
- Test: `tests/test_api.py` (كتلة جديدة بعد كتلة الزيوت) + `tests/test_legacy_parse.py` (وحدة صرفة بلا خادم)

**Interfaces:**
- Produces:
  - `setup(conn) -> None` — ينشئ الجدولين:
    - `legacy_batches(id, filename, sha256 UNIQUE, cutover, rows_ok, rows_err, user_id, created_at)`
    - `legacy_moves(id, batch_id, row_no, date, ref, direction CHECK IN('in','out'), part_no, item_id NULL, item_name, qty>0, unit_cost NULL, total NULL, machine_code, machine_id NULL, party, notes)` + فهارس `(item_id, date)` و `(machine_id, date)`
  - `MOVE_COLS: dict[str, list[str]]` بمفاتيح: `date, ref, type, part_no, name, qty, qty_in, qty_out, unit_cost, total, machine, party, notes`
  - `parse_date(v) -> str | None` (ISO `YYYY-MM-DD`)
  - `parse_rows(filename: str, data: bytes) -> list[dict]` — كل dict: `row_no, date, ref, direction, part_no, name, qty, unit_cost, total, machine_code, party, notes, errors: list[str]`
  - `cutover(conn) -> str`
  - `preview(conn, body: {'filename', 'data'(base64)}) -> {'rows', 'summary': {'ok','err','in','out','items_matched','items_unmatched','machines_matched','date_from','date_to'}, 'cutover', 'duplicate_batch': int|None}`
  - `commit(conn, user, body) -> {'batch_id', 'inserted', 'skipped'}` — يستورد السطور السليمة فقط
  - `list_batches(conn) -> list[dict]`
  - `delete_batch(conn, user, batch_id) -> {'ok': True}`
  - `item_moves(conn, item_id) -> list[dict]`, `machine_moves(conn, machine_id) -> list[dict]` (الأحدث أولاً، حد 2000)

- [ ] **Step 1.0: أضف أسماء أعمدة عيّنة المستخدم إلى `MOVE_COLS`** (عند وصولها). قبلها ابدأ بأسماء عامة: `التاريخ/date`، `رقم السند/المرجع/ref`، `النوع/الحركة/type`، `رقم القطعة/part no`، `الوصف/name`، `الكمية/qty`، `وارد/qty_in`، `صادر/qty_out`، `السعر/unit cost`، `القيمة/total`، `الآلية/رقم الآلية/machine`، `المورد/المستلم/party`، `ملاحظات/notes`.

- [ ] **Step 1.1: اكتب الاختبارات الفاشلة في `tests/test_legacy_parse.py`**

```python
from app.legacy import parse_date, parse_rows
assert parse_date(45627) == '2024-12-01'          # Excel serial
assert parse_date('01/12/2024') == '2024-12-01'   # dd/mm/yyyy
assert parse_date('2024-12-01 08:30') == '2024-12-01'
assert parse_date('غير تاريخ') is None
csv = 'التاريخ,رقم القطعة,الكمية,النوع,الآلية\n2024-01-05,1R-0750,2,صرف,TA1\n2024-01-06,1R-0750,-3,,\n2024-01-07,X,0,وارد,\n'.encode('utf-8')
r = parse_rows('m.csv', csv)
assert r[0]['direction'] == 'out' and r[0]['qty'] == 2 and r[0]['machine_code'] == 'TA1'
assert r[1]['direction'] == 'out' and r[1]['qty'] == 3            # negative → out
assert r[2]['errors']                                              # qty 0 → row error
```

- [ ] **Step 1.2: شغّلها وتأكد أنها تفشل** — `cd /home/claude && python3 tests/test_legacy_parse.py` → `ModuleNotFoundError: app.legacy`.

- [ ] **Step 1.3: نفّذ `parse_date` و `parse_rows`** باستخدام `xlsx.read_table` و `importer._map_header(rows, MOVE_COLS, required=['date','part_no'])` و `_val`. قاعدة الاتجاه بالترتيب: (أ) قيمة عمود `type` تحتوي (`صرف|إخراج|out|issue`) → out، (`وارد|إدخال|استلام|in|receipt`) → in؛ (ب) إشارة `qty`؛ (ج) `qty_in` أو `qty_out` غير صفري. الكمية تُخزّن موجبة؛ صفر أو غير رقمي → خطأ سطر «الكمية غير صالحة».

- [ ] **Step 1.4: شغّل `tests/test_legacy_parse.py`** → `ALL PASSED`.

- [ ] **Step 1.5: اكتب فحوص API الفاشلة في `tests/test_api.py`** (قبل المسارات — تفشل بـ 404):

```python
q0 = call(admin, 'GET', '/api/items/%d' % it_id)['item']['qty']
pv = call(admin, 'POST', '/api/legacy/preview', {'filename': 'old.csv', 'data': b64(OLD_CSV)})
check(pv['summary']['ok'] == 3 and pv['summary']['err'] == 1, 'legacy preview counts rows and row errors')
check(any('التحوّل' in e for r in pv['rows'] for e in r['errors']), 'row on/after cutover rejected')
c1 = call(admin, 'POST', '/api/legacy/import', {'filename': 'old.csv', 'data': b64(OLD_CSV)})
check(c1['inserted'] == 3, 'legacy import inserts only valid rows')
call(admin, 'POST', '/api/legacy/import', {'filename': 'old.csv', 'data': b64(OLD_CSV)}, expect=400)   # same file twice
check(call(admin, 'GET', '/api/items/%d' % it_id)['item']['qty'] == q0, 'legacy import does not change stock')
check(len(call(admin, 'GET', '/api/items/%d' % it_id)['legacy']) >= 1, 'item card shows legacy moves')
check(len(call(admin, 'GET', '/api/machines/%d' % m_id)['legacy']) >= 1, 'machine page shows legacy moves')
call(store_no_items_manage, 'POST', '/api/legacy/import', {...}, expect=403)
call(admin, 'DELETE', '/api/legacy/batches/%d' % c1['batch_id'])
check(call(admin, 'GET', '/api/items/%d' % it_id)['legacy'] == [], 'deleting a batch removes its moves')
```
`OLD_CSV`: 4 أسطر — 3 بتواريخ 2024 (منها رقم قطعة بصيغة مختلفة عن صنف موجود، وآلية موجودة، وصنف غير موجود)، وسطر بتاريخ اليوم.

- [ ] **Step 1.6: نفّذ** `preview/commit/list_batches/delete_batch/item_moves/machine_moves/cutover` + المسارات في `app/web.py`:
  - `POST /api/legacy/preview` (`items_manage`, `db.read`)
  - `POST /api/legacy/import` (`items_manage`, `db.tx`)
  - `GET /api/legacy/batches` (`items_manage`)
  - `DELETE /api/legacy/batches/:id` (`items_manage`)

  ثم:
  - أضف `'legacy_moves', 'legacy_batches'` إلى بداية `BUSINESS_TABLES`.
  - أضف `p['legacy'] = legacy.item_moves(...)` في `get_item_detail`، و`legacy.machine_moves(...)` في `get_machine_detail`.
  - استدعِ `audit` عند الاعتماد والحذف.
  - المطابقة: `find_item_by_code` للأصناف، ومطابقة `norm(code)` أو `norm(plate_no)` للآليات.

- [ ] **Step 1.7: شغّل** `python3 tests/test_api.py` → `ALL PASSED`، و `python3 tests/test_replica.py` → `ALL PASSED` (الجداول الجديدة تُنسخ تلقائياً).

### Task 2: الواجهة — بطاقة الاستيراد، المعاينة، العرض

**Files:**
- Modify: `static/js/pages-stock.js` (بطاقة `/import`، بطاقة المادة، صفحة الآلية)
- Modify: `tools/uitest.js` (خطوتان)

**Interfaces:**
- Consumes: مسارات Task 1، و`item.legacy` / `machine.legacy` كمصفوفات `{date, ref, direction, qty, unit_cost, total, machine_code, party, part_no, item_name, notes}`.

- [ ] **Step 2.1: أضف خطوات UI الفاشلة** في `tools/uitest.js`:
  - `nav('/import')` → النقر على `#im-legacy` يفتح نافذة.
  - رفع `OLD_CSV` → يظهر جدول المعاينة `#lg-pv tbody tr` (≥ 4 أسطر) مع شارة أخطاء.
  - «اعتماد» → toast.
  - `nav('/items/<id>')` → يظهر `#it-legacy` وفيه سطر واحد على الأقل.

- [ ] **Step 2.2: شغّل** `node tools/uitest.js ar` → FAIL (`#im-legacy` غير موجود).

- [ ] **Step 2.3: نفّذ:**
  - **بطاقة الاستيراد:** استبدل البطاقة المعطّلة بزر `id="im-legacy"`، وأضف تحته قائمة الدفعات السابقة مع زر حذف وتأكيد.
  - **نافذة المعاينة:** ملخص (من–إلى، وارد/صادر، مطابق/غير مطابق، تاريخ التحوّل) وجدول `#lg-pv`. السطر الخاطئ بخلفية حمراء مع نص الخطأ، وزر «اعتماد {0} سطر سليم».
  - **بطاقة المادة:** `card(T('حركات قديمة قبل التحوّل (أرشيف — لا تؤثر على الرصيد)'), '<div id="it-legacy"></div>')`، تظهر فقط إذا وُجدت حركات.
  - **صفحة الآلية:** بطاقة مماثلة تعرض الصنف والكمية والتاريخ.

- [ ] **Step 2.4: شغّل** `node tools/uitest.js ar` و `en` → `FAIL 0`. ثم `node tools/mcheck.js` → OK.

### Task 3: الترجمة، الإصدار 1.2.0، التسليم

**Files:** `/home/claude/i18n/tm.json`، `missing_skip.txt`، `app/config.py`، `static/index.html`، `installer/ArkanWMS.iss`، `README-AR/EN.txt`، `CHANGELOG.txt`، `handover/HANDOVER-AR.md` (القسم 11).

- [ ] **Step 3.1:** `cd i18n && python3 extract.py && python3 build.py` ثم ترجمة كل سطر في `missing.txt` غير الموجود في `missing_skip.txt` → `grep -vxF -f missing_skip.txt missing.txt | wc -l` = **0**.
- [ ] **Step 3.2:** استبدل `1.1.1` بـ `1.2.0` في الملفات الخمسة، واكتب قسم CHANGELOG وقسم التسليم.
- [ ] **Step 3.3: شغّل كل الحزم:**
  - API، replica، updater: `ALL PASSED`
  - UI ar/en: `FAIL 0`
  - mcheck: OK
- [ ] **Step 3.4: الحزمة:** وقّع وابنِ `dist/ArkanWarehouse-v1.2.0.zip`، وتأكد من:
  - `unzip -l … | grep -c '\.key$'` = 0
  - تشغيل نظيف من الحزمة يُنشئ `legacy_moves`
