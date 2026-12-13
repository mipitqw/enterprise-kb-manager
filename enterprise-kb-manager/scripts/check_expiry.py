#!/usr/bin/env python3
"""从到期清单.md 找出已过期/即将到期的条目。

台账表格约定（Markdown 表格，列名固定）：
| 条目名 | 到期日 | 来源文件 | 分类 | 提醒提前量(天) |

Usage:
  python check_expiry.py <台账.md> [--within 30]
"""
import argparse
import re
import sys
from datetime import date
from pathlib import Path


def parse_cell(cell: str) -> str:
    return cell.strip().strip("`")


def parse_table(path):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [parse_cell(c) for c in s.strip("|").split("|")]
        if len(cells) < 2:
            continue
        if cells[0] in ("条目名", "---", ":---", ""):
            continue
        if set(cells[0]) <= set("-: "):
            continue
        rows.append(cells)
    return rows


def parse_date(s):
    s = s.strip()
    m = re.search(r"(\d{4})[-/年.](\d{1,2})[-/月.](\d{1,2})", s)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def main():
    p = argparse.ArgumentParser(description="到期台账检查")
    p.add_argument("ledger", help="到期清单.md 路径")
    p.add_argument("--within", type=int, default=30, help="提前多少天算「即将到期」，默认 30")
    args = p.parse_args()

    rows = parse_table(Path(args.ledger))
    today = date.today()
    expired, soon, invalid = [], [], []

    for cells in rows:
        name = cells[0] if cells else "(未命名)"
        due = parse_date(cells[1]) if len(cells) > 1 else None
        if due is None:
            invalid.append(name)
            continue
        days = (due - today).days
        if days < 0:
            expired.append((name, due.isoformat(), -days))
        elif days <= args.within:
            soon.append((name, due.isoformat(), days))

    print(f"检查日期：{today.isoformat()}｜提前量：{args.within} 天")
    print(f"\n【已过期】{len(expired)} 项")
    for name, due, d in sorted(expired, key=lambda x: x[1]):
        print(f"  - {name}｜到期 {due}｜已过期 {d} 天")
    print(f"\n【即将到期】{len(soon)} 项")
    for name, due, d in sorted(soon, key=lambda x: x[1]):
        print(f"  - {name}｜到期 {due}｜剩 {d} 天")
    if invalid:
        print(f"\n【日期无法解析，需人工核对】{len(invalid)} 项：{', '.join(invalid)}")
    if not expired and not soon and not invalid:
        print("\n近期无到期项。")


if __name__ == "__main__":
    main()
