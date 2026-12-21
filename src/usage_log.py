"""使用日志：每一次诊断、每一轮面试、每一次遗忘都有一条 JSONL。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from . import config

LOG_FILE = config.LOG_DIR / "usage.jsonl"
SESSION_ID = uuid.uuid4().hex[:8]


def log_event(
    kind: str,
    role: str,
    payload: dict[str, Any] | None = None,
    duration_ms: int | None = None,
) -> dict[str, Any]:
    """写入一条事件。kind 取值：diagnose / interview_start / interview_turn /
    interview_review / forget / upload / llm_call / llm_error。"""
    record = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "session": SESSION_ID,
        "kind": kind,
        "role": role,
        "duration_ms": duration_ms,
        "payload": payload or {},
    }
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def read_all() -> list[dict[str, Any]]:
    if not LOG_FILE.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in LOG_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def summary() -> dict[str, Any]:
    """汇总统计"""
    records = read_all()
    by_kind: dict[str, int] = {}
    by_role: dict[str, int] = {}
    scores: list[float] = []
    persons: set[str] = set()

    for r in records:
        by_kind[r["kind"]] = by_kind.get(r["kind"], 0) + 1
        by_role[r["role"]] = by_role.get(r["role"], 0) + 1
        payload = r.get("payload") or {}
        if isinstance(payload.get("total_score"), (int, float)):
            scores.append(float(payload["total_score"]))
            if payload.get("user"):
                persons.add(str(payload["user"]))

    return {
        "events_total": len(records),
        "sessions": len({r["session"] for r in records}),
        "diagnose_count": by_kind.get("diagnose", 0),
        "interview_turns": by_kind.get("interview_turn", 0),
        "forget_count": by_kind.get("forget", 0),
        "by_role": by_role,
        "by_kind": by_kind,
        "users_estimated": len(persons) or len({r["session"] for r in records}),
        "first_score": scores[0] if scores else None,
        "last_score": scores[-1] if scores else None,
        "avg_score": round(sum(scores) / len(scores), 1) if scores else None,
        "score_gain": round(scores[-1] - scores[0], 1) if len(scores) >= 2 else None,
    }
