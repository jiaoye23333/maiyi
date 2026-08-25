import streamlit as st
import os, sys
import json
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

from utils.db_lowfee import has_lowfee_data, get_inventory, get_costs, get_logistics, get_merged_owners, get_supplement
from utils.site_utils import site_selector
from utils.col_matcher import pick, load_raw

st.set_page_config(page_title="库存相关预警", page_icon="📦", layout="wide")

SITE = site_selector()
if not has_lowfee_data(site=SITE):
    st.warning(f"⚠️ 当前站点 {SITE} 尚未上传数据，请先前往 📤 数据上传 页面上传")
    st.stop()

st.markdown("""
<style>
    .risk-critical { background: #fef2f2; border-left: 4px solid #dc2626; padding: 12px 16px; border-radius: 8px; margin: 4px 0; }
    .risk-warning { background: #fffbeb; border-left: 4px solid #f59e0b; padding: 12px 16px; border-radius: 8px; margin: 4px 0; }
    .risk-safe { background: #f0fdf4; border-left: 4px solid #22c55e; padding: 12px 16px; border-radius: 8px; margin: 4px 0; }
    .risk-label { font-size: 12px; color: #666; }
    .risk-value { font-size: 14px; font-weight: 600; }
    .section-title { font-size: 16px; font-weight: 600; color: #1a1a2e; margin: 12px 0 6px 0; padding-bottom: 4px; border-bottom: 1px solid #f0f0f0; }
    .overstock-card { background: #f8f9fa; border-left: 4px solid #6366f1; padding: 12px 16px; border-radius: 8px; margin: 4px 0; }
    .overstock-danger { border-left-color: #dc2626; }
    .overstock-warning { border-left-color: #f59e0b; }
</style>
""", unsafe_allow_html=True)

# ===== 加载数据 =====
inv_data = get_inventory(site=SITE)
cost_data = get_costs(site=SITE)
logistics_data = get_logistics(site=SITE)
owner_data = get_merged_owners(site=SITE)
supplement_data = get_supplement(site=SITE)

# ===== 构建映射 =====
name_map, owner_map, group_map, subcategory_map = {}, {}, {}, {}
owner_map_asin = {}
for o in owner_data:
    if o['sku']:
        cn = o['product_name'] or ''
        if cn: name_map[o['sku']] = cn
        owner_map[o['sku']] = o['owner'] or owner_map.get(o['sku'], '')
        group_map[o['sku']] = o['group_name'] or group_map.get(o['sku'], '')
        subcategory_map[o['sku']] = o['product_subcategory'] or subcategory_map.get(o['sku'], '')
    if o['asin']:
        owner_map_asin[o['asin']] = o['owner'] or owner_map_asin.get(o['asin'], '')

# ===== ASIN → 中文产品名映射 =====
name_map_by_asin = {}
for o in owner_data:
    if o['asin'] and o.get('product_name', ''):
        name_map_by_asin[o['asin']] = o['product_name']

def _resolve_name(sku, asin, name_map_by_sku, name_map_by_asin=None, supplement_raw=None):
    """产品名回退链：SKU中文名 → ASIN中文名 → 补充表英文名 → SKU本身"""
    cn = name_map_by_sku.get(sku, '') if name_map_by_sku else ''
    if not cn and name_map_by_asin:
        cn = name_map_by_asin.get(asin, '') if name_map_by_asin else ''
    if not cn and supplement_raw:
        cn = supplement_raw.get('product-name', '') or ''
    if not cn:
        cn = sku
    return cn

# ===== 补充数据解析 =====
sup_by_sku = {}
for s in supplement_data:
    sku = s['sku']
    if not sku: continue
    sup_by_sku[sku] = load_raw(s.get('raw_data'))

# ===== 日均销量 =====
asin_to_sku = {i['asin']: i['sku'] for i in inv_data if i['asin']}
daily_sales_map = {}
for c in cost_data:
    if c['units_sold'] > 0:
        sku = c['sku'] if c['sku'] in {i['sku'] for i in inv_data} else asin_to_sku.get(c['asin'], '')
        if sku:
            daily_sales_map[sku] = max(daily_sales_map.get(sku, 0), c['units_sold'] / 7.0)

# ===== 补充30天日均销量 & 合并取最大值 =====
# 补充表是独立销量来源（CA/JP 无销售成本报表时，仍可用补充表的30天销量）
for inv in inv_data:
    sku = inv['sku']
    sup = sup_by_sku.get(sku, {})
    sold_30 = float(pick(sup, 'units-shipped-t30', 'units-shipped-last-30-days', 'sales-shipped-last-30-days') or 0)
    rate_30 = sold_30 / 30.0 if sold_30 > 0 else 0
    if rate_30 > daily_sales_map.get(sku, 0):
        daily_sales_map[sku] = rate_30

# ===== 物流批次数 =====
today = datetime.now()
from collections import defaultdict
log_batches = defaultdict(list)  # sku → [(date_str, qty)]
for log in logistics_data:
    sku = log['sku']
    d_str = log['expected_fba_date']
    if not d_str or d_str == '-': continue
    try:
        d = datetime.strptime(d_str[:10], '%Y-%m-%d') if '-' in d_str else None
        if d and d >= today:
            log_batches[sku].append((d_str[:10], log['quantity']))
    except:
        pass
# 按日期排序
for sku in log_batches:
    log_batches[sku].sort(key=lambda x: x[0])

# ===== 批次分析辅助函数（逐段独立评估） =====
def analyze_batches(stock, daily_rate, batches, today):
    """
    逐段独立评估每个间隔：当前→批次1、批次1→批次2、批次2→批次3。
    即使前一段断货，批次到货后仍恢复库存，用原始日销评估下一段。
    控销建议仅针对当前间隔，不影响后续评估。
    """
    result = {}
    prev_stock = stock
    prev_date = today
    for i in range(3):
        batch_key = f'批次{i+1}预警'
        if i < len(batches):
            b_date_str, b_qty = batches[i]
            try:
                b_date = datetime.strptime(b_date_str, '%Y-%m-%d')
                days_span = (b_date - prev_date).days  # 距上一节点的天数
                if days_span <= 0:
                    # 批次已到，补充库存
                    prev_stock += b_qty
                    result[batch_key] = '🟢 安全'
                    prev_date = b_date
                    continue

                # 此间隔消耗：用原始日销评估是否断货
                stock_before = prev_stock - daily_rate * days_span
                if stock_before <= 0:
                    max_allowed = round(prev_stock / days_span, 1) if days_span > 0 else 0
                    result[batch_key] = f'🔴 断货(需控销≤{max_allowed}件/天)'
                    # 即使断货，批次到货后仍恢复库存（用批次量）
                    prev_stock = b_qty
                else:
                    prev_stock = stock_before + b_qty
                    result[batch_key] = '🟢 安全'
                prev_date = b_date
            except:
                result[batch_key] = ''
        else:
            result[batch_key] = ''
    return result, prev_stock

# ===== 数据预处理 =====
rows = []
for inv in inv_data:
    sku = inv['sku']; asin = inv['asin']
    cn_name = _resolve_name(sku, asin, name_map, name_map_by_asin, sup_by_sku.get(sku, {}))

    # 检查是否在ASIN负责人表中有映射
    _has_mapping = bool(name_map.get(sku, '') or name_map_by_asin.get(asin, ''))
    if not _has_mapping:
        owner = '其他'
        group = '其他'
        subcategory = '其他'
    else:
        owner = owner_map.get(sku, '') or owner_map_asin.get(asin, '')
        group = group_map.get(sku, '')
        subcategory = subcategory_map.get(sku, '')

    daily_rate = daily_sales_map.get(sku, 0)
    if daily_rate <= 0: continue  # 无销量数据的SKU跳过

    stock = inv['sellable_stock'] + (inv.get('in_transit', 0) or 0) + (inv.get('inbound_receiving', 0) or 0)
    available_days = round(stock / daily_rate, 1) if stock > 0 else 0

    # 获取未来批次
    batches = log_batches.get(sku, [])
    batch1_date = batches[0][0] if len(batches) >= 1 else ''
    batch1_qty = batches[0][1] if len(batches) >= 1 else 0
    batch2_date = batches[1][0] if len(batches) >= 2 else ''
    batch2_qty = batches[1][1] if len(batches) >= 2 else 0
    batch3_date = batches[2][0] if len(batches) >= 3 else ''
    batch3_qty = batches[2][1] if len(batches) >= 3 else 0

    # 批次预警分析
    batch_results, _ = analyze_batches(stock, daily_rate, batches, today)

    # 断货风险判断
    risk_level = '🟢 安全'
    risk_desc = ''
    gap_days = 0

    if daily_rate > 0 and stock > 0:
        if batch1_date:
            try:
                b1 = datetime.strptime(batch1_date, '%Y-%m-%d')
                days_to_b1 = (b1 - today).days
                # gap = 可售天数 - 到货天数，正数=安全，负数=风险
                gap = available_days - days_to_b1
                gap_days = gap
                if gap < 0:
                    risk_level = '🔴 断货风险'
                    risk_desc = f'库存仅够{available_days}天，下一批{batch1_date}({days_to_b1}天后)才到，缺口{abs(gap)}天'
                elif gap < 7:
                    risk_level = '🟡 临近风险'
                    risk_desc = f'库存够{available_days}天，下一批{batch1_date}({days_to_b1}天后)，到货时剩余{gap}天库存，偏紧'
                else:
                    risk_level = '🟢 安全'
                    risk_desc = f'库存够{available_days}天，下一批{batch1_date}({days_to_b1}天后)，到货时仍有{gap}天余量'

                # 检查批次间衔接
                if len(batches) >= 2:
                    try:
                        b2 = datetime.strptime(batch2_date, '%Y-%m-%d')
                        days_b1_to_b2 = (b2 - b1).days
                        stock_at_b1 = stock - daily_rate * days_to_b1 + batch1_qty
                        if stock_at_b1 > 0:
                            coverage = stock_at_b1 / daily_rate  # 第一批到货后能撑多少天
                            gap2 = coverage - days_b1_to_b2
                            if gap2 < 0:
                                risk_level = '🔴 断货风险'
                                risk_desc += f' | 第1→2批间缺{abs(round(gap2))}天'
                    except: pass
            except: pass
    elif stock == 0:
        risk_level = '🔴 断货风险'
        risk_desc = '当前库存为0'

    # 过滤：只保留新品（补充sheet中 Condition 必须为 New）
    # 用容错列名匹配读取 Condition（兼容大小写/中文"状况"等差异）
    sup_raw = sup_by_sku.get(sku, {})
    sup_cond = str(pick(sup_raw, 'Condition', 'condition', '状况') or '').strip()
    # 只信任补充Sheet的Condition列；无数据或非New均排除
    #（不回退FBA库存表，FBA库存报告默认所有商品Condition为New，会导致误放行）
    if sup_cond != 'New':
        continue

    rows.append({
        'SKU': sku, '产品名': cn_name[:30], '负责人': owner, '小组': group, '品线': subcategory,
        '可售库存': inv['sellable_stock'],
        '转运中': inv.get('in_transit', 0) or 0,
        '入库接收中': inv.get('inbound_receiving', 0) or 0,
        '可用总库存': stock, '日均销量': round(daily_rate, 1),
        '可售天数': available_days,
        '批次1到货': f"{batch1_date}({batch1_qty}件)" if batch1_date else '无',
        '批次2到货': f"{batch2_date}({batch2_qty}件)" if batch2_date else '无',
        '批次3到货': f"{batch3_date}({batch3_qty}件)" if batch3_date else '无',
        '批次1预警': batch_results.get('批次1预警', ''),
        '批次2预警': batch_results.get('批次2预警', ''),
        '批次3预警': batch_results.get('批次3预警', ''),
        '风险等级': risk_level,
        '风险说明': risk_desc,
        '_gap': gap_days,
    })

df = pd.DataFrame(rows)

if len(df) == 0:
    st.warning("⚠️ 当前无符合条件的新品数据，请检查数据源中 Condition=New 的产品")
    st.stop()

# =============================
# 1. 库存相关预警（放在最上方）
# =============================
col_title, col_filters = st.columns([2, 4])
with col_title:
    st.title("📦 库存相关预警")
with col_filters:
    all_groups = sorted([g for g in df['小组'].unique() if g and g != '其他'])
    all_owners = sorted([o for o in df['负责人'].unique() if o and o != '其他'])
    all_lines = sorted([l for l in df['品线'].unique() if l and l != '其他'])
    filter_opts_g = ['我们部门'] + all_groups + ['其他', '全部数据'] if all_groups else ['我们部门', '其他', '全部数据']
    filter_opts_o = ['我们部门'] + all_owners + ['其他', '全部数据'] if all_owners else ['我们部门', '其他', '全部数据']
    filter_opts_l = ['我们部门'] + all_lines + ['其他', '全部数据'] if all_lines else ['我们部门', '其他', '全部数据']
    risk_opts = ['全部', '🔴 断货风险', '🟡 临近风险', '🟢 安全']

    col_f1, col_f2, col_f3, col_f4 = st.columns(4)
    with col_f1:
        sel_group = st.selectbox('小组', filter_opts_g, key='inv_group')
    with col_f2:
        sel_owner = st.selectbox('负责人', filter_opts_o, key='inv_owner')
    with col_f3:
        sel_line = st.selectbox('品线', filter_opts_l, key='inv_line')
    with col_f4:
        sel_risk = st.selectbox('风险等级', risk_opts, key='inv_risk')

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

if sel_risk != '全部': df_f = df_f[df_f['风险等级'] == sel_risk]
if sel_group != '全部数据' and sel_owner != '全部数据' and sel_line != '全部数据':
    df_f = df_f[df_f['产品名'] != '其他']

st.divider()

# =============================
# 2. 概览
# =============================
st.markdown('<div class="section-title">📌 概览</div>', unsafe_allow_html=True)
risk_count = len(df[df['风险等级'] == '🔴 断货风险'])
warn_count = len(df[df['风险等级'] == '🟡 临近风险'])
safe_count = len(df[df['风险等级'] == '🟢 安全'])
total = len(df)
col_k1, col_k2, col_k3, col_k4 = st.columns(4)
with col_k1:
    st.metric("📦 总SKU", total)
with col_k2:
    st.metric("🔴 断货风险", risk_count, delta_color="inverse")
with col_k3:
    st.metric("🟡 临近风险", warn_count, delta_color="inverse")
with col_k4:
    st.metric("🟢 安全", f"{safe_count}/{total}", delta=f"{round(safe_count/total*100,1)}%" if total > 0 else "0%")

st.divider()

# =============================
# 3. 库存断货预警列表
# =============================
st.markdown('<div class="section-title">📋 库存断货预警列表</div>', unsafe_allow_html=True)
if len(df_f) == 0:
    st.success("✅ 当前筛选条件下无SKU")
else:
    risk_order = {'🔴 断货风险': 0, '🟡 临近风险': 1, '🟢 安全': 2}
    df_f['_sort'] = df_f['风险等级'].map(risk_order)
    df_f['_name_sort'] = (df_f['产品名'] == '其他').astype(int)
    df_f = df_f.sort_values(['_sort', '_name_sort'])

    show_cols = ['SKU', '产品名', '负责人', '小组', '品线', '可用总库存', '转运中', '入库接收中', '日均销量',
                 '可售天数', '批次1到货', '批次2到货', '批次3到货',
                 '批次1预警', '批次2预警', '批次3预警', '风险等级', '风险说明']

    def color_risk(v):
        if '断货' in str(v): return 'color: #dc2626; font-weight: 700'
        if '临近' in str(v): return 'color: #d97706; font-weight: 700'
        if '安全' in str(v): return 'color: #16a34a; font-weight: 600'
        return ''

    st.dataframe(
        df_f[show_cols].style.map(color_risk, subset=['风险等级']),
        use_container_width=True, hide_index=True,
        column_config={
            '日均销量': st.column_config.NumberColumn('日均销量', format="%.1f"),
            '可售天数': st.column_config.NumberColumn('可售天数', format="%.1f"),
            '可用总库存': st.column_config.NumberColumn('可用总库存', format="%d"),
            '转运中': st.column_config.NumberColumn('转运中', format="%d"),
            '入库接收中': st.column_config.NumberColumn('接收中', format="%d"),
        }
    )

# ===== 断货风险SKU时间轴（单品独立视图，最长3个月） =====
df_risk = df_f[df_f['风险等级'] == '🔴 断货风险'].copy()
MAX_DAYS = 60  # 最长展示2个月
if len(df_risk) > 0:
    st.markdown('<div class="section-title">🔴 断货风险SKU时间轴</div>', unsafe_allow_html=True)
    st.markdown('<div style="font-size:13px;color:#888;margin:-4px 0 8px 0">单品时间轴 · 最长展示2个月 · 绿色=可售覆盖 · 红色=断货缺口 · ⬇ 到货日</div>', unsafe_allow_html=True)

    # 日期映射：天数→实际日期
    def _day_label(d):
        return (today + timedelta(days=int(d))).strftime('%m/%d')

    for _, r in df_risk.iterrows():
        sku = r['SKU']
        name = r['产品名']
        stock = r['可用总库存']
        daily_rate = r['日均销量']
        if daily_rate <= 0:
            continue

        # 产品名标头
        st.markdown(f"""
        <div style="display:flex;align-items:center;gap:12px;margin:4px 0 0 0;padding:4px 0 0 0">
            <span style="font-size:14px;font-weight:600;color:#1a1a2e">{name}</span>
            <span style="font-size:12px;color:#999;font-family:monospace">{sku}</span>
            <span style="font-size:12px;color:#666">库存{int(r['可用总库存'])}件 · 日均{r['日均销量']:.1f}件 · 可售{r['可售天数']}天</span>
        </div>
        """, unsafe_allow_html=True)

        batches = log_batches.get(sku, [])
        remaining_stock = stock
        current_day = 0
        segments = []
        arrivals = []

        for b_date_str, b_qty in batches:
            try:
                b_date = datetime.strptime(b_date_str, '%Y-%m-%d')
                batch_day = (b_date - today).days
                if batch_day > MAX_DAYS:
                    break  # 超过3个月不展示
                if batch_day <= current_day:
                    remaining_stock += b_qty
                    continue
                stockout_day = current_day + remaining_stock / daily_rate if remaining_stock > 0 else current_day
                green_end = min(stockout_day, batch_day)
                if green_end > current_day:
                    segments.append((current_day, min(green_end, MAX_DAYS), 'green'))
                if stockout_day < batch_day:
                    segments.append((stockout_day, batch_day, 'red'))
                    remaining_stock = b_qty
                else:
                    remaining_stock -= daily_rate * (batch_day - current_day)
                    remaining_stock += b_qty
                current_day = batch_day
                arrivals.append((batch_day, b_date_str[5:]))
            except:
                continue

        if remaining_stock > 0 and daily_rate > 0:
            stockout_day = current_day + remaining_stock / daily_rate
            if stockout_day > current_day:
                segments.append((current_day, min(stockout_day, MAX_DAYS), 'green'))

        if not segments:
            continue

        # 该产品独立时间轴范围
        sku_max = min(max(s[1] for s in segments), MAX_DAYS)
        axis_max = ((int(sku_max) // 14) + 2) * 14
        tick_step = 14
        tick_vals = list(range(0, axis_max + 1, tick_step))
        tick_text = [_day_label(d) for d in tick_vals]

        fig_sku = go.Figure()
        for seg_start, seg_end, seg_type in segments:
            if seg_type == 'green':
                color, line_color, seg_name = '#86efac', '#16a34a', '可售'
            else:
                color, line_color, seg_name = '#fca5a5', '#dc2626', '断货'
            fig_sku.add_trace(go.Bar(
                name=seg_name, y=[''],
                x=[seg_end - seg_start], base=[seg_start],
                orientation='h', width=0.4,
                marker=dict(color=color, line=dict(width=1.5, color=line_color)),
                hovertemplate=f'{seg_name}: {_day_label(seg_start)}-{_day_label(seg_end)}<br>共{seg_end - seg_start:.0f}天<extra></extra>',
                showlegend=False,
            ))

        # 到货日标记
        if arrivals:
            arr_days, arr_labels = zip(*arrivals)
            for ad, al in zip(arr_days, arr_labels):
                fig_sku.add_vline(x=ad, line_width=2, line_dash='dash', line_color='#e67e22', opacity=0.6)
            fig_sku.add_trace(go.Scatter(
                x=list(arr_days), y=[''] * len(arr_days),
                mode='markers',
                marker=dict(symbol='diamond', size=12, color='#e67e22', line=dict(width=2, color='#fff')),
                name='到货', showlegend=False,
                hovertemplate='到货: %{text}<extra></extra>',
                text=[f'{_day_label(ad)}' for ad in arr_days],
            ))
            # 到货日文字标签（上方）
            fig_sku.add_trace(go.Scatter(
                x=list(arr_days), y=[''] * len(arr_days),
                mode='text', text=[f'⬇ {al}' for al in arr_labels],
                textposition='top center', textfont=dict(size=10, color='#c0392b', weight='bold'),
                showlegend=False, hoverinfo='skip',
            ))

        fig_sku.update_layout(
            height=80, barmode='overlay', margin=dict(l=0, r=12, t=26, b=0),
            xaxis=dict(
                title=dict(text='日期', font=dict(size=10, color='#999')),
                range=[0, axis_max],
                tickvals=tick_vals, ticktext=tick_text,
                gridcolor='#f0f0f0', gridwidth=1,
                tickfont=dict(size=10, color='#888'),
            ),
            yaxis=dict(visible=False, showticklabels=False),
            showlegend=False, hovermode='x', plot_bgcolor='#fafafa',
        )
        st.plotly_chart(fig_sku, use_container_width=True, config={'displayModeBar': False})

        # 控销建议：若到货前会断货，显示需控销到多少销量
        if arrivals and len(arrivals) > 0:
            first_arrival_day = arrivals[0][0]
            if first_arrival_day > 0:
                max_safe_daily = round(stock / first_arrival_day, 1)
                if max_safe_daily < daily_rate:
                    st.markdown(f"""
                    <div style="font-size:11px;color:#888;margin:-4px 0 6px 0;padding-left:4px">
                    ⚠️ 控销建议：日均销量需降至 <strong style="color:#d97706">{max_safe_daily}件/天</strong>
                    （当前{daily_rate:.1f}件/天），可在首批发货到货前不断货
                    </div>
                    """, unsafe_allow_html=True)

    st.markdown("""
    <div style="display:flex;gap:20px;padding:4px 0 0 0;font-size:12px;color:#888">
        <span>🟢 可售覆盖期</span>
        <span>🔴 断货缺口期</span>
        <span>⬇ 到货日</span>
    </div>
    """, unsafe_allow_html=True)
else:
    st.markdown('<div class="section-title">🔴 断货风险SKU时间轴</div>', unsafe_allow_html=True)
    st.success("✅ 当前筛选无断货风险SKU")

st.divider()

# =============================
# 3. 冗余库存预警
# =============================

def render_overstock_card(r, tag, danger):
    cls = 'overstock-card overstock-danger' if danger else 'overstock-card overstock-warning'
    tag_color = '#dc2626' if danger else '#d97706'
    st.markdown(f"""
    <div class="{cls}">
        <div style="display:flex;justify-content:space-between">
            <span style="font-weight:600">{r['SKU']} - {r['产品名']}</span>
            <span style="font-weight:700;color:{tag_color}">{tag}</span>
        </div>
        <div style="margin-top:8px;font-size:13px;color:#555">
            库存 {int(r['可用总库存'])}件 · 日均 {r['日均销量']:.1f}件 · 
            预计可消耗 {r['预计消耗天数']}天
        </div>
    </div>
    """, unsafe_allow_html=True)

overstock_rows = []
for _, r in df_f.iterrows():
    dr = r['日均销量']
    sk = r['可用总库存']
    if dr > 0 and sk > 0:
        est_days = round(sk / dr, 1)
        if est_days > 90:
            overstock_rows.append({
                'SKU': r['SKU'], '产品名': r['产品名'],
                '可用总库存': int(sk), '日均销量': dr, '预计消耗天数': est_days,
            })

if overstock_rows:
    df_over = pd.DataFrame(overstock_rows)
    df_over['_name_sort_over'] = (df_over['产品名'] == '其他').astype(int)
    df_over = df_over.sort_values(['_name_sort_over', '预计消耗天数'], ascending=[True, False])

    df_danger = df_over[df_over['预计消耗天数'] > 180]
    if len(df_danger) > 0:
        st.markdown('<div class="section-title">🔴 严重冗余库存（>180天）</div>', unsafe_allow_html=True)
        for i in range(0, len(df_danger), 2):
            cols = st.columns(2)
            with cols[0]:
                render_overstock_card(df_danger.iloc[i], '🔴 严重冗余(>180天)', danger=True)
            if i + 1 < len(df_danger):
                with cols[1]:
                    render_overstock_card(df_danger.iloc[i + 1], '🔴 严重冗余(>180天)', danger=True)

    df_warn = df_over[(df_over['预计消耗天数'] > 90) & (df_over['预计消耗天数'] <= 180)]
    if len(df_warn) > 0:
        st.markdown('<div class="section-title">🟡 冗余库存预警（90-180天）</div>', unsafe_allow_html=True)
        for i in range(0, len(df_warn), 2):
            cols = st.columns(2)
            with cols[0]:
                render_overstock_card(df_warn.iloc[i], '🟡 冗余预警(90-180天)', danger=False)
            if i + 1 < len(df_warn):
                with cols[1]:
                    render_overstock_card(df_warn.iloc[i + 1], '🟡 冗余预警(90-180天)', danger=False)

    if len(df_danger) == 0 and len(df_warn) == 0:
        st.success("✅ 无冗余库存SKU（均可在3个月内消耗完）")
else:
    st.success("✅ 无冗余库存SKU（均可在3个月内消耗完）")

st.divider()

# =============================
# 4. 风险分布
# =============================
st.markdown('<div class="section-title">📊 风险分布</div>', unsafe_allow_html=True)

col_c1, col_c2 = st.columns(2)
with col_c1:
    risk_counts = df['风险等级'].value_counts()
    fig = px.pie(values=risk_counts.values, names=risk_counts.index,
                 color=risk_counts.index,
                 color_discrete_map={'🔴 断货风险': '#dc2626', '🟡 临近风险': '#f59e0b', '🟢 安全': '#22c55e'},
                 title="断货风险分布")
    fig.update_traces(textinfo='label+percent')
    fig.update_layout(height=350)
    st.plotly_chart(fig, use_container_width=True)
with col_c2:
    chart_df = df_f[df_f['可售天数'] > 0].copy()
    if len(chart_df) > 0:
        chart_df = chart_df.sort_values('可售天数')
        chart_df['SKU短标'] = chart_df['SKU'].str[-12:]
        fig2 = px.bar(chart_df, x='SKU短标', y='可售天数', color='风险等级',
                      color_discrete_map={'🔴 断货风险': '#dc2626', '🟡 临近风险': '#f59e0b', '🟢 安全': '#22c55e'},
                      title="各SKU可售天数")
        fig2.add_hline(y=30, line_dash="dash", line_color="orange", annotation_text="安全线30天")
        fig2.update_layout(height=350)
        st.plotly_chart(fig2, use_container_width=True)

st.divider()
st.caption("库存预警 · 基于低库存水平费数据源 · 日均销量=max(30天日均, 7天日均) · 可用总库存=可售+转运中+入库接收中 · 可售天数=可用总库存÷日均销量")
