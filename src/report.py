"""把诊断结果与面试复盘导出为 Markdown 报告，放进 out/ 目录。
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from . import config
from .usage_log import summary


def _bar(score: float, maximum: float, width: int = 20) -> str:
    filled = int(round(score / maximum * width)) if maximum else 0
    return "█" * filled + "░" * (width - filled)


def build_markdown(
    result: dict[str, Any],
    resume_excerpt: str,
    interview: dict[str, Any] | None = None,
    user: str = "anonymous",
) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    stats = summary()
    lines: list[str] = []
    a = lines.append

    a("# 职途智伴 · 简历诊断报告")
    a("")
    a(f"- 生成时间：{now}")
    a(f"- 目标岗位：{result.get('job') or '未填写'}")
    a(f"- 诊断模式：{'真实大模型' if result.get('mode') == 'api' else '本地规则引擎'}")
    a(f"- 用户标识：{user}")
    a("")
    a(f"## 总分：{result['total_score']} / 100　（{result['grade']}）")
    a("")
    a("| 维度 | 得分 | 满分 | 可视化 | 说明 |")
    a("|---|---|---|---|---|")
    for d in result["dimensions"]:
        a(f"| {d['name']} | {d['score']} | {d['max']} | `{_bar(d['score'], d['max'])}` | {d['detail']} |")
    a("")

    a("## 逐条改写建议")
    a("")
    for i, s in enumerate(result["suggestions"], 1):
        a(f"**{i}. {s['issue']}**")
        a("")
        a(f"- 原文：`{s['before']}`")
        a(f"- 建议：{s['after']}")
        a("")

    if result.get("llm_review"):
        a("## 大模型点评")
        a("")
        a(result["llm_review"])
        a("")

    if interview:
        a("## 模拟面试复盘")
        a("")
        a(f"- 问答轮次：{interview.get('turns')} 轮")
        a(f"- 平均回答字数：{interview.get('avg_answer_chars')}")
        a("")
        a(interview.get("review", ""))
        a("")

    a("## 隐私处理记录")
    a("")
    detail = result["privacy"]["detail"]
    a("本次诊断在本地完成脱敏，命中并掩码："
      + "、".join(f"{k} {v} 处" for k, v in detail.items())
      + f"，合计 {result['privacy']['total']} 处。")
    a("")

    a("## 运行数据（可直接用于作品文档“应用成效”）")
    a("")
    a(f"- 累计事件数：{stats['events_total']}")
    a(f"- 累计诊断次数：{stats['diagnose_count']}")
    a(f"- 累计面试轮次：{stats['interview_turns']}")
    a(f"- 按需遗忘次数：{stats['forget_count']}")
    if stats.get("score_gain") is not None:
        a(f"- 评分变化：{stats['first_score']} → {stats['last_score']}"
          f"（提升 {stats['score_gain']} 分）")
    a("")

    a("## 简历原文（已脱敏，仅节选）")
    a("")
    a("```text")
    a(resume_excerpt[:1500])
    a("```")
    return "\n".join(lines)


def save(result: dict[str, Any], resume_excerpt: str,
         interview: dict[str, Any] | None = None, user: str = "anonymous") -> Path:
    md = build_markdown(result, resume_excerpt, interview, user)
    path = config.OUT_DIR / f"report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    path.write_text(md, encoding="utf-8")
    return path
