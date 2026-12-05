# Word review copies and Zotero evidence

## Word

Use a separate DOCX supplied or generated for this manuscript plus a reviewed change plan. Work in a new run. When starting from Word, read the source and preserve its objects. Make a read-only text working copy with matching paragraph anchors for the chapter workflow. Verify the candidate against Word's displayed text, including nonbreaking spaces. Never rebuild a complex original from its Markdown transcription.

Run from the repository root:

```sh
python3 scripts/word_revisions.py --source original.docx --plan word-plan.json --output proposal.docx
```

Set `source_sha256` to the digest of the source DOCX. Put the replacements in an `edits` array. A synthetic entry is `{"paragraph": 5, "before": "were collect", "after": "were collected"}`. Count main-part Word paragraphs from one in XML order, including table cells. Use an exact span that occurs once in its paragraph. Separate non-overlapping spans can be reviewed individually. Anchor an insertion by replacing an existing span with that span plus the addition. Author approval remains pending.

The exporter edits plain text runs in main-story paragraphs or cells. It preserves the other package parts and checks both textual projections before publishing a new file. Verify the accepted display against the independently prepared candidate and the rejected display against the supplied original. Record Word application results separately if tested. The exporter supports replacement across identically formatted runs; a new phrase spanning different character formats requires an author/editor choice. Whole-paragraph insertion/deletion, tracked formatting, moves, field contents, math, footnotes and other stories require manual editing at those locations. An anchor must match visible text and cannot bridge a tab, break or embedded symbol. If inherited styles leave visibility uncertain in the target paragraph, return the anchored manual edits. Objects outside the changed text remain in their source parts.

A pending revision anywhere in a scanned Word XML part prevents a separate all-accept/all-reject decision on the new proposals. Return the affected part and paragraph, the intact original, the authorized candidate and diff, and an anchored before/after list covering every proposed edit. The author can apply those edits manually or request a new export after settling the prior changes.

## Zotero

Use only the authorized local library and selected parent item keys. A distinct profile, data directory and port are required for an isolated application test. Keep local paths, attachments and full text inside the private run. Access uses read-only loopback GETs. The adapter does not enable a server, change a preference, merge duplicates or start sync.

```sh
python3 scripts/zotero_evidence.py select --port 23119 --keys ITEMKEY1 ITEMKEY2 --output selected.json
python3 scripts/zotero_evidence.py match --items selected.json --manuscript manuscript.md --requests requests.json --output matches.json
```

In the JSON request array, include `line` (1-based), `citation` (the exact text), `first_author` and `year_label` for each work. For grouped citations, select the work's segment starting with its first author. For Chinese names printed in full, use the full name as printed. New selections preserve Han family and given names entered in separate fields. Reselect an older snapshot if it retained only the family name. Keep romanized and institutional names as supplied. Chinese names can be followed by 等 and full-width punctuation. For disambiguation, add the exact bibliography entry as `reference_line` and its `doi` or `title`. Suffixes belong to the manuscript bibliography. Review translations, multi-year citations, alternate dates and complex author forms separately. When the printed year differs from the publisher's citation, retain the original match outcome and document how the DOI, title and publication date identify the work. Record duplicate keys and unresolved candidates. A selected subset can miss another plausible work in the full library.

Include every printed coauthor in the citation segment. For example, `Smith and Jones (2023)` matches a two-author Smith/Jones record. A Smith/Lee record gives a printed-author conflict and returns no attachment. The matcher checks named authors in order and allows additional unprinted authors after `et al.` or 等. If the printed names use a different spelling or a complex form, inspect the bibliography and the source before resolving the identity. For a suffixed year, use the publication date on the reference line. For title matching, use the article or book title in that entry. Dates mentioned in titles and names of journals do not resolve a suffix.

Resolve a returned local file URL on the authorized machine. Check the opened PDF's title, authors, DOI/version, and the paragraph, page or table supporting the actual claim. Record the checksum, locator, read scope and reason in the ordinary evidence ledger. An attachment link may be missing or stale. Use a legal publisher/repository version when available and record its provenance. Keep identifier retrieval, source identity, original-claim support and proposed-claim support distinct.
