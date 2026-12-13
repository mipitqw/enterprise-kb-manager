#!/usr/bin/env python3
"""按分类配置创建知识库目录骨架（含二级目录）+ 索引总览。

目录体系：共通目录 + 行业专属目录，支持二级。配置由 industry_templates.py 生成，
并经用户确认（confirmed_by_user=true）后才可建库。

Usage:
  python scaffold.py <知识库路径> --config <分类配置.json> [--force]
  python scaffold.py <知识库路径> [--name 企业名]     # 仅兜底：共通目录，无行业专属
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

COMMON = [
    ("01", "企业资料"), ("02", "财务资料"), ("03", "人事行政"),
    ("04", "法务合规"), ("05", "报表与台账"), ("06", "IT与信息安全"),
    ("07", "证照与实体档案"),
]
AUX = ["_索引", "_台账", "_备份", "_日志"]
DEFAULT_PRIORITY = ["07", "02", "04", "05", "01"]

OVERVIEW = """# {title} · 索引总览

> 建立日期：{today}
> 行业：{industry}　|　分类：{cat_count} 个一级类

## 分类导航

{catalog}

> 分类结构见 `_索引/分类配置.json`（共通目录 01–07 + 行业专属，支持二级）。
> 其中 `07-证照与实体档案` 集中存放营业执照、身份证等结构化档案，含完整敏感信息，打包默认排除。

## 问题路由表（问答时先查这里，省 token）

问答/出文档前先查下表定位应读文件，只读命中的文件，不扫描全库。建库与每次更新时维护：

| 高频问题 / 关键词 | 应读文件 | 分类 |
|---|---|---|
| （示例：营业执照信息、法人是谁） | `07-证照与实体档案/…` | 07 |
| （按实际资料补充，如"报价/价格"→价格表文件） | （路径） | （编号） |

> 没有命中路由表的问题，再按「分类导航」进对应分类目录查 `_索引/分类索引.md`。

## 使用说明

- 通过 `_索引/分类索引.md` 按分类检索，通过 `_索引/文件映射表.md` 按源文件反查；冲突见 `_索引/矛盾清单.md`；实体关系见 `_索引/实体关联.md`。
- 二级目录形如 `14.1-设计案例`，文件归入时记录完整编号。
- 问答与生成文档时，先查问题路由表 → 再读具体文件 → 逐条标注来源并做引用自检，避免全库扫描。
- 源资料文件夹只读；带【机密】标记的资料在打包时默认排除。
"""


def default_config(company):
    """兜底配置：只有共通目录，行业为 general 但未确认。"""
    return {
        "company": company or "",
        "industry": "general",
        "industry_name": "通用企业（兜底）",
        "updated_at": date.today().isoformat(),
        "confirmed_by_user": False,
        "categories": [
            {"id": i, "name": n, "source": "common", "children": []}
            for i, n in COMMON
        ],
        "priority": list(DEFAULT_PRIORITY),
        "removed_ids": [],
    }


def dirname(cid, name):
    return f"{cid}-{name}"


def main():
    p = argparse.ArgumentParser(description="按分类配置创建知识库目录骨架")
    p.add_argument("path", help="知识库根目录")
    p.add_argument("--name", default=None, help="企业名，用于索引总览标题")
    p.add_argument("--config", default=None, help="分类配置.json（由 industry_templates.py 生成）")
    p.add_argument("--force", action="store_true", help="即使配置未确认也强制建库（仅调试用）")
    args = p.parse_args()

    root = Path(args.path).resolve()
    cfg_path = root / "_索引" / "分类配置.json"

    if args.config:
        src = Path(args.config).resolve()
        config = json.loads(src.read_text(encoding="utf-8"))
        if not config.get("confirmed_by_user") and not args.force:
            print("配置尚未经用户确认（confirmed_by_user=false），拒绝建库。", file=sys.stderr)
            print("流程：industry_templates.py preview 输出目录 → 用户确认 → 将 confirmed_by_user 设为 true → 再建库。", file=sys.stderr)
            sys.exit(3)
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        if not cfg_path.exists():
            cfg_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        config = default_config(args.name)
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")

    root.mkdir(parents=True, exist_ok=True)
    for aux in AUX:
        (root / aux).mkdir(exist_ok=True)

    top_dirs = []
    for c in config["categories"]:
        d = dirname(c["id"], c["name"])
        top_dirs.append(d)
        (root / d).mkdir(exist_ok=True)
        (root / "_备份" / d).mkdir(exist_ok=True)
        for ch in c.get("children", []):
            (root / d / dirname(ch["id"], ch["name"])).mkdir(exist_ok=True)
            (root / "_备份" / d / dirname(ch["id"], ch["name"])).mkdir(exist_ok=True)

    company = config.get("company") or args.name
    title = f"{company}知识库" if company else root.name
    industry = config.get("industry_name") or "未指定"
    catalog = "\n".join(f"- [{d}/](./{d}/)" for d in top_dirs)
    overview = root / "索引总览.md"
    if not overview.exists():
        overview.write_text(
            OVERVIEW.format(title=title, today=date.today().isoformat(),
                            industry=industry, cat_count=len(top_dirs), catalog=catalog),
            encoding="utf-8",
        )

    sub_count = sum(len(c.get("children", [])) for c in config["categories"])
    print(f"知识库骨架已创建：{root}")
    print(f"  一级分类：{len(top_dirs)} 个　二级：{sub_count} 个")
    print(f"  行业：{industry}")
    print(f"  分类配置：{cfg_path}")
    print(f"  索引总览：{overview.name}")


if __name__ == "__main__":
    main()
