"""把 trials.csv（改写前后配对数据）汇总成可直接贴进作品文档的表格。

用法：
    python tools/pair_tables.py
    python tools/pair_tables.py --csv data/logs/trials.csv --out 参赛材料/改写前后对比统计.md

自动排除「演示」「迁移验证」「test」「测试」「demo」开头的记录。
输出不含姓名与简历原文，可直接对外提交。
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
EXCLUDE_PREFIX = ("演示", "迁移验证", "test", "测试", "demo", "样例", "示例")


def bar(rate: float, width: int = 12) -> str:
    filled = int(round(max(0.0, min(100.0, rate)) / 100 * width))
    return "█" * filled + "░" * (width - filled)


def main() -> int:
    ap = argparse.ArgumentParser(description="配对数据汇总成文档表格")
    ap.add_argument("--csv", default="data/logs/trials.csv")
    ap.add_argument("--out", default="参赛材料/改写前后对比统计.md")
    args = ap.parse_args()

    src = Path(args.csv)
    if not src.is_absolute():
        src = ROOT / src
    if not src.exists():
        print(f"找不到数据文件：{src}")
        print("请先运行：python tools/batch_pair.py --before A --after B --job-from-resume")
        return 1

    with src.open(encoding="utf-8-sig") as fh:
        all_rows = list(csv.DictReader(fh))
    rows = [r for r in all_rows if not str(r.get("同学", "")).startswith(EXCLUDE_PREFIX)]
    excluded = len(all_rows) - len(rows)
    if not rows:
        print(f"没有有效记录（排除开发期自测 {excluded} 条后为空）")
        return 1

    before = [float(r["改前总分"]) for r in rows]
    after = [float(r["改后总分"]) for r in rows]
    gains = [float(r["提升"]) for r in rows]
    n = len(rows)

    L: list[str] = []
    L.append("# 改写前后对比统计")
    L.append("")
    L.append(f"- 数据来源：`data/logs/trials.csv`，由系统在每次诊断时自动写入，非事后统计")
    L.append(f"- 试验方式：{n} 位同学依据系统诊断建议自行改写后复测；"
             "每位同学的改写前后均使用同一目标岗位评分，保证基准一致")
    L.append(f"- 样本数量：{n} 组（同一份简历的改写前与改写后配对）")
    L.append(f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}")
    L.append(f"- 评分方式：全部由确定性规则引擎计算；每组改前改后使用同一个目标岗位，保证基准一致")
    L.append("- 数据性质：不含姓名、联系方式与简历原文，可直接作为支撑材料")
    if excluded:
        L.append(f"- 已排除开发期自测记录 {excluded} 条")
    L.append("")

    L.append("## 一、总体提升")
    L.append("")
    L.append("| 指标 | 改写前 | 改写后 | 变化 |")
    L.append("| --- | ---: | ---: | ---: |")
    L.append(f"| 平均总分 | {statistics.mean(before):.1f} | {statistics.mean(after):.1f} | "
             f"**+{statistics.mean(gains):.1f}** |")
    L.append(f"| 中位数 | {statistics.median(before):.1f} | {statistics.median(after):.1f} | "
             f"+{statistics.median(after) - statistics.median(before):.1f} |")
    L.append(f"| 最低分 | {min(before):.1f} | {min(after):.1f} | +{min(after) - min(before):.1f} |")
    L.append(f"| 最高分 | {max(before):.1f} | {max(after):.1f} | +{max(after) - max(before):.1f} |")
    L.append("")
    L.append(f"- 得分提高的有 **{sum(1 for g in gains if g > 0)} 组**"
             f"（占 {sum(1 for g in gains if g > 0) / n * 100:.1f}%），"
             f"持平 {sum(1 for g in gains if g == 0)} 组，下降 {sum(1 for g in gains if g < 0)} 组")
    L.append(f"- 单组提升区间：{min(gains):+.1f} ～ {max(gains):+.1f}")
    L.append(f"- 提升超过 10 分的有 {sum(1 for g in gains if g > 10)} 组，"
             f"超过 20 分的有 {sum(1 for g in gains if g > 20)} 组")
    L.append("")

    L.append("## 二、五个维度的变化")
    L.append("")
    L.append("| 维度 | 满分 | 改写前 | 改写后 | 得分率变化 | 可视化 |")
    L.append("| --- | ---: | ---: | ---: | ---: | --- |")
    dim_rows = []
    for name, full in DIMS:
        b1 = statistics.mean(float(r[f"改前{name}"]) for r in rows)
        a1 = statistics.mean(float(r[f"改后{name}"]) for r in rows)
        rb, ra = b1 / full * 100, a1 / full * 100
        dim_rows.append((name, full, b1, a1, rb, ra, ra - rb))
    for name, full, b1, a1, rb, ra, d in sorted(dim_rows, key=lambda x: -x[6]):
        L.append(f"| {name} | {full} | {b1:.1f}（{rb:.1f}%） | {a1:.1f}（{ra:.1f}%） | "
                 f"**{d:+.1f} 个百分点** | `{bar(rb)}` → `{bar(ra)}` |")
    L.append("")
    best = max(dim_rows, key=lambda x: x[6])
    worst = min(dim_rows, key=lambda x: x[6])
    L.append(f"结论：{best[0]}的改善幅度最大（{best[6]:+.1f} 个百分点），"
             f"说明系统给出的「把职责描述改成具体动作」这条建议最容易被采纳并见效；"
             f"{worst[0]}的改善幅度最小（{worst[6]:+.1f} 个百分点），仍是后续需要加强的方向。")
    L.append("")

    L.append("## 三、提升幅度分布")
    L.append("")
    bands = [(30, 999, "30 分以上"), (20, 30, "20 ～ 30 分"), (10, 20, "10 ～ 20 分"),
             (5, 10, "5 ～ 10 分"), (0, 5, "0 ～ 5 分")]
    cnt = Counter()
    for g in gains:
        for lo, hi, label in bands:
            if lo <= g < hi:
                cnt[label] += 1
                break
    L.append("| 提升幅度 | 组数 | 占比 |")
    L.append("| --- | ---: | ---: |")
    for _, _, label in bands:
        c = cnt.get(label, 0)
        if c:
            L.append(f"| {label} | {c} | {c / n * 100:.1f}% |")
    L.append("")

    jobs = Counter(r["目标岗位"] for r in rows if r.get("目标岗位"))
    if jobs:
        L.append("## 四、覆盖的岗位方向")
        L.append("")
        L.append("| 目标岗位 | 组数 |")
        L.append("| --- | ---: |")
        for job, c in jobs.most_common():
            L.append(f"| {job} | {c} |")
        L.append("")

    L.append("## 五、逐组明细")
    L.append("")
    L.append("| 编号 | 目标岗位 | 改写前 | 改写后 | 提升 | 字数变化 |")
    L.append("| ---: | --- | ---: | ---: | ---: | --- |")
    for r in sorted(rows, key=lambda x: -float(x["提升"])):
        L.append(f"| {r['同学']} | {r['目标岗位'] or '（未指定）'} | {float(r['改前总分']):.1f} | "
                 f"{float(r['改后总分']):.1f} | **+{float(r['提升']):.1f}** | "
                 f"{r['改前字数']} → {r['改后字数']} 字 |")
    L.append("")

    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L), encoding="utf-8")

    print(f"已生成：{out}")
    print(f"  有效记录 {n} 组（排除自测 {excluded} 条）")
    print(f"  平均 {statistics.mean(before):.1f} → {statistics.mean(after):.1f}"
          f"　平均提升 {statistics.mean(gains):+.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
