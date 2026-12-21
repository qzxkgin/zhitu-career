"""生成《职途智伴》系统架构图（PNG），可直接插入作品文档与演示视频。

用法：
    python tools/make_architecture.py
    python tools/make_architecture.py --out 参赛材料/架构图.png

依赖 Pillow（DSH 自带解释器已内置；系统 Python 需 pip install pillow）。
字体优先使用 Windows 自带的微软雅黑，找不到则回退黑体、宋体。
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
DEFAULT_OUT = ROOT / "参赛材料" / "架构图.png"

W, H = 1800, 1330
BG = "#FFFFFF"

C_TITLE = "#12304F"
C_SUB = "#5A6B7C"
C_INK = "#1F2937"
C_LINE = "#C9D6E4"

LAYER1_FILL, LAYER1_EDGE = "#EAF1FB", "#3B77D6"     # 接入层：蓝
LAYER2_FILL, LAYER2_EDGE = "#E9F6EE", "#2E9E5B"     # 能力层：绿
LAYER3_FILL, LAYER3_EDGE = "#FDF4E3", "#D79A21"     # 内核层：黄
CARD_BG = "#FFFFFF"
FOOT_FILL = "#F3F6FA"

BOLD_CANDIDATES = [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\simhei.ttf"]
REG_CANDIDATES = [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simsun.ttc"]
MONO_CANDIDATES = [r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\cour.ttf"]

_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(kind: str, size: int):
    key = (kind, size)
    if key in _cache:
        return _cache[key]
    paths = {"bold": BOLD_CANDIDATES, "reg": REG_CANDIDATES, "mono": MONO_CANDIDATES}[kind]
    chosen = None
    for p in paths:
        if Path(p).exists():
            chosen = p
            break
    f = ImageFont.truetype(chosen, size) if chosen else ImageFont.load_default()
    _cache[key] = f
    return f


def text_w(draw: ImageDraw.ImageDraw, s: str, f) -> float:
    x0, _, x1, _ = draw.textbbox((0, 0), s, font=f)
    return x1 - x0


def center_text(draw, cx: float, y: float, s: str, f, fill=C_INK) -> None:
    draw.text((cx - text_w(draw, s, f) / 2, y), s, font=f, fill=fill)


def card(draw, x0, y0, x1, y1, title, lines, edge, title_size=21, body_size=16,
         mono_idx: tuple[int, ...] = ()) -> None:
    draw.rounded_rectangle((x0, y0, x1, y1), radius=13, fill=CARD_BG,
                           outline=edge, width=2)
    cx = (x0 + x1) / 2
    y = y0 + 16
    center_text(draw, cx, y, title, font("bold", title_size), C_TITLE)
    y += title_size + 12
    for i, line in enumerate(lines):
        f = font("mono", body_size - 1) if i in mono_idx else font("reg", body_size)
        center_text(draw, cx, y, line, f, C_INK)
        y += body_size + 7


def arrow(draw, cx, y0, y1, label="") -> None:
    draw.line((cx, y0, cx, y1 - 14), fill=C_LINE, width=3)
    draw.polygon([(cx - 9, y1 - 15), (cx + 9, y1 - 15), (cx, y1)], fill=C_LINE)
    if label:
        f = font("reg", 18)
        tw = text_w(draw, label, f)
        draw.rounded_rectangle((cx - tw / 2 - 16, (y0 + y1) / 2 - 16,
                                cx + tw / 2 + 16, (y0 + y1) / 2 + 16),
                               radius=8, fill="#FFFFFF", outline=C_LINE, width=1)
        center_text(draw, cx, (y0 + y1) / 2 - 12, label, f, C_SUB)


def main() -> int:
    ap = argparse.ArgumentParser(description="生成系统架构图")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # ---------------- 标题 ----------------
    center_text(d, W / 2, 34, "职途智伴 · 系统架构", font("bold", 42), C_TITLE)
    center_text(d, W / 2, 92,
                "面向大学生就业能力提升的智能体　｜　三层解耦 · 一套内核支持多端接入",
                font("reg", 20), C_SUB)
    d.line((80, 132, W - 80, 132), fill=C_LINE, width=2)

    # ---------------- 接入层 ----------------
    d.rounded_rectangle((80, 152, W - 80, 388), radius=16, fill=LAYER1_FILL,
                        outline=LAYER1_EDGE, width=3)
    d.text((112, 170), "接入层　三种入口，可任选或并存", font=font("bold", 25), fill=C_TITLE)
    cw, gap = 500, 30
    for i, (title, lines) in enumerate([
        ("桌面客户端｜TeleAgent", ["stdio · 进程间管道", "数据不经过网络，不出本机"]),
        ("云端平台｜扣子 Coze", ["Streamable HTTP · 令牌鉴权", "HTTPS 经内网穿透，跨端复用"]),
        ("本地网页界面", ["浏览器直连回环地址", "无需联网即可使用"]),
    ]):
        x0 = 120 + i * (cw + gap)
        card(d, x0, 226, x0 + cw, 356, title, lines, LAYER1_EDGE, 22, 17)

    arrow(d, W / 2, 388, 452, "MCP 协议（JSON-RPC 2.0）· 双传输层共用同一套工具内核")

    # ---------------- 能力层 ----------------
    d.rounded_rectangle((80, 462, W - 80, 792), radius=16, fill=LAYER2_FILL,
                        outline=LAYER2_EDGE, width=3)
    d.text((112, 480), "能力层　自研 MCP 服务 · 9 个工具", font=font("bold", 25), fill=C_TITLE)
    cw2, gap2 = 296, 20
    tools = [
        ("诊断", ["diagnose_resume", "full_workflow"], (0, 1)),
        ("面试", ["interview_start", "interview_answer", "interview_review"], (0, 1, 2)),
        ("记忆", ["memory_status", "memory_forget"], (0, 1)),
        ("知识库", ["search_knowledge"], (0,)),
        ("数据", ["usage_stats"], (0,)),
    ]
    for i, (title, lines, mono_idx) in enumerate(tools):
        x0 = 120 + i * (cw2 + gap2)
        card(d, x0, 540, x0 + cw2, 768, title, lines, LAYER2_EDGE, 22, 16, mono_idx)

    arrow(d, W / 2, 792, 856, "本地函数调用")

    # ---------------- 内核层 ----------------
    d.rounded_rectangle((80, 866, W - 80, 1196), radius=16, fill=LAYER3_FILL,
                        outline=LAYER3_EDGE, width=3)
    d.text((112, 884), "内核层　全部在本机执行，简历原文不出机器",
           font=font("bold", 25), fill=C_TITLE)
    core = [
        ("规则评分引擎", ["五维评分", "量化 25 / 动词 20", "结构 20 / 岗位 20", "可读 15"]),
        ("本地知识库", ["4 篇 Markdown", "23 个知识片段", "中文二元切分检索", "可离线可审计"]),
        ("角色隔离记忆", ["四个独立分片", "student / interviewer", "mentor / selfcheck", "支持按需遗忘"]),
        ("隐私脱敏", ["手机号 · 邮箱", "身份证号 · 长数字", "进入分析前掩码", "原文不出本机"]),
        ("运行日志", ["逐条 JSONL 追加", "诊断 / 面试 / 遗忘", "统计可追溯", "非事后统计"]),
    ]
    for i, (title, lines) in enumerate(core):
        x0 = 120 + i * (cw2 + gap2)
        card(d, x0, 944, x0 + cw2, 1172, title, lines, LAYER3_EDGE, 22, 16)

    # ---------------- 底部说明 ----------------
    d.rounded_rectangle((80, 1224, W - 80, 1290), radius=12, fill=FOOT_FILL,
                        outline=C_LINE, width=2)
    center_text(d, W / 2, 1240,
                "评分由确定性规则引擎计算，大模型仅负责生成建议文字；"
                "同一份简历多次运行分数完全一致（示例简历恒为 51.3 分）",
                font("reg", 19), C_SUB)

    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "PNG")
    print(f"已生成：{out}")
    print(f"  尺寸：{img.width} × {img.height}　文件大小：{out.stat().st_size / 1024:.1f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
