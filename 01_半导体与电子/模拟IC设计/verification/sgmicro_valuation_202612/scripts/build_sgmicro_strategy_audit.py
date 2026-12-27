#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
圣邦股份（300661.SZ / 03661.HK）五大企业战略战役专项数据验真脚本
"""

import json
import os
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

ROOT = "/Users/xing/Projects/行业与个股研究/01_半导体与电子/模拟IC设计/verification/sgmicro_valuation_202612"
CACHE_DIR = os.path.join(ROOT, "cache")
VERIF_DIR = os.path.join(ROOT, "verification")
os.makedirs(VERIF_DIR, exist_ok=True)


def load_json(name):
    with open(os.path.join(CACHE_DIR, name), "r", encoding="utf-8") as f:
        return json.load(f)


def table_to_dicts(obj, idx=0):
    t = obj["data"]["data"][idx]
    cols = [c["name"] for c in t["columns"]]
    return [dict(zip(cols, r)) for r in t["rows"]]


def fmt(v, dec=2):
    if v is None:
        return "`UNVERIFIABLE`"
    return f"{v:.{dec}f}"


def fmt_pct(v, dec=2):
    if v is None:
        return "`UNVERIFIABLE`"
    return f"{v:.{dec}f}%"


def main():
    p0 = load_json("sgmicro_p0_audit_raw.json")
    hist_map = {r["period"].replace("FY", ""): r for r in p0["historical_cf_roic"]}

    bs_raw = load_json("strat_bs_21_26.json")
    bs_ann = {r["日期"].replace("Q4 FY", "").replace("FY", "")[:4]: r for r in table_to_dicts(bs_raw, 0)}
    bs_h1 = table_to_dicts(bs_raw, 1)[0]
    bs_q3 = table_to_dicts(bs_raw, 2)[0]

    cs_rows = {r["2021至2025年每年第一大客户销售收入时间"].replace("Q4 FY", "")[:4]: r
               for r in table_to_dicts(load_json("strat_cust_supp.json"), 0)}
    top5_rows = {str(r["年份"]): r for r in table_to_dicts(load_json("strat_top5_emp.json"), 0)}

    reg_raw = load_json("strat_region_emp.json")
    reg_ann_rows = table_to_dicts(reg_raw, 0)
    reg_h1_rows = table_to_dicts(reg_raw, 1)

    # Parse regional revenue map
    region_map = {}
    for yr in ["2021", "2022", "2023", "2024", "2025"]:
        rev_tot = hist_map[yr]["rev"]
        ovs_rev, dom_rev, ovs_gm, dom_gm = None, None, None, None
        for r in reg_ann_rows:
            if str(r["年份"]) == yr and r.get("2021至2025年每年主营地区"):
                name = r["2021至2025年每年主营地区"]
                if "海外" in name or "港澳" in name:
                    ovs_rev = r["2021至2025年每年主营地区收入"]
                    ovs_gm = r["2021至2025年每年主营地区毛利率"]
                elif "大陆" in name:
                    dom_rev = r["2021至2025年每年主营地区收入"]
                    dom_gm = r["2021至2025年每年主营地区毛利率"]
        if yr == "2025" and ovs_rev is None and dom_rev is not None:
            ovs_rev = round(rev_tot - dom_rev, 4)
        ovs_pct = (ovs_rev / rev_tot * 100.0) if (ovs_rev is not None and rev_tot) else None
        region_map[yr] = {"ovs_rev": ovs_rev, "ovs_pct": ovs_pct, "ovs_gm": ovs_gm, "dom_rev": dom_rev, "dom_gm": dom_gm}

    # 2026H1 regional
    h1_tot = 25.9543
    h1_ovs, h1_ovs_pct, h1_ovs_gm, h1_dom, h1_dom_gm = None, None, None, None, None
    for r in reg_h1_rows:
        nm = r.get("2026年中报主营地区")
        if nm and ("海外" in nm or "港澳" in nm):
            h1_ovs = r["2026年中报主营地区收入"]
            h1_ovs_pct = r["2026年中报主营地区收入占比"]
            h1_ovs_gm = r["2026年中报主营地区毛利率"]
        elif nm and "大陆" in nm:
            h1_dom = r["2026年中报主营地区收入"]
            h1_dom_gm = r["2026年中报主营地区毛利率"]
    region_map["2026H1"] = {"ovs_rev": h1_ovs, "ovs_pct": h1_ovs_pct, "ovs_gm": h1_ovs_gm, "dom_rev": h1_dom, "dom_gm": h1_dom_gm}

    # =========================================================
    # Table 1: 2021-2026H1 Region / Customer / Supplier / Asset-Light
    # =========================================================
    t1_rows = []
    for yr in ["2021", "2022", "2023", "2024", "2025"]:
        rev = hist_map[yr]["rev"]
        capex = hist_map[yr]["capex"]
        rg = region_map[yr]
        cs = cs_rows[yr]
        t5 = top5_rows[yr]
        bs = bs_ann[yr]

        c1_pct = cs["2021至2025年每年第一大客户销售收入占比"]
        c5_amt = t5["2021至2025年每年前五大客户销售收入合计"]
        c5_pct = (c5_amt / rev * 100.0) if (c5_amt is not None and rev) else None

        s1_amt = cs["2021至2025年每年第一大供应商采购金额"]
        s1_pct = cs["2021至2025年每年第一大供应商采购金额占比"]
        s5_amt = t5["2021至2025年每年前五大供应商采购金额合计"]
        tot_purch_est = (s1_amt / (s1_pct / 100.0)) if (s1_amt and s1_pct) else None
        s5_pct = (s5_amt / tot_purch_est * 100.0) if (s5_amt and tot_purch_est) else None

        fa = bs["2021至2025年每年固定资产"] or 0.0
        cip = (bs["2021至2025年每年在建工程"] or 0.0) / 100.0  # 百万元 -> 亿元
        ta = bs["2021至2025年每年资产总计"]
        fa_cip_ratio = (fa + cip) / ta * 100.0 if ta else None
        capex_rev = (capex / rev * 100.0) if (capex is not None and rev) else None

        gw = (bs["2021至2025年每年商誉"] or 0.0) / 100.0  # 百万元 -> 亿元
        eq = bs["2021至2025年每年归属母公司股东的权益"]
        gw_eq_pct = gw / eq * 100.0 if eq else None

        t1_rows.append({
            "period": yr,
            "ovs_rev": rg["ovs_rev"], "ovs_pct": rg["ovs_pct"], "ovs_gm": rg["ovs_gm"], "dom_gm": rg["dom_gm"],
            "c1_pct": c1_pct, "c5_amt": c5_amt, "c5_pct": c5_pct,
            "s1_pct": s1_pct, "s5_amt": s5_amt, "s5_pct": s5_pct,
            "fa_cip_yi": fa + cip, "fa_cip_pct": fa_cip_ratio, "capex_rev_pct": capex_rev,
            "gw_yi": gw, "eq_yi": eq, "gw_eq_pct": gw_eq_pct,
        })

    # Append 2026H1 (from Wind + audited 2026H1 PDF)
    h1_fa = bs_h1["2026年中报固定资产"] or 0.0
    h1_ta = bs_h1["2026年中报资产总计"]
    h1_gw = bs_h1["2026年中报商誉"] or 0.0
    h1_eq = bs_h1["2026年中报归属母公司股东的权益"]
    t1_rows.append({
        "period": "2026H1",
        "ovs_rev": region_map["2026H1"]["ovs_rev"],
        "ovs_pct": region_map["2026H1"]["ovs_pct"],
        "ovs_gm": region_map["2026H1"]["ovs_gm"],
        "dom_gm": region_map["2026H1"]["dom_gm"],
        "c1_pct": None, "c5_amt": None, "c5_pct": None,
        "s1_pct": None, "s5_amt": None, "s5_pct": None,
        "fa_cip_yi": h1_fa, "fa_cip_pct": h1_fa / h1_ta * 100.0, "capex_rev_pct": None,
        "gw_yi": h1_gw, "eq_yi": h1_eq, "gw_eq_pct": h1_gw / h1_eq * 100.0,
    })

    # 2026Q3 asset-light & goodwill check
    q3_fa = bs_q3["2026年三季报固定资产"] or 0.0
    q3_ta = bs_q3["2026年三季报资产总计"]
    q3_gw = bs_q3["2026年三季报商誉"] or 0.0
    q3_eq = bs_q3["2026年三季报归属母公司股东的权益"]

    # =========================================================
    # Table 2: 2019-2025 (+2026E) Headcount, Rev/Emp, Lagged-2Y R&D ROI
    # =========================================================
    # Revenue map including 2026E base = 57.00
    rev_all = {yr: hist_map[yr]["rev"] for yr in ["2018", "2019", "2020", "2021", "2022", "2023", "2024", "2025"]}
    rev_all["2026E"] = 57.00
    rd_all = {yr: hist_map[yr]["rd"] for yr in ["2018", "2019", "2020", "2021", "2022", "2023", "2024", "2025"]}
    # Net profit from 2019-2025 (from SG Micro report/Wind Excel)
    wb_h = openpyxl.load_workbook("/Users/xing/Projects/MarketDataVault/reports/analog_duopoly_compare.xlsx", read_only=True, data_only=True)
    ws_fc = wb_h["sgmicro_full_cycle"]
    np_map = {}
    for row in list(ws_fc.iter_rows(min_row=2, values_only=True)):
        yr_s = str(row[0]).strip()
        rev_s, nm_s = row[1], row[4]
        if yr_s in ["2019", "2020", "2021", "2022", "2023", "2024", "2025"] and rev_s and nm_s:
            np_map[yr_s] = rev_s * nm_s / 100.0
    wb_h.close()

    t2_rows = []
    for yr in ["2019", "2020", "2021", "2022", "2023", "2024", "2025", "2026E"]:
        rev = rev_all[yr]
        rd = rd_all.get(yr)
        t5 = top5_rows.get(yr)
        emp = t5["2019至2025年每年员工总数"] if t5 else (1927 if yr == "2026E" else None)  # 2026H1 PDF: 1401 / 0.7270 ≈ 1927
        rd_emp = t5["2019至2025年每年研发人员数量"] if t5 else (1401 if yr == "2026E" else None)
        rd_emp_pct = t5["2019至2025年每年研发人员占比"] if t5 else (72.70 if yr == "2026E" else None)
        rev_per_emp = (rev * 10000.0 / emp) if (emp and rev) else None  # 万元/人
        np_val = np_map.get(yr)
        np_per_emp = (np_val * 10000.0 / emp) if (emp and np_val is not None) else None  # 万元/人

        # Lagged-2Y R&D ROI = (Rev_t - Rev_{t-2}) / R&D_{t-2}
        t_minus_2 = str(int(yr[:4]) - 2)
        if t_minus_2 in rev_all and t_minus_2 in rd_all and rd_all[t_minus_2]:
            roi_2y = (rev - rev_all[t_minus_2]) / rd_all[t_minus_2]
        else:
            roi_2y = None

        t2_rows.append({
            "period": yr,
            "emp": emp, "rd_emp": rd_emp, "rd_emp_pct": rd_emp_pct,
            "rev_yi": rev, "rd_yi": rd,
            "rev_per_emp_wan": rev_per_emp, "np_per_emp_wan": np_per_emp,
            "lag2y_rd_roi": roi_2y,
            "note": "2026E按营收57亿、26H1 PDF人数1401/72.70%测算" if yr == "2026E" else ("Wind无2019-2020人数明细" if emp is None else ""),
        })

    # =========================================================
    # Table 3: M&A Goodwill (incl. Shinesilic), H-share Proceeds, Governance
    # =========================================================
    t3_items = [
        ("H股实际募资净额 (03661.HK)", "基础约 45.00 亿港元 + 超额配售 6.82 亿港元 ≈ 51.82 亿港元", "2026-06-25/26 上市，2026-07-28 完成超额配售 810.01 万股（发行价 85.20 港元）"),
        ("H股招股书募资用途分配", "研发扩品 60% / 战略投资与并购 26% / 海外销售网络 6% / 营运资金 8%", "注：26% 并购额度（约 11.7–13.5 亿港元）已大部分被申矽凌收购占用"),
        ("历年商誉 (2021–2026Q3)", "0.81 → 0.81 → 0.81 → 0.79 → 3.01 → 3.52 亿元", "2026Q3 占归母净资产 3.25%（2025年报感睿+1.51亿、亿存芯+0.71亿；2026H1 ADC/DAC+0.51亿）"),
        ("申矽凌现金收购 (2026-10-26)", "58.29% 股权 / 8.33 亿元现金（100% 估值 14.29 亿，PE~49x）", "2025营收 2.40亿/净利 720.37万/OCF -1,495.20万；26H1营收 1.50亿/净利 1,449.87万/OCF -1,463.80万；净资产 3.48亿"),
        ("申矽凌交割后备考商誉", "预计新增 ~6.30 亿元 → 总商誉 ~9.82 亿元", "备考占 26Q3 归母净资产升至 ~9.05%；备考净现金由 69.90 亿降至 ~61.57 亿元"),
        ("钰泰半导体股权处置 (2026-11-23)", "转让 25.02% 股权予艾为电子（发行股份及/或现金）", "2026H1 账面长期股权投资 3.29 亿元，最终定价待补充协议"),
        ("实际控制人及一致行动人持股", "合计 ~32.2%–34.6%（张世龙最终控制）", "鸿顺祥泰 17.09% + 宝利弘雅 7.38% + 弘威国际 4.19% + 林林 3.44% + 张勤（2026Q3 末均无质押）"),
        ("经销 vs 直销结构 (2026H1)", "经销 24.50 亿元（94.41%，毛利率 52.28%）", "直销约 1.45 亿元（5.59%，毛利率约 44.36%），典型平台型经销主导"),
        ("2025年第二期股票期权考核门槛", "2025: 38亿 / 2026: 43亿 / 2027: 48亿 / 2028: 54亿（仅考营收，不考利润）", "警示：2026Q1-Q3 已达 43.04 亿提前达标！门槛显著偏低，叠加 2025 SBC 达 4.08%、26H1 达 3.81%"),
    ]

    # Save raw consolidated JSON
    out_json = {
        "as_of_date": "2026-12-25",
        "table1_region_cust_supp_asset_light": t1_rows,
        "table2_headcount_rd_roi": t2_rows,
        "table3_ma_proceeds_governance": [{"item": a, "value": b, "note": c} for a, b, c in t3_items],
        "q3_2026_asset_check": {
            "fixed_assets_yi": round(q3_fa, 2),
            "total_assets_yi": round(q3_ta, 2),
            "fa_pct_assets": round(q3_fa / q3_ta * 100.0, 2),
            "goodwill_yi": round(q3_gw, 2),
            "equity_parent_yi": round(q3_eq, 2),
            "goodwill_pct_equity": round(q3_gw / q3_eq * 100.0, 2),
        },
    }
    with open(os.path.join(CACHE_DIR, "sgmicro_strategy_audit_raw.json"), "w", encoding="utf-8") as f:
        json.dump(out_json, f, ensure_ascii=False, indent=2)

    # =========================================================
    # Append strategy_audit sheet to sgmicro_valuation_model.xlsx
    # =========================================================
    xlsx_path = os.path.join(VERIF_DIR, "sgmicro_valuation_model.xlsx")
    wb = openpyxl.load_workbook(xlsx_path) if os.path.exists(xlsx_path) else openpyxl.Workbook()
    if "strategy_audit" in wb.sheetnames:
        del wb["strategy_audit"]
    ws = wb.create_sheet("strategy_audit")
    hdr_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    hdr_font = Font(color="FFFFFF", bold=True)

    ws.append(["表1：2021-2026H1 境外占比、客户/供应商集中度与轻资产比率"])
    headers1 = ["期间", "港澳台及海外营收(亿)", "境外占比(%)", "境外毛利(%)", "大陆毛利(%)", "第一大客户占比(%)", "前五大客户占比(%)", "第一大供应商占比(%)", "前五大供应商占比(%)", "固资+在建/总资产(%)", "CapEx/营收(%)", "商誉(亿)", "商誉/归母净资产(%)"]
    ws.append(headers1)
    for c_i in range(1, len(headers1) + 1):
        cell = ws.cell(row=2, column=c_i)
        cell.fill = hdr_fill
        cell.font = hdr_font
    for r in t1_rows:
        ws.append([r["period"],
                   round(r["ovs_rev"], 2) if r["ovs_rev"] is not None else "UNVERIFIABLE",
                   round(r["ovs_pct"], 2) if r["ovs_pct"] is not None else "UNVERIFIABLE",
                   round(r["ovs_gm"], 2) if r["ovs_gm"] is not None else "UNVERIFIABLE",
                   round(r["dom_gm"], 2) if r["dom_gm"] is not None else "UNVERIFIABLE",
                   round(r["c1_pct"], 2) if r["c1_pct"] is not None else "UNVERIFIABLE",
                   round(r["c5_pct"], 2) if r["c5_pct"] is not None else "UNVERIFIABLE",
                   round(r["s1_pct"], 2) if r["s1_pct"] is not None else "UNVERIFIABLE",
                   round(r["s5_pct"], 2) if r["s5_pct"] is not None else "UNVERIFIABLE",
                   round(r["fa_cip_pct"], 2) if r["fa_cip_pct"] is not None else "UNVERIFIABLE",
                   round(r["capex_rev_pct"], 2) if r["capex_rev_pct"] is not None else "UNVERIFIABLE",
                   round(r["gw_yi"], 2), round(r["gw_eq_pct"], 2)])

    ws.append([])
    ws.append(["表2：2019-2026E 研发人员、人均创收与滞后2年研发投入产出比(R&D ROI)"])
    ws.append(["期间", "员工总数", "研发人员", "研发占比(%)", "营收(亿)", "研发费用(亿)", "人均创收(万)", "人均创利(万)", "滞后2年R&D ROI", "备注"])
    for r in t2_rows:
        ws.append([r["period"],
                   r["emp"] if r["emp"] is not None else "UNVERIFIABLE",
                   r["rd_emp"] if r["rd_emp"] is not None else "UNVERIFIABLE",
                   round(r["rd_emp_pct"], 2) if r["rd_emp_pct"] is not None else "UNVERIFIABLE",
                   round(r["rev_yi"], 2),
                   round(r["rd_yi"], 2) if r["rd_yi"] is not None else "UNVERIFIABLE",
                   round(r["rev_per_emp_wan"], 2) if r["rev_per_emp_wan"] is not None else "UNVERIFIABLE",
                   round(r["np_per_emp_wan"], 2) if r["np_per_emp_wan"] is not None else "UNVERIFIABLE",
                   round(r["lag2y_rd_roi"], 2) if r["lag2y_rd_roi"] is not None else "UNVERIFIABLE",
                   r["note"]])

    ws.append([])
    ws.append(["表3：并购商誉、H股募资用途、实控人持股及激励考核门槛"])
    ws.append(["维度", "核心读数", "口径与核验说明"])
    for a, b, c in t3_items:
        ws.append([a, b, c])

    wb.save(xlsx_path)

    # =========================================================
    # Build Markdown Summary (3 Required Tables)
    # =========================================================
    md = []
    md.append("# 圣邦股份（300661.SZ / 03661.HK）五大企业战略战役专项数据验真\n")
    md.append("> **基准日期**：`2026-12-25`｜**数据来源**：Wind Alice 万得金融数据服务 + 公司官方公告/招股书/2025年报/2026半年报 PDF 交叉核验。\n")

    md.append("## 表 1：圣邦股份 `2021–2026H1` 境外营收占比、前五大客户/供应商集中度与轻资产比率表\n")
    md.append("| 期间 | 港澳台及海外(亿/占比) | 境外/大陆毛利率(%) | 第一大客户占比 | 前五大客户占比 | **第一大供应商占比** | 前五大供应商占比(推算) | 固资+在建/总资产 | 资本开支/营收 | 商誉(亿/占净资产) |")
    md.append("| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in t1_rows:
        md.append(
            f"| {r['period']} | {fmt(r['ovs_rev'])} ({fmt_pct(r['ovs_pct'])}) | {fmt(r['ovs_gm'])} / {fmt(r['dom_gm'])} | "
            f"{fmt_pct(r['c1_pct'])} | {fmt_pct(r['c5_pct'])} | **{fmt_pct(r['s1_pct'])}** | {fmt_pct(r['s5_pct'])} | "
            f"{fmt_pct(r['fa_cip_pct'])} | {fmt_pct(r['capex_rev_pct'])} | {fmt(r['gw_yi'])} ({fmt_pct(r['gw_eq_pct'])}) |"
        )
    md.append(f"\n> *注*：`2026Q3` 最新固资/总资产为 **`{q3_fa/q3_ta*100:.2f}%`**（`7.18 / 129.25` 亿），商誉/归母净资产为 **`{q3_gw/q3_eq*100:.2f}%`**（`3.52 / 108.50` 亿）；`2026H1` 客户/供应商占比财报不披露，标 `UNVERIFIABLE`。\n")

    md.append("## 表 2：圣邦股份 `2019–2026E` 研发人员规模、人均创收与滞后 2 年研发投入产出比（R&D ROI）演化表\n")
    md.append("| 期间 | 员工总数(人) | 研发人员(人/占比) | 营收(亿) | 研发费用(亿) | 人均创收(万元) | 人均创利(万元) | **滞后 2 年 R&D ROI** | 备注 |")
    md.append("| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")
    for r in t2_rows:
        md.append(
            f"| {r['period']} | {r['emp'] if r['emp'] is not None else '`UNVERIFIABLE`'} | "
            f"{(str(r['rd_emp']) + ' (' + fmt_pct(r['rd_emp_pct']) + ')') if r['rd_emp'] is not None else '`UNVERIFIABLE`'} | "
            f"{fmt(r['rev_yi'])} | {fmt(r['rd_yi'])} | {fmt(r['rev_per_emp_wan'])} | {fmt(r['np_per_emp_wan'])} | "
            f"**{fmt(r['lag2y_rd_roi'])}x** | {r['note']} |" if r['lag2y_rd_roi'] is not None else
            f"| {r['period']} | {r['emp'] if r['emp'] is not None else '`UNVERIFIABLE`'} | "
            f"{(str(r['rd_emp']) + ' (' + fmt_pct(r['rd_emp_pct']) + ')') if r['rd_emp'] is not None else '`UNVERIFIABLE`'} | "
            f"{fmt(r['rev_yi'])} | {fmt(r['rd_yi'])} | {fmt(r['rev_per_emp_wan'])} | {fmt(r['np_per_emp_wan'])} | "
            f"`UNVERIFIABLE` | {r['note']} |"
        )
    md.append("\n> *公式*：`滞后 2 年 R&D ROI = (营业总收入_t - 营业总收入_{t-2}) / 研发费用_{t-2}`。\n")

    md.append("## 表 3：并购商誉（含申矽凌）、H 股募资用途、实控人持股及股权激励考核门槛清单\n")
    md.append("| 战略/治理核验项 | 核心数据与结论 | 口径与风险提示 |")
    md.append("| :--- | :--- | :--- |")
    for a, b, c in t3_items:
        md.append(f"| **{a}** | {b} | {c} |")

    md_text = "\n".join(md) + "\n"
    md_path = os.path.join(VERIF_DIR, "strategy_audit_summary.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_text)

    print(md_text)
    print(f"\n[SAVED] Markdown: {md_path}")
    print(f"[SAVED] Excel Sheet 'strategy_audit' appended to: {xlsx_path}")


if __name__ == "__main__":
    main()
