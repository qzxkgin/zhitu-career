"""本地知识库检索
设计取舍：
1. 不引入向量数据库与嵌入模型，保证零安装、离线可用、结果可审计——直接打开 knowledge/ 目录下的 Markdown 看检索源，不存在黑盒；
2. 知识文档规模是几十篇短文，采用"中文二元切分 + 词项加权 + 标题命中加权"已足够；
3. 简历相关检索若走云端嵌入接口，会把用户信息带出本机，与作品"原文不出机器"的隐私设计直接冲突，因此坚持本地检索"""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

from . import config

KNOWLEDGE_DIR = config.ROOT / "knowledge"
_CACHE: list[dict[str, Any]] | None = None

_ZH = re.compile(r"[\u4e00-\u9fff]+")
_EN = re.compile(r"[a-z0-9_+#.]{2,}")


def _terms(text: str) -> set[str]:
    """中文按二元切分，英文与数字按词切分。"""
    lowered = text.lower()
    tokens: set[str] = set(_EN.findall(lowered))
    for seg in _ZH.findall(lowered):
        if len(seg) == 1:
            tokens.add(seg)
        for i in range(len(seg) - 1):
            tokens.add(seg[i:i + 2])
    return tokens


def _split_document(path: Path) -> list[dict[str, Any]]:
    """按二级标题把一篇文档切成若干片段。"""
    chunks: list[dict[str, Any]] = []
    title = path.stem
    buf: list[str] = []

    def flush() -> None:
        text = "\n".join(buf).strip()
        if text:
            chunks.append({
                "source": path.name,
                "title": title,
                "text": text,
            })

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if line.startswith("## "):
            flush()
            title = line[3:].strip()
            buf = []
        elif line.startswith("# "):
            continue
        else:
            buf.append(line)
    flush()
    return chunks


def load_chunks(reload: bool = False) -> list[dict[str, Any]]:
    global _CACHE
    if _CACHE is not None and not reload:
        return _CACHE
    chunks: list[dict[str, Any]] = []
    if KNOWLEDGE_DIR.exists():
        for path in sorted(KNOWLEDGE_DIR.glob("*.md")):
            chunks.extend(_split_document(path))
    _CACHE = chunks
    return chunks


def stats() -> dict[str, Any]:
    chunks = load_chunks()
    files = sorted({c["source"] for c in chunks})
    return {"documents": len(files), "chunks": len(chunks), "files": files}


def search(query: str, top_k: int = 3) -> list[dict[str, Any]]:
    """返回按相关度排序的知识片段。"""
    q = _terms(query)
    if not q:
        return []

    scored: list[tuple[float, dict[str, Any]]] = []
    for chunk in load_chunks():
        body = _terms(chunk["title"] + " " + chunk["text"])
        title = _terms(chunk["title"])
        hit = q & body
        if not hit:
            continue
        score = len(hit) / math.sqrt(len(q))
        score += 0.8 * len(q & title)        # 标题命中额外加权
        scored.append((score, chunk))

    scored.sort(key=lambda item: -item[0])
    out: list[dict[str, Any]] = []
    for score, chunk in scored[:max(1, top_k)]:
        out.append({**chunk, "score": round(score, 3)})
    return out


def format_search(query: str, top_k: int = 3) -> str:
    """把检索结果格式化成 Markdown，供 MCP 工具直接返回给模型。"""
    hits = search(query, top_k=top_k)
    if not hits:
        info = stats()
        return (
            f"知识库未命中与「{query}」相关的内容。\n"
            f"当前知识库共 {info['documents']} 篇文档、{info['chunks']} 个知识片段，"
            f"可在 knowledge/ 目录下自行增补 Markdown 文件。"
        )
    lines = [f"# 知识库检索结果（查询：{query}）", ""]
    for i, hit in enumerate(hits, 1):
        lines.append(f"## {i}. {hit['title']}　（来源：{hit['source']}，相关度 {hit['score']}）")
        lines.append("")
        lines.append(hit["text"].strip())
        lines.append("")
    return "\n".join(lines)
