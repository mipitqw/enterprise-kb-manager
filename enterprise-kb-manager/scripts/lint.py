#!/usr/bin/env python3
"""知识库健康检查（lint）：全库扫描，输出 _日志/健康检查.md。

检查六类问题：
  1. 断链          Markdown 链接指向不存在的本地文件/目录。
  2. 孤立正文      分类目录（01- 等数字开头）下的 .md 无任何链接指向它。
  3. 空文件        文件大小为 0，或 .md 去掉空白后无内容。
  4. 机密错位      含【机密】标记的文件出现在 _索引/、_台账/ 或根索引总览
                   （这些会被分发，且打包会按内容排除造成分发包缺索引）；
                   以及 07 档案带敏感字段却未标【机密】。
  5. 敏感未标      07 之外的正文含疑似身份证号/信用代码但无【机密】标记（疑似，需人工核对）。
  6. 台账日期      到期清单.md 中日期无法解析（warning）或已过期（info）的条目。

只检查知识库自身的 Markdown 结构，不读取源资料文件夹、不改动任何文件（仅写报告）。

Usage:
  python lint.py <知识库路径> [-o 输出.md] [--strict]
  # 退出码：有 error → 2；--strict 下有 warning 也 → 2；否则 0
"""
import argparse
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import unquote

CONFIDENTIAL = "【机密】"
# 密级标注行（本身即机密才匹配；正文里提到"【机密】"这个词不算）
SECRET_LEVEL_RE = re.compile(r"密级\s*[:：]\s*机密")
# 文件头行首的【机密】标记（如「【机密】本档案含完整敏感信息…」）；仅限开头几行
HEAD_SECRET_RE = re.compile(r"^\s*【机密】")
HEAD_SCAN_LINES = 8
AUX_DIRS = {"_索引", "_台账", "_备份", "_日志"}
INDEX_REL = Path("_日志") / "健康检查.md"
LEDGER_REL = Path("_台账") / "到期清单.md"

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
# 目标里的锚点/标题部分
ANCHOR_RE = re.compile(r"#.*$")
# 疑似身份证号（18 位，ROYGBP 校验位可含 X）；疑似统一社会信用代码（18 位数字大写字母）
ID_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
USCC_RE = re.compile(r"(?<![0-9A-Z])[0-9A-HJ-NPQRTUWXY]{18}(?![0-9A-Z])")
DATE_RE = re.compile(r"(\d{4})[-/年.](\d{1,2})[-/月.](\d{1,2})")
CAT_DIR_RE = re.compile(r"^\d{2}")  # 分类目录：01-xxx / 14.1-xxx
SKIP_EXTS = {".pyc", ".tmp"}


def is_external(target: str) -> bool:
    t = target.strip().lower()
    return (not t or t.startswith("#") or t.startswith("http://")
            or t.startswith("https://") or t.startswith("mailto:")
            or t.startswith("data:") or t.startswith("tel:"))


def resolve_link(base_file: Path, target: str, kb: Path):
    """返回链接目标的 (绝对路径, 是否为目录)；外链返回 None。"""
    if is_external(target):
        return None
    raw = unquote(target.strip())
    # 去掉锚点（Windows 路径一般不含 #，中文书名号链接也不含）
    raw = ANCHOR_RE.sub("", raw).strip()
    if not raw or is_external(raw):
        return None
    p = Path(raw)
    try:
        resolved = (base_file.parent / p).resolve()
    except OSError:
        return (base_file.parent / p, raw.endswith("/"))
    return (resolved, raw.endswith("/") or resolved.is_dir())


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def is_marked_confidential(text: str) -> bool:
    """判断文件「自身」是否被标为机密。

    只认两类：文件头的 `密级：机密` 行，或文件开头几行内独立成行的【机密】。
    正文里仅仅提到"带【机密】标记"这类说明文字不算，避免把索引总览误判为机密文件。
    与 pack.py 的保守全文匹配不同——lint 要精准，才不会让新库的模板说明触发误报。
    """
    lines = text.splitlines()
    if any(SECRET_LEVEL_RE.search(line) for line in lines[:HEAD_SCAN_LINES]):
        return True
    return any(HEAD_SECRET_RE.match(line) for line in lines[:HEAD_SCAN_LINES])


def is_category_body(rel: Path) -> bool:
    """是否分类正文：第一层是数字开头的分类目录，且不在辅助目录。"""
    if rel.suffix.lower() != ".md":
        return False
    if not rel.parts:
        return False
    return bool(CAT_DIR_RE.match(rel.parts[0]))


def is_archive_body(rel: Path) -> bool:
    """是否 07 证照档案目录（名称含“证照与实体档案”）。"""
    return bool(rel.parts) and "证照与实体档案" in rel.parts[0]


def lint(kb: Path):
    errors, warnings, infos = [], [], []
    files = sorted(p for p in kb.rglob("*")
                   if p.is_file() and p.suffix.lower() not in SKIP_EXTS)
    md_files = [p for p in files if p.suffix.lower() == ".md"]

    # 1) 断链 + 收集所有被指向的本地目标（供孤立检测）
    linked_targets = set()
    for md in md_files:
        rel = md.relative_to(kb)
        for lineno, line in enumerate(read_text(md).splitlines(), 1):
            for target in LINK_RE.findall(line):
                r = resolve_link(md, target, kb)
                if r is None:
                    continue
                dest, is_dir = r
                # 规范化：目录统一为不带尾 / 的绝对路径
                linked_targets.add(dest)
                try:
                    exists = dest.exists()
                except OSError:
                    exists = False
                if not exists:
                    errors.append(f"断链：{rel.as_posix()}:{lineno} → {target.strip()}")

    # 2) 孤立正文
    for md in md_files:
        rel = md.relative_to(kb)
        if is_category_body(rel) and md.resolve() not in linked_targets:
            warnings.append(f"孤立正文：{rel.as_posix()}（无任何链接指向；建议在分类索引或实体关联中补链接）")

    # 3) 空文件
    for p in files:
        rel = p.relative_to(kb).as_posix()
        try:
            zero = p.stat().st_size == 0
        except OSError:
            continue
        blank = p.suffix.lower() == ".md" and not read_text(p).strip()
        if zero or blank:
            warnings.append(f"空文件：{rel}")

    # 4/5) 机密错位 + 敏感未标
    for md in md_files:
        rel = md.relative_to(kb)
        text = read_text(md)
        marked = is_marked_confidential(text)
        first = rel.parts[0] if rel.parts else ""
        archive = is_archive_body(rel)
        sensitive = bool(ID_RE.search(text) or USCC_RE.search(text))
        in_index_zone = first in {"_索引", "_台账"} or rel.name == "索引总览.md"
        if marked and in_index_zone:
            errors.append(
                f"机密错位：{rel.as_posix()} 含【机密】但位于会被分发的索引/台账区；"
                f"打包按内容排除会造成分发包缺少该索引，应移入分类正文或 07 档案"
            )
        if archive and sensitive and not marked:
            warnings.append(f"敏感未标：{rel.as_posix()} 含疑似证件/信用代码但未标【机密】（07 档案建议整档标记）")
        if sensitive and not marked and not archive and is_category_body(rel):
            warnings.append(f"敏感未标：{rel.as_posix()} 含疑似身份证号/信用代码但无【机密】标记（疑似，需人工核对）")

    # 6) 台账日期
    ledger = kb / LEDGER_REL
    if ledger.exists():
        today = date.today()
        for lineno, cells in _parse_table(ledger):
            name = cells[0] if cells else "(未命名)"
            due_raw = cells[1] if len(cells) > 1 else ""
            m = DATE_RE.search(due_raw)
            if not m:
                warnings.append(f"台账日期：{LEDGER_REL.as_posix()} 第 {lineno} 行「{name}」到期日「{due_raw}」无法解析")
                continue
            try:
                due = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                warnings.append(f"台账日期：{LEDGER_REL.as_posix()} 第 {lineno} 行「{name}」到期日非法")
                continue
            if due < today:
                infos.append(f"已过期：{name}（到期 {due.isoformat()}，已过 {(today - due).days} 天）")
    else:
        infos.append(f"未找到台账 {LEDGER_REL.as_posix()}，跳过日期检查")

    return errors, warnings, infos, len(files), len(md_files)


def _parse_table(path: Path):
    """返回 Markdown 表格的数据行 [(真实行号, cells)]（跳过表头与分隔行）。"""
    rows = []
    for lineno, line in enumerate(read_text(path).splitlines(), 1):
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip().strip("`") for c in s.strip("|").split("|")]
        if len(cells) < 2:
            continue
        if cells[0] in ("条目名", "---", ":---", ""):
            continue
        if set(cells[0]) <= set("-: "):
            continue
        rows.append((lineno, cells))
    return rows


def render(errors, warnings, infos, n_files, n_md, kb: Path):
    lines = [
        "# 知识库健康检查报告",
        "",
        f"> 检查日期：{date.today().isoformat()}　|　知识库：{kb.name}",
        f"> 扫描文件：{n_files} 个（Markdown {n_md} 个）",
        f"> 结论：错误 {len(errors)} 项｜警告 {len(warnings)} 项｜提示 {len(infos)} 项",
        "",
        "> 说明：本报告只检查知识库自身的 Markdown 结构与密级标记，不读取源资料，也不改动任何文件。",
        "> 断链/机密错位需修复；孤立/空文件/敏感未标需人工确认（可能是有意为之）。",
        "",
    ]
    for title, items in (("## 错误（需修复）", errors),
                         ("## 警告（需人工确认）", warnings),
                         ("## 提示", infos)):
        lines += [title, ""]
        if items:
            lines += [f"- {x}" for x in items]
        else:
            lines.append("（无）")
        lines.append("")
    lines += ["---", "", "由 `scripts/lint.py` 生成；修复后重新运行以刷新。", ""]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description="知识库健康检查")
    p.add_argument("kb", help="知识库根目录")
    p.add_argument("-o", "--output", default=None, help="报告输出路径（默认 _日志/健康检查.md）")
    p.add_argument("--strict", action="store_true", help="有警告也返回非零退出码")
    args = p.parse_args()

    kb = Path(args.kb).resolve()
    if not kb.is_dir():
        print(f"知识库目录不存在：{kb}", file=sys.stderr)
        sys.exit(1)

    errors, warnings, infos, n_files, n_md = lint(kb)
    out = Path(args.output).resolve() if args.output else kb / INDEX_REL
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(errors, warnings, infos, n_files, n_md, kb), encoding="utf-8")

    print(f"健康检查完成：{out}")
    print(f"  错误 {len(errors)}｜警告 {len(warnings)}｜提示 {len(infos)}（文件 {n_files}，Markdown {n_md}）")
    if errors:
        sys.exit(2)
    if args.strict and warnings:
        sys.exit(2)


if __name__ == "__main__":
    main()
