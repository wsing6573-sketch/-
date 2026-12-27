#!/usr/bin/env python3
"""
serve_dashboard.py — 极简纯标准库本地薄服务 (v2.0)

仅提供 4 个受工作区白名单保护的本地能力：
- GET  /               -> 提供最新生成的 index.html
- GET  /api/snapshot   -> 返回 generated/portfolio_snapshot.json
- GET  /api/report?path=<rel_path> -> 在抽屉内安全读取工作区内的 Markdown 报告原文
- POST /api/refresh    -> 触发 refresh_prices.py 重建行情与页面
- GET/POST /api/state  -> 读写本地 user_state.json（用户自标已持仓/关注/批注，不污染研报）
"""

import argparse
import json
import subprocess
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DASHBOARD_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = DASHBOARD_DIR.parent.parent
INDEX_PATH = DASHBOARD_DIR / "index.html"
SNAPSHOT_PATH = DASHBOARD_DIR / "generated" / "portfolio_snapshot.json"
USER_STATE_PATH = DASHBOARD_DIR / "user_state.json"
REFRESH_SCRIPT = DASHBOARD_DIR / "refresh_prices.py"


def load_user_state() -> dict:
    if USER_STATE_PATH.exists():
        try:
            return json.loads(USER_STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"positions": {}, "notes": {}}


def is_safe_workspace_path(rel_path: str) -> Path:
    target = (WORKSPACE_ROOT / rel_path).resolve()
    ws = WORKSPACE_ROOT.resolve()
    if not str(target).startswith(str(ws) + "/"):
        raise ValueError("Path outside workspace")
    return target


class DashboardHandler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, obj: dict) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            if not INDEX_PATH.exists():
                self._send_json(404, {"error": "index.html not built yet"})
                return
            raw = INDEX_PATH.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)
            return

        if parsed.path == "/api/snapshot":
            if not SNAPSHOT_PATH.exists():
                self._send_json(404, {"error": "snapshot not built"})
                return
            self._send_json(200, json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8")))
            return

        if parsed.path == "/api/state":
            self._send_json(200, load_user_state())
            return

        if parsed.path == "/api/report":
            qs = urllib.parse.parse_qs(parsed.query)
            rel = (qs.get("path") or [""])[0]
            try:
                target = is_safe_workspace_path(rel)
                if not target.exists() or target.suffix.lower() != ".md":
                    self._send_json(404, {"error": "Markdown report not found"})
                    return
                content = target.read_text(encoding="utf-8", errors="ignore")
                self._send_json(200, {"path": rel, "content": content})
            except Exception as e:
                self._send_json(400, {"error": str(e)})
            return

        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length > 0 else b"{}"

        if parsed.path == "/api/refresh":
            proc = subprocess.run(
                [sys.executable, str(REFRESH_SCRIPT)],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                self._send_json(500, {"ok": False, "stderr": proc.stderr, "stdout": proc.stdout})
                return
            snap = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
            self._send_json(200, {"ok": True, "log": proc.stdout.strip(), "snapshot": snap})
            return

        if parsed.path == "/api/state":
            try:
                data = json.loads(body.decode("utf-8"))
                state = load_user_state()
                if "positions" in data and isinstance(data["positions"], dict):
                    state["positions"] = data["positions"]
                if "notes" in data and isinstance(data["notes"], dict):
                    state["notes"] = data["notes"]
                USER_STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
                self._send_json(200, {"ok": True, "state": state})
            except Exception as e:
                self._send_json(400, {"error": str(e)})
            return

        self._send_json(404, {"error": "Not found"})

    def log_message(self, fmt: str, *args) -> None:
        pass  # Keep terminal output clean


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local thin server for Equity Dashboard")
    parser.add_argument("--port", type=int, default=8765, help="Localhost port (default 8765)")
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), DashboardHandler)
    print(f"Dashboard server running at http://127.0.0.1:{args.port}/ (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
