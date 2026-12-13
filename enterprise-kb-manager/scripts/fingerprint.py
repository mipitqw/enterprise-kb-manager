#!/usr/bin/env python3
"""文件清单与哈希指纹工具：建库、增量更新、源目录只读校验共用。

子命令：
  scan   扫描目录，输出文件清单 JSON（path/size/mtime/sha256）
  diff   对比旧清单与当前目录，输出 added/changed/removed
  guard  校验目录当前状态与基线清单一致（源目录只读自证）

Usage:
  python fingerprint.py scan <dir> [-o out.json] [--exclude 名称 ...]
  python fingerprint.py diff <old.json> <dir> [--exclude 名称 ...]
  python fingerprint.py guard <dir> <baseline.json> [--exclude 名称 ...]
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

CHUNK = 1 << 20  # 1 MiB

DEFAULT_EXCLUDES = {".git", ".DS_Store", "Thumbs.db", "desktop.ini"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def scan_dir(root: Path, excludes: set) -> dict:
    root = root.resolve()
    files = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if any(part in excludes for part in path.relative_to(root).parts):
            continue
        if path.name in excludes:
            continue
        st = path.stat()
        files[rel] = {
            "path": rel,
            "size": st.st_size,
            "mtime": int(st.st_mtime),
            "sha256": sha256_file(path),
        }
    return {
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "root": str(root),
        "count": len(files),
        "files": files,
    }


def load_manifest(path: Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if "files" not in data or not isinstance(data["files"], dict):
        raise ValueError(f"清单格式不正确：{path}")
    return data


def cmd_scan(args):
    manifest = scan_dir(Path(args.dir), set(args.exclude) | DEFAULT_EXCLUDES)
    text = json.dumps(manifest, ensure_ascii=False, indent=2)
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"已写入清单：{out}（{manifest['count']} 个文件）")
    else:
        print(text)


def cmd_diff(args):
    old = load_manifest(Path(args.old))
    new = scan_dir(Path(args.dir), set(args.exclude) | DEFAULT_EXCLUDES)
    of, nf = old["files"], new["files"]
    added = sorted(set(nf) - set(of))
    removed = sorted(set(of) - set(nf))
    # changed 只以 sha256 为准（与 guard 统一）：文件被 touch 仅 mtime 变不算内容变化。
    common = set(nf) & set(of)
    changed = sorted(k for k in common if nf[k]["sha256"] != of[k]["sha256"])
    # mtime 变化仅作提示，不参与 changed 判定，避免无意义重处理。
    mtime_changed = sorted(
        k for k in common
        if nf[k]["mtime"] != of[k]["mtime"] and nf[k]["sha256"] == of[k]["sha256"]
    )
    print(json.dumps({
        "added": added,
        "changed": changed,
        "removed": removed,
        "mtime_changed_only": mtime_changed,
        "unchanged_count": len(common) - len(changed),
    }, ensure_ascii=False, indent=2))


def cmd_guard(args):
    baseline = load_manifest(Path(args.baseline))
    current = scan_dir(Path(args.dir), set(args.exclude) | DEFAULT_EXCLUDES)
    bf, cf = baseline["files"], current["files"]
    added = sorted(set(cf) - set(bf))
    removed = sorted(set(bf) - set(cf))
    changed = sorted(
        k for k in (set(cf) & set(bf))
        if cf[k]["sha256"] != bf[k]["sha256"]
    )
    if added or removed or changed:
        print("源目录与基线不一致（本 skill 承诺不改动源目录，请核查外部改动）：", file=sys.stderr)
        print(json.dumps({"added": added, "removed": removed, "changed_content": changed},
                         ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(2)
    print(f"源目录未被改动（{len(cf)} 个文件校验一致）")


def main():
    p = argparse.ArgumentParser(description="文件清单与哈希指纹工具")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scan", help="扫描目录生成清单 JSON")
    s.add_argument("dir")
    s.add_argument("-o", "--output")
    s.add_argument("--exclude", nargs="*", default=[])
    s.set_defaults(func=cmd_scan)

    d = sub.add_parser("diff", help="对比旧清单与当前目录")
    d.add_argument("old")
    d.add_argument("dir")
    d.add_argument("--exclude", nargs="*", default=[])
    d.set_defaults(func=cmd_diff)

    g = sub.add_parser("guard", help="校验目录未被改动")
    g.add_argument("dir")
    g.add_argument("baseline")
    g.add_argument("--exclude", nargs="*", default=[])
    g.set_defaults(func=cmd_guard)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
