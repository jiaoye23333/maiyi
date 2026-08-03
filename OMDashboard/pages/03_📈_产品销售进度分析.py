import streamlit as st
import os, sys, re
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

from utils.db_progress import (
    has_progress_data, get_business_report, get_targets,
    get_cost_profit, get_ad_report, get_progress_owners, get_last_month
)

st.set_page_config(page_title="产品销售进度分析", page_icon="📈", layout="wide")
if not has_progress_data():
    st.warning("⚠️ 尚未上传进度分析数据，请先前往 📤 数据上传 页面")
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
    .cost-card { background: #f8f9fa; border-radius: 8px; padding: 12px 16px; margin: 4px 0; }
    .cost-label { font-size: 12px; color: #888; }
    .cost-value { font-size: 14px; font-weight: 600; }
    .over-budget { color: #e74c3c; }
    .under-budget { color: #2ecc71; }
</style>
""", unsafe_allow_html=True)

# ===== 加载数据 =====
br_data = get_business_report()
target_data = get_targets()
cp_data = get_cost_profit()
ad_data = get_ad_report()
owner_data = get_progress_owners()
lm_data = get_last_month()

# ASIN负责人表映射（始终优先于 target/all order 等数据源）
owner_info_by_sku = {}
owner_info_by_asin = {}
for o in owner_data:
    info = {
        'owner': o['owner'] or '',
        'group_name': o.get('group_name', '') or '',
        'category': o['product_category'] or '',
        'subcategory': o['product_subcategory'] or '',
    }
    if o['sku']:
        owner_info_by_sku[o['sku']] = info
    if o['asin']:
        owner_info_by_asin[o['asin']] = info

# ===== 产品名映射 =====
name_map_by_sku_progress = {}
name_map_by_asin_progress = {}
for o in owner_data:
    if o['sku'] and o.get('product_name', ''):
        name_map_by_sku_progress[o['sku']] = o['product_name']
    if o['asin'] and o.get('product_name', ''):
        name_map_by_asin_progress[o['asin']] = o['product_name']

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

# ===== 数据处理 =====
# 汇总成本利润
cp_by_sku = {}
for cp in cp_data:
    sku = cp['sku']
    if sku not in cp_by_sku:
        cp_by_sku[sku] = {k: 0 for k in cp.keys() if k not in ('upload_time', 'id')}
        cp_by_sku[sku].update({'sku': sku, 'product_name': cp['product_name'],
                                'asin': cp['asin'], 'owner': cp['owner'],
                                'group_name': cp['group_name']})
    for k in ['units_sold', 'sales_amount', 'promotion_cost', 'ad_cost', 'ams_ad_cost',
              'dsp_ad_cost', 'account_fee', 'purchase_cost', 'shipping_cost',
              'oversea_shipping', 'replacement_cost', 'fba_fee', 'commission',
              'storage_fee', 'long_term_storage', 'oversea_storage', 'return_cost',
              'offsite_promo', 'review_cost', 'deal_cost', 'tax_cost',
              'overcapacity_fee', 'config_fee', 'digital_fee', 'gross_profit', 'net_profit']:
        cp_by_sku[sku][k] = cp_by_sku[sku].get(k, 0) + (cp.get(k) or 0)

# 上月数据汇总
lm_by_sku = {}
for lm in lm_data:
    sku = lm['sku']
    if sku not in lm_by_sku:
        lm_by_sku[sku] = {'units_sold': 0, 'sales_amount': 0}
    lm_by_sku[sku]['units_sold'] += lm['units_sold']
    lm_by_sku[sku]['sales_amount'] += lm['sales_amount']

# 目标数据
target_by_sku = {t['sku']: t for t in target_data}
has_target = len(target_data) > 0

# 业务报告按ASIN汇总
br_by_asin = {}
parent_asin_by_child = {}
parent_name_by_asin = {}  # parent_asin → 中文名
for br in br_data:
    a = br['child_asin']
    if a not in br_by_asin:
        br_by_asin[a] = {'sessions': 0, 'page_views': 0, 'ordered_units': 0, 'ordered_sales': 0}
    for k in ['sessions', 'page_views', 'ordered_units', 'ordered_sales']:
        br_by_asin[a][k] += br[k]
    # 父体映射（取第一条）
    if a and br['parent_asin'] and a not in parent_asin_by_child:
        parent_asin_by_child[a] = br['parent_asin']
        # 父体名称：优先从ASIN负责人表找中文名，其次用业务报告标题
        p_asin = br['parent_asin']
        p_name = owner_info_by_asin.get(p_asin, {}).get('subcategory', '') or br.get('title', '') or p_asin
        parent_name_by_asin[p_asin] = p_name[:50]

# 父体名称映射：SKU/ASIN → 中文父体名称
# 优先用当月销售目标中的 parent 列（可能是中文名），其次从 business_report 匹配
parent_name_by_sku = {}
for t in target_data:
    if t.get('parent', '') and t.get('sku', ''):
        parent_name_by_sku[t['sku']] = t['parent']
for t in target_data:
    if t.get('parent', '') and t.get('asin', ''):
        if t['asin'] not in parent_name_by_sku.values():
            parent_name_by_sku[t['asin']] = t['parent']

# 构建汇总行
sku_rows = []
for sku, cp in cp_by_sku.items():
    tgt = target_by_sku.get(sku, {})
    br = br_by_asin.get(cp['asin'], {})
    lm = lm_by_sku.get(sku, {})

    total_fixed_cost = sum(cp[k] for k in ['purchase_cost', 'shipping_cost', 'fba_fee',
                                            'commission', 'storage_fee'])
    total_var_cost = sum(cp[k] for k in ['promotion_cost', 'ad_cost', 'ams_ad_cost',
                                          'dsp_ad_cost', 'return_cost', 'deal_cost',
                                          'offsite_promo', 'config_fee'])
    total_cost = total_fixed_cost + total_var_cost
    profit = cp['sales_amount'] - total_cost if cp['sales_amount'] > 0 else 0
    profit_margin = profit / cp['sales_amount'] if cp['sales_amount'] > 0 else 0

    sales = cp['sales_amount']
    ratios = {
        '采购成本': cp['purchase_cost'] / sales if sales > 0 else 0,
        '广告费': (cp['ad_cost'] + cp['ams_ad_cost'] + cp['dsp_ad_cost']) / sales if sales > 0 else 0,
        '促销费': cp['promotion_cost'] / sales if sales > 0 else 0,
        'FBA运费': cp['fba_fee'] / sales if sales > 0 else 0,
        '平台佣金': cp['commission'] / sales if sales > 0 else 0,
        '仓储费': cp['storage_fee'] / sales if sales > 0 else 0,
        '头程物流': cp['shipping_cost'] / sales if sales > 0 else 0,
        '退货费': cp['return_cost'] / sales if sales > 0 else 0,
        'Deal费用': cp['deal_cost'] / sales if sales > 0 else 0,
        '入库配置': cp['config_fee'] / sales if sales > 0 else 0,
    }

    tu = tgt.get('target_units', 0) or 0
    ts = tgt.get('target_sales', 0) or 0
    tp = tgt.get('target_profit', 0) or 0
    unit_ach = cp['units_sold'] / tu if tu > 0 else None
    sales_ach = cp['sales_amount'] / ts if ts > 0 else None

    # 成本占比 vs 目标
    target_ratios = {
        '广告费': tgt.get('target_ad_ratio', 0) or 0,
        '促销费': tgt.get('target_promo_ratio', 0) or 0,
        '仓储费': tgt.get('target_storage_ratio', 0) or 0,
        '尾程/退货': (tgt.get('target_shipping_ratio', 0) or 0) + (tgt.get('target_return_ratio', 0) or 0),
        '入库配置': tgt.get('target_config_ratio', 0) or 0,
    }

    def ach_lv(v):
        if v is None: return '—'
        if v >= 1.0: return '✅ 达标'
        if v >= 0.8: return '🟡 接近'
        if v >= 0.5: return '🟠 落后'
        return '🔴 危险'

    # === 始终以 ASIN负责人表 的负责人/小组为准 ===
    owner_info = owner_info_by_sku.get(sku, {}) or owner_info_by_asin.get(cp['asin'], {})
    owner = owner_info.get('owner', '') or cp.get('owner', '') or ''
    group = owner_info.get('group_name', '') or cp.get('group_name', '') or ''

    # 流量环比
    sessions = br.get('sessions', 0) or 0
    prev_sessions = lm.get('units_sold', 0) or 0
    session_mom = (sessions - prev_sessions) / prev_sessions if prev_sessions > 0 else None

    sku_rows.append({
        'SKU': sku, '产品名': cp['product_name'][:28], 'ASIN': cp['asin'],
        '父体': parent_name_by_sku.get(sku, '') or parent_name_by_asin.get(
            parent_asin_by_child.get(cp['asin'], ''), parent_asin_by_child.get(cp['asin'], '')),
        '品线': owner_info.get('subcategory', '') or cp.get('product_name', '')[:20],
        '负责人': owner, '小组': group,
        '实际销量': cp['units_sold'], '实际销额': cp['sales_amount'],
        '实际利润': round(profit, 2), '利润率': round(profit_margin, 4),
        '目标销量': tu, '目标销额': ts,
        '销量达成': round(unit_ach, 4) if unit_ach is not None else None,
        '销额达成': round(sales_ach, 4) if sales_ach is not None else None,
        '销量等级': ach_lv(unit_ach), '销额等级': ach_lv(sales_ach),
        '会话数': sessions, '上月销量': prev_sessions,
        '流量环比': round(session_mom, 4) if session_mom is not None else None,
        **{f'{k}占比': round(v, 4) for k, v in ratios.items()},
        **{f'目标{k}': round(v, 4) for k, v in target_ratios.items()},
    })

# ===== 产品名统一解析 =====
for r in sku_rows:
    sku = r['SKU']
    asin = r['ASIN']
    resolved = _resolve_name(sku, asin, name_map_by_sku_progress, name_map_by_asin_progress)
    r['产品名'] = resolved[:28]
    if resolved == '其他':
        r['负责人'] = '其他'
        r['小组'] = '其他'

# "其他"产品排到底部
sku_rows.sort(key=lambda r: (1 if r['产品名'] == '其他' else 0, r['产品名']))

df = pd.DataFrame(sku_rows)

# 计算时间进度
day_of_month = datetime.now().day
days_in_month = 31  # 7月
time_progress = day_of_month / days_in_month

col_title, col_filters = st.columns([2, 5])
with col_title:
    st.title("📈 产品销售进度分析")
with col_filters:
    all_groups = sorted([g for g in df['小组'].unique().tolist() if g and g != '其他'])
    all_owners = sorted([o for o in df['负责人'].unique().tolist() if o and o != '其他'])
    all_lines = sorted([l for l in df['品线'].unique().tolist() if l and l != '其他'])
    all_parents = sorted([p for p in df['父体'].unique().tolist() if p and p != '其他'])
    filter_opts_g = ['我们部门'] + all_groups + ['其他', '全部数据'] if all_groups else ['我们部门', '其他', '全部数据']
    filter_opts_o = ['我们部门'] + all_owners + ['其他', '全部数据'] if all_owners else ['我们部门', '其他', '全部数据']
    filter_opts_l = ['我们部门'] + all_lines + ['其他', '全部数据'] if all_lines else ['我们部门', '其他', '全部数据']
    filter_opts_p = ['我们部门'] + all_parents + ['其他', '全部数据'] if all_parents else ['我们部门', '其他', '全部数据']

    col_f1, col_f2, col_f3, col_f4 = st.columns(4)
    with col_f1:
        sel_group = st.selectbox('小组', filter_opts_g, key='g_group')
    with col_f2:
        sel_owner = st.selectbox('负责人', filter_opts_o, key='g_owner')
    with col_f3:
        sel_line = st.selectbox('品线', filter_opts_l, key='g_line')
    with col_f4:
        sel_parent = st.selectbox('父体', filter_opts_p, key='g_parent')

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

if sel_parent and sel_parent not in ('我们部门', '其他', '全部数据'):
    df_filtered = df_filtered[df_filtered['父体'] == sel_parent]
elif sel_parent == '其他':
    df_filtered = df_filtered[df_filtered['父体'] == '其他']
elif sel_parent == '我们部门':
    df_filtered = df_filtered[df_filtered['父体'] != '其他']

if sel_group != '全部数据' and sel_owner != '全部数据' and sel_line != '全部数据':
    df_filtered = df_filtered[df_filtered['产品名'] != '其他']

st.markdown(f"""
<div style="font-size:13px;color:#666;margin-bottom:12px">
当前筛选：共 {len(df_filtered)} 个SKU
</div>""", unsafe_allow_html=True)

st.divider()

# =============================
# 1. 时间进度 + KPI概览（基于筛选）
# =============================
st.markdown('<div class="section-title">📌 本月进度概览</div>', unsafe_allow_html=True)

# 时间进度条
st.markdown(f"""
<div style="margin-bottom:16px">
<div style="display:flex;justify-content:space-between;font-size:13px;color:#666">
<span>📅 时间进度</span><span>{day_of_month}/{days_in_month}天 ({time_progress:.1%})</span>
</div>
<div style="background:#f0f0f0;border-radius:8px;height:10px;margin:4px 0;overflow:hidden">
<div style="background:linear-gradient(90deg,#3498db,#2ecc71);width:{time_progress*100}%;height:10px;border-radius:8px"></div>
</div>
</div>
""", unsafe_allow_html=True)

total_sales = df_filtered['实际销额'].sum(); total_units = df_filtered['实际销量'].sum()
total_profit = df_filtered['实际利润'].sum()

overall_sales_ach = None; overall_units_ach = None
if has_target:
    ts = df_filtered['目标销额'].sum(); tu = df_filtered['目标销量'].sum()
    overall_sales_ach = total_sales / ts if ts > 0 else 0
    overall_units_ach = total_units / tu if tu > 0 else 0

col_k1, col_k2, col_k3, col_k4 = st.columns(4)
with col_k1:
    st.markdown(f'<div class="kpi-card success"><div class="kpi-label">📦 总销量</div><div class="kpi-value">{total_units:,.0f}</div></div>', unsafe_allow_html=True)
with col_k2:
    st.markdown(f'<div class="kpi-card info"><div class="kpi-label">💰 总销额</div><div class="kpi-value">${total_sales:,.0f}</div></div>', unsafe_allow_html=True)
with col_k3:
    pm = total_profit / total_sales * 100 if total_sales > 0 else 0
    color = 'success' if pm > 10 else 'warning' if pm > 0 else 'danger'
    st.markdown(f'<div class="kpi-card {color}"><div class="kpi-label">📊 总利润</div><div class="kpi-value">${total_profit:,.0f}</div><div class="kpi-delta">利润率 {pm:.1f}%</div></div>', unsafe_allow_html=True)
with col_k4:
    if overall_sales_ach:
        c = '#2ecc71' if overall_sales_ach >= 0.8 else '#f39c12' if overall_sales_ach >= 0.5 else '#e74c3c'
        st.markdown(f'<div class="kpi-card"><div class="kpi-label">📈 达成率（当前进度{time_progress:.1%}）</div><div class="kpi-value" style="color:{c}">{overall_sales_ach:.1%}</div><div class="kpi-delta">销量达成 {overall_units_ach:.1%} · {"⏱ 进度正常" if overall_sales_ach >= time_progress else "⚠️ 落后进度"}</div></div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="kpi-card"><div class="kpi-label">📈 达成率</div><div class="kpi-value" style="color:#888">—</div><div class="kpi-delta">请上传目标数据</div></div>', unsafe_allow_html=True)

st.divider()

# =============================
# 2. 成本占比对比分析（核心功能）
# =============================
st.markdown('<div class="section-title">📊 各项费用占比 vs 目标</div>', unsafe_allow_html=True)
st.caption("🔴 红色=超预算  🟢 绿色=在预算内  低于时间进度(红色条)的占比项是本月需优化的重点")

if has_target:
    # 汇总实际占比 vs 目标占比
    cost_items = ['采购成本', '广告费', '促销费', 'FBA运费', '平台佣金',
                  '仓储费', '头程物流', '退货费', 'Deal费用', '入库配置']
    target_map = {'广告费': '目标广告费', '促销费': '目标促销费', '仓储费': '目标仓储费',
                  '尾程/退货': '目标尾程/退货', '入库配置': '目标入库配置'}

    total_sales_all = df_filtered['实际销额'].sum()

    # 计算各个SKU的实际占比（加权平均）
    actual_ratios = {}
    for item in cost_items:
        col = f'{item}占比'
        if col in df_filtered.columns:
            # 加权平均
            weighted = sum(df_filtered[col] * df_filtered['实际销额']) / total_sales_all if total_sales_all > 0 else 0
            actual_ratios[item] = weighted

    # 目标占比（取有目标数据的SKU的加权平均）
    target_ratios = {}
    for item, tgt_col in [('广告费', '目标广告费'), ('促销费', '目标促销费'),
                           ('仓储费', '目标仓储费'), ('入库配置', '目标入库配置')]:
        if tgt_col in df_filtered.columns and has_target:
            weighted = sum(df_filtered[tgt_col] * df_filtered['实际销额']) / total_sales_all if total_sales_all > 0 else 0
            target_ratios[item] = weighted

    # 显示占比对比表
    cols = st.columns(len(cost_items))
    for i, item in enumerate(cost_items):
        actual = actual_ratios.get(item, 0)
        target = target_ratios.get(item, None)
        with cols[i]:
            diff = actual - target if target is not None else None
            over = diff > 0.01 if diff is not None else False
            st.markdown(f"""
            <div class="cost-card">
                <div class="cost-label">{item}</div>
                <div class="cost-value {'over-budget' if over else 'under-budget'}">{actual:.1%}</div>
                <div style="font-size:11px;color:#999">
                    {("目标" + format(target, ".1%")) if target else "无目标"}
                    {f'<span style="color:{"#e74c3c" if over else "#2ecc71"}">{"↑" if over else "↓"}{abs(diff):.1%}</span>' if diff is not None else ''}
                </div>
            </div>
            """, unsafe_allow_html=True)

    st.divider()

    # 超支占比明细表
    st.markdown("**🔍 各SKU费用占比超预算明细**")
    ratio_cols = [f'{c}占比' for c in cost_items[:7]]  # 前7项主要成本
    tgt_cols = [f'目标{c}' for c in ['广告费', '促销费', '仓储费', '入库配置']]

    display_ratio = df_filtered[['SKU', '产品名', '负责人'] + ratio_cols[:5] + tgt_cols[:3]].copy()
    for c in ratio_cols[:5]:
        if c in display_ratio.columns:
            display_ratio[c] = display_ratio[c].apply(lambda x: f"{x:.1%}" if isinstance(x, (int, float)) else x)
    for c in tgt_cols[:3]:
        if c in display_ratio.columns:
            display_ratio[c] = display_ratio[c].apply(lambda x: f"{x:.1%}" if isinstance(x, (int, float)) else x)

    st.dataframe(display_ratio, use_container_width=True, hide_index=True)

    st.info("🔍 **红色=实际占比高于目标，需重点关注优化**")
else:
    st.info("📌 上传'当月销售目标'Sheet后即可显示各项费用占比对比分析")

st.divider()

# =============================
# 3. 进度明细表（基于全局筛选 + 达成状态过滤）
# =============================
st.markdown('<div class="section-title">📋 SKU销售进度明细</div>', unsafe_allow_html=True)

# 额外过滤：达成状态（仅在有目标数据时）
df_table = df_filtered.copy()
if has_target:
    opts = {'全部': '全部', '🔴 危险': '危险(<50%)', '🟠 落后': '落后(50-80%)',
            '🟡 接近': '接近(80-100%)', '✅ 达标': '达标(≥100%)'}
    sel_ach = st.selectbox('达成状态', list(opts.values()), key='p_ach')
    if sel_ach != '全部':
        kv = {v: k for k, v in opts.items()}
        df_table = df_table[df_table['销额等级'] == kv[sel_ach]]

disp = df_table.copy()
disp['实际销额$'] = disp['实际销额'].apply(lambda x: f"${x:,.0f}")
disp['利润率%'] = disp['利润率'].apply(lambda x: f"{x:.1%}")

show_cols = ['SKU', '产品名', '父体', '品线', '负责人', '小组', '实际销量', '实际销额$',
             '利润率%', '销量等级', '销额等级']

if has_target:
    disp['销额达成%'] = disp['销额达成'].apply(lambda x: f"{x:.1%}" if pd.notna(x) else '-')
    show_cols = ['SKU', '产品名', '父体', '品线', '负责人', '小组', '实际销量', '实际销额$',
                 '销额达成%', '销量等级', '销额等级', '利润率%']

    def cl(v):
        if '达标' in str(v): return 'color:#2ecc71;font-weight:600'
        if '接近' in str(v): return 'color:#f39c12;font-weight:600'
        if '落后' in str(v): return 'color:#e67e22;font-weight:600'
        if '危险' in str(v): return 'color:#e74c3c;font-weight:600'
        return ''
    st.dataframe(disp[show_cols].style.map(cl, subset=['销量等级', '销额等级']),
                 use_container_width=True, hide_index=True)
else:
    st.dataframe(disp[show_cols], use_container_width=True, hide_index=True)

st.divider()

# =============================
# 4. 可视化
# =============================
st.markdown('<div class="section-title">📊 可视化分析</div>', unsafe_allow_html=True)

col_c1, col_c2 = st.columns(2)
with col_c1:
    if has_target:
        cdf = df_filtered[df_filtered['销量达成'].notna()].copy()
        cdf['达成%'] = cdf['销量达成'] * 100
        cdf = cdf.sort_values('达成%', ascending=True).tail(15)
        fig = px.bar(cdf, x='达成%', y='SKU', color='达成%',
                     color_continuous_scale=['red', 'yellow', 'green'],
                     title="销量达成率排名（底部）")
        fig.add_vline(x=100, line_dash="dash", line_color="green")
        fig.update_layout(height=380, margin=dict(l=20, r=20, t=40, b=20))
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("📌 上传目标数据后可查看达成率图表")
with col_c2:
    top10 = df_filtered.nlargest(10, '实际销额')
    fig2 = px.pie(top10, values='实际销额', names='SKU', title="Top10 销售额SKU占比")
    fig2.update_traces(textinfo='label+percent', textposition='inside')
    fig2.update_layout(height=380, margin=dict(l=20, r=20, t=40, b=20))
    st.plotly_chart(fig2, use_container_width=True)

st.divider()
st.caption("产品销售进度分析 · 每周更新 · 各项占比为实际值/实际销额的百分比，与目标占比对比可定位超支项")
