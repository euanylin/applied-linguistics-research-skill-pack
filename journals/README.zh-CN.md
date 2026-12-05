# 期刊档案

[English](README.md) | 简体中文

检查投稿材料或按期刊档案比较稿件时，先查对应记录。JSON 文件保存规则来源和适用范围。如果记录含有 `build_scope`，其中还定义了拟筛选的语料范围。

| 期刊 | 档案 |
| --- | --- |
| Language Testing | [language-testing.json](language-testing.json) |
| 外语教育研究前沿 | [foreign-language-education-in-china.json](foreign-language-education-in-china.json) |
| System | [system.json](system.json) |
| Applied Linguistics | [applied-linguistics.json](applied-linguistics.json) |

## 检查投稿要求

1. 确认期刊的官方稿件类型和投稿阶段，分别记录稿件语言、指南语言和要求的投稿语言。
2. 查看适用规则的必需或建议状态、具体要求、来源网址及位置、核查日期和核验状态。只有适用且已核验的强制规则才能支撑合规判断。建议项按可选项处理。空值、相互冲突或无法访问的指南保留待核。
3. 作出投稿判断前重新查阅官方指南，按期刊规定的计数单位和范围核算，并列出未取得的材料。指南未明确某项细节时，标明本地准备估计及其范围，并保留正式判断待核。

[投稿检查流程](../references/submission-checks.md)说明如何检查篇幅、匿名、声明和参考文献。

## 构建和使用语料档案

按 [BUILD 流程](../references/journal-build.md)筛选可比全文，记录排除项、来源、分母和原文位置。筛选方案或检索记录仍需用全文核实纳入资格。匹配时考虑语言、研究取向、设计、稿件类型和研究标记。官方投稿规则可以适用于多个语料范围。

按 [APPLY 流程](../references/journal-apply.md)使用匹配的语料档案比较稿件。合格语料不足 15 篇时，只做规范检查。15–29 篇为探索性语料，30–59 篇为标准语料，60 篇及以上为扩展语料。每项描述性指标还要求语料池及该指标通过质量核查，且匹配的非合成有效样本至少有 15 篇。四分位数和常见修辞步骤用于描述样本，不构成投稿要求。
