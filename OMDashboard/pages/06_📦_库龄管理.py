import streamlit as st
import os, sys, re, json
import pandas as pd
import plotly.express as px

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

from utils.db_lowfee import has_lowfee_data, get_supplement, get_merged_owners, get_inventory
from utils.site_utils import site_selector
from utils.col_matcher import pick, load_raw, age_keys

st.set_page_config(page_title="库龄管理", page_icon="📦", layout="wide")
# st.title moved below after data loading

SITE = site_selector()
if not has_lowfee_data(site=SITE):
    st.warning(f"⚠️ 当前站点 {SITE} 尚未上传数据，请先前往 📤 数据上传 页面上传")
    st.stop()

st.markdown("""
<style>
    .section-title { font-size: 16px; font-weight: 600; color: #1a1a2e;
                     margin: 12px 0 6px 0; padding-bottom: 4px;
                     border-bottom: 1px solid #f0f0f0; }
    .fee-card { background: #fff; border-radius: 8px; padding: 12px 16px; margin: 4px 0;
                box-shadow: 0 1px 4px rgba(0,0,0,0.05); }
    .fee-label { font-size: 12px; color: #888; }
    .fee-value { font-size: 14px; font-weight: 600; }
    .fee-warn { color: #e74c3c; }
    .fee-ok { color: #2ecc71; }
</style>
""", unsafe_allow_html=True)

# ===== 加载数据 =====
supplement_data = get_supplement(site=SITE)
owner_data = get_merged_owners(site=SITE)

# ===== 构建映射 =====
owner_by_sku = {}
owner_by_asin = {}
for o in owner_data:
    info = {
        'owner': o['owner'] or '',
        'group_name': o.get('group_name', '') or '',
        'product_name': o['product_name'] or '',
        'category': o.get('product_category', '') or '',
        'subcategory': o.get('product_subcategory', '') or '',
    }
    if o['sku']: owner_by_sku[o['sku']] = info
    if o['asin']: owner_by_asin[o['asin']] = info

# ===== 产品名映射 =====
name_map_by_sku = {}
name_map_by_asin = {}
for o in owner_data:
    if o['sku'] and o.get('product_name', ''):
        name_map_by_sku[o['sku']] = o['product_name']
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

# ===== 解析补充数据 =====
# 所有已知的精确列名
_AIS_COLS = [
    'estimated-ais-181-210-days', 'estimated-ais-211-240-days',
    'estimated-ais-241-270-days', 'estimated-ais-271-300-days',
    'estimated-ais-301-330-days', 'estimated-ais-331-365-days',
    'estimated-ais-366-455-days', 'estimated-ais-456-plus-days',
]

rows = []
for s in supplement_data:
    sku = s['sku'] or ''
    asin = s['asin'] or ''
    raw = load_raw(s.get('raw_data'))
    if not raw:
        continue

    # 从负责人表获取信息
    oinfo = owner_by_sku.get(sku, {}) or owner_by_asin.get(asin, {})
    owner = oinfo.get('owner', '')
    group = oinfo.get('group_name', '')
    subcat = oinfo.get('subcategory', '')

    # 产品名解析
    product_name = _resolve_name(sku, asin, name_map_by_sku, name_map_by_asin, raw)
    if product_name == '其他':
        owner = '其他'
        group = '其他'
        subcat = '其他'

    # --- 库龄（容错列名：兼容 inv-age/inventory-age 前缀、-to-/- 连字符、365-plus 末段） ---
    age_0_30 = pick(raw, *age_keys(0, 30))
    age_31_60 = pick(raw, *age_keys(31, 60))
    age_61_90 = pick(raw, *age_keys(61, 90))
    age_91_180 = pick(raw, *age_keys(91, 180))
    age_181_270 = pick(raw, *age_keys(181, 270))
    age_271_365 = pick(raw, *age_keys(271, 365))
    # JP 数据源末段为 365-plus，归入 366-455 桶展示
    age_366_455 = pick(raw, *age_keys(366, 455), 'inv-age-365-plus-days', 'inventory-age-365-plus-days')
    age_456_plus = pick(raw, *age_keys(456, 'plus'))

    # --- 仓储费（容错列名：US next-month / JP next-30-days） ---
    storage_cost = pick(raw, 'estimated-storage-cost-next-month', 'estimated-storage-costs-next-30-days')

    # 超龄库存附加费(AIS) = 所有 AIS 分段的合计
    long_storage_fee = sum(
        float(pick(raw, col) or 0) for col in _AIS_COLS
    )

    # --- 基础数据（容错列名） ---
    sellable = pick(raw, 'available')
    # 库存总量 = 可售 + 不可售 + 入库中
    total_qty = sum(
        float(pick(raw, col) or 0)
        for col in ['available', 'Total Reserved Quantity', 'unfulfillable-quantity', 'inbound-quantity']
    )
    price = pick(raw, 'your-price')

    # Condition/商品状态（多语言容错）
    cond_raw = pick(raw, 'Condition', 'condition', '状况') or ''
    cond_str = str(cond_raw).strip() if cond_raw else ''

    rows.append({
        'SKU': sku,
        '商品状态': cond_str,
        'ASIN': asin,
        '产品名': product_name,
        '品线': subcat,
        '负责人': owner,
        '小组': group,
        '可售数量': int(float(sellable or 0)),
        '0-30天': int(float(age_0_30 or 0)),
        '31-60天': int(float(age_31_60 or 0)),
        '61-90天': int(float(age_61_90 or 0)),
        '91-180天': int(float(age_91_180 or 0)),
        '181-270天': int(float(age_181_270 or 0)),
        '271-365天': int(float(age_271_365 or 0)),
        '366-455天': int(float(age_366_455 or 0)),
        '456天+': int(float(age_456_plus or 0)),
        '库存总量': int(total_qty),
        '价格': float(price or 0),
        '月度仓储费': float(storage_cost or 0),
        '超龄仓储费(AIS)': float(long_storage_fee),
        '_raw': raw,
    })

# "其他"产品排到底部
rows.sort(key=lambda r: (1 if r['产品名'] == '其他' else 0, r['产品名']))

df = pd.DataFrame(rows)

if len(df) == 0:
    st.warning("⚠️ 补充Sheet无有效数据，请检查数据源")
    st.stop()

# ===== 构建筛选选项 =====
all_groups = sorted([g for g in df['小组'].unique() if g and g != '其他'])
all_owners = sorted([o for o in df['负责人'].unique() if o and o != '其他'])
all_lines = sorted([l for l in df['品线'].unique() if l and l != '其他'])
filter_opts_g = ['我们部门'] + all_groups + ['其他', '全部数据'] if all_groups else ['我们部门', '其他', '全部数据']
filter_opts_o = ['我们部门'] + all_owners + ['其他', '全部数据'] if all_owners else ['我们部门', '其他', '全部数据']
filter_opts_l = ['我们部门'] + all_lines + ['其他', '全部数据'] if all_lines else ['我们部门', '其他', '全部数据']

# ===== Title + Filter in one row =====
col_title, col_filters = st.columns([2, 4])
with col_title:
    st.title("📦 库龄管理")
with col_filters:
    st.markdown('<div style="margin-top:24px"></div>', unsafe_allow_html=True)
    fcol1, fcol2, fcol3 = st.columns(3)
    with fcol1:
        sel_group = st.selectbox('小组', filter_opts_g, key='s_group')
    with fcol2:
        sel_owner = st.selectbox('负责人', filter_opts_o, key='s_owner')
    with fcol3:
        sel_line = st.selectbox('品线', filter_opts_l, key='s_line')

# ===== 应用筛选 =====
df_f = df.copy()
if sel_group and sel_group not in ('我们部门', '其他', '全部数据'):
    df_f = df_f[df_f['小组'] == sel_group]
elif sel_group == '其他':
    df_f = df_f[df_f['小组'] == '其他']
elif sel_group == '我们部门':
    df_f = df_f[df_f['小组'] != '其他']

if sel_owner and sel_owner not in ('我们部门', '其他', '全部数据'):
    df_f = df_f[df_f['负责人'] == sel_owner]
elif sel_owner == '其他':
    df_f = df_f[df_f['负责人'] == '其他']
elif sel_owner == '我们部门':
    df_f = df_f[df_f['负责人'] != '其他']

if sel_line and sel_line not in ('我们部门', '其他', '全部数据'):
    df_f = df_f[df_f['品线'] == sel_line]
elif sel_line == '其他':
    df_f = df_f[df_f['品线'] == '其他']
elif sel_line == '我们部门':
    df_f = df_f[df_f['品线'] != '其他']

# 仅当我们部门/具体选项时不显示"其他"产品；选择"全部数据"时保留所有
if sel_group != '全部数据' and sel_owner != '全部数据' and sel_line != '全部数据':
    df_f = df_f[df_f['产品名'] != '其他']

st.markdown(f"""
<div style="font-size:13px;color:#666;margin-bottom:12px">
当前筛选：共 {len(df_f)} 个SKU
</div>""", unsafe_allow_html=True)

st.divider()

# ===== 板块逻辑说明 =====
with st.expander("📖 板块逻辑说明", expanded=False):
    st.markdown("""
- **库龄数据来源**：亚马逊物流库存-补充Sheet的 `inv-age-*` 列，按库存存放天数分桶统计
- **月度仓储费（仓储费）**：`estimated-storage-cost-next-month` 列，为预估的下月仓储费（基于仓储体积）
- **超龄仓储费(AIS)**：`estimated-ais-*` 各库龄段预估费用之和，即 Aged Inventory Surcharge（存放超180天的库存附加费，每月评估收取）
- **Amazon 超龄库存附加费政策（AIS，2026年1月16日起生效）**：
  - 181-210天：$0.50/立方英尺（服装/鞋靴/箱包/珠宝/手表除外）
  - 211-240天：$1.00/立方英尺（同上）
  - 241-270天：$1.50/立方英尺（同上）
  - 271-300天：$5.45/立方英尺
  - 301-330天：$5.70/立方英尺
  - 331-365天：$5.90/立方英尺
  - **366-455天**：$6.90/立方英尺 或 $0.30/件（取较大值）
  - **456天+**：$7.90/立方英尺 或 $0.35/件（取较大值）
- **各字段含义**：
  - `可售数量`：当前可售库存（`available`）
  - `库存总量` = 可售 + 不可售 + 入库中 + Reserved
  - 库龄段：0-30天 / 31-60天 / 61-90天 / 91-180天 / 181-270天 / 271-365天 / 366-455天 / 456天+
  - `月度仓储费`：下月预估仓储费（`estimated-storage-cost-next-month`）
  - `超龄仓储费(AIS)`：所有 `estimated-ais-*` 分段预估费用之和（存放超180天的库存附加费）
""")

# =============================
# 1. 库龄分布
# =============================
st.markdown('<div class="section-title">📊 库龄分布</div>', unsafe_allow_html=True)
st.caption("各库龄段库存数量。天数越大代表库存越滞销，建议关注>90天的SKU")

age_cols = ['0-30天', '31-60天', '61-90天', '91-180天', '181-270天', '271-365天', '366-455天', '456天+']
age_totals = {c: df_f[c].sum() for c in age_cols}

# 概览数字
col_a1, col_a2, col_a3, col_a4 = st.columns(4)
with col_a1:
    st.markdown(f'''
    <div style="background:#fff;border-radius:8px;padding:12px 16px;box-shadow:0 1px 4px rgba(0,0,0,0.05);text-align:center">
        <div style="font-size:13px;color:#666;margin-bottom:4px">📦 总SKU</div>
        <div style="font-size:28px;font-weight:700;color:#1a1a2e">{len(df_f)}</div>
    </div>
    ''', unsafe_allow_html=True)
with col_a2:
    _v0 = int(age_totals['0-30天'])
    st.markdown(f'''
    <div style="background:#fff;border-radius:8px;padding:12px 16px;box-shadow:0 1px 4px rgba(0,0,0,0.05);text-align:center">
        <div style="font-size:13px;color:#666;margin-bottom:4px"><span style="display:inline-block;width:12px;height:12px;border-radius:50%;background:#22c55e;vertical-align:middle;margin-right:4px"></span> 0-30天</div>
        <div style="font-size:28px;font-weight:700;color:#1a1a2e">{_v0}</div>
    </div>
    ''', unsafe_allow_html=True)
with col_a3:
    _v1 = int(age_totals['91-180天'])
    st.markdown(f'''
    <div style="background:#fff;border-radius:8px;padding:12px 16px;box-shadow:0 1px 4px rgba(0,0,0,0.05);text-align:center">
        <div style="font-size:13px;color:#666;margin-bottom:4px"><span style="display:inline-block;width:12px;height:12px;border-radius:50%;background:#facc15;vertical-align:middle;margin-right:4px"></span> 91-180天</div>
        <div style="font-size:28px;font-weight:700;color:#1a1a2e">{_v1}</div>
    </div>
    ''', unsafe_allow_html=True)
with col_a4:
    _v2 = int(age_totals['271-365天'] + age_totals['366-455天'] + age_totals['456天+'])
    st.markdown(f'''
    <div style="background:#fff;border-radius:8px;padding:12px 16px;box-shadow:0 1px 4px rgba(0,0,0,0.05);text-align:center">
        <div style="font-size:13px;color:#666;margin-bottom:4px"><span style="display:inline-block;width:12px;height:12px;border-radius:50%;background:#dc2626;vertical-align:middle;margin-right:4px"></span> 271天+</div>
        <div style="font-size:28px;font-weight:700;color:#1a1a2e">{_v2}</div>
    </div>
    ''', unsafe_allow_html=True)

# 条形图
age_df = pd.DataFrame({'库龄段': list(age_totals.keys()), '数量': list(age_totals.values())})
fig = px.bar(age_df, x='库龄段', y='数量',
             color='库龄段',
             color_discrete_map={'0-30天': '#2ecc71', '31-60天': '#3498db',
                                  '61-90天': '#f39c12', '91-180天': '#e67e22',
                                  '181-270天': '#e74c3c', '271-365天': '#c0392b',
                                  '366-455天': '#9b59b6', '456天+': '#8e44ad'},
             title="各库龄段库存总量")
fig.update_layout(height=350)
st.plotly_chart(fig, use_container_width=True)

# ===== 库龄明细通用处理函数 =====
_age_bucket_order = {
    '0-30天': 0, '31-60天': 1, '61-90天': 2, '91-180天': 3,
    '181-270天': 4, '271-365天': 5, '366-455天': 6, '456天+': 7,
}

def _color_age_cell(val, col_name):
    """Color individual age cell based on its bucket"""
    if val == '-' or val == 0 or val == '0':
        return ''
    colors = {
        '0-30天': 'background-color: #22c55e; opacity: 0.3',
        '31-60天': 'background-color: #86efac',
        '61-90天': 'background-color: #a3e635',
        '91-180天': 'background-color: #facc15',
        '181-270天': 'background-color: #f97316; color: white',
        '271-365天': 'background-color: #ea580c; color: white',
        '366-455天': 'background-color: #dc2626; color: white',
        '456天+': 'background-color: #991b1b; color: white',
    }
    return colors.get(col_name, '')

def _show_age_detail_table(data, title):
    """Render an age detail table with sorting and coloring"""
    if len(data) == 0:
        st.info(f"当前无{title}数据")
        return
    st.markdown(f"**{title}**")
    disp = data[['SKU', '产品名', '品线', '负责人', '小组', '可售数量'] + age_cols].copy()
    row_max_idx = disp[age_cols].apply(
        lambda row: max((_age_bucket_order[col] for col in age_cols if row[col] > 0), default=-1),
        axis=1
    )
    disp = disp.iloc[row_max_idx.argsort()[::-1]]
    disp_display = disp.copy()
    for c in age_cols:
        if c in disp_display.columns:
            disp_display[c] = disp_display[c].apply(lambda x: f"{int(x)}" if x > 0 else '-')
    styled = disp_display.style
    for col in age_cols:
        if col in disp_display.columns:
            styled = styled.map(lambda v, c=col: _color_age_cell(v, c), subset=[col])
    st.dataframe(styled, use_container_width=True, hide_index=True)

# ===== New品库龄明细（仅 Condition=New） =====
df_new = df_f[df_f['商品状态'] == 'New']
_show_age_detail_table(df_new, "📦 New品库龄明细")

# ===== 二手/其他品库龄明细（非New，包含Used和空值） =====
df_used = df_f[df_f['商品状态'] != 'New']
_show_age_detail_table(df_used, "♻️ 二手/其他品库龄明细")

st.divider()

# =============================
# 2. 仓储费
# =============================
st.markdown('<div class="section-title">💰 仓储费 & 超龄仓储费(AIS)</div>', unsafe_allow_html=True)

# 有仓储费的SKU（月度或超龄）
df_fee = df_f[df_f['月度仓储费'] > 0].copy()
df_ais = df_f[df_f['超龄仓储费(AIS)'] > 0].copy()
# 有任一费用的SKU（综合排序）
df_any_fee = df_f[(df_f['月度仓储费'] > 0) | (df_f['超龄仓储费(AIS)'] > 0)].copy()

col_s1, col_s2, col_s3 = st.columns(3)
with col_s1:
    st.metric("💰 月度仓储费SKU", len(df_fee))
with col_s2:
    st.metric("🔴 超龄仓储费(AIS)SKU", len(df_ais))
with col_s3:
    st.metric("💵 月度仓储费合计", f"${df_fee['月度仓储费'].sum():,.2f}" if len(df_fee) > 0 else "$0")

# 仓储费SKU列表（有费用的排最前）
st.markdown("**📋 仓储费SKU列表（有仓储费排最前）**")
if len(df_any_fee) > 0:
    # 标记是否有费用
    df_any_fee = df_any_fee.copy()
    df_any_fee['_has_fee'] = (df_any_fee['月度仓储费'] > 0) | (df_any_fee['超龄仓储费(AIS)'] > 0)
    df_any_fee['_total_fee'] = df_any_fee['月度仓储费'] + df_any_fee['超龄仓储费(AIS)']
    disp_fee = df_any_fee.sort_values(['_has_fee', '_total_fee'], ascending=[False, False])
    disp_fee['月度仓储费'] = disp_fee['月度仓储费'].apply(lambda x: f"${x:.2f}")
    disp_fee['超龄仓储费(AIS)'] = disp_fee['超龄仓储费(AIS)'].apply(lambda x: f"${x:.2f}")
    st.dataframe(
        disp_fee[['SKU', '产品名', '品线', '负责人', '可售数量', '月度仓储费', '超龄仓储费(AIS)']].rename(
            columns={'月度仓储费': '月度仓储费(预估)', '超龄仓储费(AIS)': '超龄仓储费(AIS)(预估)'}),
        use_container_width=True, hide_index=True
    )
else:
    st.success("✅ 当前筛选条件下无仓储费数据")

# 超龄仓储费预警
if len(df_ais) > 0:
    st.markdown("**🔴 超龄仓储费(AIS)预警**")
    for _, r in df_ais.sort_values('超龄仓储费(AIS)', ascending=False).head(10).iterrows():
        st.markdown(f"""
        <div class="fee-card">
            <div style="display:flex;justify-content:space-between">
                <span style="font-weight:600">{r['SKU']} - {r['产品名']}</span>
                <span class="fee-warn">${r['超龄仓储费(AIS)']:.2f}</span>
            </div>
            <div class="fee-label">仓库积压：{int(r['271-365天'] + r['366-455天'] + r['456天+'])}件(>270天) · {int(r['可售数量'])}件可售</div>
        </div>
        """, unsafe_allow_html=True)
else:
    st.success("✅ 当前筛选无超龄仓储费风险")

st.divider()

# =============================
# 4. 清货方案对比（超龄库存）
# =============================
st.markdown('<div class="section-title">🧹 清货方案对比（超龄库存）</div>', unsafe_allow_html=True)
st.caption("针对有超龄库存(>180天，已收/即将收AIS长期仓储费)的SKU，对比三种清货方案哪个更省。参数可按需调整，改完自动重算。")

# ---- 参数设置（可调） ----
p1, p2, p3 = st.columns(3)
with p1:
    removal_fee = st.number_input('移除费($/件)', value=0.97, min_value=0.0, step=0.1, key='q_rm_fee',
                                  help='移仓换标出库的FBA移除费，标准尺寸约$0.97/件')
with p2:
    relist_fee = st.number_input('换标重入头程($/件)', value=1.50, min_value=0.0, step=0.1, key='q_rl_fee',
                                 help='换标后重新发回FBA的头程物流费')
with p3:
    liq_rate = st.slider('清仓计划回收率(批发价%)', 0.0, 0.30, 0.10, 0.01, format='%.0f%%', key='q_liq_rate',
                         help='亚马逊批量清仓按批发价的约5%~20%回收')

# ---- 计算三种方案 ----
clr_rows = []
for _, r in df_f.iterrows():
    old_qty = int((r['181-270天'] or 0) + (r['271-365天'] or 0) + (r['366-455天'] or 0) + (r['456天+'] or 0))
    if old_qty <= 0:
        continue
    raw = r.get('_raw', {})
    sold30 = float(pick(raw, 'units-shipped-t30', 'units-shipped-last-30-days') or 0)
    daily = sold30 / 30.0
    price = float(r['价格'] or 0)
    ais = float(r['超龄仓储费(AIS)'] or 0)
    sellable = int(r['可售数量'] or 0)
    sellable_old = min(sellable, old_qty)  # 超龄中的可售件数

    weeks_to_clear = (old_qty / daily / 7) if daily > 0 else None
    # 方案1 继续FBA消耗：按现价卖出超龄可售件 − 未来还要交的AIS
    keep_net = price * sellable_old - ais
    # 方案2 移仓换标：按现价卖出 − (移除费+头程)×超龄件
    move_net = price * sellable_old - (removal_fee + relist_fee) * old_qty
    # 方案3 批量清仓：售价 × 超龄件 × 回收率
    liq_net = price * old_qty * liq_rate

    # 推荐逻辑
    if daily <= 0 or weeks_to_clear is None:
        rec_key = '清仓'
    elif weeks_to_clear <= 8:
        rec_key = '继续'
    else:
        rec_key = max([('继续', keep_net), ('换标', move_net), ('清仓', liq_net)], key=lambda x: x[1])[0]
    rec_map = {'继续': '✅ 继续消耗', '换标': '🔁 移仓换标', '清仓': '🧹 批量清仓'}

    clr_rows.append({
        'SKU': r['SKU'], '产品名': r['产品名'],
        '超龄件数': old_qty, '可售': sellable,
        '日均销量': round(daily, 2), '清完需(周)': round(weeks_to_clear, 1) if weeks_to_clear else '∞',
        '继续消耗': round(keep_net, 0), '移仓换标': round(move_net, 0), '清仓回款': round(liq_net, 0),
        '推荐方案': rec_map[rec_key], '_rec': rec_key,
    })

if clr_rows:
    df_clr = pd.DataFrame(clr_rows).sort_values('超龄件数', ascending=False)
    c_q1, c_q2, c_q3, c_q4 = st.columns(4)
    with c_q1:
        st.metric("🔴 超龄库存SKU", len(df_clr))
    with c_q2:
        st.metric("📦 超龄总件数", int(df_clr['超龄件数'].sum()))
    with c_q3:
        st.metric("推荐清仓", int((df_clr['_rec'] == '清仓').sum()))
    with c_q4:
        st.metric("推荐继续消耗", int((df_clr['_rec'] == '继续').sum()))

    def _clr_color(v):
        if '清仓' in str(v): return 'color:#e74c3c;font-weight:700'
        if '继续' in str(v): return 'color:#2ecc71;font-weight:700'
        if '换标' in str(v): return 'color:#2563eb;font-weight:700'
        return ''
    df_clr['清完需(周)'] = df_clr['清完需(周)'].astype(str)  # 含'∞'的混合列统一转文本，避免渲染报错
    st.dataframe(
        df_clr[['SKU', '产品名', '超龄件数', '可售', '日均销量', '清完需(周)',
                '继续消耗', '移仓换标', '清仓回款', '推荐方案']]
        .style.map(_clr_color, subset=['推荐方案']),
        use_container_width=True, hide_index=True
    )
    st.caption("净值口径：继续消耗 = 按现价卖出超龄可售件 − 未来AIS长期仓储费；移仓换标 = 按现价卖出 − (移除费+头程)×超龄件；清仓 = 售价×超龄件×回收率。取净值最高的方案；卖不动的直接建议清仓。")
else:
    st.success("✅ 当前筛选下无超龄库存(>180天)SKU")
with st.expander("🔍 补充Sheet已知列名分组", expanded=False):
    st.markdown(f"补充Sheet共 **98** 列，按类别分组如下：")
    st.markdown("**📊 库龄（Inventory Age Buckets）：**")
    st.code("""inv-age-0-to-30-days
inv-age-31-to-60-days
inv-age-61-to-90-days
inv-age-91-to-180-days
inv-age-181-to-270-days
inv-age-271-to-365-days
inv-age-366-to-455-days
inv-age-456-plus-days""")
    st.markdown("**💰 超龄仓储费(AIS) — Aged Inventory Surcharge：**")
    st.code("""estimated-ais-181-210-days     ← 超龄仓储费(AIS) = 这8列之和
estimated-ais-211-240-days
estimated-ais-241-270-days
estimated-ais-271-300-days
estimated-ais-301-330-days
estimated-ais-331-365-days
estimated-ais-366-455-days
estimated-ais-456-plus-days
quantity-to-be-charged-ais-181-210-days  ← 各库龄段计费件数（仅供参考）
quantity-to-be-charged-ais-211-240-days
quantity-to-be-charged-ais-241-270-days
quantity-to-be-charged-ais-271-300-days
quantity-to-be-charged-ais-301-330-days
quantity-to-be-charged-ais-331-365-days
quantity-to-be-charged-ais-366-455-days
quantity-to-be-charged-ais-456-plus-days""")
    st.markdown("**🏷️ 月度仓储费 & 销售 & 库存：**")
    st.code("""estimated-storage-cost-next-month  ← 月度仓储费
sales-shipped-last-30-days
sales-shipped-last-90-days
available
Total Reserved Quantity
unfulfillable-quantity
inbound-quantity
estimated-excess-quantity""")
    st.markdown("**🆔 商品信息 & 定价：**")
    st.code("""your-price
product-name
product-group
fnsku
asin
sku
condition
marketplace""")
    st.markdown("**❤️ 库存健康：**")
    st.code("""fba-inventory-level-health-status
sell-through
sales-rank
weeks-of-cover-t30
weeks-of-cover-t90
recommended-action
Low-Inventory-Level fee applied in current week?""")

st.caption("库龄管理 · 基于亚马逊物流库存-补充Sheet · 库龄为库存存放时长")
