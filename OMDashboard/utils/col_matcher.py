"""supplement raw_data 列名容错匹配工具

亚马逊各站点下载的"库存-补充"报告列名存在差异：
- US:  inv-age-0-to-90-days / inv-age-0-to-30-days ...
- JP:  inventory-age-0-to-90-days ...
- 部分版本列名带空格/下划线/大小写不同

本模块提供 精确 → 包含 两级匹配，统一入口 pick()。
"""
import json


def _norm(s):
    """规范化列名：小写、去空格、下划线→连字符"""
    return str(s).strip().lower().replace(' ', '').replace('_', '-').replace('　', '')


def load_raw(s):
    """把 supplement 记录里的 raw_data 解析为 dict（兼容 str / dict）"""
    if not s:
        return {}
    if isinstance(s, dict):
        return s
    try:
        return json.loads(s)
    except Exception:
        return {}


def pick(raw, *candidates):
    """在 raw_data dict 中按候选列名容错取值。
    1) 精确匹配（忽略大小写/空格/下划线）
    2) 包含匹配（处理 inv-age vs inventory-age 等前缀差异）
    返回第一个命中的值；未命中返回 None。
    """
    if not raw:
        return None
    norm_map = {}
    for k, v in raw.items():
        nk = _norm(k)
        if nk and nk not in norm_map:
            norm_map[nk] = v
    # 1) 精确匹配
    for c in candidates:
        v = norm_map.get(_norm(c))
        if v is not None:
            return v
    # 2) 包含匹配：候选串是某个 key 的子串
    norm_candidates = [_norm(c) for c in candidates]
    for nc in norm_candidates:
        if not nc:
            continue
        for k, v in norm_map.items():
            if nc in k:
                return v
    return None


def age_keys(low, high):
    """生成库龄分段列候选名，兼容各站点差异：
    - 前缀: inv-age（US）/ inventory-age（JP）
    - 连字符: 0-to-30-days / 0-30-days
    - 末段: 456-plus-days（US）/ 365-plus-days（JP）
    返回候选名列表，配合 pick() 使用。
    """
    keys = []
    for prefix in ('inv-age', 'inventory-age'):
        if low in (456, 365) and str(high).lower() in ('plus', '+'):
            keys.append(f'{prefix}-{low}-plus-days')
        else:
            for sep in ('-to-', '-'):
                keys.append(f'{prefix}-{low}{sep}{high}-days')
    return keys
