"""简历诊断引擎：规则打分（确定性）+ 可选大模型点评。

为什么先做规则再做模型：
1. 没有 API Key时也能给出可信、可解释的评分，演示不中断；
2. 规则分是"可复现"的
3. 大模型只负责"把建议说得更好听"，不负责打分，避免ao幻觉影响结果。
"""
from __future__ import annotations

import re
import time
from typing import Any

from . import llm
from .resume_parser import mask_pii, pii_report
from .usage_log import log_event

METRIC_RE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:%|％|万|千|百|人|次|小时|分钟|天|周|月|倍|分|元|条|篇|个|台|张|QPS|ms|MB|GB)"
)

WEAK_VERBS = [
    "负责", "参与", "协助", "帮助", "配合", "做了", "学习", "了解",
    "接触", "尝试", "跟着", "参加",
]
STRONG_VERBS = [
    "主导", "设计", "实现", "搭建", "优化", "重构", "推动", "落地",
    "提升", "降低", "解决", "独立", "牵头", "上线", "沉淀", "复用",
]

SECTION_HINTS: dict[str, list[str]] = {
    "教育背景": ["教育", "学历", "本科", "就读", "GPA", "绩点"],
    "技能清单": ["技能", "技术栈", "掌握", "熟悉", "熟练"],
    "项目经历": ["项目", "实践", "作品", "系统", "开发"],
    "实习或工作": ["实习", "工作经历", "任职", "兼职"],
    "荣誉与证书": ["奖", "证书", "竞赛", "荣誉", "四六级", "CET"],
}

DEFAULT_JOB_KEYWORDS = [
    "Python", "Java", "C++", "数据结构", "算法", "数据库", "SQL",
    "Linux", "Git", "项目", "实习", "后端", "前端",
]


def _lines(text: str) -> list[str]:
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


EXPERIENCE_HEADS = ("项目", "实践", "实习", "工作经历", "科研", "作品")
EXPERIENCE_END = ("教育", "学历", "技能", "技术栈", "荣誉", "证书", "获奖",
                  "自我评价", "个人评价", "自我描述", "兴趣爱好", "求职意向")


def _head_of(line: str) -> str:
    return re.split(r"[：:]", line, maxsplit=1)[0].strip(" #*-·*•\t")


def _experience_lines(text: str) -> list[str]:
    """只取"项目 / 实践 / 实习"板块内的行。

    动词与量化分析只看经历描述，避免把"自我评价：学习能力强"这类
    自我介绍误判为弱动词，也避免课程名被当成项目成果。
    """
    out: list[str] = []
    inside = False
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            continue
        head = _head_of(s)
        if len(head) <= 14 and any(h in head for h in EXPERIENCE_HEADS):
            inside = True
            continue
        if inside and len(head) <= 14 and any(h in head for h in EXPERIENCE_END):
            inside = False
            continue
        if inside:
            out.append(s.lstrip("-•*· \t"))
    return out or _lines(text)


def _score_metrics(text: str) -> tuple[float, dict]:
    hits = METRIC_RE.findall(text)
    count = len(hits)
    score = min(25.0, count / 8.0 * 25.0)
    return round(score, 1), {"metrics": count, "samples": hits[:6]}


def _score_verbs(text: str) -> tuple[float, dict]:
    scope = "\n".join(_experience_lines(text))
    weak = [v for v in WEAK_VERBS if v in scope]
    strong = [v for v in STRONG_VERBS if v in scope]
    total = len(weak) + len(strong)
    ratio = len(strong) / total if total else 0.0
    return round(ratio * 20.0, 1), {
        "strong_verbs": strong,
        "weak_verbs": weak,
        "ratio": round(ratio, 2),
    }


def _is_section_head(line: str, hints: list[str]) -> bool:
    """判断某一行是否是小标题，而不是正文里的偶然命中。

    例："求职意向：Python 后端开发实习生" 的标题部分是"求职意向"，
    不应被当作"实习经历"板块，因此只匹配冒号前的短标题。
    """
    head = re.split(r"[：:]", line, maxsplit=1)[0].strip(" #*-·\t")
    if not head or len(head) > 14:
        return False
    return any(h.lower() in head.lower() for h in hints)


def _score_structure(text: str) -> tuple[float, dict]:
    rows = _lines(text)
    found = [
        name
        for name, hints in SECTION_HINTS.items()
        if any(_is_section_head(ln, hints) for ln in rows)
    ]
    if len(found) <= 1:  # 兜底：没有规范小标题的简历退回全文匹配
        found = [
            name
            for name, hints in SECTION_HINTS.items()
            if any(h.lower() in text.lower() for h in hints)
        ]
    missing = [name for name in SECTION_HINTS if name not in found]
    return round(len(found) / len(SECTION_HINTS) * 20.0, 1), {
        "found": found,
        "missing": missing,
    }


def _score_match(text: str, job: str) -> tuple[float, dict]:
    lowered = text.lower()
    keywords = [k for k in re.split(r"[\s,，、/|]+", job) if len(k) >= 2]
    pool = keywords + DEFAULT_JOB_KEYWORDS
    hit = [k for k in pool if k.lower() in lowered]
    miss = [k for k in pool if k not in hit]
    coverage = len(hit) / len(pool) if pool else 0.0
    return round(coverage * 20.0, 1), {
        "job_keywords": keywords,
        "hit": hit[:12],
        "miss": miss[:8],
    }


def _score_readability(text: str) -> tuple[float, dict]:
    chars = len(re.sub(r"\s", "", text))
    lines = _lines(text)
    avg_len = round(sum(len(x) for x in lines) / len(lines), 1) if lines else 0.0
    if 600 <= chars <= 1600:
        score = 15.0
    elif chars < 600:
        score = max(0.0, chars / 600 * 15.0)
    else:
        score = max(6.0, 15.0 - (chars - 1600) / 200)
    if avg_len > 90:  # 单行过长，手机端与 ATS 都不友好
        score -= 2.0
    return round(max(0.0, min(15.0, score)), 1), {
        "chars": chars,
        "lines": len(lines),
        "avg_line_len": avg_len,
    }


def _build_suggestions(text: str, dims: dict, job: str) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []

    # 1. 弱动词句改写（只看项目 / 实践 / 实习板块，避免误判自我介绍）
    for ln in _experience_lines(text):
        for wv in WEAK_VERBS:
            if ln.startswith(wv) or f"{wv}了" in ln:
                out.append(
                    {
                        "issue": f"以弱动词「{wv}」开头，看不出你的贡献边界",
                        "before": ln[:60],
                        "after": f"把动作换成「主导 / 设计 / 实现 / 优化」，并补上结果数字，"
                        f"例如：主导……，使……从 X 提升到 Y（提升 Z%）",
                    }
                )
                break
        if len(out) >= 3:
            break

    # 2. 量化不足
    if dims["量化成果"]["metrics"] < 3:
        out.append(
            {
                "issue": "全篇可量化成果少于 3 处，评委无法判断你的实际产出",
                "before": "参与了校园二手交易平台的开发",
                "after": "独立实现订单与支付模块，上线 4 周累计成交 320 单，"
                "接口平均响应时间从 480ms 降到 130ms",
            }
        )

    # 3. 板块缺失
    missing = dims["结构完整"]["missing"]
    if missing:
        out.append(
            {
                "issue": "缺少简历板块：" + "、".join(missing),
                "before": "（无该板块）",
                "after": "按「教育背景 / 技能清单 / 项目经历 / 实习或工作 / 荣誉证书」"
                "补齐五块，每块用无序列表，每条不超过两行",
            }
        )

    # 4. 岗位关键词缺失
    miss = dims["岗位匹配"]["miss"][:4]
    if miss:
        out.append(
            {
                "issue": f"与目标岗位「{job or '未填写'}」相关的关键词覆盖不足",
                "before": "（简历中未出现）" + "、".join(miss),
                "after": "如果你确实用过，就在技能清单和项目条目里点出这些关键词；"
                "没用过就不要写，面试会追问",
            }
        )

    # 5. 单行过长
    if dims["简洁可读"]["avg_line_len"] > 90:
        out.append(
            {
                "issue": "单行平均长度过长，招聘系统解析与手机端阅读都吃亏",
                "before": f"当前平均每行 {dims['简洁可读']['avg_line_len']} 字",
                "after": "每条经历拆成一个动作加一个结果，控制在 40 字以内，"
                "句子之间用换行而不是逗号",
            }
        )
    return out


def clean_markdown(text: str) -> str:
    """把 Markdown 标记降级为纯文本。

    聊天类客户端不一定渲染 Markdown，裸露的符号会很难读。
    模型输出先经这道清洗，再交给界面展示，属于兜底手段；
    真正的源头约束写在 _llm_review 的提示词里。
    """
    out: list[str] = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if re.fullmatch(r"\s*([-*_])\1{2,}\s*", line):          # 水平分隔线
            continue
        line = re.sub(r"^\s{0,3}#{1,6}\s*", "", line)           # 标题符号
        line = re.sub(r"^\s{0,3}>\s?", "", line)                # 引用符号
        line = re.sub(r"^(\s*)[-*+]\s+", r"\1· ", line)         # 无序列表转圆点
        line = re.sub(r"\*\*(.+?)\*\*", r"\1", line)            # 粗体
        line = re.sub(r"`([^`]+)`", r"\1", line)                # 行内代码
        line = re.sub(r"(?<![\w*])\*(?!\s)([^*\n]+?)(?<!\s)\*(?![\w*])", r"\1", line)
        out.append(line)
    merged: list[str] = []
    for line in out:
        if not line.strip() and (not merged or not merged[-1].strip()):
            continue
        merged.append(line)
    return "\n".join(merged).strip()


def _llm_review(safe_text: str, job: str, total: float) -> str | None:
    prompt = (
        f"以下是某大学生的简历（已脱敏），目标岗位：{job or '未填写'}。\n"
        f"规则引擎给出总分 {total}/100。\n\n"
        f"简历正文：\n{safe_text[:3500]}\n\n"
        "请按三段输出，全文控制在 400 字以内。\n"
        "硬性要求：不要使用任何排版符号，全文不得出现井号、星号、大于号、"
        "反引号、竖线这些字符；\n"
        "需要分层时用「第一段、第二段、第三段」或 1. 2. 3. 编号，"
        "需要强调时用中文方括号【】。\n\n"
        "第一段：一句话总评，不超过 40 字，直接给结论，不加小标题。\n"
        "第二段：三个最该改的地方，用 1. 2. 3. 编号，每条写成三行，"
        "依次是「问题：……」「原文：……」「建议：……」，不添加额外小标题。\n"
        "第三段：面试官最可能追问的三个问题，用 1. 2. 3. 编号，每条一行。\n"
        "注意：不得编造简历中没有的经历或数据。\n"
    )
    text, meta = llm.chat_with_system(prompt, role="student", temperature=0.3)
    if text:
        return clean_markdown(text)
    return None


def analyze(text: str, job: str = "", user: str = "", use_llm: bool = True) -> dict[str, Any]:
    """对简历做完整诊断，返回可直接渲染的结果字典。"""
    t0 = time.time()
    safe_text = mask_pii(text)
    pii = pii_report(text)

    s1, d1 = _score_metrics(safe_text)
    s2, d2 = _score_verbs(safe_text)
    s3, d3 = _score_structure(safe_text)
    s4, d4 = _score_match(safe_text, job)
    s5, d5 = _score_readability(safe_text)

    dimensions = [
        {"name": "量化成果", "score": s1, "max": 25,
         "detail": f"检测到 {d1['metrics']} 处可量化数据"},
        {"name": "动词强度", "score": s2, "max": 20,
         "detail": f"强动词 {len(d2['strong_verbs'])} 个，弱动词 {len(d2['weak_verbs'])} 个"},
        {"name": "结构完整", "score": s3, "max": 20,
         "detail": "命中板块：" + "、".join(d3["found"]) if d3["found"] else "未识别到标准板块"},
        {"name": "岗位匹配", "score": s4, "max": 20,
         "detail": f"命中关键词 {len(d4['hit'])} 个"},
        {"name": "简洁可读", "score": s5, "max": 15,
         "detail": f"正文 {d5['chars']} 字，{d5['lines']} 行"},
    ]
    total = round(sum(x["score"] for x in dimensions), 1)

    dims_detail = {
        "量化成果": d1, "动词强度": d2, "结构完整": d3,
        "岗位匹配": d4, "简洁可读": d5,
    }
    suggestions = _build_suggestions(safe_text, dims_detail, job)
    review = _llm_review(safe_text, job, total) if use_llm else None

    result = {
        "total_score": total,
        "grade": _grade(total),
        "dimensions": dimensions,
        "suggestions": suggestions,
        "privacy": pii,
        "stats": {"chars": d5["chars"], "lines": d5["lines"]},
        "llm_review": review,
        "mode": "api" if review else "mock",
        "job": job,
    }

    ms = int((time.time() - t0) * 1000)
    log_event(
        "diagnose",
        "student",
        {
            "total_score": total,
            "job": job,
            "user": user or "anonymous",
            "privacy_masked": pii["total"],
            "mode": result["mode"],
        },
        ms,
    )
    return result


def _grade(total: float) -> str:
    if total >= 85:
        return "可直接投递"
    if total >= 70:
        return "改两处再投"
    if total >= 55:
        return "需要一轮大改"
    return "建议重写"
