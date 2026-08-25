import streamlit as st
import os, sys, re
import pandas as pd
from datetime import datetime

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

from utils.db_progress import (
    has_progress_data, get_business_report, get_targets,
    get_cost_profit, get_ad_report, get_progress_owners, get_last_month
)
from utils.echarts_utils import st_echarts, PRIMARY, SUCCESS, DANGER, WARNING

st.set_page_config(page_title="产品销售进度分析", page_icon="📈", layout="wide")
if not has_progress_data():
    st.warning("⚠️ 尚未上传进度分析数据，请先前往 📤 数据上传 页面")
    st.stop()

st.markdown("""
<style>
:root{
  --bg:#f0f2f5;--card:#fff;--primary:#2563eb;--primary-l:#dbeafe;--success:#10b981;
  --success-l:#d1fae5;--danger:#ef4444;--danger-l:#fee2e2;--warning:#f59e0b;--warning-l:#fef3c7;
  --text:#1e293b;--text2:#64748b;--border:#e2e8f0;--shadow:0 1px 3px rgba(0,0,0,.08);--radius:10px;
}
/* ===== 渐变头部 ===== */
.dash-header{background:linear-gradient(135deg,#1e3a5f,#2563eb);color:#fff;padding:18px 26px;
             border-radius:12px;margin-bottom:16px;box-shadow:0 2px 10px rgba(37,99,235,.25)}
.dash-header h1{font-size:22px;font-weight:700;display:flex;align-items:center;gap:10px;margin:0}
.dash-header .sub{font-size:13px;opacity:.9;margin-top:5px;line-height:1.6}
/* ===== 筛选栏 ===== */
.filter-bar{background:#fff;padding:12px 16px;border:1px solid var(--border);border-radius:var(--radius);
            box-shadow:var(--shadow);margin-bottom:16px}
.filter-hint{font-size:13px;color:var(--text2);text-align:right}
/* ===== 模块卡片 ===== */
.module{background:var(--card);border-radius:var(--radius);box-shadow:var(--shadow);margin-bottom:20px;overflow:hidden}
.module-head{padding:12px 20px;background:linear-gradient(90deg,#dbeafe 0%,#eff6ff 55%,#f8fafc 100%);
             border-bottom:2px solid #93c5fd;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px}
.module-head h2{font-size:16px;font-weight:800;color:#1e40af;display:flex;align-items:center;gap:8px;margin:0}
.module-head .tag{font-size:11px;padding:2px 10px;border-radius:4px;background:var(--primary);color:#fff;font-weight:700;white-space:nowrap}
.module-head .note{font-size:12px;color:#475569}
.module-body{padding:16px 20px}
/* ===== KPI卡片 ===== */
.kpi-row{display:flex;gap:14px;flex-wrap:wrap}
.kpi-card{flex:1;min-width:160px;background:#fff;border:1px solid var(--border);border-radius:var(--radius);
          padding:14px 16px;box-shadow:var(--shadow);border-top:3px solid var(--primary)}
.kpi-card.green{border-top-color:var(--success)}
.kpi-card.red{border-top-color:var(--danger)}
.kpi-card.orange{border-top-color:var(--warning)}
.kpi-card.blue{border-top-color:var(--primary)}
.kpi-label{font-size:12px;color:var(--text2);margin-bottom:4px}
.kpi-value{font-size:24px;font-weight:700;color:var(--text)}
.kpi-value.pos{color:var(--success)}.kpi-value.neg{color:var(--danger)}
.kpi-delta{font-size:12px;margin-top:2px;color:var(--text2)}
/* ===== 进度条 ===== */
.prog-row{display:flex;justify-content:space-between;font-size:13px;color:var(--text2);margin-bottom:6px}
.prog-bar{background:#eef2f7;border-radius:8px;height:12px;overflow:hidden;position:relative}
.prog-fill{background:linear-gradient(90deg,#2563eb,#10b981);height:100%;border-radius:8px;transition:width .5s}
.prog-mark{position:absolute;top:-2px;bottom:-2px;width:2px;background:#ef4444}
/* ===== 汇总小卡片 ===== */
.sum-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}
.sum-card{background:#f8fafc;border-radius:8px;padding:12px 14px;border:1px solid var(--border)}
.sum-card .v{font-size:18px;font-weight:700}
.sum-card .l{font-size:11px;color:var(--text2);margin-top:2px}
/* ===== 排名表 ===== */
.rank-table-wrap{max-height:360px;overflow-y:auto;border:1px solid var(--border);border-radius:8px}
.rank-table{width:100%;border-collapse:collapse;font-size:12.5px}
.rank-table th{padding:8px 10px;text-align:left;font-weight:600;color:var(--text2);background:#f8fafc;
                border-bottom:2px solid var(--border);position:sticky;top:0;z-index:5}
.rank-table td{padding:7px 10px;border-bottom:1px solid #f1f5f9;text-align:left}
.rank-table tbody tr:hover{background:#f8fafc}
.rank-table .num{text-align:right;font-variant-numeric:tabular-nums}
.rk{display:inline-block;width:22px;height:22px;line-height:22px;text-align:center;border-radius:50%;
    font-size:11px;font-weight:700;color:#fff;background:#cbd5e1}
.rk-1{background:#f59e0b}.rk-2{background:#94a3b8}.rk-3{background:#d97706}
/* ===== 徽章 ===== */
.badge{display:inline-block;padding:2px 8px;border-radius:4px;font-size:11px;font-weight:600;white-space:nowrap}
.badge-blue{background:var(--primary-l);color:var(--primary)}
.badge-green{background:var(--success-l);color:var(--success)}
.badge-red{background:var(--danger-l);color:var(--danger)}
.badge-orange{background:var(--warning-l);color:var(--warning)}
.badge-gray{background:#f1f5f9;color:var(--text2)}
/* ===== 通用 ===== */
.pos{color:var(--success);font-weight:600}.neg{color:var(--danger);font-weight:600}
.section-title{font-size:14px;font-weight:600;color:var(--text);margin:14px 0 8px;padding-left:10px;border-left:3px solid var(--primary)}
.cost-card{background:#f8fafc;border:1px solid var(--border);border-radius:8px;padding:12px 14px;margin:4px 0}
.cost-label{font-size:12px;color:var(--text2)}
.cost-value{font-size:15px;font-weight:700}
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

# ===== 渐变头部 =====
st.markdown(f"""
<div class="dash-header">
  <h1>📈 产品销售进度分析</h1>
  <div class="sub">月度销售达成 · 成本占比监控 · 数据更新于 {datetime.now().strftime('%Y-%m-%d')}</div>
</div>
""", unsafe_allow_html=True)

# ===== 筛选栏 =====
all_groups = sorted([g for g in df['小组'].unique().tolist() if g and g != '其他'])
all_owners = sorted([o for o in df['负责人'].unique().tolist() if o and o != '其他'])
all_lines = sorted([l for l in df['品线'].unique().tolist() if l and l != '其他'])
all_parents = sorted([p for p in df['父体'].unique().tolist() if p and p != '其他'])
filter_opts_g = ['我们部门'] + all_groups + ['其他', '全部数据'] if all_groups else ['我们部门', '其他', '全部数据']
filter_opts_o = ['我们部门'] + all_owners + ['其他', '全部数据'] if all_owners else ['我们部门', '其他', '全部数据']
filter_opts_l = ['我们部门'] + all_lines + ['其他', '全部数据'] if all_lines else ['我们部门', '其他', '全部数据']
filter_opts_p = ['我们部门'] + all_parents + ['其他', '全部数据'] if all_parents else ['我们部门', '其他', '全部数据']

with st.container(border=True):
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
<div style="font-size:13px;color:#64748b;margin-bottom:12px">当前筛选：共 <b>{len(df_filtered)}</b> 个SKU</div>
""", unsafe_allow_html=True)

# =============================
# 1. 时间进度 + KPI概览（基于筛选）
# =============================
st.markdown("""
<div class="module">
<div class="module-head">
  <h2><span class="tag">模块1</span> 本月进度概览</h2>
  <span class="note">基于当前筛选结果</span>
</div>
<div class="module-body">
""", unsafe_allow_html=True)

# 时间进度条
st.markdown(f"""
<div style="margin-bottom:14px">
<div class="prog-row"><span>📅 时间进度</span><span>{day_of_month}/{days_in_month}天 ({time_progress:.1%})</span></div>
<div class="prog-bar"><div class="prog-fill" style="width:{time_progress*100}%"></div></div>
</div>
""", unsafe_allow_html=True)

total_sales = df_filtered['实际销额'].sum(); total_units = df_filtered['实际销量'].sum()
total_profit = df_filtered['实际利润'].sum()

overall_sales_ach = None; overall_units_ach = None
if has_target:
    ts = df_filtered['目标销额'].sum(); tu = df_filtered['目标销量'].sum()
    overall_sales_ach = total_sales / ts if ts > 0 else 0
    overall_units_ach = total_units / tu if tu > 0 else 0

kpi_cards = []
kpi_cards.append(f'<div class="kpi-card blue"><div class="kpi-label">📦 总销量</div><div class="kpi-value">{total_units:,.0f}</div></div>')
kpi_cards.append(f'<div class="kpi-card green"><div class="kpi-label">💰 总销额</div><div class="kpi-value">${total_sales:,.0f}</div></div>')
pm = total_profit / total_sales * 100 if total_sales > 0 else 0
pc = 'green' if pm > 10 else 'orange' if pm > 0 else 'red'
psign = 'pos' if pm >= 0 else 'neg'
kpi_cards.append(f'<div class="kpi-card {pc}"><div class="kpi-label">📊 总利润</div><div class="kpi-value {psign}">${total_profit:,.0f}</div><div class="kpi-delta">利润率 {pm:.1f}%</div></div>')
if overall_sales_ach:
    ac = 'green' if overall_sales_ach >= 0.8 else 'orange' if overall_sales_ach >= 0.5 else 'red'
    ok = '✅ 进度正常' if overall_sales_ach >= time_progress else '⚠️ 落后进度'
    kpi_cards.append(f'<div class="kpi-card {ac}"><div class="kpi-label">📈 达成率（时间进度{time_progress:.1%}）</div>'
                     f'<div class="kpi-value">{overall_sales_ach:.1%}</div><div class="kpi-delta">销量达成 {overall_units_ach:.1%} · {ok}</div></div>')
else:
    kpi_cards.append(f'<div class="kpi-card blue"><div class="kpi-label">📈 达成率</div><div class="kpi-value" style="color:#94a3b8">—</div><div class="kpi-delta">请上传目标数据</div></div>')
st.markdown('<div class="kpi-row">' + ''.join(kpi_cards) + '</div>', unsafe_allow_html=True)

st.markdown('</div></div>', unsafe_allow_html=True)

# =============================
# 2. 成本占比对比分析（核心功能）
# =============================
st.markdown("""
<div class="module">
<div class="module-head">
  <h2><span class="tag">模块2</span> 各项费用占比 vs 目标</h2>
  <span class="note">🔴 超预算 · 🟢 在预算内 · 低于时间进度(红色条)的占比项是本月需优化的重点</span>
</div>
<div class="module-body">
""", unsafe_allow_html=True)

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

    # 显示占比对比（汇总小卡片网格）
    st.markdown('<div class="sum-grid">', unsafe_allow_html=True)
    for item in cost_items:
        actual = actual_ratios.get(item, 0)
        target = target_ratios.get(item, None)
        diff = actual - target if target is not None else None
        over = diff > 0.01 if diff is not None else False
        v_cls = 'neg' if over else 'pos'
        badge_html = ''
        if diff is not None:
            b_cls = 'badge-red' if over else 'badge-green'
            arrow = '↑' if over else '↓'
            badge_html = f'<span class="badge {b_cls}">{arrow}{abs(diff):.1%}</span>'
        tgt_html = f'目标 {target:.1%}' if target is not None else '无目标'
        st.markdown(f'<div class="sum-card"><div class="l">{item}</div>'
                    f'<div class="v {v_cls}">{actual:.1%}</div>'
                    f'<div style="font-size:11px;color:#94a3b8;margin-top:4px">{tgt_html} {badge_html}</div></div>',
                    unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

    st.markdown('<div class="section-title">🔍 各SKU费用占比超预算明细</div>', unsafe_allow_html=True)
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

st.markdown('</div></div>', unsafe_allow_html=True)

# =============================
# 2.5 本周达成摘要（固定模板）
# =============================
st.markdown("""
<div class="module">
<div class="module-head">
  <h2><span class="tag">摘要</span> 本周达成摘要</h2>
  <span class="note">规则模板自动生成 · 每周更新数据源后刷新即可</span>
</div>
<div class="module-body">
""", unsafe_allow_html=True)

_sum_items = []
if len(df_filtered) > 0:
    if has_target and overall_sales_ach is not None:
        if overall_sales_ach >= 1.0:
            _v = f'✅ 整体销额达成 <b>{overall_sales_ach:.0%}</b>，已达成目标'
        elif overall_sales_ach >= time_progress:
            _v = f'🟢 整体销额达成 <b>{overall_sales_ach:.0%}</b>，领先时间进度({time_progress:.0%})'
        elif overall_sales_ach >= 0.8:
            _v = f'🟡 整体销额达成 <b>{overall_sales_ach:.0%}</b>，略落后时间进度({time_progress:.0%})'
        else:
            _v = f'🔴 整体销额达成 <b>{overall_sales_ach:.0%}</b>，明显落后时间进度({time_progress:.0%})'
    else:
        _v = f'📌 总销额 ${total_sales:,.0f} · 总销量 {total_units:,.0f}（未上传目标数据，暂无达成率）'
    _sum_items.append(_v)

    if has_target:
        _low = df_filtered[df_filtered['销额达成'].notna()].nsmallest(3, '销额达成')
        if len(_low) > 0:
            _low_txt = '、'.join([f'<b>{r["产品名"]}</b>({r["销额达成"]:.0%})' for _, r in _low.iterrows()])
            _sum_items.append(f'⚠️ 达成最低：{_low_txt}')
        _over_items = []
        for _it in ['广告费', '促销费', '仓储费', '入库配置']:
            _a = actual_ratios.get(_it)
            _t = target_ratios.get(_it)
            if _a is not None and _t is not None and (_a - _t) > 0.01:
                _over_items.append(f'<b>{_it}</b>超{(_a - _t):.1%}')
        if _over_items:
            _sum_items.append(f'🔴 费用超预算：{"、".join(_over_items)}')
    _neg_profit = df_filtered[df_filtered['利润率'] < 0]
    if len(_neg_profit) > 0:
        _sum_items.append(f'⚠️ 亏损产品 {len(_neg_profit)} 个')

if _sum_items:
    for _s in _sum_items:
        st.markdown(f'<div style="padding:6px 2px;font-size:14px;line-height:1.7">{_s}</div>', unsafe_allow_html=True)
else:
    st.caption("当前筛选下无数据")

st.markdown('</div></div>', unsafe_allow_html=True)
st.markdown("""
<div class="module">
<div class="module-head">
  <h2><span class="tag">模块3</span> SKU 销售进度明细</h2>
  <span class="note">达成状态按销额达成率判断</span>
</div>
<div class="module-body">
""", unsafe_allow_html=True)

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

st.markdown('</div></div>', unsafe_allow_html=True)

# =============================
# 4. 贡献度 Top5（父体维度）
# =============================
st.markdown("""
<div class="module">
<div class="module-head">
  <h2><span class="tag">模块4</span> 贡献度 Top5</h2>
  <span class="note">按父体汇总 · 缺口 = 实际销额 − 目标销额</span>
</div>
<div class="module-body">
""", unsafe_allow_html=True)

def _rank_table(title, df_sub, val_col, unit=''):
    """生成HTML排名表"""
    rows_html = []
    for i, (_, r) in enumerate(df_sub.iterrows()):
        rk = f' rk-{i+1}' if i < 3 else ''
        val = r[val_col]
        if unit == '%':
            v = f'{val:.1f}%'
        else:
            v = f'${val:,.0f}' if abs(val) >= 1 else f'${val:,.2f}'
        cls = 'pos' if val >= 0 else 'neg'
        pname = str(r.get('父体', ''))[:22] or '未分组'
        rows_html.append(f'<tr><td><span class="rk{rk}">{i+1}</span></td>'
                         f'<td>{pname}</td><td class="num {cls}">{v}</td></tr>')
    return (f'<div class="sec-title">{title}</div>'
            f'<div class="rank-table-wrap"><table class="rank-table">'
            f'<thead><tr><th>#</th><th>父体</th><th style="text-align:right">金额</th></tr></thead>'
            f'<tbody>{"".join(rows_html)}</tbody></table></div>')

if len(df_filtered) > 0 and '父体' in df_filtered.columns:
    grp = df_filtered.groupby('父体', dropna=False).agg({'实际销额': 'sum', '实际利润': 'sum', '目标销额': 'sum'}).reset_index()
    grp['缺口'] = grp['实际销额'] - grp['目标销额']
    grp = grp[grp['父体'].notna() & (grp['父体'].astype(str).str.strip() != '') & (grp['父体'] != '其他')]
    if len(grp) > 0:
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown(_rank_table('💰 销售额贡献 Top5', grp.nlargest(5, '实际销额'), '实际销额'), unsafe_allow_html=True)
        with c2:
            st.markdown(_rank_table('📊 利润贡献 Top5', grp.nlargest(5, '实际利润'), '实际利润'), unsafe_allow_html=True)
        with c3:
            st.markdown(_rank_table('⚠️ 销售缺口 Top5（欠目标最多）', grp.nsmallest(5, '缺口'), '缺口'), unsafe_allow_html=True)
    else:
        st.info("当前筛选下无父体数据")
else:
    st.info("当前筛选下无数据")

st.markdown('</div></div>', unsafe_allow_html=True)

# =============================
# 5. 净利率瀑布分析
# =============================
st.markdown("""
<div class="module">
<div class="module-head">
  <h2><span class="tag">模块5</span> 净利率瀑布分析</h2>
  <span class="note">从销售额到净利润的成本扣减路径（基于当前筛选）</span>
</div>
<div class="module-body">
""", unsafe_allow_html=True)

_sel_skus = set(df_filtered['SKU'])
_agg_cost = {k: 0.0 for k in ['purchase_cost', 'shipping_cost', 'fba_fee', 'commission',
                               'storage_fee', 'ad_cost', 'ams_ad_cost', 'dsp_ad_cost',
                               'promotion_cost', 'return_cost', 'deal_cost', 'config_fee']}
for _sku, _cp in cp_by_sku.items():
    if _sku in _sel_skus:
        for _k in _agg_cost:
            _agg_cost[_k] += float(_cp.get(_k) or 0)
_sales_t = float(total_sales)
_ad_t = _agg_cost['ad_cost'] + _agg_cost['ams_ad_cost'] + _agg_cost['dsp_ad_cost']
_ret_t = _agg_cost['return_cost'] + _agg_cost['deal_cost'] + _agg_cost['config_fee']
_net_t = _sales_t - sum(_agg_cost.values())
if _sales_t > 0:
    _cost_names = ['采购成本', '头程物流', 'FBA运费', '平台佣金', '仓储费',
                   '广告费', '促销费', '退货/Deal/配置']
    _cost_vals = [-_agg_cost['purchase_cost'], -_agg_cost['shipping_cost'], -_agg_cost['fba_fee'],
                  -_agg_cost['commission'], -_agg_cost['storage_fee'], -_ad_t,
                  -_agg_cost['promotion_cost'], -_ret_t]
    _wf_data = [{'value': round(_sales_t, 0), 'itemStyle': {'color': PRIMARY}}]
    for _cv in _cost_vals:
        _wf_data.append({'value': round(_cv, 0), 'itemStyle': {'color': DANGER}})
    _wf_data.append({'value': round(_net_t, 0), 'itemStyle': {'color': SUCCESS}})
    _option_wf = {
        'title': {'text': f'净利率 {(_net_t / _sales_t * 100):.1f}% · 销售额 ${_sales_t:,.0f}',
                  'left': 'center', 'textStyle': {'fontSize': 14, 'fontWeight': 700, 'color': '#1e293b'}},
        'tooltip': {'trigger': 'axis', 'formatter': '{b}<br/>{c}'},
        'grid': {'left': 90, 'right': 30, 'top': 50, 'bottom': 40},
        'xAxis': {'type': 'category', 'data': ['销售额'] + _cost_names + ['净利润'],
                  'axisLabel': {'fontSize': 11, 'rotate': 20, 'interval': 0}},
        'yAxis': {'type': 'value', 'axisLabel': {'formatter': '${value}'}},
        'series': [{
            'type': 'waterfall',
            'data': _wf_data,
            'label': {'show': True, 'position': 'top', 'fontSize': 10, 'color': '#64748b',
                      'formatter': '{c}'},
            'itemStyle': {'borderRadius': [4, 4, 0, 0]},
            'lineStyle': {'color': '#cbd5e1', 'type': 'dashed'},
        }],
    }
    st_echarts(_option_wf, height=430, key='wf')
else:
    st.info("当前筛选下无销售额数据")

st.markdown('</div></div>', unsafe_allow_html=True)

# =============================
# 6. 可视化
# =============================
st.markdown("""
<div class="module">
<div class="module-head">
  <h2><span class="tag">模块6</span> 可视化分析</h2>
  <span class="note">达成率排名 · 销售额结构</span>
</div>
<div class="module-body">
""", unsafe_allow_html=True)

col_c1, col_c2 = st.columns(2)
with col_c1:
    if has_target:
        cdf = df_filtered[df_filtered['销量达成'].notna()].copy()
        cdf['达成%'] = cdf['销量达成'] * 100
        cdf = cdf.sort_values('达成%', ascending=True).tail(15)
        _skus = cdf['SKU'].tolist()
        _bar_data = []
        for _, _r in cdf.iterrows():
            _v = _r['达成%']
            _c = DANGER if _v < 50 else WARNING if _v < 80 else '#eab308' if _v < 100 else SUCCESS
            _bar_data.append({'value': round(_v, 1), 'itemStyle': {'color': _c, 'borderRadius': [0, 5, 5, 0]}})
        _option_bar = {
            'title': {'text': '销量达成率排名（底部）', 'left': 'center',
                      'textStyle': {'fontSize': 14, 'fontWeight': 700, 'color': '#1e293b'}},
            'tooltip': {'trigger': 'axis', 'axisPointer': {'type': 'shadow'},
                        'formatter': '{b}<br/>达成率: {c}%'},
            'grid': {'left': 140, 'right': 40, 'top': 50, 'bottom': 30},
            'xAxis': {'type': 'value', 'max': 100, 'splitLine': {'lineStyle': {'color': '#f1f5f9'}}},
            'yAxis': {'type': 'category', 'data': _skus, 'axisLabel': {'fontSize': 11}},
            'series': [{'type': 'bar', 'data': _bar_data,
                        'markLine': {'symbol': 'none', 'lineStyle': {'color': SUCCESS, 'type': 'dashed'},
                                     'label': {'formatter': '目标100%', 'position': 'end'},
                                     'data': [{'xAxis': 100}]}}],
        }
        st_echarts(_option_bar, height=400, key='ach')
    else:
        st.info("📌 上传目标数据后可查看达成率图表")
with col_c2:
    top10 = df_filtered.nlargest(10, '实际销额')
    _pie_data = [{'name': str(s), 'value': round(v, 0)} for s, v in zip(top10['SKU'], top10['实际销额'])]
    _palette = ['#2563eb', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6',
                '#06b6d4', '#f97316', '#84cc16', '#ec4899', '#64748b']
    _option_pie = {
        'title': {'text': 'Top10 销售额SKU占比', 'left': 'center',
                  'textStyle': {'fontSize': 14, 'fontWeight': 700, 'color': '#1e293b'}},
        'tooltip': {'trigger': 'item', 'formatter': '{b}<br/>${c} ({d}%)'},
        'legend': {'type': 'scroll', 'bottom': 0, 'textStyle': {'fontSize': 11}},
        'color': _palette,
        'series': [{'type': 'pie', 'radius': ['40%', '66%'], 'center': ['50%', '45%'],
                    'avoidLabelOverlap': True,
                    'itemStyle': {'borderRadius': 6, 'borderColor': '#fff', 'borderWidth': 2},
                    'label': {'show': True, 'fontSize': 10, 'formatter': '{b}\n{d}%'},
                    'data': _pie_data}],
    }
    st_echarts(_option_pie, height=400, key='pie')

st.markdown('</div></div>', unsafe_allow_html=True)

st.caption("产品销售进度分析 · 每周更新 · 各项占比为实际值/实际销额的百分比，与目标占比对比可定位超支项")
