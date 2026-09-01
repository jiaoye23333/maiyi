import streamlit as st
import os, sys
import io
import openpyxl
import pandas as pd
from datetime import datetime, timedelta
from collections import defaultdict

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

from utils.db_dotd import save_dotd, get_dotd, has_dotd, latest_upload_time
from utils.db_lowfee import (get_inventory as get_low_inventory, get_costs as get_low_costs,
                             get_supplement as get_low_supplement, get_logistics as get_low_logistics)
from utils.site_utils import site_selector
from utils.col_matcher import pick, load_raw

st.set_page_config(page_title="DOTD提报表", page_icon="🎯", layout="wide")

SITE = site_selector()

st.markdown("""
<style>
    .dash-header { background:linear-gradient(135deg,#1e3a5f,#2563eb); color:#fff; padding:18px 26px;
                   border-radius:12px; margin-bottom:16px; box-shadow:0 2px 10px rgba(37,99,235,.25); }
    .dash-header h1 { font-size:22px; font-weight:700; margin:0; }
    .dash-header .sub { font-size:13px; opacity:.9; margin-top:5px; }
    .col-cond { text-align:center; font-size:12px; color:#64748b; margin-bottom:2px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="dash-header">
  <h1>🎯 DOTD 提报筛选表</h1>
  <div class="sub">上传《DOTD活动筛选表-XX.xlsx》，数据自动抓进表格；每列表头上方设条件（XX%off列填折扣%，其余列填筛选值）· 支持导出 Excel</div>
</div>
""", unsafe_allow_html=True)

# ===== 整文件解析 =====
def _header_row(ws, keys):
    for r in range(1, 9):
        vals = [str(c.value or '') for c in ws[r]]
        joined = ' '.join(vals)
        if all(k in joined for k in keys):
            return r
    return None


def _sheet_role(sheet_name, header_joined):
    n = str(sheet_name).lower()
    if '成本' in n:
        return 'cost'
    if '负责人' in n:
        return 'owner'
    if '报告' in n:
        return 'br'
    if '记录' in n:
        return 'record'
    if any(k in n for k in ['评论', '评分', 'review']):
        return 'rate'
    if 'asin' in header_joined.lower() and 'sku' in header_joined.lower():
        return 'main'
    return None


def _parse_file(uploaded):
    wb = openpyxl.load_workbook(uploaded, data_only=True)
    items = []
    for sn in wb.sheetnames:
        ws = wb[sn]
        hr = None
        if any(k in str(sn) for k in ['成本', '负责人', '报告', '记录']):
            hr = _header_row(ws, ['ASIN']) if '负责人' not in str(sn) else _header_row(ws, ['ASIN', 'SKU'])
            if hr is None:
                hr = _header_row(ws, ['SKU'])
        else:
            hr = _header_row(ws, ['ASIN', 'SKU'])
        if hr is None:
            continue
        headers = [str(c.value or '') for c in ws[hr]]
        role = _sheet_role(sn, ' '.join(headers))
        if role is None or role == 'record':
            continue
        sku_col = next((i for i, h in enumerate(headers) if h.strip().upper() == 'SKU'), None)
        if role == 'br':
            asin_col = next((i for i, h in enumerate(headers) if '子' in h and 'asin' in h.lower()), None)
            if asin_col is None:
                asin_col = next((i for i, h in enumerate(headers) if 'asin' in h.lower()), None)
        else:
            asin_col = next((i for i, h in enumerate(headers) if h.strip().upper() == 'ASIN'), None)
        for r in range(hr + 1, ws.max_row + 1):
            vals = [ws.cell(row=r, column=i + 1).value for i in range(len(headers))]
            if all(v is None for v in vals):
                continue
            raw = {}
            for i, h in enumerate(headers):
                if not h or i >= len(vals):
                    continue
                v = vals[i]
                if v is None:
                    continue
                if isinstance(v, (int, float)):
                    v = float(v)
                    if v == int(v):
                        v = int(v)
                else:
                    v = str(v).strip()
                raw[h.strip()] = v
            sku = str(raw.get(headers[sku_col], '') or '').strip() if sku_col is not None else ''
            asin = str(raw.get(headers[asin_col], '') or '').strip() if asin_col is not None else ''
            if not sku and not asin:
                continue
            items.append({'sheet': role, 'sku': sku, 'asin': asin, 'raw': raw})
    wb.close()
    return items


# ===== 上传入口 =====
_ROLE_CN = {'main': '基础信息', 'rate': '评论评分', 'cost': '成本利润', 'owner': 'ASIN负责人',
            'br': '销售业务报告', 'record': '记录'}
st.markdown("**① 上传 DOTD 活动筛选表**（《DOTD活动筛选表-XX.xlsx》整文件，自动识别 Sheet："
            "基础信息(产品名/ASIN/SKU/List Price/Was Price/VRP/30·60天低价)、评论评分、成本利润表、ASIN负责人、销售业务报告，覆盖更新当前站点）")
with st.container(border=True):
    up = st.file_uploader("上传 DOTD 活动筛选表 Excel", type=['xlsx'], key='dotd_up')
    if up is not None:
        try:
            items = _parse_file(up)
            if not items:
                st.error("未识别到有效数据（需含 ASIN/SKU 的 Sheet）")
            else:
                roles = {}
                for it in items:
                    roles[it['sheet']] = roles.get(it['sheet'], 0) + 1
                save_dotd(items, SITE)
                role_txt = '、'.join([f'{_ROLE_CN.get(k, k)}:{v}行' for k, v in roles.items()])
                st.success(f"✅ 已保存 {len(items)} 条到 {SITE} 站点：{role_txt}（覆盖旧数据）")
        except Exception as e:
            st.error(f"解析失败：{e}")

if has_dotd(SITE):
    st.caption(f"📌 当前 {SITE} 已上传 DOTD 数据源（更新时间 {latest_upload_time(SITE)}），重新上传可覆盖更新。")

# ===== 加载数据 =====
dotd_rows = get_dotd(site=SITE)
main_rows = [d for d in dotd_rows if d.get('sheet') == 'main']
rate_rows = [d for d in dotd_rows if d.get('sheet') == 'rate']
cost_rows = [d for d in dotd_rows if d.get('sheet') == 'cost']
owner_rows = [d for d in dotd_rows if d.get('sheet') == 'owner']
br_rows = [d for d in dotd_rows if d.get('sheet') == 'br']

main_by_sku = {}
main_by_asin = {}
for d in main_rows:
    raw = load_raw(d.get('raw_data'))
    if d.get('sku'):
        main_by_sku[d['sku']] = raw
    if d.get('asin'):
        main_by_asin[d['asin']] = raw

# 评论数据（评分）单独 sheet：优先用于评分，不参与产品并集
rate_by_sku = {}
rate_by_asin = {}
for d in rate_rows:
    raw = load_raw(d.get('raw_data'))
    if d.get('sku'):
        rate_by_sku[d['sku']] = raw
    if d.get('asin'):
        rate_by_asin[d['asin']] = raw

cost_by_sku = {}
cost_by_asin = {}
for d in cost_rows:
    raw = load_raw(d.get('raw_data'))
    if d.get('sku'):
        cost_by_sku[d['sku']] = raw
    if d.get('asin'):
        cost_by_asin[d['asin']] = raw

owner_by_sku = {}
owner_by_asin = {}
for d in owner_rows:
    raw = load_raw(d.get('raw_data'))
    if d.get('sku'):
        owner_by_sku[d['sku']] = raw
    if d.get('asin'):
        owner_by_asin[d['asin']] = raw


def _num(raw, *keys):
    v = pick(raw, *keys)
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _g(raw, *keys, default=0.0):
    v = pick(raw, *keys)
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


br_by_asin = {}
for d in br_rows:
    raw = load_raw(d.get('raw_data'))
    a = d.get('asin', '')
    if not a:
        continue
    rec = br_by_asin.setdefault(a, {'sold': 0.0, 'orders': 0.0, 'sessions': 0.0})
    rec['sold'] += _num(raw, '已订购商品销售额')
    rec['orders'] += _num(raw, '已订购商品数量')
    rec['sessions'] += _num(raw, '会话数 - 总计')

# ===== 联动库存预警板块数据源（每周更新；可售库存/日均销量/物流批次优先取这里，回退 DOTD 表） =====
_low_inv = get_low_inventory(site=SITE)
_low_cost = get_low_costs(site=SITE)
_low_sup = get_low_supplement(site=SITE)
_low_log = get_low_logistics(site=SITE)
HAS_LOW = bool(_low_inv)  # 库存预警数据源是否已上传

low_inv_by_sku = {d['sku']: d for d in _low_inv if d.get('sku')}
low_inv_by_asin = {d['asin']: d for d in _low_inv if d.get('asin')}
low_cost_by_sku = {d['sku']: d for d in _low_cost if d.get('sku')}
low_cost_by_asin = {d['asin']: d for d in _low_cost if d.get('asin')}
low_sup_by_sku = {d['sku']: d for d in _low_sup if d.get('sku')}
low_sup_by_asin = {d['asin']: d for d in _low_sup if d.get('asin')}


def low_stock_of(sku, asin):
    """库存预警口径可售库存：FBA库存表 sellable_stock；无该SKU记录返回 None（回退）"""
    inv = low_inv_by_sku.get(sku) or low_inv_by_asin.get(asin)
    if not inv:
        return None
    return float(inv.get('sellable_stock') or 0)


def low_daily_of(sku, asin):
    """库存预警口径日均销量 = max(成本表7天销量÷7, 补充表30天销量÷30)"""
    best = 0.0
    c = low_cost_by_sku.get(sku) or low_cost_by_asin.get(asin) or {}
    if c.get('units_sold') and float(c['units_sold']) > 0:
        best = max(best, float(c['units_sold']) / 7.0)
    s = low_sup_by_sku.get(sku) or low_sup_by_asin.get(asin) or {}
    raw = load_raw(s.get('raw_data')) if s else {}
    sold30 = _g(raw, 'units-shipped-t30', 'units-shipped-last-30-days',
                'sales-shipped-last-30-days', default=0.0)
    if sold30 > 0:
        best = max(best, sold30 / 30.0)
    return best

if not main_rows and not cost_rows and not owner_rows and not br_rows:
    st.warning("⚠️ 尚未上传 DOTD 活动筛选表，请先上传")
    st.stop()


def _pkey(sku, asin):
    if asin:
        return 'A:' + asin
    if sku:
        return 'S:' + sku
    return None


prod_keys = {}
for d in main_rows:
    k = _pkey(d.get('sku', ''), d.get('asin', ''))
    if k:
        prod_keys.setdefault(k, {'sku': d.get('sku', ''), 'asin': d.get('asin', '')})
for d in cost_rows:
    k = _pkey(d.get('sku', ''), d.get('asin', ''))
    if k and k not in prod_keys:
        prod_keys[k] = {'sku': d.get('sku', ''), 'asin': d.get('asin', '')}
for d in owner_rows:
    k = _pkey(d.get('sku', ''), d.get('asin', ''))
    if k and k not in prod_keys:
        prod_keys[k] = {'sku': d.get('sku', ''), 'asin': d.get('asin', '')}
for d in br_rows:
    a = d.get('asin', '')
    if a and 'A:' + a not in prod_keys:
        prod_keys['A:' + a] = {'sku': '', 'asin': a}


def calc_margin(price, cost_raw):
    """毛利率 = (价格 − 采购 − 国际头程 − FBA配送费 − 佣金) ÷ 价格；佣金 = 到手价×品类佣金率"""
    if not cost_raw or price is None or price <= 0:
        return None
    purchase = _g(cost_raw, '采购成本')
    freight = _g(cost_raw, '国际头程')
    fba = _g(cost_raw, 'FBA配送费')
    comm_rate = _g(cost_raw, '佣金率', default=0.0)
    comm = price * comm_rate
    return (price - purchase - freight - fba - comm) / price


def _off_pct(base, deal):
    if not base or not deal or base <= 0 or deal <= 0:
        return None
    return (base - deal) / base * 100


# ===== 表格列定义 =====
BASE_COLS = ['产品名', 'ASIN', 'SKU', '评分', 'List price', 'Was price', 'VRP',
             '30天低价', '5%off T30', '60天低价', 'T30 OPS']
CALC_COLS = ['XX%off List price', 'XX%off Was price', 'XX%off VRP',
             '最终deal price', 'deal毛利率', 'deal折扣%', '判断结果']
ALL_COLS = BASE_COLS + CALC_COLS

# ===== 提报要求相关条件列（筛选栏：评分/三折扣/毛利率/折扣%，+deal天数/翻倍数） =====
COND_PCT = ['XX%off List price', 'XX%off Was price', 'XX%off VRP']
COND_NUM = ['评分', 'deal毛利率', 'deal折扣%']
COND_TEXT = []
NUM_COLS = COND_NUM
TEXT_COLS = COND_TEXT
PCT_COLS = COND_PCT
# 筛选栏顺序：评分 → 三折扣 → deal毛利率 → deal折扣% → deal天数/翻倍数 → deal开始日/期间到货
COND_COLS = ['评分'] + COND_PCT + ['deal毛利率', 'deal折扣%', 'deal天数', 'deal翻倍数',
                                   'deal开始日', 'deal期间到货']

# ===== 每列条件框（只保留提报要求相关列） =====
st.markdown("**② 提报条件**（XX%off 三列填折扣%驱动计算，**留空=该国无此折扣要求**；评分/毛利率/折扣% 填最小值；deal天数/翻倍数填参数。留空=不处理）")
fvals = {}       # 筛选条件
calc_pcts = {}   # 三列折扣% + deal天数 + deal翻倍数
with st.container(border=True):
    for i in range(3):
        cols = st.columns(4)
        for j in range(4):
            idx = i * 4 + j
            if idx >= len(COND_COLS):
                break
            col_name = COND_COLS[idx]
            with cols[j]:
                st.markdown(f'<div class="col-cond">{col_name}</div>', unsafe_allow_html=True)
                if col_name == 'deal天数':
                    calc_pcts[col_name] = st.number_input(
                        '天数', value=7, min_value=1, max_value=30, step=1,
                        key=f'c_{col_name}', label_visibility='collapsed')
                elif col_name == 'deal翻倍数':
                    calc_pcts[col_name] = st.number_input(
                        '翻倍', value=3.0, min_value=1.0, max_value=20.0, step=0.5, format='%.1f',
                        key=f'c_{col_name}', label_visibility='collapsed')
                elif col_name == 'deal开始日':
                    calc_pcts[col_name] = st.date_input(
                        '开始日期', value=datetime.now().date(),
                        min_value=datetime.now().date(),
                        key=f'c_{col_name}', label_visibility='collapsed')
                elif col_name == 'deal期间到货':
                    calc_pcts[col_name] = st.number_input(
                        '兜底到货', value=0, min_value=0, step=10,
                        key=f'c_{col_name}', label_visibility='collapsed')
                elif col_name in PCT_COLS:
                    calc_pcts[col_name] = st.number_input(
                        '折扣%', value=None, min_value=0.0, max_value=90.0, step=5.0,
                        placeholder='不限', format='%.0f', key=f'c_{col_name}', label_visibility='collapsed')
                elif col_name in TEXT_COLS:
                    fvals[col_name] = st.text_input('包含', key=f'c_{col_name}',
                                                    placeholder='包含', label_visibility='collapsed')
                else:
                    fvals[col_name] = st.number_input(
                        '≥', value=None, placeholder='≥', key=f'c_{col_name}',
                        step=1.0, format='%.2f', label_visibility='collapsed')

# ===== 构建数据表 =====
deal_days = int(calc_pcts.get('deal天数') or 7)
_sel_start = calc_pcts.get('deal开始日')
try:
    deal_start = max(0, (_sel_start - datetime.now().date()).days) if _sel_start else 0
except Exception:
    deal_start = 0
inbound_qty = int(calc_pcts.get('deal期间到货') or 0)  # 兜底到货：无物流批次时的全局默认值

# deal 期间到货（按SKU）：库存预警物流表中落在 [开始日, 开始日+天数] 窗口内的批次合计；无批次用全局参数
_win_from = datetime.now().date() + timedelta(days=deal_start)
_win_to = _win_from + timedelta(days=deal_days)
_inbound_by_sku = defaultdict(int)
for _lg in _low_log:
    _sku = _lg.get('sku', '')
    _ds = _lg.get('expected_fba_date') or ''
    if not _sku or not _ds or _ds == '-':
        continue
    try:
        if isinstance(_ds, datetime):
            _d = _ds.date()
        else:
            _d = datetime.strptime(str(_ds)[:10], '%Y-%m-%d').date()
    except Exception:
        continue
    if _win_from <= _d <= _win_to:
        try:
            _inbound_by_sku[_sku] += int(_lg.get('quantity') or 0)
        except Exception:
            pass

pct_list = calc_pcts.get('XX%off List price') or 0
pct_was = calc_pcts.get('XX%off Was price') or 0
pct_vrp = calc_pcts.get('XX%off VRP') or 0

rows = []
for k, pinfo in prod_keys.items():
    sku = pinfo['sku']
    asin = pinfo['asin']
    m_raw = main_by_sku.get(sku) or main_by_asin.get(asin) or {}
    o_raw = owner_by_sku.get(sku) or owner_by_asin.get(asin) or {}
    cost_raw = cost_by_sku.get(sku) or cost_by_asin.get(asin)
    b_raw = br_by_asin.get(asin) or {}

    product_name = str(pick(m_raw, '产品名称', '产品名') or o_raw.get('品名') or '')[:24]
    group_name = str(o_raw.get('小组') or '')
    owner_name = str(pick(m_raw, '负责人') or o_raw.get('SKU负责人') or '')
    rating = (_g(rate_by_sku.get(sku) or rate_by_asin.get(asin) or {}, '评分', default=0.0)
              or _g(m_raw, '评分', default=0.0))
    list_price = _g(m_raw, 'List Price', 'list-price', '划线价', default=0.0)
    was_price = _g(m_raw, 'Was Price', 'was-price', default=0.0)
    vrp = _g(m_raw, 'VRP', 'vrp', default=0.0)
    if vrp <= 0:
        vrp = list_price if list_price > 0 else was_price
    t30_low = _g(m_raw, '过去30天最低价', '30天低价', default=0.0)
    t60_low = _g(m_raw, '过去60天最低价', '60天低价', default=0.0)
    ops30 = b_raw.get('sold', 0.0)
    # 日均销量：优先联动库存预警口径（7天/30天取大），回退业务报告30天订单/30，再回退补充数据月销量/30
    daily_avg = low_daily_of(sku, asin)
    if daily_avg <= 0:
        daily_avg = b_raw.get('orders', 0) / 30.0
    if daily_avg <= 0:
        daily_avg = _g(m_raw, '月销量', default=0.0) / 30.0
    # 可售库存：优先联动库存预警FBA库存表（含0值），无该SKU记录才回退补充数据 sheet
    low_stock = low_stock_of(sku, asin)
    if low_stock is None:
        stock_qty = _g(m_raw, '可售库存', '库存数量', 'available', default=0.0)
    else:
        stock_qty = low_stock
    stock_qty = int(stock_qty) if stock_qty > 0 else None
    # deal 期间到货：库存预警物流表窗口内批次合计，无批次用全局参数
    deal_inbound = _inbound_by_sku.get(sku, inbound_qty)

    # 三个候选deal价 = 各基准价 × (1 - 对应列折扣%)；折扣未填(留空)则不生成该候选价
    cand_list = list_price * (1 - pct_list / 100.0) if (list_price > 0 and pct_list > 0) else None
    cand_was = was_price * (1 - pct_was / 100.0) if (was_price > 0 and pct_was > 0) else None
    cand_vrp = vrp * (1 - pct_vrp / 100.0) if (vrp > 0 and pct_vrp > 0) else None
    t30_95 = round(t30_low * 0.95, 2) if t30_low else None  # 5%off T30 = 30天低价×95%
    # 最终deal价 = min(List原价, Was原价, VRP原价, 三档XX%off折扣价, 5%offT30, 30天低价, 60天低价)
    candidates = [x for x in [list_price, was_price, vrp, cand_list, cand_was, cand_vrp,
                              t30_95, t30_low, t60_low] if x and x > 0]
    deal_price = min(candidates) if candidates else None

    deal_margin = calc_margin(deal_price, cost_raw)
    off_list = _off_pct(list_price, deal_price)
    off_was = _off_pct(was_price, deal_price)
    off_vrp = _off_pct(vrp, deal_price)
    deal_off = off_list if off_list is not None else off_vrp

    # 判断结果：由提报条件区驱动（记录未通过的具体项）
    fail_msgs = []
    if fvals.get('评分') is not None and rating < fvals['评分']:
        fail_msgs.append(f'评分{rating:.1f}<{fvals["评分"]:.1f}')
    if fvals.get('T30 OPS') is not None and ops30 < fvals['T30 OPS']:
        fail_msgs.append(f'OPS{ops30:,.0f}<{fvals["T30 OPS"]:,.0f}')
    if fvals.get('最终deal price') is not None and (deal_price is None or deal_price < fvals['最终deal price']):
        fail_msgs.append(f'deal价{deal_price:.2f}<{fvals["最终deal price"]:.2f}' if deal_price else '无deal价')
    if fvals.get('deal毛利率') is not None:
        if deal_margin is None:
            fail_msgs.append('无毛利率(缺成本)')
        elif deal_margin * 100 < fvals['deal毛利率']:
            fail_msgs.append(f'毛利率{deal_margin*100:.1f}%<{fvals["deal毛利率"]:.1f}%')
    if fvals.get('deal折扣%') is not None and (deal_off is None or deal_off < fvals['deal折扣%']):
        fail_msgs.append(f'折扣{deal_off:.1f}%<{fvals["deal折扣%"]:.1f}%' if deal_off is not None else '无折扣数据')
    # 三档实际折扣必须达到所填 XX%（候选价折扣要求）
    if pct_list > 0 and off_list is not None and off_list < pct_list:
        fail_msgs.append(f'List折扣{off_list:.1f}%<{pct_list:.1f}%')
    if pct_was > 0 and off_was is not None and off_was < pct_was:
        fail_msgs.append(f'Was折扣{off_was:.1f}%<{pct_was:.1f}%')
    if pct_vrp > 0 and off_vrp is not None and off_vrp < pct_vrp:
        fail_msgs.append(f'VRP折扣{off_vrp:.1f}%<{pct_vrp:.1f}%')
    if fail_msgs:
        judge = '❌ ' + '；'.join(fail_msgs[:3]) + ('…' if len(fail_msgs) > 3 else '')
    elif any(fvals.get(k) is not None for k in COND_NUM) or pct_list > 0 or pct_was > 0 or pct_vrp > 0:
        judge = '✅ 通过'
    else:
        judge = '—'

    rows.append({
        '产品名': product_name, '小组': group_name, '负责人': owner_name, 'ASIN': asin, 'SKU': sku,
        '评分': rating if rating else None,
        'List price': list_price if list_price else None,
        'Was price': was_price if was_price else None,
        'VRP': vrp if vrp else None,
        '30天低价': t30_low if t30_low else None,
        '5%off T30': t30_95,
        '60天低价': t60_low if t60_low else None,
        'T30 OPS': ops30 if ops30 else None,
        '可售库存': stock_qty,
        '日均销量': round(daily_avg, 1) if daily_avg > 0 else None,
        'deal期间到货': deal_inbound,
        'XX%off List price': cand_list,
        'XX%off Was price': cand_was,
        'XX%off VRP': cand_vrp,
        '最终deal price': deal_price,
        'deal毛利率': deal_margin * 100 if deal_margin is not None else None,
        'deal折扣%': deal_off,
        '判断结果': judge,
    })

df = pd.DataFrame(rows)

# ===== 第二层库存测算列（联动库存预警口径：消耗衔接模拟） =====
mult = float(calc_pcts.get('deal翻倍数') or 1)  # deal 单日翻倍数


def _z(v):
    """None / NaN → 0（pandas 会把含 None 的数值列转成 float，None 变 NaN，or 0 兜不住）"""
    if v is None:
        return 0
    try:
        if pd.isna(v):
            return 0
    except (TypeError, ValueError):
        pass
    return v


df['deal日均(翻倍)'] = df.apply(lambda r: _z(r['日均销量']) * mult, axis=1)
df['deal所需库存量'] = df.apply(lambda r: _z(r['日均销量']) * mult * deal_days, axis=1)
df['最终deal库存量'] = df['deal所需库存量']  # 人工可校正
df['deal额外需求'] = df.apply(lambda r: max(0, _z(r['最终deal库存量']) - _z(r['日均销量']) * deal_days), axis=1)


def _sim_deal_stock(sellable, daily, start, deal_total, inbound):
    """库存预警口径的消耗衔接模拟：
    当前库存 + deal期间到货 → 扣除 deal开始前的正常消耗 → 扣除 deal期间总需求（校正后）→ 是否断货"""
    if pd.isna(sellable):
        return '待补充'
    if _z(daily) <= 0 and _z(deal_total) <= 0:
        return '✅ 充足'
    stock = _z(sellable) + _z(inbound)
    stock -= _z(daily) * start
    if stock <= 0:
        return '❌ 不足'
    stock -= _z(deal_total)
    if stock <= 0:
        return '❌ 不足'
    return '✅ 充足'


df['库存充足'] = df.apply(lambda r: _sim_deal_stock(r['可售库存'], _z(r['日均销量']),
                                                    deal_start, _z(r['最终deal库存量']),
                                                    _z(r['deal期间到货'])), axis=1)
df['库存缺口'] = df.apply(
    lambda r: max(0, int(_z(r['日均销量']) * deal_start + _z(r['最终deal库存量'])
                         - _z(r['可售库存']) - _z(r['deal期间到货'])))
    if pd.notna(r['可售库存']) else None, axis=1)

if len(df) == 0:
    st.warning("当前数据源无产品数据")
    st.stop()

# ===== 小组/负责人 单独筛选（不进表格列，减少横向滚动） =====
g_sel1, g_sel2 = st.columns(2)
with g_sel1:
    _groups = ['全部'] + [g for g in sorted(df['小组'].dropna().unique()) if str(g).strip()]
    sel_group = st.selectbox('小组', _groups, key='dotd_group')
with g_sel2:
    _owners = ['全部'] + [o for o in sorted(df['负责人'].dropna().unique()) if str(o).strip()]
    sel_owner = st.selectbox('负责人', _owners, key='dotd_owner')

# ===== 第一层：利润测算（数值条件不删行，✅通过排前、❌未通过排后；文本筛选保留） =====
df_f1 = df.copy()
if sel_group != '全部':
    df_f1 = df_f1[df_f1['小组'] == sel_group]
if sel_owner != '全部':
    df_f1 = df_f1[df_f1['负责人'] == sel_owner]
for c in TEXT_COLS:
    kw = str(fvals.get(c) or '').strip()
    if kw:
        df_f1 = df_f1[df_f1[c].astype(str).str.contains(kw, na=False)]
# 排序：✅通过/—(无判定)在前，❌未通过在后
df_f1['_pass'] = df_f1['判断结果'].map(lambda j: 0 if j in ('✅ 通过', '—') else 1)
df_f1 = df_f1.sort_values('_pass').drop(columns='_pass')


def _fmt_disp(d):
    d = d.copy()
    for c in ['List price', 'Was price', 'VRP', '30天低价', '5%off T30', '60天低价',
              'XX%off List price', 'XX%off Was price', 'XX%off VRP', '最终deal price']:
        d[c] = d[c].apply(lambda x: f'${x:.2f}' if pd.notna(x) else '-')
    for c in ['deal毛利率', 'deal折扣%']:
        d[c] = d[c].apply(lambda x: f'{x:.1f}%' if pd.notna(x) else '-')
    d['评分'] = d['评分'].apply(lambda x: f'{x:.1f}' if pd.notna(x) else '-')
    d['T30 OPS'] = d['T30 OPS'].apply(lambda x: f'{x:,.0f}' if pd.notna(x) else '-')
    d['小组'] = d['小组'].fillna('-')
    d['负责人'] = d['负责人'].fillna('-')
    return d


tab1, tab2, tab3 = st.tabs(['🔍 第一层：利润测算', '📦 第二层：库存测算', '🚀 第三层：最终提报'])

# ---------- 第一层：利润测算 + 运营判断 ----------
with tab1:
    n_pass = int((df_f1['判断结果'] == '✅ 通过').sum())
    n_fail = int(df_f1['判断结果'].str.startswith('❌').sum())
    n_na = len(df_f1) - n_pass - n_fail

    st.markdown(f"**✅ 第一层：利润测算（{SITE} · 共{len(df_f1)}个 · 通过在上，未通过在下）**")
    if len(df_f1) > 0:
        st.caption("【运营判断】默认不勾选，请逐个查看后勾选；勾选的产品才流入第二层。")
        disp1 = _fmt_disp(df_f1)
        disp1['运营判断'] = False
        edit_cols1 = [c for c in ALL_COLS if c != '运营判断']
        edited1 = st.data_editor(
            disp1[ALL_COLS + ['运营判断']], use_container_width=True, hide_index=True,
            disabled=edit_cols1, key='dotd_ed1',
            column_config={'运营判断': st.column_config.CheckboxColumn('运营判断'),
                           '产品名': st.column_config.TextColumn('产品名', pinned=True)})
        l1_skus = set(edited1[edited1['运营判断']]['SKU'].tolist())
        checked_ops = float(df[df['SKU'].isin(l1_skus)]['T30 OPS'].sum()) if l1_skus else 0.0
        st.caption(f"运营判断通过：{len(l1_skus)} 个 · 勾选产品T30销售额合计 ${checked_ops:,.0f} → 流入第二层")
        # 导出用原始数值（页面显示是格式化文本，Excel 里可继续计算），运营判断保留勾选状态
        exp1 = df_f1[ALL_COLS].copy()
        exp1['运营判断'] = edited1['运营判断'].values if len(edited1) else False
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            exp1.to_excel(writer, index=False, sheet_name='第一层利润测算')
        st.download_button("⬇️ 导出第一层 Excel", data=buf.getvalue(),
                           file_name=f'DOTD第一层_{SITE}.xlsx',
                           mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    else:
        st.info("当前筛选条件下无产品，放宽条件试试")
        l1_skus = set()
        checked_ops = 0.0

    # 汇总指标：运营勾选T30销售额合计 → 产品总数 → 通过/未通过/无判定
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.metric("💰 勾选T30销售额", f"${checked_ops:,.0f}")
    with c2:
        st.metric("📦 产品总数", len(df_f1))
    with c3:
        st.metric("✅ 通过", n_pass)
    with c4:
        st.metric("❌ 未通过", n_fail)
    with c5:
        st.metric("— 无判定", n_na)

# ---------- 第二层：库存测算（第一层勾选的） + 运营判断 ----------
with tab2:
    df_l1 = df[df['SKU'].isin(l1_skus)].copy()
    src_txt = ('（可售库存/日均销量/到货批次已联动库存预警板块数据源，每周更新；个别无记录的SKU才回退DOTD表）'
               if HAS_LOW else '（当前站点尚未上传库存预警数据源，可售库存/日均销量仅来自DOTD表）')
    st.caption(f"第一层运营判断通过 {len(df_l1)} 个，进入库存量测算。"
               f"deal所需库存量 = 日均销量 × 单日翻倍数({mult:.1f}) × {deal_days}天；"
               f"『最终deal库存量』默认=所需量，可人工校正；库存充足按库存预警的消耗衔接测算："
               f"可售+期间到货 − 开始前消耗({_win_from:%m-%d}前) − deal期间总需求，全程不为负=充足。"
               f"{src_txt}。尚未有库存记录时显示『待补充』。")
    with st.expander("📖 库存测算计算逻辑", expanded=False):
        st.markdown(f"""
- **可售库存/日均销量**：优先联动「库存预警」数据源（FBA库存表可售库存；日均=max(7天销量÷7, 30天销量÷30)），无该SKU记录才回退 DOTD 上传表
- **deal开始日**：选日期后自动换算成"距今天数"（{deal_start}天）参与计算；deal期间 = {_win_from:%m-%d} ~ {_win_to:%m-%d}
- **deal期间到货**：按 SKU 取库存预警物流表在 {_win_from:%m-%d}~{_win_to:%m-%d} 窗口内的批次合计（已联动）；**只有物流表里没排到该窗口批次**的 SKU，才用上面的「兜底到货」参数（{inbound_qty}件）代替
- **deal所需库存量** = 日均销量 × 单日翻倍数({mult:.1f}) × deal天数({deal_days}) → deal 期间总需求
- **最终deal库存量** = 默认等于所需量，运营可人工校正（可直接编辑该列）
- **deal额外需求** = 最终deal库存量 − deal天数 × 原始日均（deal 期间比正常多卖的量）
- **库存充足**（联动库存预警的消耗衔接）：
  `可售库存 + deal期间到货 − 日均×开始前天数({deal_start}) − 最终deal库存量 ≥ 0`
  → 全程不为负 = ✅ 充足 / ❌ 不足（若 deal 开始前就会断货，同样判不足）
- **库存缺口** = 日均×开始前天数 + 最终deal库存量 − 可售库存 − 期间到货（大于 0 = 还差多少件）
""")
    c_so, c_ok, c_miss = st.columns(3)
    with c_so:
        min_stock = st.number_input('可售库存 ≥', value=None, placeholder='不限', key='stock_min',
                                    min_value=0.0, step=10.0, format='%.0f')
    with c_ok:
        only_ok = st.checkbox('只显示库存充足', value=False, key='stock_only_ok')
    with c_miss:
        only_data = st.checkbox('隐藏待补充库存', value=False, key='stock_only_data')

    df_f2 = df_l1.copy()
    if min_stock is not None:
        df_f2 = df_f2[df_f2['可售库存'].notna() & (df_f2['可售库存'] >= min_stock)]
    if only_ok:
        df_f2 = df_f2[df_f2['库存充足'] == '✅ 充足']
    if only_data:
        df_f2 = df_f2[df_f2['库存充足'] != '待补充']

    s1, s2, s3, s4 = st.columns(4)
    with s1:
        st.metric("📥 第一层通过", len(df_l1))
    with s2:
        st.metric("📦 有库存数据", int(df_l1['可售库存'].notna().sum()))
    with s3:
        st.metric("✅ 库存充足", int((df_l1['库存充足'] == '✅ 充足').sum()))
    with s4:
        st.metric("❌ 库存不足", int((df_l1['库存充足'] == '❌ 不足').sum()))

    st.markdown(f"**📦 第二层：库存量测算（{len(df_f2)}个产品）**")
    if len(df_f2) > 0:
        st.caption("【运营判断】默认不勾选，请逐个查看后勾选。『最终deal库存量』可编辑做人工校正，库存充足/缺口自动重算。")
        edit_df = df_f2[['SKU', 'ASIN', '产品名', '最终deal price', 'deal毛利率',
                         '可售库存', '日均销量', 'deal期间到货', 'deal所需库存量', '最终deal库存量',
                         'deal额外需求', '库存充足', '库存缺口']].copy()
        edit_df['运营判断'] = False
        edit_df['最终deal price'] = edit_df['最终deal price'].apply(lambda x: round(x, 2) if pd.notna(x) else None)
        edit_df['deal毛利率'] = edit_df['deal毛利率'].apply(lambda x: round(x, 1) if pd.notna(x) else None)
        disabled2 = [c for c in edit_df.columns if c not in ('最终deal库存量', '运营判断')]
        edited2 = st.data_editor(
            edit_df, use_container_width=True, hide_index=True,
            disabled=disabled2, key='dotd_ed2',
            column_config={
                '运营判断': st.column_config.CheckboxColumn('运营判断'),
                '产品名': st.column_config.TextColumn('产品名', pinned=True),
                '最终deal库存量': st.column_config.NumberColumn('最终deal库存量(校正)', format='%d', step=10),
                '可售库存': st.column_config.NumberColumn('可售库存', format='%d'),
                '日均销量': st.column_config.NumberColumn('日均销量', format='%.1f'),
                'deal期间到货': st.column_config.NumberColumn('deal期间到货', format='%d'),
                'deal所需库存量': st.column_config.NumberColumn('deal所需库存量', format='%d'),
                'deal额外需求': st.column_config.NumberColumn('deal额外需求', format='%d'),
                '库存缺口': st.column_config.NumberColumn('库存缺口', format='%d'),
            })
        # 按校正后的最终deal库存量重算 库存充足/缺口（联动库存预警消耗衔接口径）
        edited2['库存充足'] = edited2.apply(
            lambda r: _sim_deal_stock(r['可售库存'], _z(r['日均销量']),
                                      deal_start, _z(r['最终deal库存量']), _z(r['deal期间到货'])), axis=1)
        edited2['库存缺口'] = edited2.apply(
            lambda r: max(0, int(_z(r['日均销量']) * deal_start + _z(r['最终deal库存量'])
                                 - _z(r['可售库存']) - _z(r['deal期间到货'])))
            if pd.notna(r['可售库存']) else None, axis=1)
        l2_skus = set(edited2[edited2['运营判断']]['SKU'].tolist())
        n_ok = int((edited2['库存充足'] == '✅ 充足').sum())
        st.caption(f"校正后库存充足 {n_ok} 个 · 运营判断通过 {len(l2_skus)} 个 → 流入最终提报层")
        buf2 = io.BytesIO()
        with pd.ExcelWriter(buf2, engine='openpyxl') as writer:
            edited2.to_excel(writer, index=False, sheet_name='第二层库存测算')
        st.download_button("⬇️ 导出第二层 Excel", data=buf2.getvalue(),
                           file_name=f'DOTD第二层_{SITE}.xlsx',
                           mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    else:
        st.info("当前库存条件下无产品")
        l2_skus = set()

# ---------- 第三层：最终提报层 ----------
with tab3:
    final_skus = l1_skus & l2_skus
    df_final = df[df['SKU'].isin(final_skus)].copy()
    st.caption(f"第一层运营判断通过 {len(l1_skus)} 个 → 第二层运营判断通过 {len(l2_skus)} 个 → 最终提报 {len(df_final)} 个")
    st.markdown(f"**🚀 最终提报清单（{SITE} · {len(df_final)}个产品）**")
    if len(df_final) > 0:
        disp3 = _fmt_disp(df_final)
        st.dataframe(disp3[ALL_COLS], use_container_width=True, hide_index=True,
                     column_config={'产品名': st.column_config.TextColumn('产品名', pinned=True)})
        # 导出用原始数值（页面显示是格式化文本，Excel 里可继续计算）
        buf3 = io.BytesIO()
        with pd.ExcelWriter(buf3, engine='openpyxl') as writer:
            df_final[ALL_COLS].to_excel(writer, index=False, sheet_name='最终提报')
        st.download_button("⬇️ 导出最终提报 Excel", data=buf3.getvalue(),
                           file_name=f'DOTD最终提报_{SITE}.xlsx',
                           mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    else:
        st.info("暂无最终提报产品")

def _pct_txt(name, pct):
    return f'{name}×({100 - pct:.0f}%)' if pct > 0 else f'{name}(未填)'

st.caption("数据来源=上传的《DOTD活动筛选表-XX.xlsx》（基础信息/成本利润表/ASIN负责人/评论评分/销售业务报告）"
           f"{' + 联动库存预警板块数据源（每周更新）' if HAS_LOW else ''}；"
           f"候选deal价：{_pct_txt('List price', pct_list)}、{_pct_txt('Was price', pct_was)}、{_pct_txt('VRP', pct_vrp)}；"
           "最终deal价 = min(List原价, Was原价, VRP原价, 三档XX%off折扣价, 5%offT30, 30/60天低价)；毛利率=(价格−采购−国际头程−FBA配送费−佣金)÷价格，佣金=到手价×成本表佣金率；"
           "T30 OPS=业务报告过去30天销售额；第二层库存测算：deal所需库存量=日均×单日翻倍数×deal天数，额外需求=最终deal量−天数×日均，"
           f"库存充足=联动库存预警消耗衔接（可售+期间到货−开始前消耗−deal期间总需求，全程不为负；翻倍数{mult:.1f}、{deal_days}天、开始日{_win_from:%m-%d}、兜底到货{inbound_qty}件，均可调）。")
