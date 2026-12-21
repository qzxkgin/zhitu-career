"""角色隔离记忆：不同角色写入独立分区，彼此不可见，并支持按需遗忘。

来自"AI+产业"赛道的企业级命题思想，在这里用于解决一个真实痛点：模拟面试官、求职学生、复盘导师三种角色共用一个大模型时，记忆会混乱、隐私会泄露。

设计：
- 每个角色一个 JSON 分片：data/memory/<role>.json
- 读取时只能读自己角色的分片，物理隔离而非仅提示词隔离
- forget() 支持按角色、按 key 精确删除，删除行为会写审计日志
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from . import config
from .usage_log import log_event

VALID_ROLES = ("student", "interviewer", "mentor", "selfcheck")


def _path(role: str):
    if role not in VALID_ROLES:
        raise ValueError(f"未定义的角色：{role}")
    return config.MEMORY_DIR / f"{role}.json"


def _load(role: str) -> dict[str, Any]:
    p = _path(role)
    if not p.exists():
        return {"role": role, "updated": None, "entries": {}}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"role": role, "updated": None, "entries": {}}


def _save(role: str, store: dict[str, Any]) -> None:
    store["updated"] = datetime.now().isoformat(timespec="seconds")
    _path(role).write_text(
        json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def remember(role: str, key: str, value: Any) -> None:
    store = _load(role)
    store["entries"][key] = {
        "value": value,
        "ts": datetime.now().isoformat(timespec="seconds"),
    }
    _save(role, store)


def recall(role: str, key: str | None = None) -> Any:
    """key 为空时返回该角色的全部记忆。只能访问自己角色的分片。"""
    store = _load(role)
    if key is None:
        return store["entries"]
    entry = store["entries"].get(key)
    return entry["value"] if entry else None


def forget(role: str, key: str | None = None) -> int:
    """按需遗忘：key 为空表示清空该角色全部记忆。返回删除条数。"""
    store = _load(role)
    if key is None:
        removed = len(store["entries"])
        store["entries"] = {}
    else:
        removed = 1 if key in store["entries"] else 0
        store["entries"].pop(key, None)
    _save(role, store)
    log_event("forget", role, {"key": key or "*", "removed": removed})
    return removed


def roles() -> list[str]:
    return list(VALID_ROLES)


def dump_all() -> dict[str, int]:
    return {r: len(_load(r)["entries"]) for r in VALID_ROLES}
