"""命令行跑通核心链路：读简历 → 脱敏 → 诊断 → 模拟面试 → 出报告。

用法：
    python run_cli.py
    python run_cli.py --resume samples/sample_resume.md --job "Python 后端开发实习生"
    python run_cli.py --interview --forget-demo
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

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

try:  # Windows 控制台中文输出
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

from src import config, diagnose, interview, memory, report, resume_parser  # noqa: E402
from src.usage_log import summary  # noqa: E402

DEMO_ANSWERS = [
    "我叫张明，计算机科学与技术专业大二学生。我投这个岗位是因为做过一个校园二手交易",
    "平台的后端，写了 12 个接口，累计成交 320 单，接口平均响应时间从 480 毫秒降到 130 毫秒。",
    "我负责订单和支付模块。最大的难点是并发下单导致库存超卖，我用数据库行锁加乐观锁",
    "重试解决，压测下 500 并发没有出现超卖。",
    "我选了 MySQL 而不是 MongoDB，因为订单数据强一致需求高，事务支持更成熟，",
    "而且团队已经有用 MySQL 的经验，维护成本更低。",
]


def main() -> int:
    ap = argparse.ArgumentParser(description="职途智伴 · 骨架命令行")
    ap.add_argument("--resume", default=str(config.SAMPLES_DIR / "sample_resume.md"),
                    help="简历路径，支持 txt / md / pdf")
    ap.add_argument("--job", default="Python 后端开发实习生", help="目标岗位")
    ap.add_argument("--user", default="demo-user", help="用户标识，用于统计去重")
    ap.add_argument("--no-llm", action="store_true", help="只跑规则引擎，不调用大模型（更快）")
    ap.add_argument("--interview", action="store_true", help="顺带跑一遍模拟面试")
    ap.add_argument("--forget-demo", action="store_true", help="演示角色隔离记忆与按需遗忘")
    args = ap.parse_args()

    print("=" * 64)
    print("职途智伴 · 就业能力提升智能体")
    _mode = "规则引擎模式（不调用大模型）" if args.no_llm else config.mode_label()
    print(f"诊断模式：{_mode}")
    print("=" * 64)

    raw = resume_parser.read_resume(args.resume)
    pii = resume_parser.pii_report(raw)
    safe = resume_parser.mask_pii(raw)
    print(f"[1/4] 读取简历：{args.resume}")
    print(f"  正文 {len(raw)} 字，本地脱敏 {pii['total']} 处 "
          f"（{ '、'.join(f'{k}{v}' for k, v in pii['detail'].items() if v) or '无命中' }）")

    result = diagnose.analyze(raw, job=args.job, user=args.user, use_llm=not args.no_llm)
    print(f"[2/4] 诊断完成：总分 {result['total_score']}/100　评级：{result['grade']}")
    for d in result["dimensions"]:
        bar = "█" * int(round(d["score"] / d["max"] * 18)) if d["max"] else ""
        print(f"  {_pad(d['name'], 10)}{d['score']:>5}/{d['max']:<3} {bar} {d['detail']}")
    print(f"  给出 {len(result['suggestions'])} 条改写建议，"
          f"{'含大模型点评' if result['llm_review'] else '使用本地规则建议'}")

    review_data = None
    if args.interview:
        print("[3/4] 模拟面试：")
        step = interview.start(args.job, safe, user=args.user)
        print(f"  面试官：{step['question']}")
        for i, ans in enumerate(DEMO_ANSWERS, 1):
            step = interview.answer(args.user, ans)
            print(f"  我：{ans[:38]}……")
            if step.get("finished"):
                break
            print(f"  面试官：{step['question']}")
        review_data = interview.review(args.user)
        print("  复盘：")
        for line in review_data["review"].splitlines():
            print("    " + line)
    else:
        print("[3/4] 跳过模拟面试（加 --interview 可运行）")

    if args.forget_demo:
        memory.remember("interviewer", "temp_probe", "这条记忆只属于面试官角色")
        memory.remember("student", "keep_me", "这条记忆属于学生角色，不应受影响")
        before = memory.dump_all()
        removed = memory.forget("interviewer", "temp_probe")
        after = memory.dump_all()
        print(f"  角色隔离演示：删除 interviewer.temp_probe {removed} 条")
        print(f"  各角色记忆条数 {before} → {after}")
        print(f"  student.keep_me 仍然存在：{memory.recall('student', 'keep_me') is not None}")

    path = report.save(result, safe, review_data, user=args.user)
    print(f"[4/4] 报告已生成：{path}")

    st = summary()
    print("-" * 64)
    print(f"累计事件 {st['events_total']} 条｜诊断 {st['diagnose_count']} 次｜"
          f"面试轮次 {st['interview_turns']}｜遗忘 {st['forget_count']} 次")
    if st.get("score_gain") is not None:
        print(f"评分变化 {st['first_score']} → {st['last_score']}（提升 {st['score_gain']} 分）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
