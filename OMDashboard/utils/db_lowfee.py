"""低库存水平费 - 数据存储层"""
import sqlite3
import os
import json
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'om_dashboard.db')

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_tables():
    conn = get_conn()
    c = conn.cursor()

    # FBA库存表
    c.execute('''CREATE TABLE IF NOT EXISTS lowfee_inventory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sku TEXT, fnsku TEXT, asin TEXT, product_name TEXT,
        sellable_stock INTEGER DEFAULT 0,
        reserved_stock INTEGER DEFAULT 0,
        in_transit INTEGER DEFAULT 0,
        inbound_working INTEGER DEFAULT 0,
        inbound_shipped INTEGER DEFAULT 0,
        inbound_receiving INTEGER DEFAULT 0,
        short_term_supply_days REAL DEFAULT 0,
        long_term_supply_days REAL DEFAULT 0,
        size_tier TEXT DEFAULT '',
        shipping_weight TEXT DEFAULT '',
        estimated_excess_qty INTEGER DEFAULT 0,
        condition TEXT DEFAULT '',
        price REAL DEFAULT 0,
        site TEXT DEFAULT '',
        upload_time TEXT DEFAULT ''
    )''')
    # 兼容旧表
    for col_def in [
        'estimated_excess_qty INTEGER DEFAULT 0',
        "condition TEXT DEFAULT ''",
        'price REAL DEFAULT 0',
        "site TEXT DEFAULT ''",
    ]:
        try:
            c.execute(f'ALTER TABLE lowfee_inventory ADD COLUMN {col_def}')
        except:
            pass

    # 销售成本表
    c.execute('''CREATE TABLE IF NOT EXISTS lowfee_cost (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        asin TEXT, sku TEXT, product_name TEXT,
        units_sold INTEGER DEFAULT 0,
        sales_amount REAL DEFAULT 0,
        low_fee_per_unit REAL DEFAULT 0,
        low_fee_total REAL DEFAULT 0,
        site TEXT DEFAULT '',
        upload_time TEXT DEFAULT ''
    )''')
    try:
        c.execute("ALTER TABLE lowfee_cost ADD COLUMN site TEXT DEFAULT ''")
    except:
        pass

    # 物流追踪表
    c.execute('''CREATE TABLE IF NOT EXISTS lowfee_logistics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sku TEXT, shipment_id TEXT,
        quantity INTEGER DEFAULT 0,
        expected_fba_date TEXT,
        estimated_transit_days INTEGER DEFAULT 0,
        status TEXT DEFAULT '',
        site TEXT DEFAULT '',
        upload_time TEXT DEFAULT ''
    )''')
    try:
        c.execute("ALTER TABLE lowfee_logistics ADD COLUMN site TEXT DEFAULT ''")
    except:
        pass

    # ASIN负责人表
    c.execute('''CREATE TABLE IF NOT EXISTS lowfee_owner (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        asin TEXT, sku TEXT, product_name TEXT,
        owner TEXT DEFAULT '', product_category TEXT DEFAULT '',
        product_subcategory TEXT DEFAULT '', group_name TEXT DEFAULT '',
        clearance TEXT DEFAULT '',
        site TEXT DEFAULT '',
        upload_time TEXT DEFAULT ''
    )''')
    try:
        c.execute("ALTER TABLE lowfee_owner ADD COLUMN site TEXT DEFAULT ''")
    except:
        pass
    try:
        c.execute("ALTER TABLE lowfee_owner ADD COLUMN clearance TEXT DEFAULT ''")
    except:
        pass

    # 亚马逊物流库存-补充
    c.execute('''CREATE TABLE IF NOT EXISTS lowfee_supplement (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sku TEXT, asin TEXT,
        raw_data TEXT DEFAULT '{}',
        site TEXT DEFAULT '',
        upload_time TEXT DEFAULT ''
    )''')
    try:
        c.execute("ALTER TABLE lowfee_supplement ADD COLUMN site TEXT DEFAULT ''")
    except:
        pass

    # 低库存水平费快照表
    c.execute('''CREATE TABLE IF NOT EXISTS lowfee_snapshot (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sku TEXT,
        upload_date TEXT,
        t30 REAL DEFAULT 0,
        t90 REAL DEFAULT 0,
        stock INTEGER DEFAULT 0,
        daily_rate REAL DEFAULT 0,
        status TEXT DEFAULT '',
        site TEXT DEFAULT '',
        upload_time TEXT DEFAULT ''
    )''')
    try:
        c.execute("ALTER TABLE lowfee_snapshot ADD COLUMN site TEXT DEFAULT ''")
    except:
        pass

    conn.commit()
    conn.close()

def _with_site(records, site):
    """给每条记录添加 site 字段"""
    out = []
    for r in records:
        d = dict(r)
        d['site'] = site
        out.append(d)
    return out

def clear_lowfee_tables(site=''):
    conn = get_conn()
    c = conn.cursor()
    tables = ['lowfee_inventory', 'lowfee_cost', 'lowfee_logistics', 'lowfee_owner', 'lowfee_supplement']
    if site:
        for t in tables:
            c.execute(f'DELETE FROM {t} WHERE site=?', (site,))
    else:
        for t in tables:
            c.execute(f'DELETE FROM {t}')
    conn.commit()
    conn.close()

def bulk_insert(table, records, site=''):
    if not records:
        return
    records = _with_site(records, site)
    conn = get_conn()
    c = conn.cursor()
    if site:
        c.execute(f'DELETE FROM {table} WHERE site=?', (site,))
    else:
        c.execute(f'DELETE FROM {table}')
    placeholders = ','.join(['?' for _ in records[0]])
    cols = ','.join(records[0].keys())
    for rec in records:
        values = [json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v for v in rec.values()]
        c.execute(f'INSERT INTO {table} ({cols}) VALUES ({placeholders})', values)
    conn.commit()
    conn.close()

def get_inventory(site=''):
    conn = get_conn(); c = conn.cursor()
    if site:
        c.execute('SELECT * FROM lowfee_inventory WHERE site=?', (site,))
    else:
        c.execute('SELECT * FROM lowfee_inventory')
    rows = [dict(r) for r in c.fetchall()]; conn.close(); return rows

def get_costs(site=''):
    conn = get_conn(); c = conn.cursor()
    if site:
        c.execute('SELECT * FROM lowfee_cost WHERE site=?', (site,))
    else:
        c.execute('SELECT * FROM lowfee_cost')
    rows = [dict(r) for r in c.fetchall()]; conn.close(); return rows

def get_logistics(site=''):
    conn = get_conn(); c = conn.cursor()
    if site:
        c.execute('SELECT * FROM lowfee_logistics WHERE site=?', (site,))
    else:
        c.execute('SELECT * FROM lowfee_logistics')
    rows = [dict(r) for r in c.fetchall()]; conn.close(); return rows

def get_owners(site=''):
    conn = get_conn(); c = conn.cursor()
    if site:
        c.execute('SELECT * FROM lowfee_owner WHERE site=?', (site,))
    else:
        c.execute('SELECT * FROM lowfee_owner')
    rows = [dict(r) for r in c.fetchall()]; conn.close(); return rows

def get_merged_owners(site=''):
    """合并 lowfee_owner + progress_owner 的负责人数据（站点级）"""
    merged = get_owners(site=site)
    try:
        import sys, os
        _root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if _root not in sys.path:
            sys.path.insert(0, _root)
        from utils.db_progress import get_progress_owners
        prog = get_progress_owners()
        seen = {(o.get('sku',''), o.get('asin','')) for o in merged}
        for o in prog:
            if o.get('site') == site and (o.get('sku',''), o.get('asin','')) not in seen:
                merged.append(o)
    except Exception:
        pass
    return merged

def get_supplement(site=''):
    conn = get_conn(); c = conn.cursor()
    if site:
        c.execute('SELECT * FROM lowfee_supplement WHERE site=?', (site,))
    else:
        c.execute('SELECT * FROM lowfee_supplement')
    rows = [dict(r) for r in c.fetchall()]; conn.close(); return rows

def has_lowfee_data(site=''):
    conn = get_conn(); c = conn.cursor()
    if site:
        c.execute('SELECT COUNT(*) FROM lowfee_inventory WHERE site=?', (site,))
    else:
        c.execute('SELECT COUNT(*) FROM lowfee_inventory')
    count = c.fetchone()[0]; conn.close(); return count > 0

def save_snapshot(sku, upload_date, t30, t90, stock, daily_rate, status, site=''):
    conn = get_conn(); c = conn.cursor()
    c.execute('INSERT INTO lowfee_snapshot (sku, upload_date, t30, t90, stock, daily_rate, status, site, upload_time) VALUES (?,?,?,?,?,?,?,?,?)',
              (sku, upload_date, t30, t90, stock, daily_rate, status, site, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    conn.commit(); conn.close()

def get_snapshots(sku=None, limit=10, site=''):
    conn = get_conn(); c = conn.cursor()
    if sku and site:
        c.execute('SELECT * FROM lowfee_snapshot WHERE sku=? AND site=? ORDER BY upload_date DESC LIMIT ?', (sku, site, limit))
    elif sku:
        c.execute('SELECT * FROM lowfee_snapshot WHERE sku=? ORDER BY upload_date DESC LIMIT ?', (sku, limit))
    elif site:
        c.execute('SELECT * FROM lowfee_snapshot WHERE site=? ORDER BY upload_date DESC LIMIT ?', (site, limit))
    else:
        c.execute('SELECT * FROM lowfee_snapshot ORDER BY upload_date DESC LIMIT ?', (limit,))
    rows = [dict(r) for r in c.fetchall()]; conn.close(); return rows
