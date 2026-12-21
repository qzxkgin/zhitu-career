"""MCP 服务器自测：不依赖 pytest，也不依赖子进程管道。

用法：
    python tests/test_mcp.py

原理：把 mcp_server 的 stdout 重定向到内存，按 MCP 协议逐条喂请求，
再解析它写出的响应，验证七个工具与错误分支。
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

import mcp_server  # noqa: E402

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


def run(messages: list[dict]) -> list[dict]:
    """把消息逐条喂给 handle()，收集它写出的所有响应。"""
    buffer = io.StringIO()
    original = sys.stdout
    sys.stdout = buffer
    try:
        for msg in messages:
            mcp_server.handle(msg)
    finally:
        sys.stdout = original
    return [json.loads(line) for line in buffer.getvalue().splitlines() if line.strip()]


def main() -> int:
    print("=" * 62)
    print("职途智伴 · MCP 服务器自测")
    print("=" * 62)

    # 1. 握手
    print("\n[1] initialize 握手")
    res = run([{
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                   "clientInfo": {"name": "test-client", "version": "1.0"}},
    }])
    check("返回了 result", bool(res and "result" in res[0]), str(res)[:120])
    check("协议版本已回显", res[0]["result"]["protocolVersion"] == "2024-11-05")
    check("声明了 tools 能力", "tools" in res[0]["result"]["capabilities"])

    # 2. 工具清单
    print("\n[2] tools/list 工具清单")
    res = run([{"jsonrpc": "2.0", "id": 2, "method": "tools/list"}])
    tools = res[0]["result"]["tools"]
    names = [t["name"] for t in tools]
    check(f"共 {len(tools)} 个工具", len(tools) == 9, str(names))
    for expected in ("diagnose_resume", "interview_start", "interview_answer",
                     "interview_review", "memory_status", "memory_forget",
                     "usage_stats", "search_knowledge", "full_workflow"):
        check(f"包含 {expected}", expected in names)
    check("每个工具都有 inputSchema",
          all("inputSchema" in t and t["inputSchema"].get("type") == "object" for t in tools))

    # 3. 简历诊断（走本地文件路径，验证"原文不出机器"）
    print("\n[3] tools/call diagnose_resume（本地文件路径）")
    res = run([{
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "diagnose_resume", "arguments": {
            "resume_path": str(ROOT / "samples" / "sample_resume.md"),
            "job": "Python 后端开发实习生", "user": "mcp-test"}},
    }])
    text = res[0]["result"]["content"][0]["text"]
    check("未标记为错误", res[0]["result"]["isError"] is False)
    check("返回了总分", "总分" in text and "/ 100" in text)
    check("包含逐条建议", "逐条改写建议" in text)
    check("说明了脱敏情况", "本地已脱敏" in text)
    check("给出了报告路径", "完整报告" in text)

    # 4. 模拟面试四步
    print("\n[4] 模拟面试：start → answer → review")
    res = run([{
        "jsonrpc": "2.0", "id": 4, "method": "tools/call",
        "params": {"name": "interview_start", "arguments": {
            "job": "Python 后端开发实习生",
            "resume_path": str(ROOT / "samples" / "sample_resume.md"),
            "user": "mcp-test"}},
    }])
    q1 = res[0]["result"]["content"][0]["text"]
    check("面试已开始", "面试已开始" in q1)
    check("给出了第一个问题", "面试官" in q1)

    answers = [
        "我负责订单模块，压测 500 并发无超卖，接口响应从 480ms 降到 130ms。",
        "我选 MySQL，因为事务支持成熟，团队维护成本低。",
    ]
    last = ""
    first_followup = ""
    for i, ans in enumerate(answers, 1):
        res = run([{
            "jsonrpc": "2.0", "id": 5, "method": "tools/call",
            "params": {"name": "interview_answer",
                       "arguments": {"answer": ans, "user": "mcp-test"}},
        }])
        last = res[0]["result"]["content"][0]["text"]
        if i == 1:
            first_followup = last
        check(f"第 {i} 次作答返回了追问", "面试官" in last or "结束" in last, last[:60])
    # 第 2 轮应当是基于简历细节的追问，第 3 轮起进入通用题库
    check("第 2 轮追问命中简历细节",
          "后端接口" in first_followup or "项目" in first_followup, first_followup[:70])

    res = run([{
        "jsonrpc": "2.0", "id": 6, "method": "tools/call",
        "params": {"name": "interview_review", "arguments": {"user": "mcp-test"}},
    }])
    review = res[0]["result"]["content"][0]["text"]
    check("生成了复盘", "复盘" in review and "轮" in review)

    # 5. 角色隔离记忆
    print("\n[5] 角色隔离记忆：status → forget")
    res = run([{"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                "params": {"name": "memory_status", "arguments": {}}}])
    status = res[0]["result"]["content"][0]["text"]
    check("列出了四个角色", all(r in status for r in ("student", "interviewer", "mentor", "selfcheck")))
    check("面试官分片有记忆", "interviewer" in status)

    res = run([{"jsonrpc": "2.0", "id": 8, "method": "tools/call",
                "params": {"name": "memory_forget",
                           "arguments": {"role": "interviewer", "key": "temp_probe"}}}])
    check("遗忘动作可执行", "删除" in res[0]["result"]["content"][0]["text"])

    # 6. 运行数据
    print("\n[6] tools/call usage_stats")
    res = run([{"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                "params": {"name": "usage_stats", "arguments": {}}}])
    stats = res[0]["result"]["content"][0]["text"]
    check("返回运行数据", "累计事件数" in stats and "诊断次数" in stats)

    # 7. 知识库检索与自动化工作流
    print("\n[7] 知识库检索与自动化工作流")
    res = run([{"jsonrpc": "2.0", "id": 13, "method": "tools/call",
                "params": {"name": "search_knowledge",
                           "arguments": {"query": "弱动词 怎么改", "top_k": 2}}}])
    kb = res[0]["result"]["content"][0]["text"]
    check("知识库检索有结果", "弱动词" in kb, kb[:60])
    check("标注了来源文件", "来源：" in kb)

    res = run([{"jsonrpc": "2.0", "id": 14, "method": "tools/call",
                "params": {"name": "search_knowledge", "arguments": {}}}])
    check("空查询返回知识库概况",
          "文档" in res[0]["result"]["content"][0]["text"])

    res = run([{"jsonrpc": "2.0", "id": 15, "method": "tools/call",
                "params": {"name": "full_workflow", "arguments": {
                    "resume_path": str(ROOT / "samples" / "sample_resume.md"),
                    "job": "Python 后端开发实习生", "user": "mcp-test"}}}])
    wf = res[0]["result"]["content"][0]["text"]
    check("工作流返回总分", "总分" in wf)
    check("工作流定位了最弱维度", "优先改进项" in wf)
    check("工作流引用了知识库", "来源：" in wf)
    check("工作流给出了报告路径", "报告已保存" in wf)

    # 8. 错误分支
    print("\n[8] 错误分支")
    res = run([{"jsonrpc": "2.0", "id": 10, "method": "tools/call",
                "params": {"name": "not_exist", "arguments": {}}}])
    check("未知工具标记为错误", res[0]["result"]["isError"] is True)

    res = run([{"jsonrpc": "2.0", "id": 11, "method": "tools/call",
                "params": {"name": "diagnose_resume", "arguments": {}}}])
    check("缺少简历入参时返回错误", res[0]["result"]["isError"] is True)

    res = run([{"jsonrpc": "2.0", "id": 12, "method": "unknown/method"}])
    check("未知方法返回 -32601", res[0]["error"]["code"] == -32601)

    res = run([{"jsonrpc": "2.0", "method": "notifications/initialized"}])
    check("通知类消息不产生响应", res == [], str(res)[:80])

    print("\n" + "=" * 62)
    print(f"通过 {PASSED} 项，失败 {FAILED} 项")
    print("=" * 62)
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
