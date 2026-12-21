"""录制前自检：确认演示环境是否就绪。

用法：
    python tools/preflight.py

逐项检查服务、数据与素材，任何一项未通过都会给出修复办法。
"""
from __future__ import annotations

import json
import socket
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PASS, FAIL, WARN = "[通过]", "[未通过]", "[注意]"
results: list[tuple[str, str, str]] = []


def add(level: str, name: str, hint: str = "") -> None:
    results.append((level, name, hint))


def port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def http_health(url: str) -> dict | None:
    try:
        from urllib.request import urlopen
        with urlopen(url, timeout=5) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None


def main() -> int:
    print("=" * 74)
    print("演示视频录制前自检")
    print("=" * 74)
    print()

    # ---- 1. 服务 ----
    if port_open(8765):
        h = http_health("http://127.0.0.1:8765/api/health")
        if h and h.get("llm"):
            add(PASS, f"网页服务 8765 运行中，诊断模式：{h['mode']}")
        elif h:
            add(WARN, "网页服务 8765 运行中，但未配置大模型（将只输出规则点评）",
                "检查 .env 里的 LLM_API_KEY，改完重启服务")
        else:
            add(WARN, "网页服务 8765 端口在听，但接口无响应", "重启服务")
    else:
        add(FAIL, "网页服务 8765 未运行", "双击 启动局域网模式.cmd（或 启动网页端.cmd）")

    if port_open(8766):
        add(PASS, "MCP 服务 8766 运行中（云端/扣子接入用）")
    else:
        add(WARN, "MCP 服务 8766 未运行", "若视频里要演示扣子接入，需运行 启动HTTP服务.cmd；仅演示 TeleAgent 可忽略")

    # ---- 2. 素材 ----
    samples = {
        "samples/sample_resume.md": "示例简历（镜头 2-1、2-2 用）",
        "samples/sample_resume_improved.md": "改写后示例（镜头 2-3 用）",
        "参赛材料/架构图.png": "架构图（镜头 1-3 用）",
        "参赛材料/试用数据对比图.png": "试用数据对比图（镜头 3-1 用）",
    }
    for rel, desc in samples.items():
        add(PASS if (ROOT / rel).exists() else FAIL,
            f"{desc}：{rel}",
            "" if (ROOT / rel).exists() else "文件缺失，请先补齐")

    # ---- 3. 数据 ----
    trials = ROOT / "data" / "logs" / "trials.csv"
    if trials.exists():
        import csv
        with trials.open(encoding="utf-8-sig") as fh:
            n = len(list(csv.DictReader(fh)))
        add(PASS if n >= 30 else WARN, f"试用记录 trials.csv：{n} 条",
            "" if n >= 30 else "数据少于 30 条，镜头 3-1 的数据表需要更新")
    else:
        add(FAIL, "试用记录 trials.csv 不存在", "运行 tools/batch_pair.py 生成")

    # ---- 4. 记忆分片 ----
    mdir = ROOT / "data" / "memory"
    if mdir.exists():
        counts = {}
        for f in sorted(mdir.glob("*.json")):
            try:
                counts[f.stem] = len(json.loads(f.read_text(encoding="utf-8")).get("entries", {}))
            except Exception:  # noqa: BLE001
                counts[f.stem] = -1
        total = sum(v for v in counts.values() if v > 0)
        detail = "　".join(f"{k} {v}" for k, v in counts.items())
        if total == 0:
            add(PASS, f"记忆分片已清空（适合录制）：{detail}")
        else:
            add(WARN, f"记忆分片仍有内容：{detail}",
                "录制前建议用 memory_forget 清空，让镜头 2-4 的演示从干净状态开始")
    else:
        add(WARN, "记忆分片目录不存在", "首次运行服务后会自动创建")

    # ---- 5. 产出目录 ----
    out = ROOT / "out"
    n_out = len(list(out.glob("*.md"))) if out.exists() else 0
    add(PASS if n_out else WARN, f"报告输出目录 out/：{n_out} 份历史报告")

    # ---- 输出 ----
    print(f"{'结果':<8}{'检查项'}")
    print("-" * 74)
    for level, name, hint in results:
        print(f"{level:<8}{name}")
        if hint:
            print(f"        → {hint}")

    n_fail = sum(1 for lv, _, _ in results if lv == FAIL)
    n_warn = sum(1 for lv, _, _ in results if lv == WARN)
    print()
    print("=" * 74)
    if n_fail:
        print(f"结论：有 {n_fail} 项未通过，先处理后才能开始录制。")
    elif n_warn:
        print(f"结论：{n_warn} 项需要留意（见上方提示），其余就绪，可以录制。")
    else:
        print("结论：全部就绪，可以开始录制。")
    return 1 if n_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
