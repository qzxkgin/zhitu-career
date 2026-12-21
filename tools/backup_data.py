"""备份运行数据：把 data/logs 与 data/memory 复制到「备份」目录。

为什么需要它：
    `data/logs/trials.csv` 是试用数据的唯一原始记录，一旦误删，
    作品文档里的「实施显著性」就失去了原始证据。这个脚本提供一道自动保护。

用法：
    python tools/backup_data.py                 # 备份一次，保留最近 10 份
    python tools/backup_data.py --keep 20       # 保留最近 20 份
    python tools/backup_data.py --list          # 只看已有哪些备份
    python tools/backup_data.py --quiet         # 静默模式（供其他脚本调用）

其他脚本（trial_compare.py、batch_pair.py）在写入 CSV 之前会自动调用它。
"""
from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

ROOT = Path(__file__).resolve().parent.parent
SRC_DIRS = [ROOT / "data" / "logs", ROOT / "data" / "memory"]
DEST_ROOT = ROOT / "备份"


def backup(keep: int = 10, quiet: bool = False) -> Path | None:
    """复制数据文件到带时间戳的备份目录，返回备份路径（没有可备份内容时返回 None）。"""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = DEST_ROOT / f"data_{stamp}"

    files: list[tuple[Path, int]] = []
    for src in SRC_DIRS:
        if not src.exists():
            continue
        for f in sorted(src.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(ROOT)
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)
            files.append((rel, f.stat().st_size))

    if not files:
        if not quiet:
            print("  当前没有需要备份的数据文件（data/logs 与 data/memory 都是空的）")
        return None

    # 写一份清单，便于日后核对备份内容
    lines = [f"备份时间：{datetime.now():%Y-%m-%d %H:%M:%S}",
             f"文件数：{len(files)}", ""]
    for rel, size in sorted(files):
        lines.append(f"{size:>9} 字节　{rel}")
    (dest / "备份清单.txt").write_text("\n".join(lines), encoding="utf-8")

    # 只保留最近 keep 份
    old = sorted(p for p in DEST_ROOT.glob("data_*") if p.is_dir())
    removed = 0
    for p in old[:-keep] if keep > 0 else []:
        shutil.rmtree(p, ignore_errors=True)
        removed += 1

    if not quiet:
        total = sum(s for _, s in files)
        print(f"  备份完成：{dest}")
        print(f"    文件 {len(files)} 个，合计 {total / 1024:.1f} KB")
        if removed:
            print(f"    已清理 {removed} 份旧备份（保留最近 {keep} 份）")
    return dest


def list_backups() -> None:
    if not DEST_ROOT.exists():
        print("  还没有任何备份")
        return
    items = sorted((p for p in DEST_ROOT.glob("data_*") if p.is_dir()), reverse=True)
    if not items:
        print("  还没有任何备份")
        return
    print(f"  共 {len(items)} 份备份（最新在前）：")
    for p in items:
        n = len([f for f in p.rglob("*") if f.is_file()])
        size = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
        print(f"    {p.name}　{n} 个文件　{size / 1024:.1f} KB")


def main() -> int:
    ap = argparse.ArgumentParser(description="备份运行数据")
    ap.add_argument("--keep", type=int, default=10, help="保留最近多少份备份（默认 10）")
    ap.add_argument("--quiet", action="store_true", help="静默模式")
    ap.add_argument("--list", action="store_true", help="列出已有备份")
    args = ap.parse_args()

    if args.list:
        list_backups()
        return 0
    backup(keep=args.keep, quiet=args.quiet)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
