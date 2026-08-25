import streamlit as st
import os, sys
import numpy as np
import pandas as pd
import plotly.graph_objects as go

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

st.set_page_config(page_title="排名销量测算", page_icon="🏆", layout="wide")

st.markdown("""
<style>
    .res-card { background:#fff; border:1px solid #e2e8f0; border-radius:10px; padding:18px 22px;
                box-shadow:0 2px 8px rgba(0,0,0,.07); text-align:center; }
    .res-label { font-size:13px; color:#64748b; margin-bottom:4px; }
    .res-value { font-size:30px; font-weight:800; color:#2563eb; }
    .res-sub { font-size:12px; color:#94a3b8; margin-top:4px; }
    .dash-header { background:linear-gradient(135deg,#1e3a5f,#2563eb); color:#fff; padding:18px 26px;
                   border-radius:12px; margin-bottom:16px; box-shadow:0 2px 10px rgba(37,99,235,.25); }
    .dash-header h1 { font-size:22px; font-weight:700; margin:0; }
    .dash-header .sub { font-size:13px; opacity:.9; margin-top:5px; }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="dash-header">
  <h1>🏆 目标排名 → 预计销量测算</h1>
  <div class="sub">输入品类 Top 排名的销量数据，填目标排名，自动拟合"排名-销量"曲线并预测销量</div>
</div>
""", unsafe_allow_html=True)

# ===== 数据输入 =====
st.markdown("**① 输入品类 Top 排名销量数据**（默认示例，可直接改或上传）")
up = st.file_uploader("上传排名销量 Excel/CSV（需含『排名』『月销量』两列）", type=['xlsx', 'csv'], key='rk_up')

# 默认示例数据
_demo = pd.DataFrame({
    '排名': [1, 2, 3, 5, 8, 10, 15, 20, 30, 50],
    '月销量': [5200, 4300, 3600, 2800, 1900, 1500, 950, 680, 420, 220],
})

if up is not None:
    try:
        if up.name.endswith('.csv'):
            _data = pd.read_csv(up)
        else:
            _data = pd.read_excel(up)
        # 容错列名
        cols = {str(c).strip(): c for c in _data.columns}
        rk_col = cols.get('排名') or cols.get('rank') or list(_data.columns)[0]
        sl_col = cols.get('月销量') or cols.get('sales') or list(_data.columns)[1]
        _data = _data[[rk_col, sl_col]].rename(columns={rk_col: '排名', sl_col: '月销量'})
        _data['排名'] = pd.to_numeric(_data['排名'], errors='coerce')
        _data['月销量'] = pd.to_numeric(_data['月销量'], errors='coerce')
        _data = _data.dropna().query('排名 > 0 and 月销量 > 0')
    except Exception as e:
        st.error(f"文件解析失败：{e}")
        _data = _demo
else:
    _data = _demo.copy()

edited = st.data_editor(_data, num_rows="dynamic", use_container_width=True, hide_index=True,
                        column_config={
                            '排名': st.column_config.NumberColumn('排名', min_value=1, step=1, format="%d"),
                            '月销量': st.column_config.NumberColumn('月销量', min_value=1, step=10, format="%d"),
                        })

edited = edited.dropna().query('排名 > 0 and 月销量 > 0')

# ===== 目标排名 =====
c1, c2, _ = st.columns([1, 1, 3])
with c1:
    target_rank = st.number_input("② 目标排名（要推到第几名）", value=5, min_value=1, step=1, key='rk_target')
with c2:
    unit = st.selectbox("销量单位", ['月销量', '日均销量'], key='rk_unit')

# ===== 幂律拟合 =====
if len(edited) >= 3:
    rk = edited['排名'].values.astype(float)
    sl = edited['月销量'].values.astype(float)
    log_rk = np.log(rk)
    log_sl = np.log(sl)
    # 幂律：ln(销量) = a + b·ln(排名)
    b, a = np.polyfit(log_rk, log_sl, 1)
    pred_fit = np.exp(a + b * np.log(rk))
    ss_res = np.sum((sl - pred_fit) ** 2)
    ss_tot = np.sum((sl - np.mean(sl)) ** 2)
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0

    # 目标排名预测
    pred_target = np.exp(a + b * np.log(target_rank))
    if unit == '日均销量':
        pred_target_daily = pred_target / 30.0
        pred_show = pred_target_daily
        unit_label = '件/天'
    else:
        pred_show = pred_target
        unit_label = '件/月'

    # ===== 结果卡片 =====
    st.markdown("**③ 测算结果**")
    rc1, rc2, rc3, rc4 = st.columns(4)
    with rc1:
        st.markdown(f'<div class="res-card"><div class="res-label">推到第 {target_rank} 名</div>'
                    f'<div class="res-value">{pred_show:,.0f}</div><div class="res-sub">{unit_label}（拟合估算）</div></div>',
                    unsafe_allow_html=True)
    with rc2:
        st.markdown(f'<div class="res-card"><div class="res-label">拟合公式</div>'
                    f'<div class="res-value" style="font-size:16px">排名^({b:.2f})</div>'
                    f'<div class="res-sub">销量 = {np.exp(a):,.0f} × 排名^{b:.2f}</div></div>', unsafe_allow_html=True)
    with rc3:
        st.markdown(f'<div class="res-card"><div class="res-label">拟合优度 R²</div>'
                    f'<div class="res-value" style="font-size:22px">{r2:.2%}</div>'
                    f'<div class="res-sub">越接近100%越准</div></div>', unsafe_allow_html=True)
    with rc4:
        # 从当前数据看排名差
        st.markdown(f'<div class="res-card"><div class="res-label">数据范围</div>'
                    f'<div class="res-value" style="font-size:22px">#{int(rk.min())}-#{int(rk.max())}</div>'
                    f'<div class="res-sub">目标排名是否在范围内</div></div>', unsafe_allow_html=True)

    # ===== 图表 =====
    st.markdown("**📈 排名-销量曲线（对数轴）**")
    x_curve = np.linspace(rk.min() * 0.8, max(rk.max() * 1.2, target_rank * 1.1), 200)
    y_curve = np.exp(a + b * np.log(x_curve))
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=rk, y=sl, mode='markers', name='实际数据',
                             marker=dict(size=9, color='#2563eb', line=dict(width=1, color='#fff'))))
    fig.add_trace(go.Scatter(x=x_curve, y=y_curve, mode='lines', name='拟合曲线',
                             line=dict(color='#10b981', width=2, dash='dot')))
    fig.add_trace(go.Scatter(x=[target_rank], y=[pred_target], mode='markers', name=f'目标第{target_rank}名',
                             marker=dict(size=14, color='#ef4444', symbol='star',
                                         line=dict(width=2, color='#fff'))))
    fig.update_xaxes(type='log')
    fig.update_yaxes(type='log')
    fig.update_layout(height=430, margin=dict(l=20, r=20, t=30, b=20),
                      xaxis_title='排名（对数）', yaxis_title='月销量（对数）')
    st.plotly_chart(fig, use_container_width=True)

    if target_rank < rk.min() or target_rank > rk.max():
        st.info(f"⚠️ 目标排名 #{target_rank} 在数据范围 #{int(rk.min())}-#{int(rk.max())} 之外，属于外推估算，误差可能较大，仅供参考。")
    if r2 < 0.5:
        st.warning(f"⚠️ 拟合优度 R² 仅 {r2:.0%}，说明该品类销量-排名关系偏离幂律，预测仅供参考。")
else:
    st.warning("至少需要 3 行有效数据（排名>0、月销量>0）才能拟合。")
