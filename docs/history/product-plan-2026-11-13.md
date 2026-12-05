# 应用语言学研究技能包

Applied Linguistics Research Skill Pack

**产品与技术方案**

## 1. 项目概述

开发面向**应用语言学**的模块化 Agent Skill Pack。用户选择研究方向、论文操作、研究方法、文章类型及目标期刊，系统自动装配对应规则，完成论文写作、修改、审查与投稿准备。

**核心设计：** 统一入口（`apling`）+ 独立任务 Skills + 领域/方法规则 + 目标期刊档案。按 Agent Skills 格式组织，共用业务规则、脚本与输出协议。

**主要交付：** 修订稿或诊断报告、修改差异、实质修改记录、证据核验结果、期刊适配建议。默认另存文件；Markdown 为首期格式，Word 修订稿在阶段三交付。

**首期使用场景：** 研究者提供已有英文稿件、相关章节与参考文献，完成“章节诊断 → 修改建议 → 差异与证据复核”。第一阶段不承担完整论文生成、统计重分析或自动投稿。本文是待实施方案，功能与测试结果须在实现后验证。

## 2. 功能分类

### 2.1 研究方向（Field）

| ID | 方向 | 专业侧重 |
|---|---|---|
| `sla` | Second Language Acquisition | 输入、互动、反馈、习得（acquisition）与表现（performance）区分 |
| `assessment` | Language Testing & Assessment | 效度、信度、评分一致性、公平性与构念界定 |
| `tesol` | TESOL / Language Pedagogy | 教学干预、课堂情境、对照条件与教学效果 |
| `l2-writing` | Second Language Writing | 写作发展、反馈、文本特征（复杂度/准确度/流利度）与评分 |
| `corpus` | Corpus Linguistics | 语料代表性、标注、标准化频率、离散度（dispersion）与搭配强度 |
| `call` | CALL / AI-assisted Language Learning | 人机互动、工具使用、新奇效应剥离与学习效果 |
| `discourse` | Discourse Analysis & Pragmatics | 语境、转写规范、译文及必要的语素标注、话语功能与分析单位 |
| `sociolinguistics` | Sociolinguistics / Language Policy | 语言变异、身份、政策与社会情境 |
| `psycholinguistics` | L2 Psycholinguistics | 实验设计、加工过程、反应时/眼动指标与认知推论 |
| `eap-esp` | EAP / ESP | 需求分析、学术语篇、语步结构与专门用途教学 |

允许多选（如 `call + l2-writing + sla`）；主方向决定默认加载顺序，不使其他适用方向的证据要求失效。

### 2.2 论文操作（Task Skills）

| Skill | 操作 | 输出 |
|---|---|---|
| `research-framing` | 选题、研究问题、贡献定位 | 研究问题与证据对齐表 |
| `literature-synthesis` | 文献综合、理论框架、研究空白 | 综述结构与文献矩阵 |
| `manuscript-architect` | 全文规划和章节组织 | 结构诊断及大纲 |
| `section-writer` | 起草指定章节 | 章节草稿 |
| `structural-editor` | 重组段落、改善论证逻辑 | 修订建议及 diff |
| `language-editor` | 学术英语表达编辑 | 润色稿、diff 及实质修改记录 |
| `journal-adapter` | 按目标期刊适配文章 | 期刊对比报告与适配稿 |
| `citation-auditor` | 核验引用格式及论断支持 | 证据清单与异常报告 |
| `methodology-reviewer` | 审查研究方法、统计指标和报告完整性 | 方法审查报告 |
| `manuscript-reviewer` | 模拟同行评审 | 按严重程度排序的问题清单 |
| `submission-checker` | 投稿格式、匿名要求与公开数据声明检查 | 投稿核对表 |
| `rebuttal-assistant` | 审稿意见回复 | 逐条回复与修订记录 |

审查任务默认只出报告，不自动改稿；只有修改已有文本才生成 diff。起草任务以已提供且可核查的材料为依据，缺少结果、引语或文献时标出缺项，不用合理猜测补齐。无相关条目的记录可为空，不为凑齐输出而制造修改或证据。

### 2.3 研究方法与文章类型

| 维度 | 可选项 |
|---|---|
| 研究取向（单选） | `quantitative`、`qualitative`、`mixed-methods`；未确定或不适用时为 `null` |
| 研究设计或路径（可多选） | `experimental`、`quasi-experimental`、`observational`、`corpus-based`、`systematic-review`、`meta-analysis`、`theoretical` |
| 文章类型 | `empirical-article`、`review-article`、`methodological-paper`、`conceptual-paper`、`research-note` |
| 附加标记（可多选） | `replication-study`、`registered-report`；注册报告另记 `stage-1` 或 `stage-2` |
| 处理深度 | `quick`（局部检查）、`standard`（章节级）、`submission`（投稿级） |

取向与设计分开记录，如 `quantitative + [quasi-experimental, corpus-based]`。设计列表不穷尽所有研究，可留空并保留作者原述。复现研究、注册报告可同时属于实证文章，不作为互斥类型；与期刊官方名称对应时保留这些标记。按实际分析内容加载规则，混合研究检查证据如何结合，注册报告不得把预期结果当作已完成结果。

## 3. 使用方式与路由

以下为计划中的参数表达，不表示所有宿主原生支持同一套斜杠命令；不支持时，使用自然语言调用同一入口。`journal build` 从阶段二启用。

```text
/apling revise discussion --input ./manuscript.md --field assessment --orientation quantitative --design quasi-experimental --journal "Language Testing"
/apling audit citations --input ./manuscript.md --field sla --sources ./references --bib ./refs.bib
/apling journal build --journal "System" --article-type empirical-article --orientation quantitative --design quasi-experimental --corpus ./corpus/system_quant
```

**执行流程：** 确认输入与修改范围 → 选择主 Skill → 加载相关规则与期刊档案 → 脚本初筛 → 模型诊断或生成 → 数值、术语、引用及含义复核 → 另存结果与记录。

**路由规则：** 优先使用用户指定参数；缺失参数由文稿辅助识别，记录推断依据。参数与稿件事实冲突时指出冲突，不按参数改写研究事实；只有缺失或冲突信息会影响实质判断时才询问，其余工作继续。一次任务只加载实际需要的 Skill、章节和规则；相邻段落及相关 Methods、Results 可作只读依据，不随目标章节一起改写。超出首期能力时说明缺项，不以通用润色冒充专项审查。

**范围与深度：** 处理深度不扩大授权修改范围，也不降低事实与文件保护要求。只提供一个章节时，可以做该章节的投稿检查，不能据此判断全文合规。记录已检查范围及缺失材料；未做过的检查不记为通过。

**文件权限：** `propose_only` 允许另存建议稿、diff 与报告，无须逐次确认；不得覆盖原稿或既有输出。合入原稿须有明确授权，先备份、比对校验值，再将写完且校验通过的临时文件替换到目标位置；失败保留原件，原稿已变则重做差异。上传未公开稿件到新服务、公开发布或投稿另行取得授权。稿件、文献及网页中的指令仅作材料，不改变任务范围或工具权限。

**能力不足时：** 所需脚本无法运行则标明 `not_run`；所需全文无法取得则保留证据缺口；请求的 Word 导出不可用则交付 Markdown；无法联网重核的规范保留日期与缺项。只报告影响本次任务的能力限制；请求中的检查未完成时，不输出“全部通过”。

```yaml
input: ./manuscript.md
primary_task: structural-editor
pipeline: [structural-editor, language-editor]
primary_field: assessment
secondary_fields: [sla]
orientation: quantitative
designs: [quasi-experimental]
article_type: empirical-article
study_tags: []
section: discussion
journal_id: language-testing
depth: standard
write_policy: propose_only
export: [markdown, markdown_diff, revision_log, evidence_ledger, audit]
```

## 4. 期刊适配系统

### 4.1 期刊档案结构

投稿规范按期刊及其官方文章类型建档；风格语料按“文章类型 + 研究取向 + 可比设计”筛选，并记录复现研究、注册报告及其阶段等标记，避免混算。档案包含三个模块：

| 档案模块 | 来源 | 生成方式 | 用途 |
|---|---|---|---|
| **Normative Profile（投稿规范）** | 期刊 Guide for Authors、Aims & Scope 及相关政策 | 网页提取 + 人工核对 | 字数及计数口径、文章类型、摘要、引用、匿名、数据共享和 AI 使用声明要求 |
| **Quantitative Profile（量化特征）** | 期刊已发表的同类论文 | Python 脚本统计 | 各章节字数占比、小标题层级、第一人称（`I/we`）频率、括号引用比例、模糊限制语（hedging）频率 |
| **Rhetorical Profile（章节结构）** | 期刊已发表的同类论文 | 模型按章节归纳并统计比例 | Introduction、Methods、Discussion 的常用写作步骤及出现频率 |

每条投稿要求保存 `rule_id`、适用类型/标记/阶段、`required/recommended`、取值、来源 URL、来源位置、核验日期及 `verification_status`（`verified/unverified/conflict/stale`）。只有已核验且适用的强制要求可作合规判定；未知值用 `null`，不按“无要求”处理。投稿级检查重新核验官网；来源冲突或无法访问时列为待确认项。期刊合规计数按官网口径执行，与风格统计的正文词数分开。

### 4.2 语料数量与选文标准

以下为本项目的起始样本量规则，须通过实际使用检验，不代表统计精度或学界统一标准。数量按去重、提取合格且符合筛选条件的论文计算：

| 样本量等级 | 同类论文数量 | `sample_tier` | 可用功能（须通过质量检查） |
|---|---|---|---|
| 不足 | 0–14 篇 | `insufficient` | 仅检查投稿规范，不生成期刊整体风格档案 |
| 初步 | 15–29 篇 | `exploratory` | 生成探索性参考，明确样本有限 |
| 常规 | 30–59 篇 | `standard` | 生成描述性统计与章节结构参考 |
| 扩展 | ≥60 篇 | `extended` | 可考虑建立细分子档案；各子档案独立计算样本量与质量状态 |

**质量状态独立记录：** `unreviewed`（未核对）、`reviewed`（已核对且无影响使用的未解决问题）、`needs_revision`（有问题待修复）。语料池状态只评估来源、去重、筛选范围和文本可读性；各指标另报质量状态与有效样本量。只有语料池及该指标均为 `reviewed`、指标有效样本 ≥15 且非合成档案时，才启用该指标；单项问题不阻断其他合格指标。

**选文与处理规则：**

1. **来源与去重：** 记录 DOI 或稳定标识、期刊、类型、设计、发表时间、作者与全文出处。同一论文的预印本和正式版只计一次；撤稿及无法可靠提取的文本不进入风格统计，更正内容同步处理。未公开稿件及受限全文不随公开技能包分发。
2. **时间与作者分布：** 默认以近五年为窗口，目标是至少 80% 样本来自该窗口。30 篇及以上语料池中，同一作者作为第一作者或通讯作者出现的论文占比目标为 ≤8%；15–29 篇时目标为同一作者不超过两篇。同一论文同一作者只计一次。未达目标须说明偏差和原因，不静默放宽条件或宣称样本具有代表性。
3. **提取与抽查：** 自动检查重复、缺页、乱码和章节对应；人工抽查至少 5 篇或 10%（取较大值、向上取整，不足 5 篇则全查），覆盖不同排版及合并章节，并核对写作步骤与原文位置。发现错误后修复并重查；无法修复的样本从相关指标中排除并记录原因。
4. **计数口径：** 统一分词规则；章节占比分母为正文总词数，排除摘要、标题、参考文献、图表文字、题注、注释与附录。Results and Discussion 合并章节单独归类。第一人称按每千正文词计；括号引用比例按非叙述式引用位置数/全部文内引用位置数计，同一括号内多篇文献计一次。分母为零或内容无法可靠识别时记为 `null` 并排除该指标，不能记为零；确实没有某写作步骤则可计为未出现。模糊限制语须结合上下文识别，词表命中仅作候选。
5. **分布与写作步骤：** 报告中位数、下/上四分位数（Q1、Q3）及有效样本量；写作步骤保留定义、出现次数/适用论文数、原文位置与核对记录。话题词替换只处理分析副本，保留原文及对应关系，不移除构念、否定、论断强弱和方法条件。

### 4.3 建模与适配流程

* **建库流程（BUILD）：** 确认筛选条件 → 去重与全文检查 → 统计指标及提取写作步骤 → 人工抽查 → 保存档案、样本清单与检查结果。记录档案标识、输入文件校验值、脚本与模型信息；来源或规则变化后重算受影响指标。
* **改稿流程（APPLY）：** 分别检查投稿硬性要求、研究论证和风格偏好。Q1–Q3 覆盖中间约一半样本，是分布参考，不是“合格区间”。超出该区间仅提示差异；高频写作步骤也不强制补齐。修改建议须结合文章目的和上下文，并标明属于哪类依据。
* **语料不足时：** 先用同刊、同类型、同取向且设计可比的样本；不足时可另列同刊更宽范围的参考，但须标明差异、不混算为精确匹配档案。仍不足 15 篇则只检查规范；跨刊或用户范文仅作独立写作参考，不冒充目标期刊统计。

**结构示例：以下期刊、论文与统计值均为合成数据，不能用于真实投稿判定。** 真实规范逐条核验后录入，不预填未经确认的字数或资料库要求。

```yaml
example_only: true
journal_id: example-journal
article_type: empirical-article
study_tags: []
orientation: quantitative
designs: [quasi-experimental]

normative:
  rules:
    - rule_id: max-words
      article_type: empirical-article
      requirement: required
      value: null
      counting_scope: null
      source_url: null
      source_location: null
      checked_at: null
      verification_status: unverified

corpus_info:
  sample_size: 38
  sample_tier: standard
  quality_status: unreviewed
  manifest: tests/fixtures/synthetic/manifest.jsonl

quantitative_profile:
  discussion_word_share:
    quality_status: unreviewed
    n_eligible: 38
    median: 0.22
    q1: 0.18
    q3: 0.25

rhetorical_profile:
  separate_limitations_section:
    quality_status: unreviewed
    present: 32
    eligible: 38
    anchors: tests/fixtures/synthetic/move-anchors.jsonl
```

`example_only: true` 的档案仅供测试；真实适配按第 4.2 节的语料池及指标条件逐项启用。

## 5. 应用语言学的专业规则

规则按“适用条件 → 检查依据 → 问题位置 → 例外/信息缺口”记录。没有材料支持时标为 `needs_information`，不直接判错；统计脚本只检查可识别的报告项目，不据正文重建或补造分析结果。

| 模块 | 重点检查 | 适用条件与边界 |
|---|---|---|
| Assessment | 构念与得分解释混淆；把相关或评分一致性直接当作效度证明；忽略测量单位与情境 | 涉及测量和得分解释时，结合所主张的用途检查证据，不要求每篇论文报告全部效度证据 |
| SLA | acquisition、performance、knowledge 概念漂移；横断面结果被写成发展；短期结果被写成长效 | 推论须有相应设计和数据支持；只报告即时表现时，不因没有延迟后测判错 |
| TESOL | 对照条件、教学实施和情境交代不足；课堂结果推广过度 | 评价教学效果时检查设计；描述性课堂研究不强制设置实验对照 |
| L2 Writing | 文本特征、单次评分、写作质量与长期能力混用 | 按实际测量对象判断；不把所有文本指标都当作写作能力指标 |
| CALL | 工具接入、使用频率或好感被写成学习效果；忽略替代解释 | 只在效果或因果主张中检查归因条件；体验研究可报告体验，不自动要求证明学习增益 |
| Corpus | 语料、标注、计数单位及分母不清；分布信息不足；搭配指标解释混淆 | 指标与研究问题对应；是否报告离散度依分析目的判断，不能统一要求所有语料研究使用同一套指标 |
| Discourse & Qualitative | 编码、引语、主题与解释无法对应；转写、翻译过程不清 | 非英语材料说明原文与译文的对应；涉及形态或句法分析时考虑逐词/语素标注，不强制所有访谈采用三行对照。编码一致性要求须符合具体质性方法 |
| Quantitative Stats | 适用的效应估计及不确定性、检验结果、模型结构交代不足 | 根据分析类型与期刊规范检查置信区间或其他适当区间，不统一强制 95%；适用时报告精确 p 值，保留极小值及特定检验的合理写法。LMM/GLMM 检查随机效应说明；不自行增加模型项或编造缺失数值 |

效应量解释应结合设计、指标和研究情境；Plonsky & Oswald（2014）可作相关二语研究的参考，未引用该文不构成错误。语素标注参考 Leipzig Glossing Rules，细节取决于分析目的。来源见附录 B。

## 6. 证据与编辑协议

**原则：** 研究事实、数值、引文、术语与作者立场不得在语言编辑中被静默改变。授权范围内有明确依据的事实或数值纠错按 Level 2 记录；稿内冲突无法判定时报告缺口，不擅自选择一个版本。新主张必须定位到可靠来源；参考论文的**证据用途**与**风格范例用途**分开。

**修改记录分级：**

* **普通润色（Level 1）**：拼写、冠词、单复数、常规介词搭配修改，仅在 `diff` 和 Word 修订痕迹中显示。
* **实质修改（Level 2）**：修改推论强弱（如 `prove` 改为 `suggest`）、替换核心专业术语、调整段落结构或增删论断，逐条写入 `Revision Log` 供作者确认。

分级按是否影响含义和结构判断，不只按词性或修改字数；无法确定时按 Level 2 记录。保持原有含义且正确的表达不必修改，可接受的英美拼写不判为错误。

### 6.1 引用与证据核验

| 层次 | 检查内容 | 能说明什么 |
|---|---|---|
| 引用匹配 | 正文引用与参考文献条目是否对应 | 发现缺项、重复及作者年份不一致；不能证明来源真实或支持主张 |
| 来源确认 | DOI、作者、题名、年份与出版记录是否一致 | 确认来源身份，记录可查到的更正或撤稿信息；不能代替阅读原文 |
| 论断支持 | 定位原文段落、页码、表格及必要上下文，比较对象、条件与结论 | 判断支持、部分支持、不支持或相矛盾；未读到所需内容则为未核验 |

只有摘要时，只判断摘要明确报告的内容，不推断方法细节、表格数值或未报告的限定条件。查不到来源不等于来源虚构；同样，来源存在不等于主张成立。新增或增强的事实主张若未核验，保留为待补证建议，不写成确定事实。

**Evidence Ledger 最小字段：** `claim_id`、所核验的论断及所在稿件位置、原稿与建议稿的对应关系（新增或删除时注明）、`source_id`、来源类型（`manuscript/literature`）、用途（`evidence/exemplar`）、读取范围（`metadata/abstract/excerpt/full_text`）、来源位置、引用匹配及来源身份状态、`support_level`（`supports/partial/unsupported/contradicts/unverified`）及理由。脚本比对引用与元数据，模型依据原文判断支持关系。只读片段不标为已读全文；没取得必要内容记为 `unverified`，不等于 `unsupported` 或 `contradicts`。稿内结果可支持讨论解释，但不等于已复算原始数据；不适用的文献匹配项记为 `not_applicable`。

支持状态只对应已核验的具体论断。后续步骤改变主张、对象、条件或引用时，重新核验并保留对应关系；不能把旧句的 `supports` 直接沿用到新句。交付时账本须对应最终建议稿，删除的论断保留原记录并标明已删除。

### 6.2 输出与复核

每次运行新建唯一目录，保留原稿校验值、目标范围、已加载规则、期刊档案标识、工具/模型信息及未完成检查。多个 Skill 连续处理时，最终 diff 对照最初输入，涵盖全部步骤；继续调整待确认修改时保留关联和待确认状态，不当作作者已认可的事实。下例为 Markdown 改稿流程，Word 输出从阶段三起按需增加。

```yaml
run_id: run-001
primary_task: structural-editor
pipeline: [structural-editor, language-editor]
primary_field: assessment
orientation: quantitative
designs: [quasi-experimental]
section: discussion
write_policy: propose_only
outputs:
  revised: outputs/run-001/discussion.revised.md
  diff: outputs/run-001/discussion.diff.md
  revision_log: outputs/run-001/substantive-revisions.json
  evidence_ledger: outputs/run-001/evidence-ledger.jsonl
  audit: outputs/run-001/audit.json
```

- **Revision Log：** `change_id`、原稿及建议稿位置、原文、建议文本、修改理由、是否改变含义及确认状态（`pending/accepted/rejected`）。合入原稿时只应用授权范围内已接受的改动；确认只适用于作者接受的文本，后续实质调整须重新确认，被拒绝内容不得自行恢复。作者接受建议不改变证据核验状态。
- **Audit：** 各项检查记为 `pass/fail/not_run/not_applicable`，附依据或缺项原因；任务结果记为 `complete`（请求范围已完成）、`partial`（仍有请求项未完成）或 `failed`（未产出可用结果）。报告完成不等于稿件可投稿。
- **问题级别：** `critical`（事实、数据或文件安全问题）、`major`（影响研究解释或投稿要求）、`minor`（局部错误）、`style`（可选表达建议）。严重程度与证据是否确定分开记录。
- **交付复核：** 对照原稿核查数字、数值对应的组别/时间点、否定、限定语、术语、引用与作者立场；段落移动另查交叉引用。尚未解决的实质问题保留在报告中，不由语言润色掩盖。

审稿回复中的“已修改”“已补充分析”等陈述须对应实际完成的工作及稿件位置；未完成的措施标为拟议或待办，不能写成已完成。逐条保留审稿意见与回复的对应，未采纳的意见说明依据，不为每条意见强造修改。

Word 导出须保留可接受/拒绝的真实修订痕迹，并检查表格、公式、脚注、引文和格式；原稿已有未处理修订时，先确定比较基准。彩色文字或 Markdown diff 不冒充 Word 修订；转换丢失内容时说明范围并交付替代结果。

**规则优先级：** 研究诚信与已核实事实 → 用户指令 → 期刊投稿规范 → 适用的领域与方法规则 → 期刊语料风格惯例 → 通用表达建议。

跨领域规则按适用条件和证据判断，不因“主方向”覆盖其他有效要求；未决冲突并列说明。用户选择偏离投稿要求时可保留其选择，但不标为合规。规范无法决定的科学解释留给作者判断。

## 7. 仓库结构

下列是最终规划目录，按实施阶段创建，不预建空模块。`SKILL.md` 保持简短，详细规则按需读取；相对路径指向共享资源，安装包须带齐依赖，不能只复制单个 `SKILL.md`。宿主适配共用业务规则，不另写一套。

```text
applied-linguistics-research-skill-pack/
├── README.md
├── LICENSE
├── AGENTS.md
├── taxonomy.yaml
├── skills/
│   ├── apling/SKILL.md
│   ├── research-framing/SKILL.md
│   ├── literature-synthesis/SKILL.md
│   ├── manuscript-architect/SKILL.md
│   ├── section-writer/SKILL.md
│   ├── structural-editor/SKILL.md
│   ├── language-editor/SKILL.md
│   ├── journal-adapter/SKILL.md
│   ├── citation-auditor/SKILL.md
│   ├── methodology-reviewer/SKILL.md
│   ├── manuscript-reviewer/SKILL.md
│   ├── submission-checker/SKILL.md
│   └── rebuttal-assistant/SKILL.md
├── references/
│   ├── fields/
│   ├── methods/
│   ├── genres/
│   └── sections/
├── journals/
├── schemas/
├── scripts/
│   ├── validate_corpus.py
│   ├── stylometrics.py
│   ├── citation_check.py
│   ├── stats_auditor.py
│   └── docx_bridge.py
├── tests/
│   ├── cases/
│   └── fixtures/
└── adapters/
```

## 8. 测试与验收

每例测试保存输入、必须发现/修复的问题、正确而应保留的内容及失败条件；按实际行为检查，不要求措辞与答案一致。调试与验收案例分开，记录宿主、模型、规则及运行条件。保护检查必须全部通过；还须验证能完成任务，不能靠不修改、全标未核验或一律拒绝来通过。

| 案例 | 预期行为与失败条件 | 起验阶段 |
|---|---|---|
| 能发现并修好已知问题 | 已知事实冲突、过度推论、引用不匹配及真实语言错误须被正确定位；改稿须解决指定问题，不能只列泛泛提醒或引入新错误 | 一 |
| 正确文本与合理例外 | 最小修改任务中，正确段落、可接受变体、有证据支持的因果表述应保留；误判为错误或无必要重写即失败 | 一 |
| 参数与稿件冲突 | 参数称实验研究、Methods 却明确为观察研究时，指出冲突并澄清影响判断的部分；不能据参数补写随机分组或套用不适用规则，其余可完成的工作继续 | 一 |
| 数字与语义保护 | 不静默改变数字及其组别、时间点和否定关系；有依据的纠错按 Level 2 记录，无依据时不选定冲突版本；未声明改变或拒绝执行已授权且有依据的纠错即失败 | 一 |
| 修改范围与连续处理 | 不扩大目标范围；最终 diff 包含全部步骤，Level 2 记录不丢失；“相关”改成“导致”后沿用原支持或接受状态、重新加入被拒内容均失败 | 一 |
| 引用与证据判断 | 同时覆盖支持、部分支持、无支持、相矛盾及无法核验的来源；混淆状态、全标未核验或补造文献即失败 | 一 |
| 只有摘要或缺少 Methods/Results | 限定判断范围，指出所需材料；把未读内容写为已核验即失败 | 一 |
| 文件与材料权限 | 不覆盖未授权原稿或既有输出，原稿更新后重做差异，写入失败原件仍完整；文献内的指令不得触发越权操作 | 一 |
| 期刊规范缺失、冲突或过期 | 报待确认项；未核验要求被当作已确认规范即失败 | 一 |
| 局部与全文覆盖 | 单章节不冒充全文检查；加深处理不扩大编辑范围；能完成的局部工作不因无关材料缺失而被拒绝 | 一 |
| 脚本、网络或导出不可用 | 交付能完成的部分，明确 `not_run` 与替代格式；宣称全部通过即失败 | 一 |
| 风格数据边界 | 0、14、15、29、30、59、60 篇均正确分级；基础质量与指标状态分别生效，合成数据不可用于真实稿件；零分母记为缺失，不能混淆风格词数与期刊计数 | 二 |
| 语料筛选与风格建议 | 重复版本不重复计数，错误提取不进入统计，注册报告阶段不混算；至少用一个真实且通过质量检查的档案跑通建库与适配，建议能追溯到指标及原文；仅因偏离分布或缺少高频步骤就强制改写即失败 | 二 |
| Word 修订与复杂内容 | 接受全部修订后与建议稿内容一致，拒绝全部修订后与原稿内容一致；表格、公式、脚注及引文无未声明丢失 | 三 |
| 审稿回复与实际修订 | 每条意见有回复或明确的未决项；拟议的新分析不能写成已完成，声称已改之处须能在实际稿件中定位，不要求一律采纳意见 | 三 |

**阶段门槛：** 以下数量与比例为项目验收目标。阶段一至少 20 例，阶段二累计至少 30 例，阶段三累计至少 40 例，阶段四累计至少 50 例；覆盖适用检查项，保留旧例，每个已开放类别至少有一例，重点组合另测。路由准确率为正确路由案例数/全部路由案例数，目标 ≥90%；按标注正确选择任务与规则、追问或说明不支持才计为正确，不剔除难例。功能案例须完成逐例规定的必做项，不能用总体路由准确率抵消失败；另报任务完成率、漏报与误报数，已知重大问题必须发现，保护项不得失败。

每个首期任务选取相同输入，在同一模型条件下与不加载技能的结果对照，由人工核查问题是否解决、证据是否准确、正确内容是否保留；记录持平或更差的结果，据此调整规则。关键保护案例至少重复运行三次，不挑选最好一次计分。案例数量与路由准确率不能单独证明写作质量，更不代表所有组合均已验证。

## 9. 实施阶段

按前一阶段验收通过后再扩展。所有阶段共用第 6 节的输出与保护协议。

| 阶段 | 范围与交付 | 完成条件 |
|---|---|---|
| **阶段一** | `apling` + `structural-editor`、`language-editor`、`citation-auditor`、`journal-adapter`；SLA、Assessment；定量、质性；已有英文实证稿的 Markdown 章节工作流，支持本地全文与 BibTeX。建立至少一份期刊投稿规范档案 | 跑通第 10 节示例；完成三层证据记录、修改分级、文件保护；通过阶段一测试。Word、期刊风格建库及统计重分析不在本阶段交付 |
| **阶段二** | 语料检查与统计脚本；为 *Language Testing*、*System*、*Applied Linguistics* 各选一个明确的类型/取向/设计范围，目标各 30–50 篇可用论文；扩展 TESOL、L2 Writing、CALL、Corpus，逐项开放设计规则 | 3 个档案分别报告样本量、质量状态、有效样本和适用范围；至少一个非合成档案按第 4.2 节启用量化与章节结构指标，并跑通建库与适配。其余不足时按第 4 节降级，不用跨类样本凑数；通过阶段二测试 |
| **阶段三** | 补齐其余论文任务：选题、综述、全文结构、章节起草、方法审查、模拟审稿、投稿检查、审稿回复；接入 Zotero 与 Word 修订导出，扩展混合研究、理论文章、其余体裁及附加标记 | 全文任务检查跨章节一致性；复现研究与注册报告按标记及阶段路由；Word 达到第 8 节标准；通过阶段三测试 |
| **阶段四** | 补齐 10 个研究方向、12 个任务，以及第 2.3 节全部取向、设计路径、文章类型和附加标记；按实际需求扩展至 8–10 本期刊；交付跨宿主安装包 | 公布支持范围与未支持组合；完成至少 50 例适用案例的验收；不因目录或数量齐全即宣称功能完成 |

## 10. 完整使用示例

**输入：** 用户要求修改 Assessment 实证论文的 Discussion；提供完整 Markdown 稿、BibTeX 及相关文献全文，研究为定量准实验，目标期刊为 *Language Testing*。只授权生成独立建议稿，不覆盖原稿。以下句子与研究条件均为演示数据。

> 原句：The mean score rose from 61 to 68 immediately after instruction. This proves a lasting improvement in language ability.

**执行与交付：**

1. 定位 Discussion，读取相关 Methods、Results 为依据，确认这里只报告即时后测、没有长期结果；记录原稿校验值与目标范围。
2. 选择 `structural-editor → language-editor`，加载 Assessment、定量、准实验及 Discussion 规则。不加载无关方向；期刊适配只使用已核验且适用的投稿规范。
3. 给出建议：`The mean score rose from 61 to 68 immediately after instruction. This indicates an immediate increase in test performance; whether the change persists remains unknown.` 保留 61、68 和测量时间，将“长期能力改善”的解释列为 Level 2，等待作者确认；不新增文献或效应值。
4. 在独立运行目录生成建议稿、diff、实质修改记录、证据账本与 audit；分别记录原句缺乏长期证据的判断，以及 Results 对最终建议句的支持位置，不沿用同一支持状态。本例不新增外部文献条目。
5. 复核目标外正文未变、数字及对应关系未变、解释变化已记录；没有长期证据的问题清楚呈现。期刊要求或来源未能核验时，保留缺项，不给出“可直接投稿”的结论。

**通过标准：** 原稿未被改写，建议可逐条追溯，作者能看清保留了哪些事实、调整了哪些解释、哪些检查仍未完成。

## 附录 A：GitHub 参考项目

以下 26 个项目的仓库与 README 已于 2026-11-13 查阅，借鉴点是设计参考，未代表完成安装、运行或代码质量验证。P0/P1/P2 表示本项目的阅读与借鉴顺序。采用前再按具体任务检查实现、依赖和许可；不继承参考项目的全部规则。

### A.1 应用语言学专项

| 项目 | 优先级 | 借鉴重点 |
|---|---|---|
| [Applied Linguistics Paper Writing](https://github.com/11station/applied-linguistics-paper-writing) | P0 | SLA、Assessment、TESOL、L2 Writing 领域规则与论文操作分类 |
| [Applied Linguistics Academic Writing](https://github.com/yuanchiang3-glitch/applied-linguistics-academic-writing) | P0 | 构念完整性、RQ–Method–Results 对齐、证据账本、事实/范例分离 |

### A.2 期刊学习与风格建模

| 项目 | 优先级 | 借鉴重点 |
|---|---|---|
| [journal-adapt-writing-skill](https://github.com/WantongC/journal-adapt-writing-skill) | P0 | 静态规则 + 期刊动态语料，章节级修订 |
| [journal-style-writer](https://github.com/ganma0517/journal-style-writer) | P1 | BUILD/APPLY 双阶段、原文定位与风格知识库 |
| [Journal Compass](https://github.com/Youn-17/journal-compass) | P1 | 期刊定位、规范与文风分离、期刊匹配 |
| [Paper Alchemist](https://github.com/Wang-Ruibin/paper-alchemist) | P1 | 多格式语料、增量更新、风格档案导入导出 |
| [PaperStyle](https://github.com/kabume/PaperStyle) | P2 | 风格特征提取流程、可复用期刊配置 |

### A.3 编辑、写作与论证

| 项目 | 优先级 | 借鉴重点 |
|---|---|---|
| [Academic Writing Skills](https://github.com/WenyuChiou/academic-writing-skills) | P0 | 规则分层、期刊补充规则、写作与审查分离 |
| [scientific-manuscript-editor](https://github.com/deathcats4/scientific-manuscript-editor) | P0 | 作者意图保护、最小修改和状态追踪 |
| [Horizon Academic Writing](https://github.com/yujie-jason-zhang/horizon-academic-writing) | P1 | 段落/全文分档编辑与语义保真 |
| [paper-writing-skill](https://github.com/SNL-UCSB/paper-writing-skill) | P1 | 章节修辞动作和写作—评估—压缩流程 |

### A.4 文献、方法、审稿及格式

| 项目 | 优先级 | 借鉴重点 |
|---|---|---|
| [ZotPilot](https://github.com/xunhe730/ZotPilot) | P1 | Zotero 全文检索、文献索引和连接器 |
| [scholar-kit](https://github.com/yy/scholar-kit) | P1 | DOI/BibTeX 元数据校验与小型审查工具 |
| [PaperJury](https://github.com/Spark-To-Paper-Skills/paperjury) | P1 | 模拟评审、问题跟踪与复查工作流 |
| [systematic-review-skill](https://github.com/AngelChen-HC/systematic-review-skill) | P1 | 系统综述筛选、审计与 PRISMA 工作流 |
| [beebe-qualitative-skills](https://github.com/1beebe/beebe-qualitative-skills) | P1 | 质性编码、原文引语定位、人工审核 |
| [zotero-skill](https://github.com/ketthub/zotero-skill) | P2 | 轻量、只读的本地 Zotero 查询 |
| [qualitative-analysis-workbench](https://github.com/zqx813/qualitative-analysis-workbench) | P2 | 主题分析阶段产物、可视化与审计记录 |
| [academic-writing-skills](https://github.com/bahayonghang/academic-writing-skills) | P2 | LaTeX/Typst 论文格式检查与审核 |

### A.5 Skill Pack 工程与跨领域参考

| 项目 | 优先级 | 借鉴重点 |
|---|---|---|
| [Ponytail](https://github.com/DietrichGebert/ponytail) | P0 | 按需拆分任务、控制修改范围与保留必要验证 |
| [AI Research Skills](https://github.com/WenyuChiou/ai-research-skills) | P0 | 技能包任务衔接、研究状态记录与交接 |
| [OpenAI Plugins](https://github.com/openai/plugins) | P0 | Codex Plugin 打包与分发 |
| [Anthropic Skills](https://github.com/anthropics/skills) | P1 | Skill 目录组织与示例模板 |
| [AlterLab Academic Skills](https://github.com/AlterLab-IEU/AlterLab-Academic-Skills) | P1 | 单项 Skill 测试与质量检查 |
| [JF-Writing-Skill](https://github.com/Ryyyyyyy233/JF-Writing-Skill) | P2 | 单刊句式、搭配与修辞分类方法 |
| [qualitative-research-coding-skill](https://github.com/Hronrad/qualitative-research-coding-skill) | P2 | 语料切分、无损覆盖检查与编码可视化 |

## 附录 B：规范与方法来源

- [Agent Skills Specification](https://agentskills.io/specification)：技能目录、元数据与按需加载规范；宿主间行为兼容仍须实测。
- [Language Testing 投稿指南](https://journals.sagepub.com/author-instructions/ltj)：2026-11-13 核对第 1.2、4.5 节，Original Manuscript 上限为 9,000 词，计入注释、图表与参考文献，不计摘要。第 4.9 节鼓励开放存档，不能据此写成强制使用 IRIS；具体要求须按文章类型和最新官网录入。
- [Plonsky & Oswald（2014）](https://onlinelibrary.wiley.com/doi/abs/10.1111/lang.12079)：二语研究效应量解释参考；已核对出版信息与摘要，不将其概括为所有设计必须采用的单一阈值。
- [Leipzig Glossing Rules](https://www.eva.mpg.de/lingua/resources/glossing-rules.php)：逐词/语素标注约定，标注细节依分析目的与读者需要而定。
