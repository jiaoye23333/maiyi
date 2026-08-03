"""产品销售进度 + 广告花费 - 数据存储层"""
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

    c.execute('''CREATE TABLE IF NOT EXISTS progress_business_report (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        parent_asin TEXT, child_asin TEXT, title TEXT,
        sessions INTEGER DEFAULT 0,
        conversion_rate REAL DEFAULT 0,
        page_views INTEGER DEFAULT 0,
        ordered_units INTEGER DEFAULT 0,
        ordered_sales REAL DEFAULT 0,
        site TEXT DEFAULT '',
        upload_time TEXT DEFAULT ''
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS progress_target (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        month TEXT, product_line TEXT, parent TEXT,
        asin TEXT, sku TEXT, owner TEXT, group_name TEXT,
        target_units INTEGER DEFAULT 0,
        target_sales REAL DEFAULT 0,
        target_profit REAL DEFAULT 0,
        target_ad_ratio REAL DEFAULT 0,
        target_promo_ratio REAL DEFAULT 0,
        target_storage_ratio REAL DEFAULT 0,
        target_shipping_ratio REAL DEFAULT 0,
        target_return_ratio REAL DEFAULT 0,
        target_replacement_ratio REAL DEFAULT 0,
        target_config_ratio REAL DEFAULT 0,
        site TEXT DEFAULT '',
        upload_time TEXT DEFAULT ''
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS progress_cost_profit (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_name TEXT, sku TEXT, product_name TEXT, owner TEXT, asin TEXT,
        units_sold INTEGER DEFAULT 0,
        sales_amount REAL DEFAULT 0,
        promotion_cost REAL DEFAULT 0,
        ad_cost REAL DEFAULT 0,
        ams_ad_cost REAL DEFAULT 0,
        dsp_ad_cost REAL DEFAULT 0,
        account_fee REAL DEFAULT 0,
        purchase_cost REAL DEFAULT 0,
        shipping_cost REAL DEFAULT 0,
        oversea_shipping REAL DEFAULT 0,
        replacement_cost REAL DEFAULT 0,
        fba_fee REAL DEFAULT 0,
        commission REAL DEFAULT 0,
        storage_fee REAL DEFAULT 0,
        long_term_storage REAL DEFAULT 0,
        oversea_storage REAL DEFAULT 0,
        return_cost REAL DEFAULT 0,
        offsite_promo REAL DEFAULT 0,
        review_cost REAL DEFAULT 0,
        deal_cost REAL DEFAULT 0,
        tax_cost REAL DEFAULT 0,
        overcapacity_fee REAL DEFAULT 0,
        config_fee REAL DEFAULT 0,
        digital_fee REAL DEFAULT 0,
        gross_profit REAL DEFAULT 0,
        net_profit REAL DEFAULT 0,
        site TEXT DEFAULT '',
        upload_time TEXT DEFAULT ''
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS progress_ad_report (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sku TEXT, asin TEXT, campaign_name TEXT,
        spend REAL DEFAULT 0,
        impressions INTEGER DEFAULT 0,
        clicks INTEGER DEFAULT 0,
        orders_7d INTEGER DEFAULT 0,
        sales_7d REAL DEFAULT 0,
        site TEXT DEFAULT '',
        upload_time TEXT DEFAULT ''
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS progress_owner (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        site TEXT, asin TEXT, sku TEXT, product_name TEXT,
        product_category TEXT DEFAULT '',
        product_subcategory TEXT DEFAULT '',
        owner TEXT DEFAULT '',
        group_name TEXT DEFAULT '',
        sale_status TEXT DEFAULT '',
        upload_time TEXT DEFAULT ''
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS progress_last_month (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_name TEXT, sku TEXT, product_name TEXT, owner TEXT, asin TEXT,
        units_sold INTEGER DEFAULT 0,
        sales_amount REAL DEFAULT 0,
        promotion_cost REAL DEFAULT 0,
        ad_cost REAL DEFAULT 0,
        purchase_cost REAL DEFAULT 0,
        shipping_cost REAL DEFAULT 0,
        fba_fee REAL DEFAULT 0,
        commission REAL DEFAULT 0,
        storage_fee REAL DEFAULT 0,
        gross_profit REAL DEFAULT 0,
        net_profit REAL DEFAULT 0,
        site TEXT DEFAULT '',
        upload_time TEXT DEFAULT ''
    )''')

    conn.commit()
    conn.close()

def clear_progress_tables():
    conn = get_conn()
    c = conn.cursor()
    for t in ['progress_business_report', 'progress_target', 'progress_cost_profit',
              'progress_ad_report', 'progress_owner', 'progress_last_month']:
        c.execute(f'DELETE FROM {t}')
    conn.commit()
    conn.close()

def _with_site(records, site):
    out = []
    for r in records:
        d = dict(r)
        d['site'] = site
        out.append(d)
    return out

def bulk_insert(table, records, site=''):
    if not records:
        return
    records = _with_site(records, site) if site else records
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

def get_business_report():
    conn = get_conn(); c = conn.cursor()
    c.execute('SELECT * FROM progress_business_report')
    rows = [dict(r) for r in c.fetchall()]; conn.close(); return rows

def get_targets():
    conn = get_conn(); c = conn.cursor()
    c.execute('SELECT * FROM progress_target')
    rows = [dict(r) for r in c.fetchall()]; conn.close(); return rows

def get_cost_profit():
    conn = get_conn(); c = conn.cursor()
    c.execute('SELECT * FROM progress_cost_profit')
    rows = [dict(r) for r in c.fetchall()]; conn.close(); return rows

def get_ad_report():
    conn = get_conn(); c = conn.cursor()
    c.execute('SELECT * FROM progress_ad_report')
    rows = [dict(r) for r in c.fetchall()]; conn.close(); return rows

def get_progress_owners():
    conn = get_conn(); c = conn.cursor()
    c.execute('SELECT * FROM progress_owner')
    rows = [dict(r) for r in c.fetchall()]; conn.close(); return rows

def get_last_month():
    conn = get_conn(); c = conn.cursor()
    c.execute('SELECT * FROM progress_last_month')
    rows = [dict(r) for r in c.fetchall()]; conn.close(); return rows

def has_progress_data():
    conn = get_conn(); c = conn.cursor()
    c.execute('SELECT COUNT(*) FROM progress_cost_profit')
    count = c.fetchone()[0]; conn.close(); return count > 0

def has_ad_data():
    conn = get_conn(); c = conn.cursor()
    c.execute('SELECT COUNT(*) FROM progress_ad_report')
    count = c.fetchone()[0]; conn.close(); return count > 0
