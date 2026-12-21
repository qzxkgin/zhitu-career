"""简历解析与隐私脱敏。
支持 txt / md / pdf
脱敏模块对应《"人工智能+教育"行动计划》第（十六）条"安全屏障"，
"""
from __future__ import annotations

import base64
import re
import sys
import tempfile
from pathlib import Path

SKILL_LIBS = Path.home() / ".dsh" / "skills" / "pdf-toolbox" / "scripts" / "libs"

PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
IDCARD_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
BANK_RE = re.compile(r"(?<!\d)\d{16,19}(?!\d)")


def _import_pypdf():
    try:
        import pypdf  # type: ignore

        return pypdf
    except ImportError:
        pass
    if SKILL_LIBS.exists():
        sys.path.insert(0, str(SKILL_LIBS))
    try:
        import pypdf  # type: ignore

        return pypdf
    except ImportError:
        return None


def read_pdf(path: Path) -> str:
    pypdf = _import_pypdf()
    if pypdf is None:
        raise RuntimeError(
            "未找到 pypdf，无法解析 PDF。请改用 txt/md，"
            "或安装 pdf-toolbox 技能后重试。"
        )
    reader = pypdf.PdfReader(str(path))
    pages = [(p.extract_text() or "") for p in reader.pages]
    return "\n".join(pages)


def read_text_file(path: Path) -> str:
    for enc in ("utf-8", "utf-8-sig", "gbk", "latin-1"):
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return path.read_bytes().decode("utf-8", errors="ignore")


def read_resume(path: str | Path) -> str:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"简历文件不存在：{p}")
    if p.suffix.lower() == ".pdf":
        return read_pdf(p)
    return read_text_file(p)


def read_resume_bytes(data: bytes, filename: str = "resume.pdf") -> str:
    """供 Web 上传使用。"""
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(data)
            tmp_path = Path(tmp.name)
        try:
            return read_pdf(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)
    for enc in ("utf-8", "utf-8-sig", "gbk", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


def read_resume_base64(b64: str, filename: str = "resume.pdf") -> str:
    return read_resume_bytes(base64.b64decode(b64), filename)


def mask_pii(text: str) -> str:
    """脱敏：手机号、邮箱、身份证号、银行卡号。"""
    text = PHONE_RE.sub(lambda m: m.group()[:3] + "****" + m.group()[-4:], text)
    text = EMAIL_RE.sub(lambda m: m.group()[0] + "***@" + m.group().split("@")[1], text)
    text = IDCARD_RE.sub(lambda m: m.group()[:6] + "********" + m.group()[-4:], text)
    text = BANK_RE.sub(lambda m: m.group()[:4] + "********" + m.group()[-4:], text)
    return text


def pii_report(text: str) -> dict:
    """统计命中数量，用于在界面上展示"已自动脱敏 N 处"。"""
    hits = {
        "手机号": len(PHONE_RE.findall(text)),
        "邮箱": len(EMAIL_RE.findall(text)),
        "身份证号": len(IDCARD_RE.findall(text)),
        "银行卡号": len(BANK_RE.findall(text)),
    }
    return {"detail": hits, "total": sum(hits.values())}
