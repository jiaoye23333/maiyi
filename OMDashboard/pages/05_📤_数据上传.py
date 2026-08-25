import streamlit as st
import tempfile, os, sys, json
from datetime import datetime

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

from utils.db_lowfee import (
    clear_lowfee_tables, bulk_insert as lowfee_insert,
    has_lowfee_data, save_snapshot
)
from utils.db_progress import (
    clear_progress_tables, bulk_insert as progress_insert,
    has_progress_data
)
from utils.parser_lowfee import parse_lowfee_file
from utils.parser_progress import parse_progress_file
from utils.site_utils import site_selector
from utils.col_matcher import pick, load_raw

st.title("📤 数据上传")

# ===== 站点切换（上传的数据将归入所选站点） =====
site = site_selector()
st.caption(f"🌍 当前站点: {site} — 上传的数据将归入此站点")

st.markdown("---")

# =============================
# 上传区域1：低库存水平费数据
# =============================
st.subheader("📊 ① 低库存水平费数据源")
st.info("""
**使用场景：** 每周至少更新一次，数据更新后自动刷新以下页面：
- 低库存水平费测算 → 供货天数分析、费用预估、前瞻预警
- 库存相关预警 → 断货风险、冗余库存检测
- 库龄管理 → 仓储费、超龄费

**数据源包含以下Sheet：**
`亚马逊物流库存`（含状况/供货天数） · `亚马逊物流库存-补充` · `销售成本报表` · `ASIN 负责人`
（`物流追踪表`可选，含在途批次数据会增强前瞻预警准确性）
""")

upload_lowfee = st.file_uploader(
    "上传低库存水平费数据（.xlsx）",
    type=['xlsx'], key='lowfee_upload',
    help="需包含 亚马逊物流库存、亚马逊物流库存-补充、销售成本报表、ASIN负责人 四个Sheet"
)

if upload_lowfee is not None:
    with st.spinner("正在解析低库存水平费数据..."):
        with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as tmp:
            tmp.write(upload_lowfee.getbuffer()); tmp_path = tmp.name
        try:
            data = parse_lowfee_file(tmp_path)

            clear_lowfee_tables(site=site)
            # 表名映射：parser key → 数据库表名
            lowfee_table_map = {
                'inventory': 'lowfee_inventory',
                'costs': 'lowfee_cost',
                'logistics': 'lowfee_logistics',
                'owners': 'lowfee_owner',
                'supplement': 'lowfee_supplement',
            }
            for key, tbl in lowfee_table_map.items():
                if data.get(key):
                    lowfee_insert(tbl, data[key], site=site)

            # 保存快照：为每个有供货天数的SKU记录当前状态
            sup_lookup = {}
            for s in data.get('supplement', []):
                if s['sku']:
                    sup_lookup[s['sku']] = load_raw(s.get('raw_data'))

            today_str = datetime.now().strftime('%Y-%m-%d')
            snapshot_count = 0
            for inv_item in data.get('inventory', []):
                sku = inv_item['sku']
                t30 = float(inv_item.get('short_term_supply_days', 0) or 0)
                t90 = float(inv_item.get('long_term_supply_days', 0) or 0)
                stock = int(inv_item.get('sellable_stock', 0) or 0)
                # 尝试从补充数据获取日均销量
                sup = sup_lookup.get(sku, {})
                daily_rate = 0.0
                sold_30 = float(pick(sup, 'units-shipped-t30', 'units-shipped-last-30-days', 'sales-shipped-last-30-days') or 0)
                if sold_30 > 0:
                    daily_rate = sold_30 / 30.0
                # 确定状态
                status = ''
                if t30 > 0 and t90 > 0:
                    if t30 < 28 and t90 < 28:
                        status = 'tier1'
                    elif t30 < 28:
                        status = 'tier2'
                    elif t90 < 28:
                        status = 'tier3'
                    elif 28 <= t30 < 40:
                        status = 'tier4'
                    else:
                        status = 'safe'
                save_snapshot(sku, today_str, t30, t90, stock, daily_rate, status, site=site)
                snapshot_count += 1

            supp_count = len(data.get('supplement', []))
            supp_line = f'\n| 库存补充(含T30/T90) | {supp_count} |' if supp_count > 0 else ''

            st.success(f"""
            ✅ **低库存水平费数据更新成功！**
            | 数据表 | 条数 |
            |---|---|
            | FBA库存(含状况/可售/在途) | {len(data.get('inventory',[]))} |
            | 销售成本(含低库存费金额) | {len(data.get('costs',[]))} |
            | 物流追踪(含在途批次/时效) | {len(data.get('logistics',[]))} |{supp_line}
            | ASIN负责人(含产品名/品线) | {len(data.get('owners',[]))} |
            """)
        except Exception as e:
            st.error(f"❌ 解析失败: {str(e)}")
        finally:
            os.unlink(tmp_path)

st.markdown("---")

# =============================
# 上传区域2：进度分析 + 广告花费数据
# =============================
st.subheader("📈 ② 产品销售进度 + 广告花费数据源")
st.info("""
**使用场景：** 每周更新一次（与低库存水平费错开使用）。上传后更新以下页面：
- 产品销售进度分析 → 目标达成率、费用占比、流量环比
- 广告花费建议 → 广告占比检测、预算推荐、ACOS分析

**数据源包含以下Sheet：** `业务报告` · `all order` · `当月销售目标` · `广告数据` · `ASIN 负责人`
""")

upload_progress = st.file_uploader(
    "上传进度+广告数据（.xlsx）",
    type=['xlsx'], key='progress_upload',
    help="包含 业务报告、all order、当月销售目标、广告数据、ASIN负责人 五个Sheet"
)

if upload_progress is not None:
    with st.spinner("正在解析进度分析数据..."):
        with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as tmp:
            tmp.write(upload_progress.getbuffer()); tmp_path = tmp.name
        try:
            data = parse_progress_file(tmp_path)

            clear_progress_tables()
            progress_insert('progress_business_report', data.get('business_report', []), site=site)
            progress_insert('progress_target', data.get('targets', []), site=site)
            progress_insert('progress_cost_profit', data.get('cost_profit', []), site=site)
            progress_insert('progress_ad_report', data.get('ad_report', []), site=site)
            progress_insert('progress_owner', data.get('owners', []), site=site)
            progress_insert('progress_last_month', data.get('last_month', []), site=site)

            # 同步负责人到 lowfee_owner，供库存预警/库龄管理/低库存费页面读取
            owners = data.get('owners', [])
            if owners:
                lowfee_owners = []
                for o in owners:
                    lowfee_owners.append({
                        'asin': o.get('asin', ''),
                        'sku': o.get('sku', ''),
                        'product_name': o.get('product_name', ''),
                        'owner': o.get('owner', ''),
                        'product_category': o.get('product_category', ''),
                        'product_subcategory': o.get('product_subcategory', ''),
                        'group_name': o.get('group_name', ''),
                        'clearance': o.get('clearance', ''),
                    })
                lowfee_insert('lowfee_owner', lowfee_owners, site=site)

            st.success(f"""
            ✅ **进度+广告数据更新成功！**
            | 数据表 | 条数 |
            |---|---|
            | 业务报告 | {len(data.get('business_report',[]))} |
            | ERP目标数据 | {len(data.get('targets',[]))} |
            | 成本利润明细 | {len(data.get('cost_profit',[]))} |
            | 广告报告 | {len(data.get('ad_report',[]))} |
            | ASIN负责人 | {len(data.get('owners',[]))} |
            | 上月数据 | {len(data.get('last_month',[]))} |
            """)
        except Exception as e:
            st.error(f"❌ 解析失败: {str(e)}")
        finally:
            os.unlink(tmp_path)

st.markdown("---")

# ===== 数据状态 =====
st.subheader("📋 当前数据状态")
col_a, col_b = st.columns(2)
with col_a:
    if has_lowfee_data(site=site):
        st.success(f"✅ {site} 低库存水平费数据已加载（更新低库存、库存预警、库龄管理）")
    else:
        st.warning(f"⚠️ {site} 低库存水平费数据未上传（库存预警、库龄管理不可用）")
with col_b:
    if has_progress_data():
        st.success("✅ 进度+广告数据已加载（更新产品进度、广告建议）")
    else:
        st.warning("⚠️ 进度+广告数据未上传（产品进度、广告建议不可用）")

st.markdown("---")
st.caption("上传文件仅解析指定Sheet，其他Sheet将被忽略。更新数据后需手动刷新对应页面查看最新结果。")
