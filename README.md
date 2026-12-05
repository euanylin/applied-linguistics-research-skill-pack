# Applied Linguistics Research Skill Pack

English | [Chinese (Simplified)](README.zh-CN.md)

An Agent Skills source pack for editing, reviewing, and checking existing Chinese and English research manuscripts, with specialized rules for applied linguistics, built from the [product plan](应用语言学研究技能包方案.md).

**Stages one and two passed acceptance. Stages three and four passed delegated acceptance for their verified scopes.** Install all 13 skills in one Codex project. [Installation guide](docs/INSTALL.md) · [Roadmap](docs/ROADMAP.md)

## From a topic to a section draft

The router offers 12 tasks. Four tasks work from notes or a brief. Research framing produces a question-to-evidence table, literature synthesis produces a study matrix and thematic structure, manuscript planning produces a diagnosis and outline, and section writing produces a separate draft grounded in the supplied material. Provide a Markdown file or use `run_workspace.py init --brief "your brief" --output-root runs`. The [taxonomy](taxonomy.yaml) covers ten fields, seven designs and five article types. [Writing workflow](references/authoring.md) · [Genre and design checks](references/genre-design.md)

Statistical reporting checks locate p-values and reversed interval endpoints in a named section. Hidden HTML comments are skipped when identifying headings and screening statistics. The screen also recognizes Chinese prose such as `置信区间为【0.48，0.12】`. A semicolon separates decimal-comma endpoints, as in `CI [0,04; 0,28]`. The p-value screen reads Markdown emphasis, an inline math symbol such as `$p$`, Chinese prose, decimal points or decimal commas, scientific notation and percentages. It preserves the original text and column, including TeX expressions such as `$p \leq .05$` and `$p = 4.2\%$`. Journal style comparisons use matched scope, language, section coverage and reviewed per-metric samples. [Reporting workflow](references/workflow.md) · [Journal comparisons](references/journal-apply.md)

## Deliverables and project directories

Run `python3 scripts/build_skill_pack.py` from the source root to create `outputs/distribution/applied-linguistics-skills.pyz`. [Installation steps](docs/INSTALL.md)

| What you need | Where to find it |
| --- | --- |
| Design, progress and installation | [Product plan](应用语言学研究技能包方案.md), [roadmap](docs/ROADMAP.md) and [installation guide](docs/INSTALL.md). |
| Skills and research rules | `skills/` contains task entry points, `references/` holds shared rules, and `journals/` contains journal records. |
| Implementation and data formats | `scripts/` contains tools, `distribution/` holds installer source, and `schemas/` and `taxonomy.yaml` define formats and classifications. |
| Tests | `tests/cases/` contains behavioral cases and `tests/fixtures/` holds test inputs. |

The maintainer workspace keeps the teacher archive, research materials, and historical evaluations locally. Open `先读我.md` in the teacher archive. The local evidence index is `tests/results/README.md`, and original runs are under `outputs/`. The original product plan links to a local corpus expansion record.

## Use the pack

Install the pack in your manuscript project and start a new Codex chat. You can name the files and the section directly. [Installation guide](docs/INSTALL.md)

> Revise only the Discussion of manuscript.md. Check the interpretation against Methods, Results and my local references. Save the complete proposal separately and show the changes.

For a submission check, give the journal name and article type. For point-by-point replies, supply the reviewer comments, relevant manuscript versions and any completed analyses. Reviews produce a report with manuscript locations. [Reviewer-response workflow](skills/rebuttal-assistant/SKILL.md)

## Run the tools from source

From the source repository, initialize the run and save its directory in a shell variable.

```sh
run_dir=$(python3 scripts/run_workspace.py init --input manuscript.md --output-root outputs --section Discussion)
```

Prepare the proposal and records in `"$run_dir"`. Then seal and verify the run from the same terminal. [Required records](references/workflow.md)

```sh
python3 scripts/run_workspace.py finalize --run "$run_dir"
python3 scripts/run_workspace.py verify --run "$run_dir"
```

To locate bracketed and narrative Pandoc citations, including a missing key such as `@study2020` in running text, run `python3 scripts/citation_check.py --input manuscript.md --bib refs.bib`. Add `--pandoc-body` to compare the keys recognized by the local Pandoc Markdown reader in the body and referenced notes. The source screen retains the original line and column. The optional reader result records missing or duplicate cited keys separately.

`--section` selects the full title of an ATX or underlined Setext heading, ignoring case. For a heading such as `## 2. Results {#results}`, use `--section "2. Results"` or include the original attributes. Both heading styles delimit the section, and the selection must be unique. Omit it only for authorized whole-input work. Revision outputs include the separate candidate, unified diff, substantive log, evidence ledger, report, and audit. Runs preserve originals. Use the [merge procedure](references/workflow.md#6-apply-author-approved-markdown-edits) after the author accepts specific edits and authorizes writing. To build on an earlier candidate and write further edits, first copy it to a working manuscript outside the run directory. Citekey screening does not verify publication identity or claim support.

For a correction based on a local paper or research excerpt, pass `--evidence-source FILE` to `init`. Markdown, TXT, PDF and UTF-8 CSV/TSV sources receive private snapshots. For a table, cite the exact data cell, for example `record 2, column estimate`. The first data record follows the header. An empty cell or missing file leaves the value unverified. Cite lines for Markdown/TXT. For PDF findings in a literature matrix, local `pdftotext` extracts physical pages. Cite a locator such as `PDF page 2` and a short quotation from that page. Image-only pages remain unverified. Finalization rejects quotations that clip digits from a reported count or decimal and locates active substantive edits in the authorized section of each manuscript version. Logged insertions and deletions must appear in the scoped difference. [Evidence and revision workflow](references/workflow.md) ·

For a submission check, use `python3 scripts/submission_preflight.py --input manuscript.md` to measure the supplied text. Use `--lines 15` for source line 15, or `--pandoc-body` for a separate estimate of the rendered body, including tables and footnotes. Repeat `--exclude-section-id` with the actual heading IDs to omit references or appendices. Pass a DOCX review copy to inspect selected identity-bearing fields without printing their values. [Counting methods and Word coverage](references/submission-checks.md#local-measurements-and-word-checks)

## Use your own writing examples

Ask the editor to use the selected papers to clarify the analytic sample in Methods and identify the passage informing the edit. One paper is enough. A journal name is optional. Supply explicit local files, or save a reusable collection named `my-examples.json`:

```json
{"name": "Methods exemplars", "references": ["papers/study-a.pdf", "papers/study-b.md"]}
```

```sh
python3 scripts/run_workspace.py init --input manuscript.md --section Methods --output-root outputs --reference-list my-examples.json
```

Alternatively repeat `--reference FILE`. Relative entries resolve from the list's directory. Supported inputs are UTF-8 Markdown/TXT, publisher JATS XML, Word body paragraphs and text-layer PDFs. PDF extraction requires local `pdftotext`. Supply a located transcription for scanned pages. Word tables, notes, field paragraphs and revised paragraphs are omitted. The snapshot records duplicates and unreadable files. Finalization checks a short quote at the exemplar location and another on the specified line of the authorized manuscript section. Full excerpts stay in the local run.

## Journal profiles

For BUILD, supply a local full-text manifest following the [contract](schemas/corpus.schema.json) and [BUILD procedure](references/journal-build.md). This runnable example is entirely synthetic:

```sh
python3 scripts/validate_corpus.py --manifest tests/fixtures/corpus/manifest.json
python3 scripts/stylometrics.py --manifest tests/fixtures/corpus/manifest.json --output-root outputs/demo
```

The build creates a unique directory with profile, article metrics, and corpus audit. Linked preprints and accepted manuscripts inherit restrictions from a retracted or unresolved publication. A first-author field that conflicts with the ordered author list excludes that record. Each metric needs a non-synthetic matching pool, reviewed pool/metric quality, and effective n>=15. Missing values remain null; lexicon hits are only hedge candidates. Quartiles and frequent rhetorical moves are descriptive references, not requirements. Use [APPLY](references/journal-apply.md) for manuscript comparisons.

To review a new edition, run the following from the pack root. Add `--previous-profile path/to/profile.json` to compare eligible works and source or extraction changes with an earlier BUILD. The output contains a worksheet linked to the original passages and a JSON record of scorable and missing observations per metric.

```sh
python3 scripts/corpus_review.py --manifest tests/fixtures/corpus/manifest.json --output-root outputs/demo
```

The pack includes partial, verified submission rules for Language Testing, 外语教育研究前沿, Applied Linguistics and System. The System record covers the usual manuscript length and exceptions, abstract length, references, anonymous review, research data and AI disclosure. Recheck the applicable official rules at submission time and use the journal’s counting scope for length decisions. [Journal records](journals/README.md)

## Validation and limits

```sh
python3 -m unittest discover -s tests -v
python3 scripts/build_skill_pack.py
python3 tests/verify_package.py --archive outputs/distribution/applied-linguistics-skills.pyz
```

The standalone check compares the archive byte for byte with a fresh source build. Historical replays and teacher archive checks require the local maintainer archives. The paired-review tests are skipped when the local paired-review archives are absent.

Runtime scripts use the Python 3.10+ standard library. Development format/schema checks use PyYAML and jsonschema. Engineering checks, model task behavior, and acceptance are recorded separately.

Zotero compares the coauthors printed in an author–year citation with the selected record before returning attachments. It recognizes full Han-script names entered in one field or separate family and given fields. Reselect older snapshots that recorded only the family name.

Word text revisions and read-only selection of Zotero items have application tests. Full-manuscript generation, statistical reanalysis, automatic discovery and download of cited full texts, and journal submission remain outside scope. Methodology review covers mixed-methods integration, Registered Reports, and replication claims. Markdown does not satisfy a Word submission requirement.

No distribution license has been selected. Referenced projects informed the plan; their code was not copied. Keep research texts and run materials under ignored `outputs/`; restricted full texts and private manuscripts are not distributed with the pack.

The delegated CALL corpus review is complete. Of the previous 48 papers, one was held because the study setting could not be matched to the selection criteria. The current comparison includes 47 papers. Named writing examples can guide scoped edits. There are zero independent human attestations and zero formally enabled journal style metrics.
