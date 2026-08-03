"""站点切换公共组件：所有页面统一使用，支持 US/CA/JP 三个站点"""
import streamlit as st

SITES = ['US', 'CA', 'JP']
_SITE_KEY = 'site'


def get_site():
    """读取当前站点（默认 US）"""
    return st.session_state.get(_SITE_KEY, 'US')


def set_site(site):
    """写入当前站点"""
    st.session_state[_SITE_KEY] = site


def site_selector(label='🌍 当前站点', key='site_sel'):
    """渲染站点切换下拉框，返回当前站点。
    站点发生变化时自动更新 session_state 并 rerun 刷新页面数据。
    """
    cur = get_site()
    idx = SITES.index(cur) if cur in SITES else 0
    sel = st.selectbox(label, SITES, index=idx, key=key)
    if sel != cur:
        set_site(sel)
        st.rerun()
    return sel
