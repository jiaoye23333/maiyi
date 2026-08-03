# Append missing content to 02_低库存水平费测算.py
import os

path = r'd:\自制工具\库存管理\OMDashboard\pages\02_📊_低库存水平费测算.py'

rest = '''

with tab2:
    if len(df_tier2_worsening) > 0:
        st.markdown("**🔴 高风险SKU（T30<28, T90≥28）- 分层决策**")

        st.markdown("### 🚚 物流时效 & 运费设置")
        st.caption("时效各SKU统一，运费按产品在下方漏斗中逐个填入")
        t2_cols = st.columns(3)
        t2_keys = ['slow_sea', 'fast_sea', 'air']
        t2_labels = ['🚢 慢海时效(天)', '⚡ 快海时效(天)', '✈️ 空运时效(天)']
        for i, (mk, ml) in enumerate(zip(t2_keys, t2_labels)):
            with t2_cols[i]:
                st.markdown(f"**{ml}**")
                d = st.number_input(
                    f't2_transit_{mk}', value=st.session_state.logistics_modes[mk]['days'],
                    min_value=1, max_value=120, step=1, key=f't2_transit_{mk}',
                    label_visibility='collapsed',
                )
                st.session_state.logistics_modes[mk]['days'] = d

        s_days = st.session_state.logistics_modes['slow_sea']['days']
        f_days = st.session_state.logistics_modes['fast_sea']['days']
        a_days = st.session_state.logistics_modes['air']['days']
        s_wk = min(12, max(1, int(s_days / 7) + 1))
        f_wk = min(12, max(1, int(f_days / 7) + 1))
        a_wk = min(12, max(1, int(a_days / 7) + 1))

        WEEKLY_FEE_RATE = 0.50

        st.markdown('---\n### 第一层：🚢 慢海测算')
        st.caption('自动计算，无需输入。每周滚动计算T30和T90，仅当BOTH<28天时收费。若12周内任何一周BOTH<28即存在缺口。')

        layer1_rows = []
        for _, r in df_tier2_worsening.iterrows():
            dr = float(r['日均销量']) if r['日均销量'] != '-' else 0
            stk = int(r['可售库存']) + int(r['入库接收中'])
            sr = int(r['保守补货']) if r['保守补货'] != '-' else 0
            size_tier = r.get('尺寸分段', '') or ''
            if dr <= 0: continue
            log_info = logistics_by_sku.get(r['SKU'], {'in_transit_qty': 0})
            in_transit = log_info['in_transit_qty']
            t30v = r['_t30n']
            t90v = r['_t90n']

            w_n, fee_n, cum_n, t30_n, t90_n, ok_n = sim_weekly_t30_t90(stk, dr, t90v, in_transit, s_wk, size_tier=size_tier, gap_from_week=1)
            w_s, fee_s, cum_s, t30_s, t90_s, ok_s = sim_weekly_t30_t90(stk, dr, t90v, sr + in_transit, s_wk, size_tier=size_tier, gap_from_week=s_wk)

            nothing_fee = round(cum_n[-1], 0)
            replenish_fee = round(cum_s[-1], 0)
            has_gap = not ok_s

            if has_gap:
                min_rep = calc_min_replenish_to_cover(stk, dr, t90v, in_transit, s_wk, size_tier=size_tier)
            else:
                min_rep = 0
            if has_gap and sr == 0:
                sr_display = f'需{min_rep}件'
            elif has_gap and sr > 0 and sr < min_rep:
                sr_display = f'{sr}件(需≥{min_rep})'
            else:
                sr_display = sr if sr > 0 else '无需补货'

            gap_parts = [f'初始T30={t30v}, T90={t90v}']
            for wi in range(12):
                if t30_n[wi] < 28 and t90_n[wi] < 28:
                    gap_parts.append(f'不操作→W{wi+1}跌破BOTH<28(T30={t30_n[wi]},T90={t90_n[wi]})')
                    break
            else:
                gap_parts.append('不操作→全程BOTH≥28 ✅')
            for wi in range(s_wk - 1, 12):
                if t30_s[wi] < 28 and t90_s[wi] < 28:
                    gap_parts.append(f'含补货(到货{s_wk}周起)→W{wi+1}跌破BOTH<28(T30={t30_s[wi]},T90={t90_s[wi]})')
                    break
                elif t30_s[wi] >= 28 or t90_s[wi] >= 28:
                    if wi == 11:
                        gap_parts.append(f'含补货(到货{s_wk}周起)→全程BOTH≥28 ✅')
            gap_detail = '；'.join(gap_parts)

            layer1_rows.append({
                'SKU': r['SKU'], '产品名': r['产品名'],
                '补货数量': sr_display,
                '不操作低库存费': nothing_fee,
                '补货后低库存费': replenish_fee,
                '结果': '✅ 无缺口' if not has_gap else '❌ 仍有缺口',
                '缺口分析': gap_detail,
                '_dr': dr, '_stk': stk, '_sr': sr, '_size': size_tier,
                '_in_transit': in_transit, '_t30': t30v, '_t90': t90v,
                '_t30_s': t30_s, '_t90_s': t90_s, '_min_rep': min_rep,
            })

        if layer1_rows:
            df_l1 = pd.DataFrame(layer1_rows)
            df_l1['_sort'] = df_l1['结果'].apply(lambda x: 0 if '❌' in str(x) else 1)
            df_l1 = df_l1.sort_values('_sort')

            def c_l1(v):
                if '✅' in str(v): return 'color: #16a34a; font-weight: 700'
                if '❌' in str(v): return 'color: #dc2626; font-weight: 700'
                return ''
            st.dataframe(df_l1[['SKU','产品名','补货数量','不操作低库存费','补货后低库存费','结果','缺口分析']]
                         .style.map(c_l1, subset=['结果']), use_container_width=True, hide_index=True)

            # ========== 第二层：⚡ 快海测算 ==========
            layer1_fail = [r for r in layer1_rows if '❌' in r['结果']]
            if layer1_fail:
                st.markdown(f'---\n### 第二层：⚡ 快海测算')
                st.caption(f'以下{len(layer1_fail)}个产品慢海仍有缺口。慢海是基线(不加成本)，快海需填运费计算额外成本。')
                st.markdown('''
                **成本对比公式：**
                - **补货数量** = 保守补货量（按头程时效刚好不断货），补货数量不分方案统一
                - **慢海基线成本** = 慢海缺口期低库存费（运费不加，因为日常就是锚定慢海）
                - **快海额外成本** = (快海运费 − 慢海运费) × 补货数量
                - **快海节省** = 慢海缺口期费 − 快海缺口期费
                - **净节省** = 快海节省 − 快海额外成本
                - **净节省 > 0** → 推荐快海；否则继续慢海
                ''')

                df_l2_edit = pd.DataFrame([{
                    'SKU': r['SKU'], '产品名': r['产品名'],
                    '补货数量': r['_min_rep'] if r['_min_rep'] > 0 else (r['_sr'] if r['_sr'] > 0 else 0),
                    '慢海运费($/件)': st.session_state.logistics_modes['slow_sea']['fee_per_unit'],
                    '快海运费($/件)': st.session_state.logistics_modes['fast_sea']['fee_per_unit'],
                } for r in layer1_fail])

                edited_l2 = st.data_editor(df_l2_edit, use_container_width=True, hide_index=True,
                    column_config={
                        '补货数量': st.column_config.NumberColumn('补货数量(件)', format="%d"),
                        '慢海运费($/件)': st.column_config.NumberColumn('慢海运费($/件)', min_value=0.0, step=0.05, format='$%.2f'),
                        '快海运费($/件)': st.column_config.NumberColumn('快海运费($/件)', min_value=0.0, step=0.05, format='$%.2f'),
                    })

                l2_results = []
                l2_still_fail = []
                for _, erow in edited_l2.iterrows():
                    orig = next(r for r in layer1_fail if r['SKU'] == erow['SKU'])
                    dr, stk = orig['_dr'], orig['_stk']
                    sr = int(erow['补货数量']) if erow['补货数量'] > 0 else 0
                    size_tier, in_transit = orig['_size'], orig['_in_transit']
                    t90_init_l2 = orig['_t90']
                    s_fee_input = float(erow['慢海运费($/件)'])
                    f_fee_input = float(erow['快海运费($/件)'])

                    _, _, cum_s_l2, _, _, ok_s_l2 = sim_weekly_t30_t90(stk, dr, t90_init_l2, sr + in_transit, s_wk, size_tier=size_tier, gap_from_week=s_wk)
                    _, _, cum_f_l2, _, _, ok_f_l2 = sim_weekly_t30_t90(stk, dr, t90_init_l2, sr + in_transit, f_wk, size_tier=size_tier, gap_from_week=f_wk)
                    s_gap_fee = cum_s_l2[-1]
                    f_gap_fee = cum_f_l2[-1]

                    extra_shipping = round(sr * (f_fee_input - s_fee_input), 0) if sr > 0 else 0
                    fee_saved = round(s_gap_fee - f_gap_fee, 0)
                    net_saving = round(fee_saved - extra_shipping, 0)
                    fast_still_gap = not ok_f_l2

                    l2_results.append({
                        'SKU': erow['SKU'], '产品名': erow['产品名'],
                        '补货数量': sr,
                        '慢海低库存费': round(s_gap_fee, 0),
                        '快海低库存费': round(f_gap_fee, 0),
                        '快海额外运费': extra_shipping,
                        '节省低库存费': fee_saved,
                        '净节省': net_saving,
                        '推荐': '✅ 快海更优' if net_saving > 0 else '⚠️ 慢海更省钱',
                        '缺口': '❌ 仍有' if fast_still_gap else '✅ 已覆盖',
                        '_s_gap': s_gap_fee, '_f_gap': f_gap_fee,
                    })
                    if fast_still_gap:
                        l2_still_fail.append(erow)

                if l2_results:
                    df_l2 = pd.DataFrame(l2_results)
                    def c_l2(v):
                        if '更优' in str(v) or '已覆盖' in str(v): return 'color: #16a34a; font-weight: 700'
                        if '省钱' in str(v) or '仍有' in str(v): return 'color: #e67e22; font-weight: 600'
                        return ''
                    st.markdown('**⬇ 快海 vs 慢海 对比结果（慢海为基线）**')
                    st.dataframe(df_l2[['SKU','产品名','补货数量','慢海低库存费','快海低库存费','快海额外运费','节省低库存费','净节省','推荐','缺口']]
                                 .style.map(c_l2, subset=['推荐','缺口']), use_container_width=True, hide_index=True)

                    # ========== 第三层：✈️ 空运测算 ==========
                    if l2_still_fail:
                        st.markdown(f'---\n### 第三层：✈️ 空运测算')
                        st.caption(f'以下{len(l2_still_fail)}个产品快海仍有缺口。填入空运费后自动三种方案比选。')

                        df_l3_edit = pd.DataFrame([{
                            'SKU': erow['SKU'], '产品名': erow['产品名'],
                            '补货数量': next(r['_sr'] for r in layer1_fail if r['SKU'] == erow['SKU']),
                            '空运运费($/件)': st.session_state.logistics_modes['air']['fee_per_unit'],
                        } for erow in l2_still_fail])

                        edited_l3 = st.data_editor(df_l3_edit, use_container_width=True, hide_index=True,
                            column_config={
                                '补货数量': st.column_config.NumberColumn('补货数量(件)', format="%d"),
                                '空运运费($/件)': st.column_config.NumberColumn('空运运费($/件)', min_value=0.0, step=0.05, format='$%.2f'),
                            })

                        l3_results = []
                        for _, erow3 in edited_l3.iterrows():
                            orig = next(r for r in layer1_fail if r['SKU'] == erow3['SKU'])
                            dr, stk = orig['_dr'], orig['_stk']
                            sr = int(erow3['补货数量']) if erow3['补货数量'] > 0 else 0
                            size_tier, in_transit = orig['_size'], orig['_in_transit']
                            t90_init_l3 = orig['_t90']
                            l2_match = next(r for r in l2_results if r['SKU'] == erow3['SKU'])

                            a_fee_input = float(erow3['空运运费($/件)'])
                            _, _, cum_a_l3, _, _, _ = sim_weekly_t30_t90(stk, dr, t90_init_l3, sr + in_transit, a_wk, size_tier=size_tier, gap_from_week=a_wk)
                            a_gap_fee = cum_a_l3[-1]

                            s_cost = l2_match['_s_gap']
                            f_cost = l2_match['_f_gap']
                            s_fee_rate_l3 = st.session_state.logistics_modes['slow_sea']['fee_per_unit']
                            a_extra = round(sr * (a_fee_input - s_fee_rate_l3), 0) if sr > 0 else 0
                            a_total = round(a_gap_fee + a_extra, 0)

                            costs = {
                                '🚢 慢海': round(s_cost, 0),
                                '⚡ 快海': round(f_cost, 0),
                                '✈️ 空运': a_total,
                            }
                            best = min(costs, key=costs.get)

                            l3_results.append({
                                'SKU': erow3['SKU'], '产品名': erow3['产品名'],
                                '补货数量': sr,
                                '🚢 慢海总成本': round(s_cost, 0),
                                '⚡ 快海总成本': round(f_cost, 0),
                                '✈️ 空运总成本': a_total,
                                '推荐方案': best,
                            })

                        if l3_results:
                            df_l3 = pd.DataFrame(l3_results)
                            def c_l3(v):
                                if '空运' in str(v): return 'color: #2563eb; font-weight: 700'
                                if '快海' in str(v): return 'color: #e67e22; font-weight: 600'
                                if '慢海' in str(v): return 'color: #16a34a; font-weight: 600'
                                return ''
                            st.markdown('**⬇ 三种方案总成本对比（慢海为基线）**')
                            st.dataframe(df_l3.style.map(c_l3, subset=['推荐方案']), use_container_width=True, hide_index=True)

                    st.info('''
                    💡 **费用对比逻辑说明（慢海为基线）**：
                    - 所有产品日常锚定**慢海发货**，故慢海不产生额外运费成本
                    - **快海总成本** = 快海缺口期费 + (快海运费−慢海运费)×补货量
                    - **净节省 > 0** → 快海多出的运费能被省下的低库存费覆盖 → 推荐快海
                    - **净节省 < 0** → 快海不划算，继续维持慢海
                    - 第三层空运同理，三种方案选总成本最低
                    ''')

            else:
                st.success('🎉 所有高风险SKU均可用慢海覆盖！')

            with st.expander("📖 案例：每周滚动测算明细（即将恶化·慢海测算）", expanded=False):
                if len(df_tier2_worsening) > 0:
                    st.markdown(_render_calc_detail(df_tier2_worsening.iloc[0], logistics_by_sku, avg_transit_map))
                else:
                    st.caption("无可展示的示例")
            st.markdown("**🚚 在途物流追踪**")
            _render_in_transit_tracking(df_tier2_worsening, '即将恶化')
            st.divider()
            st.markdown("**📋 完整费用模拟**")
            _render_fee_sim(df_tier2_worsening, 't2w')
    else:
        st.success("✅ 当前筛选下无高风险SKU")

with tab3:
    if len(df_tier2_improving) > 0:
        st.markdown("**🟢 改善中SKU（T30≥28, T90<28）**")
        st.dataframe(fmt_table(df_tier2_improving, ['T30供货天数', 'T90供货天数']), use_container_width=True, hide_index=True)
        st.markdown("---\n**📊 监控项**")
        today_dt3 = datetime.now()
        for _, r in df_tier2_improving.iterrows():
            sku = r['SKU']
            t30 = r['_t30n']
            t90 = r['_t90n']
            log_info = logistics_by_sku.get(sku, {'shipments': []})
            has_gap = True
            if log_info['shipments']:
                for s in log_info['shipments']:
                    d_str = s[1]; qty = s[0]
                    if not d_str or d_str == '-': continue
                    try:
                        d = datetime.strptime(d_str[:10], '%Y-%m-%d')
                        days_to = (d - today_dt3).days
                        if 0 <= days_to <= t30:
                            has_gap = False
                    except: pass
            alerts = []
            if t30 < 32:
                alerts.append('⚠️ T30接近28，需关注')
            if has_gap:
                alerts.append('⚠️ 到货前有空窗期')
            alert_text = ' | '.join(alerts) if alerts else '✅ 正常'
            st.markdown(f"**{r['产品名']} - {sku}**：{alert_text}")
        st.divider()
        with st.expander("📖 案例：每周滚动测算明细（即将改善）", expanded=False):
            if len(df_tier2_improving) > 0:
                st.markdown(_render_calc_detail(df_tier2_improving.iloc[0], logistics_by_sku, avg_transit_map))
            else:
                st.caption("无可展示的示例")
        st.divider()
        st.markdown("**🚚 在途物流追踪**")
        _render_in_transit_tracking(df_tier2_improving, '即将改善')
    else:
        st.success("✅ 当前筛选下无改善中SKU")

with tab4:
    if len(df_tier3) > 0:
        st.markdown("**🔮 恶化趋势（28≤T30<40, T30<T90）- 每周T30滚动倒计时**")
        st.caption('按周模拟T30+T90滚动（含现有在途到达），计算不操作时第几周BOTH<28，倒推补货最晚到货周。')
        slow_days = st.session_state.logistics_modes['slow_sea']['days']
        slow_weeks = round(slow_days / 7)
        s_wk_t4 = min(12, max(1, int(slow_days / 7) + 1))
        data_t4 = []
        for _, r in df_tier3.iterrows():
            t30 = r['_t30n']
            t90v = r['_t90n']
            dr = float(r['日均销量']) if r['日均销量'] != '-' else 0
            stk = int(r['可售库存']) + int(r['入库接收中'])
            size_tier = r.get('尺寸分段', '') or ''
            if dr <= 0: continue
            log_info = logistics_by_sku.get(r['SKU'], {'in_transit_qty': 0})
            in_transit = log_info['in_transit_qty']

            _, _, _, t30_n, t90_n, ok_n = sim_weekly_t30_t90(stk, dr, t90v, in_transit, s_wk_t4, size_tier=size_tier, gap_from_week=1)

            gap_week = None
            for wi in range(12):
                if t30_n[wi] < 28 and t90_n[wi] < 28:
                    gap_week = wi + 1
                    break

            deadline_week = gap_week if gap_week else 12

            if gap_week is None:
                status_t4 = '✅ 在途保障无缺口'
            elif slow_weeks < deadline_week:
                status_t4 = '✅ 慢海来得及'
            elif slow_weeks == deadline_week:
                status_t4 = '⚠️ 慢海仅刚好赶上'
            else:
                status_t4 = '❌ 慢海来不及'

            min_rep_t4 = 0
            if gap_week:
                min_rep_t4 = calc_min_replenish_to_cover(stk, dr, t90v, in_transit, deadline_week, size_tier=size_tier)

            rep_display_t4 = f'需补{min_rep_t4}件' if min_rep_t4 > 0 else ('无需补货' if gap_week is None else '需补货')
            gap_display = f'W{gap_week}' if gap_week else '全程无缺口'

            data_t4.append({
                'SKU': r['SKU'], '产品名': r['产品名'],
                'T30当前': t30,
                '缺口周': gap_display,
                '最晚到货周': f'W{deadline_week}' if gap_week else '-',
                '当前在途': in_transit,
                '慢海到货需': f'W{slow_weeks}',
                '免缺口需补': rep_display_t4,
                '状态': status_t4,
            })

        df_t4 = pd.DataFrame(data_t4)

        def color_t4(v):
            if '✅' in str(v): return 'color: #16a34a; font-weight: 700'
            if '⚠️' in str(v): return 'color: #e67e22; font-weight: 700'
            if '❌' in str(v): return 'color: #dc2626; font-weight: 700'
            return ''

        st.dataframe(df_t4.style.map(color_t4, subset=['状态']), use_container_width=True, hide_index=True)
        st.info('''
        **每周T30滚动逻辑：**
        - 从当前库存开始，每周消耗 日均销量×7 件
        - T30 = 当周库存 ÷ 日均销量（库存耗尽时T30=0）
        - T90 同步滚动更新（90日移动窗）
        - **缺口周** = 首次BOTH<28的周 → 补货需在此周前到达
        - **慢海来得及** = 慢海到货周 < 缺口周
        - **免缺口需补** = 在 deadline 周到达后，12周全程BOTH≥28的最小补货量
        ''')
        st.divider()
        with st.expander("📖 案例：每周滚动测算明细（前瞻预警·不操作）", expanded=False):
            if len(df_tier3) > 0:
                st.markdown(_render_calc_detail(df_tier3.iloc[0], logistics_by_sku, avg_transit_map))
            else:
                st.caption("无可展示的示例")
        st.divider()
        st.markdown("**🚚 在途物流追踪**")
        _render_in_transit_tracking(df_tier3, '前瞻')
    else:
        st.success("✅ 当前筛选下无恶化趋势SKU")

# =============================
# 5. 全部SKU总览（可折叠）
# =============================
with st.expander("📋 查看全部SKU供货天数总览", expanded=False):
    def color_urgency(v):
        if v == '🔴 紧急': return 'background-color: #fce4e4'
        if v == '🟡 预警': return 'background-color: #fff3cd'
        if v == '🟠 关注': return 'background-color: #fff8e1'
        return ''

    all_display = df_filtered.copy()
    all_display['历史已收总费用'] = all_display['历史已收总费用'].apply(
        lambda x: f"${x:.2f}" if isinstance(x, (int, float)) else x)
    all_display['历史单件费用'] = all_display['历史单件费用'].apply(
        lambda x: f"${x:.2f}" if isinstance(x, (int, float)) else x)

    show_cols = ['SKU', '产品名', '负责人', '小组', '可售库存', '入库接收中',
                 '日均销量', '估算供货天数', '紧急程度', '历史单件费用', '历史已收总费用']
    st.dataframe(
        all_display[show_cols].style.map(color_urgency, subset=['紧急程度']),
        use_container_width=True, hide_index=True)
    st.caption("💡 可售库存+FBA在途=当前亚马逊库存总量；物流在途=ERP追踪的在途数量（数据可能比FBA在途更新更全）")

st.divider()

# =============================
# 6. 图表
# =============================
st.markdown('<div class="section-title">📊 供货天数分布</div>', unsafe_allow_html=True)

col_c1, col_c2 = st.columns(2)

with col_c1:
    chart_df = df_filtered.copy()
    chart_df['天数'] = pd.to_numeric(chart_df['估算供货天数'], errors='coerce')
    chart_df = chart_df.dropna(subset=['天数']).sort_values('天数')
    chart_df['标签'] = chart_df['SKU'].str[-12:]

    fig = px.bar(chart_df, x='标签', y='天数', color='紧急程度',
                 color_discrete_map={'🔴 紧急': '#e74c3c', '🟡 预警': '#f39c12',
                                     '🟠 关注': '#f1c40f', '🟢 正常': '#2ecc71'},
                 title="各SKU供货天数", labels={'标签': 'SKU', '天数': '供货天数'})
    fig.add_hline(y=28, line_dash="dash", line_color="red", annotation_text="阈值28天")
    fig.update_layout(height=380, margin=dict(l=20, r=20, t=40, b=20))
    st.plotly_chart(fig, use_container_width=True)

with col_c2:
    charged_count = len(df_charged); safe_count = len(df_filtered) - charged_count
    fig2 = px.pie(values=[charged_count, safe_count],
                  names=['收费', '安全'],
                  color=['收费', '安全'],
                  color_discrete_map={'收费': '#e74c3c', '安全': '#2ecc71'},
                  title="收费SKU占比")
    fig2.update_traces(textinfo='label+percent', textposition='inside')
    fig2.update_layout(height=380, margin=dict(l=20, r=20, t=40, b=20))
    st.plotly_chart(fig2, use_container_width=True)

st.divider()
st.caption("低库存水平费测算 · 每7天更新一次数据 · 供货天数由 可售库存÷日均销量(近7天) 估算，与亚马逊30/90天滚动计算存在偏差，仅供参考。建议结合亚马逊后台'历史供应天数'综合判断。")
'''

with open(path, 'a', encoding='utf-8') as f:
    f.write(rest)
print('Appended successfully')
