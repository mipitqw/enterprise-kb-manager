#!/usr/bin/env python3
"""证照 / 实体结构化字段模板库。

内置模板：营业执照、身份证、合同、客户资料、供应商资料、资质/许可证。
支持知识库内 _索引/证照字段模板.json 覆盖或扩展（内置为默认，配置为优先）。

子命令：
  list                       列出所有内置模板 key 与名称
  show <key>                 输出某模板的字段清单与关联定义
  init-config [-o 路径]       生成可编辑的默认配置文件（含全部内置模板）

供其他脚本调用：
  load_templates(kb_path) -> dict   读配置（存在则用，否则内置），返回 {key: template}
  find_link_specs(tpl) -> list      返回该模板需要建立关联的字段定义

Usage:
  python entity_templates.py list
  python entity_templates.py show business_license
  python entity_templates.py init-config -o <知识库>/_索引/证照字段模板.json
"""
import argparse
import json
import sys
from pathlib import Path

CONFIG_REL = Path("_索引") / "证照字段模板.json"

# 字段 type: text / date / money / number / derived
# derived 字段需带 derive_from（来源字段）与 derive_note（推导说明）
# links: 需要建立关联的字段，target 为目标实体 key，hint 为关联提示
BUILTIN = {
    "business_license": {
        "name": "营业执照",
        "entity_type": "organization",
        "fields": [
            {"name": "企业名称", "type": "text", "required": True},
            {"name": "统一社会信用代码", "type": "text", "required": True},
            {"name": "法定代表人", "type": "text", "required": True},
            {"name": "注册资本", "type": "money", "required": True},
            {"name": "成立日期", "type": "date", "required": True},
            {"name": "经营范围", "type": "text", "required": True},
            {"name": "住所（地址）", "type": "text", "required": True},
            {"name": "时间/营业期限", "type": "text", "required": True,
             "note": "对应原始需求中的“时间”字段；记录营业执照的营业期限起止或有效期"},
        ],
        "links": [
            {"field": "法定代表人", "target": "id_card",
             "hint": "关联该法定代表人本人的身份证档案"},
        ],
    },
    "id_card": {
        "name": "身份证",
        "entity_type": "person",
        "fields": [
            {"name": "姓名", "type": "text", "required": True},
            {"name": "出生日期", "type": "date", "required": False,
             "note": "身份证正面通常含出生日期；作为年龄的推导来源，建议记录"},
            {"name": "年龄", "type": "derived", "required": True,
             "derive_from": "出生日期",
             "derive_note": "由出生日期推算，须标注截至日期，如“由出生日期 1990-01-01 推算，截至 2026-12-13”"},
            {"name": "身份证号", "type": "text", "required": True, "sensitive": True},
            {"name": "住所", "type": "text", "required": True},
            {"name": "发证机关", "type": "text", "required": True},
            {"name": "有效期", "type": "text", "required": True},
        ],
        "links": [
            {"field": "姓名", "target": "business_license",
             "hint": "若此人为某企业法定代表人，关联其企业营业执照档案"},
        ],
    },
    "contract": {
        "name": "合同",
        "entity_type": "business",
        "fields": [
            {"name": "合同名称", "type": "text", "required": True},
            {"name": "合同编号", "type": "text", "required": False},
            {"name": "甲方", "type": "text", "required": True},
            {"name": "乙方", "type": "text", "required": True},
            {"name": "甲方法定代表人", "type": "text", "required": False},
            {"name": "乙方法定代表人", "type": "text", "required": False},
            {"name": "签订日期", "type": "date", "required": False},
            {"name": "生效日期", "type": "date", "required": False},
            {"name": "到期日期", "type": "date", "required": False},
            {"name": "合同金额", "type": "money", "required": False},
            {"name": "标的/内容", "type": "text", "required": True},
        ],
        "links": [
            {"field": "甲方", "target": "business_license", "hint": "关联甲方企业营业执照"},
            {"field": "乙方", "target": "business_license", "hint": "关联乙方企业营业执照"},
            {"field": "甲方法定代表人", "target": "id_card", "hint": "关联甲方法人身份证"},
            {"field": "乙方法定代表人", "target": "id_card", "hint": "关联乙方法人身份证"},
        ],
    },
    "customer": {
        "name": "客户资料",
        "entity_type": "business",
        "fields": [
            {"name": "客户名称", "type": "text", "required": True},
            {"name": "统一社会信用代码", "type": "text", "required": False},
            {"name": "所属行业", "type": "text", "required": False},
            {"name": "客户等级", "type": "text", "required": False},
            {"name": "对接人", "type": "text", "required": True},
            {"name": "对接人职务", "type": "text", "required": False},
            {"name": "联系电话", "type": "text", "required": False},
            {"name": "地址", "type": "text", "required": False},
        ],
        "links": [
            {"field": "客户名称", "target": "business_license", "hint": "关联客户企业营业执照"},
            {"field": "对接人", "target": "id_card", "hint": "关联客户对接人证件"},
        ],
    },
    "supplier": {
        "name": "供应商资料",
        "entity_type": "business",
        "fields": [
            {"name": "供应商名称", "type": "text", "required": True},
            {"name": "统一社会信用代码", "type": "text", "required": False},
            {"name": "联系人", "type": "text", "required": True},
            {"name": "联系电话", "type": "text", "required": False},
            {"name": "供货类别", "type": "text", "required": False},
            {"name": "合作起始日", "type": "date", "required": False},
            {"name": "资质证照", "type": "text", "required": False},
            {"name": "地址", "type": "text", "required": False},
        ],
        "links": [
            {"field": "供应商名称", "target": "business_license", "hint": "关联供应商企业营业执照"},
            {"field": "联系人", "target": "id_card", "hint": "关联供应商联系人证件"},
            {"field": "资质证照", "target": "qualification", "hint": "关联供应商的资质/许可证档案"},
        ],
    },
    "qualification": {
        "name": "资质/许可证",
        "entity_type": "business",
        "fields": [
            {"name": "证书名称", "type": "text", "required": True},
            {"name": "证书编号", "type": "text", "required": False},
            {"name": "持证主体", "type": "text", "required": True},
            {"name": "发证机关", "type": "text", "required": False},
            {"name": "发证日期", "type": "date", "required": False},
            {"name": "有效期至", "type": "date", "required": False},
            {"name": "资质等级", "type": "text", "required": False},
            {"name": "许可范围", "type": "text", "required": False},
        ],
        "links": [
            {"field": "持证主体", "target": "business_license", "hint": "关联持证企业营业执照"},
        ],
    },
}


def load_templates(kb_path):
    """读知识库配置；存在则用配置（可增补/覆盖内置），否则返回内置。"""
    cfg = Path(kb_path) / CONFIG_REL
    result = json.loads(json.dumps(BUILTIN, ensure_ascii=False))  # deep copy
    if cfg.exists():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
            user_tpls = data.get("templates", data)
            for key, tpl in user_tpls.items():
                if key.startswith("_"):
                    continue
                if isinstance(tpl, dict) and "fields" in tpl:
                    result[key] = tpl
        except (ValueError, OSError) as e:
            print(f"警告：模板配置读取失败，使用内置模板：{e}", file=sys.stderr)
    return result


def find_link_specs(tpl):
    return tpl.get("links", [])


def cmd_list(args):
    print("内置证照/实体模板：\n")
    for key, tpl in BUILTIN.items():
        req = sum(1 for f in tpl["fields"] if f.get("required"))
        print(f"  {key:18s} {tpl['name']:8s} 字段 {len(tpl['fields'])}（必要 {req}）")


def cmd_show(args):
    if args.key not in BUILTIN:
        print(f"未知模板 key：{args.key}（用 list 查看）", file=sys.stderr)
        sys.exit(1)
    tpl = BUILTIN[args.key]
    print(f"【{tpl['name']}】entity_type={tpl['entity_type']}\n")
    print("字段清单：")
    for f in tpl["fields"]:
        marks = []
        if f.get("required"):
            marks.append("必要")
        if f.get("sensitive"):
            marks.append("敏感")
        if f.get("type") == "derived":
            marks.append("推导")
        tag = f"（{'/'.join(marks)}）" if marks else ""
        print(f"  - {f['name']} [{f['type']}]{tag}")
        if f.get("derive_note"):
            print(f"      {f['derive_note']}")
        if f.get("note"):
            print(f"      注：{f['note']}")
    if tpl.get("links"):
        print("\n关联定义：")
        for lk in tpl["links"]:
            print(f"  - {lk['field']} → {lk['target']}　{lk['hint']}")


def cmd_init_config(args):
    data = {
        "_说明": "本文件可编辑：修改字段清单或新增证照类型。skill 优先读本文件，未定义项回退内置模板。",
        "_字段type": "text / date / money / number / derived；derived 需带 derive_from 与 derive_note",
        "_关联": "links 中 field 为目标字段名，target 为关联到的模板 key，hint 为提示",
        "templates": BUILTIN,
    }
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if args.output:
        out = Path(args.output).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists():
            print(f"配置已存在，未覆盖：{out}", file=sys.stderr)
            sys.exit(2)
        out.write_text(text, encoding="utf-8")
        print(f"配置已写入：{out}")
    else:
        print(text)


def main():
    p = argparse.ArgumentParser(description="证照/实体结构化字段模板库")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="列出所有模板").set_defaults(func=cmd_list)

    sh = sub.add_parser("show", help="输出某模板字段清单")
    sh.add_argument("key")
    sh.set_defaults(func=cmd_show)

    ic = sub.add_parser("init-config", help="生成可编辑的默认配置")
    ic.add_argument("-o", "--output", default=None)
    ic.set_defaults(func=cmd_init_config)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
