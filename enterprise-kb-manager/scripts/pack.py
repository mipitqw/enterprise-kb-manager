#!/usr/bin/env python3
"""按岗位预设打包知识库为 zip，默认排除备份/日志/清单/机密资料。

预设包含分类见 references/packaging.md。
机密过滤：扫描 .md 文件内容，含「【机密】」标记即视为机密并排除。

Usage:
  python pack.py <知识库路径> -o <输出.zip> [--preset sales|executive|finance|tech|admin] [--include 01 08]
"""
import argparse
import json
import sys
import zipfile
from datetime import date
from pathlib import Path

ALL = "ALL"

ALL_CATS = [f"{i:02d}" for i in range(1, 14)]

PRESETS = {
    "executive": ALL,
    "sales": ["01", "05", "08", "10", "11", "12"],
    "finance": ["02", "03", "04", "11"],
    "tech": ["01", "06", "09", "13"],
    "admin": ["02", "03", "13"],
}

# 07-证照与实体档案：含身份证号/信用代码等敏感信息，默认硬排除；
# 仅当用户显式 --include 07 时才纳入（视为知情授权）。见 references/entity-records.md。
SENSITIVE_CAT = "07"

CONFIG_PATH = "_索引/分类配置.json"


def enabled_ids(kb: Path):
    """读取分类配置返回启用编号集合；配置缺失时回退为目录里实际存在的编号。"""
    cfg = kb / CONFIG_PATH
    if cfg.exists():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
            return {c["id"] for c in data.get("categories", [])}
        except (ValueError, KeyError, TypeError):
            pass
    return {p.name[:2] for p in kb.iterdir() if p.is_dir() and p.name[:2].isdigit()}
PRESET_NAMES = {
    "executive": "管理层", "sales": "销售", "finance": "财务",
    "tech": "技术", "admin": "行政",
}

EXCLUDE_DIRS = {"_备份", "_日志"}
EXCLUDE_FILES = {"文件清单.json"}
CONFIDENTIAL_MARK = "【机密】"


def is_confidential(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return CONFIDENTIAL_MARK in text


def collect(kb: Path, include_prefixes, allow_sensitive=False):
    """返回 (纳入的 relative Path 列表, 排除的机密相对路径列表)。"""
    included, confidential = [], []
    for path in sorted(kb.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(kb)
        parts = rel.parts
        if any(p in EXCLUDE_DIRS for p in parts):
            continue
        if path.name in EXCLUDE_FILES:
            continue
        # _索引 下只保留非清单文件（分类索引、映射表等）
        first = parts[0]
        if first.startswith("_"):
            if first != "_索引":
                continue
        else:
            # 07-证照与实体档案：默认硬排除，即使预设/ALL 命中也不纳入
            if first.startswith(SENSITIVE_CAT + "-") and not allow_sensitive:
                confidential.append(rel.as_posix())
                continue
            # 普通分类目录：编号前两位匹配包含列表
            if not any(first.startswith(p + "-") for p in include_prefixes):
                continue
        if is_confidential(path):
            confidential.append(rel.as_posix())
            continue
        included.append(rel)
    return included, confidential


def main():
    p = argparse.ArgumentParser(description="按岗位预设打包知识库")
    p.add_argument("kb", help="知识库根目录")
    p.add_argument("-o", "--output", required=True, help="输出 zip 路径")
    p.add_argument("--preset", choices=list(PRESETS), default=None)
    p.add_argument("--include", nargs="*", default=None, help="直接指定分类编号，如 01 08")
    args = p.parse_args()

    kb = Path(args.kb).resolve()
    if not kb.is_dir():
        print(f"知识库目录不存在：{kb}", file=sys.stderr)
        sys.exit(1)

    enabled = enabled_ids(kb)
    if args.include:
        prefixes = [x.zfill(2) for x in args.include]
        preset_label = "自定义：" + "、".join(prefixes)
    elif args.preset:
        sel = PRESETS[args.preset]
        prefixes = sorted(enabled) if sel == ALL else sel
        preset_label = PRESET_NAMES[args.preset] + ("（全部启用类）" if sel == ALL else "")
    else:
        print("请指定 --preset 或 --include", file=sys.stderr)
        sys.exit(1)

    # 只有用户显式 --include 07 才允许纳入敏感证照档案（知情授权）
    allow_sensitive = bool(args.include) and SENSITIVE_CAT in [x.zfill(2) for x in args.include]
    included, confidential = collect(kb, prefixes, allow_sensitive=allow_sensitive)
    include_names = [c for c in sorted(kb.iterdir()) if c.is_dir() and c.name[:2] in prefixes]
    exclude_names = [c.name for c in sorted(kb.iterdir())
                     if c.is_dir() and c.name[:2].isdigit() and c.name[:2] not in prefixes]

    note = (
        f"# 分发说明\n\n"
        f"- 知识库：{kb.name}\n"
        f"- 打包日期：{date.today().isoformat()}\n"
        f"- 岗位/预设：{preset_label}\n"
        f"- 包含分类：{'、'.join(c.name for c in include_names) or '（仅索引）'}\n"
        f"- 排除分类：{'、'.join(exclude_names) or '无'}\n"
        f"- 默认排除：_备份/、_日志/、文件清单.json、07-证照与实体档案（含敏感信息，除非显式 --include 07）\n"
        f"- 排除的机密文件数：{len(confidential)}\n"
    )
    if confidential:
        note += "\n## 被排除的机密文件\n\n" + "\n".join(f"- {x}" for x in confidential) + "\n"

    out = Path(args.output).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in included:
            z.write(kb / rel, rel.as_posix())
        z.writestr("分发说明.md", note)

    print(f"打包完成：{out}")
    print(f"  纳入文件：{len(included)} 个｜排除机密：{len(confidential)} 个")
    print(f"  岗位/预设：{preset_label}")


if __name__ == "__main__":
    main()
