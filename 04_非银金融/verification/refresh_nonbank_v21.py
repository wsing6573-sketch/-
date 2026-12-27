#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Non-Bank Research 2027 — Unified One-Click Maintenance & Refresh Script (v2.1)

Usage:
  python3 verification/refresh_nonbank_v21.py --mode local   # Fast offline refresh from MarketDataVault + Lucky/portfolio.yaml
  python3 verification/refresh_nonbank_v21.py --mode wind    # Full refresh: local cache + live Wind MCP (10Y CGB, HKDCNY, A/H prices & dividend)

Outputs:
  - verification/latest_refresh_snapshot.json
  - verification/latest_refresh_card.md (ready-to-review Execution Card + Correlation + Southbound Tax Spread)

Guardrails:
  - Strict Wind-first data hygiene: NEVER silently substitute AKShare/Sina for Wind data.
  - Read-only ticker extraction from Lucky/portfolio.yaml (no position/balance amounts logged).
"""

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pandas as pd
import yaml

BASE_DIR = Path("/Users/xing/Projects/04_非银金融")
VAULT_DIR = Path("/Users/xing/Projects/MarketDataVault")
LUCKY_DIR = Path("/Users/xing/Projects/Lucky")
OUT_JSON = BASE_DIR / "verification" / "latest_refresh_snapshot.json"
OUT_MD = BASE_DIR / "verification" / "latest_refresh_card.md"

CORE_TARGETS = [
    ("000776.SZ", "广发证券", "1776.HK", "券商"),
    ("601319.SH", "中国人保", "2328.HK", "财险"),
    ("601318.SH", "中国平安", "2318.HK", "综合险"),
    ("601601.SH", "中国太保", "2601.HK", "综合险"),
    ("601211.SH", "国泰海通", "2611.HK", "券商"),
    ("601336.SH", "新华保险", "1336.HK", "纯寿险"),
    ("601688.SH", "华泰证券", "6886.HK", "券商"),
    ("600030.SH", "中信证券", "6030.HK", "券商"),
]


def _collect_tables(node: Any, out: List[Dict[str, Any]]):
    if isinstance(node, dict):
        if "columns" in node and "rows" in node:
            cols = [c["name"] if isinstance(c, dict) else str(c) for c in (node.get("columns") or [])]
            rows = node.get("rows") or []
            if cols and rows:
                out.append({"columns": cols, "rows": rows})
        for v in node.values():
            _collect_tables(v, out)
    elif isinstance(node, list):
        for item in node:
            _collect_tables(item, out)


def load_lucky_active_tickers() -> List[Tuple[str, str]]:
    """Read-only extraction of active A-share ticker codes from Lucky/portfolio.yaml."""
    pf_path = LUCKY_DIR / "portfolio.yaml"
    if not pf_path.exists():
        return []
    data = yaml.safe_load(pf_path.read_text(encoding="utf-8")) or {}
    out: List[Tuple[str, str]] = []
    for key in ["holdings", "positions", "core_holdings", "stocks"]:
        val = data.get(key)
        if isinstance(val, list):
            for item in val:
                if isinstance(item, dict):
                    code = str(item.get("code") or item.get("ticker") or item.get("symbol") or "").strip()
                    name = str(item.get("name") or "").strip()
                    shares = item.get("shares")
                    status = str(item.get("status") or "").lower()
                    if code and re.match(r"^\d{6}\.(SH|SZ)$", code):
                        if shares is not None and float(shares) <= 0:
                            continue
                        if status in ("closed", "sold", "inactive"):
                            continue
                        out.append((code, name))
    seen = set()
    uniq = []
    for c, n in out:
        if c not in seen:
            seen.add(c)
            uniq.append((c, n))
    return uniq


def classify_ma20_zone(dev_pct: float) -> str:
    if dev_pct > 15.0:
        return "🟣 亢奋止盈警戒 (>+15%)"
    if dev_pct > 12.0:
        return "🔵 偏离过热区 (+12%~+15%)"
    if dev_pct >= 0.0:
        return "🟢 站稳MA20甜蜜带 (0%~+12%)"
    if dev_pct >= -1.5:
        return "🟡 防抖缓冲观察 (-1.5%~0%)"
    return "🔴 弱势破位等待 (<-1.5%)"


def compute_execution_card_and_corr() -> Tuple[Dict[str, Any], Dict[str, Any]]:
    tech_card: Dict[str, Any] = {}
    ret_series: Dict[str, pd.Series] = {}

    for code, name, h_code, subsector in CORE_TARGETS:
        p = VAULT_DIR / "kline_cache" / f"{code}.csv"
        if not p.exists():
            tech_card[code] = {"name": name, "subsector": subsector, "status": "UNVERIFIABLE (NO_LOCAL_KLINE)"}
            continue
        df = pd.read_csv(p)
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").reset_index(drop=True)
        close = float(df["close"].iloc[-1])
        ma20 = float(df["close"].tail(20).mean())
        ma60 = float(df["close"].tail(60).mean())
        low20 = float(df["low"].tail(20).min())
        dev20 = (close / ma20 - 1.0) * 100.0
        eff_break = round(ma20 * 0.985, 2)
        tp_alert = round(ma20 * 1.15, 2)
        tech_card[code] = {
            "name": name,
            "h_code": h_code,
            "subsector": subsector,
            "date": str(df["date"].iloc[-1].date()),
            "close": round(close, 2),
            "ma20": round(ma20, 2),
            "ma60": round(ma60, 2),
            "low20": round(low20, 2),
            "ma20_dev_pct": round(dev20, 2),
            "ma20_eff_break_px": eff_break,
            "ma20_tp_alert_px": tp_alert,
            "zone": classify_ma20_zone(dev20),
        }
        ret_series[code] = df.set_index("date")["close"].pct_change().tail(250).rename(code)

    # Lucky correlation check (>0.65)
    lucky_tickers = load_lucky_active_tickers()
    lucky_rets: Dict[str, pd.Series] = {}
    for code, name in lucky_tickers:
        p = VAULT_DIR / "kline_cache" / f"{code}.csv"
        if p.exists():
            df = pd.read_csv(p)
            df["date"] = pd.to_datetime(df["date"])
            df = df.sort_values("date")
            lucky_rets[f"{code}({name})"] = df.set_index("date")["close"].pct_change().tail(250)

    # Also check pairwise among core 5 green-light candidates
    corr_summary: Dict[str, Any] = {
        "lucky_active_count": len(lucky_tickers),
        "vs_lucky": {},
        "pairwise_nonbank_over_065": [],
    }
    for code, name, _, _ in CORE_TARGETS[:5]:
        if code not in ret_series:
            continue
        s_nb = ret_series[code]
        corrs = []
        for l_label, s_l in lucky_rets.items():
            if l_label.startswith(code):
                continue
            joined = pd.concat([s_nb, s_l], axis=1).dropna()
            if len(joined) >= 60:
                c_val = float(joined.iloc[:, 0].corr(joined.iloc[:, 1]))
                corrs.append((l_label, round(c_val, 3)))
        corrs.sort(key=lambda x: x[1], reverse=True)
        over_065 = [x for x in corrs if x[1] > 0.65]
        corr_summary["vs_lucky"][f"{code}({name})"] = {
            "over_065_count": len(over_065),
            "over_065_list": over_065,
            "top3": corrs[:3],
        }

    codes_list = [(c, n) for c, n, _, _ in CORE_TARGETS[:5] if c in ret_series]
    for i in range(len(codes_list)):
        for j in range(i + 1, len(codes_list)):
            c1, n1 = codes_list[i]
            c2, n2 = codes_list[j]
            joined = pd.concat([ret_series[c1], ret_series[c2]], axis=1).dropna()
            if len(joined) >= 60:
                val = round(float(joined.iloc[:, 0].corr(joined.iloc[:, 1])), 3)
                if val > 0.65:
                    corr_summary["pairwise_nonbank_over_065"].append(
                        {"pair": f"{n1}({c1}) vs {n2}({c2})", "corr_1y": val}
                    )

    return tech_card, corr_summary


def fetch_wind_live_macro_and_ah() -> Dict[str, Any]:
    if str(LUCKY_DIR) not in sys.path:
        sys.path.insert(0, str(LUCKY_DIR))
    from wind_client import WindCreditsExhausted, call_wind  # noqa: E402

    def safe_q(question: str) -> Dict[str, Any]:
        try:
            resp = call_wind("general", "general_query_data", {"question": question}, timeout=60)
            tables: List[Dict[str, Any]] = []
            _collect_tables(resp, tables)
            return {"ok": True, "tables": tables}
        except WindCreditsExhausted as e:
            return {"ok": False, "error": f"WIND_CREDITS_EXHAUSTED: {e}"}
        except Exception as e:
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    return {
        "cn10y_and_fx": safe_q("查询中国10年期国债到期收益率最新数值，以及港元兑人民币(HKDCNY.IB)最新即期汇率"),
        "hk_execution_ma": safe_q(
            "查询广发证券(1776.HK)、中信证券(6030.HK)、中国财险(2328.HK)、中国太保(2601.HK)、国泰海通(2611.HK)、中国平安(2318.HK)最新收盘价、20日均线MA20、60日均线MA60和近20日最低价"
        ),
        "ah_snapshot": safe_q(
            "查询广发证券(000776.SZ,1776.HK)、国泰海通(601211.SH,2611.HK)、华泰证券(601688.SH,6886.HK)、"
            "中信证券(600030.SH,6030.HK)、中国平安(601318.SH,2318.HK)、中国太保(601601.SH,2601.HK)、"
            "中国人保(601319.SH)、中国财险(2328.HK)、新华保险(601336.SH,1336.HK)最新收盘价、市净率PB(LF)和股息率(TTM)"
        ),
    }


def render_markdown(snapshot: Dict[str, Any]) -> str:
    lines = [
        f"# 非银投研日常刷新快照（v2.1 自动生成）",
        "",
        f"> **生成时间**：`{snapshot['generated_at']}` ｜ **运行模式**：`{snapshot['mode']}`",
        "",
        "## 一、实盘交易执行卡（20日均线 MA20 偏离度、有效破位线与亢奋止盈警戒）",
        "",
        "| 标的 | 子赛道 | 数据日 | 收盘价 | MA20 / MA60 | MA20偏离度 | 20日低点 / 有效破位线(`-1.5%`) | 右侧止盈警戒(`+15%`) | 当前状态 |",
        "| :--- | :---: | :---: | ---: | :---: | ---: | :---: | ---: | :--- |",
    ]
    for code, info in snapshot["execution_card"].items():
        if "close" not in info:
            lines.append(f"| {info.get('name', code)} (`{code}`) | {info.get('subsector','')} | — | — | — | — | — | — | {info.get('status')} |")
            continue
        lines.append(
            f"| **{info['name']}** (`{code}`) | {info['subsector']} | {info['date']} | {info['close']:.2f} | "
            f"`{info['ma20']:.2f} / {info['ma60']:.2f}` | `{info['ma20_dev_pct']:+.2f}%` | "
            f"`{info['low20']:.2f} / {info['ma20_eff_break_px']:.2f}` | `{info['ma20_tp_alert_px']:.2f}` | {info['zone']} |"
        )

    lines.extend([
        "",
        "## 二、Lucky 1年滚动相关性体检（`>0.65` 强制合并计仓红线）",
        "",
        f"- Lucky 活跃 A 股持仓样本数：`{snapshot['correlation']['lucky_active_count']}`",
        "- 非银候选池内部 `>0.65` 合并警告：",
    ])
    pairs = snapshot["correlation"]["pairwise_nonbank_over_065"]
    if pairs:
        for item in pairs:
            lines.append(f"  - 🔴 **{item['pair']}**：1年相关性 `{item['corr_1y']}`（`>0.65`，若同持必须合并计仓）")
    else:
        lines.append("  - 🟢 无超标组合")

    lines.append("- 非银候选股 vs Lucky 现有持仓 `>0.65` 命中：")
    for label, stats in snapshot["correlation"]["vs_lucky"].items():
        if stats["over_065_count"] > 0:
            lines.append(f"  - 🔴 **{label}**：命中 {stats['over_065_count']} 项 → `{stats['over_065_list']}`")
        else:
            top1 = stats["top3"][0] if stats["top3"] else ("无", 0.0)
            lines.append(f"  - 🟢 **{label}**：0 项超标（最高相关：`{top1[0]} = {top1[1]}`）")

    if snapshot["mode"] == "wind":
        lines.extend(["", "## 三、Wind MCP 实时宏观与 A/H 原始表摘要", ""])
        for k, v in (snapshot.get("wind_live") or {}).items():
            lines.append(f"- `{k}`：ok=`{v.get('ok')}`，返回表数=`{len(v.get('tables') or [])}`")
            if not v.get("ok"):
                lines.append(f"  - Error: `{v.get('error')}`")

    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Non-Bank 2027 Unified Refresh Tool (v2.1)")
    parser.add_argument("--mode", choices=["local", "wind"], default="local", help="local=offline vault only; wind=vault + live Wind MCP")
    args = parser.parse_args()

    tech_card, corr = compute_execution_card_and_corr()
    snapshot: Dict[str, Any] = {
        "generated_at": datetime.now().isoformat(),
        "mode": args.mode,
        "execution_card": tech_card,
        "correlation": corr,
        "wind_live": fetch_wind_live_macro_and_ah() if args.mode == "wind" else "SKIPPED_LOCAL_MODE",
    }

    OUT_JSON.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    OUT_MD.write_text(render_markdown(snapshot), encoding="utf-8")
    print(f"Refresh complete ({args.mode}). Saved:\n  - {OUT_JSON}\n  - {OUT_MD}")


if __name__ == "__main__":
    main()
