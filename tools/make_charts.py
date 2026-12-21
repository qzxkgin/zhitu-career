"""生成两张配图：改写前后对比图、函数调用流程图。

风格约定（按要求）：**只用线条，不使用彩色填充块**。
    改写前 = 虚线框，改写后 = 实线框；流程图用标准流程图符号，白底黑线。

用法：
    python tools/make_charts.py
    python tools/make_charts.py --out-dir 参赛材料
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("缺少 Pillow，请先执行：pip install pillow")
    raise SystemExit(1)

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = ROOT / "参赛材料"

INK = "#1A1A1A"        # 主线条与文字
SOFT = "#8A8A8A"       # 次要线条（改写前、分隔线）
FAINT = "#C8C8C8"      # 极浅分隔线
BG = "#FFFFFF"

BOLD = [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\simhei.ttf"]
REG = [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simsun.ttc"]
MONO = [r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\cour.ttf"]

_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(kind: str, size: int):
    key = (kind, size)
    if key in _cache:
        return _cache[key]
    paths = {"bold": BOLD, "reg": REG, "mono": MONO}[kind]
    chosen = next((p for p in paths if Path(p).exists()), None)
    f = ImageFont.truetype(chosen, size) if chosen else ImageFont.load_default()
    _cache[key] = f
    return f


def tw(draw, s: str, f) -> float:
    x0, _, x1, _ = draw.textbbox((0, 0), s, font=f)
    return x1 - x0


def text(draw, x, y, s, f, fill=INK, anchor="la"):
    draw.text((x, y), s, font=f, fill=fill, anchor=anchor)


def ctext(draw, cx, y, s, f, fill=INK):
    draw.text((cx, y), s, font=f, fill=fill, anchor="ma")


def dashed_rect(draw, x0, y0, x1, y1, dash=11, gap=7, width=2, color=SOFT):
    for a, b, y in ((x0, x1, y0), (x0, x1, y1)):
        x = a
        while x < b:
            draw.line((x, y, min(x + dash, b), y), fill=color, width=width)
            x += dash + gap
    for a, b, x in ((y0, y1, x0), (y0, y1, x1)):
        y = a
        while y < b:
            draw.line((x, y, x, min(y + dash, b)), fill=color, width=width)
            y += dash + gap


def arrow_down(draw, cx, y0, y1, color=INK, width=3):
    draw.line((cx, y0, cx, y1 - 13), fill=color, width=width)
    draw.polygon([(cx - 9, y1 - 14), (cx + 9, y1 - 14), (cx, y1)], fill=color)


def arrow_right(draw, x0, x1, cy, color=INK, width=3):
    draw.line((x0, cy, x1 - 13, cy), fill=color, width=width)
    draw.polygon([(x1 - 14, cy - 9), (x1 - 14, cy + 9), (x1, cy)], fill=color)


def arrow_left(draw, x0, x1, cy, color=INK, width=3):
    """从 x0 向左画到 x1。"""
    draw.line((x0, cy, x1 + 13, cy), fill=color, width=width)
    draw.polygon([(x1 + 14, cy - 9), (x1 + 14, cy + 9), (x1, cy)], fill=color)


# ---------------------------------------------------------------- 图一：对比图
def make_compare(out: Path) -> None:
    W, H = 1600, 1140
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    d.text((W / 2, 34), "简历诊断：改写前后对比", font=font("bold", 38),
           fill=INK, anchor="ma")
    d.text((W / 2, 92), "同一位同学（示例简历），按系统建议改写后复测同一岗位",
           font=font("reg", 19), fill=SOFT, anchor="ma")

    # 图例：虚线=改写前，实线=改写后
    dashed_rect(d, 470, 146, 540, 172, color=SOFT, width=2)
    text(d, 554, 149, "改写前", font("reg", 19), SOFT)
    d.rectangle((700, 146, 770, 172), outline=INK, width=2)
    text(d, 784, 149, "改写后", font("reg", 19), INK)

    BX0, BX1 = 300, 1300          # 条形区
    SPAN = BX1 - BX0
    rows = [
        ("量化成果", 3.1, 25.0, 25),
        ("动词强度", 5.7, 13.3, 20),
        ("结构完整", 16.0, 20.0, 20),
        ("岗位匹配", 17.3, 17.3, 20),
        ("简洁可读", 9.2, 15.0, 15),
    ]

    # 顶端百分比刻度
    ty = 200
    for i in range(5):
        x = BX0 + SPAN * i / 4
        d.line((x, ty, x, ty + 8), fill=FAINT, width=2)
        ctext(d, x, ty - 26, f"{i * 25}%", font("reg", 15), SOFT)

    y = 246
    ROW_H = 128
    for name, before, after, full in rows:
        d.text((70, y + 26), name, font=font("bold", 22), fill=INK)
        d.text((70, y + 58), f"满分 {full}", font=font("reg", 15), fill=SOFT)

        lb = SPAN * (before / full)
        la = SPAN * (after / full)
        dashed_rect(d, BX0, y + 18, BX0 + max(lb, 2), y + 44, color=SOFT, width=2)
        d.rectangle((BX0, y + 56, BX0 + max(la, 2), y + 82), outline=INK, width=2)

        text(d, BX1 + 30, y + 24, f"{before}", font("mono", 20), SOFT)
        text(d, BX1 + 120, y + 20, "→", font("reg", 22), INK)
        text(d, BX1 + 152, y + 24, f"{after}", font("mono", 20), INK)
        delta = round(after - before, 1)
        if delta > 0:
            text(d, BX1 + 30, y + 58, f"提升 +{delta}", font("reg", 16), SOFT)

        d.line((70, y + ROW_H - 12, W - 70, y + ROW_H - 12), fill=FAINT, width=1)
        y += ROW_H

    # 总分
    d.line((70, y + 4, W - 70, y + 4), fill=INK, width=2)
    d.text((70, y + 34), "总分", font=font("bold", 26), fill=INK)
    d.text((70, y + 72), "满分 100", font=font("reg", 15), fill=SOFT)
    dashed_rect(d, BX0, y + 28, BX0 + SPAN * 0.513, y + 60, color=SOFT, width=3)
    d.rectangle((BX0, y + 74, BX0 + SPAN * 0.906, y + 106), outline=INK, width=3)
    text(d, BX1 + 30, y + 36, "51.3", font("mono", 24), SOFT)
    text(d, BX1 + 130, y + 30, "→", font("reg", 26), INK)
    text(d, BX1 + 168, y + 36, "90.6", font("mono", 24), INK)
    text(d, BX1 + 30, y + 76, "提升 +39.3 分　评级：建议重写 → 可直接投递",
         font("reg", 17), SOFT)

    d.text((W / 2, H - 46),
           "数据来源：data/logs/trials.csv，由系统在每次诊断时自动写入，非事后统计",
           font=font("reg", 16), fill=SOFT, anchor="ma")

    img.save(out, "PNG")
    print(f"  已生成：{out}  （{img.width}×{img.height}）")


# ------------------------------------------------------------ 图二：函数流程图
def make_flow(out: Path) -> None:
    W, H = 1840, 1290
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    d.text((W / 2, 30), "一次简历诊断的函数调用流程", font=font("bold", 38),
           fill=INK, anchor="ma")
    d.text((W / 2, 86), "从用户提问到报告落盘的完整链路（以 full_workflow 为例）",
           font=font("reg", 19), fill=SOFT, anchor="ma")

    CY = 226          # 主流程中心线

    # 1 开始
    d.rounded_rectangle((60, CY - 46, 240, CY + 46), radius=22, outline=INK, width=3)
    ctext(d, 150, CY - 14, "用户提问", font("bold", 20))
    ctext(d, 150, CY + 14, "（简历诊断）", font("reg", 15), SOFT)
    arrow_right(d, 240, 300, CY)

    # 2 判断（菱形）
    dx, dy = 430, 74
    d.polygon([(dx - 130, CY), (dx, CY - dy), (dx + 130, CY), (dx, CY + dy)],
              fill=BG, outline=INK)
    ctext(d, dx, CY - 16, "Agent 判断", font("bold", 19))
    ctext(d, dx, CY + 12, "是否需要工具", font("reg", 16))
    arrow_right(d, dx + 130, 640, CY)
    text(d, 600, CY - 34, "是", font("reg", 17), INK)

    # 3 调用工具
    d.rectangle((640, CY - 52, 900, CY + 52), outline=INK, width=3)
    ctext(d, 770, CY - 20, "调用 MCP 工具", font("bold", 19))
    ctext(d, 770, CY + 10, "full_workflow", font("mono", 17), SOFT)
    arrow_right(d, 900, 980, CY)

    # 4 返回结果
    d.rectangle((980, CY - 52, 1240, CY + 52), outline=INK, width=3)
    ctext(d, 1110, CY - 20, "返回结构化结果", font("bold", 19))
    ctext(d, 1110, CY + 10, "Markdown 文本", font("reg", 16), SOFT)
    arrow_right(d, 1240, 1320, CY)

    # 5 组织回答
    d.rectangle((1320, CY - 52, 1580, CY + 52), outline=INK, width=3)
    ctext(d, 1450, CY - 20, "Agent 组织回答", font("bold", 19))
    ctext(d, 1450, CY + 10, "逐字转述分数", font("reg", 16), SOFT)
    arrow_right(d, 1580, 1660, CY)

    # 6 结束
    d.rounded_rectangle((1660, CY - 46, 1800, CY + 46), radius=22, outline=INK, width=3)
    ctext(d, 1730, CY - 10, "交付", font("bold", 20))
    ctext(d, 1730, CY + 18, "用户", font("reg", 16), SOFT)

    # 否分支
    arrow_down(d, dx, CY + dy, 340)
    d.rectangle((280, 340, 580, 410), outline=SOFT, width=2)
    ctext(d, 430, 356, "不调用工具，直接回答", font("reg", 17), SOFT)
    ctext(d, 430, 382, "人设铁律：评分场合必须调用工具", font("reg", 15), SOFT)

    # 内部函数调用链
    FX0, FX1 = 420, 1420
    FY0, FY1 = 470, 1210
    d.rectangle((FX0, FY0, FX1, FY1), outline=INK, width=3)
    d.text((FX0 + 26, FY0 + 18), "full_workflow 内部函数调用链",
           font=font("bold", 23), fill=INK)
    d.text((FX0 + 26, FY0 + 52), "全部在本机执行，简历原文不出机器",
           font=font("reg", 16), fill=SOFT)

    steps = [
        ("_load_resume()", "读取简历文件（支持 txt / md / pdf）"),
        ("mask_pii()", "本地脱敏：手机号 / 邮箱 / 身份证号 / 长数字串"),
        ("diagnose.analyze()", "五维规则评分：量化 25 ・ 动词 20 ・ 结构 20 ・ 岗位 20 ・ 可读 15"),
        ("min(score_rate)", "定位得分率最低的维度，作为优先改进项"),
        ("knowledge.search()", "检索该维度对应的写作规范（本地知识库 23 个片段）"),
        ("report.save()", "落盘 Markdown 报告，同时写入运行日志"),
    ]
    bx0, bx1 = FX0 + 60, FX1 - 60
    by = FY0 + 96
    bh = 84
    gap = 24
    for i, (fn, desc) in enumerate(steps):
        d.rectangle((bx0, by, bx1, by + bh), outline=INK, width=2)
        f = font("mono", 19)
        text(d, bx0 + 22, by + 12, fn, f, INK)
        d.line((bx0 + 22, by + 44, bx1 - 22, by + 44), fill=FAINT, width=1)
        text(d, bx0 + 22, by + 52, desc, font("reg", 16), SOFT)
        if i < len(steps) - 1:
            arrow_down(d, (bx0 + bx1) / 2, by + bh, by + bh + gap)
        by += bh + gap

    img.save(out, "PNG")
    print(f"  已生成：{out}  （{img.width}×{img.height}）")


def main() -> int:
    ap = argparse.ArgumentParser(description="生成对比图与流程图（线条风格）")
    ap.add_argument("--out-dir", default=str(DEFAULT_DIR))
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    print("生成线条风格配图：")
    make_compare(out_dir / "对比图.png")
    make_flow(out_dir / "函数流程图.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
