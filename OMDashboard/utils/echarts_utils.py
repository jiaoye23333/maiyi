"""ECharts 图表渲染（无额外依赖，通过 components.html + CDN 加载 echarts）
用法：
    from utils.echarts_utils import st_echarts
    st_echarts(option, height=380)
其中 option 是 echarts 的 option 字典（见 echarts 官方文档）。
"""
import json
import streamlit.components.v1 as components

# echarts 5.5 支持 waterfall 瀑布图；用 jsdelivr CDN，云端/本地均可访问
ECHARTS_CDN = "https://cdn.jsdelivr.net/npm/echarts@5.5.0/dist/echarts.min.js"

# HTML 版看板统一的主题色（与利润分析看板一致）
PRIMARY = '#2563eb'
SUCCESS = '#10b981'
DANGER = '#ef4444'
WARNING = '#f59e0b'


def st_echarts(option, height=380, key=None):
    """渲染 ECharts 图表。option: echarts option 字典"""
    opt_json = json.dumps(option, ensure_ascii=False)
    # 若未显式设置背景，默认透明以融入页面
    if 'backgroundColor' not in option:
        opt_json = opt_json[:-1] + ',"backgroundColor":"transparent"}'
    html = f"""<div id="ec-{key or 'chart'}" style="width:100%;height:{height}px"></div>
<script src="{ECHARTS_CDN}"></script>
<script>
var el = document.getElementById('ec-{key or 'chart'}');
var chart = echarts.init(el);
chart.setOption({opt_json});
window.addEventListener('resize', function() {{ chart.resize(); }});
</script>"""
    components.html(html, height=height, scrolling=False)
