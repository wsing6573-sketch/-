#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2027 A+H 黄金股深度研究 — 一键日常实战刷新脚本（refresh_gold_v21.py，v2.4 支持 --live 在线刷新）。

用法：
  python3 /Users/xing/Projects/03_有色与资源/黄金/verification/refresh_gold_v21.py --live      # 实时拉取 Yahoo Finance 四锚 + GVZ + H股 MA20 + 本地 A股
  python3 /Users/xing/Projects/03_有色与资源/黄金/verification/refresh_gold_v21.py --offline   # 纯离线快速读取本地缓存与最新核验底稿

自动产出：
  - verification/latest_refresh_snapshot.json
  - verification/latest_refresh_card.md

包含 4 大核心刷新模块：
  1. 宪法左侧四锚（10Y TIPS / DXY / GLD / GDX-GLD，严格 AND 布尔式）+ 黄金波动率指数（GVZ）变盘预警；
  2. 7 标的（5 只 A 股 + 山东黄金 H + 招金矿业 H）MA20 交易执行卡（收盘、MA20、-1.5%/-2.5% 止损、+12%/+15% 止盈）；
  3. 实时双汇率 A/H 溢价与港股通 20% 股息税净股息率快照；
  4. Lucky 活跃持仓 1 年期收益率相关性实测体检（> 0.65 集中度预警）+ 黄金股内部两两相关性。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import yaml

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
VAULT_DIR = Path("/Users/xing/Projects/MarketDataVault")
LUCKY_DIR = Path("/Users/xing/Projects/Lucky")

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import data_utils as du  # noqa: E402

OUT_JSON = SCRIPT_DIR / "latest_refresh_snapshot.json"
OUT_MD = SCRIPT_DIR / "latest_refresh_card.md"
G_PER_OZ = 31.1035
REF_HKDCNY = 0.8557

CORE_A_TARGETS = [
    ("601899.SH", "紫金矿业", "02899.HK", "T1 压舱石底仓(默认1席)"),
    ("600489.SH", "中金黄金", None, "T1 候选池(衰退切换)"),
    ("600988.SH", "赤峰黄金", "06693.HK", "T2 核心阿尔法观察"),
    ("000975.SZ", "山金国际", None, "T2 低负债成长(防追高)"),
    ("600547.SH", "山东黄金", "01787.HK", "T3 高弹性右侧期权"),
]

CORE_H_EXEC_TARGETS = [
    ("01787.HK", "1787.HK", "山东黄金 H", "T3 右侧执行锚"),
    ("01818.HK", "1818.HK", "招金矿业 H", "T4 暂规避"),
]


def load_lucky_active_tickers() -> List[Tuple[str, str]]:
    """只读提取 Lucky/portfolio.yaml 中的当前活跃 A 股持仓代码（绝不修改任何持仓文件）。"""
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
    uniq: List[Tuple[str, str]] = []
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


def compute_tech_card_and_corr() -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """计算 5 只 A 股黄金标的 MA20 执行卡及与 Lucky 活跃持仓的 1 年期收益率相关性（>0.65 预警）。"""
    tech_card: Dict[str, Any] = {}
    gold_rets: Dict[str, pd.Series] = {}

    for code, name, h_code, tier in CORE_A_TARGETS:
        df = du.load_kline_cache(code, vault_dir=VAULT_DIR)
        if df is None or df.empty or len(df) < 20:
            tech_card[code] = {"name": name, "tier": tier, "status": "UNVERIFIABLE (NO_LOCAL_KLINE)"}
            continue
        close = float(df["close"].iloc[-1])
        ma20 = float(df["close"].tail(20).mean())
        ma60 = float(df["close"].tail(60).mean()) if len(df) >= 60 else None
        low20 = float(df["low"].tail(20).min()) if "low" in df.columns else None
        dev20 = (close / ma20 - 1.0) * 100.0
        tech_card[code] = {
            "name": name,
            "h_code": h_code,
            "tier": tier,
            "ccy": "¥",
            "date": str(df["date"].iloc[-1].date()),
            "close": round(close, 2),
            "ma20": round(ma20, 2),
            "ma60": round(ma60, 2) if ma60 else None,
            "low20": round(low20, 2) if low20 else None,
            "ma20_dev_pct": round(dev20, 2),
            "break_15_px": round(ma20 * 0.985, 2),
            "break_25_px": round(ma20 * 0.975, 2),
            "overheat_12_px": round(ma20 * 1.12, 2),
            "tp_15_px": round(ma20 * 1.15, 2),
            "zone": classify_ma20_zone(dev20),
            "status": "OK",
        }
        gold_rets[code] = df.set_index("date")["close"].pct_change().tail(250).rename(code)

    lucky_tickers = load_lucky_active_tickers()
    lucky_rets: Dict[str, pd.Series] = {}
    for code, name in lucky_tickers:
        df = du.load_kline_cache(code, vault_dir=VAULT_DIR)
        if df is not None and len(df) >= 60:
            lucky_rets[f"{code}({name})"] = df.set_index("date")["close"].pct_change().tail(250)

    corr_summary: Dict[str, Any] = {
        "lucky_active_count": len(lucky_tickers),
        "lucky_active_list": [f"{c}({n})" for c, n in lucky_tickers],
        "vs_lucky": {},
        "pairwise_gold_matrix": [],
        "pairwise_gold_over_065": [],
    }

    for code, name, _, _ in CORE_A_TARGETS:
        if code not in gold_rets:
            continue
        s_g = gold_rets[code]
        corrs = []
        for l_label, s_l in lucky_rets.items():
            if l_label.startswith(code):
                continue
            joined = pd.concat([s_g, s_l], axis=1).dropna()
            if len(joined) >= 60:
                val = round(float(joined.iloc[:, 0].corr(joined.iloc[:, 1])), 3)
                corrs.append((l_label, val))
        corrs.sort(key=lambda x: x[1], reverse=True)
        over = [x for x in corrs if x[1] > 0.65]
        corr_summary["vs_lucky"][f"{code}({name})"] = {
            "over_065_count": len(over),
            "over_065_list": over,
            "top3": corrs[:3],
        }

    codes_list = [(c, n) for c, n, _, _ in CORE_A_TARGETS if c in gold_rets]
    for i in range(len(codes_list)):
        c1, n1 = codes_list[i]
        row_c = {"name": f"{n1}({c1})"}
        for j in range(len(codes_list)):
            c2, n2 = codes_list[j]
            if i == j:
                row_c[n2] = 1.0
            else:
                joined = pd.concat([gold_rets[c1], gold_rets[c2]], axis=1).dropna()
                val = round(float(joined.iloc[:, 0].corr(joined.iloc[:, 1])), 3) if len(joined) >= 60 else None
                row_c[n2] = val
                if j > i and val is not None and val > 0.65:
                    corr_summary["pairwise_gold_over_065"].append({"pair": f"{n1} vs {n2}", "corr_1y": val})
        corr_summary["pairwise_gold_matrix"].append(row_c)

    return tech_card, corr_summary


def fetch_live_yf_updates() -> Dict[str, Any]:
    """--live 模式：实时通过 Yahoo Finance 刷新 DXY、GLD、GDX、GVZ、H 股 MA20 与汇率。"""
    import yfinance as yf  # type: ignore

    out: Dict[str, Any] = {"anchors": None, "gvz": None, "hk_tech": {}, "fx": {}}
    series: Dict[str, pd.Series] = {}
    for key, sym in [
        ("DXY", "DX-Y.NYB"),
        ("GLD", "GLD"),
        ("GDX", "GDX"),
        ("GVZ", "^GVZ"),
        ("01787.HK", "1787.HK"),
        ("01818.HK", "1818.HK"),
        ("HKDCNY", "HKDCNY=X"),
        ("USDCNY", "CNY=X"),
    ]:
        df, err = du.safe_call(f"live_yf_{key}", yf.download, sym, period="3mo", progress=False, auto_adjust=False)
        if df is not None and not df.empty:
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = [c[0] for c in df.columns]
            s = df["Close"].dropna().astype(float)
            s.index = pd.to_datetime(s.index).tz_localize(None)
            series[key] = s.sort_index()

    if "USDCNY" in series:
        out["fx"]["usdcny"] = round(float(series["USDCNY"].iloc[-1]), 4)
    if "HKDCNY" in series:
        out["fx"]["hkdcny"] = round(float(series["HKDCNY"].iloc[-1]), 4)
    if "GVZ" in series:
        out["gvz"] = {"date": str(series["GVZ"].index[-1].date()), "val": round(float(series["GVZ"].iloc[-1]), 2), "source": "Yahoo Finance (^GVZ)"}

    # H-share MA20 card
    for hc, _, nm, tier in CORE_H_EXEC_TARGETS:
        s = series.get(hc)
        if s is not None and len(s) >= 20:
            cl = float(s.iloc[-1])
            m20 = float(s.tail(20).mean())
            dev = (cl / m20 - 1.0) * 100.0
            out["hk_tech"][hc] = {
                "name": nm,
                "tier": tier,
                "ccy": "HK$",
                "date": str(s.index[-1].date()),
                "close": round(cl, 2),
                "ma20": round(m20, 2),
                "ma20_dev_pct": round(dev, 2),
                "break_15_px": round(m20 * 0.985, 2),
                "break_25_px": round(m20 * 0.975, 2),
                "overheat_12_px": round(m20 * 1.12, 2),
                "tp_15_px": round(m20 * 1.15, 2),
                "zone": classify_ma20_zone(dev),
                "status": "OK",
            }

    # Live 4 Anchors (strict AND boolean)
    anchors = []
    # 1. TIPS from local Wind EDB
    p_edb = VAULT_DIR / "wind_vault" / "commodity_edb.json"
    tips_s = None
    if p_edb.exists():
        edb = json.loads(p_edb.read_text(encoding="utf-8")).get("items", {})
        for m in ((edb.get("gold_real_yield") or {}).get("data") or {}).get("metrics") or []:
            if "实际收益率" in str((m.get("meta") or {}).get("name", "")):
                rows = [(pd.to_datetime(str(d)), du._to_float(v)) for d, v in zip(m.get("date") or [], m.get("value") or []) if du._to_float(v) is not None]
                if rows:
                    tips_s = pd.Series(dict(rows)).sort_index()
    if tips_s is not None and len(tips_s) >= 21:
        lv, v20, m20 = float(tips_s.iloc[-1]), float(tips_s.iloc[-21]), float(tips_s.tail(20).mean())
        chg = round(lv - v20, 4)
        b = (chg < 0) and (lv < m20)
        anchors.append({"anchor": "美国10年期通胀保值债券实际利率（10Y TIPS）", "latest_date": str(tips_s.index[-1].date()), "latest_val": f"{lv:.2f}%", "chg_20d": f"{chg:+.2f}pct", "ma20": f"{m20:.2f}%", "signal": "共振(看多)" if b else "未共振(压制)", "bullish_bool": b, "missing": False, "source": "MarketDataVault Wind EDB (G0005428)"})
    else:
        anchors.append({"anchor": "美国10年期通胀保值债券实际利率（10Y TIPS）", "latest_date": None, "latest_val": None, "chg_20d": None, "ma20": None, "signal": "缺", "bullish_bool": None, "missing": True, "source": "UNVERIFIABLE"})

    for key, label, want_down, prefix in [
        ("DXY", "美元指数（DXY）", True, ""),
        ("GLD", "SPDR 黄金交易型开放式指数基金（GLD）", False, "$"),
    ]:
        s = series.get(key)
        if s is not None and len(s) >= 21:
            lv, v20, m20 = float(s.iloc[-1]), float(s.iloc[-21]), float(s.tail(20).mean())
            chg = round((lv / v20 - 1.0) * 100.0, 2)
            b = ((chg < 0) and (lv < m20)) if want_down else ((chg > 0) and (lv > m20))
            anchors.append({"anchor": label, "latest_date": str(s.index[-1].date()), "latest_val": f"{prefix}{lv:.2f}", "chg_20d": f"{chg:+.2f}%", "ma20": f"{prefix}{m20:.2f}", "signal": "共振(看多)" if b else "未共振(压制)", "bullish_bool": b, "missing": False, "source": f"Yahoo Finance ({key})"})
        else:
            anchors.append({"anchor": label, "latest_date": None, "latest_val": None, "chg_20d": None, "ma20": None, "signal": "缺", "bullish_bool": None, "missing": True, "source": "UNVERIFIABLE"})

    if "GDX" in series and "GLD" in series:
        df_r = pd.DataFrame({"GDX": series["GDX"], "GLD": series["GLD"]}).dropna()
        if len(df_r) >= 21:
            r = df_r["GDX"] / df_r["GLD"]
            lv, v20, m20 = float(r.iloc[-1]), float(r.iloc[-21]), float(r.tail(20).mean())
            chg = round((lv / v20 - 1.0) * 100.0, 2)
            b = (chg > 0) and (lv > m20)
            anchors.append({"anchor": "金矿股相对黄金ETF比值（GDX/GLD）", "latest_date": str(r.index[-1].date()), "latest_val": f"{lv:.4f}", "chg_20d": f"{chg:+.2f}%", "ma20": f"{m20:.4f}", "signal": "共振(看多)" if b else "未共振(压制)", "bullish_bool": b, "missing": False, "source": "Yahoo Finance (GDX / GLD)"})
    if len(anchors) < 4:
        anchors.append({"anchor": "金矿股相对黄金ETF比值（GDX/GLD）", "latest_date": None, "latest_val": None, "chg_20d": None, "ma20": None, "signal": "缺", "bullish_bool": None, "missing": True, "source": "UNVERIFIABLE"})

    miss = sum(1 for a in anchors if a["missing"])
    bull = sum(1 for a in anchors if a["bullish_bool"] is True)
    verdict = f"UNVERIFIABLE（缺失 {miss}/4 项）" if miss > 1 else (f"达成左侧共振（{bull}/4，有效观测 {4-miss}/4）" if bull >= 3 else f"未达成共振（{bull}/4 < 3/4，有效观测 {4-miss}/4；维持防御/观察）")
    out["anchors"] = {"anchors": anchors, "bullish_count": bull, "missing_count": miss, "valid_count": 4 - miss, "verdict": verdict}
    return out


def load_cached_v2_anchors_and_ah() -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    res_path = SCRIPT_DIR / "verification_results.json"
    if not res_path.exists():
        return {}, {}, {}, {}
    doc = json.loads(res_path.read_text(encoding="utf-8"))
    return doc.get("constants", {}), doc.get("left_four_anchors", {}), doc.get("g16_scissors_and_ah_tax", {}), doc.get("hk_ma20_defense_card", {})


def render_refresh_card(
    run_ts: str,
    mode: str,
    constants: Dict[str, Any],
    four_anchors: Dict[str, Any],
    gvz: Optional[Dict[str, Any]],
    tech_card: Dict[str, Any],
    corr_summary: Dict[str, Any],
    g16: Dict[str, Any],
) -> str:
    usdcny = constants.get("usdcny", 6.7030)
    hkdcny = constants.get("hkdcny", 0.8556)
    gvz_str = f"`{gvz['val']}` ({gvz['date']}, {gvz['source']})" if gvz else "`UNVERIFIABLE`"
    lines: List[str] = [
        "# 2027 A+H 黄金股日常实战刷新卡（`latest_refresh_card.md` · v2.4）",
        "",
        f"- **刷新时间**：`{run_ts}`（模式：`{mode}`） ｜ **统一换算**：`{G_PER_OZ} g/oz` ｜ **汇率锚**：`USD/CNY = {usdcny:.4f}` / `HKD/CNY = {hkdcny:.4f}`",
        f"- **宪法左侧四锚判定（严格 AND）**：**{four_anchors.get('verdict', 'UNVERIFIABLE')}** ｜ **黄金波动率（GVZ）**：{gvz_str}",
        f"- **Lucky 当前活跃持仓数**：`{corr_summary['lucky_active_count']}` 只（相关性 `> 0.65` 触发席位集中度预警）",
        "",
        "---",
        "",
        "## 一、宪法左侧四锚近 20 日状态（`≥ 3/4` 且美联储停加息触发进攻共振）",
        "",
    ]

    fa_headers = ["左侧锚定指标", "最新日期", "最新读数", "近20日变化", "20日均线", "状态", "来源"]
    fa_rows = [
        [a["anchor"], a["latest_date"], a["latest_val"], a["chg_20d"], a["ma20"], f"**{a['signal']}**", a["source"]]
        for a in (four_anchors.get("anchors") or [])
    ]
    lines.append(du.render_markdown_table(fa_headers, fa_rows, alignments=["left", "center", "right", "right", "right", "center", "left"]))

    lines.extend([
        "",
        "## 二、A+H 核心黄金标的 MA20 交易执行卡（含阶梯止盈与止损线）",
        "",
    ])
    tc_headers = ["标的", "定位", "收盘价", "MA20", "偏离度", "-1.5%缓冲止损", "-2.5%放量破位", "+12%过热警戒", "+15%亢奋止盈", "当前区间"]
    tc_rows = []
    for code, x in tech_card.items():
        ccy = x.get("ccy", "")
        if x.get("status") != "OK":
            tc_rows.append([f"{x.get('name')}({code})", x.get("tier"), None, None, None, None, None, None, None, "UNVERIFIABLE"])
        else:
            tc_rows.append([
                f"{x['name']}({code})",
                x["tier"],
                f"{ccy}{x['close']:.2f}",
                f"{ccy}{x['ma20']:.2f}",
                f"{x['ma20_dev_pct']:+.2f}%",
                f"{ccy}{x['break_15_px']:.2f}",
                f"{ccy}{x['break_25_px']:.2f}",
                f"{ccy}{x['overheat_12_px']:.2f}",
                f"{ccy}{x['tp_15_px']:.2f}",
                x["zone"],
            ])
    lines.append(du.render_markdown_table(tc_headers, tc_rows, alignments=["left", "left", "right", "right", "right", "right", "right", "right", "right", "left"]))

    lines.extend([
        "",
        "## 三、Lucky 活跃持仓 1 年期收益率相关性实测体检（`> 0.65` 集中度预警）",
        "",
    ])
    lk_headers = ["黄金标的", "与Lucky活跃持仓 >0.65 数量", "超0.65预警明细", "Top 3 高相关现持仓"]
    lk_rows = []
    for label, info in corr_summary["vs_lucky"].items():
        over_str = "、".join(f"{k}:{v:.3f}" for k, v in info["over_065_list"]) if info["over_065_list"] else "无（通过）"
        top3_str = "、".join(f"{k}:{v:.3f}" for k, v in info["top3"]) if info["top3"] else "—"
        lk_rows.append([label, str(info["over_065_count"]), over_str, top3_str])
    lines.append(du.render_markdown_table(lk_headers, lk_rows, alignments=["left", "center", "left", "left"]))

    lines.extend([
        "",
        "## 四、双汇率 A/H 溢价与港股通 20% 股息税快照",
        "",
    ])
    ah_headers = ["标的", "A收盘", "H收盘", "即期A/H溢价", "A股免税股息率", "港股通税后(-20%)净股息率", "H净减A利差"]
    div_map = {r["name"]: r for r in (g16.get("southbound_dividend_20pct_tax") or [])}
    ah_rows = []
    for r in (g16.get("ah_premium_dual_fx") or []):
        dv = div_map.get(r["name"], {})
        ah_rows.append([
            r["name"],
            du.format_cell(r["a_close"], ".2f") if r["a_code"] else "—",
            du.format_cell(r["h_close"], ".2f") if r["h_code"] else "—",
            du.format_cell(r["calc_premium_spot_fx_pct"], "+.2f", "%") if (r["a_code"] and r["h_code"]) else "—",
            du.format_cell(dv.get("a_div_taxfree_pct"), ".2f", "%") if r["a_code"] else "—",
            du.format_cell(dv.get("h_div_southbound_net_pct"), ".2f", "%") if r["h_code"] else "—",
            du.format_cell(dv.get("h_net_minus_a_pct"), "+.2f", "pct") if (r["a_code"] and r["h_code"]) else "—",
        ])
    lines.append(du.render_markdown_table(ah_headers, ah_rows, alignments=["left", "right", "right", "right", "right", "right", "right"]))

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="2027 黄金股一键日常实战刷新脚本 (v2.4)")
    parser.add_argument("--live", action="store_true", help="在线实时拉取 Yahoo Finance 四锚、GVZ 与 H 股 MA20")
    parser.add_argument("--offline", action="store_true", help="仅读取本地缓存与最新核验底稿，不发起网络调用")
    args = parser.parse_args()

    run_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    mode = "LIVE" if args.live else "OFFLINE"
    print(f"[{run_ts}] Running refresh_gold_v21.py (mode={mode})...")

    tech_card, corr_summary = compute_tech_card_and_corr()
    constants, four_anchors, g16, hk_cached = load_cached_v2_anchors_and_ah()
    gvz = None

    if args.live:
        live = fetch_live_yf_updates()
        if live.get("anchors"):
            four_anchors = live["anchors"]
        if live.get("gvz"):
            gvz = live["gvz"]
        for hc, hrec in (live.get("hk_tech") or {}).items():
            tech_card[hc] = hrec
    else:
        for hc, _, nm, tier in CORE_H_EXEC_TARGETS:
            c = hk_cached.get(hc)
            if c and c.get("close_hkd"):
                tech_card[hc] = {
                    "name": nm,
                    "tier": tier,
                    "ccy": "HK$",
                    "date": c.get("date"),
                    "close": c["close_hkd"],
                    "ma20": c["ma20_hkd"],
                    "ma20_dev_pct": c["ma20_dev_pct"],
                    "break_15_px": c["break_15_hkd"],
                    "break_25_px": c["break_25_hkd"],
                    "overheat_12_px": c["overheat_12_hkd"],
                    "tp_15_px": c["tp_15_hkd"],
                    "zone": classify_ma20_zone(c["ma20_dev_pct"]),
                    "status": "OK",
                }

    snapshot = {
        "run_timestamp": run_ts,
        "mode": mode,
        "constants": constants,
        "left_four_anchors": four_anchors,
        "gvz": gvz,
        "tech_card": tech_card,
        "lucky_correlation": corr_summary,
        "ah_and_dividend_snapshot": g16.get("ah_premium_dual_fx", []),
    }
    OUT_JSON.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    md = render_refresh_card(run_ts, mode, constants, four_anchors, gvz, tech_card, corr_summary, g16)
    OUT_MD.write_text(md, encoding="utf-8")

    print(f"[DONE] Saved snapshot -> {OUT_JSON}")
    print(f"[DONE] Saved card     -> {OUT_MD}")
    print(f"[LEFT 4 ANCHORS] {four_anchors.get('verdict')}")
    if gvz:
        print(f"[GVZ] {gvz}")


if __name__ == "__main__":
    main()
