import streamlit as st
import os, sys

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

st.set_page_config(page_title="BD与Woot对比", page_icon="⚖️", layout="wide")

st.markdown("""
<style>
    .dash-header { background:linear-gradient(135deg,#1e3a5f,#2563eb); color:#fff; padding:18px 26px;
                   border-radius:12px; margin-bottom:16px; box-shadow:0 2px 10px rgba(37,99,235,.25); }
    .dash-header h1 { font-size:22px; font-weight:700; margin:0; }
    .dash-header .sub { font-size:13px; opacity:.9; margin-top:5px; }
    .todo-card { background:#eff6ff; border:1px solid #bfdbfe; border-radius:10px; padding:16px 20px; margin-bottom:16px; }
    .todo-title { font-size:15px; font-weight:700; color:#1e40af; margin-bottom:8px; }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="dash-header">
  <h1>⚖️ FBA BD vs Woot 促销利润对比</h1>
  <div class="sub">对比同一个产品走 FBA Best Deal 和走 Woot 促销，哪个回款更多、更划算</div>
</div>
""", unsafe_allow_html=True)

st.markdown("""
<div class="todo-card">
  <div class="todo-title">📌 板块目标（待开发）</div>
  同一批货、同一个产品，两种促销渠道的利润对比：
  <ul style="margin:8px 0 4px 0;padding-left:20px;line-height:1.9">
    <li><b>FBA BD（Best Deal）</b>：在亚马逊站内做限时秒杀，正常佣金 + FBA 费，按折扣价卖出</li>
    <li><b>Woot</b>：交给 Woot 渠道促销/清货，按 Woot 的结算规则回款</li>
    <li>输入产品成本、售价、BD折扣、Woot折扣，分别算出两种方案的回款和利润，并给出推荐</li>
  </ul>
</div>
""", unsafe_allow_html=True)

st.info("⏳ **开发中**：需要你先提供 Woot 的计费规则（平台抽成比例、回款周期、是否有保底价等），我按你的实际规则把对比公式做进来。")

with st.expander("🔧 参数输入区（预留，规则确认后启用）", expanded=False):
    st.caption("这里后续会放：产品成本、售价、FBA费、佣金率、BD折扣、Woot折扣/抽成等输入")
    st.caption("并输出：BD vs Woot 回款对比 + 推荐方案")

st.caption("BD/Woot 对比 · 依赖 Woot 计费规则（待确认）")
