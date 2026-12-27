#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2027 A+H 黄金股深度研究 — 通用数据获取、缓存读取、A/H 换算与防编造出表工具模块。

本模块仅迁移自 `/Users/xing/Projects/04_非银金融/verification/` 经审计确认的通用底层组件：
  1. `safe_call` / `WindCreditsExhausted` / `query_wind_nl` / `_collect_tables` 解表链路；
  2. `MarketDataVault` 本地缓存读取（`daily_prices`、`fundamentals_220`、`kline_cache`）；
  3. A/H 溢价双汇率计算与港股通（Southbound Connect）20% 股息税后股息率对比逻辑；
  4. 缺失字段显式标记 `UNVERIFIABLE` 的 Markdown 出表骨架。

铁律约束：
  - 严禁静默用免费公开源冒充 Wind 官方数据；
  - 缺失字段或权限受限字段一律显式输出 `UNVERIFIABLE`，严禁编造或补零。
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd

# =============================================================================
# 路径与常量定义
# =============================================================================
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
DEFAULT_VAULT_DIR = Path("/Users/xing/Projects/MarketDataVault")
DEFAULT_LUCKY_DIR = Path("/Users/xing/Projects/Lucky")

UNVERIFIABLE_TOKEN = "UNVERIFIABLE"
DEFAULT_SOUTHBOUND_DIVIDEND_TAX_RATE = 0.20  # 港股通个人投资者 20% 股息红利税

# =============================================================================
# 1. 安全调用与 Wind MCP 解表模块
# =============================================================================
if str(DEFAULT_LUCKY_DIR) not in sys.path:
    sys.path.insert(0, str(DEFAULT_LUCKY_DIR))

try:
    from wind_client import WindCreditsExhausted, call_wind  # type: ignore  # noqa: E402
except ImportError:
    class WindCreditsExhausted(RuntimeError):  # type: ignore
        """当 Wind MCP 额度耗尽或客户端未就绪时抛出的哨兵异常。"""

    call_wind = None  # type: ignore


def safe_call(name: str, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Tuple[Any, Optional[str]]:
    """安全执行外部数据调用，捕获异常并返回 `(result, error_str)`。"""
    try:
        return fn(*args, **kwargs), None
    except WindCreditsExhausted as exc:
        return None, f"{name} failed: WIND_CREDITS_EXHAUSTED: {exc}"
    except Exception as exc:
        return None, f"{name} failed: {type(exc).__name__}: {exc}"


def _collect_tables(node: Any, out: List[Dict[str, Any]]) -> None:
    """递归提取 Wind MCP 返回 JSON 中所有包含 `columns` 与 `rows` 的结构化数据表。"""
    if isinstance(node, dict):
        if "columns" in node and "rows" in node:
            cols_raw = node.get("columns") or []
            cols: List[str] = []
            units: List[Optional[str]] = []
            for col in cols_raw:
                if isinstance(col, dict):
                    cols.append(str(col.get("name")))
                    units.append(col.get("unit"))
                else:
                    cols.append(str(col))
                    units.append(None)
            rows = node.get("rows") or []
            if cols and rows:
                out.append({"columns": cols, "units": units, "rows": rows})
        for val in node.values():
            _collect_tables(val, out)
    elif isinstance(node, list):
        for item in node:
            _collect_tables(item, out)


def query_wind_nl(
    tag: str,
    question: str,
    timeout: int = 45,
    verbose: bool = True,
) -> Dict[str, Any]:
    """
    通过 Lucky/wind_client.py 调用 Wind MCP 自然语言通用查询并完成解表与权限检测。
    若额度耗尽或客户端不可用，返回 `ok=False` 与明确错误码，绝不静默降级。
    """
    if verbose:
        print(f"  [Wind MCP] {tag}: {question[:80]}...")
    if call_wind is None:
        return {
            "tag": tag,
            "ok": False,
            "restricted": False,
            "error": "WIND_CLIENT_UNAVAILABLE",
            "tables": [],
        }
    try:
        resp = call_wind("general", "general_query_data", {"question": question}, timeout=timeout)
        tables: List[Dict[str, Any]] = []
        _collect_tables(resp, tables)
        raw_str = json.dumps(resp, ensure_ascii=False)
        restricted = ("无权限" in raw_str) or ("受限指标" in raw_str) or ("权限不足" in raw_str)
        return {
            "tag": tag,
            "ok": True,
            "restricted": restricted,
            "tables": tables,
            "summary_preview": raw_str[:600],
        }
    except WindCreditsExhausted as exc:
        return {
            "tag": tag,
            "ok": False,
            "restricted": False,
            "error": f"WIND_CREDITS_EXHAUSTED: {exc}",
            "tables": [],
        }
    except Exception as exc:
        return {
            "tag": tag,
            "ok": False,
            "restricted": False,
            "error": f"{type(exc).__name__}: {exc}",
            "tables": [],
        }


def _to_float(value: Any) -> Optional[float]:
    """将常见字符串/数值安全转换为 float；空值、NaN 或占位符返回 None。"""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return None if (isinstance(value, float) and math.isnan(value)) else float(value)
    text = str(value).strip().replace(",", "")
    if not text or text.lower() in {"null", "none", "nan", "--", "n/a", "unverifiable"}:
        return None
    try:
        parsed = float(text)
        return None if math.isnan(parsed) else parsed
    except (TypeError, ValueError):
        return None


def _row_dicts(table: Dict[str, Any]) -> List[Dict[str, Any]]:
    """将 `_collect_tables` 解出的单张表转为行字典列表，并保留 `__unit__<col>` 单位元信息。"""
    cols = table.get("columns") or []
    units = table.get("units") or [None] * len(cols)
    out: List[Dict[str, Any]] = []
    for row in table.get("rows") or []:
        item: Dict[str, Any] = {}
        for idx, col in enumerate(cols):
            col_name = str(col)
            item[col_name] = row[idx] if idx < len(row) else None
            item[f"__unit__{col_name}"] = units[idx] if idx < len(units) else None
        out.append(item)
    return out


def _find_col(
    row: Dict[str, Any],
    includes: Sequence[str],
    excludes: Optional[Sequence[str]] = None,
) -> Optional[str]:
    """在行字典中按包含/排除关键词匹配列名，自动跳过 `__unit__` 元字段。"""
    excl = list(excludes or [])
    for key in row:
        if key.startswith("__unit__"):
            continue
        if all(tok in key for tok in includes) and not any(ex in key for ex in excl):
            return key
    return None


def _iter_query_rows(query: Dict[str, Any]) -> List[Dict[str, Any]]:
    """遍历 `query_wind_nl` 返回结果中所有表的行字典。"""
    rows: List[Dict[str, Any]] = []
    for table in query.get("tables") or []:
        rows.extend(_row_dicts(table))
    return rows


# =============================================================================
# 2. MarketDataVault 本地缓存读取模块
# =============================================================================
def load_daily_prices(vault_dir: Path = DEFAULT_VAULT_DIR) -> Dict[str, Any]:
    """读取 `MarketDataVault/wind_vault/daily_prices.json`；缺失时返回空字典。"""
    path = vault_dir / "wind_vault" / "daily_prices.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_fundamentals_220(vault_dir: Path = DEFAULT_VAULT_DIR) -> Dict[str, Any]:
    """读取 `MarketDataVault/wind_vault/fundamentals_220.json`；缺失时返回空字典。"""
    path = vault_dir / "wind_vault" / "fundamentals_220.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_kline_cache(
    code: str,
    vault_dir: Path = DEFAULT_VAULT_DIR,
) -> Optional[pd.DataFrame]:
    """
    读取 `MarketDataVault/kline_cache/{code}.csv` 日线缓存，并按 `date` 升序排列。
    若文件不存在返回 None（由调用方显式标为 `UNVERIFIABLE`）。
    """
    path = vault_dir / "kline_cache" / f"{code}.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path)
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").reset_index(drop=True)
    return df


def load_vault_caches(
    codes: Optional[Sequence[str]] = None,
    vault_dir: Path = DEFAULT_VAULT_DIR,
) -> Dict[str, Any]:
    """
    一次性加载 `daily_prices`、`fundamentals_220` 与指定标的列表的 `kline_cache`。
    返回结构：
      {
        "daily_prices": {...},
        "fundamentals_220": {...},
        "kline_cache": {code: DataFrame | None}
      }
    """
    kline_map: Dict[str, Optional[pd.DataFrame]] = {}
    if codes:
        for code in codes:
            kline_map[code] = load_kline_cache(code, vault_dir=vault_dir)
    return {
        "daily_prices": load_daily_prices(vault_dir=vault_dir),
        "fundamentals_220": load_fundamentals_220(vault_dir=vault_dir),
        "kline_cache": kline_map,
    }


# =============================================================================
# 3. A/H 溢价双汇率计算与港股通 20% 股息税模块
# =============================================================================
def compute_ah_premium_dual_fx(
    pairs: Sequence[Dict[str, Any]],
    reference_fx_hkdcny: Optional[float],
    spot_fx_hkdcny: Optional[float],
) -> List[Dict[str, Any]]:
    """
    计算 A/H 股双汇率溢价率（参考口径汇率 vs 最新即期汇率）。

    参数 `pairs` 每项需包含：
      - `name`: 标的名称
      - `a_code`: A股代码（纯H股可传 None）
      - `h_code`: H股代码（纯A股可传 None）
      - `a_close`: A股收盘价（人民币）
      - `h_close`: H股收盘价（港元）
      - 可选 `claimed_premium_pct`: 报告或外部口径声称的溢价率（%）

    公式：
      A/H 溢价率（%） = (A股收盘价 / (H股收盘价 * HKDCNY 汇率) - 1) * 100
    缺失价格或汇率时显式返回 `status="UNVERIFIABLE"`。
    """
    ref_fx = _to_float(reference_fx_hkdcny)
    spot_fx = _to_float(spot_fx_hkdcny)
    results: List[Dict[str, Any]] = []

    for item in pairs:
        name = item.get("name", "")
        a_code = item.get("a_code")
        h_code = item.get("h_code")
        a_close = _to_float(item.get("a_close"))
        h_close = _to_float(item.get("h_close"))
        claimed = _to_float(item.get("claimed_premium_pct"))

        prem_ref_fx: Optional[float] = None
        prem_spot_fx: Optional[float] = None
        if a_close is not None and h_close is not None and h_close > 0:
            if ref_fx is not None and ref_fx > 0:
                prem_ref_fx = round((a_close / (h_close * ref_fx) - 1.0) * 100.0, 2)
            if spot_fx is not None and spot_fx > 0:
                prem_spot_fx = round((a_close / (h_close * spot_fx) - 1.0) * 100.0, 2)

        fx_diff = (
            round(prem_spot_fx - prem_ref_fx, 2)
            if (prem_spot_fx is not None and prem_ref_fx is not None)
            else None
        )
        diff_vs_claimed = (
            round(prem_spot_fx - claimed, 2)
            if (prem_spot_fx is not None and claimed is not None)
            else None
        )

        is_dual_listed = bool(a_code and h_code)
        if not is_dual_listed:
            status = "N/A (SINGLE_LISTED)"
        elif prem_spot_fx is None and prem_ref_fx is None:
            status = UNVERIFIABLE_TOKEN
        else:
            status = "OK"

        results.append(
            {
                "name": name,
                "a_code": a_code,
                "h_code": h_code,
                "a_close": a_close,
                "h_close": h_close,
                "reference_fx_hkdcny": ref_fx,
                "spot_fx_hkdcny": spot_fx,
                "claimed_premium_pct": claimed,
                "calc_premium_ref_fx_pct": prem_ref_fx,
                "calc_premium_spot_fx_pct": prem_spot_fx,
                "fx_diff_pct": fx_diff,
                "diff_vs_claimed_pct": diff_vs_claimed,
                "status": status,
            }
        )

    return results


def compute_southbound_dividend_comparison(
    items: Sequence[Dict[str, Any]],
    tax_rate: float = DEFAULT_SOUTHBOUND_DIVIDEND_TAX_RATE,
) -> List[Dict[str, Any]]:
    """
    计算 A 股免税股息率（持股满 1 年免征）与港股通（Southbound Connect）扣除 20% 股息红利税后的净股息率对比。

    参数 `items` 每项可包含：
      - `name`: 标的名称
      - `a_code`: A股代码（可选）
      - `h_code`: H股代码（可选）
      - `a_div_taxfree_pct`: A股股息率（%，假设持股满1年免税）
      - `h_div_gross_pct`: H股税前股息率（%）
      - `ah_premium_pct`: A/H 溢价率（%，可选）
    """
    retention_factor = 1.0 - tax_rate
    rows: List[Dict[str, Any]] = []

    for item in items:
        a_div = _to_float(item.get("a_div_taxfree_pct"))
        h_div_gross = _to_float(item.get("h_div_gross_pct"))
        ah_prem = _to_float(item.get("ah_premium_pct"))

        h_div_net = round(h_div_gross * retention_factor, 2) if h_div_gross is not None else None
        net_spread = (
            round(h_div_net - a_div, 2)
            if (h_div_net is not None and a_div is not None)
            else None
        )

        rows.append(
            {
                "name": item.get("name", ""),
                "a_code": item.get("a_code"),
                "h_code": item.get("h_code"),
                "a_div_taxfree_pct": a_div,
                "h_div_gross_pct": h_div_gross,
                "southbound_tax_rate_pct": round(tax_rate * 100.0, 2),
                "h_div_southbound_net_pct": h_div_net,
                "h_net_minus_a_pct": net_spread,
                "ah_premium_pct": ah_prem,
                "status": "OK" if (a_div is not None or h_div_net is not None) else UNVERIFIABLE_TOKEN,
            }
        )

    return rows


# =============================================================================
# 4. 缺失字段显式标记 `UNVERIFIABLE` 的 Markdown 出表骨架
# =============================================================================
def is_missing_value(value: Any) -> bool:
    """判断单元格数值是否缺失（None、空串、NaN 或显式 UNVERIFIABLE）。"""
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped or stripped.lower() in {"null", "none", "nan"}:
            return True
    return False


def format_cell(
    value: Any,
    fmt: Optional[str] = None,
    suffix: str = "",
    missing_reason: Optional[str] = None,
) -> str:
    """
    将单个指标值格式化为 Markdown 单元格文本；
    缺失值强制渲染为 `` `UNVERIFIABLE` ``（可附注补查原因），杜绝静默补零或留白。
    """
    if is_missing_value(value):
        if missing_reason:
            return f"`{UNVERIFIABLE_TOKEN}`（{missing_reason}）"
        return f"`{UNVERIFIABLE_TOKEN}`"

    if isinstance(value, str) and value.strip().upper().startswith(UNVERIFIABLE_TOKEN):
        stripped = value.strip()
        return stripped if stripped.startswith("`") else f"`{stripped}`"

    if fmt and isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{format(value, fmt)}{suffix}"

    return f"{value}{suffix}"


def render_markdown_table(
    headers: Sequence[str],
    rows: Iterable[Sequence[Any]],
    alignments: Optional[Sequence[str]] = None,
    missing_reason: Optional[str] = None,
) -> str:
    """
    生成标准 GitHub Flavored Markdown 表格，所有缺失单元格自动标记为 `` `UNVERIFIABLE` ``。

    参数：
      - `headers`: 表头列名序列
      - `rows`: 行数据序列（每行长度应与 `headers` 对齐，不足位自动补 `UNVERIFIABLE`）
      - `alignments`: 可选列对齐方式列表，元素为 `"left"` / `"center"` / `"right"`
      - `missing_reason`: 可选全局缺失说明（如 `"待核查 Wind 终端或年报附注"`）
    """
    header_list = [str(h) for h in headers]
    num_cols = len(header_list)
    if num_cols == 0:
        return ""

    align_tokens: List[str] = []
    for idx in range(num_cols):
        align = alignments[idx] if (alignments and idx < len(alignments)) else "left"
        if align == "right":
            align_tokens.append("---:")
        elif align == "center":
            align_tokens.append(":---:")
        else:
            align_tokens.append("---")

    lines = [
        "| " + " | ".join(header_list) + " |",
        "| " + " | ".join(align_tokens) + " |",
    ]

    for row in rows:
        row_list = list(row)
        if len(row_list) < num_cols:
            row_list.extend([None] * (num_cols - len(row_list)))
        cells = [
            format_cell(row_list[i], missing_reason=missing_reason).replace("|", "\\|")
            for i in range(num_cols)
        ]
        lines.append("| " + " | ".join(cells) + " |")

    return "\n".join(lines)


__all__ = [
    "DEFAULT_LUCKY_DIR",
    "DEFAULT_SOUTHBOUND_DIVIDEND_TAX_RATE",
    "DEFAULT_VAULT_DIR",
    "UNVERIFIABLE_TOKEN",
    "WindCreditsExhausted",
    "_collect_tables",
    "_find_col",
    "_iter_query_rows",
    "_row_dicts",
    "_to_float",
    "compute_ah_premium_dual_fx",
    "compute_southbound_dividend_comparison",
    "format_cell",
    "is_missing_value",
    "load_daily_prices",
    "load_fundamentals_220",
    "load_kline_cache",
    "load_vault_caches",
    "query_wind_nl",
    "render_markdown_table",
    "safe_call",
]
