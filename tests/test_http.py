"""HTTP 版 MCP 服务自测：验证协议、鉴权、工具调用与通知处理。

用法：
    python tests/test_http.py

做法：以临时环境变量注入 token 启动 mcp_http_server.py 子进程，
逐项发真实 HTTP 请求，最后关闭进程。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

PORT = 8770
TOKEN = "selftest-token-123"
BASE = f"http://127.0.0.1:{PORT}"

PASSED = 0
FAILED = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASSED, FAILED
    if condition:
        PASSED += 1
        print(f"  [通过] {name}")
    else:
        FAILED += 1
        print(f"  [失败] {name} {detail}")


def request(path: str, payload=None, token: str | None = TOKEN):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(BASE + path, data=data,
                                 method="POST" if data else "GET", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=40) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, (json.loads(body) if body.strip() else None)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        try:
            parsed = json.loads(body) if body.strip() else None
        except json.JSONDecodeError:
            parsed = body
        return exc.code, parsed


def post_raw(raw: bytes) -> int:
    """发送非 JSON 内容，用于验证解析失败的返回码。"""
    req = urllib.request.Request(
        BASE + "/mcp", data=raw, method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {TOKEN}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except Exception:  # noqa: BLE001
        return 0


def main() -> int:
    print("=" * 66)
    print("职途智伴 · MCP HTTP 传输层自测")
    print("=" * 66)

    env = dict(os.environ)
    env["MCP_HTTP_TOKEN"] = TOKEN
    env["MCP_HTTP_PORT"] = str(PORT)
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "mcp_http_server.py")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
    )

    try:
        print("\n[1] 等待服务就绪")
        ready = False
        health = {}
        for _ in range(40):
            time.sleep(0.4)
            try:
                code, health = request("/health", token=None)
                if code == 200:
                    ready = True
                    break
            except Exception:  # noqa: BLE001
                continue
        check("服务已启动", ready, "16 秒内未就绪")
        if not ready:
            return 1
        code, info = request("/info")
        print(f"      工具数 {info.get('tools')}　鉴权开关 {health.get('auth_required')}"
              f"　知识库 {info.get('knowledge', {}).get('chunks')} 片段")

        print("\n[2] 健康检查与鉴权")
        code, body = request("/health", token=None)
        check("/health 公开可访问（便于穿透工具探活）", code == 200, f"实际 {code}")
        check("/health 不泄露内部统计", "tools" not in (body or {}), str(body)[:80])
        code, _ = request("/info", token=None)
        check("/info 无凭证被拒绝（401）", code == 401, f"实际 {code}")
        code, _ = request("/info", token="wrong-token")
        check("/info 错误凭证被拒绝（401）", code == 401, f"实际 {code}")
        code, info = request("/info")
        check("/info 正确凭证放行且工具数为 9",
              code == 200 and (info or {}).get("tools") == 9, f"实际 {code}")
        code, _ = request("/mcp", {"jsonrpc": "2.0", "id": 99, "method": "tools/list"},
                          token=None)
        check("/mcp 无凭证被拒绝（401）", code == 401, f"实际 {code}")

        print("\n[3] MCP 协议握手与工具清单")
        code, resp = request("/mcp", {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                       "clientInfo": {"name": "http-selftest", "version": "1.0"}},
        })
        check("initialize 返回 200", code == 200, f"实际 {code}")
        check("返回 serverInfo", "serverInfo" in (resp or {}).get("result", {}))
        check("声明 tools 能力",
              "tools" in (resp or {}).get("result", {}).get("capabilities", {}))

        code, resp = request("/mcp", {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tools = (resp or {}).get("result", {}).get("tools", [])
        check("工具数量为 9", len(tools) == 9, f"实际 {len(tools)}")
        names = {t["name"] for t in tools}
        check("包含知识库工具", "search_knowledge" in names)
        check("包含工作流工具", "full_workflow" in names)

        print("\n[4] 工具调用（走 HTTP，与 stdio 同源）")
        resume = (ROOT / "samples" / "sample_resume.md").read_text(encoding="utf-8")
        code, resp = request("/mcp", {
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "diagnose_resume",
                       "arguments": {"resume_text": resume,
                                     "job": "Python 后端开发实习生",
                                     "user": "http-selftest"}},
        })
        text = (resp or {}).get("result", {}).get("content", [{}])[0].get("text", "")
        check("调用返回 200", code == 200, f"实际 {code}")
        check("返回总分 51.3", "51.3" in text, text[:60])
        check("说明已本地脱敏", "本地已脱敏" in text)

        code, resp = request("/mcp", {
            "jsonrpc": "2.0", "id": 4, "method": "tools/call",
            "params": {"name": "search_knowledge",
                       "arguments": {"query": "弱动词 怎么改", "top_k": 2}},
        })
        kb = (resp or {}).get("result", {}).get("content", [{}])[0].get("text", "")
        check("知识库工具可用", "弱动词" in kb, kb[:60])

        print("\n[5] 通知类消息与错误处理")
        code, body = request("/mcp", {"jsonrpc": "2.0", "method": "notifications/initialized"})
        check("通知返回 202 且无响应体", code == 202 and body is None, f"实际 {code}")

        code, _ = request("/mcp", {"no": "method"})
        check("无 method 无 id 按通知处理（202）", code == 202, f"实际 {code}")

        bad = post_raw(b"this-is-not-json")
        check("非法 JSON 返回 400", bad == 400, f"实际 {bad}")

        code, resp = request("/mcp", {"jsonrpc": "2.0", "id": 5, "method": "unknown/method"})
        check("未知方法返回 -32601",
              (resp or {}).get("error", {}).get("code") == -32601)

        code, resp = request("/mcp", {"jsonrpc": "2.0", "id": 6, "method": "tools/call",
                                      "params": {"name": "not_exist", "arguments": {}}})
        check("未知工具标记为错误",
              (resp or {}).get("result", {}).get("isError") is True)

        print("\n[6] 批量请求")
        code, resp = request("/mcp", [
            {"jsonrpc": "2.0", "id": 7, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 8, "method": "ping"},
        ])
        check("批量返回数组响应", isinstance(resp, list) and len(resp) == 2,
              str(type(resp)))

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()

    print("\n" + "=" * 66)
    print(f"通过 {PASSED} 项，失败 {FAILED} 项")
    print("=" * 66)
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
