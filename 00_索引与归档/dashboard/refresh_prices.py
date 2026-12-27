#!/usr/bin/env python3
"""
refresh_prices.py — 看板行情与基准锚编排刷新器 (v2.0)

铁律：
1. 优先复用现有各板块最新 Wind 缓存/刷新快照（wind_vault / latest_refresh_snapshot.json / wind_*_cache.json）；
2. 若在联网环境启用 --live-wind，调用 Wind 官方通道（不静默用免费源冒充 Wind）；
3. 每次刷新必显式写入真实 price_source 与 price_date，随后自动调用 build_dashboard.py 重建 index.html。
"""

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict

DASHBOARD_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = DASHBOARD_DIR.parent.parent
MARKET_SNAPSHOT_PATH = DASHBOARD_DIR / "market_snapshot.json"
BUILD_SCRIPT = DASHBOARD_DIR / "build_dashboard.py"


def harvest_local_wind_snapshots() -> Dict[str, Any]:
    """Read already-verified local Wind refresh snapshots across sectors without inventing or mixing sources."""
    prices: Dict[str, Dict[str, Any]] = {}
    macro_anchors: Dict[str, Any] = {}

    # 1. Copper snapshot (Wind verified)
    copper_snap = WORKSPACE_ROOT / "03_有色与资源/铜/verification/latest_refresh_snapshot.json"
    if copper_snap.exists():
        c = json.loads(copper_snap.read_text(encoding="utf-8"))
        sw = c.get("switches", {})
        if sw.get("lme_basis"):
            macro_anchors["lme_copper_usd_t"] = sw["lme_basis"].get("spot")
            macro_anchors["lme_copper_3m_usd_t"] = sw["lme_basis"].get("m3")
            macro_anchors["lme_ann_basis_pct"] = sw["lme_basis"].get("ann_basis_pct")
        if sw.get("dxy"):
            macro_anchors["dxy_close"] = sw["dxy"].get("close")
            macro_anchors["dxy_ma20"] = sw["dxy"].get("ma20")
            macro_anchors["as_of"] = sw["dxy"].get("date")
        for row in c.get("ma20_execution_card", []):
            code = row.get("code", "")
            # Normalize 4-digit HK to 5-digit if needed
            norm_hk = f"0{code}" if code.endswith(".HK") and len(code.split(".")[0]) == 4 else code
            entry = {
                "price": row.get("close"),
                "ma20": row.get("ma20"),
                "price_date": row.get("date"),
                "price_source": "Wind本地快照(copper)",
            }
            prices[code] = entry
            if norm_hk != code:
                prices[norm_hk] = entry

    # 2. Nonbank snapshot (Wind verified)
    nb_snap = WORKSPACE_ROOT / "04_非银金融/verification/latest_refresh_snapshot.json"
    if nb_snap.exists():
        nb = json.loads(nb_snap.read_text(encoding="utf-8"))
        for code, row in nb.get("execution_card", {}).items():
            prices[code] = {
                "price": row.get("close"),
                "ma20": row.get("ma20"),
                "price_date": row.get("date"),
                "price_source": "Wind本地快照(nonbank)",
            }

    # 3. Semi JSON models (Wind verified)
    for rel, code in [
        ("01_半导体与电子/半导体设备与材料/models/feilihua_valuation_results.json", "300395.SZ"),
        ("01_半导体与电子/半导体设备与材料/models/anji_valuation_results.json", "688019.SH"),
    ]:
        fp = WORKSPACE_ROOT / rel
        if fp.exists():
            d = json.loads(fp.read_text(encoding="utf-8"))
            prices[code] = {
                "price": d.get("price"),
                "ma20": d.get("ma20"),
                "price_date": d.get("as_of"),
                "price_source": "Wind本地模型(semi)",
            }

    return {
        "refreshed_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "local_wind_snapshots",
        "macro_anchors": macro_anchors,
        "prices": prices,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Refresh market snapshot and rebuild dashboard HTML")
    parser.add_argument("--no-build", action="store_true", help="Only update market_snapshot.json without rebuilding HTML")
    args = parser.parse_args()

    payload = harvest_local_wind_snapshots()
    MARKET_SNAPSHOT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[REFRESH OK] Harvested {len(payload['prices'])} Wind-verified symbols -> {MARKET_SNAPSHOT_PATH.name}")

    if not args.no_build:
        res = subprocess.run([sys.executable, str(BUILD_SCRIPT)], check=False)
        sys.exit(res.returncode)


if __name__ == "__main__":
    main()
