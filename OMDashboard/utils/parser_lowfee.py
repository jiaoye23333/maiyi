"""低库存水平费 - 数据解析层
适配实际数据格式：
- Sheet: 亚马逊物流库存（标准FBA库存报告）
- Sheet: 亚马逊物流库存-补充（含T30/T90/已售件数/收费状态等完整数据）
- Sheet: 销售成本报表（亚马逊销售成本报表）
- Sheet: ASIN 负责人
- Sheet: 物流追踪（可选，暂无数据）
"""
import openpyxl
import json
import re
from datetime import datetime

SHEET_INVENTORY = '亚马逊物流库存'
SHEET_SUPPLEMENT = '亚马逊物流库存-补充'
SHEET_COST = '销售成本报表'
SHEET_OWNER = 'ASIN负责人'
SHEET_LOGISTICS = '物流追踪表'

def parse_lowfee_file(file_path):
    wb = openpyxl.load_workbook(file_path, data_only=True)
    upload_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    result = {'inventory': [], 'costs': [], 'logistics': [], 'owners': [],
              'supplement': []}

    # 按实际Sheet名匹配（去掉所有空格后比较，兼容 'ASIN负责人' / 'ASIN 负责人'）
    for name in wb.sheetnames:
        name_clean = name.strip().replace(' ', '').replace('　', '')
        # 补充表用包含匹配，兼容 '亚马逊物流库存-补充' / '亚马逊物流库存-补充数据' 两种命名
        if '亚马逊物流库存-补充' in name_clean:
            result['supplement'] = _parse_supplement(wb[name], upload_time)
        elif name_clean == SHEET_INVENTORY:
            result['inventory'] = _parse_inventory(wb[name], upload_time)
        elif name_clean == SHEET_COST:
            result['costs'] = _parse_costs(wb[name], upload_time)
        elif name_clean == SHEET_OWNER:
            result['owners'] = _parse_owners(wb[name], upload_time)
        elif name_clean == SHEET_LOGISTICS:
            result['logistics'] = _parse_logistics(wb[name], upload_time)

    # 无"亚马逊物流库存"主表时，从补充表生成 inventory（补充表涵盖全部关键字段）
    if not result['inventory'] and result['supplement']:
        result['inventory'] = _supplement_to_inventory(result['supplement'], upload_time)

    wb.close()
    return result

def _supplement_to_inventory(supplement_items, upload_time):
    """从补充表(亚马逊物流库存-补充)生成 inventory 记录。
    补充表包含 sku/asin/可售/在途/T30/T90/状况/价格 等主表全部关键字段，
    因此数据源可以只保留补充表，无需再下载"亚马逊物流库存"主表。
    列名做容错匹配（兼容 US/CA/JP 的 inv-age / inventory-age 等差异）。
    """
    try:
        from utils.col_matcher import pick
    except ImportError:
        from col_matcher import pick

    items = []
    for s in supplement_items:
        sku = s.get('sku', '') or ''
        if not sku:
            continue
        raw = json.loads(s['raw_data']) if isinstance(s['raw_data'], str) else (s.get('raw_data') or {})

        items.append({
            'sku': sku,
            'fnsku': str(pick(raw, 'fnsku', 'FNSKU') or ''),
            'asin': s.get('asin', '') or '',
            'product_name': str(pick(raw, 'product-name', 'product name') or '')[:100],
            'sellable_stock': _to_int(pick(raw, 'available')),
            'reserved_stock': _to_int(pick(raw, 'Total Reserved Quantity', 'Reserved')),
            'in_transit': _to_int(pick(raw, 'fc-transfer', 'FC transfer')),
            'inbound_working': _to_int(pick(raw, 'inbound-working')),
            'inbound_shipped': _to_int(pick(raw, 'inbound-shipped')),
            'inbound_receiving': _to_int(pick(raw, 'inbound-received')),
            'short_term_supply_days': _to_float(pick(raw, 'Short term historical days of supply')),
            'long_term_supply_days': _to_float(pick(raw, 'Long term historical days of supply')),
            'size_tier': str(pick(raw, 'size-tier', 'Size Tier') or ''),
            'shipping_weight': '',
            'estimated_excess_qty': _to_int(pick(raw, 'estimated-excess-quantity')),
            'condition': str(pick(raw, 'condition') or ''),
            'price': _to_float(pick(raw, 'your-price')),
            'upload_time': upload_time,
        })
    return items

def _parse_inventory(ws, upload_time):
    """亚马逊物流库存（标准FBA报告格式）
    动态扫描表头，兼容不同版本的亚马逊报告。
    
    已知固定列（A-R列）：
    A=1=SKU, B=2=FNSKU, C=3=ASIN, D=4=品名
    K=11=可售, M=13=预留, P=16=入库中, Q=17=转运中, R=18=接收中

    动态列（从表头匹配）：
    - 历史供货天数(近30天) → short_term_supply_days
    - 历史供货天数(近90天) → long_term_supply_days
    - 尺寸分段 → size_tier
    - 发货重量 → shipping_weight
    - 预估冗余库存 → estimated_excess_qty
    - 状况/价格等 → condition/price
    """
    # ===== 扫描表头，确定动态列索引 =====
    headers = {}
    sh30_col = None   # 短期供货天数（T30）
    lg90_col = None   # 长期供货天数（T90）
    size_tier_col = None
    shipping_weight_col = None
    excess_qty_col = None
    condition_col = None
    price_col = None

    for col_idx in range(1, ws.max_column + 1):
        h = ws.cell(row=1, column=col_idx).value
        if h is None: continue
        h_str = str(h).strip()
        h_lower = h_str.lower()
        headers[col_idx] = h_lower

        # ---- 供货天数（T30/T90）----
        is_supply = ('历史供货' in h_str or '供货天数' in h_str or 'supply days' in h_lower)
        if is_supply:
            # 优先用中文关键词判断
            if '短期' in h_str or '近30' in h_str:
                sh30_col = col_idx
            elif '长期' in h_str or '近90' in h_str:
                lg90_col = col_idx
            # 次优先用英文关键词
            elif 'short' in h_lower or '30' in h_lower and '90' not in h_lower:
                sh30_col = col_idx
            elif 'long' in h_lower or '90' in h_lower:
                lg90_col = col_idx

        # ---- 尺寸分段 ----
        if '尺寸分段' in h_str or h_lower == 'size tier':
            size_tier_col = col_idx

        # ---- 发货重量 ----
        if '发货重量' in h_str or 'shipping weight' in h_lower:
            shipping_weight_col = col_idx

        # ---- 预估冗余库存 ----
        if '预估冗余' in h_str or 'estimated excess' in h_lower or 'excess quantity' in h_lower:
            excess_qty_col = col_idx

        # ---- 状况 ----
        if h_str in ('状况', 'Condition', 'condition'):
            condition_col = col_idx

        # ---- 您的价格 ----
        if '您的价格' in h_str or 'your price' in h_lower:
            price_col = col_idx

    items = []
    for r in range(2, ws.max_row + 1):
        sku = ws.cell(row=r, column=1).value
        if not sku:
            continue
        sku_str = str(sku).strip()
        if sku_str in ('SKU', ''):
            continue

        fnsku = str(ws.cell(row=r, column=2).value or '')
        asin = str(ws.cell(row=r, column=3).value or '')

        # 固定列（K-R）
        sellable = _to_int(ws.cell(row=r, column=11).value)
        reserved = _to_int(ws.cell(row=r, column=13).value)
        inbound_shipped = _to_int(ws.cell(row=r, column=17).value)
        inbound_working = _to_int(ws.cell(row=r, column=16).value)
        inbound_receiving = _to_int(ws.cell(row=r, column=18).value)

        # 动态列：T30/T90
        short_supply = _to_float(ws.cell(row=r, column=sh30_col).value) if sh30_col else 0.0
        long_supply = _to_float(ws.cell(row=r, column=lg90_col).value) if lg90_col else 0.0

        # 动态列：尺寸/重量/冗余
        size_tier_val = str(ws.cell(row=r, column=size_tier_col).value or '').strip() if size_tier_col else ''
        weight_val = str(ws.cell(row=r, column=shipping_weight_col).value or '').strip() if shipping_weight_col else ''
        excess_qty = _to_int(ws.cell(row=r, column=excess_qty_col).value) if excess_qty_col else 0
        cond_val = str(ws.cell(row=r, column=condition_col).value or '').strip() if condition_col else ''
        price_val = _to_float(ws.cell(row=r, column=price_col).value) if price_col else 0.0

        items.append({
            'sku': sku_str,
            'fnsku': fnsku,
            'asin': asin,
            'product_name': str(ws.cell(row=r, column=4).value or '')[:100],
            'sellable_stock': sellable,
            'reserved_stock': reserved,
            'in_transit': inbound_shipped,
            'inbound_working': inbound_working,
            'inbound_shipped': inbound_shipped,
            'inbound_receiving': inbound_receiving,
            'short_term_supply_days': short_supply,
            'long_term_supply_days': long_supply,
            'size_tier': size_tier_val,
            'shipping_weight': weight_val,
            'estimated_excess_qty': excess_qty,
            'condition': cond_val,
            'price': price_val,
            'upload_time': upload_time,
        })
    return items

def _parse_supplement(ws, upload_time):
    """亚马逊物流库存-补充：动态读取所有列内容
    每行存为 {sku, asin, raw_data(JSON)} 的灵活格式
    """
    # ===== 定位表头行（部分文件首行是报表说明，表头在第2/3/4行） =====
    header_row = 1
    for r in range(1, 6):
        vals = [str(ws.cell(row=r, column=c).value or '') for c in range(1, min(ws.max_column, 12) + 1)]
        joined = ' '.join(vals).lower()
        if 'sku' in joined and ('asin' in joined or 'snapshot' in joined or 'available' in joined or 'condition' in joined):
            header_row = r
            break

    # 读取表头
    headers = []
    for col_idx in range(1, ws.max_column + 1):
        h = ws.cell(row=header_row, column=col_idx).value
        headers.append(str(h).strip() if h else f'col_{col_idx}')

    items = []
    for r in range(header_row + 1, ws.max_row + 1):
        row_data = {}
        has_data = False
        sku_val = ''
        asin_val = ''

        for col_idx in range(1, ws.max_column + 1):
            cell = ws.cell(row=r, column=col_idx).value
            if cell is not None:
                has_data = True
                # 尝试转数字
                try:
                    cell = float(cell)
                    if cell == int(cell):
                        cell = int(cell)
                except (ValueError, TypeError):
                    cell = str(cell).strip()

            h_name = headers[col_idx - 1]
            row_data[h_name] = cell

            # 捕获 SKU / ASIN 标识列
            h_lower = h_name.lower().replace(' ', '').replace('　', '')
            if h_lower in ('sku', 'msku', '商家sku', 'seller-sku'):
                sku_val = str(cell) if cell else ''
            elif h_lower in ('asin', 'childasin', '子asin'):
                asin_val = str(cell) if cell else ''

        if not has_data:
            continue

        items.append({
            'sku': sku_val,
            'asin': asin_val,
            'raw_data': json.dumps(row_data, ensure_ascii=False),
            'upload_time': upload_time,
        })
    return items

def _parse_costs(ws, upload_time):
    """销售成本报表（动态扫描表头，兼容中文/英文版本、兼容各站点列顺序差异）
    中文列:  ASIN / MSKU / 已售商品数量 / 销售额 / 低库存水平费用 数量·总计·每件商品
    英文列:  ASIN / MSKU / Units Sold / Sales / Low-Inventory-Level Fee 数量·Total·Per Unit
    """
    # ===== 定位表头行（部分文件首行是报表说明） =====
    header_row = 1
    for r in range(1, 6):
        vals = [str(ws.cell(row=r, column=c).value or '') for c in range(1, min(ws.max_column, 12) + 1)]
        joined = ' '.join(vals).lower()
        if 'asin' in joined and ('msku' in joined or 'sku' in joined):
            header_row = r
            break

    # ===== 扫描表头 =====
    headers = {}
    for c in range(1, ws.max_column + 1):
        h = ws.cell(row=header_row, column=c).value
        if h is not None:
            headers[c] = str(h).strip()

    def _find_col(exact_keys=(), contain_keys=()):
        # 先精确匹配（忽略空格/大小写），避免 '父 ASIN' 干扰 'ASIN'
        for c, h in headers.items():
            if h.replace(' ', '').lower() in exact_keys:
                return c
        # 再包含匹配
        for c, h in headers.items():
            hl = h.replace(' ', '').lower()
            for k in contain_keys:
                if k in hl:
                    return c
        return None

    col_asin = _find_col(exact_keys=('asin',), contain_keys=('asin',))
    col_msku = _find_col(exact_keys=('msku', 'seller-sku', '商家sku'), contain_keys=('msku',))
    col_units = _find_col(contain_keys=('已售商品数量', 'unitssold', '已售数量'))
    col_sales = _find_col(contain_keys=('销售额', 'sales'))
    # 低库存水平费用三列（数量/总计/每件），逐个精确匹配
    col_fee_qty = col_fee_total = col_fee_per = None
    for c, h in headers.items():
        hl = h.replace(' ', '').lower()
        is_fee_col = ('低库存水平费用' in hl or 'lowinventory' in hl.replace('-', ''))
        if not is_fee_col:
            continue
        if '数量' in hl or 'quantity' in hl:
            if col_fee_qty is None:
                col_fee_qty = c
        elif '总计' in hl or 'total' in hl:
            if col_fee_total is None:
                col_fee_total = c
        elif '每件' in hl or 'perunit' in hl or 'per-unit' in hl:
            if col_fee_per is None:
                col_fee_per = c

    items = []
    for r in range(header_row + 1, ws.max_row + 1):
        asin = ws.cell(row=r, column=col_asin).value if col_asin else None
        msku = ws.cell(row=r, column=col_msku).value if col_msku else None
        if not asin and not msku:
            continue

        units = _to_int(ws.cell(row=r, column=col_units).value) if col_units else 0
        sales = _to_float(ws.cell(row=r, column=col_sales).value) if col_sales else 0.0
        fee_qty = _to_int(ws.cell(row=r, column=col_fee_qty).value) if col_fee_qty else 0
        fee_total = _to_float(ws.cell(row=r, column=col_fee_total).value) if col_fee_total else 0.0
        fee_per = _to_float(ws.cell(row=r, column=col_fee_per).value) if col_fee_per else 0.0

        if units == 0 and sales == 0 and fee_total == 0:
            continue  # 跳过无数据的行

        items.append({
            'asin': str(asin or '').strip(),
            'sku': str(msku or '').strip(),
            'product_name': '',
            'units_sold': units,
            'sales_amount': sales,
            'low_fee_per_unit': fee_per,
            'low_fee_total': fee_total,
            'upload_time': upload_time,
        })
    return items

def _parse_logistics(ws, upload_time):
    """物流追踪表（ERP物流追踪数据，动态定位表头行）
    表头行: US文件在Row 4（前3行为站点/待发说明），CA/JP文件在Row 1
    列: 7=ShipmentId, 8=商品名称, 9=SKU, 11=数量, 16=物流形式
    25=FBA计划到货时间, 29=物流时效(天), 30=入库状态
    32=预计头程时效(最早), 33=预计头程时效(最晚)
    """
    # ===== 定位表头行 =====
    header_row = 4  # 默认 ERP 格式（Row 4 表头）
    for r in range(1, 6):
        vals = [str(ws.cell(row=r, column=c).value or '') for c in range(1, min(ws.max_column, 12) + 1)]
        joined = ' '.join(vals).lower()
        if 'shipment' in joined and 'sku' in joined:
            header_row = r
            break

    items = []
    for r in range(header_row + 1, ws.max_row + 1):  # 数据从表头行+1开始
        sku = ws.cell(row=r, column=9).value
        if not sku:
            continue
        sku_str = str(sku).strip()
        if not sku_str or sku_str == 'SKU':
            continue

        status = str(ws.cell(row=r, column=30).value or '').strip()
        # 跳过已删除/已取消的
        if status in ('已删除', '已取消', '拦截'):
            continue

        qty = _to_int(ws.cell(row=r, column=11).value)
        if qty == 0:
            continue  # 跳过数量为0的

        transit_days = _to_int(ws.cell(row=r, column=32).value)  # 预计头程时效(最早)
        if transit_days == 0:
            transit_days = _to_int(ws.cell(row=r, column=29).value)  # 备用:物流时效

        items.append({
            'sku': sku_str,
            'shipment_id': str(ws.cell(row=r, column=7).value or ''),
            'quantity': qty,
            'expected_fba_date': str(ws.cell(row=r, column=25).value or '')[:20],
            'estimated_transit_days': transit_days,
            'status': status,
            'upload_time': upload_time,
        })
    return items

def _parse_owners(ws, upload_time):
    """ASIN负责人（动态扫描表头，兼容多种列顺序）
    格式1: 分类/品线/Parent/品名/ASIN/SKU/SKU负责人/小组/验证
    格式2: SKU/ASIN/分类/品线/父体/商品名/SKU负责人/小组/验证
    找不到表头时回退到旧硬编码列（E=5,F=6,G=7,H=8）
    """
    # ===== 扫描表头，定位各列 =====
    headers = {}
    for c in range(1, ws.max_column + 1):
        h = ws.cell(row=1, column=c).value
        if h is not None:
            headers[c] = str(h).strip()

    def _find_col(*keywords):
        # 先精确匹配（忽略空格）
        for c, h in headers.items():
            if h.replace(' ', '') in keywords:
                return c
        # 再包含匹配
        for c, h in headers.items():
            hl = h.replace(' ', '')
            if '上架' in hl:  # 排除 'ASIN上架时间' 等干扰列
                continue
            for kw in keywords:
                if kw in hl:
                    return c
        return None

    col_asin = _find_col('ASIN')
    col_sku = _find_col('SKU', 'MSKU', 'SELLER-SKU', '商家SKU')
    col_name = _find_col('品名')          # 品名 / 商品名
    col_owner = _find_col('负责人', 'OWNER')  # SKU负责人 / OM负责人
    col_group = _find_col('小组', 'GROUP')
    col_cat = _find_col('分类', '大类')    # 分类 / 产品大类
    col_sub = _find_col('品线', '细类')    # 品线 / 产品细类
    col_clearance = _find_col('清仓', '清货')  # 清仓标记（可选列）
    # 回退到旧硬编码列
    if col_asin is None: col_asin = 5
    if col_sku is None: col_sku = 6
    if col_name is None: col_name = 4
    if col_owner is None: col_owner = 7
    if col_group is None: col_group = 8
    if col_cat is None: col_cat = 1
    if col_sub is None: col_sub = 2

    items = []
    for r in range(2, ws.max_row + 1):
        asin = ws.cell(row=r, column=col_asin).value
        if not asin:
            continue
        asin_str = str(asin).strip()
        if asin_str in ('ASIN', 'ASIN ', '#N/A', ''):
            continue
        items.append({
            'asin': asin_str,
            'sku': str(ws.cell(row=r, column=col_sku).value or '').strip(),
            'product_name': str(ws.cell(row=r, column=col_name).value or '')[:50],
            'product_category': str(ws.cell(row=r, column=col_cat).value or ''),
            'product_subcategory': str(ws.cell(row=r, column=col_sub).value or ''),
            'owner': str(ws.cell(row=r, column=col_owner).value or '').strip(),
            'group_name': str(ws.cell(row=r, column=col_group).value or '').strip(),
            'clearance': str(ws.cell(row=r, column=col_clearance).value or '').strip() if col_clearance else '',
            'upload_time': upload_time,
        })
    return items

def _to_int(v):
    if v is None: return 0
    try: return int(float(v))
    except: return 0

def _to_float(v):
    if v is None: return 0.0
    try: return float(v)
    except: return 0.0
