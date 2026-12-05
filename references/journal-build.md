# BUILD a journal profile

Use this procedure for `journal build` through `journal-adapter`. BUILD produces a separate corpus audit and profile, not a manuscript revision. The [manifest contract](../schemas/corpus.schema.json) describes local inputs; scripts use the Python standard library and perform finite checks, not complete JSON Schema validation.

## Scope and sources

Agree on one journal, article type, orientation, exact design set, study tags, stage, and snapshot date. Unknown or unsupported scope cannot enable metrics. Select an article type and exact design set from the [taxonomy](../taxonomy.yaml). A mixed-methods pool needs matching mixed-methods papers. Tagged pools match the exact tag set. Registered Reports require one stated stage. A purely theoretical pool can use null orientation when the orientation is inapplicable. Review the operational inclusion criteria for each paper. Use separate pools for distinct scopes. Initial selection scopes are recorded in each journal's `build_scope`; they are selection plans, not statements that qualifying papers have been obtained.

Use legally available full texts. Metadata, abstracts, and search hits are discovery candidates only. Record bibliographic identity, the published author order, first author and corresponding authors (null when unknown), date, full-text URL, local source checksum, version, retraction/correction status, and a source-based classification review. Map different-version identifiers to one `canonical_id`; prefer the final corrected published version. A retracted published record excludes all explicitly linked versions. If the published retraction or correction status is unknown, keep the work pending. When a published correction is known, only a reviewed published copy with the correction applied can enter the pool. These checks use records dated on or before the corpus snapshot. Exact DOI and normalized body checks catch duplicates but cannot discover every differently identified or edited version; review version relationships before pool approval.

Keep source PDFs/HTML, normalized documents, manifests, annotations, and source excerpts inside a private run under ignored `outputs/`, unless distribution has explicitly been authorized. Preserve source bytes. No automatic downloader, PDF extractor, OCR, or model annotation service is bundled; use available tools, record extraction and model provenance, and leave unavailable checks unresolved.

## Normalize and review

For each paper, create a document with explicit `sections`. Body sections have a unique ID, mapped role, heading level (null if unknown), text, and original source location. Separate titles, abstracts, references, figures, tables, captions, notes, and appendices into non-body kinds. Remove page furniture from the analysis copy, preserving source locations. Keep merged Results and Discussion as `results_and_discussion`. Page completeness, extraction quality, role mapping, and figure/text boundaries require source review; a readable string alone does not prove complete extraction.

Record an extraction review and classify from the actual Methods/content. For PDF sources, also record `page_coverage.source_page_count` from an actual source-inspection tool and `page_coverage.extracted_pages` from extraction output. Include cover/reference/figure-only pages in coverage even though their words are excluded from body metrics. The validator checks complete, unique coverage against that count; it does not inspect PDF objects or prove the supplied count. Pool review covers provenance, deduplication, eligibility, and readable extraction. Original-source spot checks must cover at least five or 10% of eligible papers, whichever is larger (round up; inspect all when fewer than five). Record the original page/section, reviewer, date, and basis; cover differing layouts and merged sections. For a real profile, each human spot check must record `reviewer_type: human` and the current `source_sha256` and `document_sha256` from the audit. A model can prepare the audit and review queue. “Completed” counts located reviews by any reviewer; “human_completed” counts distinct papers with current human attestations. Records from earlier builds without those fields still supply diagnostic evidence. Recheck changed files before using the profile. Log remaining problems and remove affected material or keep quality unresolved.

Target at least 80% of the sample within five years of the snapshot. For first/corresponding authors, target at most two papers each for n=15–29, and at most 8% each for n>=30. Resolve a conflict between the declared first author and the first name in the byline before including the paper. A person counts once per paper. Name-based screening is approximate; review name variants and unknown corresponding authors. Explain deviations and selection bias; do not silently broaden the pool or claim representativeness.

## Calculate and gate

```sh
python3 <pack-root>/scripts/validate_corpus.py --manifest <private-run>/manifest.json --output <private-run>/corpus-audit.json
python3 <pack-root>/scripts/stylometrics.py --manifest <private-run>/manifest.json --normative <pack-root>/journals/language-testing.json --output-root <private-run>/profiles
```

The first command refuses an existing output file; the second creates a unique directory containing `profile.json`, `article-metrics.json`, and `corpus-audit.json`. Sources remain untouched. A zero process exit means the audit/build executed, not that the pool or metrics passed.

Count only eligible, deduplicated, readable full texts: 0–14 insufficient, 15–29 exploratory, 30–59 standard, >=60 extended. Pool quality and every metric's quality are independent. Enable a metric only when the pool and metric are reviewed, its effective n>=15, scope is supported, and `example_only` is false. Synthetic fixtures can exercise gates but never supply real journal statistics.

- Body word counts use Unicode words with internal apostrophes/hyphens retained. Headings and all non-body kinds are excluded. This denominator differs from official submission word counts.
- Report role word shares, heading depth, and I/we per 1,000 body words. An absent or inseparable role is null. Missing heading coverage is null.
- Citation annotations require complete body coverage review, exact spans, source locations, and `parenthetical`/`narrative` kinds. Count a multi-source parenthesis once. No citations gives a zero denominator and therefore null.
- Hedge lexicon hits are candidates only. Contextually confirmed spans plus complete coverage review are needed for frequency. A reviewed empty hedge list is zero; unreviewed coverage is null.
- Define each rhetorical move and its exact section role. Record one reviewed presence/absence judgment per applicable paper, original anchor, and matching quote/span for presence. Absence requires the full target section to have been read; when its role spans multiple subsections, `reviewed_section_ids` must cover every such subsection. Missing coverage or a bad anchor is excluded with a reason, not counted as absence. A combined section does not silently substitute for a separately defined Discussion.

Record metric reviews with reviewer/date/basis. Distributions retain median, Q1, Q3, and effective n; move profiles retain occurrence/applicable counts and anchors. Generated provenance includes manifest, normalized/source checksums, script checksum, model metadata if provided, tokenization, quartile method, and build time. Rebuild in a new directory after input or rule changes. Use the [APPLY procedure](journal-apply.md) only within the resulting gates.

## Expand a pool and prepare source checks

Freeze the previous manifest, source files, normalized texts and BUILD profile. Record the exact search requests, retrieval failures, hits before and after DOI/version deduplication, full-text decisions and corrections for this edition. Keep the operational selection and language explicit. Use separate pools for different manuscript languages. English word boundaries, I/we counts and hedge candidates require an English analysis corpus.

```sh
python3 scripts/corpus_review.py --manifest <edition>/manifest.json --previous-profile <previous-build>/profile.json --output-root <private-output>
```

Omit `--previous-profile` for a first edition. Pass `--search-log` and `--screening-log` to bind the discovery records by path and checksum. The private packet rebuilds the current pool, reports each metric's scorable and missing counts, and compares eligible works by stable canonical ID. Changes in source or normalized text have separate hashes. Differing scope or selection criteria require review before interpreting growth. Preserve the same canonical ID across versions.

Open `source-checks.md` alongside the publisher originals. The queue covers the outstanding number of distinct human checks and prioritizes different layouts and positive, absent and undetermined move judgments. Confirm chapter mapping and each move at the source. Record discrepancies before marking any check reviewed. For completed checks, add the reviewer's name, date, basis, original location and both current hashes from `review.json` to `spot_checks` in a new manifest edition in the same corpus directory. Rebuild to reevaluate pool and individual metric quality.

### Language-specific measures

Specify `scope.language` and each paper's `language` as `en` or `zh`. Historical manifests without a language can be read for descriptive inspection. Formal use requires an explicit matching language. For Chinese declare a shared `tokenization_id` in the scope and each normalized document. Include the document's `tokenization_review` and exact `word_tokens` for each body section. Tokens must cover the source words in order and agree with its punctuation boundaries. The denominator is the number of reviewed tokens. First-person counts use 我, 我们 and 我們 under this convention. Missing segmentation leaves word-based indicators unknown. Hedge and citation rates require the same located annotations and quality review as other pools.
