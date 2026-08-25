import streamlit as st
import os, sys

_path = os.path.dirname(os.path.abspath(__file__))
if _path not in sys.path:
    sys.path.insert(0, _path)

from utils.db_lowfee import init_tables as init_lowfee_tables
from utils.db_progress import init_tables as init_progress_tables
from utils.db_dotd import init_tables as init_dotd_tables
from utils.site_utils import site_selector, get_site

APP_PASSWORD = os.environ.get("OMD_PASSWORD", "yunyingyibu")

init_lowfee_tables()
init_progress_tables()
init_dotd_tables()

st.set_page_config(
    page_title="OM Dashboard | 运营工具合集",
    page_icon="🛠️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ===== 登录验证 =====
def check_password():
    if st.session_state.get("authenticated"):
        return True

    st.markdown("""
    <style>
        .login-container {
            max-width: 420px; margin: 100px auto; padding: 40px;
            background: #ffffff; border-radius: 16px;
            box-shadow: 0 4px 24px rgba(0,0,0,0.08);
            text-align: center;
        }
        .login-title { font-size: 28px; font-weight: 600; color: #1a1a2e; margin-bottom: 4px; }
        .login-sub { color: #666; margin-bottom: 28px; font-size: 14px; }
        .logo-icon { font-size: 48px; margin-bottom: 12px; }
    </style>
    <div class="login-container">
        <div class="logo-icon">🛠️</div>
        <div class="login-title">OM Dashboard</div>
        <div class="login-sub">运营实用工具合集</div>
    </div>
    """, unsafe_allow_html=True)

    col1, col2, col3 = st.columns([1, 1, 1])
    with col2:
        site = st.selectbox("🌍 选择站点", ['US', 'CA', 'JP'], index=0, key='login_site')
        pwd = st.text_input("密码", type="password", label_visibility="collapsed",
                            placeholder="请输入密码", key="login_pwd")
        if st.button("🔐 登录", use_container_width=True):
            if pwd == APP_PASSWORD:
                st.session_state.authenticated = True
                st.session_state.site = site
                st.rerun()
            else:
                st.error("❌ 密码错误，请重试")
    return False

if not check_password():
    st.stop()
# =========================

# === 侧边栏 ===
with st.sidebar:
    st.markdown("# 🛠️ OM Dashboard")
    st.markdown("---")
    site_selector(label="🌍 当前站点", key="sidebar_site_sel")
    st.markdown(f"**当前站点: {get_site()}**")
    st.markdown("---")
    st.markdown("**导航**")
    st.markdown("📦 → 库存相关预警")
    st.markdown("📊 → 低库存水平费测算")
    st.markdown("📈 → 产品销售进度分析")
    st.markdown("💰 → 广告花费建议")
    st.markdown("📦 → 仓储费管理")
    st.markdown("📤 → 数据上传")
    st.markdown("---")
    if st.button("🚪 退出登录", use_container_width=True):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()
    st.caption("v1.2 · 运营工具合集")

# === 首页 ===
st.title("🛠️ OM Dashboard")

col1, col2, col3, col4 = st.columns(4)

with col1:
    st.markdown("""
    ### 📊 工具1
    **低库存水平费测算与预警**
    - 供货天数分析（短期/长期）
    - 费用预估与前瞻预警
    - 补货 vs 控销方案对比
    - 每周费用预测模拟
    """)

with col2:
    st.markdown("""
    ### 📦 工具2
    **库存相关预警**
    - 可售天数 vs 到货时间
    - 未来三批次衔接检测
    - 断货/冗余风险自动标记
    - 按负责人/小组筛选
    """)

with col3:
    st.markdown("""
    ### 📦 工具3
    **库龄管理**
    - 库龄分段分析
    - 月度仓储费
    - 超龄仓储费(AIS)
    - 新品/二手品分区
    """)

with col4:
    st.markdown("""
    ### 📈 工具4
    **产品销售进度分析**
    - 目标 vs 实际达成率
    - 各项费用占比对比
    - 按品线/Parent分组
    - 流量环比分析
    """)

st.markdown("---")
st.caption("OM Dashboard · 基于 Streamlit 构建")
