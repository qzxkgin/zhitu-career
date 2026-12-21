"""模拟面试：多轮追问 + 结构化复盘。
记忆隔离的体现：面试官角色只能读到 interviewer 分片里的追问历史，
读不到 student 分片里的简历原文与导师点评"""
from __future__ import annotations

import re
import time
from typing import Any

from . import llm, memory
from .usage_log import log_event

MAX_TURNS = 5

GENERIC_QUESTIONS = [
    "请用两分钟介绍你自己，并说明你为什么投这个岗位。",
    "讲一个你最有成就感的项目，你在其中具体负责哪一部分，最后交付了什么结果？",
    "说一个你做过的技术选型，为什么选它而不是它的替代方案？",
    "讲一次你失败或返工的经历，你从中改了什么做法？",
    "你还有什么想问我的？",
]

# 内存中的会话状态：key 为会话标识，Web 端按用户区分
_SESSIONS: dict[str, dict[str, Any]] = {}


SKIP_LINE_HINTS = (
    "求职意向", "意向岗位", "应聘", "电话", "手机", "邮箱", "姓名"
    ,"联系方式", "通讯地址", "出生", "性别", "主修课程", "课程", "GPA",
    "绩点", "熟悉", "了解", "掌握", "通过", "获奖情况",
)

SECTION_HEADS = (
    "教育背景", "教育经历", "学历", "技能", "技术栈", "荣誉", "证书",
    "获奖", "自我评价", "校内职务", "社团",
)

PROJECT_HEADS = ("项目", "实践", "实习", "工作经历", "科研", "作品")

TECH_HINTS = (
    "项目", "系统", "平台", "开发", "实现", "设计", "模型", "算法",
    "接口", "数据库", "部署", "优化",
)


def _project_lines(text: str) -> list[str]:
    """只取"项目 / 实践 / 实习"板块内的行，避免拿到课程名或技能罗列。"""
    out: list[str] = []
    inside = False
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            continue
        head = re.split(r"[：:]", s, maxsplit=1)[0].strip(" #*-·*•\t")
        if len(head) <= 14 and any(h in head for h in PROJECT_HEADS):
            inside = True
            continue
        if inside and len(head) <= 14 and any(h in head for h in SECTION_HEADS):
            inside = False
            continue
        if inside:
            out.append(s.lstrip("-•*· \t"))
    return out


def _pick_followup(resume_text: str, turn: int) -> str:
    
    """从简历里抓一条具体经历来追问，体现"基于简历追问"而非套模板。"""
    for s in _project_lines(resume_text):
        if len(s) >= 12 and any(k in s for k in TECH_HINTS):
            return f"你在简历里写到「{s[:42]}」，请具体说明你负责的部分和遇到的难点。"
    for line in resume_text.splitlines():  # 兜底：没有规范板块时全篇扫描
        s = line.strip(" -·*•\t")
        if len(s) < 14 or any(k in s for k in SKIP_LINE_HINTS):
            continue
        if any(k in s for k in TECH_HINTS):
            return f"你在简历里写到「{s[:42]}」，请具体说明你负责的部分和遇到的难点。"
    return GENERIC_QUESTIONS[turn % len(GENERIC_QUESTIONS)]


def start(job: str, resume_text: str, user: str = "anonymous") -> dict[str, Any]:
    memory.remember("interviewer", "job", job)
    memory.remember("interviewer", "resume_digest", resume_text[:1200])
    first = f"你好，我是负责{job or '这个岗位'}面试的面试官。{GENERIC_QUESTIONS[0]}"
    memory.remember("interviewer", "turn_1_q", first)
    # qa 里每个元素是一问一答的配对，开始时就放入第一个问题
    _SESSIONS[user] = {
        "turn": 1, "qa": [{"q": first, "a": ""}], "job": job, "resume": resume_text,
    }
    log_event("interview_start", "interviewer", {"job": job, "user": user})
    return {"question": first, "turn": 1, "total": MAX_TURNS, "mode": _mode()}


def answer(user: str, text: str) -> dict[str, Any]:
    sess = _SESSIONS.setdefault(
        user, {"turn": 1, "qa": [], "job": "", "resume": ""}
    )
    t0 = time.time()

    if sess["qa"]:  # 把回答配到当前问题上
        sess["qa"][-1]["a"] = text
    turn = sess["turn"]
    memory.remember("interviewer", f"turn_{turn}_a", text[:800])

    if turn >= MAX_TURNS:
        log_event("interview_turn", "interviewer",
                  {"turn": turn, "answer_chars": len(text), "user": user},
                  int((time.time() - t0) * 1000))
        return {"finished": True, "question": None, "turn": turn, "total": MAX_TURNS,
                "mode": _mode()}

    # 优先用大模型追问；无 Key 时用简历细节模板追问
    question = None
    if llm.available():
        convo = "\n".join(
            f"问：{x['q']}\n答：{x['a']}" for x in sess["qa"] if x.get("q") or x.get("a")
        )
        prompt = (
            f"目标岗位：{sess['job'] or '未填写'}\n"
            f"候选人简历摘要：{sess['resume'][:1200]}\n"
            f"已进行的问答：\n{convo}\n\n"
            "请只提出下一个问题，一个问题，不超过 60 字。"
        )
        question, _ = llm.chat_with_system(prompt, role="interviewer", temperature=0.5)
    if not question:
        question = (
            _pick_followup(sess["resume"], turn)
            if turn == 1
            else GENERIC_QUESTIONS[turn % len(GENERIC_QUESTIONS)]
        )

    sess["turn"] = turn + 1
    sess["qa"].append({"q": question, "a": ""})
    memory.remember("interviewer", f"turn_{sess['turn']}_q", question)

    log_event("interview_turn", "interviewer",
              {"turn": turn, "answer_chars": len(text), "user": user},
              int((time.time() - t0) * 1000))
    return {"finished": False, "question": question, "turn": sess["turn"],
            "total": MAX_TURNS, "mode": _mode()}


def review(user: str = "anonymous") -> dict[str, Any]:
    sess = _SESSIONS.get(user) or {"qa": [], "job": ""}
    answers = [q.get("a", "") for q in sess["qa"] if q.get("a")]
    avg_len = round(sum(len(a) for a in answers) / len(answers), 1) if answers else 0.0

    vague = ["等等", "各种", "很多", "一些", "比较", "应该", "差不多", "还行"]
    vague_hits = [w for w in vague if any(w in a for a in answers)]

    points: list[str] = []
    if avg_len < 60:
        points.append("回答偏短（平均不到 60 字），面试官会认为你缺乏细节，"
                      "建议用「背景—任务—行动—结果」四段式把单次回答扩到 150 字左右。")
    else:
        points.append(f"回答长度合适（平均 {avg_len} 字），注意开头先给结论再展开。")
    if not any(ch.isdigit() for a in answers for ch in a):
        points.append("整场回答里没有出现任何数字，建议至少补上规模、耗时、提升幅度三类数据。")
    if vague_hits:
        points.append("出现模糊词：" + "、".join(vague_hits) +
                      "，面试官会继续追问，建议替换成具体事实。")
    points.append("结尾反问环节准备两个问题，例如团队的技术评审流程、新人前三个月的目标。")

    text = "\n".join(f"{i + 1}. {p}" for i, p in enumerate(points))
    memory.remember("mentor", "last_review", text)
    log_event("interview_review", "mentor",
              {"turns": len(answers), "avg_answer_chars": avg_len, "user": user})
    return {"review": text, "turns": len(answers), "avg_answer_chars": avg_len}


def _mode() -> str:
    return "api" if llm.available() else "mock"
