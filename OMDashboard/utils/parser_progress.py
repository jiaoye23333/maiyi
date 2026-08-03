"""产品销售进度 + 广告花费 - 数据解析层（增强版）
读取全部成本列和目标占比列
"""
import openpyxl
import re
from datetime import datetime

def parse_progress_file(file_path):
    wb = openpyxl.load_workbook(file_path, data_only=True)
    upload_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    result = {
        'business_report': [], 'targets': [], 'cost_profit': [],
        'ad_report': [], 'owners': [], 'last_month': [],
    }
    for name in wb.sheetnames:
        nc = name.strip()
        if nc == '业务报告':
            result['business_report'] = _parse_business_report(wb[name], upload_time)
        elif nc == 'all order':
            result['cost_profit'] = _parse_cost_profit(wb[name], upload_time)
        elif nc == '当月销售目标':
            result['targets'] = _parse_targets(wb[name], upload_time)
        elif nc == '广告数据':
            result['ad_report'] = _parse_ad_report(wb[name], upload_time)
        elif nc in ('ASIN 负责人', 'ASIN负责人'):
            result['owners'] = _parse_owners(wb[name], upload_time)
        elif nc == '上月 all order':
            result['last_month'] = _parse_last_month(wb[name], upload_time)
    wb.close()
    return result

def _parse_business_report(ws, upload_time):
    """业务报告: 1=父ASIN, 2=子ASIN, 3=标题, 4=会话数, 6=转化率, 8=浏览量, 14=订购量, 17=销售额"""
    items = []
    for r in range(2, ws.max_row + 1):
        ca = ws.cell(row=r, column=2).value
        if not ca: continue
        ca = str(ca).strip()
        if ca in ('(子)ASIN', ''): continue
        items.append({
            'parent_asin': str(ws.cell(row=r, column=1).value or ''),
            'child_asin': ca,
            'title': str(ws.cell(row=r, column=3).value or '')[:150],
            'sessions': _int(ws.cell(row=r, column=4).value),
            'conversion_rate': _flt(ws.cell(row=r, column=6).value),
            'page_views': _int(ws.cell(row=r, column=8).value),
            'ordered_units': _int(ws.cell(row=r, column=14).value),
            'ordered_sales': _flt(ws.cell(row=r, column=17).value),
            'upload_time': upload_time,
        })
    return items

def _parse_cost_profit(ws, upload_time):
    """all order - 读取全部53列
    数据从Row 4起, Row 3=真实表头
    1=小组, 3=SKU, 4=商品名, 5=负责人, 6=ASIN
    7=销量, 8=销售额, 9=促销, 10=广告类, 11=AMS, 12=DSP, 13=账户费
    14=授权代理, 15=EPR, 16=采购, 17=头程, 18=海外仓尾程, 19=Robert仓尾程
    20=重发, 21=FBA费, 22=佣金, 23=FBA仓储, 24=长期仓储
    25=海外仓仓储, 26=Robert仓仓储, 27=退货, 28=站外推广
    29=测评, 30=Deal, 31=税费, 32=超容, 33=赔偿, 34=VINE
    35=积分, 36=清货收入, 37=清货物料, 38=清算, 39=退货服务
    40=移除, 41=销毁, 42=入仓配置, 43=数字服务, 44=AWD仓储
    45=AWD尾程, 46=国内运费, 47=弃置, 48=返利, 49=赔偿供应商
    50=降本, 51=未退税, 52=毛利, 53=净利
    """
    items = []
    for r in range(4, ws.max_row + 1):
        sku = ws.cell(row=r, column=3).value
        if not sku: continue
        sku = str(sku).strip()
        if sku in ('SKU', 'sku排查', '', '合计'): continue
        sales = _flt(ws.cell(row=r, column=8).value)
        if sales == 0: continue
        items.append({
            'group_name': str(ws.cell(row=r, column=1).value or '').strip(),
            'sku': sku,
            'product_name': str(ws.cell(row=r, column=4).value or '')[:80],
            'owner': str(ws.cell(row=r, column=5).value or '').strip(),
            'asin': str(ws.cell(row=r, column=6).value or '').strip(),
            'units_sold': _int(ws.cell(row=r, column=7).value),
            'sales_amount': sales,
            'promotion_cost': _flt(ws.cell(row=r, column=9).value),
            'ad_cost': _flt(ws.cell(row=r, column=10).value),
            'ams_ad_cost': _flt(ws.cell(row=r, column=11).value),
            'dsp_ad_cost': _flt(ws.cell(row=r, column=12).value),
            'account_fee': _flt(ws.cell(row=r, column=13).value),
            'purchase_cost': _flt(ws.cell(row=r, column=16).value),
            'shipping_cost': _flt(ws.cell(row=r, column=17).value),
            'oversea_shipping': _flt(ws.cell(row=r, column=18).value),
            'replacement_cost': _flt(ws.cell(row=r, column=20).value),
            'fba_fee': _flt(ws.cell(row=r, column=21).value),
            'commission': _flt(ws.cell(row=r, column=22).value),
            'storage_fee': _flt(ws.cell(row=r, column=23).value),
            'long_term_storage': _flt(ws.cell(row=r, column=24).value),
            'oversea_storage': _flt(ws.cell(row=r, column=25).value),
            'return_cost': _flt(ws.cell(row=r, column=27).value),
            'offsite_promo': _flt(ws.cell(row=r, column=28).value),
            'review_cost': _flt(ws.cell(row=r, column=29).value),
            'deal_cost': _flt(ws.cell(row=r, column=30).value),
            'tax_cost': _flt(ws.cell(row=r, column=31).value),
            'overcapacity_fee': _flt(ws.cell(row=r, column=32).value),
            'config_fee': _flt(ws.cell(row=r, column=42).value),
            'digital_fee': _flt(ws.cell(row=r, column=43).value),
            'gross_profit': _flt(ws.cell(row=r, column=52).value),
            'net_profit': _flt(ws.cell(row=r, column=53).value),
            'upload_time': upload_time,
        })
    return items

def _parse_targets(ws, upload_time):
    """当月销售目标 - 读取全部占比列
    10=SKU, 11=ASIN, 14=负责人, 4=小组
    17=计划销量, 18=计划销额, 19=计划利润
    27=促销占比, 28=广告占比, 29=仓储占比, 30=尾程占比
    31=退货占比, 32=重发占比, 55=入库配置费
    """
    items = []
    for r in range(2, ws.max_row + 1):
        sku = ws.cell(row=r, column=10).value
        if not sku: continue
        sku = str(sku).strip()
        if sku in ('SKU', ''): continue
        tu = _int(ws.cell(row=r, column=17).value)
        if tu == 0: continue
        items.append({
            'month': str(ws.cell(row=r, column=2).value or '')[:7],
            'product_line': str(ws.cell(row=r, column=7).value or '').strip(),
            'parent': str(ws.cell(row=r, column=8).value or '').strip(),
            'asin': str(ws.cell(row=r, column=11).value or '').strip(),
            'sku': sku,
            'owner': str(ws.cell(row=r, column=14).value or '').strip(),
            'group_name': str(ws.cell(row=r, column=4).value or '').strip(),
            'target_units': tu,
            'target_sales': _flt(ws.cell(row=r, column=18).value),
            'target_profit': _flt(ws.cell(row=r, column=19).value),
            'target_ad_ratio': _flt(ws.cell(row=r, column=28).value) / 100,
            'target_promo_ratio': _flt(ws.cell(row=r, column=27).value) / 100,
            'target_storage_ratio': _flt(ws.cell(row=r, column=29).value) / 100,
            'target_shipping_ratio': _flt(ws.cell(row=r, column=30).value) / 100,
            'target_return_ratio': _flt(ws.cell(row=r, column=31).value) / 100,
            'target_replacement_ratio': _flt(ws.cell(row=r, column=32).value) / 100,
            'target_config_ratio': _flt(ws.cell(row=r, column=55).value) / 100 if ws.max_column >= 55 else 0,
            'upload_time': upload_time,
        })
    return items

def _parse_ad_report(ws, upload_time):
    """广告数据 - 从活动名提取ASIN"""
    items = []
    ap = re.compile(r'B[0-9A-Z]{7,11}')
    for r in range(2, ws.max_row + 1):
        campaign = ws.cell(row=r, column=2).value
        if not campaign: continue
        c = str(campaign).strip()
        asin = ''
        for p in c.split('-'):
            if ap.match(p.strip()):
                asin = p.strip(); break
        if not asin: continue
        items.append({
            'sku': c[:80], 'asin': asin,
            'campaign_name': c[:100],
            'spend': _flt(ws.cell(row=r, column=21).value),
            'impressions': _int(ws.cell(row=r, column=16).value),
            'clicks': _int(ws.cell(row=r, column=19).value),
            'orders_7d': _int(ws.cell(row=r, column=27).value),
            'sales_7d': _flt(ws.cell(row=r, column=28).value),
            'upload_time': upload_time,
        })
    return items

def _parse_owners(ws, upload_time):
    """ASIN负责人"""
    items = []
    for r in range(2, ws.max_row + 1):
        asin = ws.cell(row=r, column=5).value
        if not asin: continue
        a = str(asin).strip()
        if a in ('ASIN', 'ASIN ', '#N/A', ''): continue
        items.append({
            'site': 'US', 'asin': a,
            'sku': str(ws.cell(row=r, column=6).value or '').strip(),
            'product_name': str(ws.cell(row=r, column=4).value or '')[:50],
            'product_category': str(ws.cell(row=r, column=1).value or ''),
            'product_subcategory': str(ws.cell(row=r, column=2).value or ''),
            'owner': str(ws.cell(row=r, column=7).value or '').strip(),
            'group_name': str(ws.cell(row=r, column=8).value or '').strip(),
            'sale_status': '',
            'upload_time': upload_time,
        })
    return items

def _parse_last_month(ws, upload_time):
    """上月 all order - 与all order结构相同"""
    items = []
    for r in range(4, ws.max_row + 1):
        sku = ws.cell(row=r, column=3).value
        if not sku: continue
        sku = str(sku).strip()
        if sku in ('SKU', 'sku排查', '', '合计'): continue
        sales = _flt(ws.cell(row=r, column=8).value)
        if sales == 0: continue
        items.append({
            'group_name': str(ws.cell(row=r, column=1).value or '').strip(),
            'sku': sku,
            'product_name': str(ws.cell(row=r, column=4).value or '')[:80],
            'owner': str(ws.cell(row=r, column=5).value or '').strip(),
            'asin': str(ws.cell(row=r, column=6).value or '').strip(),
            'units_sold': _int(ws.cell(row=r, column=7).value),
            'sales_amount': sales,
            'promotion_cost': _flt(ws.cell(row=r, column=9).value),
            'ad_cost': _flt(ws.cell(row=r, column=10).value),
            'purchase_cost': _flt(ws.cell(row=r, column=16).value),
            'shipping_cost': _flt(ws.cell(row=r, column=17).value),
            'fba_fee': _flt(ws.cell(row=r, column=21).value),
            'commission': _flt(ws.cell(row=r, column=22).value),
            'storage_fee': _flt(ws.cell(row=r, column=23).value),
            'gross_profit': _flt(ws.cell(row=r, column=52).value),
            'net_profit': _flt(ws.cell(row=r, column=53).value),
            'upload_time': upload_time,
        })
    return items

def _int(v):
    if v is None: return 0
    try: return int(float(v))
    except: return 0

def _flt(v):
    if v is None: return 0.0
    try: return float(v)
    except: return 0.0
