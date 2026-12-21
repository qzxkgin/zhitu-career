"""HTTP 版 MCP 服务（Streamable HTTP），供扣子等不支持 stdio 的平台接入。

为什么需要这个文件
    扣子官方文档明确写明："目前支持 Streamable HTTP 和 SSE 协议，暂不支持 STDIO 协议。"
    因此 stdio 版 mcp_server.py 无法被扣子直接调用，本文件补上 HTTP 传输层。

怎么做到两个传输层行为一致
    本文件不重写任何工具逻辑，而是调用 mcp_server.handle() 并捕获它写给 stdout 的
    JSON-RPC 响应。因此 stdio 与 HTTP 两个入口共用同一套工具、同一份数据，
    同一份简历在两种接入方式下得到完全相同的分数。

安全提醒
    暴露到公网前必须在 .env 中设置 MCP_HTTP_TOKEN，否则任何拿到地址的人都能调用；
    建议配合内网穿透工具并启用 HTTPS。

启动
    python mcp_http_server.py
"""
from __future__ import annotations

import io
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

import mcp_server as core  # noqa: E402
from src import config  # noqa: E402

_LOCK = threading.Lock()


def rpc(msg: dict[str, Any]) -> dict[str, Any] | None:
    """把一条 JSON-RPC 消息交给 stdio 版核心处理，并捕获它的响应。"""
    buffer = io.StringIO()
    with _LOCK:  # 工具内部有会话状态与文件写入，串行化更安全
        original = sys.stdout
        sys.stdout = buffer
        try:
            core.handle(msg)
        finally:
            sys.stdout = original
    for line in buffer.getvalue().splitlines():
        if line.strip():
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "ZhituZhibanMCP/1.0"

    # ---------------------------------------------------------- 基础设施
    def _send(self, code: int, body: bytes, ctype: str,
              extra: dict[str, str] | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _json(self, obj: Any, code: int = 200,
              extra: dict[str, str] | None = None) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8", extra)

    def _authorized(self) -> bool:
        token = config.MCP_HTTP_TOKEN.strip()
        if not token:
            return True
        header = self.headers.get("Authorization") or ""
        if header.startswith("Bearer ") and header[7:].strip() == token:
            return True
        query = self.path.split("?", 1)[1] if "?" in self.path else ""
        for part in query.split("&"):
            if part.startswith("token=") and part[6:] == token:
                return True
        return False

    def log_message(self, fmt, *args):  # noqa: A002 - 降低终端噪音
        return

    # ---------------------------------------------------------- 路由
    def do_OPTIONS(self) -> None:  # noqa: N802
        self._send(204, b"", "text/plain; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/health":
            # 公开的最小健康检查：便于内网穿透工具确认服务存活，
            # 但不暴露工具数量、知识库规模等内部统计。
            self._json({
                "ok": True,
                "service": "职途智伴 MCP",
                "auth_required": bool(config.MCP_HTTP_TOKEN.strip()),
            })
            return
        if path == "/info":
            if not self._authorized():
                self._json({"error": "unauthorized"}, 401)
                return
            self._json({
                "ok": True,
                "service": "职途智伴 MCP（HTTP 传输）",
                "tools": len(core.TOOLS),
                "tool_names": [t["name"] for t in core.TOOLS],
                "mode": config.mode_label(),
                "knowledge": core.knowledge.stats(),
            })
            return
        if path in ("/mcp", "/"):
            self._json({
                "error": "本端点使用 Streamable HTTP，请用 POST 发送 JSON-RPC 请求",
            }, 405)
            return
        self._json({"error": "not found"}, 404)

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path not in ("/mcp", "/"):
            self._json({"error": "not found"}, 404)
            return
        if not self._authorized():
            self._json({
                "error": "unauthorized：请在 Authorization 头或 token 参数中提供正确凭证",
            }, 401)
            return

        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:  # noqa: BLE001
            self._json({"jsonrpc": "2.0", "id": None,
                        "error": {"code": -32700, "message": "JSON 解析失败"}}, 400)
            return

        batch = isinstance(payload, list)
        items = payload if batch else [payload]
        responses: list[dict[str, Any]] = []
        for msg in items:
            if not isinstance(msg, dict):
                continue
            resp = rpc(msg)
            if resp is not None:
                responses.append(resp)

        if not responses:
            # 全是通知类消息（例如 notifications/initialized），按规范返回 202
            self._send(202, b"", "application/json; charset=utf-8")
            return
        self._json(responses if batch else responses[0])


class Server(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True


def main() -> int:
    host, port = config.MCP_HTTP_HOST, config.MCP_HTTP_PORT
    try:
        server = Server((host, port), Handler)
    except OSError as exc:
        print(f"启动失败：端口 {port} 已被占用（{exc}）。请修改 .env 里的 MCP_HTTP_PORT。")
        return 1

    print("=" * 66, flush=True)
    print("职途智伴 · MCP 服务（HTTP / Streamable HTTP 传输）", flush=True)
    print(f"调用端点：http://{host}:{port}/mcp", flush=True)
    print(f"健康检查：http://{host}:{port}/health", flush=True)
    print(f"工具数量：{len(core.TOOLS)}　运行模式：{config.mode_label()}", flush=True)
    if config.MCP_HTTP_TOKEN.strip():
        print("鉴权：已开启（Authorization: Bearer 或 ?token=）", flush=True)
    else:
        print("鉴权：未开启，暴露到公网前请在 .env 设置 MCP_HTTP_TOKEN", flush=True)
    print("=" * 66, flush=True)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
