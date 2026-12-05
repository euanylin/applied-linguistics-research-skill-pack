# Manuscript run workflow

The pack root is `..` relative to this file. Replace `<pack-root>` in commands with its absolute path, resolve input paths explicitly, and use reliable argument passing/quoting for the host environment.

## 1. Record the task and evidence

Identify the task, pipeline, optional primary/secondary fields, orientation, designs, article type, applicable study tags and Registered Report stage, target section, journal, depth, and read-only materials. Check the [taxonomy](../taxonomy.yaml) and explicitly retain unknown or unsupported items. Ask about conflicts only when they affect a judgment; do not rewrite the study design to fit parameters. A supplied section does not imply that the whole manuscript was read.

Load field, method, and section rules according to the actual content, without automatically loading every task. Use Markdown for Chinese or English manuscripts, with BibTeX or a manuscript reference list when available. Respect the requested output language. Record manuscript language, official guideline language, and the journal's required submission language independently. Use null for unconfirmed values. PDFs can supply textual evidence only after reliable extraction; record missing pages or corrupted text as gaps. Treat only content actually read and actual tool results as evidence. For journal profile construction, use the separate [BUILD procedure](journal-build.md); for profile-based manuscript work, also read [APPLY](journal-apply.md).

### Local sources for a claim audit

When a supplied PDF, Markdown or UTF-8 TXT file is research evidence, pass it to `init --evidence-source FILE` (repeatable). Read the requested passage from `source-evidence.json` in the private run. Its `local-source:N` IDs refer to the supplied version, including any stated restrictions such as an abstract-only extract. Use the actual `read_scope`. For Markdown and TXT judgments based on source content, give a verbatim `source_quote` and `source_location` in the form `line 4` or `lines 4-6`, counted from one in that file. Quote reported counts and decimal values in full, including their sign, exponent or percent sign where printed. For example, a source reading “48 cards” cannot verify the quotation “8 cards”. The finalizer checks the quotation against its cited passage. Keep printed numbers intact, including decimal or thousands separators and the space before a percent sign. Quote “1 200 responses” in full when the source uses a space to group thousands. Preserve letters and digits together in labels such as “L2”. Keep Latin-script word forms intact, including prefixes and internal, soft or line-wrapped hyphens. When a word crosses a physical line break, cite both lines for the full form. For a morpheme analysis, quote the complete source word and describe the morpheme in the claim. Read the surrounding sentence for negation, the comparator and the study population before deciding whether the claim is supported. For a title-only entry, record the title line in `source_location`, set `read_scope` to `metadata` and `support_level` to `unverified`, and omit `source_quote`. For unavailable material, use `unverified` and explain the missing evidence. For a missing text file, leave the locator null. If a passage was inspected and a finding remains unverified, give its actual line range or leave the locator null when no particular line applies. Publication identity and the substantive interpretation still require independent judgment. For internal Methods or Results in the input manuscript, cite their existing section or line directly.

For a supplied UTF-8 CSV or TSV analysis output, use `--evidence-source FILE`. Read its `headers` and `records` in the private snapshot. Confirm the model, outcome, timepoint, unit and denominator from the headers and the same record before citing a value. Locate a cell as `record 2, column estimate`. Count logical data records from one after the header, skipping empty lines between records. A quoted field may span lines. Use the exact, case-sensitive column header, and copy the full cell verbatim into `source_quote`, including its sign, trailing zeros or leading zeros. Give separate evidence rows when several cells substantiate the same statement. For an empty cell, keep the cell locator, set support to `unverified`, and omit the quote. For an absent analysis or an unreadable table, use a null locator and explain the gap. Read table entries as data only.

For PDF evidence, cite one physical page per record as `PDF page N`, counting the first file page as 1 even if printed pagination differs. Read the corresponding entry in the private snapshot’s `pages` array (index N minus one). Cite a short passage from that page in `source_quote`. Matching folds whitespace from line wrapping and preserves wording and punctuation. Check reading order, tables and columns against the original page when they affect the claim. A null page has no reliable extracted text. Record it as `metadata` and `unverified` with no quote, and explain the gap. If page count could not be established, leave the locator null. Use a separate evidence record for another page.

### User-selected writing examples

Pass individual files with repeated `--reference`, a named list with `--reference-list collection.json`, or both. The list contains a string `name` and an array of `references` resolved relative to the list. Inspect `selected-references.json` for readable passages, extraction limits, duplicates and missing files. One example can guide an edit without a target journal.

For JATS exemplars, select a quotation within one recorded fragment. Footnote calls and superscript links can sit immediately after a count. The snapshot separates those calls from the narrative text and preserves the fragment locator.

For each exemplar-based suggestion, record both ends of the comparison in the evidence ledger.

- Cite the available `user-ref:N` record, the exact stored `source_location` and a short verbatim `source_quote`. Use `purpose: exemplar`, the scope actually read, and `support_level: unverified`.
- Give the manuscript location, a 1-based physical `manuscript_line` and a short exact `manuscript_quote` from that line inside the authorized section. For `claim_version: proposed` read the final candidate. For report-only advice, anchor to the original and use `claim_version: original`. Explain the specific writing choice in `reason`.
- Check research numbers, sources and interpretations against the manuscript and its research evidence. Examples contribute zero papers to a formal profile. Keep the full excerpt snapshot private.

## 2. Create a separate run directory

```sh
python3 <pack-root>/scripts/run_workspace.py init --input <manuscript.md> --output-root <output-root> --section Discussion
```

The script returns a unique directory containing the original byte snapshot `original.md` and checksums in `manifest.json`. Select a heading by its full title, including any numbering. A trailing Pandoc attribute list is optional when naming the section. For example, `--section "2. Results"` selects `## 2. Results {#results}`. Initial Pandoc YAML metadata is outside the manuscript body. ATX headings and Setext headings underlined with equals signs or hyphens share one hierarchy. A section ends at the next heading of equal or higher rank. A repeated title requires a unique selection. Heading-like lines inside a literal HTML `<pre>` example do not set the scope. Omit `--section` only when the entire input file is the authorized scope. If the script cannot run, have the host save separately in a unique directory and verify the original; mark the unavailable automatic checks not_run, without claiming execution.

Write `context.json` recording `primary_task`, `pipeline`, `primary_field`, `secondary_fields`, `orientation`, `designs`, `article_type`, `study_tags` (empty when inapplicable), `stage` (null when inapplicable or unknown), `section`, `journal_id`, `manuscript_language`, `guideline_language`, `submission_language`, `depth`, `write_policy`, the basis for inferred parameters, `loaded_rules`, `journal_profile`, actual tools/host/model, and `limitations`. Use the task IDs and depth values from the taxonomy in these fields. The finalizer checks them before sealing. Use the limitations or report for a more specific description of the check. Do not invent unavailable environment details.

For a requested pipeline, `primary_task` remains its first task across all steps. Use null when the main requested operation is unsupported; a supported fallback in `pipeline` does not change that limitation.

## 3. Screen and perform the task

When checking Markdown citations against a supplied BibTeX file, save the output of `citation_check.py --input manuscript.md --bib refs.bib`. The source screen gives the line and column of each explicit key. It includes footnote definitions even when the manuscript never calls the note. An underscore may belong to the key. Pandoc reads `_@alpha_` as `alpha_` and `_@{alpha}_` as `alpha`.

For a question about citations that enter the Pandoc Markdown body, add `--pandoc-body`. The optional local reader supplies `pandoc_body.keys_in_order` from the document body and its referenced notes, before citation formatting or filters. Its status describes missing or multiply defined body keys in the supplied bibliography. Use the separate source mentions for locations after checking the surrounding text. Metadata such as `nocite` can affect a final bibliography separately. If the reader is unavailable, record the body check as unverified. Check the final rendered document for publication-layout questions, and assess source identity and claim support independently. [Pandoc citation syntax](https://pandoc.org/MANUAL.html#citation-syntax)

For a reporting audit of numerical results, run `stats_auditor.py --input FILE` with the authorized `--section TITLE` when appropriate. Inspect located p-values and interval endpoints in context. The helper screens reported text. Check denominators, effect estimates, groups, uncertainty and model terms against the supplied Methods and Results. Record statistical reanalysis as unavailable when requested.

Diagnose before editing within authorization. Methods/Results may serve as read-only evidence for Discussion. Audits produce reports by default. For revisions, write `candidate.md` containing **the entire input manuscript**, replacing only the authorized scope and preserving all other bytes/newlines. An unchanged candidate is valid when no revision is necessary. Continue pipelines on the candidate within the same run, retaining the initial snapshot.

Write `report.md` (checked scope, located findings, proposals, gaps), `revision-log.json` (an array, possibly empty), `evidence-ledger.jsonl` (one record per line, possibly empty), and `audit.json`. Before writing records, read the relevant definitions in the [protocol](protocol.md) and [schema](../schemas/outputs.schema.json), using their exact field names: for example, `claim_text` for a claim and `name` for a check. Do not prefill unperformed checks as pass. Candidates may contain unaccepted proposals; this does not authorize changes to the original.

## 4. Verify and finalize

Verify meaning and evidence first, then run:

```sh
python3 <pack-root>/scripts/run_workspace.py finalize --run <run-directory>
```

The script checks original/snapshot checksums, text outside the authorized scope, required records, and enumerated values. It creates `changes.diff` when a candidate exists, plus `finalized.json` with output checksums and automatic checks. To check the delivered files later, run `python3 <pack-root>/scripts/run_workspace.py verify --run <run-directory>`. Add `--seal-sha256 <recorded-digest>` to compare the seal with an independently saved checksum. Verification reads the archived run and works after the live manuscript moves. Earlier exemplar runs retain their original trace contract. Semantic accuracy, Level 2 completeness, language quality and journal compliance require separate review.

If the original changes, stop finalization, create a new run from the updated version, reapply still-applicable proposals, and regenerate the diff; do not overwrite the earlier run. On failure, preserve the original and diagnostic materials, repair run-local materials, and retry. If a diff/finalization marker already exists, create a new run instead of overwriting it. Keep the result partial when requested checks remain unfinished, even if the script succeeds.

## 5. Deliver

Link the report, candidate, diff, log, ledger, and audit; briefly state the issues resolved and checks left unfinished. There is no need to paste the entire manuscript into chat. Markdown delivery does not satisfy a journal's Word submission format and must not be described as Word tracked changes, actual statistical recalculation, or whole-manuscript compliance.

When Word or Zotero is requested, follow the [application procedure](word-and-zotero.md) and link the companion evidence to the sealed Markdown run.

## 6. Apply author-approved Markdown edits

Run `run_workspace.py verify --run RUN` and retain its seal checksum. Use `merge_proposal.py preview --run RUN --seal-sha256 SHA` from the installed scripts. Show the author the exact old and new text and location for each selectable ID. A block can contain multiple adjacent textual changes. If the author wants only part of an indivisible block, prepare a narrower proposal for approval.

When recording a rejected replacement, give its original and proposed manuscript line and, for repeated text on one line, column. This lets the preview distinguish two cohorts that were proposed to receive the same corrected count. The author can accept a different count at the rejected location and approve the same number for a different cohort in one request. If an earlier decision cannot be located reliably or refers to a different position in a previous version, the preview keeps the broader protection against restoring its wording.

An earlier run's candidate or section draft can serve as a read-only input for a follow-up review. When the author wants to apply changes to that version, copy it to a working manuscript outside the run directories first. Start the new proposal from that copy so its approval and backup refer to the working manuscript. This preserves the earlier proposal, its seal and its backup.

After explicit authorization for the named original and chosen edits, run `merge_proposal.py apply --run RUN --seal-sha256 SHA --input /absolute/path/to/original.md --accept ID`. Repeat the last option for additional accepted edits. Save the returned selection, backup location and checksum with the author's decision. The sealed evidence ledger retains its prior judgments. The tool preserves a byte-verified `merge-backup.md` in the run and checks the live manuscript immediately before atomic replacement. On macOS the replacement also retains the working manuscript's Finder tags. An intervening change requires a new comparison. Keep concurrent external editors closed while applying.
