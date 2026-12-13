#!/usr/bin/env python3
"""行业模板库：共通目录 + 18 个行业专属目录（支持二级）。

子命令：
  list                 列出所有行业 id 与名称
  show <id>            输出某行业的专属目录（含二级）
  preview <id>         输出「共通 + 该行业专属」完整目录预览（供用户确认）
  config <id>          生成分类配置 JSON（供 scaffold.py --config 使用）

Usage:
  python industry_templates.py list
  python industry_templates.py show realestate
  python industry_templates.py preview realestate [--company 某某公司]
  python industry_templates.py config realestate [--company 某某公司] [-o 配置.json]
"""
import argparse
import json
import sys
from datetime import date

COMMON = [
    ("01", "企业资料"), ("02", "财务资料"), ("03", "人事行政"),
    ("04", "法务合规"), ("05", "报表与台账"), ("06", "IT与信息安全"),
    ("07", "证照与实体档案"),
]

# 每个行业的专属一级类，从编号 14 起顺序分配；children 为二级子类名列表。
INDUSTRIES = {
    "manufacturing": ("制造业", [
        "生产管理", "质量体系", "设备管理", "工艺文件", "供应链采购", "安全生产",
    ]),
    "retail": ("零售/电商", [
        "商品管理", "店铺运营", "营销活动", "客服话术", "会员管理", "平台规则",
    ]),
    "software": ("软件与信息技术", [
        "研发管理", "版本发布", "接口文档", "测试质量", "运维部署", "产品需求",
    ]),
    "consulting": ("专业服务（咨询/会计/审计）", [
        "项目交付", "方法论", "客户管理", "专业报告", "收费标准",
    ]),
    "legal": ("法律服务（律所）", [
        ("案件管理", ["民事案件", "刑事案件", "商事案件"]),
        "客户管理", "法律文书", "判例研究",
    ]),
    "construction": ("建筑/工程", [
        "项目管理", "工程图纸", "招投标", "施工安全", "竣工验收", "供应商",
    ]),
    "realestate": ("房地产", [
        "项目开发", "营销策划", "客户管理",
        ("家居装修", ["设计案例", "施工工艺", "材料清单"]),
        ("装修建材", ["产品目录", "供应商", "价格体系"]),
        "物业管理",
    ]),
    "medical": ("医疗健康", [
        "临床业务", "药品器械", "患者管理", "合规资质", "科研教学",
    ]),
    "education": ("教育", [
        "课程体系", "教学教研", "学员管理", "招生营销", "师资管理",
    ]),
    "finance": ("金融/保险", [
        "产品条款", "客户管理", "合规风控", "投资研究", "理赔业务",
    ]),
    "food": ("餐饮/食品", [
        "菜品配方", "门店运营", "供应链管理", "食品安全", "会员营销",
    ]),
    "logistics": ("物流/仓储/供应链", [
        "承运商管理", "仓储作业", "运输调度", "客户管理", "成本核算",
    ]),
    "media": ("传媒/广告/文化", [
        "创意作品", "客户提案", "媒介资源", "项目执行", "版权管理",
    ]),
    "automotive": ("汽车", [
        "车型资料", "销售政策", "售后服务", "配件管理", "经销商管理",
    ]),
    "agriculture": ("农业", [
        "种养殖技术", "农资采购", "生产管理", "销售渠道", "质量追溯",
    ]),
    "chemical": ("化工/材料", [
        "配方工艺", "安全环保", "设备设施", "质量检测", "供应商管理",
    ]),
    "hrservice": ("人力资源服务", [
        "候选人管理", "客户需求", "招聘流程", "薪酬核算", "合同管理",
    ]),
    "general": ("通用企业（兜底）", [
        "产品与服务", "客户管理", "项目管理", "市场营销", "行业知识",
    ]),
}

START_ID = 14


def parse_entries(entries):
    """返回 [(一级名, [二级名...]), ...]，编号从 START_ID 起分配。"""
    result = []
    for e in entries:
        if isinstance(e, tuple):
            result.append((e[0], list(e[1])))
        else:
            result.append((e, []))
    return result


def build_categories(industry_id):
    """返回完整 categories 列表（共通 + 行业专属，含二级编号）。"""
    cats = [{"id": i, "name": n, "source": "common", "children": []} for i, n in COMMON]
    entries = parse_entries(INDUSTRIES[industry_id][1])
    num = START_ID
    for name, subs in entries:
        cid = f"{num:02d}"
        children = [
            {"id": f"{cid}.{j+1}", "name": sub}
            for j, sub in enumerate(subs)
        ]
        cats.append({"id": cid, "name": name, "source": "industry", "children": children})
        num += 1
    return cats, num


def build_config(industry_id, company):
    cats, _ = build_categories(industry_id)
    return {
        "company": company or "",
        "industry": industry_id,
        "industry_name": INDUSTRIES[industry_id][0],
        "updated_at": date.today().isoformat(),
        "confirmed_by_user": False,
        "categories": cats,
        "priority": ["02", "04", "05", "01"],
        "removed_ids": [],
    }


def render_preview(industry_id, company):
    cats, _ = build_categories(industry_id)
    name = INDUSTRIES[industry_id][0]
    title = f"{company}知识库" if company else f"{{企业名}}知识库（行业：{name}）"
    lines = [
        f"# 待确认目录 · {title}",
        "",
        f"> 行业：{name}　|　共通 {len(COMMON)} 类 + 专属 {len(cats)-len(COMMON)} 类",
        "",
        "## 共通目录（所有企业必有）",
        "",
    ]
    for c in cats:
        if c["source"] != "common":
            continue
        lines.append(f"- `{c['id']}-{c['name']}`")
    lines += ["", "## 行业专属目录", ""]
    for c in cats:
        if c["source"] != "industry":
            continue
        lines.append(f"- `{c['id']}-{c['name']}`")
        for ch in c["children"]:
            lines.append(f"    - `{ch['id']}-{ch['name']}`")
    lines += [
        "",
        "---",
        "",
        "**请确认这份目录**：可直接说“删掉 X 类”“加一个 Y 类”“把 Z 改名为 W”“在 A 下加二级目录 B/C”。",
        "确认无误后才会正式建立知识库。",
    ]
    return "\n".join(lines)


def cmd_list(args):
    print("行业 id 列表：\n")
    for k, (name, _) in INDUSTRIES.items():
        print(f"  {k:14s} {name}")


def cmd_show(args):
    if args.id not in INDUSTRIES:
        print(f"未知行业 id：{args.id}（用 list 查看）", file=sys.stderr)
        sys.exit(1)
    cats, _ = build_categories(args.id)
    print(f"【{INDUSTRIES[args.id][0]}】专属目录：\n")
    for c in cats:
        if c["source"] != "industry":
            continue
        print(f"  {c['id']}-{c['name']}")
        for ch in c["children"]:
            print(f"      {ch['id']}-{ch['name']}")


def cmd_preview(args):
    if args.id not in INDUSTRIES:
        print(f"未知行业 id：{args.id}（用 list 查看）", file=sys.stderr)
        sys.exit(1)
    print(render_preview(args.id, args.company))


def cmd_config(args):
    if args.id not in INDUSTRIES:
        print(f"未知行业 id：{args.id}（用 list 查看）", file=sys.stderr)
        sys.exit(1)
    cfg = build_config(args.id, args.company)
    text = json.dumps(cfg, ensure_ascii=False, indent=2)
    if args.output:
        from pathlib import Path
        out = Path(args.output).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"配置已写入：{out}")
    else:
        print(text)


def main():
    p = argparse.ArgumentParser(description="行业模板库：共通目录 + 行业专属目录")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="列出所有行业").set_defaults(func=cmd_list)

    sh = sub.add_parser("show", help="输出某行业专属目录")
    sh.add_argument("id")
    sh.set_defaults(func=cmd_show)

    pv = sub.add_parser("preview", help="输出完整目录预览供用户确认")
    pv.add_argument("id")
    pv.add_argument("--company", default=None)
    pv.set_defaults(func=cmd_preview)

    cf = sub.add_parser("config", help="生成分类配置 JSON")
    cf.add_argument("id")
    cf.add_argument("--company", default=None)
    cf.add_argument("-o", "--output", default=None)
    cf.set_defaults(func=cmd_config)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
