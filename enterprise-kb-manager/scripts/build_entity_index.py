#!/usr/bin/env python3
"""扫描「07-证照与实体档案」下的结构化档案，生成 _索引/实体关联.md。

解析每份档案：
  - H1 标题作为实体名；文件名推断档案类型
  - 核心信息表中每个字段值里的 Markdown 链接 [文字](./目标.md)
  - 据此建立「本实体 -字段→ 目标实体」关系，并去重为 A ↔ B

生成的索引只含实体名、关系、档案链接，不含身份证号/信用代码等敏感值。
支持 --check 检查档案字段完整性（对照 entity_templates 模板的必要字段）。

Usage:
  python build_entity_index.py <知识库路径>
  python build_entity_index.py <知识库路径> -o <自定义输出.md>
  python build_entity_index.py <知识库路径> --check
"""
import argparse
import re
import sys
from datetime import date
from pathlib import Path

from entity_templates import load_templates, BUILTIN

ARCHIVE_HINT = "证照与实体档案"
INDEX_REL = Path("_索引") / "实体关联.md"

LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+\.md)\)")
H1_RE = re.compile(r"^#\s+(.+?)\s*$", re.M)


def find_archive_dir(kb):
    """返回证照档案目录 Path（按名称包含“证照与实体档案”匹配），找不到返回 None。"""
    for d in Path(kb).iterdir():
        if d.is_dir() and ARCHIVE_HINT in d.name:
            return d
    return None


def infer_type(filename, templates, title_text=""):
    """按「H1 标题 + 文件名」匹配模板名/关键词，返回档案类型显示名。

    标题优先于文件名：档案可能以主体命名（如「甲公司主体资料.md」），
    但 H1 写着「甲公司 · 营业执照」，此时应按标题识别为营业执照，
    否则必要字段检查会被跳过（漏检）。
    """
    # 标题与文件名都作为识别依据，标题在前（权重更高）
    parts = [p for p in (title_text, Path(filename).stem) if p]
    for part in parts:
        for key, tpl in templates.items():
            tname = tpl["name"]
            if part.endswith(tname) or tname in part:
                return tname
    # 关键词兜底：标题优先，再文件名
    kw = [
        ("身份证", "身份证"), ("营业执照", "营业执照"), ("许可证", "资质/许可证"),
        ("资质", "资质/许可证"), ("供应商", "供应商资料"), ("客户", "客户资料"),
        ("合同", "合同"),
    ]
    for part in parts:
        for k, v in kw:
            if k in part:
                return v
    return "其他"


def parse_entity(md_path, templates):
    """解析单份档案，返回 dict(name, type, file, links=[(field, target_file, text)])。"""
    text = md_path.read_text(encoding="utf-8")
    # 实体名：优先 H1 去掉类型后缀，否则文件名
    m = H1_RE.search(text)
    if m:
        raw = m.group(1).strip()
        # 只按间隔号/破折号分隔主体名与档案类型；不用普通连字符（英文名会误伤）
        name = re.split(r"\s*[·•—–]\s*", raw)[0].strip() or md_path.stem
    else:
        raw = ""
        name = md_path.stem

    links = []
    current_field = None
    in_table = False
    for line in text.splitlines():
        if line.strip().startswith("|"):
            # 表格行：可能是字段 | 值
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 2 and "---" not in line:
                current_field = cells[0]
                in_table = True
            for cell in cells:
                for text_m, path_m in LINK_RE.findall(cell):
                    target = Path(path_m).name
                    links.append((current_field or "关联", target, text_m))
        else:
            in_table = False
            # 非表格行里的链接（如「关联实体」小节）
            for text_m, path_m in LINK_RE.findall(line):
                target = Path(path_m).name
                links.append(("关联", target, text_m))

    return {
        "name": name,
        "type": infer_type(md_path.name, templates, title_text=raw),
        "file": md_path.name,
        "links": links,
    }


def build_index(kb, templates):
    kb = Path(kb)
    archive = find_archive_dir(kb)
    entities = []
    if archive:
        for md in sorted(archive.glob("*.md")):
            entities.append(parse_entity(md, templates))
    return entities, archive


def render(entities, archive_dir, kb):
    kb = Path(kb)
    index_path = kb / INDEX_REL
    # 索引到档案目录的相对路径前缀
    if archive_dir:
        rel_prefix = Path(__import__("os").path.relpath(archive_dir, index_path.parent)).as_posix()
    else:
        rel_prefix = "07-证照与实体档案"

    by_file = {e["file"]: e for e in entities}

    lines = [
        "# 实体关联索引",
        "",
        "> 本表只记录实体之间的关系与档案链接，不含身份证号、信用代码等敏感值。",
        f"> 生成日期：{date.today().isoformat()}　|　档案数：{len(entities)}",
        "",
        "## 关联关系",
        "",
    ]

    # 按无向实体对去重；同一对若有多个字段，优先保留有明确字段名的一条（"关联"是兜底）
    seen = {}  # pair -> (field, row)
    for e in entities:
        for field, target_file, text in e["links"]:
            if target_file not in by_file:
                continue  # 指向知识库外或非档案文件，跳过
            pair = tuple(sorted([e["file"], target_file]))
            existing = seen.get(pair)
            if existing and existing[0] != "关联":
                continue  # 已有更明确的关系，跳过兜底/重复
            if existing and existing[0] == "关联" and field == "关联":
                continue  # 两条都是兜底，跳过
            target = by_file[target_file]
            src_link = f"[{e['name']}·{e['type']}]({rel_prefix}/{e['file']})"
            dst_link = f"[{target['name']}·{target['type']}]({rel_prefix}/{target['file']})"
            row = f"| {e['name']} | {field} | {target['name']} | {src_link} ↔ {dst_link} |"
            seen[pair] = (field, row)
    rel_rows = [row for _, row in seen.values()]

    if rel_rows:
        lines += [
            "| 主体 | 关系字段 | 关联实体 | 双方档案 |",
            "|---|---|---|---|",
        ] + rel_rows
    else:
        lines.append("（暂无已建立的双向链接。在档案的核心信息表里用 `[文字](./目标.md)` 添加关联后重新生成。）")

    lines += ["", "## 实体清单", ""]
    if entities:
        lines += [
            "| 实体名 | 档案类型 | 档案 |",
            "|---|---|---|",
        ]
        for e in entities:
            lines.append(f"| {e['name']} | {e['type']} | [{e['file']}]({rel_prefix}/{e['file']}) |")
    else:
        lines.append("（暂无证照档案。）")

    lines += [
        "",
        "---",
        "",
        "由 `scripts/build_entity_index.py` 自动生成；档案变动后重新运行以刷新。",
    ]
    return "\n".join(lines)


def check_fields(entities, templates, archive_dir):
    """检查每份档案的必要字段是否齐全，返回问题列表。"""
    problems = []
    type_to_key = {t["name"]: k for k, t in templates.items()}
    for e in entities:
        md = archive_dir / e["file"]
        text = md.read_text(encoding="utf-8")
        key = type_to_key.get(e["type"])
        if not key:
            continue
        tpl = templates[key]
        for f in tpl["fields"]:
            if not f.get("required"):
                continue
            fname = f["name"]
            # 表格中该字段行存在且值非 [待确认]/空
            pat = re.compile(r"^\|\s*" + re.escape(fname) + r"\s*\|\s*(.*?)\s*\|", re.M)
            m = pat.search(text)
            if not m:
                problems.append(f"{e['file']}: 缺少必要字段「{fname}」")
            elif not m.group(1) or "待确认" in m.group(1):
                problems.append(f"{e['file']}: 必要字段「{fname}」为空或待确认")
    return problems


def check_links(entities):
    """检查链接健康度，返回 (errors, warnings)。
    - errors：悬空链接（目标档案不存在）——应修复。
    - warnings：单向链接（A→B 但 B 未→A）——仅提示，合同等场景未必需要反向。
    """
    errors, warnings = [], []
    known = {e["file"] for e in entities}
    targets = {e["file"]: {t for _, t, _ in e["links"]} for e in entities}

    # 1) 悬空链接：指向不存在的档案
    dangling = set()
    for e in entities:
        for field, target, text in e["links"]:
            if target not in known:
                dangling.add((e["file"], target))
    for src, dst in sorted(dangling):
        errors.append(f"{src}: 悬空链接 → {dst}（目标档案不存在，可能改名或未建立）")

    # 2) 双向一致性：A→B 但 B 未→A
    unilateral = set()
    for src in sorted(targets):
        for dst in targets[src]:
            if dst in known and src not in targets.get(dst, set()):
                unilateral.add((src, dst))
    for src, dst in sorted(unilateral):
        warnings.append(f"{src}: 单向链接 → {dst}，但对方未反向链接（建议补双向）")
    return errors, warnings


def main():
    p = argparse.ArgumentParser(description="生成证照实体关联索引")
    p.add_argument("kb", help="知识库路径")
    p.add_argument("-o", "--output", default=None, help="自定义输出路径")
    p.add_argument("--check", action="store_true", help="同时检查档案必要字段完整性")
    args = p.parse_args()

    templates = load_templates(args.kb)
    entities, archive = build_index(args.kb, templates)
    content = render(entities, archive, args.kb)

    if args.output:
        out = Path(args.output).resolve()
    else:
        out = Path(args.kb) / INDEX_REL
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8")
    print(f"关联索引已生成：{out}（实体 {len(entities)} 个）")

    if args.check:
        if not archive:
            print("未找到证照档案目录，跳过检查。", file=sys.stderr)
        else:
            field_problems = check_fields(entities, templates, archive)
            link_errors, link_warnings = check_links(entities)
            if field_problems:
                print("\n字段完整性问题：", file=sys.stderr)
                for x in field_problems:
                    print(f"  - {x}", file=sys.stderr)
            if link_errors:
                print("\n链接错误（悬空）：", file=sys.stderr)
                for x in link_errors:
                    print(f"  - {x}", file=sys.stderr)
            if link_warnings:
                print("\n链接提示（单向，不影响完整性）：", file=sys.stderr)
                for x in link_warnings:
                    print(f"  - {x}", file=sys.stderr)
            if field_problems or link_errors:
                sys.exit(2)
            if not field_problems and not link_errors and not link_warnings:
                print("字段完整性与链接检查均通过。")
            elif not field_problems and not link_errors:
                print("字段完整性与悬空链接检查通过（仅有单向链接提示）。")


if __name__ == "__main__":
    main()
