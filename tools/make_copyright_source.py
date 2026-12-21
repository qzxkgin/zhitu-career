"""生成软件著作权登记用的源代码文档。

规范要点（中国版权保护中心）：
    · 源程序超过 60 页时，提交前 30 页与后 30 页（共 60 页）
    · 每页不少于 50 行（最后一页除外）
    · 页眉需含软件名称与版本号，并标注页码
    · 采用等宽字体，A4 幅面

用法：
    python tools/make_copyright_source.py
    python tools/make_copyright_source.py --front 30 --back 30
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

from docx import Document  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK  # noqa: E402
from docx.oxml import OxmlElement  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Cm, Pt, RGBColor  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SOFT_NAME = "职途智伴简历诊断与模拟面试智能体软件"
SOFT_VER = "V1.0"
LINES_PER_PAGE = 50
MAX_CHARS = 112          # 超出则截断，避免折行破坏「每页 50 行」

# 按程序逻辑顺序排列：配置 → 解析 → 核心引擎 → 服务 → 入口 → 前端 → 工具 → 测试
ORDER = [
    "src/__init__.py", "src/config.py", "src/resume_parser.py",
    "src/diagnose.py", "src/knowledge.py", "src/memory.py",
    "src/interview.py", "src/llm.py", "src/report.py", "src/usage_log.py",
    "mcp_server.py", "mcp_http_server.py",
    "run_cli.py", "run_web.py",
    "web/index.html",
    "tools/trial_compare.py", "tools/summarize_trials.py",
    "tools/batch_diagnose.py", "tools/batch_pair.py",
    "tools/baseline_tables.py", "tools/pair_tables.py",
    "tools/make_architecture.py", "tools/make_charts.py",
    "tools/make_trial_chart.py", "tools/md_to_docx.py", "tools/preflight.py",
    "tests/test_mcp.py", "tests/test_http.py",
]


def set_header(section, left_text: str) -> None:
    """页眉：左侧软件名与版本，右侧页码。"""
    header = section.header
    p = header.paragraphs[0]
    p.text = ""
    # 制表位让页码靠右
    p.paragraph_format.tab_stops.add_tab_stop(Cm(15.0), WD_ALIGN_PARAGRAPH.RIGHT)
    run = p.add_run(f"{left_text}\t第 ")
    run.font.size = Pt(9)
    run.font.name = "宋体"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    # PAGE 域
    r = p.add_run()
    r.font.size = Pt(9)
    f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin")
    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = "PAGE"
    f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "end")
    r._r.append(f1); r._r.append(it); r._r.append(f2)

    run2 = p.add_run(" 页")
    run2.font.size = Pt(9)
    run2.font.name = "宋体"
    run2._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")


def add_code_line(doc: Document, text: str, first_of_page: bool = False):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.line_spacing = Pt(13.6)          # 固定行距，配合 50 行/页
    if first_of_page:
        pf.page_break_before = True
    run = p.add_run(text if text else " ")
    run.font.name = "Consolas"
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0, 0, 0)
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    return p


def collect_lines() -> tuple[list[str], list[str]]:
    """返回 (行列表, 文件清单)。"""
    lines: list[str] = []
    used: list[str] = []
    for rel in ORDER:
        f = ROOT / rel
        if not f.exists():
            continue
        used.append(rel)
        lines.append(f"/* ===== 文件：{rel} =====" + " " * 20 + "*/")
        lines.append("")
        for raw in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            if len(raw) > MAX_CHARS:
                raw = raw[: MAX_CHARS - 3] + "..."
            lines.append(raw.rstrip())
        lines.append("")
    return lines, used


def main() -> int:
    ap = argparse.ArgumentParser(description="生成软著源代码文档")
    ap.add_argument("--out", default="软著材料/01_源代码文档.docx")
    ap.add_argument("--front", type=int, default=30, help="前 N 页")
    ap.add_argument("--back", type=int, default=30, help="后 N 页")
    args = ap.parse_args()

    lines, used = collect_lines()
    total_pages = (len(lines) + LINES_PER_PAGE - 1) // LINES_PER_PAGE

    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.top_margin = Cm(2.54); sec.bottom_margin = Cm(2.3)
    sec.left_margin = Cm(3.0); sec.right_margin = Cm(3.0)
    set_header(sec, f"{SOFT_NAME} {SOFT_VER}")

    front_n = min(args.front, total_pages)
    back_n = min(args.back, max(0, total_pages - front_n))

    # 前 N 页
    emitted = 0
    for i, line in enumerate(lines):
        if emitted >= front_n * LINES_PER_PAGE:
            break
        add_code_line(doc, line, first_of_page=(emitted % LINES_PER_PAGE == 0 and emitted > 0))
        emitted += 1

    # 中间省略说明
    if total_pages > front_n + back_n:
        skipped = total_pages - front_n - back_n
        p = doc.add_paragraph()
        p.paragraph_format.page_break_before = True
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(f"\n\n（此处省略源程序中间部分，共 {skipped} 页，约 {skipped * LINES_PER_PAGE} 行。）\n\n"
                      f"按《计算机软件著作权登记办法》要求，源程序超过 60 页时提交前 30 页与后 30 页，"
                      f"本软件源程序合计约 {total_pages} 页。\n")
        r.font.size = Pt(10.5)
        r.font.name = "宋体"
        r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    # 后 N 页
    tail = lines[-(back_n * LINES_PER_PAGE):] if back_n else []
    for i, line in enumerate(tail):
        add_code_line(doc, line, first_of_page=(i % LINES_PER_PAGE == 0))

    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))

    print(f"已生成：{out}")
    print(f"  收录文件：{len(used)} 个")
    print(f"  源程序总行数：{len(lines)} 行　约 {total_pages} 页（每页 {LINES_PER_PAGE} 行）")
    print(f"  提交页数：前 {front_n} 页 + 后 {back_n} 页，中间省略 {total_pages - front_n - back_n} 页")
    print(f"  页眉：{SOFT_NAME} {SOFT_VER}　第 X 页")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
