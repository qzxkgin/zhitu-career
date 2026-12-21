"""批量配对分析：把一个「改写前」目录与对应的「改写后」目录逐份对比。

按文件名（去扩展名）配对，逐对诊断并写入 trials.csv，
可直接被 tools/summarize_trials.py 汇总。

岗位来源有两种：
    · --job-from-resume：从简历正文的「求职意向」等字段提取（改写前优先，没有则用改写后）
    · --job：统一指定一个岗位
两种方式下，同一对的改前与改后都用同一个岗位评分，保证基准一致。

用法：
    python tools/batch_pair.py --before 测试简历 --after 测试简历/修改版 --job-from-resume
    python tools/batch_pair.py --before A --after B --job "Python 后端开发实习生"

隐私：写入 CSV 的姓名列使用「同学-NN」编号，不含真实文件名。
"""
from __future__ import annotations

import argparse

def _dwidth(s: str) -> int:
    """按终端显示宽度计算，中文算 2 列。"""
    import unicodedata
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in s)


def _pad(s: str, width: int, align: str = "<") -> str:
    gap = max(0, width - _dwidth(str(s)))
    return str(s) + " " * gap if align == "<" else " " * gap + str(s)

import base64
import csv
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import diagnose, resume_parser  # noqa: E402

EXTS = {".md", ".txt", ".pdf"}
DIMS = [("量化成果", 25), ("动词强度", 20), ("结构完整", 20), ("岗位匹配", 20), ("简洁可读", 15)]
FIELDS = ["时间", "同学", "目标岗位", "改前总分", "改后总分", "提升"]
for _n, _ in DIMS:
    FIELDS.append(f"改前{_n}")
for _n, _ in DIMS:
    FIELDS.append(f"改后{_n}")
FIELDS += ["改前字数", "改后字数"]

JOB_LABELS = (r"(?:求职意向|求职目标|求职方向|目标岗位|应聘岗位|意向岗位|求职岗位"
              r"|应聘职位|目标职位|期望岗位|应聘意向|岗位意向|求职职位)")


def extract_job(text: str) -> str:
    """从简历正文提取目标岗位（求职意向等字段）。"""
    for m in re.finditer(rf"{JOB_LABELS}\s*[:：]\s*([^\n]{{2,40}})", text):
        v = m.group(1).strip()
        v = re.sub(r"[，,。;；\s]+$", "", v)
        v = re.split(r"\s{2,}|[|｜]", v)[0].strip()
        if 2 <= len(v) <= 40:
            return v
    return ""


def read_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        b64 = base64.b64encode(path.read_bytes()).decode("ascii")
        return resume_parser.read_resume_base64(b64, path.name)
    return path.read_text(encoding="utf-8", errors="ignore")


def score_text(text: str, job: str) -> tuple[float, dict[str, float], int]:
    result = diagnose.analyze(text, job=job, user="批量配对", use_llm=False)
    dims = {x["name"]: x["score"] for x in result["dimensions"]}
    return result["total_score"], dims, result["stats"]["chars"]


def bar(v: float, width: int = 16) -> str:
    filled = int(round(max(0.0, min(100.0, v)) / 100 * width))
    return "█" * filled + "░" * (width - filled)


def main() -> int:
    ap = argparse.ArgumentParser(description="批量配对分析改写前后差异")
    ap.add_argument("--before", required=True, help="改写前目录")
    ap.add_argument("--after", required=True, help="改写后目录")
    ap.add_argument("--job", default="", help="统一目标岗位（--job-from-resume 时作为兜底）")
    ap.add_argument("--job-from-resume", action="store_true",
                    help="从简历的求职意向字段提取岗位（推荐）")
    ap.add_argument("--out", default="data/logs/trials.csv", help="写入的 CSV")
    ap.add_argument("--name-prefix", default="同学", help="姓名列前缀")
    args = ap.parse_args()

    bdir, adir = Path(args.before), Path(args.after)
    if not bdir.is_absolute():
        bdir = ROOT / bdir
    if not adir.is_absolute():
        adir = ROOT / adir
    for d in (bdir, adir):
        if not d.exists():
            print(f"目录不存在：{d}")
            return 1

    bmap: dict[str, Path] = {}
    for p in sorted(bdir.rglob("*")):
        if p.is_file() and p.suffix.lower() in EXTS and adir not in p.parents:
            bmap.setdefault(p.stem, p)
    amap: dict[str, Path] = {}
    for p in sorted(adir.rglob("*")):
        if p.is_file() and p.suffix.lower() in EXTS:
            amap.setdefault(p.stem, p)

    pairs = sorted(set(bmap) & set(amap))
    only_b = sorted(set(bmap) - set(amap))
    only_a = sorted(set(amap) - set(bmap))

    print("=" * 96)
    print(f"批量配对：{bdir.name} → {adir.name}")
    print(f"改写前 {len(bmap)} 份　改写后 {len(amap)} 份　成功配对 {len(pairs)} 组")
    if only_b:
        print(f"仅存在于改写前的 {len(only_b)} 份已跳过")
    if only_a:
        print(f"仅存在于改写后的 {len(only_a)} 份已跳过")
    print(f"岗位来源：{'从简历求职意向字段提取' if args.job_from_resume else (args.job or '未指定')}")
    print("=" * 96)
    print()
    print(f"{_pad('编号', 6)}{'改前':>6}{'改后':>7}{'提升':>7}  {'岗位':<24}进度")
    print("-" * 96)

    rows: list[dict] = []
    job_missing = 0
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    for i, stem in enumerate(pairs, 1):
        try:
            btext = read_text(bmap[stem])
            atext = read_text(amap[stem])
        except Exception as e:  # noqa: BLE001
            print(f"{i:02d}      读取失败：{type(e).__name__}: {e}")
            continue

        job = args.job
        if args.job_from_resume:
            job = extract_job(btext) or extract_job(atext) or args.job
        if not job:
            job_missing += 1

        t1, d1, c1 = score_text(btext, job)
        t2, d2, c2 = score_text(atext, job)
        delta = round(t2 - t1, 1)
        label = f"{args.name_prefix}-{i:02d}"
        job_show = (job[:22] + "…") if len(job) > 23 else (job or "（未指定）")

        print(f"{label:<8}{t1:>6.1f}{t2:>7.1f}{delta:>+7.1f}  {job_show:<24}{bar(t1, 12)}→{bar(t2, 12)}")

        rows.append({
            "时间": now, "同学": label, "目标岗位": job,
            "改前总分": t1, "改后总分": t2, "提升": delta,
            **{f"改前{n}": d1[n] for n, _ in DIMS},
            **{f"改后{n}": d2[n] for n, _ in DIMS},
            "改前字数": c1, "改后字数": c2,
        })

    if not rows:
        print("\n没有成功配对的记录。")
        return 1

    before = [r["改前总分"] for r in rows]
    after = [r["改后总分"] for r in rows]
    gains = [r["提升"] for r in rows]
    print()
    print("=" * 96)
    print(f"总分：改前平均 {statistics.mean(before):.1f} → 改后平均 {statistics.mean(after):.1f}"
          f"　平均提升 {statistics.mean(gains):+.1f}")
    print(f"      中位数 {statistics.median(before):.1f} → {statistics.median(after):.1f}"
          f"　提升区间 {min(gains):+.1f} ～ {max(gains):+.1f}")
    print(f"      提升 {sum(1 for g in gains if g > 0)} 组　持平 {sum(1 for g in gains if g == 0)} 组"
          f"　下降 {sum(1 for g in gains if g < 0)} 组")
    if job_missing:
        print(f"      其中 {job_missing} 组未能提取到岗位，按通用岗评分")
    print()
    print("各维度平均变化：")
    for name, full in DIMS:
        b1 = statistics.mean(r[f"改前{name}"] for r in rows)
        a1 = statistics.mean(r[f"改后{name}"] for r in rows)
        print(f"  {name}　{b1:5.1f} → {a1:5.1f} / {full}　"
              f"（{b1 / full * 100:5.1f}% → {a1 / full * 100:5.1f}%，"
              f"{'提升' if a1 >= b1 else '下降'} {abs(a1 - b1) / full * 100:+.1f} 个百分点）")

    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    # 写入前自动备份，防止覆盖或误删导致数据不可恢复
    try:
        from backup_data import backup as _backup
        _backup(quiet=True)
    except Exception:  # noqa: BLE001
        pass

    new_file = not out.exists()
    with out.open("a", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerows(rows)
    print()
    print(f"已{'新建' if new_file else '追加到'}：{out}")
    print("提示：这份 CSV 用编号代替姓名，可直接作为支撑材料提交。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
