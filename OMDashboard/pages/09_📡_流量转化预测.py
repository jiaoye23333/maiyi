import streamlit as st
import os, sys
import numpy as np
import pandas as pd
import plotly.graph_objects as go

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

from utils.db_lowfee import has_lowfee_data, get_supplement, get_merged_owners
from utils.db_progress import has_progress_data, get_business_report
from utils.site_utils import site_selector
from utils.col_matcher import pick, load_raw

st.set_page_config(page_title="流量转化预测", page_icon="📡", layout="wide")

SITE = site_selector()
has_inv = has_lowfee_data(site=SITE)
has_prog = has_progress_data()

if not has_prog:
    st.warning("⚠️ 尚未上传进度分析数据（业务报告），请先前往 📤 数据上传 页面上传")
    st.stop()

st.markdown("""
<style>
    .dash-header { background:linear-gradient(135deg,#1e3a5f,#2563eb); color:#fff; padding:18px 26px;
                   border-radius:12px; margin-bottom:16px; box-shadow:0 2px 10px rgba(37,99,235,.25); }
    .dash-header h1 { font-size:22px; font-weight:700; margin:0; }
    .dash-header .sub { font-size:13px; opacity:.9; margin-top:5px; }
    .trend-card { background:#fff; border:1px solid #e2e8f0; border-radius:10px; padding:14px 18px;
                  box-shadow:0 1px 3px rgba(0,0,0,.06); margin:4px 0; }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="dash-header">
  <h1>📡 推广计划 · 流量转化走势模拟</h1>
  <div class="sub">输入推广计划参数，三档模拟未来几周的流量/转化/订单走势，判断计划是否呈递增趋势</div>
</div>
""", unsafe_allow_html=True)

# ===== 加载数据 =====
sup_data = get_supplement(site=SITE)
owner_data = get_merged_owners(site=SITE)
br_data = get_business_report()

# asin → sku / 产品名 / 价格
asin_info = {}
for s in sup_data:
    asin = s['asin'] or ''
    sku = s['sku'] or ''
    if not asin:
        continue
    raw = load_raw(s.get('raw_data'))
    asin_info[asin] = {
        'sku': sku,
        'price': float(pick(raw, 'your-price') or 0),
        'name': str(pick(raw, 'product-name') or '')[:40],
    }
owner_name = {}
for o in owner_data:
    if o['asin']:
        owner_name[o['asin']] = o['product_name'] or owner_name.get(o['asin'], '')

# 业务报告聚合
br_agg = {}
for br in br_data:
    a = br['child_asin']
    if not a:
        continue
    if a not in br_agg:
        br_agg[a] = {'sessions': 0, 'page_views': 0, 'ordered_units': 0, 'ordered_sales': 0}
    for k in ['sessions', 'page_views', 'ordered_units', 'ordered_sales']:
        br_agg[a][k] += br[k] or 0

# 产品候选：有业务报告且有销量
candidates = []
for a, b in br_agg.items():
    if b['ordered_units'] <= 0 or b['sessions'] <= 0:
        continue
    info = asin_info.get(a, {})
    name = owner_name.get(a, '') or info.get('name', '') or a
    candidates.append({'asin': a, 'sku': info.get('sku', ''), 'name': name,
                       'sessions': b['sessions'], 'orders': b['ordered_units'],
                       'price': info.get('price', 0)})

if not candidates:
    st.warning("业务报告中无有效流量/订单数据，请先上传业务报告")
    st.stop()

cand_df = pd.DataFrame(candidates).sort_values('orders', ascending=False)
cand_df['label'] = cand_df.apply(lambda r: f"{r['sku'] or r['asin']} - {r['name'][:20]}", axis=1)
labels = cand_df['label'].tolist()

# ===== 选择产品 =====
sel_label = st.selectbox("选择产品（按订单量排序）", labels, key='fc_prod')
sel = cand_df[cand_df['label'] == sel_label].iloc[0]

S0 = sel['sessions'] / 30.0       # 日均会话
O0 = sel['orders'] / 30.0         # 日均订单
cvr0 = O0 / S0 if S0 > 0 else 0
price = float(sel['price'])

# ===== 当前基线 =====
b1, b2, b3, b4 = st.columns(4)
with b1:
    st.metric("日均会话", f"{S0:,.0f}")
with b2:
    st.metric("日均订单", f"{O0:.1f}")
with b3:
    st.metric("转化率", f"{cvr0:.1%}")
with b4:
    st.metric("售价", f"${price:.2f}" if price > 0 else "无数据")

# ===== 推广计划参数 =====
st.markdown("**📋 推广计划参数**")
p1, p2, p3, p4 = st.columns(4)
with p1:
    weeks = st.number_input("投放周期（周）", value=8, min_value=2, max_value=16, step=1, key='fc_weeks')
with p2:
    budget = st.number_input("广告预算（$/天）", value=50.0, min_value=0.0, step=5.0, key='fc_budget')
with p3:
    acos = st.number_input("期望 ACOS（%）", value=30.0, min_value=1.0, max_value=100.0, step=5.0, key='fc_acos') / 100.0
with p4:
    cvr_boost = st.number_input("转化率提升预期（%）", value=10.0, min_value=0.0, max_value=100.0, step=5.0, key='fc_cvr') / 100.0
p5, p6, _ = st.columns(3)
with p5:
    flow_boost = st.number_input("广告流量增幅（%，中性档）", value=30.0, min_value=0.0, max_value=300.0, step=10.0, key='fc_flow') / 100.0

# ===== 模拟 =====
# 广告带来的额外订单/天
if price > 0 and acos > 0 and budget > 0:
    ad_orders = budget / (price * acos)
else:
    ad_orders = 0
ad_flow = ad_orders / cvr0 if cvr0 > 0 else 0  # 广告流量/天

def sim_weeks(factor_flow, factor_cvr):
    """三档系数 → 每周 流量/转化率/订单"""
    rows = []
    for w in range(1, weeks + 1):
        ramp = min(1.0, w / max(1, weeks * 0.4))  # 前40%时间爬坡到位
        flow_w = S0 + ad_flow * flow_boost * factor_flow * ramp
        cvr_w = cvr0 * (1 + cvr_boost * factor_cvr * ramp)
        order_w = flow_w * cvr_w
        rows.append({'week': w, 'flow': flow_w, 'cvr': cvr_w, 'order': order_w})
    return pd.DataFrame(rows)

df_cons = sim_weeks(0.5, 0.5)   # 保守
df_mid = sim_weeks(1.0, 1.0)    # 中性
df_opt = sim_weeks(1.5, 1.3)    # 乐观

last_opt = df_opt['order'].iloc[-1]
trend_up = last_opt > O0 * 1.05

# ===== 结果 =====
st.markdown("**📈 未来几周订单走势模拟（三档）**")
fig = go.Figure()
for d, name, color in [(df_cons, '保守', '#94a3b8'), (df_mid, '中性', '#2563eb'), (df_opt, '乐观', '#10b981')]:
    fig.add_trace(go.Scatter(x=d['week'], y=d['order'], mode='lines+markers', name=name, line=dict(color=color, width=2.5)))
fig.add_hline(y=O0, line_dash='dash', line_color='#ef4444',
              annotation_text=f'基线日均订单 {O0:.1f}', annotation_position='top right')
fig.update_layout(height=420, margin=dict(l=20, r=20, t=30, b=20),
                  xaxis_title='第几周', yaxis_title='日均订单')
st.plotly_chart(fig, use_container_width=True)

if trend_up:
    st.success(f"✅ 该计划按中性档推演，第 {weeks} 周日均订单 {df_mid['order'].iloc[-1]:.1f}（基线 {O0:.1f}），呈上升趋势，方向可行。")
else:
    st.warning(f"⚠️ 该计划按乐观档推演，第 {weeks} 周订单 {last_opt:.1f} 仅比基线 {O0:.1f} 微升，可能不足以形成递增趋势，建议加大预算或提升转化。")

# 明细
with st.expander("📋 逐周明细（保守/中性/乐观）", expanded=False):
    m = pd.DataFrame({
        '第几周': df_mid['week'],
        '保守订单': df_cons['order'].round(1),
        '中性订单': df_mid['order'].round(1),
        '乐观订单': df_opt['order'].round(1),
        '中性转化率': (df_mid['cvr'] * 100).round(1).astype(str) + '%',
    })
    st.dataframe(m, use_container_width=True, hide_index=True)

st.caption("模型说明：广告订单≈预算÷(售价×ACOS)，广告流量≈广告订单÷当前转化率；流量与转化率在前40%周期爬坡到位。三档=增幅×0.5/1.0/1.5。实际受季节/竞品影响，结果仅供参考。")
