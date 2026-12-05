# 应用语言学研究技能包

[English](README.md) | 简体中文

面向已有中英文研究稿件的修改、审查和投稿检查的 Agent Skills 源码包，含应用语言学专项规则，依据[项目方案](应用语言学研究技能包方案.md)分阶段实施。

**阶段一、二已通过验收。阶段三、四已按验证范围通过委托验收。** 13 个技能可一次装入同一个 Codex 项目。[安装指南](docs/INSTALL.zh-CN.md) · [路线图](docs/ROADMAP.zh-CN.md)

## 从选题到章节草稿

统一入口可调用 12 项任务。其中四项可以从研究笔记或简述开始。选题任务交付研究问题与证据对齐表，文献综合交付文献矩阵和综述结构，全文规划交付结构诊断与大纲，章节起草按所给材料另存草稿。可以提供 Markdown 文件，也可以使用 `run_workspace.py init --brief "研究简述" --output-root runs`。分类覆盖 10 个方向、7 种研究设计和 5 种文章类型。[写作流程](references/authoring.md) · [体裁与研究设计检查](references/genre-design.md)

统计报告筛查可定位指定章节中的 p 值和次序异常的区间端点。识别标题和筛查数值时会跳过隐藏的 HTML 注释。可识别“置信区间为【0.48，0.12】”等简繁体表述。以逗号表示小数时，用分号分隔两个端点，例如 `CI [0,04; 0,28]`。p 值支持 Markdown 强调、`$p$` 形式的行内数学符号、中文连续文本、点号或逗号小数、科学计数法和百分比，也能核对 `$p \leq .05$` 和 `$p = 4.2\%$` 这类 TeX 表达式，结果保留原文及列号。期刊风格比较逐项核对稿件语言、可比范围、正文覆盖和指标有效样本。[统计报告筛查](references/workflow.md) · [期刊比较流程](references/journal-apply.md)

## 交付文件与项目目录

从源码根目录运行 `python3 scripts/build_skill_pack.py`，生成 `outputs/distribution/applied-linguistics-skills.pyz`。[安装步骤](docs/INSTALL.zh-CN.md)

| 需要查找的内容 | 位置 |
| --- | --- |
| 设计、进度与安装方法 | [产品方案](应用语言学研究技能包方案.md)、[路线图](docs/ROADMAP.zh-CN.md)、[安装指南](docs/INSTALL.zh-CN.md) |
| 技能与研究规则 | `skills/` 存放任务入口，`references/` 存放共享规则，`journals/` 存放期刊档案。 |
| 实现与数据格式 | `scripts/` 存放工具，`distribution/` 存放安装器源码，`schemas/` 和 `taxonomy.yaml` 定义数据格式和分类。 |
| 测试 | `tests/cases/` 存放行为案例，`tests/fixtures/` 存放测试输入。 |

维护工作区另存教师审阅包、研究材料和历次实测。教师包解压后从 `先读我.md` 开始。验收索引位于 `tests/results/README.zh-CN.md`，原始运行位于 `outputs/`。原始产品方案中的语料扩充案例链接指向本地归档。

## 使用技能包

在稿件项目中安装技能包，新开一次 Codex 对话，即可直接指定文件、章节和要解决的问题。[安装指南](docs/INSTALL.zh-CN.md)

> 只修改 manuscript.md 的 Discussion。用 Methods、Results 和我提供的本地参考文献核对结论，另存完整建议稿，并给出修改差异。

检查投稿规范时，给出目标期刊和文章类型。拟写逐条审稿回复时，提供审稿意见、相关稿件版本和已完成的分析结果。只要求审查时，默认交付标明稿件位置的报告。[审稿回复流程](skills/rebuttal-assistant/SKILL.md)

## 从源码运行工具

在源码仓库中运行以下命令，将本次运行的目录保存在终端变量中。

```sh
run_dir=$(python3 scripts/run_workspace.py init --input manuscript.md --output-root outputs --section Discussion)
```

在 `"$run_dir"` 中完成建议稿和记录后，在同一终端执行封存和校验。[所需记录](references/workflow.md)

```sh
python3 scripts/run_workspace.py finalize --run "$run_dir"
python3 scripts/run_workspace.py verify --run "$run_dir"
```

要定位方括号内和直接写在正文中的 Pandoc 引文键（如 `@study2020`），可运行 `python3 scripts/citation_check.py --input manuscript.md --bib refs.bib`。若要核对 Pandoc 实际读入正文和已引用脚注的引文键，可加 `--pandoc-body`。源码筛查保留行列位置，可选的本地解析结果单列正文中缺失或对应多条书目记录的键。

`--section` 按 Markdown 标题的完整文字选择范围，忽略大小写。例如 `## 2. Results {#results}` 可用 `--section "2. Results"` 选中，也可保留原有标题属性。以 `#` 开头的标题和 Setext 标题共同划定章节边界，范围必须唯一。仅在授权处理整个输入时省略。修改产物包括独立建议稿、统一 diff、实质修改记录、证据账本、报告和审计。脚本默认另存建议。作者选定具体改动并授权写回后，可按[合回原稿流程](references/workflow.md#6-apply-author-approved-markdown-edits)执行。若要在上一轮建议稿上继续修改并写回，先把建议稿复制到运行目录外，再以副本建新提案。引文键筛查不证明文献身份或论断支持关系。

依据本地论文或研究摘录改稿时，可在 `init` 中加入 `--evidence-source 文件`。Markdown、TXT、PDF 和 UTF-8 CSV/TSV 均可保存为本次运行的私有快照。Markdown 和 TXT 按行定位。表格从表头之后的第一条数据开始计数，例如用 `record 2, column estimate` 定位第 2 条记录的估计值。空单元格或缺失文件中的数值保留待核。PDF 由本机的 `pdftotext` 分页提取，文献矩阵中的结论可用 `PDF page 2` 和该物理页的短引文复核。扫描页缺少可读文本时保留待核。封存时会拒绝截掉计数或小数中部分数字的引文，并分别在原稿和建议稿的授权章节内定位仍有效的实质修改。日志中的新增、删除还须与该范围内的实际差异对应。[证据与改稿流程](references/workflow.md)

投稿检查可使用 `python3 scripts/submission_preflight.py --input manuscript.md` 统计所给文本。用 `--lines 15` 可单独计量第 15 行源码，用 `--pandoc-body` 可另算排版正文，包含表格和脚注。需要剔除参考文献或附录时，按实际标题 ID 重复传入 `--exclude-section-id`。传入 Word 审阅副本时，脚本会列出可能暴露身份的受检字段，并隐去字段值。[计数口径与 Word 检查范围](references/submission-checks.md#local-measurements-and-word-checks)

## 使用自选范文

可以直接说：“参考这两篇论文如何交代有效样本，只修改我的 Methods，并标出借鉴了哪一段。” 一篇也可以，无需指定期刊。只读取逐项指定的本地文件。若常用同一组范文，可保存清单 `my-examples.json`：

```json
{"name": "Methods exemplars", "references": ["papers/study-a.pdf", "papers/study-b.md"]}
```

```sh
python3 scripts/run_workspace.py init --input manuscript.md --section Methods --output-root outputs --reference-list my-examples.json
```

也可重复传入 `--reference 文件路径`。清单内相对路径以清单所在目录为准。支持 UTF-8 Markdown/TXT、JATS XML、Word 正文段落和可提取文本的 PDF。PDF 需本机有 `pdftotext`，扫描页需提供可定位转写。Word 中的表格、脚注、字段段落和含修订的段落不进入范文。报告逐项列出重复与不可读材料。封存时分别核对范文指定位置的短引文，以及稿件授权章节内指定行的对应文字。全文摘录保存在本地运行目录。

## 期刊档案

BUILD 使用本地全文清单，遵循[数据契约](schemas/corpus.schema.json)和 [BUILD 流程](references/journal-build.md)。下面的可运行示例全部为合成数据：

```sh
python3 scripts/validate_corpus.py --manifest tests/fixtures/corpus/manifest.json
python3 scripts/stylometrics.py --manifest tests/fixtures/corpus/manifest.json --output-root outputs/demo
```

建库生成独立目录，包含档案、逐篇指标和语料审计。正式发表版撤稿或状态待核时，同一工作的关联预印本、接收稿也受限。登记的第一作者与署名顺序冲突时，该条记录会被排除。每项指标均须满足：非合成且范围匹配、语料池与指标质量已复核、有效样本至少 15 篇。缺失值保留 null；词表命中仅作为 hedging 候选。四分位数和高频写作步骤属于描述性参考。稿件比较遵循 [APPLY 流程](references/journal-apply.md)。

扩充语料后，可在项目根目录运行下面的命令。加上 `--previous-profile 旧版档案路径` 即可核对哪些论文新增、退出，以及原文或提取文本是否变动。输出包含可打开原文的人工抽查表，以及逐项记录有效篇数和缺失篇数的 JSON。

```sh
python3 scripts/corpus_review.py --manifest tests/fixtures/corpus/manifest.json --output-root outputs/demo
```

技能包收录了 Language Testing、《外语教育研究前沿》、Applied Linguistics 和 System 的部分已核验投稿规范。System 档案涵盖常规稿长与例外、摘要长度、参考文献、匿名评审、研究数据和 AI 使用声明。正式投稿时需重新核对适用的官网规则，按本刊指定的范围核算稿长。[期刊记录](journals/README.zh-CN.md)

## 验证与限制

```sh
python3 -m unittest discover -s tests -v
python3 scripts/build_skill_pack.py
python3 tests/verify_package.py --archive outputs/distribution/applied-linguistics-skills.pyz
```

独立安装包校验将归档逐字节与当前源码构建比较。历史回放和教师包校验需要维护工作区的本地归档。缺少本地配对评审归档时，测试会跳过相应的回放用例。

运行脚本仅使用 Python 3.10+ 标准库；开发阶段格式和契约检查使用 PyYAML、jsonschema。工程检查、模型任务表现和验收分别记录。

CALL 语料委托复核已结项。上一版 48 篇中有 1 篇的研究场景缺少纳入依据，当前可比语料为 47 篇。具名范文可直接用于改稿。独立人工签核为 0 篇，正式期刊风格指标启用 0 项。

Zotero 会按顺序核对作者—年份引文中写出的合著者，匹配后再返回附件。它也可核对单字段或姓、名分栏录入的汉字全名。旧快照若只保存了姓，需要重新选取条目。

Word 文本修订和 Zotero 指定条目的只读接入均有实机记录。整稿生成、统计重分析、自动检索和下载稿件所引文献全文及代为投稿仍在范围外。方法审查可核对混合方法整合、注册报告及复现研究。Markdown 不能替代要求的 Word 投稿文件。

项目尚未选择分发许可证。参考项目用于制定方案，未复制其代码。研究全文和运行材料放在默认忽略的 `outputs/` 下；受限全文与私人稿件不随技能包分发。
