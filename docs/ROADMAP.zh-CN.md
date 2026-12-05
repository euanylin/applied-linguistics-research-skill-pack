# 项目范围与维护

[English](ROADMAP.md) | 简体中文

## 长期项目范围

技能包面向 Codex 项目内的中英文稿件工作，提供任务入口、领域和方法规则、本地检查，以及将建议稿和证据与原始材料分开的工作流程。真实作者采纳修改、五篇原文的独立人工复核，以及 Windows 原生 Word 验证均不属于项目范围。

[原始产品方案](../应用语言学研究技能包方案.md)保留为设计记录。使用技能包时请查阅[使用说明](../README.zh-CN.md)和[安装指南](INSTALL.zh-CN.md)。

## 源码目录

| 路径 | 用途 |
| --- | --- |
| `skills/` | Codex 任务指令和技能元数据 |
| `references/` | 共用工作流程、证据、领域和方法规则 |
| `journals/` | 期刊规则记录和语料筛选定义 |
| `scripts/`、`distribution/` | 本地工具、构建脚本和安装器入口 |
| `schemas/`、`taxonomy.yaml` | 数据契约与支持的分类值 |
| `tests/` | 工程测试、合成样例和行为案例定义 |

修改工作流程时，任务指令放在技能内，共用规则放在 `references/`，输出契约放在 `schemas/`。公开的英文和简体中文说明同步维护。原始材料保护和验证证据按[项目约定](../AGENTS.md)处理。

## 验证修改

在源码目录运行工程测试、重建安装包，并与源码核对。

```sh
python3 -m unittest discover -s tests -v
python3 scripts/build_skill_pack.py
python3 tests/verify_package.py --archive outputs/distribution/applied-linguistics-skills.pyz
```

运行脚本使用 Python 3.10 或更高版本的标准库。缺少本地配对评审归档时，相关历史回放测试会跳过。工程测试检查脚本和产物，模型表现另按实际任务和所给证据评估。

私有稿件、受限全文及研究输出留在本地工作区。本地证据索引为 `tests/results/README.zh-CN.md`。如果工作区保存了教师审阅包，先重建安装包，再执行 `python3 scripts/build_skill_pack.py --refresh-teacher`，最后运行 `python3 tests/verify_package.py`，检查两份安装器和归档证据。
