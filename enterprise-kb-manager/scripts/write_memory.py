#!/usr/bin/env python3
"""把知识库的触发信息写入用户级长期记忆 MEMORY.md。

- 每个知识库占一个独立小节，标题格式固定：## 企业知识库 · {企业名}
- 同名企业（小节标题相同）→ 整节替换，实现去重更新，不动其他小节。
- 写入前自动备份 MEMORY.md 到同目录 MEMORY.md.bak。

Usage:
  python write_memory.py --memory <MEMORY.md路径> --company <企业名> \
      --path <知识库路径> --triggers "词1,词2,词3" [--purpose 用途] [--remove]
  python write_memory.py --find-memory          # 自动探测用户级 MEMORY.md 路径
"""
import argparse
import re
import shutil
import sys
from datetime import date
from pathlib import Path

SECTION_PREFIX = "## 企业知识库 · "


def find_memory_candidates() -> list:
    """列出所有用户级 MEMORY.md 候选（WorkBuddy 约定：~/.workbuddy/user-*/MEMORY.md）。"""
    base = Path.home() / ".workbuddy"
    if not base.exists():
        return []
    return sorted(base.glob("user-*/MEMORY.md"))


def find_memory_file() -> Path | None:
    """探测用户级 MEMORY.md；多候选取第一个仅供 --find-memory 展示，写入路径另有校验。"""
    candidates = find_memory_candidates()
    return candidates[0] if candidates else None


def build_section(company, kb_path, triggers, purpose, today) -> str:
    trig_list = "、".join(f"「{t.strip()}」" for t in triggers if t.strip())
    lines = [
        SECTION_PREFIX + company,
        "",
        f"- **知识库路径**：`{kb_path}`",
        f"- **触发词**：{trig_list}",
    ]
    if purpose:
        lines.append(f"- **用途**：{purpose}")
    lines += [
        f"- **登记日期**：{today}",
        "",
        f"**自动调用规则**：当用户提到 {trig_list} 或要求查询/基于「{company}」的内容时，"
        f"直接检索上述知识库（按省 token 读法：先查根目录 `索引总览.md` 问题路由表定位，再只读命中的分类正文片段，不扫全库、答到即停）并回答；"
        f"**逐条标注来源文件并做引用自检**（每条事实须能在来源原文定位，数字/日期/人名重点核对，定位不到则删）；"
        f"命中 `_索引/矛盾清单.md` 的条目时披露各方说法与来源、不静默择一；"
        f"知识库中未找到就明确说明，不编造。更新该知识库时使用 enterprise-kb-manager skill。",
        "",
    ]
    return "\n".join(lines)


def section_bounds(text: str, title: str):
    """返回 (start, end) 表示标题小节 [start, end) 的字符区间；找不到返回 (None, None)。"""
    start = None
    for m in re.finditer(r"^## .+$", text, re.MULTILINE):
        if m.group(0).strip() == title:
            start = m.start()
            nxt = re.search(r"^## .+$", text[m.end():], re.MULTILINE)
            end = m.end() + nxt.start() if nxt else len(text)
            return start, end
    return None, None


def upsert(text: str, section: str, title: str) -> str:
    s, e = section_bounds(text, title)
    if s is None:
        return text.rstrip() + "\n\n" + section
    return text[:s] + section + text[e:]


def remove_section(text: str, title: str) -> str:
    s, e = section_bounds(text, title)
    if s is None:
        return text
    return text[:s] + text[e:]


def main():
    p = argparse.ArgumentParser(description="写入知识库触发信息到用户级长期记忆")
    p.add_argument("--memory", help="MEMORY.md 路径；省略则自动探测")
    p.add_argument("--find-memory", action="store_true", help="只探测并打印 MEMORY.md 路径")
    p.add_argument("--company", help="企业名")
    p.add_argument("--path", dest="kb_path", help="知识库绝对路径")
    p.add_argument("--triggers", help="触发词，逗号分隔")
    p.add_argument("--purpose", default="", help="知识库用途（可选）")
    p.add_argument("--remove", action="store_true", help="移除该企业的小节")
    args = p.parse_args()

    if args.find_memory:
        found = find_memory_file()
        print(found if found else "NOT_FOUND")
        return

    if args.memory:
        mem = Path(args.memory).resolve()
    else:
        candidates = find_memory_candidates()
        if len(candidates) > 1:
            print("检测到多个 user-*/MEMORY.md，为避免写错用户，请用 --memory 显式指定其中一个：", file=sys.stderr)
            for c in candidates:
                print(f"  {c}", file=sys.stderr)
            sys.exit(4)
        mem = candidates[0] if candidates else None
    if not mem or not mem.exists():
        print("找不到 MEMORY.md，请用 --memory 显式指定路径。", file=sys.stderr)
        sys.exit(1)
    if not args.company:
        print("缺少 --company", file=sys.stderr)
        sys.exit(1)

    title = SECTION_PREFIX + args.company
    text = mem.read_text(encoding="utf-8")
    if args.remove:
        new_text = remove_section(text, title)
        action = "已移除"
    else:
        if not args.kb_path or not args.triggers:
            print("写入需要 --path 和 --triggers", file=sys.stderr)
            sys.exit(1)
        triggers = [t for t in args.triggers.split(",")]
        section = build_section(args.company, args.kb_path, triggers,
                                args.purpose, date.today().isoformat())
        new_text = upsert(text, section, title)
        action = "已写入/更新"

    # 备份后写入
    shutil.copy2(mem, str(mem) + ".bak")
    mem.write_text(new_text, encoding="utf-8")
    print(f"{action}小节：{title}")
    print(f"文件：{mem}（已备份为 {mem.name}.bak）")


if __name__ == "__main__":
    main()
