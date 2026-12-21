"""批量诊断一个目录下的简历，用于建立基线或核对数据。

特点：
    · 支持 .md / .txt / .pdf，PDF 复用项目已有的解析链路
    · 默认只跑规则引擎（不调用大模型），零额度消耗、可离线
    · 输出用编号而非文件名，避免把姓名写进终端日志
    · 会自动核对「同一份简历的不同格式」得分是否一致，验证解析是否可靠

用法：
    python tools/batch_diagnose.py --dir 测试简历
    python tools/batch_diagnose.py --dir 测试简历 --out data/logs/baseline.csv
    python tools/batch_diagnose.py --dir 测试简历 --job "Python 后端开发实习生"
    python tools/batch_diagnose.py --dir 测试简历 --llm     # 附加大模型点评（消耗额度）
"""
from __future__ import annotations

import argparse
import base64
import csv
import sys
from collections import defaultdict
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import diagnose, resume_parser  # noqa: E402

EXTS = {".md", ".txt", ".pdf"}
DIMS = [("量化成果", 25), ("动词强度", 20), ("结构完整", 20),
        ("岗位匹配", 20), ("简洁可读", 15)]


def read_text(path: Path) -> str:
    """统一读取：md / txt 直读，pdf 交给项目已有的解析链路。"""
    if path.suffix.lower() == ".pdf":
        b64 = base64.b64encode(path.read_bytes()).decode("ascii")
        return resume_parser.read_resume_base64(b64, path.name)
    return path.read_text(encoding="utf-8", errors="ignore")


def bar(score: float, full: int, width: int = 10) -> str:
    filled = int(round(width * score / full)) if full else 0
    return "█" * filled + "░" * (width - filled)


def main() -> int:
    ap = argparse.ArgumentParser(description="批量诊断简历目录")
    ap.add_argument("--dir", required=True, help="简历目录")
    ap.add_argument("--job", default="", help="统一目标岗位（留空则按通用岗评分）")
    ap.add_argument("--out", default="", help="另存为 CSV 的路径")
    ap.add_argument("--llm", action="store_true", help="同时生成大模型点评（消耗额度）")
    ap.add_argument("--limit", type=int, default=0, help="只处理前 N 份，用于快速试跑")
    args = ap.parse_args()

    target = Path(args.dir)
    if not target.is_absolute():
        target = ROOT / target
    if not target.exists():
        print(f"目录不存在：{target}")
        return 1

    files = sorted(p for p in target.rglob("*") if p.is_file() and p.suffix.lower() in EXTS)
    if args.limit:
        files = files[: args.limit]
    if not files:
        print(f"目录下没有 {'/'.join(sorted(EXTS))} 文件：{target}")
        return 1

    by_ext: dict[str, int] = defaultdict(int)
    for f in files:
        by_ext[f.suffix.lower()] += 1

    print("=" * 78)
    print(f"批量诊断：{target}")
    print(f"文件数 {len(files)}　" + "　".join(f"{k} {v} 份" for k, v in sorted(by_ext.items())))
    print(f"目标岗位：{args.job or '（未指定，按计算机通用岗评分）'}")
    print(f"点评来源：{'规则引擎 + 大模型' if args.llm else '仅规则引擎（不消耗额度）'}")
    print("=" * 78)
    print()
    header = f"{'编号':<5}{'格式':<6}{'字数':>6}{'总分':>7}   " + "".join(f"{n:<7}" for n, _ in DIMS) + "评级"
    print(header)
    print("-" * 78)

    rows: list[dict] = []
    for i, f in enumerate(files, 1):
        try:
            text = read_text(f)
        except Exception as e:  # noqa: BLE001
            print(f"{i:02d}   {f.suffix[1:]:<6}{'读取失败':>6}   {type(e).__name__}: {e}")
            continue
        if len(text.strip()) < 30:
            print(f"{i:02d}   {f.suffix[1:]:<6}{'内容过短':>6}   跳过")
            continue

        result = diagnose.analyze(text, job=args.job, user=f"批量-{i:02d}", use_llm=args.llm)
        d = {x["name"]: x for x in result["dimensions"]}
        line = (f"{i:02d}   {f.suffix[1:]:<6}{result['stats']['chars']:>6}"
                f"{result['total_score']:>7.1f}   ")
        line += "".join(f"{d[n]['score']:<7.1f}" for n, _ in DIMS)
        line += result["grade"]
        print(line)

        rows.append({
            "编号": f"{i:02d}",
            "文件名": f.name,
            "词干": f.stem,
            "格式": f.suffix[1:],
            "字数": result["stats"]["chars"],
            "总分": result["total_score"],
            "评级": result["grade"],
            **{n: d[n]["score"] for n, _ in DIMS},
        })

    if not rows:
        print("\n没有成功诊断的记录。")
        return 1

    # ---------- 汇总 ----------
    totals = [r["总分"] for r in rows]
    print()
    print("=" * 78)
    print(f"平均总分：{sum(totals) / len(totals):.1f}　"
          f"最低 {min(totals):.1f}　最高 {max(totals):.1f}　有效 {len(rows)} 份")
    grades: dict[str, int] = defaultdict(int)
    for r in rows:
        grades[r["评级"]] += 1
    print("评级分布：" + "　".join(f"{k} {v} 份" for k, v in sorted(grades.items())))
    print()
    print("各维度平均得分率：")
    for name, full in DIMS:
        avg = sum(r[name] for r in rows) / len(rows)
        print(f"  {name}　{avg:5.1f}/{full}　{bar(avg, full)}　{avg / full * 100:5.1f}%")

    # ---------- 同一份简历不同格式的一致性核对 ----------
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[r["词干"].rsplit(".", 1)[0] if "." in r["词干"] else r["词干"]].append(r)
    multi = {k: v for k, v in groups.items() if len({x["格式"] for x in v}) > 1}
    if multi:
        print()
        print("格式一致性核对（同一份简历的不同格式应当同分）：")
        for stem, items in sorted(multi.items()):
            scores = {x["格式"]: x["总分"] for x in items}
            same = len(set(scores.values())) == 1
            detail = "　".join(f"{k} {v:.1f}" for k, v in sorted(scores.items()))
            print(f"  {'[一致]' if same else '[不一致]'} {detail}")

    # ---------- 导出 ----------
    if args.out:
        out = Path(args.out)
        if not out.is_absolute():
            out = ROOT / out
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        print()
        print(f"已导出：{out}")
        print("提示：文件名列含同学姓名，对外提交前请先删掉该列。")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
