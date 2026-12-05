# Applied Linguistics Research Skill Pack

English | [简体中文](README.zh-CN.md)

A project-local skill pack for Codex. Use it to plan and draft parts of a Chinese or English research paper, edit an existing manuscript, check claims against supplied evidence, or prepare a submission or response to reviewers. General academic tasks can run without a field label. Field and method rules add guidance for applied linguistics.

[Install and try a synthetic example](docs/INSTALL.md) · [Journal records](journals/README.md) · [Project scope and maintenance](docs/ROADMAP.md)

## What to ask for

| Task | What to supply | What to expect |
| --- | --- | --- |
| Frame a study or plan a paper | A brief, observations, and research constraints | Research questions, a question-to-evidence table, or a manuscript outline |
| Synthesize literature or draft a section | Papers or excerpts, notes or results, and the section you want | A study matrix and synthesis, or a standalone section draft grounded in the supplied material |
| Edit or review a manuscript | A manuscript, the permitted section, and any relevant evidence | A located review, or a complete proposal and diff for a requested revision |
| Check methods, reporting, or citations | The relevant text and available source papers, analysis records, or bibliography | Located findings with evidence and unresolved checks |
| Check a submission or compare journal style | The journal, official article type when known, and relevant files | A scoped checklist or a journal comparison tied to the available rules and evidence |
| Answer reviewers | The comments, relevant manuscript versions, and completed changes or analyses | A point-by-point draft that distinguishes completed changes from proposed actions |

Give Codex actual file names and the scope you authorize. Open your manuscript project in Codex after installation and start a new chat. You can describe the task in ordinary language. The [task router](skills/apling/SKILL.md) links to the individual skills, and the [taxonomy](taxonomy.yaml) lists the supported fields, designs, and article types.

> Review only the Discussion in manuscript.md. Use Methods and Results as read-only evidence. Flag interpretations that go beyond the findings, give their locations, and save the review separately.

## Read the results

Start with `report.md` in the run directory. It records what was checked, where the findings occur, and what remains unresolved. For an existing Markdown manuscript revision, read `candidate.md` for the complete proposal and `changes.diff` for the changes. For a standalone section draft, open `section-draft.md`. The evidence ledger records source locations, and `finalized.json` records file checksums and automatic checks.

The original is kept intact during review and proposal drafting. An author can approve specific edits separately through the [Markdown writeback procedure](references/workflow.md#6-apply-author-approved-markdown-edits). See the [Word and Zotero procedure](references/word-and-zotero.md) for Word revision proposals and read-only checks of selected Zotero items.

## How to interpret the checks

File verification checks the saved artifacts. A research claim still needs suitable evidence, and a submission decision needs the applicable journal rules and all relevant files. The pack can flag issues in reported statistics, organize supplied evidence, and draft a named section. Statistical reanalysis, automatic retrieval of cited full texts, whole-manuscript drafting, and journal submission are outside its scope.

For details, see the [manuscript workflow](references/workflow.md), [evidence protocol](references/protocol.md), and [submission checks](references/submission-checks.md).
