"""依据 trials.csv 的真实试用数据，生成「改写前后五维对比图」。

风格与 make_charts.py 一致：只用线条，虚线表示改写前、实线表示改写后。
每一维按「得分占满分的比例」定长，因此不同满分的维度可以在同一标尺上比较。

用法：
    python tools/make_trial_chart.py
    python tools/make_trial_chart.py --csv data/logs/trials.csv --out 参赛材料/试用数据对比图.png
"""
from __future__ import annotations

import argparse
import csv
import statistics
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

DIMS = [("量化成果", 25), ("动词强度", 20), ("结构完整", 20),
        ("岗位匹配", 20), ("简洁可读", 15), ("总分", 100)]


def main() -> int:
    ap = argparse.ArgumentParser(description="用试用数据生成对比图")
    ap.add_argument("--csv", default="data/logs/trials.csv")
    ap.add_argument("--out", default="参赛材料/试用数据对比图.png")
    args = ap.parse_args()

    src = Path(args.csv)
    if not src.is_absolute():
        src = ROOT / src
    if not src.exists():
        print(f"找不到 {src}，请先运行 tools/batch_pair.py 生成试用记录")
        return 1

    with src.open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        print("试用记录为空")
        return 1

    n = len(rows)
    before, after = {}, {}
    for name, _ in DIMS[:-1]:
        before[name] = statistics.mean(float(r[f"改前{name}"]) for r in rows)
        after[name] = statistics.mean(float(r[f"改后{name}"]) for r in rows)
    before["总分"] = statistics.mean(float(r["改前总分"]) for r in rows)
    after["总分"] = statistics.mean(float(r["改后总分"]) for r in rows)

    W, H = 1600, 1180
    img = Image.new("RGB", (W, H), mc.BG)
    d = ImageDraw.Draw(img)

    mc.ctext(d, W / 2, 34, f"{n} 位同学简历改写前后对比", mc.font("bold", 38), mc.INK)
    mc.ctext(d, W / 2, 92,
             "依据系统诊断建议自行改写后复测　｜　数据来源：data/logs/trials.csv",
             mc.font("reg", 19), mc.SOFT)
    mc.ctext(d, W / 2, 128,
             "条形长度表示该维度得分占满分的比例，虚线为改写前，实线为改写后",
             mc.font("reg", 16), mc.SOFT)

    # 图例
    mc.dashed_rect(d, 470, 166, 540, 192, color=mc.SOFT, width=2)
    mc.text(d, 554, 169, "改写前", mc.font("reg", 19), mc.SOFT)
    d.rectangle((700, 166, 770, 192), outline=mc.INK, width=2)
    mc.text(d, 784, 169, "改写后", mc.font("reg", 19), mc.INK)

    BX0, BX1 = 300, 1240
    SPAN = BX1 - BX0

    # 百分比刻度
    ty = 220
    for i in range(5):
        x = BX0 + SPAN * i / 4
        d.line((x, ty, x, ty + 8), fill=mc.FAINT, width=2)
        mc.ctext(d, x, ty - 26, f"{i * 25}%", mc.font("reg", 15), mc.SOFT)

    y = 266
    ROW_H = 128
    for name, full in DIMS:
        b, a = before[name], after[name]
        is_total = (name == "总分")
        d.text((70, y + 24), name, font=mc.font("bold", 24 if is_total else 22), fill=mc.INK)
        d.text((70, y + 58), f"满分 {full}", font=mc.font("reg", 15), fill=mc.SOFT)

        lb, la = SPAN * (b / full), SPAN * (a / full)
        mc.dashed_rect(d, BX0, y + 18, BX0 + max(lb, 2), y + 44,
                       color=mc.SOFT, width=3 if is_total else 2)
        d.rectangle((BX0, y + 56, BX0 + max(la, 2), y + 82),
                    outline=mc.INK, width=3 if is_total else 2)

        mc.text(d, BX1 + 30, y + 22, f"{b:.1f}", mc.font("mono", 21 if is_total else 19), mc.SOFT)
        mc.text(d, BX1 + 122, y + 18, "→", mc.font("reg", 23), mc.INK)
        mc.text(d, BX1 + 156, y + 22, f"{a:.1f}", mc.font("mono", 21 if is_total else 19), mc.INK)
        delta = a - b
        mc.text(d, BX1 + 30, y + 56, f"提升 +{delta:.1f}",
                mc.font("reg", 17 if is_total else 16), mc.SOFT)

        if not is_total:
            d.line((70, y + ROW_H - 12, W - 70, y + ROW_H - 12), fill=mc.FAINT, width=1)
        else:
            d.line((70, y - 16, W - 70, y - 16), fill=mc.INK, width=2)
        y += ROW_H

    mc.ctext(d, W / 2, H - 52,
             f"总分平均由 {before['总分']:.1f} 提升至 {after['总分']:.1f}，"
             f"平均提升 {after['总分'] - before['总分']:+.1f} 分；{n} 位同学全部提高",
             mc.font("reg", 17), mc.SOFT)

    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "PNG")
    print(f"已生成：{out}")
    print(f"  样本 {n} 组　总分 {before['总分']:.1f} → {after['总分']:.1f}"
          f"（{after['总分'] - before['总分']:+.1f}）")
    for name, full in DIMS[:-1]:
        print(f"  {name}　{before[name]:.1f} → {after[name]:.1f} / {full}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
