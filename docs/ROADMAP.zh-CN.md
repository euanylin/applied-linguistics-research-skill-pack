# 项目路线图

[English](ROADMAP.md) | 简体中文

## 长期项目范围

自 2026-11-26 起，真实作者采纳、五篇原文的独立人工复核、Windows 原生 Word 验证三项永久移出项目范围。后续计划、验收和进度汇报均按此执行。

## 实施记录

阶段二优先面向已有中英文稿件，完成结构与语言修改、引文与证据核验、稿件审查、研究报告审查及投稿检查。通用任务无需领域标签。审查默认出报告，获准改稿时保留独立建议稿、差异及证据记录。

语言测试与评估、计算机辅助外语测试与教学是两个优先专项。计算机辅助测评可以同时应用两套规则。其他领域按需求排期。

阶段二使用至少一本中文期刊和一本外文期刊的适用文章类型及官方指南进行验证。工作流分别记录稿件、指南和投稿语言，核对适用的摘要、关键词、匿名、混合语种参考文献及期刊计数口径。外文稿先验证英文。

已有语料工具仍可在本地使用。真实风格适配需要通过语料池和指标的质量与样本门槛，并以真实案例验证建库和适配。扩充多刊语料属于风格适配阶段。

完整设计与验收标准见[中文产品方案](../应用语言学研究技能包方案.md)，历史范围见`tests/results/stage1-acceptance-2026-11-13.zh-CN.md`，各阶段的验收决定与验证范围见`tests/results/README.zh-CN.md`。

阶段三支持用具名本地范文修改稿件。每条借鉴建议可同时核对范文原文和授权章节内的稿件位置。CALL 的五篇原文核对已由 Codex 按委托完成，上一版六条待定记录也已处理。两个 Methods 指标均有 47 篇可比论文的逐篇结果。`tests/results/stage3-five-paper-review/DELEGATED.zh-CN.md` · `tests/STAGE3.zh-CN.md`

阶段三实际交付的四项流程已通过委托验收。阶段四通过了委托验收，范围包括 macOS 上的 Codex 项目级安装包及已验证流程。其他方向、体裁、期刊和宿主按实际需求安排，启用真实期刊风格指标仍须满足原有质量门槛。[安装指南](INSTALL.zh-CN.md) · `tests/STAGE4.zh-CN.md`

阶段四验收后的扩展已覆盖实证稿件的混合方法整合、注册报告两个阶段及复现结论审查。这些历史案例验证了稿件审查行为。`tests/results/mixed-methods/README.zh-CN.md` · `tests/results/study-tags/README.zh-CN.md`

当前安装包增加选题、文献综合、全文规划和章节起草，补齐方案列出的研究方向、设计与体裁。期刊建库支持混合方法及带标记的可比语料，注册报告按阶段分池。Markdown 建议支持作者逐项选定、备份与安全写回。[当前功能](../README.zh-CN.md)

`tests/results/plan-completion/README.zh-CN.md`

出版商 XML 确认 47 篇论文的出版语言均为英语。四项写作任务共进行了八次中文请求测试，Codex 每次都选中了预期技能并保留了输入原文。另由模型对四组隐去来源的答复进行了盲评。`tests/results/corpus-language/README.zh-CN.md` · `tests/results/chinese-natural-entry/README.zh-CN.md` · `tests/results/paired-review/model-review.json`

2026 年 12 月 2 日，macOS 上的安装实测使用合成稿件，检查了拒绝一项修改后能否只写回获准的修改、能否完整引用分组书写的数字，以及能否检出含身份信息的字段。`tests/results/working-manuscript-handoff.json`

12 月 3 日，按 System 作者指南核实了六项投稿规则，并用一份合成作者笔记做了离线初筛。安装态统计筛查也通过了中文置信区间表述的回归测试。`tests/results/system-guide/2026-12-03.json`

以上历史验收路径对应维护工作区的本地归档。
