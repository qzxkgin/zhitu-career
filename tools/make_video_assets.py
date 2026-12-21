"""生成演示视频需要的两张屏幕素材：封面页与用户证言图。

输出 1920×1080，可直接全屏播放。
风格与参赛材料中的其他配图保持一致（白底、深色线条、无彩色色块）。

用法：
    python tools/make_video_assets.py
    python tools/make_video_assets.py --name 张三 --contact "zhangsan@nwafu.edu.cn"
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from PIL import Image, ImageDraw  # noqa: E402
import make_charts as mc  # noqa: E402

W, H = 1920, 1080

TESTIMONY = [
    ("我做的事情一件没多、一件没少，只是把「我参与了」改成了「我做了什么」。",
     "计算机科学与技术 · 大三 · 罗同学", "70.6 → 89.2 分"),
    ("工具没有替我编一个「处理了 500 份问卷」这样的数据出来。这个态度我反而更放心。",
     "电子商务 · 大二 · 卢同学", "12.0 → 46.8 分"),
    ("简历里不出现岗位名称，筛选系统根本不知道我要投什么岗位。",
     "软件工程 · 大四 · 李同学", "90.3 → 93.4 分"),
]


def centered(d, cx, y, text, font, fill=mc.INK):
    mc.ctext(d, cx, y, text, font, fill)


def make_cover(out: Path, name: str, contact: str) -> None:
    img = Image.new("RGB", (W, H), mc.BG)
    d = ImageDraw.Draw(img)

    # 顶部与底部的横线，简洁的版式
    d.line((150, 120, W - 150, 120), fill=mc.FAINT, width=2)
    d.line((150, H - 120, W - 150, H - 120), fill=mc.FAINT, width=2)

    centered(d, W / 2, 250, "职途智伴", mc.font("bold", 96), mc.INK)
    centered(d, W / 2, 380, "面向大学生就业能力提升的智能体", mc.font("reg", 40), mc.SOFT)

    d.line((W / 2 - 120, 470, W / 2 + 120, 470), fill=mc.INK, width=3)

    centered(d, W / 2, 520, "赛道二 · 大学生 OPC 创新创业 AI agent", mc.font("reg", 32), mc.INK)

    centered(d, W / 2, 680, "汇报人：" + (name or "（姓名）"), mc.font("bold", 36), mc.INK)
    centered(d, W / 2, 745, "西北农林科技大学", mc.font("reg", 32), mc.INK)
    if contact:
        centered(d, W / 2, 800, contact, mc.font("reg", 24), mc.SOFT)

    centered(d, W / 2, H - 190, "2026 年 10 月", mc.font("reg", 26), mc.SOFT)
    img.save(out, "PNG")
    print(f"  已生成：{out.name}　（{W}×{H}）")


def make_testimony(out: Path) -> None:
    img = Image.new("RGB", (W, H), mc.BG)
    d = ImageDraw.Draw(img)

    centered(d, W / 2, 70, "用 户 反 馈", mc.font("bold", 62), mc.INK)
    centered(d, W / 2, 155, "30 位同学完成「诊断—改写—复测」全流程，以下为部分反馈（经本人同意引用）",
             mc.font("reg", 26), mc.SOFT)
    d.line((200, 215, W - 200, 215), fill=mc.FAINT, width=2)

    y = 275
    for quote, who, score in TESTIMONY:
        # 引号装饰
        d.text((200, y - 18), "“", font=mc.font("bold", 70), fill=mc.FAINT)
        centered(d, W / 2, y + 20, quote, mc.font("bold", 34), mc.INK)
        centered(d, W / 2, y + 92, f"—— {who}　｜　{score}", mc.font("reg", 26), mc.SOFT)
        y += 250

    d.line((200, H - 130, W - 200, H - 130), fill=mc.FAINT, width=2)
    centered(d, W / 2, H - 105, "三条分数均可在随附的 trials.csv 中逐条核对",
             mc.font("reg", 24), mc.SOFT)
    img.save(out, "PNG")
    print(f"  已生成：{out.name}　（{W}×{H}）")


def main() -> int:
    ap = argparse.ArgumentParser(description="生成视频素材图")
    ap.add_argument("--out-dir", default="参赛材料")
    ap.add_argument("--name", default="", help="封面页上的姓名")
    ap.add_argument("--contact", default="", help="封面页上的联系方式（可留空）")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    print("生成视频素材：")
    make_cover(out_dir / "视频素材-封面页.png", args.name, args.contact)
    make_testimony(out_dir / "视频素材-用户证言.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
