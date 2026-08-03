import streamlit as st
import os, sys, math, re
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

from utils.db_progress import (
    has_progress_data, has_ad_data, get_cost_profit,
    get_ad_report, get_progress_owners
)

st.set_page_config(page_title="广告花费建议", page_icon="💰", layout="wide")
if not has_progress_data():
    st.warning("⚠️ 尚未上传进度+广告数据，请先前往 📤 数据上传 页面")
    st.stop()

st.markdown("""
<style>
    .kpi-card { background: #fff; border-radius: 12px; padding: 16px 20px;
                box-shadow: 0 2px 8px rgba(0,0,0,0.06); }
    .kpi-card.danger { border-left: 4px solid #e74c3c; }
    .kpi-card.warning { border-left: 4px solid #f39c12; }
    .kpi-card.success { border-left: 4px solid #2ecc71; }
    .kpi-card.info { border-left: 4px solid #3498db; }
    .kpi-label { font-size: 13px; color: #888; margin-bottom: 4px; }
    .kpi-value { font-size: 24px; font-weight: 700; color: #1a1a2e; }
    .kpi-delta { font-size: 12px; margin-top: 2px; }
    .section-title { font-size: 16px; font-weight: 600; color: #1a1a2e;
                     margin: 12px 0 6px 0; padding-bottom: 4px;
                     border-bottom: 1px solid #f0f0f0; }
</style>
""", unsafe_allow_html=True)

# ===== 加载数据 =====
cp_data = get_cost_profit()
ad_data = get_ad_report()
owner_data = get_progress_owners()

# ASIN负责人表映射（始终优先）
ad_owner_by_sku = {}
ad_owner_by_asin = {}
for o in owner_data:
    if o['sku']:
        ad_owner_by_sku[o['sku']] = {
            'owner': o['owner'] or '',
            'group_name': o.get('group_name', '') or '',
            'subcategory': o.get('product_subcategory', '') or '',
        }
    if o['asin']:
        ad_owner_by_asin[o['asin']] = {
            'owner': o['owner'] or '',
            'group_name': o.get('group_name', '') or '',
            'subcategory': o.get('product_subcategory', '') or '',
        }

# ===== 产品名映射 =====
name_map_by_sku_ad = {}
name_map_by_asin_ad = {}
for o in owner_data:
    if o['sku'] and o.get('product_name', ''):
        name_map_by_sku_ad[o['sku']] = o['product_name']
    if o['asin'] and o.get('product_name', ''):
        name_map_by_asin_ad[o['asin']] = o['product_name']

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

# ===== 数据预处理 =====

# 按SKU汇总广告花费
ad_by_sku = {}
for ad in ad_data:
    sku = ad['sku']
    if sku not in ad_by_sku:
        ad_by_sku[sku] = {
            'sku': sku, 'asin': ad['asin'],
            'ad_spend': 0, 'impressions': 0, 'clicks': 0,
            'ad_orders': 0, 'ad_sales': 0
        }
    ad_by_sku[sku]['ad_spend'] += ad['spend']
    ad_by_sku[sku]['impressions'] += ad['impressions']
    ad_by_sku[sku]['clicks'] += ad['clicks']
    ad_by_sku[sku]['ad_orders'] += ad['orders_7d']
    ad_by_sku[sku]['ad_sales'] += ad['sales_7d']

# 按SKU汇总销售额
sales_by_sku = {}
for cp in cp_data:
    sku = cp['sku']
    if sku not in sales_by_sku:
        sales_by_sku[sku] = {
            'sales_amount': 0, 'product_name': cp['product_name'],
            'asin': cp['asin']
        }
    sales_by_sku[sku]['sales_amount'] += cp['sales_amount']

# 构建合并行
rows = []
all_skus = set(list(ad_by_sku.keys()) + list(sales_by_sku.keys()))

for sku in all_skus:
    ad_info = ad_by_sku.get(sku, {})
    sales_info = sales_by_sku.get(sku, {})

    sales_amount = sales_info.get('sales_amount', 0) or 0
    ad_spend = ad_info.get('ad_spend', 0) or 0
    impressions = ad_info.get('impressions', 0) or 0
    clicks = ad_info.get('clicks', 0) or 0
    ad_orders = ad_info.get('ad_orders', 0) or 0
    ad_sales = ad_info.get('ad_sales', 0) or 0

    product_name = sales_info.get('product_name', '') or ''
    asin = sales_info.get('asin', '') or ad_info.get('asin', '')

    # 计算广告占比
    ad_ratio = ad_spend / sales_amount if sales_amount > 0 else 0
    # 推荐广告占比（目标）
    target_ad_ratio = 0.10  # 默认目标10%
    # 根据产品类型调整（如果负责人信息可用）
    # 负责人（始终以ASIN负责人表为准）
    ad_owner_info = ad_owner_by_sku.get(sku, {}) or ad_owner_by_asin.get(asin, {})
    owner = ad_owner_info.get('owner', '') or ''
    group = ad_owner_info.get('group_name', '') or ''
    subcat = ad_owner_info.get('subcategory', '') or ''

    # 计算点击率
    ctr = clicks / impressions if impressions > 0 else 0
    # 计算转化率
    cvr = ad_orders / clicks if clicks > 0 else 0
    # 计算ACOS
    acos = ad_spend / ad_sales if ad_sales > 0 else 0

    # 建议日均预算
    # 按30天算
    suggested_daily_budget = round(sales_amount * target_ad_ratio / 30, 2)
    # 当前日均花费
    current_daily = round(ad_spend / 7, 2) if ad_spend > 0 else 0  # 按7天估算

    # 判断是否超预算
    is_over = ad_ratio > target_ad_ratio

    rows.append({
        'SKU': sku,
        'ASIN': asin,
        '产品名': product_name[:30],
        '负责人': owner,
        '小组': group,
        '品线': subcat,
        '月销售额': sales_amount,
        '本月广告费': ad_spend,
        '当前广告占比': round(ad_ratio, 4),
        '目标广告占比': target_ad_ratio,
        '日均预算建议': suggested_daily_budget,
        '当前日均花费': current_daily,
        '是否超标': '⚠️ 是' if is_over else '✅ 否',
        '超出金额': round(ad_spend - sales_amount * target_ad_ratio, 2) if is_over else 0,
        'ACOS': round(acos, 4),
        '点击率(CTR)': round(ctr, 4),
        '转化率(CVR)': round(cvr, 4),
        '广告订单': ad_orders,
        '广告销额': ad_sales,
    })

# ===== 产品名统一解析 =====
for r in rows:
    resolved = _resolve_name(r['SKU'], r['ASIN'], name_map_by_sku_ad, name_map_by_asin_ad)
    r['产品名'] = resolved[:30]
    if resolved == '其他':
        r['负责人'] = '其他'
        r['小组'] = '其他'
        r['品线'] = '其他'

# "其他"产品排到底部
rows.sort(key=lambda r: (1 if r['产品名'] == '其他' else 0, r['产品名']))

df = pd.DataFrame(rows)

col_title, col_filters = st.columns([2, 4])
with col_title:
    st.title("💰 广告花费建议")
with col_filters:
    all_groups = sorted([g for g in df['小组'].unique().tolist() if g and g != '其他'])
    all_owners = sorted([o for o in df['负责人'].unique().tolist() if o and o != '其他'])
    all_lines = sorted([l for l in df['品线'].unique().tolist() if l and l != '其他'])
    filter_opts_g = ['我们部门'] + all_groups + ['其他', '全部数据'] if all_groups else ['我们部门', '其他', '全部数据']
    filter_opts_o = ['我们部门'] + all_owners + ['其他', '全部数据'] if all_owners else ['我们部门', '其他', '全部数据']
    filter_opts_l = ['我们部门'] + all_lines + ['其他', '全部数据'] if all_lines else ['我们部门', '其他', '全部数据']

    col_f1, col_f2, col_f3 = st.columns(3)
    with col_f1:
        sel_group = st.selectbox('小组', filter_opts_g, key='ad_overview_group')
    with col_f2:
        sel_owner = st.selectbox('负责人', filter_opts_o, key='ad_overview_owner')
    with col_f3:
        sel_line = st.selectbox('品线', filter_opts_l, key='ad_overview_line')

# 概览筛选逻辑
df_overview = df.copy()
if sel_group and sel_group not in ('我们部门', '其他', '全部数据'):
    df_overview = df_overview[df_overview['小组'] == sel_group]
elif sel_group == '其他':
    df_overview = df_overview[df_overview['小组'] == '其他']
elif sel_group == '我们部门':
    df_overview = df_overview[df_overview['小组'] != '其他']

if sel_owner and sel_owner not in ('我们部门', '其他', '全部数据'):
    df_overview = df_overview[df_overview['负责人'] == sel_owner]
elif sel_owner == '其他':
    df_overview = df_overview[df_overview['负责人'] == '其他']
elif sel_owner == '我们部门':
    df_overview = df_overview[df_overview['负责人'] != '其他']

if sel_line and sel_line not in ('我们部门', '其他', '全部数据'):
    df_overview = df_overview[df_overview['品线'] == sel_line]
elif sel_line == '其他':
    df_overview = df_overview[df_overview['品线'] == '其他']
elif sel_line == '我们部门':
    df_overview = df_overview[df_overview['品线'] != '其他']

if sel_group != '全部数据' and sel_owner != '全部数据':
    df_overview = df_overview[df_overview['产品名'] != '其他']

# ===== 概览 =====
st.markdown('<div class="section-title">📌 广告花费概览</div>', unsafe_allow_html=True)

total_ad_spend = df_overview['本月广告费'].sum()
total_sales = df_overview['月销售额'].sum()
over_count = len(df_overview[df_overview['是否超标'] == '⚠️ 是'])
avg_ad_ratio = total_ad_spend / total_sales if total_sales > 0 else 0

col_k1, col_k2, col_k3, col_k4 = st.columns(4)

with col_k1:
    st.markdown(f"""
    <div class="kpi-card danger"><div class="kpi-label">💰 总广告花费</div>
    <div class="kpi-value">${total_ad_spend:,.0f}</div></div>""", unsafe_allow_html=True)
with col_k2:
    st.markdown(f"""
    <div class="kpi-card info"><div class="kpi-label">📊 整体广告占比</div>
    <div class="kpi-value">{avg_ad_ratio:.1%}</div></div>""", unsafe_allow_html=True)
with col_k3:
    st.markdown(f"""
    <div class="kpi-card {'danger' if over_count > 0 else 'success'}"><div class="kpi-label">⚠️ 超标SKU数</div>
    <div class="kpi-value" style="color:{'#e74c3c' if over_count > 0 else '#2ecc71'}">{over_count}</div></div>""", unsafe_allow_html=True)
with col_k4:
    suggested_total = df_overview['日均预算建议'].sum() * 30
    st.markdown(f"""
    <div class="kpi-card success"><div class="kpi-label">📋 建议月总预算</div>
    <div class="kpi-value">${suggested_total:,.0f}</div></div>""", unsafe_allow_html=True)

st.divider()

# ===== 广告占比分布 =====
st.markdown('<div class="section-title">📊 广告占比分布</div>', unsafe_allow_html=True)

col_b1, col_b2 = st.columns(2)

with col_b1:
    # 按SKU广告占比柱状图
    chart_df = df_overview.nlargest(15, '本月广告费').copy()
    chart_df['广告占比显示'] = chart_df['当前广告占比'].apply(lambda x: f"{x:.1%}")

    fig = px.bar(
        chart_df, x='SKU', y='本月广告费',
        color='当前广告占比',
        color_continuous_scale=['green', 'yellow', 'red'],
        title="广告花费TOP15（颜色=广告占比）",
        labels={'本月广告费': '广告费($)'}
    )
    fig.update_layout(height=350)
    st.plotly_chart(fig, use_container_width=True)

with col_b2:
    # 广告占比分布直方图
    fig2 = px.histogram(
        df_overview, x='当前广告占比', nbins=20,
        title="广告占比分布",
        labels={'当前广告占比': '广告占比'},
        color_discrete_sequence=['#3498db']
    )
    fig2.add_vline(x=0.10, line_dash="dash", line_color="red",
                   annotation_text="目标 10%")
    fig2.add_vline(x=0.15, line_dash="dash", line_color="orange",
                   annotation_text="警戒 15%")
    fig2.update_layout(height=350)
    st.plotly_chart(fig2, use_container_width=True)

st.divider()

# ===== 超标SKU列表 =====
st.markdown('<div class="section-title">⚠️ 广告占比超标SKU</div>', unsafe_allow_html=True)

df_over = df_overview[df_overview['是否超标'] == '⚠️ 是'].copy()
if len(df_over) > 0:
    display_over = df_over.copy()
    display_over['月销售额'] = display_over['月销售额'].apply(lambda x: f"${x:,.0f}")
    display_over['本月广告费'] = display_over['本月广告费'].apply(lambda x: f"${x:,.0f}")
    display_over['当前广告占比'] = display_over['当前广告占比'].apply(lambda x: f"{x:.1%}")
    display_over['目标广告占比'] = display_over['目标广告占比'].apply(lambda x: f"{x:.0%}")
    display_over['日均预算建议'] = display_over['日均预算建议'].apply(lambda x: f"${x:,.0f}/天")
    display_over['当前日均花费'] = display_over['当前日均花费'].apply(lambda x: f"${x:,.0f}/天")
    display_over['超出金额'] = display_over['超出金额'].apply(lambda x: f"${x:,.0f}")

    st.dataframe(
        display_over[['SKU', '产品名', '负责人', '月销售额', '本月广告费',
                       '当前广告占比', '目标广告占比', '日均预算建议',
                       '当前日均花费', '超出金额']],
        use_container_width=True, hide_index=True
    )

    st.markdown("### 💡 优化建议")
    for _, row in df_over.iterrows():
        over_amount = row['超出金额']
        if over_amount > 0:
            st.markdown(f"- **{row['SKU']}**: 广告占比 {row['当前广告占比']:.1%}，超出目标 {row['目标广告占比']:.0%}，"
                       f"建议将日均预算从 ${row['当前日均花费']:.0f} 降至 ${row['日均预算建议']:.0f} "
                       f"（可节省约 ${over_amount:.0f}/月）")
else:
    st.success("✅ 所有SKU广告占比均在目标范围内")

st.divider()

# ===== 全部SKU广告表现 =====
st.markdown('<div class="section-title">📋 全部SKU广告表现</div>', unsafe_allow_html=True)

# 筛选（selectbox，默认"(我们部门)"=显示全部排除"其他"）
all_groups = sorted([g for g in df['小组'].unique().tolist() if g and g != '其他'])
all_owners = sorted([o for o in df['负责人'].unique().tolist() if o and o != '其他'])
all_lines = sorted([l for l in df['品线'].unique().tolist() if l and l != '其他'])
filter_opts_g = ['我们部门'] + all_groups + ['其他', '全部数据'] if all_groups else ['我们部门', '其他', '全部数据']
filter_opts_o = ['我们部门'] + all_owners + ['其他', '全部数据'] if all_owners else ['我们部门', '其他', '全部数据']
filter_opts_l = ['我们部门'] + all_lines + ['其他', '全部数据'] if all_lines else ['我们部门', '其他', '全部数据']

col_ff1, col_ff2, col_ff3 = st.columns(3)
with col_ff1:
    sel_group = st.selectbox('小组', filter_opts_g, key='ad_group')
with col_ff2:
    sel_owner = st.selectbox('负责人', filter_opts_o, key='ad_owner')
with col_ff3:
    sel_line = st.selectbox('品线', filter_opts_l, key='ad_line')

# 筛选
col_f1, col_f2 = st.columns(2)
with col_f1:
    status_filter = st.selectbox("筛选状态", ['全部', '超标', '正常'], key='ad_status_filter')
with col_f2:
    sort_by = st.selectbox("排序依据",
        ['本月广告费', '当前广告占比', '月销售额', 'ACOS'],
        key='ad_sort_by')

df_display = df.copy()
if sel_group and sel_group not in ('我们部门', '其他', '全部数据'):
    df_display = df_display[df_display['小组'] == sel_group]
elif sel_group == '其他':
    df_display = df_display[df_display['小组'] == '其他']
elif sel_group == '我们部门':
    df_display = df_display[df_display['小组'] != '其他']

if sel_owner and sel_owner not in ('我们部门', '其他', '全部数据'):
    df_display = df_display[df_display['负责人'] == sel_owner]
elif sel_owner == '其他':
    df_display = df_display[df_display['负责人'] == '其他']
elif sel_owner == '我们部门':
    df_display = df_display[df_display['负责人'] != '其他']

if sel_line and sel_line not in ('我们部门', '其他', '全部数据'):
    df_display = df_display[df_display['品线'] == sel_line]
elif sel_line == '其他':
    df_display = df_display[df_display['品线'] == '其他']
elif sel_line == '我们部门':
    df_display = df_display[df_display['品线'] != '其他']

if status_filter == '超标':
    df_display = df_display[df_display['是否超标'] == '⚠️ 是']
elif status_filter == '正常':
    df_display = df_display[df_display['是否超标'] == '✅ 否']

if sel_group != '全部数据' and sel_owner != '全部数据':
    df_display = df_display[df_display['产品名'] != '其他']

df_display = df_display.sort_values(sort_by, ascending=False)

display_cols = df_display.copy()
display_cols['月销售额'] = display_cols['月销售额'].apply(lambda x: f"${x:,.0f}")
display_cols['本月广告费'] = display_cols['本月广告费'].apply(lambda x: f"${x:,.0f}")
display_cols['当前广告占比'] = display_cols['当前广告占比'].apply(lambda x: f"{x:.1%}")
display_cols['日均预算建议'] = display_cols['日均预算建议'].apply(lambda x: f"${x:,.0f}/天")
display_cols['ACOS'] = display_cols['ACOS'].apply(lambda x: f"{x:.1%}")
display_cols['点击率(CTR)'] = display_cols['点击率(CTR)'].apply(lambda x: f"{x:.2%}")
display_cols['转化率(CVR)'] = display_cols['转化率(CVR)'].apply(lambda x: f"{x:.1%}")

st.dataframe(
    display_cols[['SKU', '产品名', '负责人', '月销售额', '本月广告费',
                   '当前广告占比', '日均预算建议', 'ACOS',
                   '点击率(CTR)', '转化率(CVR)', '是否超标']],
    use_container_width=True, hide_index=True,
    column_config={
        '是否超标': st.column_config.TextColumn(
            '是否超标',
            help='⚠️ 是=广告占比超过目标'
        )
    }
)

st.divider()
st.caption("广告花费建议 · 每周更新数据 | 默认目标广告占比10%，可根据实际情况调整")
