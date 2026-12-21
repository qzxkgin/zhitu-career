"""职途智伴 · MCP 服务器（零依赖，stdio）
作用：把简历诊断、模拟面试、角色隔离记忆包装成标准 MCP 工具，
协议：JSON-RPC 2.0，stdio，逐行JSON。
约定：stdout 只输出协议消息，所有日志走 stderr，否则会污染协议。
自测：'{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | python mcp_server.py
"""
from __future__ import annotations

import json
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src import (  # noqa: E402
    config,
    diagnose,
    interview,
    knowledge,
    memory,
    report,
    resume_parser,
)
from src.usage_log import log_event, summary  # noqa: E402

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "zhitu-zhiban", "version": "0.1.0"}
DEFAULT_USER = "teleagent"

try:  # 保证中文在不乱码
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass


#工具定义
TOOLS: list[dict[str, Any]] = [
    {
        "name": "diagnose_resume",
        "description": (
            "诊断一份中文简历，返回总分、五个维度的得分与逐条改写建议。"
            "评分由本地规则引擎计算，同一份简历多次调用结果一致。"
            "简历文本在本地完成手机号、邮箱、身份证号的脱敏，原文不出本机。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "resume_text": {"type": "string", "description": "简历正文文本"},
                "resume_path": {
                    "type": "string",
                    "description": "简历文件在本地的绝对路径，支持 txt / md / pdf",
                },
                "job": {"type": "string", "description": "目标岗位，例如 Python 后端开发实习生"},
                "user": {"type": "string", "description": "用户标识，用于统计去重"},
            },
            "required": [],
        },
    },
    {
        "name": "interview_start",
        "description": (
            "开始一场模拟面试，返回面试官的第一个问题。"
            "面试官角色拥有独立的记忆分片，读不到学生分片与导师点评。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "job": {"type": "string", "description": "目标岗位"},
                "resume_text": {"type": "string", "description": "简历正文，用于生成个性化追问"},
                "resume_path": {"type": "string", "description": "简历文件绝对路径"},
                "user": {"type": "string", "description": "会话标识，同一场面试请保持一致"},
            },
            "required": [],
        },
    },
    {
        "name": "interview_answer",
        "description": (
            "提交候选人对当前问题的回答，返回面试官的下一个问题；"
            "达到 5 轮后返回结束标记，可继续调用 interview_review 获取复盘。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string", "description": "候选人的回答内容"},
                "user": {"type": "string", "description": "会话标识，与 interview_start 保持一致"},
            },
            "required": ["answer"],
        },
    },
    {
        "name": "interview_review",
        "description": "对已结束的模拟面试生成结构化复盘，指出回答中的空洞表述与改进方向。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "user": {"type": "string", "description": "会话标识"},
            },
            "required": [],
        },
    },
    {
        "name": "memory_status",
        "description": "查看角色隔离记忆的当前状态：各角色的记忆条数与键名。",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "memory_forget",
        "description": (
            "按需遗忘：删除指定角色的记忆，key 为空表示清空该角色全部记忆。"
            "这是隐私合规能力，删除动作会写入审计日志。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "role": {
                    "type": "string",
                    "description": "角色名",
                    "enum": list(memory.VALID_ROLES),
                },
                "key": {"type": "string", "description": "要删除的记忆键名，留空则清空该角色"},
            },
            "required": ["role"],
        },
    },
    {
        "name": "usage_stats",
        "description": (
            "返回累计运行数据（诊断次数、面试轮次、独立会话数、评分变化等）。"),
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "search_knowledge",
        "description": (
            "检索本地知识库，返回与查询相关的简历写作规范、量化改写方法、"
            "岗位能力要求与面试评分要点。知识库是本地 Markdown 文件，"
            "检索完全在本机完成，内容可直接打开审计。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "检索关键词，例如：弱动词怎么改、后端岗位需要哪些技能",
                },
                "top_k": {"type": "integer", "description": "返回片段数量，默认 3"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "full_workflow",
        "description": (
            "一键自动化工作流：读取简历、完成五维诊断、自动定位最弱维度、"
            "从知识库检索对应的改进规范、生成并保存完整报告。"
            "适合用户只说「帮我改简历」而不指定具体工具时调用。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "resume_text": {"type": "string", "description": "简历正文"},
                "resume_path": {
                    "type": "string",
                    "description": "简历文件绝对路径，支持 txt / md / pdf",
                },
                "job": {"type": "string", "description": "目标岗位"},
                "user": {"type": "string", "description": "用户标识"},
            },
            "required": [],
        },
    },
]


#工具实现
def _load_resume(args: dict[str, Any]) -> str:
    if (args.get("resume_text") or "").strip():
        return str(args["resume_text"])
    path = args.get("resume_path")
    if path:
        return resume_parser.read_resume(str(path))
    raise ValueError("请提供 resume_text 或 resume_path 之一")


def _render_diagnosis(result: dict[str, Any], report_path: Path) -> str:
    lines = [
        f"# 简历诊断结果（总分 {result['total_score']} / 100，{result['grade']}）",
        "",
        "| 维度 | 得分 | 满分 | 说明 |",
        "|---|---|---|---|",
    ]
    for d in result["dimensions"]:
        lines.append(f"| {d['name']} | {d['score']} | {d['max']} | {d['detail']} |")
    lines += ["", "## 逐条改写建议", ""]
    for i, s in enumerate(result["suggestions"], 1):
        lines.append(f"{i}. **{s['issue']}**")
        lines.append(f"   - 原文：{s['before']}")
        lines.append(f"   - 建议：{s['after']}")
    if result.get("llm_review"):
        lines += ["", "## 大模型点评", "", str(result["llm_review"])]
    lines += [
        "",
        f"隐私：本地已脱敏 {result['privacy']['total']} 处，原文未离开本机。",
        f"完整报告：{report_path}",
    ]
    return "\n".join(lines)


def tool_diagnose_resume(args: dict[str, Any]) -> str:
    raw = _load_resume(args)
    user = str(args.get("user") or DEFAULT_USER)
    job = str(args.get("job") or "")
    result = diagnose.analyze(raw, job=job, user=user)
    path = report.save(result, resume_parser.mask_pii(raw), None, user=user)
    return _render_diagnosis(result, path)


def tool_interview_start(args: dict[str, Any]) -> str:
    user = str(args.get("user") or DEFAULT_USER)
    job = str(args.get("job") or "")
    raw = resume_parser.mask_pii(_load_resume(args)) if (
        args.get("resume_text") or args.get("resume_path")
    ) else "（未提供简历，使用通用问题）"
    step = interview.start(job, raw, user=user)
    return (
        f"面试已开始（共 {step['total']} 轮，当前第 {step['turn']} 轮）\n\n"
        f"**面试官：** {step['question']}\n\n"
        "请把候选人的回答交给 interview_answer，不要自己替候选人作答。"
    )


def tool_interview_answer(args: dict[str, Any]) -> str:
    user = str(args.get("user") or DEFAULT_USER)
    step = interview.answer(user, str(args["answer"]))
    if step.get("finished"):
        return (
            f"已达到 {step['total']} 轮上限，本轮面试结束。"
            "请调用 interview_review 生成复盘。"
        )
    return f"**面试官（第 {step['turn']} / {step['total']} 轮）：** {step['question']}"


def tool_interview_review(args: dict[str, Any]) -> str:
    user = str(args.get("user") or DEFAULT_USER)
    r = interview.review(user)
    return (
        f"# 模拟面试复盘（共 {r['turns']} 轮，平均回答 {r['avg_answer_chars']} 字）\n\n"
        f"{r['review']}"
    )


def tool_memory_status(_: dict[str, Any]) -> str:
    counts = memory.dump_all()
    lines = ["# 角色隔离记忆状态", "", "| 角色 | 记忆条数 | 记忆键名 |", "|---|---|---|"]
    for role, n in counts.items():
        keys = "、".join(list((memory.recall(role) or {}).keys())[:8]) or "—"
        lines.append(f"| {role} | {n} | {keys} |")
    lines += ["", f"存储位置：{config.MEMORY_DIR}"]
    return "\n".join(lines)


def tool_memory_forget(args: dict[str, Any]) -> str:
    role = str(args["role"])
    key = args.get("key") or None
    removed = memory.forget(role, key)
    return f"已从角色 `{role}` 删除 {removed} 条记忆（key={key or '全部'}），删除动作已记入审计日志。"


def tool_usage_stats(_: dict[str, Any]) -> str:
    s = summary()
    rows = [
        ("累计事件数", s["events_total"]),
        ("诊断次数", s["diagnose_count"]),
        ("面试轮次", s["interview_turns"]),
        ("按需遗忘次数", s["forget_count"]),
        ("独立会话数", s["sessions"]),
        ("估算用户数", s["users_estimated"]),
        ("评分均值", s["avg_score"] if s["avg_score"] is not None else "—"),
        ("评分提升", f"+{s['score_gain']}" if s["score_gain"] is not None else "—"),
    ]
    lines = ["# 运行数据", "", "| 指标 | 数值 |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in rows]
    lines += ["", f"原始日志：{config.LOG_DIR / 'usage.jsonl'}"]
    return "\n".join(lines)


def tool_search_knowledge(args: dict[str, Any]) -> str:
    query = str(args.get("query") or "").strip()
    if not query:
        info = knowledge.stats()
        lines = [
            "请提供 query 参数。当前知识库内容如下：",
            "",
            f"- 文档 {info['documents']} 篇，知识片段 {info['chunks']} 个",
        ]
        lines += [f"- {name}" for name in info["files"]]
        lines += ["", f"知识库目录：{knowledge.KNOWLEDGE_DIR}"]
        return "\n".join(lines)
    top_k = int(args.get("top_k") or 3)
    return knowledge.format_search(query, top_k=top_k)


def tool_full_workflow(args: dict[str, Any]) -> str:
    """一键自动化工作流：读简历 → 五维诊断 → 定位最弱维度 → 检索知识库 → 落盘报告。"""
    t0 = time.time()
    raw = _load_resume(args)
    job = str(args.get("job") or "")
    user = str(args.get("user") or DEFAULT_USER)
    result = diagnose.analyze(raw, job=job, user=user)
    weakest = min(result["dimensions"], key=lambda d: d["score"] / d["max"])
    query_map = {
        "量化成果": "量化 数据 规模 效率 提升 维度",
        "动词强度": "弱动词 强动词 对照 改写",
        "结构完整": "简历 五个 必备 板块 结构",
        "岗位匹配": "岗位 关键词 技能 要求 自检",
        "简洁可读": "篇幅 字数 可读性 单行",
    }
    hits = knowledge.search(query_map.get(weakest["name"], "简历 改写"), top_k=2)
    path = report.save(result, resume_parser.mask_pii(raw), None, user=user)
    lines = [
        "# 自动化工作流执行完毕",
        "",
        f"目标岗位：{job or '未填写'}　总分：{result['total_score']} / 100（{result['grade']}）",
        "",
        "## 一、五维得分",
        "",
        "| 维度 | 得分 | 满分 | 说明 |",
        "|---|---|---|---|",
    ]
    for d in result["dimensions"]:
        lines.append(f"| {d['name']} | {d['score']} | {d['max']} | {d['detail']} |")
    lines += [
        "",
        f"## 二、优先改进项：{weakest['name']}（{weakest['score']} / {weakest['max']}）",
        "",
        "工作流已自动检索知识库中与该维度对应的规范：",
        "",
    ]
    for hit in hits:
        lines += [f"### {hit['title']}（来源：{hit['source']}）", "",
                  hit["text"].strip()[:900], ""]
    lines += ["## 三、逐条改写建议", ""]
    for i, s in enumerate(result["suggestions"], 1):
        lines += [f"{i}. **{s['issue']}**",
                  f"   - 原文：{s['before']}",
                  f"   - 建议：{s['after']}"]
    lines += [
        "",
        f"隐私：本地已脱敏 {result['privacy']['total']} 处，原文未离开本机。",
        f"报告已保存：{path}",
        "",
        "下一步：如需继续，可调用 interview_start 进入模拟面试。",
    ]

    log_event("workflow", "student",
              {"total_score": result["total_score"], "weakest": weakest["name"],
               "user": user, "job": job},
              int((time.time() - t0) * 1000))
    return "\n".join(lines)


HANDLERS: dict[str, Callable[[dict[str, Any]], str]] = {
    "diagnose_resume": tool_diagnose_resume,
    "interview_start": tool_interview_start,
    "interview_answer": tool_interview_answer,
    "interview_review": tool_interview_review,
    "memory_status": tool_memory_status,
    "memory_forget": tool_memory_forget,
    "usage_stats": tool_usage_stats,
    "search_knowledge": tool_search_knowledge,
    "full_workflow": tool_full_workflow,
}


#协议层
def _send(obj: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()

def _log(msg: str) -> None:
    print(f"[zhitu-mcp] {msg}", file=sys.stderr, flush=True)


def _result(msg_id: Any, result: dict[str, Any]) -> None:
    _send({"jsonrpc": "2.0", "id": msg_id, "result": result})

def _error(msg_id: Any, code: int, message: str) -> None:
    _send({"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}})

def handle(msg: dict[str, Any]) -> None:
    method = msg.get("method")
    msg_id = msg.get("id")

    if method == "initialize":
        params = msg.get("params") or {}
        _result(msg_id, {
            "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
        })
        _log("initialize 完成")

    elif method in ("notifications/initialized", "initialized"):
        _log("客户端已就绪")

    elif method == "tools/list":
        _result(msg_id, {"tools": TOOLS})

    elif method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        handler = HANDLERS.get(name or "")
        if handler is None:
            _result(msg_id, {
                "content": [{"type": "text", "text": f"未知工具：{name}"}],
                "isError": True,
            })
            return
        try:
            text = handler(args)
            _log(f"{name} 调用成功")
            _result(msg_id, {"content": [{"type": "text", "text": text}], "isError": False})
        except Exception as exc:  # noqa: BLE001 - 工具异常应回给模型而非崩掉服务
            _log(f"{name} 失败：{exc}")
            _log(traceback.format_exc())
            _result(msg_id, {
                "content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}],
                "isError": True,
            })

    elif method == "ping":
        _result(msg_id, {})

    elif msg_id is not None:
        _error(msg_id, -32601, f"不支持的方法：{method}")


def main() -> int:
    _log(f"服务已启动，提供 {len(TOOLS)} 个工具，模式：{config.mode_label()}")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            _log(f"无法解析的消息：{line[:80]}")
            continue
        try:
            handle(msg)
        except Exception as exc:  # noqa: BLE001
            _log(f"处理失败：{exc}")
    _log("stdin 关闭，服务退出")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

