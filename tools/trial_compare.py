"""试用数据采集：对比同一位同学改写前后的简历得分，并追加写入 trials.csv。

这是参赛作品"实施显著性（25 分）"的数据来源：每拉一位同学做一次试用，
就跑一次本脚本，最后 data/logs/trials.csv 就是可直接写进作品文档的真实记录。

用法：
    python tools/trial_compare.py --before 改前简历.md --after 改后简历.md --name 同学昵称
    python tools/trial_compare.py --before samples/sample_resume.md --after samples/sample_resume_improved.md --name 张明
"""
from __future__ import annotations

import argparse

def _dwidth(s: str) -> int:
    """按终端显示宽度计算，中文算 2 列。"""
    import unicodedata
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in s)


def _pad(s: str, width: int, align: str = "<") -> str:
    s = str(s)
    gap = max(0, width - _dwidth(s))
    if align == ">":
        return " " * gap + s
    if align == "^":
        left = gap // 2
        return " " * left + s + " " * (gap - left)
    return s + " " * gap

import csv
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

from src import config, diagnose, resume_parser  # noqa: E402

CSV_PATH = config.LOG_DIR / "trials.csv"
DIM_ORDER = ["量化成果", "动词强度", "结构完整", "岗位匹配", "简洁可读"]
FIELDS = (["时间", "同学", "目标岗位", "改前总分", "改后总分", "提升"]
          + [f"改前{d}" for d in DIM_ORDER]
          + [f"改后{d}" for d in DIM_ORDER]
          + ["改前字数", "改后字数"])


def _analyze(path: str, job: str, user: str) -> dict:
    raw = resume_parser.read_resume(path)
    return diagnose.analyze(raw, job=job, user=user)


def _dim(result: dict) -> dict[str, float]:
    return {d["name"]: d["score"] for d in result["dimensions"]}


def _bar(score: float, maximum: float, width: int = 16) -> str:
    filled = int(round(score / maximum * width)) if maximum else 0
    return "█" * filled + "░" * (width - filled)


def main() -> int:
    ap = argparse.ArgumentParser(description="简历改写前后得分对比与试用记录")
    ap.add_argument("--before", required=True, help="改写前的简历文件")
    ap.add_argument("--after", required=True, help="改写后的简历文件")
    ap.add_argument("--name", default="匿名", help="同学昵称，用于记录与去重")
    ap.add_argument("--job", default="Python 后端开发实习生", help="目标岗位")
    ap.add_argument("--no-save", action="store_true", help="只打印，不写入 CSV")
    args = ap.parse_args()

    before = _analyze(args.before, args.job, f"{args.name}-before")
    after = _analyze(args.after, args.job, f"{args.name}-after")
    db, da = _dim(before), _dim(after)
    gain = round(after["total_score"] - before["total_score"], 1)

    print("=" * 66)
    print(f"试用记录：{args.name}　目标岗位：{args.job}")
    print("=" * 66)
    print(f"{_pad('维度', 8)}{_pad('改写前', 24, '^')}{_pad('改写后', 24, '^')}变化")
    for name in DIM_ORDER:
        mx = next(d["max"] for d in before["dimensions"] if d["name"] == name)
        delta = round(da[name] - db[name], 1)
        arrow = "↑" if delta > 0 else ("↓" if delta < 0 else "—")
        print(f"{_pad(name, 8)}{db[name]:>7}/{mx:<3}{_bar(db[name], mx)}"
              f"{da[name]:>6}/{mx:<3}{_bar(da[name], mx)}   {arrow}{abs(delta)}")
    print("-" * 66)
    print(f"{_pad('总分', 8)}{before['total_score']:>7}　{_bar(before['total_score'], 100)}"
          f"{after['total_score']:>6}　{_bar(after['total_score'], 100)}   ↑{gain}")
    print(f"{_pad('评级', 8)}{before['grade']:>12}{'':>12}{after['grade']}")
    print(f"{_pad('正文字数', 8)}{before['stats']['chars']:>12}{'':>12}{after['stats']['chars']}")
    print("=" * 66)

    if not args.no_save:
        is_new = not CSV_PATH.exists()
        row = {
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "同学": args.name,
            "目标岗位": args.job,
            "改前总分": before["total_score"],
            "改后总分": after["total_score"],
            "提升": gain,
            **{f"改前{d}": db[d] for d in DIM_ORDER},
            **{f"改后{d}": da[d] for d in DIM_ORDER},
            "改前字数": before["stats"]["chars"],
            "改后字数": after["stats"]["chars"],
        }
    # 写入前自动备份，防止覆盖或误删导致数据不可恢复
    try:
        from backup_data import backup as _backup
        _backup(quiet=True)
    except Exception:  # noqa: BLE001
        pass

        with CSV_PATH.open("a", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            if is_new:
                writer.writeheader()
            writer.writerow(row)
        print(f"已记录到：{CSV_PATH}")
        print("已写入 trials.csv，可用 tools/summarize_trials.py 汇总。")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
