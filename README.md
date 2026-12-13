# enterprise-kb-manager · 企业知识库管理

<p align="center">
  <img src="enterprise-kb-manager/assets/avatar.png" width="150" alt="enterprise-kb-manager avatar">
</p>

<p align="center">
把企业零散资料（文档、表格、录音、图片、设计稿、视频、证照）整理成<strong>可检索、可问答、可维护、可追溯、权限清晰</strong>的 Markdown 知识库。
</p>

<p align="center">
<code>WorkBuddy Skill</code> · <code>v1.9.0</code> · 中文
</p>

---

## 它解决什么问题

企业资料通常散在网盘、微信、邮箱、U 盘、纸质扫描件里：同一份合同有三个版本没人说得清哪份有效；要用营业执照时翻半小时；新人接手，前人的资料谁也不敢删。

这个 Skill 把这些资料一次性收拢成**一套纯 Markdown 的本地知识库**——用任何编辑器都能看，用任何搜索都能查，用 Git 就能做版本管理，不锁定任何厂商。

## 核心能力

| 能力 | 说明 |
|---|---|
| **行业化建库** | 内置 18 个行业目录模板（房地产模板下另有家居装修 / 装修建材二级目录），先出完整目录给你确认，确认后才动手建 |
| **多格式入库** | 文档转 Markdown、表格分「在用 / 历史」处理、录音全量转录、图片 OCR 后写正文、视频按用途分三档处理 |
| **证照与实体档案** | 营业执照、身份证、合同、客户、供应商、资质许可证**不只识别，而是结构化归档**：一证一档、字段模板抽取、双向链接、敏感字段打【机密】 |
| **到期台账** | 自动扫描有期限资料（证照 / 资质 / 合同 / 保修 / 证书），按到期日排序生成提醒清单 |
| **增量更新** | 文件指纹比对，只处理新增与变更，不重复劳动 |
| **知识库问答** | 先查索引路由表再读正文，省 token 的检索路径；支持基于知识库生成文档 |
| **按岗位打包** | 按岗位职责裁剪目录与密级，打成分发包，机密默认排除 |
| **无感召回** | 登记到长期记忆后，用户提到已登记企业的触发词自动检索对应库，不走建库流程 |
| **健康检查** | 扫描死链、断链、字段缺失、命名违规、密级遗漏 |

## 设计原则（铁律）

1. **源文件夹只读** —— 绝不删除、修改、移动源资料，建库前后做哈希快照自证。
2. **不编纂** —— 每条内容必须可追溯到源文件或用户明确提供的信息，没有依据就不写。
3. **不猜** —— 只在无法判断分类、用途或密级时才问；能判断的按规则处理并在 `_日志/` 记录推断依据。
4. **省 token 优先** —— 本地能做的不调云端；OCR 质量不达标要先说明并获当次授权才转在线。
5. **全程中文** —— 正文说明一律中文，但文件名、品牌名、型号、原文引用保留原样以保证可追溯。

## 目录结构

```
enterprise-kb-manager/
├── SKILL.md                     # 主入口：角色、铁律、决策树、五段工作流
├── references/                  # 按需加载的细则（省 token）
│   ├── categories.md            # 分类归属与优先级规则
│   ├── file-handling.md         # 各类型文件的处理细则
│   ├── entity-records.md        # 证照/合同/客户/供应商结构化归档
│   ├── incremental-update.md    # 增量更新与指纹比对
│   ├── retrieval.md             # 省 token 检索读法
│   ├── packaging.md             # 按岗位打包分发
│   ├── auto-recall.md           # 长期记忆登记与自动召回
│   ├── token-policy.md          # 本地优先的转录/识别能力决策
│   └── trigger-tests.md         # 触发词回归测试样例
├── scripts/                     # 纯 Python 标准库，无第三方依赖
│   ├── industry_templates.py    # 18 行业目录模板：list / preview / config
│   ├── scaffold.py              # 按确认后的配置建库
│   ├── entity_templates.py      # 实体字段模板
│   ├── build_entity_index.py    # 实体关联索引 + 字段完整性检查
│   ├── fingerprint.py           # 文件指纹，用于增量比对与去重
│   ├── check_expiry.py          # 到期资料扫描
│   ├── ocr_quality.py           # 本地 OCR 结果质量自检
│   ├── pack.py                  # 按岗位打包分发
│   ├── lint.py                  # 知识库健康检查
│   └── write_memory.py          # 写入长期记忆（触发词登记）
└── assets/
    └── avatar.png               # Skill 头像
```

建出来的知识库长这样：

```
{企业名}知识库/
├── 索引总览.md             # 路由表：先看这里再决定读哪个文件
├── 01-企业资料/  02-财务资料/  03-人事行政/  04-法务合规/
├── 05-报表与台账/  06-IT与信息安全/  07-证照与实体档案/
├── 14-…  行业专属目录（含二级，如房地产：项目开发 / 营销策划 /
│          客户管理 / 家居装修 / 装修建材 / 物业管理）
├── _索引/                  # 各类索引、文件清单、实体关联、矛盾清单
├── _台账/                  # 到期清单、时间台账
├── _备份/                  # 原件留档
└── _日志/                  # 变更记录、推断依据、健康检查
```

## 安装

把 `enterprise-kb-manager/` 整个目录放进 WorkBuddy 的用户级 skills 目录：

```bash
git clone https://github.com/mipitqw/enterprise-kb-manager.git
mkdir -p ~/.workbuddy/skills
cp -r enterprise-kb-manager/enterprise-kb-manager ~/.workbuddy/skills/
```

放好后重开会话即可被识别。项目级安装则放到 `{项目}/.workbuddy/skills/`。

## 快速开始

直接用自然语言说：

- 「把 `D:\公司资料` 建成知识库」→ 走完整建库流程（会先出目录让你确认）
- 「把新到的资质文件加进知识库」→ 走增量更新
- 「我们公司营业执照什么时候到期」→ 查台账
- 「给销售岗打一个资料包」→ 按岗位打包
- 「我们公司的主要供应商有哪几家」→ 检索已建知识库作答

脚本可单独调用，全部只用 Python 标准库：

```bash
python scripts/industry_templates.py list
python scripts/industry_templates.py preview realestate --company 某某装饰
python scripts/industry_templates.py config  realestate --company 某某装饰 -o config.json
python scripts/scaffold.py "D:/某某装饰知识库" --config config.json
python scripts/lint.py "D:/某某装饰知识库"
```

## 兼容性

- 产物是纯 Markdown + 相对链接，Obsidian / Typora / VS Code / Git 均可直接用
- 脚本只依赖 Python 3.8+ 标准库，不装第三方包、不联网
- 本地 OCR / 转录能力按环境实际探测，探测不到会先征询再决定，绝不擅自调用云端

## 版本

当前 **v1.9.0**。变更记录见 commit 历史。

## 许可

本仓库未附加开源许可证，默认保留所有权利。如需商用或二次分发，请先联系作者。
