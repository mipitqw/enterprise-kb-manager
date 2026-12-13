#!/usr/bin/env python3
"""本地 OCR 结果质量自检：判断本地识别是否"错误过多"，决定能否直接用。

纯本地代码分析，不调用任何云端服务、不消耗 token。判据：
  1. 乱码信号：替换符 U+FFFD、私有区字符、控制字符、常见 mojibake（锟斤拷/Ã¢/烫烫烫）。
  2. 文本密度：识别出的有效字符过少、连续重复字符过多（OCR 卡死特征）。
  3. 字段完整度（可选）：给定证照模板 key 或字段名清单，检查必要字段是否识别出来。

用法：
  python ocr_quality.py <本地OCR文本.md> [--template business_license]
                        [--fields "企业名称,法定代表人"] [--json]

输出：
  - stdout 人类可读报告（默认）或 JSON（--json）
  - 退出码：0=可用(accept)｜1=存疑(需人工/换图重扫, review)｜2=错误过多(建议转在线, retry_online)

转在线属云端服务、消耗 token：脚本只给建议，实际转在线须按 references/token-policy.md
取得用户授权。脚本本身绝不发起任何网络请求。
"""
import argparse
import json
import re
import sys
from pathlib import Path

try:
    from entity_templates import load_templates
except ImportError:
    load_templates = None

ACCEPT, REVIEW, RETRY = 0, 1, 2

# 常见 mojibake / 乱码特征词
MOJIBAKE = ["锟斤拷", "烫烫烫", "Ã", "Â", "å", "ç", "â€", "ï¿½", "\ufffe", "\uffff"]
REPLACEMENT = "\ufffd"
# 连续相同字符（OCR 卡死常见 6 连以上）
REPEAT_RE = re.compile(r"(.)\1{5,}")
# 合法常用字符：中日韩统一表意文字、ASCII 可见、常见中文标点、全角字符
CJK = "\u4e00-\u9fff"
COMMON_PUNCT = "，。！？、；：（）《》【】“”‘’—…·￥％／－＋"
ALLOWED_RE = re.compile(rf"[{CJK}A-Za-z0-9\s{re.escape(COMMON_PUNCT)}\-_.,!?;:'\"/()\[\]{{}}@#&*+=%$~]")


def private_use(ch: str) -> bool:
    o = ord(ch)
    return 0xE000 <= o <= 0xF8FF or 0xFDD0 <= o <= 0xFDEF or o in (0xFFFE, 0xFFFF)


def invalid_control(ch: str) -> bool:
    o = ord(ch)
    return o < 32 and ch not in "\n\t\r"


def normalize_field(name: str) -> str:
    """字段名归一：去空白、全角括号拆出别名（如 住所（地址）→ 住所 / 地址）。"""
    return re.sub(r"\s+", "", name)


def field_aliases(name: str):
    n = normalize_field(name)
    out = {n}
    # 括号里的别名也作为命中项
    for inner in re.findall(r"[（(]([^）)]+)[）)]", name):
        if inner.strip():
            out.add(normalize_field(inner))
    # 去括号主名
    out.add(re.sub(r"[（(][^）)]*[）)]", "", n))
    return {x for x in out if x}


def analyze(text: str, required_fields=None):
    """返回 (score, verdict, reasons, details)"""
    reasons = []
    details = {}
    n = len(text)
    details["总字符数"] = n

    if n == 0:
        return 0, "retry_online", ["OCR 输出为空"], details

    # 1) 乱码信号
    repl = text.count(REPLACEMENT)
    pua = sum(1 for c in text if private_use(c))
    ctrl = sum(1 for c in text if invalid_control(c))
    moji_hits = [m for m in MOJIBAKE if m in text]
    bad_chars = repl + pua + ctrl
    bad_ratio = bad_chars / n
    details.update({
        "替换符(U+FFFD)": repl,
        "私有区/异常字符": pua,
        "非法控制字符": ctrl,
        "异常字符占比": round(bad_ratio, 4),
        "mojibake命中": moji_hits,
    })

    hard = False
    if moji_hits:
        reasons.append(f"出现乱码特征词：{'、'.join(moji_hits)}")
        hard = True
    if repl and repl / n > 0.02:
        reasons.append(f"替换符占比 {repl/n:.1%} > 2%")
        hard = True
    if pua / n > 0.05:
        reasons.append(f"私有区/异常字符占比 {pua/n:.1%} > 5%")
        hard = True

    # 2) 文本密度 / 重复卡死
    # 有效字符 = 允许的常用字符
    effective = sum(1 for c in text if ALLOWED_RE.match(c))
    eff_ratio = effective / n
    details["常用字符占比"] = round(eff_ratio, 4)
    repeats = REPEAT_RE.findall(text)
    details["连续重复片段数"] = len(repeats)
    if eff_ratio < 0.7:
        reasons.append(f"非常用/乱码字符占比 {1-eff_ratio:.1%} > 30%")
        hard = True
    if n < 8:
        reasons.append(f"有效文本仅 {n} 字，疑似未识别出内容")
        hard = True
    if repeats:
        reasons.append(f"发现 {len(repeats)} 处连续重复字符（OCR 可能卡死）")

    # 3) 字段完整度（可选）
    if required_fields:
        norm_text = re.sub(r"\s+", "", text)
        missing = []
        for f in required_fields:
            aliases = field_aliases(f)
            if not any(a in norm_text for a in aliases):
                missing.append(f)
        details["应检字段数"] = len(required_fields)
        details["缺失字段"] = missing
        if missing:
            miss_ratio = len(missing) / len(required_fields)
            details["字段缺失率"] = round(miss_ratio, 4)
            if miss_ratio >= 0.5:
                reasons.append(f"必要字段缺失 {len(missing)}/{len(required_fields)}（≥50%）：{'、'.join(missing)}")
                hard = True
            elif miss_ratio >= 0.25:
                reasons.append(f"必要字段缺失 {len(missing)}/{len(required_fields)}：{'、'.join(missing)}")

    # 综合评分
    score = 100
    score -= min(60, int(bad_ratio * 1000))
    score -= min(20, int((1 - eff_ratio) * 100))
    score -= min(15, len(repeats) * 5)
    if required_fields:
        score -= min(40, int(details.get("字段缺失率", 0) * 60))
    score = max(0, score)
    details["质量分"] = score

    if hard or score < 60:
        verdict = "retry_online"
    elif score < 85:
        verdict = "review"
    else:
        verdict = "accept"
    if not reasons:
        reasons.append("未发现明显乱码或字段缺失信号")
    return score, verdict, reasons, details


def get_required_fields(args, text):
    fields = []
    if args.fields:
        fields = [x.strip() for x in args.fields.split(",") if x.strip()]
    elif args.template and load_templates:
        # 模板可能来自知识库配置；无 kb 时用内置
        tpls = load_templates(args.kb) if args.kb else load_templates(".")
        tpl = tpls.get(args.template)
        if tpl:
            fields = [f["name"] for f in tpl["fields"] if f.get("required")]
    elif args.template:
        from entity_templates import BUILTIN
        tpl = BUILTIN.get(args.template)
        if tpl:
            fields = [f["name"] for f in tpl["fields"] if f.get("required")]
    return fields


VERDICT_CN = {"accept": "可用", "review": "存疑", "retry_online": "错误过多，建议转在线"}


def main():
    p = argparse.ArgumentParser(description="本地 OCR 结果质量自检（纯本地，不联网）")
    p.add_argument("text", help="本地 OCR 输出的文本文件")
    p.add_argument("--template", default=None, help="证照模板 key（如 business_license），据此检查必要字段")
    p.add_argument("--fields", default=None, help="直接指定必要字段名，逗号分隔（覆盖 --template）")
    p.add_argument("--kb", default=None, help="知识库路径（读取自定义证照字段模板）")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    args = p.parse_args()

    path = Path(args.text)
    if not path.is_file():
        print(f"OCR 文本文件不存在：{path}", file=sys.stderr)
        sys.exit(1)
    text = path.read_text(encoding="utf-8", errors="replace")
    fields = get_required_fields(args, text)

    score, verdict, reasons, details = analyze(text, fields or None)
    exit_code = {"accept": ACCEPT, "review": REVIEW, "retry_online": RETRY}[verdict]

    if args.json:
        print(json.dumps({
            "file": str(path), "score": score, "verdict": verdict,
            "verdict_cn": VERDICT_CN[verdict], "reasons": reasons, "details": details,
        }, ensure_ascii=False, indent=2))
    else:
        print(f"OCR 质量自检：{path}")
        print(f"  质量分：{score}/100　结论：{VERDICT_CN[verdict]}（exit {exit_code}）")
        print("  判定依据：")
        for r in reasons:
            print(f"    - {r}")
        if fields:
            print(f"  检查字段：{'、'.join(fields)}")
        if verdict == "retry_online":
            print("\n  ⚠️ 本地识别错误过多。按 token-policy.md 向用户说明并请求授权后，"
                  "方可转在线 OCR（云端服务、消耗 token）；本脚本不联网。")
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
