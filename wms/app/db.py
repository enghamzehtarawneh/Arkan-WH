# -*- coding: utf-8 -*-
"""قاعدة البيانات (SQLite) — مخطط الجداول، الاتصال، النسخ الاحتياطي"""
import functools
import re
import sqlite3
import threading
from contextlib import contextmanager

from . import config

WRITE_LOCK = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS counters (key TEXT PRIMARY KEY, value INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  full_name TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'storekeeper',
  perms TEXT NOT NULL DEFAULT '[]',
  pw_hash TEXT NOT NULL,
  pw_salt TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  last_seen TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  part_no TEXT NOT NULL UNIQUE COLLATE NOCASE,
  alt_part_nos TEXT NOT NULL DEFAULT '',
  name TEXT NOT NULL,
  name_en TEXT NOT NULL DEFAULT '',
  category_id INTEGER REFERENCES categories(id),
  unit TEXT NOT NULL DEFAULT 'حبة',
  location TEXT NOT NULL DEFAULT '',
  brand TEXT NOT NULL DEFAULT '',
  models TEXT NOT NULL DEFAULT '',
  min_qty REAL NOT NULL DEFAULT 0,
  max_qty REAL NOT NULL DEFAULT 0,
  qty REAL NOT NULL DEFAULT 0,
  avg_cost REAL NOT NULL DEFAULT 0,
  last_cost REAL NOT NULL DEFAULT 0,
  notes TEXT NOT NULL DEFAULT '',
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS machines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE COLLATE NOCASE,
  type TEXT NOT NULL DEFAULT '',
  model TEXT NOT NULL DEFAULT '',
  serial_no TEXT NOT NULL DEFAULT '',
  site TEXT NOT NULL DEFAULT '',
  year INTEGER,
  hour_meter REAL NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'عاملة',
  notes TEXT NOT NULL DEFAULT '',
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS employees (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  job_title TEXT NOT NULL DEFAULT '',
  department TEXT NOT NULL DEFAULT '',
  phone TEXT NOT NULL DEFAULT '',
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS suppliers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  contact TEXT NOT NULL DEFAULT '',
  phone TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '',
  address TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '',
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vouchers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  no TEXT NOT NULL UNIQUE,
  type TEXT NOT NULL,
  date TEXT NOT NULL,
  time TEXT NOT NULL,
  supplier_id INTEGER REFERENCES suppliers(id),
  invoice_id INTEGER REFERENCES invoices(id),
  pr_id INTEGER REFERENCES purchase_requests(id),
  machine_id INTEGER REFERENCES machines(id),
  wo_id INTEGER REFERENCES work_orders(id),
  employee_id INTEGER REFERENCES employees(id),
  receiver_name TEXT NOT NULL DEFAULT '',
  hour_meter REAL,
  reason TEXT NOT NULL DEFAULT '',
  ref_no TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '',
  total REAL NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'posted',
  stocktake_id INTEGER,
  created_by INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL,
  cancelled_by INTEGER,
  cancelled_at TEXT,
  cancel_reason TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_v_type_date ON vouchers(type, date);
CREATE INDEX IF NOT EXISTS ix_v_machine ON vouchers(machine_id, date);
CREATE INDEX IF NOT EXISTS ix_v_invoice ON vouchers(invoice_id);
CREATE INDEX IF NOT EXISTS ix_v_pr ON vouchers(pr_id);
CREATE INDEX IF NOT EXISTS ix_v_wo ON vouchers(wo_id);

CREATE TABLE IF NOT EXISTS voucher_lines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  voucher_id INTEGER NOT NULL REFERENCES vouchers(id),
  item_id INTEGER NOT NULL REFERENCES items(id),
  qty REAL NOT NULL,
  unit_cost REAL NOT NULL DEFAULT 0,
  total REAL NOT NULL DEFAULT 0,
  notes TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_vl_voucher ON voucher_lines(voucher_id);
CREATE INDEX IF NOT EXISTS ix_vl_item ON voucher_lines(item_id);

CREATE TABLE IF NOT EXISTS stock_ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  item_id INTEGER NOT NULL REFERENCES items(id),
  voucher_id INTEGER REFERENCES vouchers(id),
  line_id INTEGER,
  ts TEXT NOT NULL,
  qty_in REAL NOT NULL DEFAULT 0,
  qty_out REAL NOT NULL DEFAULT 0,
  unit_cost REAL NOT NULL DEFAULT 0,
  balance REAL NOT NULL,
  avg_cost REAL NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  user_id INTEGER
);
CREATE INDEX IF NOT EXISTS ix_sl_item ON stock_ledger(item_id, id);

CREATE TABLE IF NOT EXISTS purchase_requests (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  no TEXT NOT NULL UNIQUE,
  date TEXT NOT NULL,
  requested_by TEXT NOT NULL DEFAULT '',
  machine_id INTEGER REFERENCES machines(id),
  wo_id INTEGER REFERENCES work_orders(id),
  supplier_id INTEGER REFERENCES suppliers(id),
  priority TEXT NOT NULL DEFAULT 'normal',
  needed_by TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'pending',
  notes TEXT NOT NULL DEFAULT '',
  created_by INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  approved_by INTEGER,
  approved_at TEXT,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pr_lines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  pr_id INTEGER NOT NULL REFERENCES purchase_requests(id),
  item_id INTEGER REFERENCES items(id),
  part_no TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  unit TEXT NOT NULL DEFAULT '',
  qty REAL NOT NULL,
  est_price REAL NOT NULL DEFAULT 0,
  received_qty REAL NOT NULL DEFAULT 0,
  notes TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_prl_pr ON pr_lines(pr_id);
CREATE INDEX IF NOT EXISTS ix_prl_item ON pr_lines(item_id);

CREATE TABLE IF NOT EXISTS invoices (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
  invoice_no TEXT NOT NULL,
  date TEXT NOT NULL,
  due_date TEXT NOT NULL DEFAULT '',
  pr_id INTEGER REFERENCES purchase_requests(id),
  amount REAL NOT NULL DEFAULT 0,
  tax_rate REAL NOT NULL DEFAULT 0,
  tax REAL NOT NULL DEFAULT 0,
  total REAL NOT NULL DEFAULT 0,
  paid REAL NOT NULL DEFAULT 0,
  auto_amount INTEGER NOT NULL DEFAULT 1,
  status TEXT NOT NULL DEFAULT 'unpaid',
  notes TEXT NOT NULL DEFAULT '',
  created_by INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE(supplier_id, invoice_no)
);
CREATE TABLE IF NOT EXISTS invoice_charges (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  invoice_id INTEGER NOT NULL REFERENCES invoices(id),
  kind TEXT NOT NULL,
  amount REAL NOT NULL,
  ref TEXT NOT NULL DEFAULT '',
  date TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '',
  created_by INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ic_invoice ON invoice_charges(invoice_id);
CREATE TABLE IF NOT EXISTS payments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  invoice_id INTEGER NOT NULL REFERENCES invoices(id),
  date TEXT NOT NULL,
  amount REAL NOT NULL,
  method TEXT NOT NULL DEFAULT '',
  ref TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '',
  created_by INTEGER NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS work_orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  no TEXT NOT NULL UNIQUE,
  machine_id INTEGER NOT NULL REFERENCES machines(id),
  date_open TEXT NOT NULL,
  type TEXT NOT NULL DEFAULT '',
  priority TEXT NOT NULL DEFAULT 'normal',
  description TEXT NOT NULL DEFAULT '',
  technician TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'open',
  hour_meter REAL,
  date_done TEXT NOT NULL DEFAULT '',
  done_notes TEXT NOT NULL DEFAULT '',
  labor_hours REAL NOT NULL DEFAULT 0,
  labor_cost REAL NOT NULL DEFAULT 0,
  external_cost REAL NOT NULL DEFAULT 0,
  external_desc TEXT NOT NULL DEFAULT '',
  downtime_hours REAL NOT NULL DEFAULT 0,
  created_by INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_wo_machine ON work_orders(machine_id);

CREATE TABLE IF NOT EXISTS stocktakes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  no TEXT NOT NULL UNIQUE,
  date TEXT NOT NULL,
  scope TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'open',
  notes TEXT NOT NULL DEFAULT '',
  adj_voucher_id INTEGER,
  created_by INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  approved_by INTEGER,
  approved_at TEXT
);
CREATE TABLE IF NOT EXISTS stocktake_lines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  stocktake_id INTEGER NOT NULL REFERENCES stocktakes(id),
  item_id INTEGER NOT NULL REFERENCES items(id),
  system_qty REAL NOT NULL,
  counted_qty REAL,
  unit_cost REAL NOT NULL DEFAULT 0,
  note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_stl_st ON stocktake_lines(stocktake_id);

CREATE TABLE IF NOT EXISTS status_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  entity TEXT NOT NULL,
  entity_id INTEGER NOT NULL,
  status TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  user_id INTEGER,
  ts TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_sh ON status_history(entity, entity_id);

CREATE TABLE IF NOT EXISTS attachments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  entity TEXT NOT NULL,
  entity_id INTEGER NOT NULL,
  filename TEXT NOT NULL,
  stored TEXT NOT NULL,
  size INTEGER NOT NULL DEFAULT 0,
  mime TEXT NOT NULL DEFAULT '',
  uploaded_by INTEGER,
  uploaded_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_att ON attachments(entity, entity_id);

CREATE TABLE IF NOT EXISTS units (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  no TEXT NOT NULL UNIQUE,
  kind TEXT NOT NULL,
  item_id INTEGER REFERENCES items(id),
  part_no TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  serial_no TEXT NOT NULL DEFAULT '',
  size TEXT NOT NULL DEFAULT '',
  brand TEXT NOT NULL DEFAULT '',
  mfg_year TEXT NOT NULL DEFAULT '',
  origin TEXT NOT NULL DEFAULT 'new',
  status TEXT NOT NULL DEFAULT 'in_stock',
  condition TEXT NOT NULL DEFAULT 'good',
  machine_id INTEGER REFERENCES machines(id),
  position TEXT NOT NULL DEFAULT '',
  mount_date TEXT NOT NULL DEFAULT '',
  mount_hour_meter REAL,
  cost REAL NOT NULL DEFAULT 0,
  repair_cost REAL NOT NULL DEFAULT 0,
  pending_charge REAL NOT NULL DEFAULT 0,
  total_hours REAL NOT NULL DEFAULT 0,
  location TEXT NOT NULL DEFAULT '',
  supplier_id INTEGER REFERENCES suppliers(id),
  never_mounted INTEGER NOT NULL DEFAULT 1,
  notes TEXT NOT NULL DEFAULT '',
  created_by INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_units_kind ON units(kind, status);
CREATE INDEX IF NOT EXISTS ix_units_machine ON units(machine_id);
CREATE TABLE IF NOT EXISTS unit_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  unit_id INTEGER NOT NULL REFERENCES units(id),
  type TEXT NOT NULL,
  ref_no TEXT NOT NULL DEFAULT '',
  date TEXT NOT NULL,
  machine_id INTEGER REFERENCES machines(id),
  position TEXT NOT NULL DEFAULT '',
  hour_meter REAL,
  hours REAL,
  wo_id INTEGER REFERENCES work_orders(id),
  voucher_id INTEGER REFERENCES vouchers(id),
  supplier_id INTEGER REFERENCES suppliers(id),
  vendor_name TEXT NOT NULL DEFAULT '',
  job_no TEXT NOT NULL DEFAULT '',
  invoice_no TEXT NOT NULL DEFAULT '',
  invoice_id INTEGER,
  cost REAL NOT NULL DEFAULT 0,
  person TEXT NOT NULL DEFAULT '',
  reason TEXT NOT NULL DEFAULT '',
  condition TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT '',
  return_date TEXT NOT NULL DEFAULT '',
  expected_date TEXT NOT NULL DEFAULT '',
  warranty TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '',
  user_id INTEGER,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ue_unit ON unit_events(unit_id, id);
CREATE INDEX IF NOT EXISTS ix_ue_machine ON unit_events(machine_id, date);
CREATE INDEX IF NOT EXISTS ix_ue_type ON unit_events(type, status);

CREATE TABLE IF NOT EXISTS devices (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  token_hash TEXT NOT NULL UNIQUE,
  created_by INTEGER,
  created_at TEXT NOT NULL,
  last_seen TEXT NOT NULL DEFAULT '',
  last_ip TEXT NOT NULL DEFAULT '',
  active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  user_id INTEGER,
  action TEXT NOT NULL,
  entity TEXT NOT NULL DEFAULT '',
  entity_id INTEGER,
  details TEXT NOT NULL DEFAULT ''
);
"""

DEFAULT_SETTINGS = {
    'company_name': 'شركة أركان للمقاولات الإنشائية والتعهدات التعدينية ذ.م.م',
    'company_name_en': 'ARKAN for Contracting Construction & Mining Work L.T.D',
    'project_name': 'مشروع الحسا',
    'company_info': '',
    'work_sites': 'خام 14\nخام 46',
    'currency': 'د.أ',
    'currency_decimals': '3',
    'tax_rate': '0',
    'payment_terms': '30',
    'ai_provider': 'none',
    'ai_model': '',
    'ai_api_key': '',
    'ai_base_url': 'http://localhost:11434/v1',
    'backup_dir_extra': '',
    'admins_manage_users': '1',
    'ops_device_mode': 'all',
    'code_seal': '',
    'backup_interval_hours': '4',
    'session_idle_hours': '8',
    'schema_version': '1',
}

# ---------------------------------------------------------------- تطبيع النص العربي للبحث
_TASHKEEL = re.compile('[ؐ-ًؚ-ٰٟۖ-ۭـ]')
_TRANS = str.maketrans({
    'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ٱ': 'ا', 'ة': 'ه', 'ى': 'ي', 'ؤ': 'و', 'ئ': 'ي',
    '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4', '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9',
})
_STRIP = re.compile(r'[\s\-_./\\%]+')


@functools.lru_cache(maxsize=65536)
def _norm_str(s):
    s = s.lower()
    s = _TASHKEEL.sub('', s)
    s = s.translate(_TRANS)
    return _STRIP.sub('', s)


def norm(s):
    """يوحّد الحروف ويزيل المسافات والشرطات ليصبح البحث مرناً (1R0750 = 1R-0750)"""
    if s is None:
        return ''
    return _norm_str(str(s))


def connect():
    conn = sqlite3.connect(config.DB_PATH, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA busy_timeout=30000')
    conn.create_function('norm', 1, norm)
    return conn


@contextmanager
def read():
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def tx():
    """معاملة كتابة واحدة متسلسلة — كل عمليات المخزون تمر من هنا"""
    with WRITE_LOCK:
        conn = connect()
        try:
            conn.execute('BEGIN IMMEDIATE')
            yield conn
            conn.execute('COMMIT')
        except BaseException:
            try:
                conn.execute('ROLLBACK')
            except Exception:
                pass
            raise
        finally:
            conn.close()


def all_rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def one(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def scalar(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return r[0] if r else None


SCHEMA_V11 = """
CREATE TABLE IF NOT EXISTS work_completions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  no TEXT NOT NULL UNIQUE,
  date TEXT NOT NULL,
  repair_event_id INTEGER REFERENCES unit_events(id),
  unit_id INTEGER REFERENCES units(id),
  machine_id INTEGER REFERENCES machines(id),
  side_no TEXT NOT NULL DEFAULT '',
  request_no TEXT NOT NULL DEFAULT '',
  materials TEXT NOT NULL DEFAULT '',
  before_text TEXT NOT NULL DEFAULT '',
  after_text TEXT NOT NULL DEFAULT '',
  supplier_id INTEGER REFERENCES suppliers(id),
  vendor_name TEXT NOT NULL DEFAULT '',
  invoice_no TEXT NOT NULL DEFAULT '',
  invoice_id INTEGER,
  cost REAL NOT NULL DEFAULT 0,
  notes TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'active',
  created_by INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_wc_date ON work_completions(date);
CREATE INDEX IF NOT EXISTS ix_v_custody ON vouchers(custody_id);
CREATE TABLE IF NOT EXISTS login_fails (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL, ip TEXT NOT NULL, ts TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_lf_user ON login_fails(username, ts);
CREATE INDEX IF NOT EXISTS ix_lf_ip ON login_fails(ip, ts);
CREATE TABLE IF NOT EXISTS pm_plans (id INTEGER PRIMARY KEY AUTOINCREMENT, machine_id INTEGER NOT NULL REFERENCES machines(id),
  interval INTEGER NOT NULL, label TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1, UNIQUE(machine_id, interval));
CREATE TABLE IF NOT EXISTS pm_plan_items (id INTEGER PRIMARY KEY AUTOINCREMENT, plan_id INTEGER NOT NULL REFERENCES pm_plans(id),
  item_id INTEGER NOT NULL REFERENCES items(id), qty REAL NOT NULL, notes TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS meter_readings (id INTEGER PRIMARY KEY AUTOINCREMENT, machine_id INTEGER NOT NULL REFERENCES machines(id),
  reading REAL NOT NULL, date TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'manual', user_id INTEGER, created_at TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_mr_m ON meter_readings(machine_id, date);
CREATE TABLE IF NOT EXISTS pm_services (id INTEGER PRIMARY KEY AUTOINCREMENT, no TEXT NOT NULL UNIQUE, machine_id INTEGER NOT NULL REFERENCES machines(id),
  date TEXT NOT NULL, hour_meter REAL NOT NULL, level INTEGER NOT NULL, intervals TEXT NOT NULL DEFAULT '', voucher_id INTEGER REFERENCES vouchers(id),
  technician TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'active', created_by INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_pms_m ON pm_services(machine_id, hour_meter);
CREATE TABLE IF NOT EXISTS oil_samples (id INTEGER PRIMARY KEY AUTOINCREMENT, machine_id INTEGER NOT NULL REFERENCES machines(id),
  service_id INTEGER REFERENCES pm_services(id), date TEXT NOT NULL, hour_meter REAL, oil_hours REAL, compartment TEXT NOT NULL,
  lab_no TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'normal', vals TEXT NOT NULL DEFAULT '{}', notes TEXT NOT NULL DEFAULT '',
  oil_changed INTEGER NOT NULL DEFAULT 0, created_by INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_os_m ON oil_samples(machine_id, compartment, date);
CREATE TABLE IF NOT EXISTS comp_templates (id INTEGER PRIMARY KEY AUTOINCREMENT, equip_class TEXT NOT NULL, name TEXT NOT NULL, sort INTEGER NOT NULL DEFAULT 0,
  UNIQUE(equip_class, name));
CREATE TABLE IF NOT EXISTS machine_components (id INTEGER PRIMARY KEY AUTOINCREMENT, machine_id INTEGER NOT NULL REFERENCES machines(id),
  name TEXT NOT NULL, sort INTEGER NOT NULL DEFAULT 0, serial_no TEXT NOT NULL DEFAULT '', hidden INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_mc_m ON machine_components(machine_id);
CREATE TABLE IF NOT EXISTS comp_events (id INTEGER PRIMARY KEY AUTOINCREMENT, component_id INTEGER NOT NULL REFERENCES machine_components(id),
  machine_id INTEGER NOT NULL REFERENCES machines(id), date TEXT NOT NULL DEFAULT '', machine_hm REAL, kind TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
  cause TEXT NOT NULL DEFAULT '', vendor TEXT NOT NULL DEFAULT '', supplier_id INTEGER, from_to TEXT NOT NULL DEFAULT '', cost REAL NOT NULL DEFAULT 0,
  downtime_hours REAL, invoice_no TEXT NOT NULL DEFAULT '', meter_note TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT '', part_serial TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT 'manual', raw TEXT NOT NULL DEFAULT '', created_by INTEGER, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_ce_c ON comp_events(component_id);
CREATE TABLE IF NOT EXISTS get_sets (id INTEGER PRIMARY KEY AUTOINCREMENT, machine_id INTEGER NOT NULL REFERENCES machines(id), kind TEXT NOT NULL,
  item_id INTEGER REFERENCES items(id), part_no TEXT NOT NULL DEFAULT '', description TEXT NOT NULL DEFAULT '', brand TEXT NOT NULL DEFAULT '',
  supplier TEXT NOT NULL DEFAULT '', qty REAL NOT NULL DEFAULT 1, full_set INTEGER NOT NULL DEFAULT 1, parent_id INTEGER, site TEXT NOT NULL DEFAULT '',
  install_date TEXT NOT NULL, install_hm REAL, cost REAL NOT NULL DEFAULT 0, voucher_id INTEGER REFERENCES vouchers(id), status TEXT NOT NULL DEFAULT 'installed',
  remove_date TEXT, remove_hm REAL, life_hours REAL, remove_reason TEXT NOT NULL DEFAULT '', remove_notes TEXT NOT NULL DEFAULT '', meters REAL,
  flips INTEGER NOT NULL DEFAULT 0, notes TEXT NOT NULL DEFAULT '', created_by INTEGER, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_gs_m ON get_sets(machine_id, kind, status);
CREATE INDEX IF NOT EXISTS ix_gs_v ON get_sets(voucher_id);
CREATE TABLE IF NOT EXISTS tire_specs (size_key TEXT PRIMARY KEY, size TEXT NOT NULL, new_depth REAL, min_depth REAL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tire_depths (id INTEGER PRIMARY KEY AUTOINCREMENT, unit_id INTEGER NOT NULL REFERENCES units(id), date TEXT NOT NULL, depth REAL NOT NULL,
  machine_id INTEGER REFERENCES machines(id), position TEXT NOT NULL DEFAULT '', hour_meter REAL, notes TEXT NOT NULL DEFAULT '', user_id INTEGER, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_td_u ON tire_depths(unit_id, date);
CREATE TABLE IF NOT EXISTS get_events (id INTEGER PRIMARY KEY AUTOINCREMENT, set_id INTEGER NOT NULL REFERENCES get_sets(id), kind TEXT NOT NULL,
  date TEXT NOT NULL, hm REAL, notes TEXT NOT NULL DEFAULT '', created_by INTEGER, created_at TEXT NOT NULL);
"""


# فهارس أداء (إضافية فقط — لا تغيّر أي بيانات، ويمكن حذفها بـ DROP INDEX دون أثر على المنطق)
PERF_INDEXES = (
    'CREATE INDEX IF NOT EXISTS ix_sl_voucher ON stock_ledger(voucher_id)',
    'CREATE INDEX IF NOT EXISTS ix_ue_voucher ON unit_events(voucher_id)',
    'CREATE INDEX IF NOT EXISTS ix_units_item ON units(item_id, status)',
    'CREATE INDEX IF NOT EXISTS ix_units_serial ON units(serial_no)',
    'CREATE INDEX IF NOT EXISTS ix_wc_repair ON work_completions(repair_event_id)',
)


def init():
    config.ensure_dirs()
    conn = connect()
    try:
        try:
            conn.execute('PRAGMA journal_mode=WAL')
        except sqlite3.DatabaseError:
            pass
        conn.executescript(SCHEMA)
        # مراجع الحفظ: كل حفظ من النماذج يحمل رقماً فريداً من المتصفح؛ إعادة إرسال نفس الرقم لا تُدخل شيئاً مرتين
        conn.execute('CREATE TABLE IF NOT EXISTS request_refs (user_id INTEGER NOT NULL, ref TEXT NOT NULL, kind TEXT NOT NULL, '
                     'body_hash TEXT NOT NULL, result TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY (user_id, ref))')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_request_refs_created ON request_refs(created_at)')
        def add_col(table, col, ddl):
            if col not in [r[1] for r in conn.execute('PRAGMA table_info(%s)' % table).fetchall()]:
                conn.execute('ALTER TABLE %s ADD COLUMN %s %s' % (table, col, ddl))
        add_col('users', 'perms', "TEXT NOT NULL DEFAULT '[]'")
        add_col('vouchers', 'awaiting_invoice', 'INTEGER NOT NULL DEFAULT 0')
        add_col('purchase_requests', 'title', "TEXT NOT NULL DEFAULT ''")
        add_col('unit_events', 'awaiting_invoice', 'INTEGER NOT NULL DEFAULT 0')
        add_col('categories', 'section', "TEXT NOT NULL DEFAULT 'parts'")
        add_col('categories', 'name_en', "TEXT NOT NULL DEFAULT ''")
        add_col('items', 'oem_ref', "TEXT NOT NULL DEFAULT ''")
        add_col('machines', 'plate_no', "TEXT NOT NULL DEFAULT ''")
        add_col('suppliers', 'kind', "TEXT NOT NULL DEFAULT 'supplier'")
        add_col('items', 'sap_no', "TEXT NOT NULL DEFAULT ''")
        for c, ddl in (('site', "TEXT NOT NULL DEFAULT ''"), ('serial_no', "TEXT NOT NULL DEFAULT ''"), ('hour_meter', 'REAL'),
                       ('dept', "TEXT NOT NULL DEFAULT ''"), ('confirm_to', "TEXT NOT NULL DEFAULT ''"), ('supplier_name', "TEXT NOT NULL DEFAULT ''"),
                       ('supplier_address', "TEXT NOT NULL DEFAULT ''"), ('maint_manager', "TEXT NOT NULL DEFAULT ''"),
                       ('purpose', "TEXT NOT NULL DEFAULT ''"), ('comment', "TEXT NOT NULL DEFAULT ''")):
            add_col('purchase_requests', c, ddl)
        for c, ddl in (('sap_no', "TEXT NOT NULL DEFAULT ''"), ('alt_no', "TEXT NOT NULL DEFAULT ''"), ('cost_code', "TEXT NOT NULL DEFAULT ''"),
                       ('stock_at', 'REAL'), ('cons_prev', 'REAL'), ('cons_cur', 'REAL'), ('last_order', "TEXT NOT NULL DEFAULT ''"),
                       ('source', "TEXT NOT NULL DEFAULT 'order'"), ('issued_qty', 'REAL NOT NULL DEFAULT 0')):
            add_col('pr_lines', c, ddl)
        add_col('vouchers', 'party_kind', "TEXT NOT NULL DEFAULT ''")
        add_col('vouchers', 'party_name', "TEXT NOT NULL DEFAULT ''")
        add_col('vouchers', 'party_ref', "TEXT NOT NULL DEFAULT ''")
        add_col('vouchers', 'ext_machine', "TEXT NOT NULL DEFAULT ''")
        add_col('vouchers', 'recoverable', "INTEGER NOT NULL DEFAULT 0")
        add_col('vouchers', 'settled', "INTEGER NOT NULL DEFAULT 0")
        add_col('vouchers', 'settle_note', "TEXT NOT NULL DEFAULT ''")
        add_col('machines', 'fleet', "TEXT NOT NULL DEFAULT 'heavy'")
        add_col('machines', 'make', "TEXT NOT NULL DEFAULT ''")
        add_col('machines', 'meter_unit', "TEXT NOT NULL DEFAULT 'hours'")
        add_col('items', 'group_key', "TEXT NOT NULL DEFAULT ''")
        add_col('vouchers', 'site', "TEXT NOT NULL DEFAULT ''")
        add_col('work_orders', 'site', "TEXT NOT NULL DEFAULT ''")
        add_col('unit_events', 'site', "TEXT NOT NULL DEFAULT ''")
        # الإطارات على خطوتين: المواصفة، ووسم «اعتراض المهندس» على إطار مصروف بانتظار التركيب
        add_col('units', 'spec', "TEXT NOT NULL DEFAULT ''")
        add_col('units', 'issue_flag', "TEXT NOT NULL DEFAULT ''")
        add_col('vouchers', 'custody_id', 'INTEGER')
        add_col('voucher_lines', 'returned_qty', 'REAL NOT NULL DEFAULT 0')
        add_col('voucher_lines', 'closed_qty', 'REAL NOT NULL DEFAULT 0')
        add_col('voucher_lines', 'cond', "TEXT NOT NULL DEFAULT ''")
        add_col('voucher_lines', 'src_line_id', 'INTEGER')
        conn.executescript(SCHEMA_V11)
        add_col('work_completions', 'title', "TEXT NOT NULL DEFAULT ''")
        add_col('work_completions', 'kind', "TEXT NOT NULL DEFAULT 'repair'")
        add_col('items', 'where_used', "TEXT NOT NULL DEFAULT ''")
        add_col('work_completions', 'hour_meter', 'REAL')
        add_col('work_completions', 'serials', "TEXT NOT NULL DEFAULT ''")
        add_col('oil_samples', 'result_date', "TEXT NOT NULL DEFAULT ''")
        add_col('machines', 'equip_class', "TEXT NOT NULL DEFAULT ''")
        add_col('machines', 'engine_serial', "TEXT NOT NULL DEFAULT ''")
        add_col('machines', 'meter_replaced', 'INTEGER NOT NULL DEFAULT 0')
        # فواتير الاستيراد بعملة أجنبية: العملة وسعر الصرف على الفاتورة، والسعر الأصلي وحصة تكاليف الاستيراد على أسطر الإدخال
        add_col('invoices', 'currency', "TEXT NOT NULL DEFAULT 'JOD'")
        add_col('invoices', 'fx_rate', 'REAL NOT NULL DEFAULT 1')
        add_col('invoices', 'fx_date', "TEXT NOT NULL DEFAULT ''")
        add_col('invoices', 'fx_amount', 'REAL NOT NULL DEFAULT 0')
        add_col('invoices', 'tax_recoverable', 'INTEGER NOT NULL DEFAULT 1')
        add_col('voucher_lines', 'fx_price', 'REAL')
        add_col('voucher_lines', 'base_cost', 'REAL')
        add_col('voucher_lines', 'landed_share', 'REAL NOT NULL DEFAULT 0')
        # الجلسات القديمة كانت تحفظ الرمز نفسه؛ الآن تُحفظ بصمته (64 حرف hex) فقط — تُحذف القديمة (تسجيل دخول مرة واحدة)
        conn.execute("DELETE FROM sessions WHERE length(token)<>64 OR token GLOB '*[^0-9a-f]*'")
        conn.execute("UPDATE items SET group_key=norm(COALESCE(NULLIF(oem_ref,''), part_no)) WHERE group_key=''")
        conn.execute('CREATE INDEX IF NOT EXISTS ix_items_group ON items(group_key)')
        for ddl in PERF_INDEXES:
            conn.execute(ddl)
        from . import notify
        notify.setup(conn)
        from . import oils
        oils.setup(conn)
        from . import ux
        ux.setup(conn)
        from . import fleet
        fleet.setup(conn)
        for k, v in DEFAULT_SETTINGS.items():
            conn.execute('INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)', (k, v))
        # التكلفة بالسعر الإفرادي لكل توريد (FIFO): إعادة احتساب الحركات السابقة مرة واحدة على الجهاز الرئيسي
        from . import replica, core
        if not replica.is_standby():
            conn.execute('BEGIN')
            try:
                core.fifo_migrate(conn)
                conn.execute('COMMIT')
            except Exception:
                conn.execute('ROLLBACK')
                raise
    finally:
        conn.close()
