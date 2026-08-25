"""DOTD 提报专用数据源 - 存储层
用户单独准备一份含全部提报条件字段(星级/划线价/Was/最低价/PQS/OPS等)的数据源，
按站点存储，上传覆盖更新。
"""
import sqlite3
import os
import json
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'om_dashboard.db')


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_table():
    """查询前确保表存在且结构完整（CREATE IF NOT EXISTS + 兼容旧表补列）"""
    init_tables()


def init_tables():
    conn = get_conn()
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS dotd_data (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        site TEXT DEFAULT '',
        sheet TEXT DEFAULT '',
        sku TEXT DEFAULT '',
        asin TEXT DEFAULT '',
        raw_data TEXT DEFAULT '{}',
        upload_time TEXT DEFAULT ''
    )''')
    # 兼容旧表（无 sheet 列）
    try:
        c.execute("ALTER TABLE dotd_data ADD COLUMN sheet TEXT DEFAULT ''")
    except Exception:
        pass
    conn.commit()
    conn.close()


def save_dotd(items, site=''):
    """覆盖保存：先删该站点旧数据，再写入新数据
    items: [{sheet, sku, asin, raw}]"""
    _ensure_table()
    conn = get_conn()
    c = conn.cursor()
    c.execute('DELETE FROM dotd_data WHERE site=?', (site,))
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    for it in items:
        c.execute('INSERT INTO dotd_data (site, sheet, sku, asin, raw_data, upload_time) VALUES (?,?,?,?,?,?)',
                  (site, it.get('sheet', ''), it.get('sku', ''), it.get('asin', ''),
                   json.dumps(it.get('raw', {}), ensure_ascii=False), now))
    conn.commit()
    conn.close()


def get_dotd(site=''):
    _ensure_table()
    conn = get_conn()
    c = conn.cursor()
    if site:
        c.execute('SELECT * FROM dotd_data WHERE site=?', (site,))
    else:
        c.execute('SELECT * FROM dotd_data')
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


def has_dotd(site=''):
    _ensure_table()
    conn = get_conn()
    c = conn.cursor()
    if site:
        c.execute('SELECT COUNT(*) FROM dotd_data WHERE site=?', (site,))
    else:
        c.execute('SELECT COUNT(*) FROM dotd_data')
    count = c.fetchone()[0]
    conn.close()
    return count > 0


def latest_upload_time(site=''):
    _ensure_table()
    conn = get_conn()
    c = conn.cursor()
    c.execute('SELECT MAX(upload_time) FROM dotd_data WHERE site=?', (site,))
    row = c.fetchone()
    conn.close()
    return row[0] if row and row[0] else ''
