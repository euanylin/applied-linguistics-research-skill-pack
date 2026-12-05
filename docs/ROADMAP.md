# Project scope and maintenance

English | [简体中文](ROADMAP.zh-CN.md)

## Long-term project scope

The pack supports Chinese and English manuscript work in a Codex project. It provides a task router, field and method rules, local checks, and a workflow for keeping proposals and evidence separate from source materials. Real-author adoption of revisions, independent human review of the five source papers, and native Windows Word validation are outside the project scope.

The [original product plan](../应用语言学研究技能包方案.md) is a historical design record. Use the [user guide](../README.md) and [installation instructions](INSTALL.md) to work with the pack.

## Source layout

| Path | Purpose |
| --- | --- |
| `skills/` | Codex task instructions and skill metadata |
| `references/` | Shared workflow, evidence, field, and method rules |
| `journals/` | Journal rule records and corpus selection definitions |
| `scripts/`, `distribution/` | Local tools, installer builder, and installer entry point |
| `schemas/`, `taxonomy.yaml` | Data contracts and supported classification values |
| `tests/` | Engineering tests, synthetic fixtures, and behavioral case definitions |

When editing a workflow, keep task instructions in the skill, shared rules in `references/`, and output contracts in `schemas/`. Keep public English and Simplified Chinese guides synchronized. Follow the repository [conventions](../AGENTS.md) for source protection and test evidence.

## Validate changes

From the source folder, run the engineering suite, rebuild the installer, and verify it against the source.

```sh
python3 -m unittest discover -s tests -v
python3 scripts/build_skill_pack.py
python3 tests/verify_package.py --archive outputs/distribution/applied-linguistics-skills.pyz
```

The standard-library runtime requires Python 3.10 or newer. Historical replay tests that require the local paired-review archives are skipped when those archives are absent. Engineering tests check the scripts and artifacts. Model behavior is evaluated separately against the task and supplied evidence.

Keep private manuscripts, restricted full texts, and research outputs in the local workspace. The local evidence index is `tests/results/README.md`. If that workspace contains the teacher archive, rebuild the installer before running `python3 scripts/build_skill_pack.py --refresh-teacher`, then use `python3 tests/verify_package.py` to verify both installer copies and the archived evidence.
