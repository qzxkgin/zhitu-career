"""试用数据汇总：把 trials.csv 变成作品文档可直接引用的统计表。

用法：
    python tools/summarize_trials.py                     # 打印统计
    python tools/summarize_trials.py --out 应用成效.md     # 同时保存为文件
    python tools/summarize_trials.py --include-tests     # 把测试记录也计入（仅自测用）
    python tools/summarize_trials.py --min-records 10    # 低于该数量时给出提醒

设计说明：
- 默认排除名字以「演示-」「迁移验证」「test」「测试」开头的记录，避免开发期的
  自测数据污染真实统计；
- 所有数字直接来自 trials.csv 原始记录，不做任何估算或四舍五入美化；
- 输出为 Markdown，可直接粘进作品文档的「应用成效」章节。
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

from src import config  # noqa: E402
from src.usage_log import summary as usage_summary  # noqa: E402

CSV_PATH = config.LOG_DIR / "trials.csv"
DIMS = ["量化成果", "动词强度", "结构完整", "岗位匹配", "简洁可读"]
DIM_MAX = {"量化成果": 25, "动词强度": 20, "结构完整": 20, "岗位匹配": 20, "简洁可读": 15}
TEST_PREFIX = ("演示-", "迁移验证", "test", "测试", "demo")


def grade(score: float) -> str:
    if score >= 85:
        return "可直接投递"
    if score >= 70:
        return "改两处再投"
    if score >= 55:
        return "需要一轮大改"
    return "建议重写"


def load_rows(path: Path, include_tests: bool) -> tuple[list[dict], int]:
    """返回（有效记录, 被排除的测试记录数）。"""
    if not path.exists():
        return [], 0
    rows: list[dict] = []
    excluded = 0
    with path.open(encoding="utf-8-sig", newline="") as f:
        for raw in csv.DictReader(f):
            name = (raw.get("同学") or "").strip()
            if not include_tests and any(name.lower().startswith(p) for p in TEST_PREFIX):
                excluded += 1
                continue
            try:
                raw["_before"] = float(raw["改前总分"])
                raw["_after"] = float(raw["改后总分"])
                raw["_gain"] = float(raw["提升"])
            except (KeyError, TypeError, ValueError):
                continue
            rows.append(raw)
    return rows, excluded


def build_report(rows: list[dict], excluded: int, min_records: int) -> str:
    n = len(rows)
    lines: list[str] = []
    a = lines.append

    a("# 试用数据统计（由 trials.csv 自动汇总）")
    a("")
    a(f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}")
    a(f"- 有效试用记录：{n} 条")
    if excluded:
        a(f"- 已排除的开发期自测记录：{excluded} 条")
    a("")

    if n == 0:
        a("**当前没有有效试用记录。** 请先让同学完成「诊断—改写—复测」全流程：")
        a("")
        a("```powershell")
        a("python tools\\trial_compare.py --before 改前简历.md --after 改后简历.md --name 同学昵称")
        a("```")
        return "\n".join(lines)

    if n < min_records:
        a(f"> 提醒：当前仅 {n} 条记录，低于设定的 {min_records} 条。"
          "样本过少时结论不够稳健，建议补齐后再写入作品文档，或如实说明样本量有限。")
        a("")

    before = [r["_before"] for r in rows]
    after = [r["_after"] for r in rows]
    gains = [r["_gain"] for r in rows]

    a("## 一、总体变化")
    a("")
    a("| 指标 | 数值 |")
    a("|---|---|")
    a(f"| 参与人数 | {n} 人 |")
    a(f"| 改前平均分 | {statistics.mean(before):.1f} |")
    a(f"| 改后平均分 | {statistics.mean(after):.1f} |")
    a(f"| 平均提升 | {statistics.mean(gains):+.1f} 分 |")
    a(f"| 提升中位数 | {statistics.median(gains):+.1f} 分 |")
    a(f"| 最大提升 | {max(gains):+.1f} 分 |")
    a(f"| 最小提升 | {min(gains):+.1f} 分 |")
    if n >= 2:
        a(f"| 提升幅度标准差 | {statistics.stdev(gains):.1f} |")
    a(f"| 提升为正的人数 | {sum(1 for g in gains if g > 0)} 人 |")
    a("")

    a("## 二、维度级变化")
    a("")
    header = "| 维度 | 满分 | 改前均值 | 改后均值 | 平均提升 |"
    a(header)
    a("|---|---|---|---|---|")
    for dim in DIMS:
        try:
            b = statistics.mean(float(r[f"改前{dim}"]) for r in rows)
            c = statistics.mean(float(r[f"改后{dim}"]) for r in rows)
        except (KeyError, ValueError, statistics.StatisticsError):
            continue
        a(f"| {dim} | {DIM_MAX[dim]} | {b:.1f} | {c:.1f} | {c - b:+.1f} |")
    a("")

    a("## 三、提升幅度分布")
    a("")
    buckets = [("<10 分", lambda g: g < 10),
               ("10 至 20 分", lambda g: 10 <= g < 20),
               ("20 至 30 分", lambda g: 20 <= g < 30),
               ("30 分以上", lambda g: g >= 30)]
    a("| 提升区间 | 人数 | 占比 |")
    a("|---|---|---|")
    for label, cond in buckets:
        c = sum(1 for g in gains if cond(g))
        a(f"| {label} | {c} | {c / n * 100:.0f}% |")
    a("")

    a("## 四、评级迁移")
    a("")
    a("| 评级 | 改前人数 | 改后人数 |")
    a("|---|---|---|")
    for g in ["可直接投递", "改两处再投", "需要一轮大改", "建议重写"]:
        a(f"| {g} | {sum(1 for s in before if grade(s) == g)} | "
          f"{sum(1 for s in after if grade(s) == g)} |")
    a("")

    at_risk = sum(1 for s in before if s < 55)
    ready_after = sum(1 for s in after if s >= 85)
    a("## 五、可直接写入作品文档的表述")
    a("")
    a(f"> 在首轮 {n} 名同学的试用中，简历诊断平均分从 {statistics.mean(before):.1f} 分"
      f"提升至 {statistics.mean(after):.1f} 分，平均提升 {statistics.mean(gains):.1f} 分，"
      f"其中 {sum(1 for g in gains if g > 0)} 人的分数上升。"
      f"改写前有 {at_risk} 人处于「建议重写」区间（低于 55 分），"
      f"改写后有 {ready_after} 人达到「可直接投递」区间（85 分以上）。"
      "以上数据由系统在每次诊断时自动写入运行日志，原始记录随支撑材料提交，可逐条追溯。")
    a("")

    st = usage_summary()
    a("## 六、系统运行数据（同一批试用期间累计）")
    a("")
    a("| 指标 | 数值 |")
    a("|---|---|")
    a(f"| 累计诊断次数 | {st['diagnose_count']} |")
    a(f"| 累计模拟面试轮次 | {st['interview_turns']} |")
    a(f"| 按需遗忘调用次数 | {st['forget_count']} |")
    a(f"| 累计事件数 | {st['events_total']} |")
    a(f"| 去重用户数（估算） | {st['users_estimated']} |")
    a("")

    a("## 七、逐条明细")
    a("")
    a("| 时间 | 同学 | 改前 | 改后 | 提升 |")
    a("|---|---|---|---|---|")
    for r in rows:
        a(f"| {r.get('时间', '')} | {r.get('同学', '')} | {r['_before']:.1f} | "
          f"{r['_after']:.1f} | {r['_gain']:+.1f} |")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="试用数据汇总")
    ap.add_argument("--csv", default=str(CSV_PATH), help="trials.csv 路径")
    ap.add_argument("--out", default="", help="同时保存到指定文件")
    ap.add_argument("--include-tests", action="store_true", help="把自测记录也计入")
    ap.add_argument("--min-records", type=int, default=10, help="样本量提醒阈值")
    args = ap.parse_args()

    rows, excluded = load_rows(Path(args.csv), args.include_tests)
    text = build_report(rows, excluded, args.min_records)
    print(text)

    if args.out:
        out = Path(args.out)
        if not out.is_absolute():
            out = ROOT / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"\n已保存到：{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
