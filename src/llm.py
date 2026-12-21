"""大模型适配器。

有 API Key 时走真实调用（OpenAI 兼容协议，只用标准库 urllib）；
没有 Key 或调用失败时返回 None，由上层模块回退到本地规则引擎。"""
from __future__ import annotations

import json
import ssl
import time
import urllib.error
import urllib.request

from . import config
from .usage_log import log_event

# 角色隔离提示词：不同角色的系统提示词不同，记忆也互不可见
SYSTEM_PROMPTS: dict[str, str] = {
    "student": (
        "你是一名面向中国大学生的求职教练，擅长简历诊断与改写。"
        "要求：只基于用户提供的事实改写，不得编造经历或数据；"
        "建议必须具体到句子级别，给出改写前后对照；语言简洁、可执行。"
    ),
    "interviewer": (
        "你是一名企业面试官，正在对一名中国大学生做模拟面试。"
        "要求：每次只问一个问题，问题要基于候选人的简历细节追问，"
        "不要一次抛出多个问题，不要替候选人回答。"
    ),
    "mentor": (
        "你是一名职业发展导师，负责在面试结束后给出结构化复盘，"
        "指出回答中的空洞表述，并给出可执行的改进建议。"
    ),
    "selfcheck": (
        "你是一名事实一致性校验员。请检查给出的表述中是否有无法由原文支持的内容，"
        "逐条列出可疑之处，不要润色文字。"
    ),
}


def available() -> bool:
    return config.llm_ready()


def _ssl_context() -> ssl.SSLContext | None:
    if not config.LLM_INSECURE:
        return None
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def chat(
    messages: list[dict[str, str]],
    role: str = "student",
    temperature: float = 0.3,
    max_tokens: int = 1500,
) -> tuple[str | None, dict]:
    """返回 (文本, 元信息)。文本为 None 表示需要回退到规则引擎。"""
    if not available():
        return None, {"mode": "mock", "reason": "未配置 LLM_API_KEY"}

    url = config.LLM_BASE_URL.rstrip("/") + "/chat/completions"
    body = json.dumps(
        {
            "model": config.LLM_MODEL,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.LLM_API_KEY}",
        },
    )

    t0 = time.time()
    try:
        with urllib.request.urlopen(
            req, timeout=config.LLM_TIMEOUT, context=_ssl_context()
        ) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = data["choices"][0]["message"]["content"]
        ms = int((time.time() - t0) * 1000)
        log_event(
            "llm_call",
            role,
            {"model": config.LLM_MODEL, "chars": len(text)},
            ms,
        )
        return text, {"mode": "api", "model": config.LLM_MODEL, "duration_ms": ms}
    except Exception as exc:  # noqa: BLE001 - 任何失败都回退，保证演示不中断
        ms = int((time.time() - t0) * 1000)
        reason = f"{type(exc).__name__}: {str(exc)[:160]}"
        log_event("llm_error", role, {"error": reason}, ms)
        return None, {"mode": "mock", "reason": reason}


def chat_with_system(
    user_prompt: str, role: str = "student", **kwargs
) -> tuple[str | None, dict]:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPTS.get(role, SYSTEM_PROMPTS["student"])},
        {"role": "user", "content": user_prompt},
    ]
    return chat(messages, role=role, **kwargs)
