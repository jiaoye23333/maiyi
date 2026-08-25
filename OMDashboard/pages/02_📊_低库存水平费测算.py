import streamlit as st
import os, sys, math, re
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta, date

import json

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

from utils.db_lowfee import has_lowfee_data, get_inventory, get_costs, get_logistics, get_merged_owners, get_supplement
from utils.site_utils import site_selector
from utils.col_matcher import pick, load_raw

st.set_page_config(page_title="低库存水平费测算", page_icon="📊", layout="wide")

# ===== 站点切换 =====
SITE = site_selector()

if not has_lowfee_data(site=SITE):
    st.warning("⚠️ 尚未上传低库存水平费数据，请先前往 📤 数据上传 页面上传")
    st.stop()

# ===== CSS =====
st.markdown("""
<style>
    .kpi-card { background: #fff; border-radius: 12px; padding: 16px 20px;
                box-shadow: 0 2px 8px rgba(0,0,0,0.06); border-left: 4px solid #4a90d9; }
    .kpi-card.warn { border-left-color: #e74c3c; }
    .kpi-card.ok { border-left-color: #2ecc71; }
    .kpi-card.info { border-left-color: #3498db; }
    .kpi-label { font-size: 13px; color: #888; margin-bottom: 4px; }
    .kpi-value { font-size: 26px; font-weight: 700; color: #1a1a2e; }
    .kpi-delta { font-size: 12px; margin-top: 2px; }
    .badge-critical { background: #e74c3c; color: #fff; padding: 2px 10px;
                      border-radius: 12px; font-size: 11px; font-weight: 600; }
    .badge-warning { background: #f39c12; color: #fff; padding: 2px 10px;
                     border-radius: 12px; font-size: 11px; font-weight: 600; }
    .badge-caution { background: #f1c40f; color: #333; padding: 2px 10px;
                     border-radius: 12px; font-size: 11px; font-weight: 600; }
    .badge-safe { background: #2ecc71; color: #fff; padding: 2px 10px;
                  border-radius: 12px; font-size: 11px; font-weight: 600; }
    .section-title { font-size: 16px; font-weight: 600; color: #1a1a2e;
                     margin: 12px 0 6px 0; padding-bottom: 4px;
                     border-bottom: 1px solid #f0f0f0; }
    /* expander 紧凑 */
    .streamlit-expanderHeader { font-size: 13px !important; font-weight: 500 !important; padding: 2px 8px !important; }
    .streamlit-expanderContent { padding: 4px 8px 8px 8px !important; }
    .streamlit-expanderContent p { margin: 4px 0 !important; }
    /* 表格行交错色 + 表头蓝底白字 */
    div[data-testid="stDataFrame"] table thead tr th {
        background-color: #2c3e50 !important; color: #ffffff !important;
        font-weight: 600 !important; font-size: 12px !important;
        text-align: center !important; white-space: nowrap !important;
        padding: 6px 8px !important;
    }
    div[data-testid="stDataFrame"] table tbody tr:nth-child(even) {
        background-color: #f8f9fa !important;
    }
    div[data-testid="stDataFrame"] table tbody tr:nth-child(odd) {
        background-color: #ffffff !important;
    }
    div[data-testid="stDataFrame"] table tbody tr:hover {
        background-color: #e8f4f8 !important;
    }
    div[data-testid="stDataFrame"] table {
        border-collapse: collapse !important; font-size: 12px !important;
    }
    div[data-testid="stDataFrame"] table tbody td {
        padding: 4px 8px !important; border-bottom: 1px solid #eee !important;
    }
    /* 自定义HTML表格样式（canvas datafram无法CSS穿透的替代方案） */
    table.styled-table {
        border-collapse: collapse; width: 100%; font-size: 12px;
        font-family: -apple-system, 'Segoe UI', 'Helvetica Neue', sans-serif;
        margin: 4px 0;
    }
    table.styled-table thead th {
        background-color: #2c3e50 !important; color: #ffffff !important;
        font-weight: 700; font-size: 12px; text-align: center;
        padding: 8px 12px; white-space: nowrap;
        border: 1px solid #2c3e50;
    }
    /* 每个Tab表头不同颜色 */
    table.styled-table.tab-red thead th { background-color: #8B1A1A !important; border-color: #8B1A1A; }
    table.styled-table.tab-orange thead th { background-color: #CC5500 !important; border-color: #CC5500; }
    table.styled-table.tab-green thead th { background-color: #1B6B1B !important; border-color: #1B6B1B; }
    table.styled-table.tab-blue thead th { background-color: #1B3A6B !important; border-color: #1B3A6B; }
    table.styled-table tbody tr:nth-child(even) { background-color: #eef1f7; }
    table.styled-table tbody tr:nth-child(odd) { background-color: #ffffff; }
    table.styled-table tbody tr:hover { background-color: #e8f4f8; }
    table.styled-table tbody td {
        padding: 5px 10px; border-bottom: 1px solid #e8e8e8;
        vertical-align: middle;
    }
    .styled-table-wrap { overflow-x: auto; margin: 4px 0 8px 0; }
</style>
""", unsafe_allow_html=True)

# ===== 样式化表格渲染（替代st.dataframe，确保CSS生效）=====
def _st_df(df, hide_index=True, color_col=None, color_fn=None, tab_id=''):
    """将DataFrame渲染为带样式HTML表格
    color_col: 需要应用颜色的列名(单个str)或列表
    color_fn: 接收值返回CSS style字符串的函数
    tab_id: 表头颜色标识 (red/orange/green/blue)
    """
    if df is None or (hasattr(df, 'empty') and df.empty):
        st.caption("无数据")
        return
    data = df.copy()
    if hide_index:
        data = data.reset_index(drop=True)
    color_cols = [color_col] if isinstance(color_col, str) else (color_col or [])
    cols = list(data.columns)
    cls = 'styled-table'
    if tab_id:
        cls += f' tab-{tab_id}'
    html = [f'<div class="styled-table-wrap"><table class="{cls}"><thead><tr>']
    for col in cols:
        html.append(f'<th>{col}</th>')
    html.append('</tr></thead><tbody>')
    has_clearance = '清仓' in cols
    for _, row in data.iterrows():
        is_clear = has_clearance and str(row['清仓']).strip() == '是'
        tr_style = ''
        if is_clear:
            tr_style = ' style="background-color: #fff1e0;"'
        html.append(f'<tr{tr_style}>')
        for ci, col in enumerate(cols):
            val = row[col]
            styles = []
            if is_clear:
                if col == '清仓':
                    val = '🚨 清仓'
                    styles.append('color:#e8590c; font-weight:800;')
                elif col == 'SKU':
                    val = f'🚨 {val}'
                    styles.append('color:#e8590c; font-weight:800;')
                if ci == 0:
                    styles.append('border-left:4px solid #e8590c;')
            if col in color_cols and color_fn:
                s = color_fn(val)
                if s:
                    styles.append(s)
            style = f' style="{" ".join(styles)}"' if styles else ''
            html.append(f'<td{style}>{val}</td>')
        html.append('</tr>')
    html.append('</tbody></table></div>')
    st.markdown(''.join(html), unsafe_allow_html=True)

# ===== 加载数据 =====
inv_data = get_inventory(site=SITE)
cost_data = get_costs(site=SITE)
logistics_data = get_logistics(site=SITE)
owner_data = get_merged_owners(site=SITE)
supplement_data = get_supplement(site=SITE)

# ===== 补充数据解析（亚马逊物流库存-补充）=====
# 构建 supplement 按 SKU 的快速查询
sup_by_sku = {}
for s in supplement_data:
    sku = s['sku']
    if not sku:
        continue
    sup_by_sku[sku] = load_raw(s.get('raw_data'))

# ===== 构建中文产品名 + 负责人 + 小组映射 =====
# 优先用ASIN负责人中的中文品名，其次用库存英文名
name_map = {}   # SKU → 中文名
group_map = {}  # SKU → 小组
owner_map = {}  # SKU → 负责人
subcat_map = {}  # SKU → 品线
owner_map_asin = {}  # ASIN → 负责人
clearance_map = {}   # SKU → 是否清仓
clearance_map_asin = {}  # ASIN → 是否清仓
for o in owner_data:
    if o['sku']:
        cn_name = o['product_name'] or ''
        if cn_name:
            name_map[o['sku']] = cn_name
        owner_map[o['sku']] = o['owner'] or owner_map.get(o['sku'], '')
        group_map[o['sku']] = o['group_name'] or group_map.get(o['sku'], '')
        subcat_map[o['sku']] = o['product_subcategory'] or subcat_map.get(o['sku'], '')
        cl = o.get('clearance', '') or ''
        if cl:
            clearance_map[o['sku']] = cl
    if o['asin']:
        owner_map_asin[o['asin']] = o['owner'] or owner_map_asin.get(o['asin'], '')
        cl = o.get('clearance', '') or ''
        if cl:
            clearance_map_asin[o['asin']] = cl

# ===== ASIN → 中文产品名映射 =====
name_map_by_asin = {}
for o in owner_data:
    if o['asin'] and o.get('product_name', ''):
        name_map_by_asin[o['asin']] = o['product_name']

def _resolve_name(sku, asin, name_map_by_sku, name_map_by_asin=None, supplement_raw=None):
    """产品名回退链：SKU中文名 → ASIN中文名 → 其他"""
    cn = name_map_by_sku.get(sku, '') if name_map_by_sku else ''
    if not cn and name_map_by_asin:
        cn = name_map_by_asin.get(asin, '') if name_map_by_asin else ''
    if not cn and supplement_raw:
        cn = supplement_raw.get('product-name', '') or ''
    # 纯英文名 → 其他
    if cn and not re.search('[\u4e00-\u9fff]', cn):
        cn = '其他'
    if not cn:
        cn = '其他'
    return cn

# ===== 日均销量（从销售成本报表推算） =====
asin_to_sku = {inv['asin']: inv['sku'] for inv in inv_data if inv['asin']}
daily_sales_map = {}
for c in cost_data:
    if c['units_sold'] > 0:
        sku = c['sku'] if c['sku'] in {i['sku'] for i in inv_data} else asin_to_sku.get(c['asin'], '')
        if sku:
            daily_sales_map[sku] = max(daily_sales_map.get(sku, 0), c['units_sold'] / 7.0)

# ===== 物流 =====
logistics_by_sku = {}
today_log = datetime.now()
for log in logistics_data:
    sku = log['sku']
    qty = log['quantity']
    if qty <= 0:
        continue  # 跳过负数/零数量批次
    if sku not in logistics_by_sku:
        logistics_by_sku[sku] = {'in_transit_qty': 0, 'shipments': []}
    logistics_by_sku[sku]['shipments'].append((
        qty, log['expected_fba_date'], log['estimated_transit_days']))
    # 只在途总数只算未来批次（已过期的不计入）
    d_str = log['expected_fba_date']
    is_future = True
    if d_str and '-' in str(d_str):
        try:
            d = datetime.strptime(str(d_str)[:10], '%Y-%m-%d')
            if d < today_log:
                is_future = False
        except:
            pass
    if is_future:
        logistics_by_sku[sku]['in_transit_qty'] += qty

avg_transit_map = {}
for sku, info in logistics_by_sku.items():
    transits = [s[2] for s in info['shipments'] if s[2] > 0]
    avg_transit_map[sku] = round(sum(transits) / len(transits), 1) if transits else 0

# ===== 数据预处理 =====
rows = []
for inv in inv_data:
    sku = inv['sku']; asin = inv['asin']

    cn_name = _resolve_name(sku, asin, name_map, name_map_by_asin, sup_by_sku.get(sku, {}))

    owner = owner_map.get(sku, '') or owner_map_asin.get(asin, '')
    group = group_map.get(sku, '')
    subcat = subcat_map.get(sku, '')
    clearance = clearance_map.get(sku, '') or clearance_map_asin.get(asin, '') or ''
    if cn_name == '其他':
        owner = '其他'
        group = '其他'
        subcat = '其他'
    site = SITE  # 站点取自当前切换的站点

    # 物流/成本数据（备用于回退）
    log_sum = logistics_by_sku.get(sku, {'in_transit_qty': 0, 'shipments': []})
    avg_transit = avg_transit_map.get(sku, 45)
    cost_info = next((c for c in cost_data if c['sku'] == sku or c['asin'] == asin), None)

    # === 从补充Sheet获取数据（使用精确列名，优先于其他来源） ===
    sup = sup_by_sku.get(sku, {})
    if not sup:
        continue  # 不在补充Sheet中的SKU跳过

    # --- T30 / T90 供货天数 ---
    short_days = float(sup.get('Short term historical days of supply', 0) or 0)
    long_days = float(sup.get('Long term historical days of supply', 0) or 0)
    total_supply_days_val = float(sup.get('Total Days of Supply (including units from open shipments)', 0) or 0)

    # --- 日均销量：优先用units-shipped-t30/30，其次成本报表7天 ---
    sold_30 = float(pick(sup, 'units-shipped-t30', 'units-shipped-last-30-days', 'sales-shipped-last-30-days') or 0)
    sales_source = '30天日均'
    daily_rate = sold_30 / 30.0 if sold_30 > 0 else daily_sales_map.get(sku, 0)
    if daily_rate == 0 and cost_info:
        daily_rate = cost_info['units_sold'] / 7.0 if cost_info['units_sold'] > 0 else 0
        sales_source = '7天日均'
    elif daily_rate == 0:
        daily_rate = 0
        sales_source = '无数据'

    # --- 库存 ---
    sellable_qty = int(float(sup.get('available', 0) or 0))
    fc_transfer = int(pick(sup, 'fc-transfer', 'FC transfer') or 0)   # 转运中（已到亚马逊，在FC间转运）
    reserved_qty = int(float(sup.get('Total Reserved Quantity', 0) or 0))
    sup_inbound_working = int(float(sup.get('inbound-working', 0) or 0))
    sup_inbound_shipped = int(float(sup.get('inbound-shipped', 0) or 0))
    sup_inbound_received = int(float(sup.get('inbound-received', 0) or 0))
    unfulfillable_qty = int(float(sup.get('unfulfillable-quantity', 0) or 0))

    # --- 其他字段 ---
    price_val = float(sup.get('your-price', 0) or 0)
    product_group_val = sup.get('product-group', '')
    product_name_val = sup.get('product-name', '')
    excess_qty = int(float(sup.get('estimated-excess-quantity', 0) or 0))

    # --- 费用状态 ---
    fee_applied = sup.get('Low-Inventory-Level fee applied in current week?', 'NO')

    # 数据来源标记
    supply_source = '补充Sheet'
    has_real_t30 = short_days > 0
    has_real_t90 = long_days > 0

    # 费用金额仍从成本表获取（补充Sheet只有Y/N状态，无金额）
    if cost_info:
        fee_per_unit = cost_info['low_fee_per_unit']
        fee_total = cost_info['low_fee_total']
    else:
        fee_per_unit = 0
        fee_total = 0
    # 已产生费用：优先用补充Sheet的"本周已收费"状态
    has_actual_fee = (fee_applied == 'YES') or (fee_total > 0)

    # 在途计算：FBA在途(转运+入库) + 入库接收中
    inbound_receiving = sup_inbound_received
    fba_in_transit = sup_inbound_shipped + sup_inbound_working + inbound_receiving

    # 可用总库存 = 可售 + 转运中 + 入库接收中（转运中/接收中均已到亚马逊）
    total_available = sellable_qty + fc_transfer + inbound_receiving

    # 过去30/90天售出件数
    sup_sold_30 = int(sold_30)
    sup_sold_90 = None  # 补充Sheet无90天销量列

    # 尺寸分段、发货重量：优先从补充Sheet读取，回退使用库存表数据
    sup_size_tier = ''
    for size_key in ['尺寸分段', 'Size Tier', 'size-tier', 'size_tier', '大小', 'product-group']:
        val = sup.get(size_key, '')
        if val:
            sup_size_tier = str(val).strip()
            break
    if not sup_size_tier:
        # 回退：在所有 key 中搜索包含 size 或 tier 的字段
        for k, v in sup.items():
            kl = k.lower()
            if ('size' in kl or 'tier' in kl) and v:
                sup_size_tier = str(v).strip()
                break
    sup_weight = ''

    # === 共用逻辑（无论数据来源） ===
    log_in_transit = log_sum['in_transit_qty']
    total_in_transit = max(log_in_transit, fba_in_transit)

    supply_days = max(short_days, long_days) if short_days > 0 and long_days > 0 else (short_days or long_days or 0)
    is_charged = 0 < supply_days < 28

    # 紧急程度
    if is_charged:
        if supply_days < 7: urgency = '🔴 紧急'
        elif supply_days < 14: urgency = '🟡 预警'
        else: urgency = '🟠 关注'
    else:
        urgency = '🟢 正常'

    # 控销方案
    suggested_control_qty = round(total_available / 28) if daily_rate > 0 and is_charged else 0

    # 补货方案（拆为两档，所有SKU都算）
    suggested_replenish = 0  # 保守补货：按头程时效刚好不断货
    replenish_safe = 0       # 安全补货：恢复到45天水位
    replenish_note = ''
    if daily_rate > 0:
        pipeline = total_available + total_in_transit
        # 保守补货：按头程时效到货时刚好不断货
        needed_conservative = daily_rate * avg_transit
        suggested_replenish = max(0, round(needed_conservative - pipeline))
        if avg_transit != 45:
            replenish_note = f'基于时效{avg_transit}天'
        # 安全补货：恢复到45天水位
        replenish_safe = max(0, round(45 * daily_rate - pipeline))

    upcoming_dates = []
    today = datetime.now()
    for s in log_sum['shipments']:
        d_str = s[1]
        if not d_str or d_str == '-': continue
        try:
            d = datetime.strptime(d_str[:10], '%Y-%m-%d') if '-' in d_str else None
            if d and d >= today:
                upcoming_dates.append(d_str)
        except:
            pass
    upcoming_dates.sort()
    next_arrival = upcoming_dates[0][:10] if upcoming_dates else ''

    rows.append({
        'ASIN': asin, 'SKU': sku, '产品名': cn_name[:40],
        '负责人': owner, '小组': group, '品线': subcat, '站点': site,
        '清仓': clearance,
        '可售库存': sellable_qty,
        '转运中': fc_transfer,
        '入库接收中': inbound_receiving,
        '可用总库存': total_available,
        '物流在途': log_in_transit, 'FBA在途': fba_in_transit, '总在途': total_in_transit,
        '头程时效': round(avg_transit, 0) if avg_transit else '-',
        '日均销量': round(daily_rate, 1) if daily_rate > 0 else '-',
        'T30供货天数': round(short_days, 1) if short_days else '-',
        'T90供货天数': round(long_days, 1) if long_days else '-',
        '估算供货天数': round(supply_days, 1) if supply_days else '-',
        '数据来源': supply_source,
        '紧急程度': urgency, '是否收费': '⚠️ 是' if is_charged else '✅ 否',
        '已产生费用': has_actual_fee,
        '历史单件费用': fee_per_unit, '历史已收总费用': fee_total,
        '建议控销日均数量': round(suggested_control_qty, 0) if suggested_control_qty > 0 else '-',
        '保守补货': round(suggested_replenish, 0) if suggested_replenish > 0 else '-',
        '安全补货': round(replenish_safe, 0) if replenish_safe > 0 else '-',
        '补货备注': replenish_note, '最近到货': next_arrival,
        '尺寸分段': sup_size_tier if sup_size_tier else (inv.get('size_tier', '') or ''),
        '发货重量': sup_weight if sup_weight else (inv.get('shipping_weight', '') or ''),
        '冗余库存': excess_qty,
        '价格': price_val,
        '过去30天售出件数': sup_sold_30 if sup_sold_30 else '-',
        '销量数据源': sales_source,
        '过去90天售出件数': sup_sold_90 if sup_sold_90 else '-',
    })

    # "其他"产品排到底部
rows.sort(key=lambda r: (1 if r['产品名'] == '其他' else 0, r['产品名']))

df = pd.DataFrame(rows)

# =============================
# 标题 + 筛选（同一行）
# =============================
all_groups = sorted([g for g in df['小组'].unique() if g and g != '其他'])
all_owners = sorted([o for o in df['负责人'].unique() if o and o != '其他'])
all_lines = sorted([l for l in df['品线'].unique() if l and l != '其他'])
filter_opts_g = ['我们部门'] + all_groups + ['其他', '全部数据'] if all_groups else ['我们部门', '其他', '全部数据']
filter_opts_o = ['我们部门'] + all_owners + ['其他', '全部数据'] if all_owners else ['我们部门', '其他', '全部数据']
filter_opts_l = ['我们部门'] + all_lines + ['其他', '全部数据'] if all_lines else ['我们部门', '其他', '全部数据']

col_title, col_filters = st.columns([2, 4])
with col_title:
    st.title("📊 低库存水平费测算与预警")
with col_filters:
    st.markdown('<div style="margin-top:24px"></div>', unsafe_allow_html=True)
    fcol1, fcol2, fcol3 = st.columns(3)
    with fcol1:
        sel_group = st.selectbox('小组', filter_opts_g, key='fee_group')
    with fcol2:
        sel_owner = st.selectbox('负责人', filter_opts_o, key='fee_owner')
    with fcol3:
        sel_line = st.selectbox('品线', filter_opts_l, key='fee_line')

# 应用筛选
df_filtered = df.copy()
if sel_group and sel_group not in ('我们部门', '其他', '全部数据'):
    df_filtered = df_filtered[df_filtered['小组'] == sel_group]
elif sel_group == '其他':
    df_filtered = df_filtered[df_filtered['小组'] == '其他']
elif sel_group == '我们部门':
    df_filtered = df_filtered[df_filtered['小组'] != '其他']

if sel_owner and sel_owner not in ('我们部门', '其他', '全部数据'):
    df_filtered = df_filtered[df_filtered['负责人'] == sel_owner]
elif sel_owner == '其他':
    df_filtered = df_filtered[df_filtered['负责人'] == '其他']
elif sel_owner == '我们部门':
    df_filtered = df_filtered[df_filtered['负责人'] != '其他']

if sel_line and sel_line not in ('我们部门', '其他', '全部数据'):
    df_filtered = df_filtered[df_filtered['品线'] == sel_line]
elif sel_line == '其他':
    df_filtered = df_filtered[df_filtered['品线'] == '其他']
elif sel_line == '我们部门':
    df_filtered = df_filtered[df_filtered['品线'] != '其他']

df_charged = df_filtered[df_filtered['是否收费'] == '⚠️ 是'].copy()

# 仅当我们部门/具体选项时不显示"其他"产品；选择"全部数据"时保留所有
if sel_group != '全部数据' and sel_owner != '全部数据' and sel_line != '全部数据':
    df_filtered = df_filtered[df_filtered['产品名'] != '其他']
    df_charged = df_charged[df_charged['产品名'] != '其他']

# ===== 4级预警分类（基于筛选后的数据） =====
df_all_tier = df_filtered.copy()
df_all_tier['_t30n'] = pd.to_numeric(df_all_tier['T30供货天数'], errors='coerce')
df_all_tier['_t90n'] = pd.to_numeric(df_all_tier['T90供货天数'], errors='coerce')
valid = df_all_tier['_t30n'].notna() & df_all_tier['_t90n'].notna()
df_all_tier = df_all_tier[valid].copy()

# Tier1: 收费中 BOTH<28
df_tier1 = df_all_tier[(df_all_tier['_t30n'] < 28) & (df_all_tier['_t90n'] < 28)].copy()
# Tier2: 即将收费 one<28（非both）
df_tier2 = df_all_tier[(df_all_tier['_t30n'] < 28) | (df_all_tier['_t90n'] < 28)].copy()
df_tier2 = df_tier2[~df_tier2.index.isin(df_tier1.index)].copy()
df_tier2['_恶化'] = df_tier2['_t30n'] < df_tier2['_t90n']
# Tier3: 前瞻预警 28≤T30<40 AND T30<T90，排除T1/T2
t12_idx = set(df_tier1.index) | set(df_tier2.index)
df_tier3 = df_all_tier[
    (df_all_tier['_t30n'] >= 28) & (df_all_tier['_t30n'] < 40) &
    (df_all_tier['_t30n'] < df_all_tier['_t90n'])
].copy()
df_tier3 = df_tier3[~df_tier3.index.isin(t12_idx)].copy()
# Tier4: 其它（安全）
t123_idx = t12_idx | set(df_tier3.index)
df_tier4 = df_all_tier[~df_all_tier.index.isin(t123_idx)].copy()

# 显示筛选后的计数
f_total = len(df_filtered)
f_charged = len(df_charged)
f_critical = len(df_charged[df_charged['紧急程度'] == '🔴 紧急']) if f_charged > 0 else 0
f_warning = len(df_charged[df_charged['紧急程度'] == '🟡 预警']) if f_charged > 0 else 0
st.markdown(f"""
<div style="font-size:13px;color:#666;margin-bottom:8px">
筛选范围：共 {f_total} 个SKU · 🔴 收费中 {len(df_tier1)} · 🟠 即将收费 {len(df_tier2)} · 🔮 前瞻 {len(df_tier3)}
</div>""", unsafe_allow_html=True)

st.divider()

# =============================
# 1. KPI 概览（基于当前筛选范围）
# =============================
st.markdown('<div class="section-title">📌 概览</div>', unsafe_allow_html=True)

total_sku = len(df_filtered)
total_charged = len(df_tier1)
total_about = len(df_tier2)
total_proactive = len(df_tier3)
already_fee = len([r for _, r in df_tier1.iterrows() if r['已产生费用']]) if total_charged > 0 else 0
future_charged = total_charged - already_fee
critical = len([r for _, r in df_tier1.iterrows() if r['紧急程度'] == '🔴 紧急']) if total_charged > 0 else 0
warning = len([r for _, r in df_tier1.iterrows() if r['紧急程度'] == '🟡 预警']) if total_charged > 0 else 0
total_fee = df_filtered['历史已收总费用'].sum()

col_k1, col_k2, col_k3, col_k4 = st.columns(4)
with col_k1:
    st.markdown(f"""
    <div class="kpi-card ok"><div class="kpi-label">📦 总SKU数</div>
    <div class="kpi-value">{total_sku}</div></div>""", unsafe_allow_html=True)
with col_k2:
    st.markdown(f"""
    <div class="kpi-card warn"><div class="kpi-label">⚠️ 低库存风险</div>
    <div class="kpi-value" style="color:#e74c3c">{total_charged}</div>
    <div class="kpi-delta">🔴 收费中{total_charged} · 🟠 即将{total_about} · 🔮 前瞻{total_proactive}</div></div>""", unsafe_allow_html=True)
with col_k3:
    st.markdown(f"""
    <div class="kpi-card info"><div class="kpi-label">💰 历史已收总费用</div>
    <div class="kpi-value">${total_fee:,.0f}</div></div>""", unsafe_allow_html=True)
with col_k4:
    safe_count = total_sku - total_charged
    pct = round(total_charged / total_sku * 100, 1) if total_sku > 0 else 0
    st.markdown(f"""
    <div class="kpi-card"><div class="kpi-label">📊 健康率</div>
    <div class="kpi-value" style="color:{'#e74c3c' if pct > 20 else '#2ecc71'}">{100-pct:.1f}%</div>
    <div class="kpi-delta">✅ {safe_count}个安全 · {"💰 "+str(already_fee)+"个已收费" if already_fee > 0 else ""} {"⏳ "+str(future_charged)+"个将收费" if future_charged > 0 else ""}</div></div>""", unsafe_allow_html=True)

st.divider()

# =============================
# 1.1 数据源诊断（可折叠，上传后检查列识别）
# =============================
with st.expander("🔍 数据源诊断", expanded=False):
    t30_actual = sum(1 for r in rows if r.get('T30供货天数', '-') != '-'
                     and isinstance(r.get('T30供货天数', '-'), (int, float)) and r['T30供货天数'] > 0)
    t90_actual = sum(1 for r in rows if r.get('T90供货天数', '-') != '-'
                     and isinstance(r.get('T90供货天数', '-'), (int, float)) and r['T90供货天数'] > 0)
    has_size = sum(1 for r in rows if r.get('尺寸分段', ''))
    has_weight = sum(1 for r in rows if r.get('发货重量', ''))
    has_excess = sum(1 for r in rows if r.get('冗余库存', 0) > 0)
    total_sku = len(rows)

    st.markdown(f"""
    | 数据项 | 有值的SKU数 | 总SKU数 | 状态 |
    |---|---|---|---|
    | T30短期供货天数 | {t30_actual} | {total_sku} | {'✅ 已读取' if t30_actual > 0 else '⚠️ 未找到对应列'} |
    | T90长期供货天数 | {t90_actual} | {total_sku} | {'✅ 已读取' if t90_actual > 0 else '⚠️ 未找到对应列'} |
    | 尺寸分段 | {has_size} | {total_sku} | {'✅ 已读取' if has_size > 0 else '💡 可选列'} |
    | 发货重量 | {has_weight} | {total_sku} | {'✅ 已读取' if has_weight > 0 else '💡 可选列'} |
    | 冗余库存 | {has_excess} | {total_sku} | {'✅ 已读取' if has_excess > 0 else '💡 可选列'} |
    """)
    if t30_actual == 0 and t90_actual == 0:
        st.caption("⚠️ T30/T90列未识别，检查表头名称是否匹配")

with st.expander("📖 逻辑说明 & 费率表", expanded=False):
    st.markdown("""
**低库存费判断：** BOTH T30 AND T90 供货天数 < 28天 → 收费。  
**数据来源：** 补充Sheet的 `Short/Long term historical days of supply`、`units-shipped-t30`、`available`、`fc-transfer` 等列。

| 尺寸分段 | 发货重量 | 0-14天 | 14-21天 | 21-28天 |
|---|---|---|---|---|
| 小号标准尺寸 | ≤16盎司 | $0.89 | $0.63 | $0.32 |
| 大号标准尺寸 | ≤3磅 | $0.97 | $0.70 | $0.36 |
| 大号标准尺寸 | 3-20磅 | $1.11 | $0.87 | $0.47 |
| 小号大件 | ≤50磅 | $1.85 | $1.02 | $0.51 |
| 大号大件 | ≤50磅 | $2.09 | $1.15 | $0.57 |

> 2026年1月15日起按FNSKU级别评估，BOTH短/长期<28天才收费。大件商品纳入收费范围。

**📦 前瞻预警补货计算逻辑：**
- **目标**：将 T30 供货天数提升至 **45天**（安全水位，远高于28天收费红线）
- **公式**：`补货量 = max(0, 45×日均销量 - 可用总库存(可售+转运中+接收) - 30天内在途数量)`
- **在途保障判断**：30天内有到货批次，且到货后 T30 ≥ 28 天 → 有在途保障
- **30天内在途**：取物流追踪表中未来30天内预计到货的批次数量合计
- 补货量已扣除在途数量，避免重复补货
""")

st.markdown('<hr style="margin:6px 0;border:0;border-top:1px solid #e0e0e0">', unsafe_allow_html=True)

# =============================
# 2. 预警列表（4级分层）
# =============================
st.markdown('<div class="section-title">⚠️ 预警列表</div>', unsafe_allow_html=True)

charge_cols = ['SKU', '产品名', '负责人', '可售库存', '转运中', '日均销量',
               'T30供货天数', 'T90供货天数', '估算供货天数',
               '历史单件费用', '历史已收总费用', '清仓']

def fmt_table(sub_df, extra_cols=None):
    if sub_df.empty: return sub_df
    cols = list(dict.fromkeys(charge_cols + (extra_cols or [])))  # 去重
    d = sub_df[cols].copy()
    for c in ['历史已收总费用', '历史单件费用']:
        if c in d.columns: d[c] = d[c].apply(lambda x: f"${x:.2f}" if isinstance(x, (int, float)) else x)
    return d

# ===== 费用计算函数（来自费用模拟板块）=====
def calc_fee_tier(days, size_tier=''):
    tier_lower = size_tier.lower() if size_tier else ''
    if 'small standard' in tier_lower:
        r0, r1, r2 = 0.89, 0.63, 0.32
    elif 'large standard' in tier_lower:
        r0, r1, r2 = 0.97, 0.70, 0.36
    elif 'small oversize' in tier_lower:
        r0, r1, r2 = 1.85, 1.02, 0.51
    elif 'large oversize' in tier_lower:
        r0, r1, r2 = 2.09, 1.15, 0.57
    else:
        r0, r1, r2 = 0.97, 0.70, 0.36
    if days <= 0: return r0
    if days < 14: return r0
    if days < 21: return r1
    if days < 28: return r2
    return 0.0

def sim_fees(stk, daily, rep=0, arr=99, size_tier=''):
    run=0; s=stk
    for w in range(1,13):
        if w==arr and rep>0: s+=rep
        mx=daily*7; a=min(s,mx) if mx>0 else 0
        if a<=0: continue
        run+=a*calc_fee_tier(s/daily if daily>0 else 0, size_tier)
        s=max(0,s-a)
    return run

def sim_weekly(stk, daily, rep=0, arr=99, size_tier=''):
    fees=[];cum=[];run=0;s=stk
    for w in range(1,13):
        if w==arr and rep>0: s+=rep
        mx=daily*7; a=min(s,mx) if mx>0 else 0
        if a<=0: fees.append(0);cum.append(run);continue
        fp=calc_fee_tier(s/daily if daily>0 else 0, size_tier);wf=a*fp
        fees.append(wf);run+=wf;cum.append(run);s=max(0,s-a)
    return list(range(1,13)),fees,cum

def sim_with_t30(stk, daily, rep=0, arr=99, size_tier=''):
    """增强版：返回 周号, 周费用, 累计费用, 每周T30值, 是否全程无费 """
    fees=[];cum=[];t30s=[];run=0;s=stk
    for w in range(1,13):
        if w==arr and rep>0: s+=rep
        mx=daily*7; a=min(s,mx) if mx>0 else 0
        t30_now = round(s/daily, 1) if daily>0 and s>0 else 0
        t30s.append(t30_now)
        if a<=0: fees.append(0);cum.append(run);continue
        fp=calc_fee_tier(t30_now, size_tier);wf=a*fp
        fees.append(wf);run+=wf;cum.append(run);s=max(0,s-a)
    no_fee = all(f == 0 for f in fees)
    return list(range(1,13)), fees, cum, t30s, no_fee

def sim_weekly_t30_t90(stk, daily, t90_init, rep=0, arr=99, size_tier='', gap_from_week=1):
    """滚动模拟T30+T90：每周计算T30和T90，仅当BOTH<28时收费。
    返回: 周号, 周费用, 累计费用, 每周T30, 每周T90, 是否无缺口
    gap_from_week: 从第几周开始检查缺口（含在途+补货场景=到货周，到货前的缺口不纳入判定）
    T90用90日移动窗模拟：t90_new = t90_old*(90-7)/90 + t30_now*7/90
    """
    fees=[];cum=[];t30s=[];t90s=[];run=0;s=stk;t90=t90_init
    for w in range(1,13):
        if w==arr and rep>0: s+=rep
        mx=daily*7; a=min(s,mx) if mx>0 else 0
        t30_now = round(s/daily, 1) if daily>0 and s>0 else 0
        # T90滚动：90日移动窗，每周有7/90被当前T30替换
        if daily>0:
            t90 = max(0, t90 * (90-7)/90 + t30_now * 7/90)
        t30s.append(t30_now)
        t90s.append(round(t90, 1))
        if a<=0: fees.append(0);cum.append(run);continue
        # 收费条件：BOTH T30 AND T90 < 28
        if t30_now < 28 and t90 < 28:
            fp=calc_fee_tier(t30_now, size_tier);wf=a*fp
            fees.append(wf);run+=wf
        else:
            fees.append(0)
        cum.append(run)
        s=max(0,s-a)
    # 缺口判定：仅检查 gap_from_week 及之后的周是否有 BOTH<28
    has_gap = any(t30s[i] < 28 and t90s[i] < 28 for i in range(gap_from_week-1, 12))
    return list(range(1,13)), fees, cum, t30s, t90s, not has_gap

def calc_min_replenish_to_cover(stk, daily, t90_init, in_transit, arr_week, size_tier='', max_search=5000):
    """二分查找最小补货量（在arr_week周到达），使得到货周之后无缺口。返回补货件数（0=无需补货）。"""
    if daily <= 0: return 0
    # 先检查不补是否已经无缺口
    if sim_weekly_t30_t90(stk, daily, t90_init, in_transit, arr_week, size_tier=size_tier, gap_from_week=arr_week)[5]:
        return 0
    lo, hi = 1, max_search
    best = hi
    while lo <= hi:
        mid = (lo + hi) // 2
        ok = sim_weekly_t30_t90(stk, daily, t90_init, mid + in_transit, arr_week, size_tier=size_tier, gap_from_week=arr_week)[5]
        if ok:
            best = mid
            hi = mid - 1
        else:
            lo = mid + 1
    return best

def _calc_fee_both(stk, daily, t90_init, rep=0, arr=99, size_tier=''):
    """BOTH<28规则计算累计费用（替代旧的 sim_fees T30-only 版本）"""
    return sim_weekly_t30_t90(stk, daily, t90_init, rep, arr, size_tier)[2][-1]

def _calc_fee_continuous(stk, daily, t90_init, size_tier=''):
    """模拟持续补货不断货的情况：每周销售后补回等量库存，
    计算12周累计低库存水平费。反映「产品不清仓」的真实收费。"""
    fees = []
    s = stk
    t90 = float(t90_init)
    for w in range(12):
        mx = daily * 7
        a = min(s, mx)
        t30_now = s / daily if daily > 0 and s > 0 else 0
        if daily > 0:
            t90 = max(0, t90 * 83/90 + t90 * 7/90)  # T30 ≈ t30 持续 = T90 不变
        # 持续补货：补充刚好卖掉的量，库存不变
        if t30_now < 28 and t90 < 28:
            fp = calc_fee_tier(t30_now, size_tier)
            wf = a * fp
        else:
            wf = 0
        fees.append(wf)
        s = s - a + a  # 补回销量，库存不变
    return sum(fees)

# ===== 测算逻辑详解渲染函数（每个Tab内可展开查看）=====
def _render_calc_detail(sku_row, logistics_by_sku, avg_transit_map):
    """对选定SKU生成详细的每周滚动测算明细表，用于验证逻辑正确性。

    不操作 = 现有库存消耗 + 在途到货（在途是已发运必到的，不能视为无）
    含在途+补货 = 现有库存消耗 + 在途到货 + 新增慢海补货
    返回 markdown 字符串，包含：数据背景、每周测算明细、缺口判定。
    """
    # 提取数据
    sku = sku_row['SKU']
    dr = float(sku_row['日均销量']) if sku_row['日均销量'] != '-' else 0
    stk = int(sku_row['可用总库存'])
    t30v = sku_row['_t30n'] if '_t30n' in sku_row.index else 0
    t90v = sku_row['_t90n'] if '_t90n' in sku_row.index else 0
    size_tier = sku_row.get('尺寸分段', '') or ''
    log_info = logistics_by_sku.get(sku, {'in_transit_qty': 0, 'shipments': []})
    in_transit = log_info['in_transit_qty']
    s_wk = min(12, max(1, int(st.session_state.logistics_modes['slow_sea']['days'] / 7) + 1))

    # 获取尺寸费率
    tier_lower = size_tier.lower() if size_tier else ''
    if 'small standard' in tier_lower: r0, r1, r2 = 0.89, 0.63, 0.32
    elif 'large standard' in tier_lower: r0, r1, r2 = 0.97, 0.70, 0.36
    elif 'small oversize' in tier_lower: r0, r1, r2 = 1.85, 1.02, 0.51
    elif 'large oversize' in tier_lower: r0, r1, r2 = 2.09, 1.15, 0.57
    else: r0, r1, r2 = 0.97, 0.70, 0.36

    def _sim_weeks(rep, arr):
        """模拟并返回每周明细"""
        rows = []
        s = stk; t90 = t90v; run = 0
        for w in range(1, 13):
            if w == arr and rep > 0: s += rep
            mx = dr * 7
            a = min(s, mx) if mx > 0 else 0
            t30_now = round(s / dr, 1) if dr > 0 and s > 0 else 0
            if dr > 0:
                t90 = max(0, t90 * (90-7)/90 + t30_now * 7/90)
            t90_now = round(t90, 1)
            both_below = '是' if (t30_now < 28 and t90_now < 28) else '否'
            if a <= 0:
                fp = 0; wf = 0
            elif t30_now < 28 and t90_now < 28:
                fp = calc_fee_tier(t30_now, size_tier); wf = a * fp
            else:
                fp = 0; wf = 0
            run += wf
            s = max(0, s - a)
            rows.append((w, s, a, t30_now, t90_now, both_below, fp, round(wf, 2), round(run, 2)))
        return rows

    # === 场景一：不操作 ===
    # 在途库存是已发运必到的货（即使不操作也会按物流时效到达）
    # rep=in_transit, arr=s_wk → 在途周s_wk到达，不补新货
    rows_no = _sim_weeks(in_transit, s_wk)

    # === 场景二：含在途+补货 ===
    # 在途到货 + 新增慢海补货
    sr_default = int(sku_row.get('保守补货', 0)) if str(sku_row.get('保守补货', 0)) not in ('-', '0', '') else 0
    need = calc_min_replenish_to_cover(stk, dr, t90v, in_transit, s_wk, size_tier=size_tier)
    sr_use = need if need > 0 else (sr_default if sr_default > 0 else max(1, int(dr * 28)))
    rows_re = _sim_weeks(sr_use + in_transit, s_wk)

    # ===== 构建markdown =====
    lines = []
    lines.append(f'### 📋 案例：{sku}')
    lines.append(f'**数据背景**')
    lines.append(f'| 字段 | 值 | 说明 |')
    lines.append(f'|---|---|---|')
    lines.append(f'| SKU | {sku} | |')
    lines.append(f'| 产品名 | {sku_row.get("产品名", "")} | |')
    lines.append(f'| 可售库存 | {int(sku_row["可售库存"])} 件 | 亚马逊仓库可售 |')
    lines.append(f'| 转运中 | {int(sku_row.get("转运中", 0) or 0)} 件 | 已到亚马逊，FC间转运中 |')
    lines.append(f'| 入库接收中 | {sku_row.get("入库接收中", 0)} 件 | 在途已到货已接收 |')
    lines.append(f'| 可用总库存 | {stk} 件 | 可售+转运中+接收 |')
    lines.append(f'| 日均销量 | {dr} 件/天 | 30天日均 |')
    lines.append(f'| 初始T30 | {t30v} 天 | 短期供货天数 |')
    lines.append(f'| 初始T90 | {t90v} 天 | 长期供货天数 |')
    lines.append(f'| 尺寸分段 | {size_tier or "未知"} | 费率依据 |')
    lines.append(f'| 物流在途 | {in_transit} 件 | 已发运未到货（即使不操作也会到货） |')
    lines.append(f'| 慢海时效 | {st.session_state.logistics_modes["slow_sea"]["days"]}天 → W{s_wk}到货 | 补货方案到货周 |')
    lines.append(f'')
    lines.append(f'**费率表（{size_tier or "大号标准"}）**')
    lines.append(f'| 供货天数 | 0-14天 | 14-21天 | 21-28天 | ≥28天 |')
    lines.append(f'|---|---|---|---|---|')
    lines.append(f'| 费率 | ${r0:.2f}/件 | ${r1:.2f}/件 | ${r2:.2f}/件 | $0.00/件 |')
    lines.append(f'')
    lines.append(f'---')
    lines.append(f'')

    # ----- 场景一：不操作（在途到货+不补新货） -----
    lines.append(f'**场景一：不操作（在途{in_transit}件按慢海时效W{s_wk}到货，不新增补货）**')
    lines.append(f'> 💡 最真实的"什么都不做"基线：现有库存消耗 + 已发运在途必到，但不额外下单补货')
    lines.append(f'')
    lines.append(f'| 周 | 期初库存(件) | 周销量(件) | T30(天) | T90(天) | BOTH<28? | 费率($/件) | 周费用($) | 累计($) | 说明 |')
    lines.append(f'|---|---|---|---|---|---|---|---|---|')
    for r in rows_no:
        w, s, a, t30, t90, bb, fp, wf, cum = r
        note = ''
        if w == 1: note = '起始周'
        elif bb == '是' and wf > 0: note = '⚠️ 收费'
        elif bb == '是' and wf == 0 and a == 0:
            if w == s_wk: note = '⬇️ 在途到货（到货前已断货）'
            elif w > s_wk: note = '🔁 到货后恢复'
            else: note = '🔥 断货！BOTH<28仍成立，但无货可卖→费用=0'
        elif bb == '否' and wf == 0 and t30 >= 28: note = '✅ T30≥28免收费'
        elif bb == '否' and wf == 0 and t30 < 28 and t90 >= 28: note = 'T30<28但T90≥28豁免'
        elif w == s_wk: note = '⬇️ 在途到货'
        lines.append(f'| W{w} | {s} | {a} | {t30} | {t90} | {bb} | ${fp:.2f} | ${wf:.2f} | ${cum:.2f} | {note} |')
    lines.append(f'')
    gap_week_no = None
    for r in rows_no:
        if r[3] < 28 and r[4] < 28:
            gap_week_no = r[0]; break
    lines.append(f'**不操作判定：** ⚠️ 第{gap_week_no}周起BOTH<28（不论是否因断货费用=0，BOTH<28的条件始终成立）| 12周累计费用=${rows_no[-1][8]:.2f}')
    has_stockout = any(r[3] < 28 and r[4] < 28 and r[7] == 0 and r[2] == 0 for r in rows_no)
    if has_stockout:
        lines.append(f'> ⚠️ **注意**：BOTH<28成立但期间出现断货（库存=0），导致费用暂为$0。一旦恢复销售（如补货），只要BOTH<28仍成立，费用会重新产生。')
    lines.append(f'')

    # ----- 场景二：含在途+补货（在途+新增慢海补货） -----
    lines.append(f'---')
    lines.append(f'')
    lines.append(f'**场景二：含在途和补货（在途{in_transit}件 + 新增补货{sr_use}件，均W{s_wk}到货，慢海方案）**')
    lines.append(f'> 💡 操作方案：在途{in_transit}件是已发运必到的，额外再追加{sr_use}件**新增补货**（本次要下的订单）')
    lines.append(f'')
    lines.append(f'| 周 | 期初库存(件) | 周销量(件) | T30(天) | T90(天) | BOTH<28? | 费率($/件) | 周费用($) | 累计($) | 说明 |')
    lines.append(f'|---|---|---|---|---|---|---|---|---|')
    for r in rows_re:
        w, s, a, t30, t90, bb, fp, wf, cum = r
        note = ''
        if w == 1: note = '起始周'
        if w == s_wk:
            total_arrival = sr_use + in_transit
            note = f'⬇️ 到货共{total_arrival}件（在途{in_transit}+补货{sr_use}）'
            if wf > 0: note += ' ⚠️ 到货后仍收费'
        elif bb == '是' and wf > 0: note = '⚠️ 收费'
        elif bb == '是' and wf == 0 and a == 0:
            if w < s_wk: note = '🔥 断货（到货前断货）'
            else: note = '🔥 到货后仍断货（补货不足）'
        elif bb == '否' and w >= s_wk and t30 >= 28: note = '✅ 到货后BOTH≥28免收费'
        elif bb == '否' and t30 < 28 and t90 >= 28: note = 'T30<28但T90≥28豁免'
        lines.append(f'| W{w} | {s} | {a} | {t30} | {t90} | {bb} | ${fp:.2f} | ${wf:.2f} | ${cum:.2f} | {note} |')
    lines.append(f'')
    gap_week_re = None
    for r in rows_re[s_wk-1:]:
        if r[3] < 28 and r[4] < 28:
            gap_week_re = r[0]; break
    lines.append(f'**含在途+补货判定（仅检查到货后W{s_wk}起）：** {"❌ 到货后W"+str(gap_week_re)+"仍有BOTH<28" if gap_week_re else "✅ 到货后全程BOTH≥28，无缺口"} | 12周累计费用=${rows_re[-1][8]:.2f}')
    lines.append(f'')
    if need > 0:
        lines.append(f'**💡 最小免缺口新增补货量：{need}件**（二分查找结果，到货后12周内无BOTH<28）')
    else:
        lines.append(f'**💡 当前方案已无缺口，无需额外补货**')
    lines.append(f'')
    lines.append(f'---')
    lines.append(f'**关键规则：**')
    lines.append(f'1. **T90滚动公式**：新T90 = 旧T90 × 83/90 + 本周T30 × 7/90')
    lines.append(f'2. **收费触发**：仅当该周 BOTH T30<28 且 T90<28 时，按尺寸费率 × 周销量 收费')
    lines.append(f'3. **费率档位**：T30<14天→最高档 / 14-21天→中档 / 21-28天→最低档 / ≥28天→免费')
    lines.append(f'4. **断货≠无风险**：库存=0时费用=0（无货可卖），但BOTH<28条件仍成立；一旦恢复补货且BOTH<28未解除，费用重新产生')
    lines.append(f'5. **在途区别**：在途库存是已发运必到的货，"不操作"场景也应包含在途到货')

    return '\n'.join(lines)

# ===== 费用模拟渲染函数（Tab1 & Tab2 共用）=====
def _render_fee_sim(df_skus, key_prefix):
    """渲染费用模拟板块：批量对比 + 手动调整 + 单品测算 + 趋势图"""
    # 确保 logistics_modes 已初始化
    if 'logistics_modes' not in st.session_state:
        st.session_state.logistics_modes = {
            'slow_sea': {'days': 45, 'fee_per_unit': 0.30, 'label': '慢海'},
            'fast_sea': {'days': 25, 'fee_per_unit': 0.80, 'label': '快海'},
            'air': {'days': 10, 'fee_per_unit': 2.50, 'label': '空运'},
        }

    with st.expander("📖 计算规则速览", expanded=False):
        st.markdown("**BOTH<28则收费** | 费率按T30分档 | 在途到货自动计入库存 | 持续补货场景模拟不断货")

    if len(df_skus) > 0:
        slow_sea_days_batch = st.session_state.logistics_modes['slow_sea']['days']
        arrival_week_slow = min(12, max(1, int(slow_sea_days_batch / 7) + 1))

        st.info("💡 批量费用对比基于慢海补货方案（补货在途按慢海时效到达周计入）。")
        # 控销预警阈值输入（默认90%）
        if f'ct_slider_{key_prefix}' not in st.session_state:
            st.session_state[f'ct_slider_{key_prefix}'] = 0.9
        st.number_input("控销预警阈值（控销日均/原日销）", min_value=0.1, max_value=1.0,
            value=st.session_state[f'ct_slider_{key_prefix}'], step=0.05, key=f'ct_slider_{key_prefix}',
            format='%.2f', help=f"当前{st.session_state[f"ct_slider_{key_prefix}"]*100:.0f}%，当控销日均低于此比例时弹出预警")
        control_th = st.session_state[f'ct_slider_{key_prefix}']
        st.markdown("**📋 板块1：批量费用对比（按慢海方案）**")
        st.caption("基于各SKU当前库存，默认按慢海补货计算4种场景费用")
        batch = []
        for _, r in df_skus.iterrows():
            dr = float(r['日均销量']) if r['日均销量'] != '-' else 0
            stk = int(r['可用总库存'])
            t90v = float(r.get('_t90n', 0)) if r.get('_t90n', 0) else 0
            raw_sc = r['建议控销日均数量']
            sc = float(raw_sc) if raw_sc not in ('-', 0, '0') else dr
            raw_sr = r['保守补货']
            sr = int(raw_sr) if raw_sr not in ('-', 0, '0') else 0
            raw_safe = r['安全补货']
            safe_sr = int(raw_safe) if raw_safe not in ('-', 0, '0') else 0
            size_tier = r.get('尺寸分段', '') or ''
            if dr <= 0: continue
            log_info = logistics_by_sku.get(r['SKU'], {'in_transit_qty': 0})
            in_transit = log_info['in_transit_qty']
            s1 = _calc_fee_both(stk, dr, t90v, in_transit, arrival_week_slow, size_tier=size_tier)
            s2 = _calc_fee_both(stk, sc, t90v, in_transit, arrival_week_slow, size_tier=size_tier)
            s3 = _calc_fee_both(stk, dr, t90v, sr + in_transit, arrival_week_slow, size_tier=size_tier)
            s4 = _calc_fee_both(stk, sc, t90v, sr + in_transit, arrival_week_slow, size_tier=size_tier)
            fm = {'不操作': s1, '仅控销': s2, '仅新增补货': s3, '控销+补货': s4}
            best = min(fm, key=fm.get)
            batch.append({'SKU': r['SKU'], '产品名': r['产品名'], '负责人': r['负责人'],
                '库存': int(r['可用总库存']), '日销': dr, '保守补货': sr,
                '安全补货': safe_sr, '不操作': round(s1, 2),
                '仅控销': round(s2, 2), '控销日均': round(sc, 1),
                '仅新增补货': round(s3, 2),
                '控+补': round(s4, 2), '控销数量': round(sc * 28, 0),
                '推荐': best,
                '_stk': stk, '_size_tier': size_tier, '_in_transit': in_transit, '_t90v': t90v, '_sc_orig': sc})
        dfb = pd.DataFrame(batch)
        d1 = dfb[['SKU', '产品名', '负责人', '库存', '日销', '保守补货', '安全补货',
                  '不操作', '仅控销', '控销日均', '仅新增补货', '控+补', '控销数量', '推荐']].copy()
        d1['保守补货'] = d1['保守补货'].apply(lambda x: f"{x:.0f}件")
        d1['安全补货'] = d1['安全补货'].apply(lambda x: f"{x:.0f}件")
        d1['控销数量'] = d1['控销数量'].apply(lambda x: f"{x:.0f}件" if isinstance(x, (int, float)) else x)
        for c in ['不操作', '仅控销', '仅新增补货', '控+补']:
            d1[c] = d1[c].apply(lambda x: f"${x:.2f}")
        _st_df(d1, tab_id='red')
        # 控销力度预警：如果控销日均 < 日销×阈值，提示可能影响销售
        control_warnings = []
        for b in batch:
            dr_orig = b['日销']
            sc_val = b.get('_sc_orig', dr_orig)
            if sc_val < dr_orig * control_th and sc_val > 0:
                control_warnings.append(f"🔴 **{b['SKU']}**：控销日均{sc_val:.1f}件仅为原日销{dr_orig:.0f}件的{sc_val/dr_orig*100:.0f}%，低于阈值{control_th*100:.0f}%，力度过大可能影响销售转化")
        if control_warnings:
            for w in control_warnings[:5]:
                st.warning(w)
            st.caption(f"💡 控销日均建议不低于原日销的{control_th*100:.0f}%（当前阈值），否则可能严重影响产品排名和转化率。")

        st.divider()
        st.markdown("**📝 板块2：手动调整参数后重新计算**")
        st.caption("修改下方各SKU的控销日均数量/补货数量后查看重算结果")
        ed = dfb[['SKU', '产品名']].copy()

        def _get_control_default(sku):
            rr = df_skus[df_skus['SKU'] == sku]
            if len(rr) == 0: return 0.0
            rr = rr.iloc[0]
            if rr['建议控销日均数量'] != '-':
                return float(rr['建议控销日均数量'])
            if rr['日均销量'] != '-':
                return float(rr['日均销量'])
            return 0.0

        def _get_replenish_default(sku):
            rr = df_skus[df_skus['SKU'] == sku]
            if len(rr) == 0: return 0
            rr = rr.iloc[0]
            return int(rr['保守补货']) if rr['保守补货'] != '-' else 0

        ed['控销日均(改)'] = [_get_control_default(sku) for sku in ed['SKU']]
        ed['补货数量(改)'] = [_get_replenish_default(sku) for sku in ed['SKU']]
        default_arrival = date.today() + timedelta(days=45)
        ed['到货日期'] = [default_arrival for _ in ed['SKU']]
        ed = ed[['SKU', '产品名', '控销日均(改)', '补货数量(改)', '到货日期']]

        edited = st.data_editor(ed, use_container_width=True, hide_index=True,
            column_config={
                '控销日均(改)': st.column_config.NumberColumn('控销日均(件/天)', min_value=0, step=0.5),
                '补货数量(改)': st.column_config.NumberColumn('补货数量(件)', min_value=0, step=10),
                '到货日期': st.column_config.DateColumn('到货日期', format='YYYY-MM-DD', min_value=date.today()),
            })
        rec2 = []
        for _, row in edited.iterrows():
            orig = next(r for r in batch if r['SKU'] == row['SKU'])
            dr = orig['日销']; stk = orig['_stk']
            in_transit = orig.get('_in_transit', 0)
            size_tier = orig.get('_size_tier', '') or ''
            t90v = orig.get('_t90v', 0)
            ctl = float(row['控销日均(改)']) if row['控销日均(改)'] > 0 else dr
            rep = int(row['补货数量(改)'])
            arr_date = row['到货日期']
            if pd.notna(arr_date):
                days_to_arr = (arr_date - datetime.now().date()).days
                arr = max(1, min(12, int(days_to_arr / 7) + 1))
            else:
                arr = 2
            s2 = _calc_fee_both(stk, ctl, t90v, in_transit, arr, size_tier=size_tier) if arr else _calc_fee_both(stk, ctl, t90v, in_transit, 2, size_tier=size_tier)
            s3 = _calc_fee_both(stk, dr, t90v, rep + in_transit, arr, size_tier=size_tier)
            s4 = _calc_fee_both(stk, ctl, t90v, rep + in_transit, arr, size_tier=size_tier)
            fm = {'不操作': orig['不操作'], '仅控销': round(s2, 2), '仅新增补货': round(s3, 2), '控+补': round(s4, 2)}
            best = min(fm, key=fm.get)
            rec2.append({'SKU': row['SKU'], '产品名': orig['产品名'],
                '不操作': f"${orig['不操作']:.2f}", '仅控销': f"${s2:.2f}",
                '仅新增补货': f"${s3:.2f}", '控+补': f"${s4:.2f}", '推荐': best})
        st.markdown("**⬇ 调整后的计算结果**")
        st.dataframe(pd.DataFrame(rec2), use_container_width=True, hide_index=True)

        st.divider()
        st.markdown("**🎯 板块3：单SKU详细费用核算**")
        sel_sku = st.selectbox("选择SKU查看详情",
            df_skus.apply(lambda r: f"{r['SKU']} - {r['产品名']}", axis=1), key=f'fs_{key_prefix}')
        sel = df_skus[df_skus.apply(lambda r: f"{r['SKU']} - {r['产品名']}" == sel_sku, axis=1)].iloc[0]
        dr = float(sel['日均销量']) if sel['日均销量'] != '-' else 0
        stk = int(sel['可用总库存'])
        t90v_s3 = float(sel.get('_t90n', 0)) if sel.get('_t90n', 0) else 0
        sc = float(sel['建议控销日均数量']) if sel['建议控销日均数量'] != '-' else dr
        sr = int(sel['保守补货']) if sel['保守补货'] != '-' else 0
        size_tier_s3 = sel.get('尺寸分段', '') or ''
        log_info_s3 = logistics_by_sku.get(sel['SKU'], {'in_transit_qty': 0})
        in_transit_s3 = log_info_s3['in_transit_qty']
        avg_days_s3 = avg_transit_map.get(sel['SKU'], 45)
        arrival_week_s3 = min(12, max(1, int(avg_days_s3 / 7) + 1))

        st.markdown("**🚚 运费单价($/件)**")
        fr_cols = st.columns(3)
        fr_list = [('slow_sea', '🚢 慢海', 0.30), ('fast_sea', '⚡ 快海', 0.80), ('air', '✈️ 空运', 2.50)]
        for i, (mk, ml, md) in enumerate(fr_list):
            with fr_cols[i]:
                st.number_input(f'{ml}运费', value=float(st.session_state.logistics_modes[mk]['fee_per_unit']),
                    min_value=0.0, step=0.05, format='%.2f', key=f's3_rate_{mk}_{key_prefix}', label_visibility='collapsed')
                st.session_state.logistics_modes[mk]['fee_per_unit'] = st.session_state[f's3_rate_{mk}_{key_prefix}']

        c1, c2, c3 = st.columns(3)
        with c1: mc = st.number_input("控销日均", 0.0, value=sc if sc > 0 else dr, step=0.5, key=f'mc_{key_prefix}')
        with c2: mr = st.number_input("补货量", 0, value=sr, step=10, key=f'mr_{key_prefix}')
        with c3: aw = st.number_input("到达周", 1, 12, value=arrival_week_s3, step=1, key=f'aw_{key_prefix}')
        cr = mc if mc > 0 else dr
        w1, f1, cum1 = sim_weekly_t30_t90(stk, dr, t90v_s3, in_transit_s3, arrival_week_s3, size_tier=size_tier_s3)[:3]
        w2, f2, cum2 = sim_weekly_t30_t90(stk, cr, t90v_s3, in_transit_s3, arrival_week_s3, size_tier=size_tier_s3)[:3]
        w3, f3, cum3 = sim_weekly_t30_t90(stk, dr, t90v_s3, mr + in_transit_s3, aw, size_tier=size_tier_s3)[:3]
        w4, f4, cum4 = sim_weekly_t30_t90(stk, cr, t90v_s3, mr + in_transit_s3, aw, size_tier=size_tier_s3)[:3]
        tn = sum(f1)
        ca, cb, cc, cd = st.columns(4)
        with ca: st.markdown(f'<div style="background:#fef2f2;border-radius:10px;padding:12px"><h5 style="margin:0;color:#dc2626">❌ 不操作</h5><div style="font-size:18px;font-weight:700;color:#dc2626">${tn:,.0f}</div></div>', unsafe_allow_html=True)
        with cb: st.markdown(f'<div style="background:#f0fdf4;border-radius:10px;padding:12px"><h5 style="margin:0;color:#16a34a">📉 控销</h5><div style="font-size:18px;font-weight:700;color:#16a34a">${sum(f2):,.0f}</div><div style="font-size:11px">省${tn-sum(f2):,.0f}</div></div>', unsafe_allow_html=True)
        with cc: st.markdown(f'<div style="background:#eff6ff;border-radius:10px;padding:12px"><h5 style="margin:0;color:#2563eb">📦 仅新增补货</h5><div style="font-size:18px;font-weight:700;color:#2563eb">${sum(f3):,.0f}</div><div style="font-size:11px">省${tn-sum(f3):,.0f}</div></div>', unsafe_allow_html=True)
        with cd: st.markdown(f'<div style="background:#fefce8;border-radius:10px;padding:12px"><h5 style="margin:0;color:#ca8a04">🎯 控销+新增补货</h5><div style="font-size:18px;font-weight:700;color:#ca8a04">${sum(f4):,.0f}</div><div style="font-size:11px">省${tn-sum(f4):,.0f}</div></div>', unsafe_allow_html=True)
        mw = 12
        for i in range(11, -1, -1):
            if f1[i] > 0 or f2[i] > 0 or f3[i] > 0 or f4[i] > 0: mw = i + 1; break
        fig = go.Figure()
        for lb, d, cl in [('不操作', f1, '#ef4444'), ('控销', f2, '#22c55e'), ('仅新增补货', f3, '#3b82f6'), ('控销+新增补货', f4, '#eab308')]:
            fig.add_trace(go.Bar(name=lb, x=[f'W{i+1}' for i in range(mw)], y=d[:mw], marker_color=cl))
        fig.update_layout(title=f'{sel["SKU"]} 周费用', barmode='group', height=280, margin=dict(l=20, r=20, t=30, b=20))
        st.plotly_chart(fig, use_container_width=True)
        det = []
        for i in range(mw):
            det.append({'周': f'W{i+1}', '不操作': f'${f1[i]:.2f}', '累计1': f'${cum1[i]:.2f}',
                '控销': f'${f2[i]:.2f}', '累计2': f'${cum2[i]:.2f}',
                '仅新增补货': f'${f3[i]:.2f}', '累计3': f'${cum3[i]:.2f}',
                '控销+新增补货': f'${f4[i]:.2f}', '累计4': f'${cum4[i]:.2f}'})
        st.dataframe(pd.DataFrame(det), use_container_width=True, hide_index=True)
        st.info("💡 费率根据尺寸分段自动匹配：Small Standard $0.89/$0.63/$0.32 | Large Standard $0.97/$0.70/$0.36 | Small Oversize $1.85/$1.02/$0.51 | Large Oversize $2.09/$1.15/$0.57")
    else:
        st.info("当前筛选下无需要模拟的SKU")

# ===== 准备Tier2子集 =====
df_tier2_worsening = df_tier2[df_tier2['_恶化']].copy()
df_tier2_improving = df_tier2[~df_tier2['_恶化']].copy()

# ===== 清仓产品排最后（即将恶化/即将改善/前瞻预警三个tab共用） =====
def _sort_clearance_last(df_sku):
    """非清仓产品在前，清仓产品排最后，保持原有相对顺序"""
    if len(df_sku) == 0 or '清仓' not in df_sku.columns:
        return df_sku
    df_sku = df_sku.copy()
    df_sku['_清仓'] = (df_sku['清仓'] == '是').astype(int)
    df_sku = df_sku.sort_values('_清仓', kind='stable').drop(columns=['_清仓'])
    return df_sku

df_tier2_worsening = _sort_clearance_last(df_tier2_worsening)
df_tier2_improving = _sort_clearance_last(df_tier2_improving)

# ===== 在途物流追踪渲染函数（每个Tab内可独立调用）=====
def _render_in_transit_tracking(df_skus, label='风险'):
    """渲染在途物流追踪，只显示df_skus中的SKU"""
    if len(logistics_data) == 0:
        st.caption("📌 物流追踪数据暂未上传")
        return
    skus_in_df = list(df_skus['SKU'].unique()) if len(df_skus) > 0 else []
    skus_with_log = [s for s in skus_in_df if s in logistics_by_sku and logistics_by_sku[s]['in_transit_qty'] > 0]
    skus_no_log = [s for s in skus_in_df if s not in skus_with_log]
    
    if skus_with_log:
        st.markdown(f"**✅ 有在途物流的{label}SKU（{len(skus_with_log)}个）**")
        log_display = []
        for sku in skus_with_log:
            r = df_skus[df_skus['SKU'] == sku].iloc[0]
            batches = logistics_by_sku.get(sku, {'shipments': []})['shipments']
            today = datetime.now()
            future_batches = []
            for b in batches:
                d_str = b[1] if len(b) > 1 and b[1] is not None and str(b[1]).lower() != 'none' else ''
                qty = b[0]
                try:
                    if d_str and '-' in d_str:
                        d = datetime.strptime(d_str[:10], '%Y-%m-%d')
                        if d >= today:
                            future_batches.append((b, d_str[:10]))
                    else:
                        # 无日期视为未来批次
                        future_batches.append((b, d_str or '日期未知'))
                except:
                    future_batches.append((b, d_str or '日期未知'))
            batch_cols = {}
            batch_idx = 0
            for b, d_display in future_batches:
                qty = b[0]
                if qty <= 0:
                    continue
                batch_idx += 1
                batch_cols[f'批次{batch_idx}'] = f"{d_display}({qty}件)"
            row_data = {'SKU': sku, '产品名': r.get('产品名', ''), '物流在途': logistics_by_sku[sku]['in_transit_qty']}
            row_data.update(batch_cols)
            log_display.append(row_data)
        if log_display:
            st.dataframe(pd.DataFrame(log_display), use_container_width=True, hide_index=True)
    if skus_no_log:
        st.markdown(f"**⚠️ 需安排补货的{label}SKU（无在途，{len(skus_no_log)}个）** - 需下达新增补货订单")
        no_log_df = df_skus[df_skus['SKU'].isin(skus_no_log)]
        st.dataframe(no_log_df[['SKU', '产品名', '可售库存', '转运中', '估算供货天数']], use_container_width=True, hide_index=True)
    if not skus_with_log and not skus_no_log:
        st.caption("当前无相关SKU")

# ===== 4个大Tab =====
if 'logistics_modes' not in st.session_state:
    st.session_state.logistics_modes = {
        'slow_sea': {'days': 45, 'fee_per_unit': 0.30, 'label': '慢海'},
        'fast_sea': {'days': 25, 'fee_per_unit': 0.80, 'label': '快海'},
        'air': {'days': 10, 'fee_per_unit': 2.50, 'label': '空运'},
    }

tab1, tab2, tab3, tab4 = st.tabs([
    f"🔴 收费中 ({len(df_tier1)})",
    f"🟠 即将恶化 ({len(df_tier2_worsening)})",
    f"🟢 即将改善 ({len(df_tier2_improving)})",
    f"🔮 前瞻预警 ({len(df_tier3)})",
])

with tab1:
    if len(df_tier1) > 0:
        st.markdown("**📋 每周收费明细**")
        slow_sea_days_batch = st.session_state.logistics_modes['slow_sea']['days']
        arrival_week_slow = min(12, max(1, int(slow_sea_days_batch / 7) + 1))
        weekly_data = []
        for _, r in df_tier1.iterrows():
            dr = float(r['日均销量']) if r['日均销量'] != '-' else 0
            stk = int(r['可用总库存'])
            t90v_t1w = float(r.get('_t90n', 0)) if r.get('_t90n', 0) else 0
            sr = int(r['保守补货']) if r['保守补货'] != '-' else 0
            size_tier = r.get('尺寸分段', '') or ''
            if dr <= 0: continue
            log_info = logistics_by_sku.get(r['SKU'], {'in_transit_qty': 0})
            in_transit = log_info['in_transit_qty']
            avg_days = avg_transit_map.get(r['SKU'], 45)
            arrival_week = min(12, max(1, int(avg_days / 7) + 1))
            weeks, fees, cum = sim_weekly_t30_t90(stk, dr, t90v_t1w, in_transit, arrival_week, size_tier=size_tier)[:3]
            stop_week = 12
            for w in range(11, -1, -1):
                if w > 0 and cum[w] > cum[w-1]:
                    stop_week = w + 1
                    break
                elif w == 0 and cum[0] > 0:
                    stop_week = 1
                    break
            weekly_data.append({
                'SKU': r['SKU'], '产品名': r['产品名'],
                '周费用明细': ', '.join([f'W{w+1}=${fees[w]:.2f}' for w in range(12) if fees[w] > 0]),
                '累计费用': f'${cum[-1]:.2f}',
                '预计停止周': f'W{stop_week}' if stop_week < 12 else '>12周',
                '保守补货': sr,
            })
        if weekly_data:
            df_w = pd.DataFrame(weekly_data)
            _st_df(df_w, tab_id='red')
        st.divider()
        st.markdown("**📊 不操作 vs 含在途和补货 费用对比**")
        st.caption("「不操作」= 现有库存+在途必到，不新下单；「含在途和补货」= 在途必到 + 新增慢海补货（需补量按到货后免缺口计算）")
        compare_data = []
        slow_d_t1 = st.session_state.logistics_modes['slow_sea']['days']
        arr_wk_t1 = min(12, max(1, int(slow_d_t1 / 7) + 1))
        for _, r in df_tier1.iterrows():
            dr = float(r['日均销量']) if r['日均销量'] != '-' else 0
            stk = int(r['可用总库存'])
            size_tier = r.get('尺寸分段', '') or ''
            if dr <= 0: continue
            log_info = logistics_by_sku.get(r['SKU'], {'in_transit_qty': 0})
            in_transit = log_info['in_transit_qty']
            t90v_t1 = r['_t90n'] if '_t90n' in r.index else 0
            # 不操作（在途必到，不补新货）
            _, _, cum_no, _, _, ok_no = sim_weekly_t30_t90(stk, dr, t90v_t1, in_transit, arr_wk_t1, size_tier=size_tier, gap_from_week=1)
            # 含在途和补货
            need_t1 = calc_min_replenish_to_cover(stk, dr, t90v_t1, in_transit, arr_wk_t1, size_tier=size_tier)
            _, _, cum_re, _, _, ok_re = sim_weekly_t30_t90(stk, dr, t90v_t1, need_t1 + in_transit, arr_wk_t1, size_tier=size_tier, gap_from_week=arr_wk_t1)
            compare_data.append({
                'SKU': r['SKU'], '产品名': r['产品名'],
                '不操作费用': round(cum_no[-1], 0),
                '含在途和补货费用': round(cum_re[-1], 0),
                '费用差额': round(cum_no[-1] - cum_re[-1], 0),
                '需新增补货(件)': need_t1,
                '在途(件)': in_transit,
                '不操作缺口': '❌ 有' if not ok_no else '✅ 无',
                '含在途+补货后缺口': '❌ 有' if not ok_re else '✅ 无',
            })
        if compare_data:
            df_comp = pd.DataFrame(compare_data)

            def _fmt_fee(v, gap):
                if isinstance(v, (int, float)) and v == 0 and '❌' in str(gap):
                    return "$0（断货）"
                return f"${v:.2f}" if isinstance(v, (int, float)) else v

            df_comp['不操作费用'] = df_comp.apply(
                lambda r: _fmt_fee(r['不操作费用'], r['不操作缺口']), axis=1)
            df_comp['含在途和补货费用'] = df_comp.apply(
                lambda r: _fmt_fee(r['含在途和补货费用'], r['含在途+补货后缺口']), axis=1)
            df_comp['费用差额'] = df_comp['费用差额'].apply(
                lambda x: f"${x:.2f}" if isinstance(x, (int, float)) else x)
            _st_df(df_comp, tab_id='red')
            st.caption("💡 **费用相同的原因**：如果不操作就已断货（库存=0），后续费用=0；含在途和补货到货后若BOTH≥28则后续费用也=0，两者费用相近不代表无需补货。关键看**含在途+补货后缺口**列。")
        with st.expander("📖 案例：每周滚动测算明细（收费中）", expanded=False):
            if len(df_tier1) > 0:
                st.markdown(_render_calc_detail(df_tier1.iloc[0], logistics_by_sku, avg_transit_map))
            else:
                st.caption("无可展示的示例")
        with st.expander("🚚 在途物流追踪", expanded=False):
            _render_in_transit_tracking(df_tier1, '收费中')
        st.divider()
        st.markdown("**📋 多方案费用模拟（含控销/补货/组合方案）**")
        st.caption("💡 此板块用于对比「不操作」「仅控销」「仅补货」「控销+补货」四种策略的模拟费用，辅助选择最优方案。下方「板块1」为批量默认对比；「板块2」可手动调参重算；「板块3」为单SKU详细核算。")
        _render_fee_sim(df_tier1, 't1')
    else:
        st.success("✅ 当前筛选下无收费SKU")

with tab2:
    if len(df_tier2_worsening) > 0:
        st.markdown("**🔴 高风险SKU（T30<28, T90\u226528）- 分层决策**")
        clr_map2 = dict(zip(df_tier2_worsening['SKU'], df_tier2_worsening['清仓']))

        st.markdown("### 🚚 物流时效 & 运费设置")
        st.caption("时效各SKU统一，运费按产品在下方漏斗中逐个填入")
        t2_cols = st.columns(3)
        t2_keys = ['slow_sea', 'fast_sea', 'air']
        t2_labels = ['🚢 慢海时效(天)', '⚡ 快海时效(天)', '✈️ 空运时效(天)']
        for i, (mk, ml) in enumerate(zip(t2_keys, t2_labels)):
            with t2_cols[i]:
                st.markdown(f"**{ml}**")
                d = st.number_input(
                    f't2_transit_{mk}', value=st.session_state.logistics_modes[mk]['days'],
                    min_value=1, max_value=120, step=1, key=f't2_transit_{mk}',
                    label_visibility='collapsed',
                )
                st.session_state.logistics_modes[mk]['days'] = d

        s_days = st.session_state.logistics_modes['slow_sea']['days']
        f_days = st.session_state.logistics_modes['fast_sea']['days']
        a_days = st.session_state.logistics_modes['air']['days']
        s_wk = min(12, max(1, int(s_days / 7) + 1))
        f_wk = min(12, max(1, int(f_days / 7) + 1))
        a_wk = min(12, max(1, int(a_days / 7) + 1))

        WEEKLY_FEE_RATE = 0.50

        layer1_rows = []
        for _, r in df_tier2_worsening.iterrows():
            dr = float(r['日均销量']) if r['日均销量'] != '-' else 0
            stk = int(r['可用总库存'])
            sr = int(r['保守补货']) if r['保守补货'] != '-' else 0
            size_tier = r.get('尺寸分段', '') or ''
            if dr <= 0: continue
            log_info = logistics_by_sku.get(r['SKU'], {'in_transit_qty': 0})
            in_transit = log_info['in_transit_qty']
            t30v = r['_t30n']
            t90v = r['_t90n']

            w_n, fee_n, cum_n, t30_n, t90_n, ok_n = sim_weekly_t30_t90(stk, dr, t90v, in_transit, s_wk, size_tier=size_tier, gap_from_week=1)
            w_s, fee_s, cum_s, t30_s, t90_s, ok_s = sim_weekly_t30_t90(stk, dr, t90v, sr + in_transit, s_wk, size_tier=size_tier, gap_from_week=s_wk)

            nothing_fee = round(cum_n[-1], 0)
            replenish_fee = round(cum_s[-1], 0)
            has_gap = not ok_s

            # 计算跌破BOTH<28的周数
            breach_n = None
            for wi in range(12):
                if t30_n[wi] < 28 and t90_n[wi] < 28:
                    breach_n = wi + 1
                    break
            breach_s = None
            for wi in range(s_wk - 1, 12):
                if t30_s[wi] < 28 and t90_s[wi] < 28:
                    breach_s = wi + 1
                    break
            if breach_n:
                breach_display = f'W{breach_n}'
            else:
                breach_display = '全程≥28'
            if breach_s:
                breach_display += f' / W{breach_s}'
            else:
                breach_display += ' / 无缺口'

            if has_gap:
                min_rep = calc_min_replenish_to_cover(stk, dr, t90v, in_transit, s_wk, size_tier=size_tier)
                sr_display = f'需{min_rep}件'
            else:
                min_rep = 0
                sr_display = '无需补货'

            gap_parts = [f'初始T30={t30v}, T90={t90v}']
            for wi in range(12):
                if t30_n[wi] < 28 and t90_n[wi] < 28:
                    gap_parts.append(f'不操作->W{wi+1}跌破BOTH<28(T30={t30_n[wi]},T90={t90_n[wi]})')
                    break
            else:
                gap_parts.append('不操作->全程BOTH>=28')
            for wi in range(s_wk - 1, 12):
                if t30_s[wi] < 28 and t90_s[wi] < 28:
                    gap_parts.append(f'含在途+补货(到货{s_wk}周起)->W{wi+1}跌破BOTH<28(T30={t30_s[wi]},T90={t90_s[wi]})')
                    break
                elif t30_s[wi] >= 28 or t90_s[wi] >= 28:
                    if wi == 11:
                        gap_parts.append(f'含在途+补货(到货{s_wk}周起)->全程BOTH>=28')
            gap_detail = '；'.join(gap_parts)

            layer1_rows.append({
                'SKU': r['SKU'], '产品名': r['产品名'], '清仓': r.get('清仓', ''),
                '需新增补货(件)': sr_display,
                '不操作费用': nothing_fee,
                '跌破基准线时间': breach_display,
                '新增补货费用': replenish_fee,
                '不操作缺口': '❌ 有' if not ok_n else '✅ 无',
                '含在途+补货后': '❌ 缺口' if has_gap else '✅ 无缺口',
                '缺口分析': gap_detail,
                '_dr': dr, '_stk': stk, '_sr': sr, '_size': size_tier,
                '_in_transit': in_transit, '_t30': t30v, '_t90': t90v,
                '_t30_s': t30_s, '_t90_s': t90_s, '_min_rep': min_rep,
            })

        # ===== 第一层：慢海测算 =====
        st.markdown(f'---\n### 第一层：🚢 慢海测算')
        st.caption('自动计算，无需输入。每周滚动计算T30和T90，仅当BOTH<28天时收费。')
        if layer1_rows:
            df_l1 = pd.DataFrame(layer1_rows)

            def _fmt_l1(v, gap):
                if isinstance(v, (int, float)) and v == 0 and '❌' in str(gap):
                    return "$0（断货）"
                return f"${v:.2f}" if isinstance(v, (int, float)) else v

            df_l1['不操作费用'] = df_l1.apply(
                lambda r: _fmt_l1(r['不操作费用'], r['不操作缺口']), axis=1)
            df_l1['新增补货费用'] = df_l1.apply(
                lambda r: _fmt_l1(r['新增补货费用'], r['含在途+补货后']), axis=1)
            # ❌排前✅排后（按含在途+补货后是否仍有缺口排序）
            df_l1['_sort'] = df_l1['含在途+补货后'].apply(lambda x: 0 if '❌' in str(x) else 1)
            df_l1 = df_l1.sort_values('_sort')
            df_l1['清仓'] = df_l1['SKU'].map(clr_map2).fillna('')

            def c_l1(v):
                if '无缺口' in str(v): return 'color: #16a34a; font-weight: 700'
                if '仍有' in str(v): return 'color: #dc2626; font-weight: 700'
                return ''
            _st_df(df_l1[['SKU','产品名','清仓','需新增补货(件)','不操作费用','跌破基准线时间','新增补货费用','不操作缺口','含在途+补货后','缺口分析']],
                  color_col='含在途+补货后', color_fn=c_l1, tab_id='orange')
        else:
            st.success("✅ 无任何需要慢海补货评估的产品")

        # ===== 第二层：快海测算（始终显示） =====
        st.markdown(f'---\n### 第二层：⚡ 快海测算')
        layer1_fail = [r for r in layer1_rows if '❌' in str(r['含在途+补货后'])] if layer1_rows else []
        l2_results = []
        l2_still_fail = []
        if layer1_fail:
            st.caption(f'以下{len(layer1_fail)}个产品慢海仍有缺口，评估快海是否更优。')

            df_l2_edit = pd.DataFrame([{
                'SKU': r['SKU'], '产品名': r['产品名'],
                '需新增补货(件)': r['_min_rep'] if r['_min_rep'] > 0 else (r['_sr'] if r['_sr'] > 0 else 0),
                '慢海运费($/件)': st.session_state.logistics_modes['slow_sea']['fee_per_unit'],
                '快海运费($/件)': st.session_state.logistics_modes['fast_sea']['fee_per_unit'],
            } for r in layer1_fail])

            edited_l2 = st.data_editor(df_l2_edit, use_container_width=True, hide_index=True,
                column_config={
                    '需新增补货(件)': st.column_config.NumberColumn('需新增补货(件)', format="%d"),
                    '慢海运费($/件)': st.column_config.NumberColumn('慢海运费($/件)', min_value=0.0, step=0.05, format='$%.2f'),
                    '快海运费($/件)': st.column_config.NumberColumn('快海运费($/件)', min_value=0.0, step=0.05, format='$%.2f'),
                })

            for _, erow in edited_l2.iterrows():
                orig = next(r for r in layer1_fail if r['SKU'] == erow['SKU'])
                dr, stk = orig['_dr'], orig['_stk']
                sr = int(erow['需新增补货(件)']) if erow['需新增补货(件)'] > 0 else 0
                size_tier, in_transit = orig['_size'], orig['_in_transit']
                t90_init_l2 = orig['_t90']
                s_fee_input = float(erow['慢海运费($/件)'])
                f_fee_input = float(erow['快海运费($/件)'])

                _, _, cum_s_l2, _, _, ok_s_l2 = sim_weekly_t30_t90(stk, dr, t90_init_l2, sr + in_transit, s_wk, size_tier=size_tier, gap_from_week=s_wk)
                _, _, cum_f_l2, _, _, ok_f_l2 = sim_weekly_t30_t90(stk, dr, t90_init_l2, sr + in_transit, f_wk, size_tier=size_tier, gap_from_week=f_wk)
                s_gap_fee = cum_s_l2[-1]
                f_gap_fee = cum_f_l2[-1]

                extra_shipping = round(sr * (f_fee_input - s_fee_input), 0) if sr > 0 else 0
                fee_saved = round(s_gap_fee - f_gap_fee, 0)
                net_saving = round(fee_saved - extra_shipping, 0)
                fast_still_gap = not ok_f_l2

                l2_results.append({
                    'SKU': erow['SKU'], '产品名': erow['产品名'],
                    '需新增补货(件)': sr,
                    '慢海低库存费': round(s_gap_fee, 0),
                    '快海低库存费': round(f_gap_fee, 0),
                    '快海额外运费': extra_shipping,
                    '节省低库存费': fee_saved,
                    '净节省': net_saving,
                    '推荐': '快海更优' if net_saving > 0 else '慢海更省钱',
                    '缺口': '仍有' if fast_still_gap else '已覆盖',
                    '_s_gap': s_gap_fee, '_f_gap': f_gap_fee,
                })
                if fast_still_gap:
                    l2_still_fail.append(erow)

            if l2_results:
                df_l2 = pd.DataFrame(l2_results)
                df_l2['清仓'] = df_l2['SKU'].map(clr_map2).fillna('')
                def c_l2(v):
                    if '更优' in str(v) or '已覆盖' in str(v): return 'color: #16a34a; font-weight: 700'
                    if '省钱' in str(v) or '仍有' in str(v): return 'color: #e67e22; font-weight: 600'
                    return ''
                st.markdown('**快海 vs 慢海 对比结果**')
                _st_df(df_l2[['SKU','产品名','清仓','需新增补货(件)','慢海低库存费','快海低库存费','快海额外运费','节省低库存费','净节省','推荐','缺口']],
                      color_col=['推荐','缺口'], color_fn=c_l2, tab_id='orange')
        else:
            st.success("✅ 无任何需要快海补货的产品（慢海已覆盖全部缺口）")

        # ===== 第三层：空运测算（始终显示） =====
        st.markdown(f'---\n### 第三层：✈️ 空运测算')
        if l2_still_fail:
            st.caption(f'以下{len(l2_still_fail)}个产品快海仍有缺口，评估空运是否更优。')
            df_l3_edit = pd.DataFrame([{
                'SKU': erow['SKU'], '产品名': erow['产品名'],
                '需新增补货(件)': next(r['_sr'] for r in layer1_fail if r['SKU'] == erow['SKU']),
                '空运运费($/件)': st.session_state.logistics_modes['air']['fee_per_unit'],
            } for erow in l2_still_fail])

            edited_l3 = st.data_editor(df_l3_edit, use_container_width=True, hide_index=True,
                column_config={
                    '需新增补货(件)': st.column_config.NumberColumn('需新增补货(件)', format="%d"),
                    '空运运费($/件)': st.column_config.NumberColumn('空运运费($/件)', min_value=0.0, step=0.05, format='$%.2f'),
                })

            l3_results = []
            for _, erow3 in edited_l3.iterrows():
                orig = next(r for r in layer1_fail if r['SKU'] == erow3['SKU'])
                dr, stk = orig['_dr'], orig['_stk']
                sr = int(erow3['需新增补货(件)']) if erow3['需新增补货(件)'] > 0 else 0
                size_tier, in_transit = orig['_size'], orig['_in_transit']
                t90_init_l3 = orig['_t90']
                l2_match = next(r for r in l2_results if r['SKU'] == erow3['SKU'])

                a_fee_input = float(erow3['空运运费($/件)'])
                _, _, cum_a_l3, _, _, _ = sim_weekly_t30_t90(stk, dr, t90_init_l3, sr + in_transit, a_wk, size_tier=size_tier, gap_from_week=a_wk)
                a_gap_fee = cum_a_l3[-1]

                s_cost = l2_match['_s_gap']
                f_cost = l2_match['_f_gap']
                s_fee_rate_l3 = st.session_state.logistics_modes['slow_sea']['fee_per_unit']
                a_extra = round(sr * (a_fee_input - s_fee_rate_l3), 0) if sr > 0 else 0
                a_total = round(a_gap_fee + a_extra, 0)

                costs = {'慢海': round(s_cost, 0), '快海': round(f_cost, 0), '空运': a_total}
                best = min(costs, key=costs.get)
                l3_results.append({
                    'SKU': erow3['SKU'], '产品名': erow3['产品名'],
                    '需新增补货(件)': sr, '慢海总成本': round(s_cost, 0),
                    '快海总成本': round(f_cost, 0), '空运总成本': a_total, '推荐方案': best,
                })

            if l3_results:
                df_l3 = pd.DataFrame(l3_results)
                df_l3['清仓'] = df_l3['SKU'].map(clr_map2).fillna('')
                def c_l3(v):
                    if '空运' in str(v): return 'color: #2563eb; font-weight: 700'
                    if '快海' in str(v): return 'color: #e67e22; font-weight: 600'
                    if '慢海' in str(v): return 'color: #16a34a; font-weight: 600'
                    return ''
                _st_df(df_l3, color_col='推荐方案', color_fn=c_l3, tab_id='orange')
        else:
            st.success("✅ 无任何需要空运补货的产品（快海已覆盖全部缺口）")

        # ===== 最终结论汇总表 =====
        st.markdown(f'---\n### 📋 最终推荐方案汇总')
        st.caption('三层漏斗综合结果：慢海覆盖→快海评估→空运评估，展示各SKU的最终推荐方案')
        processed_skus = set()
        conclusion = []
        # 第三层：空运推荐
        for l3 in l3_results:
            conclusion.append({
                'SKU': l3['SKU'], '产品名': l3['产品名'],
                '推荐补货方案': l3['推荐方案'],
                '补货数量': f"{l3['需新增补货(件)']}件" if l3['需新增补货(件)'] > 0 else '无需补货',
                '说明': f'空运评估结果：推荐{l3["推荐方案"]}'
            })
            processed_skus.add(l3['SKU'])
        # 第二层：快海推荐
        for l2 in l2_results:
            if l2['SKU'] in processed_skus:
                continue
            conclusion.append({
                'SKU': l2['SKU'], '产品名': l2['产品名'],
                '推荐补货方案': '⚡快海' if '更优' in str(l2['推荐']) else '🚢慢海',
                '补货数量': f"{l2['需新增补货(件)']}件" if l2['需新增补货(件)'] > 0 else '无需补货',
                '说明': l2['推荐']
            })
            processed_skus.add(l2['SKU'])
        # 第一层：慢海覆盖
        for l1 in layer1_rows:
            if l1['SKU'] in processed_skus:
                continue
            is_covered = '无缺口' in str(l1['含在途+补货后'])
            conclusion.append({
                'SKU': l1['SKU'], '产品名': l1['产品名'],
                '推荐补货方案': '✅ 慢海覆盖' if is_covered else '⚠️ 仍有缺口',
                '补货数量': l1['需新增补货(件)'],
                '说明': '慢海已覆盖全部BOTH<28缺口，无需升级物流' if is_covered else str(l1['缺口分析'])[:80] + '…'
            })
        if conclusion:
            df_conc = pd.DataFrame(conclusion)
            df_conc['清仓'] = df_conc['SKU'].map(clr_map2).fillna('')
            def c_conc(v):
                if '覆盖' in str(v) or '慢海' in str(v): return 'color: #16a34a; font-weight: 700'
                if '快海' in str(v) or '⚡' in str(v): return 'color: #2563eb; font-weight: 600'
                if '空运' in str(v) or '✈️' in str(v): return 'color: #e67e22; font-weight: 600'
                if '仍有' in str(v) or '缺口' in str(v): return 'color: #dc2626; font-weight: 700'
                return ''
            _st_df(df_conc, color_col='推荐补货方案', color_fn=c_conc, tab_id='orange')

        # ===== 案例 & 追踪 & 费用模拟 =====
        with st.expander("案例：每周滚动测算明细（即将恶化）", expanded=False):
            if len(df_tier2_worsening) > 0:
                st.markdown(_render_calc_detail(df_tier2_worsening.iloc[0], logistics_by_sku, avg_transit_map))
        with st.expander("🚚 在途物流追踪", expanded=False):
            _render_in_transit_tracking(df_tier2_worsening, '即将恶化')
        with st.expander("📋 多方案费用模拟", expanded=False):
            st.caption("💡 对比「不操作」「仅控销」「仅补货」「控销+补货」四种策略的模拟费用")
            _render_fee_sim(df_tier2_worsening, 't2w')
    else:
        st.success("当前筛选下无高风险SKU")

with tab3:
    if len(df_tier2_improving) > 0:
        st.markdown("**改善中SKU**")
        _st_df(fmt_table(df_tier2_improving, ['T30供货天数', 'T90供货天数']), tab_id='green')
        st.markdown("---\n**监控项**")
        for _, r in df_tier2_improving.iterrows():
            sku = r['SKU']; t30 = r['_t30n']; t90 = r['_t90n']
            log_info = logistics_by_sku.get(sku, {'shipments': []})
            has_gap = True
            if log_info['shipments']:
                for s in log_info['shipments']:
                    d_str = s[1]; qty = s[0]
                    if not d_str or d_str == '-': continue
                    try:
                        d = datetime.strptime(d_str[:10], '%Y-%m-%d')
                        if 0 <= (d - datetime.now()).days <= t30: has_gap = False
                    except: pass
            alerts = []
            if t30 < 32: alerts.append('T30接近28需关注')
            if has_gap: alerts.append('到货前有空窗期')
            st.markdown(f"**{r['产品名']}**：{' | '.join(alerts) if alerts else '正常'}")
        with st.expander("案例", expanded=False):
            if len(df_tier2_improving) > 0:
                st.markdown(_render_calc_detail(df_tier2_improving.iloc[0], logistics_by_sku, avg_transit_map))
        with st.expander("🚚 在途物流追踪", expanded=False):
            _render_in_transit_tracking(df_tier2_improving, '即将改善')
    else:
        st.success("当前筛选下无改善中SKU")

with tab4:
    if len(df_tier3) > 0:
        st.markdown("**前瞻预警 - 每周T30滚动倒计时**")
        st.caption('模拟不操作时第几周BOTH<28，倒推最晚到货周。')
        slow_days = st.session_state.logistics_modes['slow_sea']['days']
        slow_weeks = round(slow_days / 7)
        s_wk_t4 = min(12, max(1, int(slow_days / 7) + 1))
        data_t4 = []
        for _, r in df_tier3.iterrows():
            t30 = r['_t30n']; t90v = r['_t90n']
            dr = float(r['日均销量']) if r['日均销量'] != '-' else 0
            stk = int(r['可用总库存'])
            size_tier = r.get('尺寸分段', '') or ''
            if dr <= 0: continue
            in_transit = logistics_by_sku.get(r['SKU'], {'in_transit_qty': 0})['in_transit_qty']
            _, _, _, t30_n, t90_n, ok_n = sim_weekly_t30_t90(stk, dr, t90v, in_transit, s_wk_t4, size_tier=size_tier, gap_from_week=1)
            gap_week = None
            for wi in range(12):
                if t30_n[wi] < 28 and t90_n[wi] < 28: gap_week = wi + 1; break
            deadline_week = gap_week if gap_week else 12
            if gap_week is None: 
                status_t4 = '✅ 在途保障无缺口'
                detail_t4 = f'在途{in_transit}件到货后T30保持≥28，无需补货'
            elif slow_weeks < deadline_week: 
                status_t4 = '✅ 慢海来得及'
                detail_t4 = f'当前T30={t30}天，日均销{dr}件，预计W{gap_week}起BOTH<28；慢海{slow_days}天需{slow_weeks}周到，可在W{deadline_week}到货前到达'
            elif slow_weeks == deadline_week: 
                status_t4 = '⚠️ 慢海仅刚好赶上'
                detail_t4 = f'当前T30={t30}天，日均销{dr}件，最晚W{deadline_week}到货刚好是缺口周，慢海{slow_days}天刚好此周到货'
            else: 
                status_t4 = '❌ 慢海来不及'
                detail_t4 = f'当前T30={t30}天，日均销{dr}件→库存仅够~{t30}天；预计W{gap_week}起BOTH<28；最晚需W{deadline_week}前到货，但慢海需{slow_weeks}周(W{slow_weeks})才到，来不及'
            min_rep_t4 = 0
            if gap_week: min_rep_t4 = calc_min_replenish_to_cover(stk, dr, t90v, in_transit, deadline_week, size_tier=size_tier)
            rep_disp = f'需补{min_rep_t4}件' if min_rep_t4 > 0 else ('无需补货' if gap_week is None else '需补货')
            if r.get('清仓', '') == '是':
                detail_t4 = '[清仓产品] ' + detail_t4
            data_t4.append({'SKU': r['SKU'], '产品名': r['产品名'], '清仓': r.get('清仓', ''),
                'T30当前': t30,
                '缺口周': f'W{gap_week}' if gap_week else '无', '最晚到货周': f'W{deadline_week}' if gap_week else '-',
                '当前在途': in_transit, '慢海到货需': f'W{slow_weeks}', '免缺口需补': rep_disp, '状态': status_t4,
                '测算说明': detail_t4})
        df_t4 = pd.DataFrame(data_t4)
        # 排序：清仓产品整体排最后；非清仓内 按 ❌来不及→⚠️刚好→✅来得及→✅无缺口
        sort_order = {'❌ 慢海来不及': 0, '⚠️ 慢海仅刚好赶上': 1, '✅ 慢海来得及': 2, '✅ 在途保障无缺口': 3}
        df_t4['_sort'] = df_t4['状态'].map(sort_order).fillna(99)
        df_t4['_清仓'] = (df_t4['清仓'] == '是').astype(int)
        df_t4 = df_t4.sort_values(['_清仓', '_sort'], kind='stable').drop(columns=['_sort', '_清仓'])
        def color_t4(v):
            if '无缺口' in str(v): return 'color: #16a34a; font-weight: 700'
            if '来得' in str(v): return 'color: #e67e22; font-weight: 700'
            if '刚好' in str(v): return 'color: #e67e22; font-weight: 700'
            if '来不及' in str(v): return 'color: #dc2626; font-weight: 700'
            return ''
        _st_df(df_t4, color_col='状态', color_fn=color_t4, tab_id='blue')
        with st.expander("案例", expanded=False):
            if len(df_tier3) > 0: st.markdown(_render_calc_detail(df_tier3.iloc[0], logistics_by_sku, avg_transit_map))
        with st.expander("🚚 在途物流追踪", expanded=False):
            _render_in_transit_tracking(df_tier3, '前瞻')
        # ===== 慢海来不及产品的三层漏斗（折叠） =====
        urgent_t4 = [r for _, r in df_t4.iterrows() if '来不及' in str(r['状态'])]
        if urgent_t4:
            with st.expander(f"⚡ 慢海来不及产品明细（{len(urgent_t4)}个）- 快海/空运评估", expanded=False):
                st.caption("以下产品慢海时效无法赶在缺口前到货，需评估更快物流方式")
                # 提取这些SKU在df_tier3中的原始数据
                urgent_skus = [r['SKU'] for r in urgent_t4]
                funnel_data = df_tier3[df_tier3['SKU'].isin(urgent_skus)].copy()
                if len(funnel_data) > 0:
                    s_days = st.session_state.logistics_modes['slow_sea']['days']
                    f_days = st.session_state.logistics_modes['fast_sea']['days']
                    a_days = st.session_state.logistics_modes['air']['days']
                    s_wk_t4 = min(12, max(1, int(s_days / 7) + 1))
                    f_wk_t4 = min(12, max(1, int(f_days / 7) + 1))
                    a_wk_t4 = min(12, max(1, int(a_days / 7) + 1))
                    st.markdown('**🚢 第一层：慢海测算**')
                    st.caption('「不操作缺口」= 在途+库存消耗是否BOTH<28（与主表"慢海来不及"一致）；「含补货缺口」= 加上默认保守补货后是否仍有缺口')
                    l1_rows = []
                    for _, r in funnel_data.iterrows():
                        dr = float(r['日均销量']) if r['日均销量'] != '-' else 0
                        stk = int(r['可用总库存'])
                        size_tier = r.get('尺寸分段', '') or ''
                        if dr <= 0: continue
                        in_transit = logistics_by_sku.get(r['SKU'], {'in_transit_qty': 0})['in_transit_qty']
                        t90v_t4 = r['_t90n']
                        sr = int(r['保守补货']) if r['保守补货'] != '-' else 0
                        _, _, cum_n, _, _, ok_n = sim_weekly_t30_t90(stk, dr, t90v_t4, in_transit, s_wk_t4, size_tier=size_tier, gap_from_week=1)
                        _, _, cum_s, _, _, ok_s = sim_weekly_t30_t90(stk, dr, t90v_t4, sr + in_transit, s_wk_t4, size_tier=size_tier, gap_from_week=s_wk_t4)
                        nothing_fee = round(cum_n[-1], 2)
                        replenish_fee = round(cum_s[-1], 2)
                        has_gap_s = not ok_s
                        min_rep = calc_min_replenish_to_cover(stk, dr, t90v_t4, in_transit, s_wk_t4, size_tier=size_tier) if has_gap_s else 0
                        l1_rows.append({
                            'SKU': r['SKU'], '产品名': r['产品名'],
                            '不操作费用': f'${nothing_fee:.2f}',
                            '不操作缺口': '❌ 有' if not ok_n else '✅ 无',
                            '含补货费用': f'${replenish_fee:.2f}',
                            '含补货缺口': '❌ 有' if has_gap_s else '✅ 无',
                            '需新增补货(件)': f'需{min_rep}件' if min_rep > 0 else '无需补货',
                            '_dr': dr, '_stk': stk, '_size': size_tier,
                            '_in_transit': in_transit, '_t90v': t90v_t4, '_sr': sr,
                            '_min_rep': min_rep,
                        })
                    if l1_rows:
                        _st_df(pd.DataFrame([{k:v for k,v in r.items() if not k.startswith('_')} for r in l1_rows]), tab_id='blue')
                    # 第二层：快海对比（始终显示）
                    st.markdown('**⚡ 第二层：快海对比**')
                    # 漏斗条件：用不操作缺口（=主表"慢海来不及"），而非含补货缺口
                    l1_fail = [r for r in l1_rows if '❌' in str(r['不操作缺口'])]
                    l2_fail = []
                    if l1_fail:
                        st.caption(f'以下{len(l1_fail)}个产品需评估快海是否更优（默认补货量从慢海测算）')
                        df_l2 = pd.DataFrame([{
                            'SKU': r['SKU'], '产品名': r['产品名'],
                            '需新增补货(件)': r['_min_rep'] if r['_min_rep'] > 0 else max(1, int(r['_dr'] * 28)),
                            '慢海运费($/件)': st.session_state.logistics_modes['slow_sea']['fee_per_unit'],
                            '快海运费($/件)': st.session_state.logistics_modes['fast_sea']['fee_per_unit'],
                        } for r in l1_fail])
                        ed_l2 = st.data_editor(df_l2, use_container_width=True, hide_index=True,
                            column_config={
                                '需新增补货(件)': st.column_config.NumberColumn('需新增补货(件)', format="%d"),
                                '慢海运费($/件)': st.column_config.NumberColumn('慢海运费($/件)', min_value=0.0, step=0.05, format='$%.2f'),
                                '快海运费($/件)': st.column_config.NumberColumn('快海运费($/件)', min_value=0.0, step=0.05, format='$%.2f'),
                            })
                        l2_res = []
                        for _, erow in ed_l2.iterrows():
                            orig = next(r for r in l1_fail if r['SKU'] == erow['SKU'])
                            dr, stk = orig['_dr'], orig['_stk']
                            sr = int(erow['需新增补货(件)']) if erow['需新增补货(件)'] > 0 else 0
                            in_transit, size_tier, t90v = orig['_in_transit'], orig['_size'], orig['_t90v']
                            _, _, cum_s, _, _, ok_s = sim_weekly_t30_t90(stk, dr, t90v, sr + in_transit, s_wk_t4, size_tier=size_tier, gap_from_week=s_wk_t4)
                            _, _, cum_f, _, _, ok_f = sim_weekly_t30_t90(stk, dr, t90v, sr + in_transit, f_wk_t4, size_tier=size_tier, gap_from_week=f_wk_t4)
                            s_cost = round(cum_s[-1], 2)
                            f_cost = round(cum_f[-1], 2)
                            extra = round(sr * (float(erow['快海运费($/件)']) - float(erow['慢海运费($/件)'])), 0) if sr > 0 else 0
                            net = round(s_cost - f_cost - extra, 0)
                            l2_res.append({'SKU': erow['SKU'], '产品名': erow['产品名'],
                                '慢海总费用': f'${s_cost:.2f}', '快海总费用': f'${f_cost:.2f}',
                                '净节省': f'${net:.0f}', '推荐': '⚡快海更优' if net > 0 else '🚢慢海更省钱',
                                '快海缺口': '仍有' if not ok_f else '已覆盖'})
                            if not ok_f:
                                l2_fail.append(erow)
                        if l2_res:
                            _st_df(pd.DataFrame([{k:v for k,v in r.items() if k in ['SKU','产品名','慢海总费用','快海总费用','净节省','推荐','快海缺口']} for r in l2_res]), color_col='快海缺口', color_fn=lambda v: 'color: #dc2626; font-weight:700' if '仍有' in str(v) else 'color: #16a34a; font-weight:700', tab_id='blue')
                            if l2_fail:
                                st.warning(f'仍有{len(l2_fail)}个产品快海有缺口，继续空运评估')
                    else:
                        st.caption("✅ 慢海已覆盖全部缺口，无需快海评估")
                    # 第三层：空运对比（始终显示）
                    st.markdown('**✈️ 第三层：空运对比**')
                    if l2_fail:
                        st.caption(f'以下{len(l2_fail)}个产品快海仍有缺口，评估空运')
                        df_l3 = pd.DataFrame([{
                            'SKU': r['SKU'], '产品名': r['产品名'],
                            '需新增补货(件)': next(x['_min_rep'] for x in l1_fail if x['SKU'] == r['SKU']),
                            '空运运费($/件)': st.session_state.logistics_modes['air']['fee_per_unit'],
                        } for r in l2_fail])
                        ed_l3 = st.data_editor(df_l3, use_container_width=True, hide_index=True,
                            column_config={
                                '需新增补货(件)': st.column_config.NumberColumn('需新增补货(件)', format="%d"),
                                '空运运费($/件)': st.column_config.NumberColumn('空运运费($/件)', min_value=0.0, step=0.05, format='$%.2f'),
                            })
                        l3_res = []
                        for _, erow3 in ed_l3.iterrows():
                            orig = next(r for r in l1_fail if r['SKU'] == erow3['SKU'])
                            dr, stk = orig['_dr'], orig['_stk']
                            sr = int(erow3['需新增补货(件)']) if erow3['需新增补货(件)'] > 0 else 0
                            in_transit, size_tier, t90v = orig['_in_transit'], orig['_size'], orig['_t90v']
                            _, _, cum_a, _, _, _ = sim_weekly_t30_t90(stk, dr, t90v, sr + in_transit, a_wk_t4, size_tier=size_tier, gap_from_week=a_wk_t4)
                            _, _, cum_s, _, _, _ = sim_weekly_t30_t90(stk, dr, t90v, sr + in_transit, s_wk_t4, size_tier=size_tier, gap_from_week=s_wk_t4)
                            a_cost = round(cum_a[-1], 2)
                            s_ref = round(cum_s[-1], 2)
                            a_extra = round(sr * (float(erow3['空运运费($/件)']) - st.session_state.logistics_modes['slow_sea']['fee_per_unit']), 0) if sr > 0 else 0
                            a_total = round(a_cost + a_extra, 0)
                            costs = {'慢海': s_ref, '快海': 0, '空运': a_total}
                            best = min(costs, key=costs.get)
                            l3_res.append({'SKU': erow3['SKU'], '产品名': erow3['产品名'], '慢海总成本': f'${s_ref:.2f}', '空运总成本': f'${a_total:.0f}', '推荐方案': best})
                        if l3_res:
                            _st_df(pd.DataFrame(l3_res), color_col='推荐方案', tab_id='blue')
                    elif l1_fail:
                        st.success("✅ 快海已覆盖全部缺口，无需评估空运")
                    else:
                        st.caption("⏭️ 慢海无缺口，跳过空运评估")
    else:
        st.success("当前筛选下无恶化趋势SKU")

with st.expander("查看全部SKU供货天数总览", expanded=False):
    def color_urgency(v):
        if '紧急' in str(v): return 'background-color: #fce4e4'
        if '预警' in str(v): return 'background-color: #fff3cd'
        if '关注' in str(v): return 'background-color: #fff8e1'
        return ''
    ad = df_filtered.copy()
    ad['历史已收总费用'] = ad['历史已收总费用'].apply(lambda x: f"${x:.2f}" if isinstance(x, (int, float)) else x)
    ad['历史单件费用'] = ad['历史单件费用'].apply(lambda x: f"${x:.2f}" if isinstance(x, (int, float)) else x)
    _st_df(ad[['SKU','产品名','负责人','小组','可售库存','转运中','入库接收中','日均销量','估算供货天数','紧急程度','历史单件费用','历史已收总费用']],
           color_col='紧急程度', color_fn=color_urgency)

st.caption("低库存水平费测算 · 每7天更新一次数据")
