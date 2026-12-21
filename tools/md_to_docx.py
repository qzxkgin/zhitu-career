"""把项目里的 Markdown 文档转成 Word（.docx），便于填写内容与导出 PDF 提交。

用法：
    python tools/md_to_docx.py                       # 默认转换《作品介绍文档-模板.md》
    python tools/md_to_docx.py --src 参赛材料/扣子智能体搭建说明.md
    python tools/md_to_docx.py --src a.md --dst b.docx

支持的 Markdown 语法：
    标题（# 到 ####）、段落、**粗体**、*斜体*、`行内代码`、
    无序列表（- 或 *）、有序列表（1.）、引用（>）、代码块（```）、表格（| |）

不支持的：图片、脚注、HTML 标签。图片请在 Word 里手动插入（架构图与界面截图）。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

try:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor, Cm
except ImportError:
    print("缺少 python-docx，请先执行：pip install python-docx")
    raise SystemExit(1)

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SRC = ROOT / "参赛材料" / "作品介绍文档-模板.md"
DEFAULT_DST = ROOT / "参赛材料" / "作品介绍文档.docx"

CN_FONT = "微软雅黑"
MONO_FONT = "Consolas"
BODY_SIZE = Pt(10.5)

INLINE_RE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`)")


def add_runs(paragraph, text: str, base_bold: bool = False) -> None:
    """把 **粗体** 与 `行内代码` 解析成 docx 的 run。"""
    for part in INLINE_RE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            run = paragraph.add_run(part[2:-2])
            run.bold = True
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            run = paragraph.add_run(part[1:-1])
            run.font.name = MONO_FONT
            run.font.size = Pt(9.5)
            run.font.color.rgb = RGBColor(0xB0, 0x30, 0x30)
        else:
            run = paragraph.add_run(part)
        if base_bold:
            run.bold = True


def style_document(doc: Document) -> None:
    normal = doc.styles["Normal"]
    normal.font.name = CN_FONT
    normal.font.size = BODY_SIZE
    # 中文字体必须额外设置 eastAsia，否则会回退成默认字体
    rpr = normal.element.get_or_add_rPr()
    rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:eastAsia"), CN_FONT)
    for i in range(1, 5):
        try:
            h = doc.styles[f"Heading {i}"]
            h.font.name = CN_FONT
            h.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
            h.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), CN_FONT)
        except KeyError:
            continue


def split_table_row(line: str) -> list[str]:
    cells = line.strip().strip("|").split("|")
    return [c.strip() for c in cells]


def is_table_separator(line: str) -> bool:
    return bool(re.fullmatch(r"\|[\s:|-]+\|", line.strip()))


def flush_table(doc: Document, rows: list[list[str]]) -> None:
    if not rows:
        return
    cols = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=cols)
    table.style = "Table Grid"
    for i, row in enumerate(rows):
        for j in range(cols):
            cell = table.cell(i, j)
            cell.text = ""
            para = cell.paragraphs[0]
            add_runs(para, row[j] if j < len(row) else "", base_bold=(i == 0))
            para.paragraph_format.space_after = Pt(2)
    doc.add_paragraph()


def convert(src: Path, dst: Path) -> dict:
    lines = src.read_text(encoding="utf-8").splitlines()
    doc = Document()
    style_document(doc)

    table_buf: list[list[str]] = []
    code_buf: list[str] = []
    in_code = False
    stats = {"h": 0, "p": 0, "table": 0, "code": 0, "list": 0, "quote": 0}

    def flush_code() -> None:
        nonlocal code_buf
        if code_buf:
            for raw in code_buf:
                para = doc.add_paragraph()
                para.paragraph_format.space_after = Pt(0)
                para.paragraph_format.line_spacing = 1.0
                run = para.add_run(raw if raw else " ")
                run.font.name = MONO_FONT
                run.font.size = Pt(9)
            doc.add_paragraph()
            stats["code"] += 1
            code_buf = []

    for line in lines:
        stripped = line.strip()

        if stripped.startswith("```"):
            if in_code:
                flush_code()
                in_code = False
            else:
                if table_buf:
                    flush_table(doc, table_buf)
                    table_buf = []
                in_code = True
            continue

        if in_code:
            code_buf.append(line.rstrip())
            continue

        if stripped.startswith("|") and stripped.endswith("|"):
            if is_table_separator(stripped):
                continue
            table_buf.append(split_table_row(stripped))
            continue
        elif table_buf:
            flush_table(doc, table_buf)
            stats["table"] += 1
            table_buf = []

        if not stripped:
            continue

        if stripped.startswith("#"):
            level = len(stripped) - len(stripped.lstrip("#"))
            text = stripped[level:].strip()
            level = min(max(level, 1), 4)
            doc.add_heading(text, level=level)
            stats["h"] += 1
            continue

        if stripped.startswith("---") and set(stripped) <= {"-", " "}:
            doc.add_paragraph()
            continue

        if stripped.startswith(">"):
            para = doc.add_paragraph()
            para.paragraph_format.left_indent = Pt(18)
            add_runs(para, stripped.lstrip("> ").strip())
            for run in para.runs:
                run.italic = True
            stats["quote"] += 1
            continue

        m_ul = re.match(r"^[-*+]\s+(.*)$", stripped)
        m_ol = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if m_ul:
            content = m_ul.group(1)
            if content.startswith("[ ]"):
                content = "☐ " + content[3:].strip()
                para = doc.add_paragraph()
                add_runs(para, content)
            else:
                para = doc.add_paragraph(style="List Bullet")
                add_runs(para, content)
            stats["list"] += 1
            continue
        if m_ol:
            # 不用 Word 的 List Number 样式：它的编号跨节连续，
            # 会让后面的清单接着上一个列表的序号排。这里手动写编号，
            # 保证每个有序列表都从 1 开始。
            para = doc.add_paragraph()
            para.paragraph_format.left_indent = Cm(0.74)
            add_runs(para, f"{m_ol.group(1)}. {m_ol.group(2)}")
            stats["list"] += 1
            continue

        para = doc.add_paragraph()
        add_runs(para, stripped)
        stats["p"] += 1

    if table_buf:
        flush_table(doc, table_buf)
        stats["table"] += 1
    if in_code:
        flush_code()

    dst.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(dst))
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description="Markdown 转 Word")
    ap.add_argument("--src", default=str(DEFAULT_SRC), help="源 Markdown 文件")
    ap.add_argument("--dst", default="", help="输出 docx 路径，默认与源文件同名")
    args = ap.parse_args()

    src = Path(args.src)
    if not src.is_absolute():
        src = ROOT / src
    if not src.exists():
        print(f"源文件不存在：{src}")
        return 1

    dst = Path(args.dst) if args.dst else src.with_suffix(".docx")
    if not dst.is_absolute():
        dst = ROOT / dst

    stats = convert(src, dst)
    print(f"已生成：{dst}")
    print(f"  标题 {stats['h']} 个｜段落 {stats['p']} 段｜表格 {stats['table']} 个｜"
          f"代码块 {stats['code']} 个｜列表 {stats['list']} 项｜引用 {stats['quote']} 处")

    # 回读校验，确认文件真的能用
    check = Document(str(dst))
    print(f"  回读校验：段落 {len(check.paragraphs)} 个，表格 {len(check.tables)} 个")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
