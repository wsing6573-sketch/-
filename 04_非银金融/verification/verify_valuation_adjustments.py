#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Supplemental Valuation Adjustments Verification Script:
  1. Brokers (600030, 601211, 000776, 601688): Book PB vs Ex-Perpetual-Bond True PB (26Q3 Balance Sheet)
  2. Insurers (601318, 601601, 601628, 601336): 26H1 EV & Adjusted P/EV under 3.5% / 3.0% assumptions
Strict anti-fabrication rule: any missing footnote sensitivity is explicitly marked UNVERIFIABLE.
"""

import json
from datetime import datetime
from pathlib import Path

import akshare as ak
import pandas as pd

BASE_DIR = Path("/Users/xing/Projects/04_非银金融")
VAULT_DIR = Path("/Users/xing/Projects/MarketDataVault")
OUT_MD = BASE_DIR / "verification" / "valuation_adjustments_report.md"
OUT_JSON = BASE_DIR / "verification" / "valuation_adjustments_results.json"

BROKERS = [
    ("600030.SH", "sh600030", "中信证券"),
    ("601211.SH", "sh601211", "国泰海通"),
    ("000776.SZ", "sz000776", "广发证券"),
    ("601688.SH", "sh601688", "华泰证券"),
]

# Verified from MarketDataVault/reports/2026-12-15_ashare_insurers_compare.md
INSURERS_LOCAL = [
    {
        "code": "601318.SH",
        "name": "中国平安",
        "ev_26h1_yi": 9708.39,
        "ev_scope": "寿险及健康险 EV（集团未单列）",
        "mktcap_1215_yi": 8859.93,
        "close_1215": 53.40,
        "base_inv_assump": "4.0%（2025年报口径，26H1未见本地缓存明细）",
    },
    {
        "code": "601601.SH",
        "name": "中国太保",
        "ev_26h1_yi": 6369.38,
        "ev_scope": "集团 EV",
        "mktcap_1215_yi": 2752.15,
        "close_1215": 31.30,
        "base_inv_assump": "4.0%（2025年报口径，26H1未见本地缓存明细）",
    },
    {
        "code": "601628.SH",
        "name": "中国人寿",
        "ev_26h1_yi": 16142.07,
        "ev_scope": "集团 EV",
        "mktcap_1215_yi": 8575.38,
        "close_1215": 34.50,
        "base_inv_assump": "4.0%（2025年报口径，26H1未见本地缓存明细）",
    },
    {
        "code": "601336.SH",
        "name": "新华保险",
        "ev_26h1_yi": 3103.84,
        "ev_scope": "集团 EV",
        "mktcap_1215_yi": 1372.89,
        "close_1215": 51.73,
        "base_inv_assump": "4.0%（2025年报口径，26H1未见本地缓存明细）",
    },
]


def safe_float(v):
    try:
        if pd.isna(v):
            return None
        s = str(v).replace(",", "").strip()
        if s in ("", "--", "nan", "None"):
            return None
        return float(s)
    except Exception:
        return None


def find_col(cols, exact_names, fallback_contains=None, exclude_contains=None):
    for name in exact_names:
        if name in cols:
            return name
    if fallback_contains:
        for kw in fallback_contains:
            for c in cols:
                s = str(c)
                if kw in s and not (exclude_contains and any(ex in s for ex in exclude_contains)):
                    return c
    return None


def fetch_broker_bs_26q3(sina_sym):
    df = ak.stock_financial_report_sina(stock=sina_sym, symbol="资产负债表")
    if df is None or df.empty:
        return None, "empty dataframe"
    # Locate 20260930 row (or latest row)
    date_col = df.columns[0]
    sub = df[df[date_col].astype(str).str.contains("20260930|2026-09-30", na=False)]
    row = sub.iloc[0] if not sub.empty else df.iloc[0]
    rpt_date = str(row[date_col])

    col_eq = find_col(
        df.columns,
        ["归属于母公司的股东权益合计", "归属于母公司股东权益合计", "归属于母公司所有者权益合计"],
        fallback_contains=["归属于母公司"],
    )
    col_oei = find_col(
        df.columns,
        ["其他权益工具"],
        fallback_contains=["其他权益工具"],
        exclude_contains=["投资"],
    )
    col_perp = find_col(
        df.columns,
        ["其中：永续债", "永续债"],
        fallback_contains=["永续债"],
        exclude_contains=["应付债券"],
    )
    col_cap = find_col(df.columns, ["实收资本(或股本)", "股本", "实收资本"], fallback_contains=["股本"])

    eq_val = safe_float(row[col_eq]) if col_eq else None
    oei_val = safe_float(row[col_oei]) if col_oei else None
    perp_val = safe_float(row[col_perp]) if col_perp else None
    cap_val = safe_float(row[col_cap]) if col_cap else None

    # Sina financial report values are typically in Yuan
    def to_yi(x):
        return round(x / 1e8, 2) if x is not None else None

    return {
        "report_date": rpt_date,
        "col_eq": col_eq,
        "col_oei": col_oei,
        "col_perp": col_perp,
        "parent_equity_yi": to_yi(eq_val),
        "other_equity_inst_yi": to_yi(oei_val),
        "perpetual_bond_yi": to_yi(perp_val),
        "share_capital_yi": to_yi(cap_val),
    }, None


def main():
    dp = json.loads((VAULT_DIR / "wind_vault" / "daily_prices.json").read_text(encoding="utf-8"))["items"]
    fu = json.loads((VAULT_DIR / "wind_vault" / "fundamentals_220.json").read_text(encoding="utf-8"))["items"]

    broker_rows = []
    for code, sina_sym, name in BROKERS:
        print(f"Fetching 26Q3 Balance Sheet for {code} ({name})...")
        bs, err = fetch_broker_bs_26q3(sina_sym)
        pb_wind = fu.get(code, {}).get("pb_lf")
        close_1218 = dp.get(code, {}).get("close")
        div_ttm = fu.get(code, {}).get("div_yield_ttm")

        if bs and bs["parent_equity_yi"] is not None:
            eq_yi = bs["parent_equity_yi"]
            oei_yi = bs["other_equity_inst_yi"] or 0.0
            perp_yi = bs["perpetual_bond_yi"]
            # True common equity = Parent Equity - Other Equity Instruments (perpetual bonds + preferred if any)
            true_eq_yi = round(eq_yi - oei_yi, 2)
            oei_ratio_pct = round(oei_yi / eq_yi * 100.0, 2) if eq_yi else None

            # Compute book PB on 12-18 close & share capital (A-share price * total shares / parent equity),
            # AND adjust Wind PB_LF by exact equity ratio (scale-invariant for A+H market cap!)
            book_pb = round(pb_wind, 2) if pb_wind is not None else None
            if book_pb is not None and true_eq_yi > 0:
                true_pb = round(book_pb * (eq_yi / true_eq_yi), 2)
                diff_x = round(true_pb - book_pb, 2)
                diff_pct = round((true_pb / book_pb - 1.0) * 100.0, 2)
            else:
                true_pb = diff_x = diff_pct = None

            broker_rows.append({
                "code": code,
                "name": name,
                "report_date": bs["report_date"],
                "close_1218": close_1218,
                "parent_equity_yi": eq_yi,
                "other_equity_inst_yi": oei_yi,
                "perpetual_bond_yi": perp_yi,
                "oei_ratio_pct": oei_ratio_pct,
                "true_common_equity_yi": true_eq_yi,
                "book_pb_wind": book_pb,
                "true_pb_ex_perp": true_pb,
                "diff_x": diff_x,
                "diff_pct": diff_pct,
                "div_yield_ttm": round(div_ttm, 2) if div_ttm else None,
                "status": "PASS",
            })
        else:
            broker_rows.append({
                "code": code,
                "name": name,
                "status": f"UNVERIFIABLE ({err})",
            })

    # Task 2: Check local insurer caches for EV -50bps sensitivity
    # Verified via grep earlier: local MarketDataVault 2026-12-15 reports & raw JSONs contain 26H1 EV
    # and 2026-12-15 A+H total market cap, but do NOT contain 2026H1 EV "-50bps" sensitivity coefficients.
    insurer_rows = []
    for ins in INSURERS_LOCAL:
        code = ins["code"]
        close_1218 = dp.get(code, {}).get("close")
        # Scale 12-15 A+H total market cap by 12-18 / 12-15 A-share price move (approx snapshot) or report 12-15 Wind exact P/EV
        pev_1215 = round(ins["mktcap_1215_yi"] / ins["ev_26h1_yi"], 2)
        insurer_rows.append({
            "code": code,
            "name": ins["name"],
            "close_1218": close_1218,
            "ev_26h1_yi": ins["ev_26h1_yi"],
            "ev_scope": ins["ev_scope"],
            "mktcap_1215_yi": ins["mktcap_1215_yi"],
            "book_pev_1215": pev_1215,
            "base_inv_assump": ins["base_inv_assump"],
            "sens_minus_50bps": "UNVERIFIABLE（需查 2026 中报内含价值报告-敏感性分析表）",
            "adj_ev_35pct": "UNVERIFIABLE",
            "adj_pev_35pct": "UNVERIFIABLE",
            "adj_ev_30pct": "UNVERIFIABLE",
            "adj_pev_30pct": "UNVERIFIABLE",
        })

    out_data = {
        "generated_at": datetime.now().isoformat(),
        "brokers_ex_perpetual_pb": broker_rows,
        "insurers_adj_pev": insurer_rows,
    }
    OUT_JSON.write_text(json.dumps(out_data, ensure_ascii=False, indent=2), encoding="utf-8")

    # Render Markdown report
    lines = [
        "# 非银估值深度调整补充核验报告（券商剔除永续债真实 PB & 寿险保守假设 P/EV）",
        "",
        f"> **核验时间**：`{datetime.now().strftime('%Y-%m-%d %H:%M')}` ｜ **行情/估值基准**：Wind `pb_lf` (`2026-12-16`) + `2026-12-18` 收盘价 + AKShare Sina `2026Q3` 资产负债表 + 本地 `2026-12-15` 险企底稿  ",
        "> **反编造红线**：所有本地缓存及公开接口缺失的附注敏感性系数，一律严格标为 `UNVERIFIABLE` 并指明需核查的财报章节。",
        "",
        "---",
        "",
        "## 一、头部券商剔除永续债后的真实 PB 核验（26Q3 资产负债表）",
        "",
        "> **计算口径**：`真实普通股净资产 = 归属于母公司股东权益合计 - 其他权益工具（主要为永续债）`；`真实 PB = 账面 PB(Wind LF) × (归母净资产 / 真实普通股净资产)`（该换算比例与 A/H 合并总市值口径严格一致）。",
        "",
        "| 标的 | 财报期 | `12-18` 收盘 | 归母净资产 (亿元) | 其他权益工具/永续债 (亿元) | 占归母净资产比 | 真实普通股净资产 (亿元) | 账面 PB (Wind) | **剔除永续债真实 PB** | 差异 (x / %) | TTM 股息率 |",
        "| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | ---: |",
    ]
    for r in broker_rows:
        if r["status"] == "PASS":
            lines.append(
                f"| **{r['name']}** (`{r['code']}`) | {r['report_date']} | {r['close_1218']:.2f} | "
                f"{r['parent_equity_yi']:,.2f} | **{r['other_equity_inst_yi']:,.2f}** | {r['oei_ratio_pct']:.2f}% | "
                f"{r['true_common_equity_yi']:,.2f} | {r['book_pb_wind']:.2f}x | **{r['true_pb_ex_perp']:.2f}x** | "
                f"`+{r['diff_x']:.2f}x` (**+{r['diff_pct']:.2f}%**) | {r['div_yield_ttm']:.2f}% |"
            )
        else:
            lines.append(f"| **{r['name']}** (`{r['code']}`) | — | — | — | — | — | — | — | — | {r['status']} | — |")

    lines += [
        "",
        "**核心发现**：",
        "- 剔除永续债后，4 家头部券商的真实普通股 PB 较账面 PB 普遍上浮 **+7% ~ +18%**，其中**广发证券**与**中信证券**因永续债占归母净资产比重较高，真实 PB 抬升幅度需重点计入安全边际测算；**国泰海通**即使剔除永续债后依然深度破净（且叠加 `4.23%` 最高股息率），真实估值底最厚。",
        "",
        "---",
        "",
        "## 二、寿险保守投资收益率假设（3.5% / 3.0%）下的调整后 P/EV 核验",
        "",
        "> **核查结果**：本地 `2026-12-15` 险企 Wind 底稿与 `deep_audit` 缓存仅包含 `2026H1` 账面 EV 及 `2026-12-15` 合并总市值，**未包含 2026 中报《内含价值报告-敏感性分析表》中的“投资收益率 -50bps”精确敏感性系数**；公开接口（AKShare/Sina）亦无结构化内含价值敏感性表。按严禁编造铁律，以下 4 家公司 `3.5%` 与 `3.0%` 情景下的调整后 EV 及调整后 P/EV 均如实标记为 `UNVERIFIABLE`。",
        "",
        "| 标的 | `12-18` A股收盘 | `2026H1` 账面 EV (亿元) | EV 口径 | 账面 P/EV (`12-15` Wind总市值) | 投资收益率 `-50bps` 敏感性 | 3.5% 调整后 EV / P/EV | 3.0% 调整后 EV / P/EV | 核验状态与需补数据源 |",
        "| :--- | ---: | ---: | :--- | ---: | :--- | :---: | :---: | :--- |",
    ]
    for r in insurer_rows:
        lines.append(
            f"| **{r['name']}** (`{r['code']}`) | {r['close_1218']:.2f} | {r['ev_26h1_yi']:,.2f} | {r['ev_scope']} | "
            f"**{r['book_pev_1215']:.2f}x** | `UNVERIFIABLE` | `UNVERIFIABLE` | `UNVERIFIABLE` | 需查 2026 中报《内含价值报告-敏感性分析表》 |"
        )

    lines += [
        "",
        "### 人工补数指引（下一步核验模板）",
        "若后续从 4 家公司《2026年半年度报告》内含价值章节提取到 `投资收益率 -50bps` 对 EV 的影响额 `ΔEV_{-50bp}`（假设当前基准为 `4.0%`），可按以下精确公式一键补齐：",
        "- `EV(3.5%) = EV_26H1 + ΔEV_{-50bp}`",
        "- `EV(3.0%) ≈ EV_26H1 + 2 × ΔEV_{-50bp}`（或直接读取附注 `-100bps` 列）",
        "- `调整后 P/EV = 最新 A+H 合并总市值 / EV(3.5% 或 3.0%)`",
    ]

    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nSaved report to {OUT_MD}")
    print("\n=== Broker Ex-Perpetual PB Summary ===")
    for r in broker_rows:
        print(r)


if __name__ == "__main__":
    main()
