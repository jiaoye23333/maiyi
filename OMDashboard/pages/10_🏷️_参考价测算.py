import streamlit as st
import os, sys

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

st.set_page_config(page_title="参考价测算", page_icon="🏷️", layout="wide")

st.markdown("""
<style>
    .dash-header { background:linear-gradient(135deg,#1e3a5f,#2563eb); color:#fff; padding:18px 26px;
                   border-radius:12px; margin-bottom:16px; box-shadow:0 2px 10px rgba(37,99,235,.25); }
    .dash-header h1 { font-size:22px; font-weight:700; margin:0; }
    .dash-header .sub { font-size:13px; opacity:.9; margin-top:5px; }
    .todo-card { background:#fff7ed; border:1px solid #fed7aa; border-radius:10px; padding:16px 20px; margin-bottom:16px; }
    .todo-title { font-size:15px; font-weight:700; color:#9a3412; margin-bottom:8px; }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="dash-header">
  <h1>🏷️ Deal 节奏 → 参考价 / Was price 测算</h1>
  <div class="sub">模拟频繁促销对参考价的影响，测算参考价/Was price 什么时候会被压低、压到多少</div>
</div>
""", unsafe_allow_html=True)

st.markdown("""
<div class="todo-card">
  <div class="todo-title">📌 板块目标（待开发）</div>
  频繁做 Deal 促销会拉低亚马逊的参考价（参考价 ≈ 近期成交均价）。这个页面用来：
  <ul style="margin:8px 0 4px 0;padding-left:20px;line-height:1.9">
    <li>输入当前价格、每次 Deal 的折扣率、Deal 频率、观察周期</li>
    <li>模拟未来几周参考价 / Was price 的走势曲线</li>
    <li>提示「再打几次折，参考价会被压到多少」，帮你判断促销力度是否过度</li>
  </ul>
</div>
""", unsafe_allow_html=True)

st.info("⏳ **开发中**：需要你先确认亚马逊参考价在你经验里的计算口径（比如近 90 天成交加权？按折扣历史回落？），确认后我按你的口径把公式做进来。")

# 预留输入区框架（等口径确认后启用）
with st.expander("🔧 参数输入区（预留，口径确认后启用）", expanded=False):
    st.caption("这里后续会放：当前价格、Deal折扣率、Deal频率、观察周数等输入")
    st.caption("并输出：参考价走势图 + Was price 被压低的时间点")

st.caption("参考价测算 · 依赖亚马逊参考价规则口径（待确认）")
