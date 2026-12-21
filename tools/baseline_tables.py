"""把 baseline.csv 汇总成可直接贴进作品文档的表格（Markdown）。

用法：
    python tools/baseline_tables.py
    python tools/baseline_tables.py --csv data/logs/baseline.csv --out 参赛材料/基线数据统计.md

输出不含简历原文与姓名，只用编号，可直接对外提交。
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

ROOT = Path(__file__).resolve().parent.parent
DIMS = [("量化成果", 25), ("动词强度", 20), ("结构完整", 20), ("岗位匹配", 20), ("简洁可读", 15)]
BANDS = [(90, 101, "90 分以上"), (80, 90, "80 ～ 89"), (70, 80, "70 ～ 79"),
         (60, 70, "60 ～ 69"), (30, 60, "30 ～ 59"), (0, 30, "30 分以下")]


def bar(rate: float, width: int = 12) -> str:
    filled = int(round(rate / 100 * width))
    return "█" * filled + "░" * (width - filled)


def main() -> int:
    ap = argparse.ArgumentParser(description="把基线数据整理成文档表格")
    ap.add_argument("--csv", default="data/logs/baseline.csv")
    ap.add_argument("--out", default="参赛材料/基线数据统计.md")
    args = ap.parse_args()

    src = Path(args.csv)
    if not src.is_absolute():
        src = ROOT / src
    if not src.exists():
        print(f"找不到数据文件：{src}")
        print("请先运行：python tools/batch_diagnose.py --dir 测试简历 --out data/logs/baseline.csv")
        return 1

    with src.open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        print("数据为空")
        return 1

    total = [float(r["总分"]) for r in rows]
    n = len(rows)
    grades = Counter(r["评级"] for r in rows)
    dim_avg = {name: sum(float(r[name]) for r in rows) / n for name, _ in DIMS}
    dim_rate = {name: dim_avg[name] / full * 100 for name, full in DIMS}
    band_count = Counter()
    for t in total:
        for lo, hi, label in BANDS:
            if lo <= t < hi:
                band_count[label] += 1
                break

    L: list[str] = []
    L.append("# 简历诊断基线数据统计")
    L.append("")
    L.append(f"- 数据来源：`data/logs/baseline.csv`，对 {n} 份真实简历逐份运行诊断自动生成")
    L.append(f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}")
    L.append("- 数据性质：全部由确定性规则引擎计算，同一份简历多次运行得分完全一致；"
             "本表不含简历原文、姓名或联系方式")
    L.append("")

    L.append("## 一、总体概况")
    L.append("")
    L.append("| 指标 | 数值 |")
    L.append("| --- | --- |")
    L.append(f"| 有效样本 | {n} 份 |")
    L.append(f"| 平均总分 | {statistics.mean(total):.1f} / 100 |")
    L.append(f"| 中位数 | {statistics.median(total):.1f} / 100 |")
    L.append(f"| 标准差 | {statistics.pstdev(total):.1f} |")
    L.append(f"| 最低 / 最高 | {min(total):.1f} / {max(total):.1f} |")
    L.append(f"| 达到 80 分的比例 | {sum(1 for t in total if t >= 80) / n * 100:.1f}% |")
    L.append(f"| 低于 60 分的比例 | {sum(1 for t in total if t < 60) / n * 100:.1f}% |")
    L.append("")

    L.append("## 二、评级分布")
    L.append("")
    L.append("| 评级 | 份数 | 占比 |")
    L.append("| --- | ---: | ---: |")
    for g in ("可直接投递", "改两处再投", "需要一轮大改", "建议重写"):
        c = grades.get(g, 0)
        if c:
            L.append(f"| {g} | {c} | {c / n * 100:.1f}% |")
    L.append("")

    L.append("## 三、五个维度的平均得分率")
    L.append("")
    L.append("| 维度 | 满分 | 平均得分 | 得分率 | 可视化 |")
    L.append("| --- | ---: | ---: | ---: | --- |")
    for name, full in sorted(DIMS, key=lambda x: -dim_rate[x[0]]):
        L.append(f"| {name} | {full} | {dim_avg[name]:.1f} | {dim_rate[name]:.1f}% | "
                 f"`{bar(dim_rate[name])}` |")
    L.append("")
    weak = min(DIMS, key=lambda x: dim_rate[x[0]])[0]
    strong = max(DIMS, key=lambda x: dim_rate[x[0]])[0]
    L.append(f"结论：{strong}是普遍强项（{dim_rate[strong]:.1f}%），"
             f"{weak}是普遍短板（{dim_rate[weak]:.1f}%），"
             "说明简历的版面结构问题较小，问题集中在「怎么把做过的事写清楚、"
             "以及和岗位建立关联」上。")
    L.append("")

    L.append("## 四、总分分布")
    L.append("")
    L.append("| 分数段 | 份数 | 占比 |")
    L.append("| --- | ---: | ---: |")
    for _, _, label in BANDS:
        c = band_count.get(label, 0)
        if c:
            L.append(f"| {label} | {c} | {c / n * 100:.1f}% |")
    L.append("")

    L.append("## 五、逐份明细")
    L.append("")
    L.append("| 编号 | 格式 | 字数 | 总分 | " + " | ".join(x[0] for x in DIMS) + " | 评级 |")
    L.append("| ---: | --- | ---: | ---: | " + " | ".join("---:" for _ in DIMS) + " | --- |")
    for r in sorted(rows, key=lambda x: -float(x["总分"])):
        cells = " | ".join(f"{float(r[name]):.1f}" for name, _ in DIMS)
        L.append(f"| {r['编号']} | {r['格式']} | {r['字数']} | {float(r['总分']):.1f} | "
                 f"{cells} | {r['评级']} |")
    L.append("")

    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L), encoding="utf-8")

    print(f"已生成：{out}")
    print(f"  样本 {n} 份　平均 {statistics.mean(total):.1f}　"
          f"中位数 {statistics.median(total):.1f}　标准差 {statistics.pstdev(total):.1f}")
    print(f"  表格行数：{len(L)} 行")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
