# Project roadmap

English | [简体中文](ROADMAP.zh-CN.md)

## Long-term project scope

Effective 2026-11-26, the project permanently excludes real-author adoption of manuscript changes, independent human review of the five source papers, and native Windows Word validation. This decision applies to future planning, acceptance and progress reports.

## Implementation history

Stage two first covers structural and language editing, citation and evidence checks, manuscript review, research reporting, and submission checks for existing Chinese and English manuscripts. A field label is optional for general tasks. Reviews produce findings by default, and authorized edits retain the proposal, diff, and evidence trail.

Language Testing and Assessment and Computer-Assisted Foreign Language Testing and Teaching are the two priority specializations. Computer-assisted testing can use both sets of rules. Additional specializations are scheduled according to demand.

Stage two validated at least one Chinese-language journal and one foreign-language journal against official requirements for an applicable article type. The workflow tracks the manuscript, guideline, and submission languages separately. It covers applicable abstracts, keywords, anonymity, mixed-language references, and journal-specific character or word counts. English is the first foreign manuscript language to validate.

Existing corpus tools remain available for local work. Real style adaptation follows when a reviewed corpus and its metrics meet the quality and sample requirements and a real BUILD-to-APPLY example has been verified. Additional journal corpora are part of the style adaptation work.

The [Chinese product plan](../应用语言学研究技能包方案.md) gives the full design and acceptance criteria. The `tests/results/stage1-acceptance-2026-11-13.md` captures the historical scope. See the `tests/results/README.md` for each acceptance decision and its verification scope.

Stage three supports named local writing examples without a target journal. A suggestion can be checked against its source passage and the authorized manuscript line. Codex completed the delegated five-paper CALL source review and resolved the six outstanding observations in the previous edition. Both Methods indicators have paper-level results for all 47 comparable studies. `tests/results/stage3-five-paper-review/DELEGATED.md` · `tests/STAGE3.md`

The four delivered stage-three workflows passed delegated acceptance. Stage four passed delegated acceptance for the project-local Codex installer on macOS and its verified workflows. Additional fields, genres, journals and host platforms depend on demand. Real journal metrics still require the original quality gates. [Installation guide](INSTALL.md) · `tests/STAGE4.md`

Post-acceptance extensions cover mixed-methods integration, both Registered Report stages and replication claims in empirical manuscripts. The historical trials cover manuscript review. `tests/results/mixed-methods/README.md` · `tests/results/study-tags/README.md`

The current installation adds research framing, literature synthesis, manuscript planning and section drafting, four field rule sets and the remaining designs and genres in the product plan. Journal BUILD isolates comparable mixed-methods and tagged pools, including individual Registered Report stages. Markdown proposals support separate author approval and an atomic merge with a verified backup. [Current capabilities](../README.md)

`tests/results/plan-completion/README.md`

Publisher XML identified English as the publication language of all 47 papers. In eight Chinese-language trials covering four writing tasks, Codex selected the expected skill and preserved the input. A model also reviewed four masked pairs of outputs. `tests/results/corpus-language/README.md` · `tests/results/chinese-natural-entry/README.md` · `tests/results/paired-review/model-review.json`

On December 2, 2026, tests of the installed pack on macOS used synthetic manuscripts to check selective writeback after a rejected edit, quotation of grouped numbers and detection of identifying fields. `tests/results/working-manuscript-handoff.json`

On December 3, six System submission rules were checked against the journal guide and tested on a synthetic author note. The installed statistical screen also gained a regression check for Chinese prose reporting confidence intervals. `tests/results/system-guide/2026-12-03.json`

The historical acceptance paths above refer to the local maintainer archive.
