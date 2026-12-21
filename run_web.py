"""本地 Web 服务：只用 Python 标准库，双击即用，适合现场演示与录屏。

启动：python run_web.py
然后浏览器打开 http://127.0.0.1:8765
"""
from __future__ import annotations

import json
import sys
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

from src import config, diagnose, interview, memory, report, resume_parser  # noqa: E402
from src.usage_log import summary  # noqa: E402

INDEX = config.WEB_DIR / "index.html"


class Handler(BaseHTTPRequestHandler):
    server_version = "ZhiTuZhiBan/0.1"

    # ---------- 工具方法 ----------
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError:
            return {}

    def log_message(self, fmt, *args):  # 降低终端噪音
        return

    # ---------- 访问分级 ----------
    # 涉及隐私数据与危险操作的接口，只允许运行服务的本机访问；
    # 简历诊断与模拟面试对局域网开放，方便同学直接使用。
    LOCAL_ONLY = ("/api/stats", "/api/memory", "/api/memory/forget")

    def _is_local(self) -> bool:
        """请求是否来自本机（回环地址）。"""
        addr = self.client_address[0] if self.client_address else ""
        return addr in ("127.0.0.1", "::1", "localhost")

    def _blocked(self) -> bool:
        """非本机访问受限接口时返回 True，并已写出 403 响应。"""
        path = self.path.split("?", 1)[0]
        if path in self.LOCAL_ONLY and not self._is_local():
            self._json({
                "error": "该接口仅限本机访问",
                "hint": "数据看板与记忆分片只对运行服务的这台电脑开放；"
                        "简历诊断与模拟面试在局域网内可正常使用。",
            }, 403)
            return True
        return False

    # ---------- 路由 ----------
    def do_GET(self) -> None:  # noqa: N802
        if self._blocked():
            return
        if self.path in ("/", "/index.html"):
            if not INDEX.exists():
                self._send(500, b"index.html missing", "text/plain; charset=utf-8")
                return
            self._send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/health":
            self._json({"ok": True, "mode": config.mode_label(),
                        "llm": config.llm_ready(), "local": self._is_local()})
        elif self.path == "/samples/sample_resume.md":
            p = config.SAMPLES_DIR / "sample_resume.md"
            if p.exists():
                self._send(200, p.read_bytes(), "text/markdown; charset=utf-8")
            else:
                self._json({"error": "sample not found"}, 404)
        elif self.path == "/api/stats":
            self._json(summary())
        elif self.path == "/api/memory":
            self._json({
                "roles": memory.dump_all(),
                "detail": {r: memory.recall(r) for r in memory.roles()},
            })
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self) -> None:  # noqa: N802
        if self._blocked():
            return
        try:
            if self.path == "/api/upload":
                data = self._read_json()
                text = resume_parser.read_resume_base64(
                    data.get("content_base64", ""), data.get("filename", "resume.pdf")
                )
                self._json({"text": text, "privacy": resume_parser.pii_report(text)})

            elif self.path == "/api/diagnose":
                data = self._read_json()
                raw = data.get("resume_text", "")
                if len(raw.strip()) < 30:
                    self._json({"error": "简历内容太短，至少 30 个字"}, 400)
                    return
                # 称呼留空时自动编号，保证每条记录都能去重（面试接口不用此逻辑，
                # 因为那里的 user 是会话标识，必须同一场保持一致）
                user = (data.get("user") or "").strip() or f"访客-{uuid.uuid4().hex[:4]}"
                result = diagnose.analyze(raw, job=data.get("job", ""), user=user)
                result["user"] = user
                safe = resume_parser.mask_pii(raw)
                path = report.save(result, safe, None, user=user)
                result["report_path"] = str(path)
                self._json(result)

            elif self.path == "/api/interview/start":
                data = self._read_json()
                step = interview.start(
                    data.get("job", ""),
                    resume_parser.mask_pii(data.get("resume_text", "")),
                    user=(data.get("user") or "anonymous"),
                )
                self._json(step)

            elif self.path == "/api/interview/answer":
                data = self._read_json()
                self._json(interview.answer(data.get("user", "anonymous"),
                                            data.get("answer", "")))

            elif self.path == "/api/interview/review":
                data = self._read_json()
                self._json(interview.review(data.get("user", "anonymous")))

            elif self.path == "/api/memory/forget":
                data = self._read_json()
                removed = memory.forget(data.get("role", "student"), data.get("key") or None)
                self._json({"removed": removed, "roles": memory.dump_all()})

            else:
                self._json({"error": "not found"}, 404)
        except Exception as exc:  # noqa: BLE001 - 演示时不因单次异常整体退出
            self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)


class Server(ThreadingHTTPServer):
    # Windows 下 SO_REUSEADDR 允许两个进程同时绑定同一端口，
    # 会导致新代码启动后请求仍被旧进程处理，这里显式关掉。
    allow_reuse_address = False


def main() -> int:
    try:
        server = Server((config.WEB_HOST, config.WEB_PORT), Handler)
    except OSError as exc:
        print(f"启动失败：端口 {config.WEB_PORT} 已被占用（{exc}）。")
        print("请先关闭占用该端口的进程，或修改 .env 里的 WEB_PORT 后重试。")
        return 1
    url = f"http://{config.WEB_HOST}:{config.WEB_PORT}"
    print("=" * 64)
    print("职途智伴 · 本地演示服务已启动")
    print(f"访问地址：{url}")
    print(f"诊断模式：{config.mode_label()}")
    print("按 Ctrl+C 停止")
    print("=" * 64, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
