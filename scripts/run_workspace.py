#!/usr/bin/env python3
"""Create proposal-only runs and seal records without editing the input manuscript."""

import argparse
import difflib
import hashlib
import io
import json
import os
import re
import sys
import tempfile
from bisect import bisect_left
from collections import defaultdict
from datetime import datetime, timezone
from itertools import accumulate
from pathlib import Path

RECORD_FILES = ("context.json", "report.md", "revision-log.json", "evidence-ledger.jsonl", "audit.json")
BASE_FILES = ("manifest.json", "original.md", *RECORD_FILES)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_new(path, text):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", newline="") as stream:
        stream.write(text)
        stream.flush()
        os.link(stream.name, path)


def write_json(path, value):
    write_new(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


INLINE_MARKER = re.compile(r"\\[^\w\s]|`+|<!--")
CODE_SPAN = re.compile(
    r"(?P<ticks>`+)(?!`)"
    r"(?:(?!\r?\n[ \t]*\r?\n|[\r\n] {0,3}(?:`{3}|~{3}|#{1,6}(?:\s|$)))[\s\S])*?"
    r"(?<!`)(?P=ticks)(?!`)"
)


ATTRIBUTE = r'''(?:[.#][^\s{}]+|[\w:-]+=(?:"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|[^\s{}]+)|-)'''
ATTRIBUTES = r"\{[ \t]*" + ATTRIBUTE + r"(?:[ \t]+" + ATTRIBUTE + r")*[ \t]*\}"
HEADING_ATTRIBUTES = re.compile(r"(?<!\\)(?:" + ATTRIBUTES + r"|\{[ \t]*\})[ \t]*$")
HTML_LITERAL_BLOCK = re.compile(
    r""" {0,3}<(?P<tag>pre|script|style|textarea)(?=[\s>])(?:[^<>"']|"[^"]*"|'[^']*')*>.*?</(?P=tag)\s*>""",
    re.I | re.S)
HTML_LITERAL_CLOSE = re.compile(r"</(?:pre|script|style|textarea)\s*>$", re.I)
SETEXT_LINE = re.compile(r" {0,3}(=+|-+)[ \t]*(?=\r|\n|$)")


def heading_title(title):
    """Remove a Pandoc heading's trailing attributes, retaining its other markup."""
    return HEADING_ATTRIBUTES.sub("", title).rstrip()


def front_matter_end(lines):
    """Return the first body line index after a delimited initial YAML mapping."""
    if len(lines) < 3 or lines[0].rstrip() != "---" or not lines[1].strip():
        return 0
    first_entry = None
    for index, line in enumerate(lines[1:], 1):
        if line.rstrip() in {"---", "..."}:
            if first_entry is None or re.match(r"[^\s#].*?:(?:\s|$)", first_entry):
                return index + 1
            if first_entry.startswith("{") and re.search(r"}[ \t]*(?:#.*)?$", last_entry):
                return index + 1
            return 0
        entry = line.strip()
        if entry and not entry.startswith("#"):
            last_entry = entry
            if first_entry is None:
                first_entry = entry
    return 0


def physical_lines(text):
    """Split Markdown at CR, LF or CRLF while preserving the source characters."""
    return io.StringIO(text, newline="").readlines()


def line_number(text, offset):
    number = 1
    for ending in re.finditer(r"\r\n?|\n", text):
        if ending.end() > offset:
            break
        number += 1
    return number


def markdown_prose_lines(text, *, mask_comments=False, mask_code=False, skip_metadata=False, skip_html_literals=False):
    """Yield source coordinates outside fences; selected hidden spans become NUL placeholders."""
    offset = int(text.startswith("\ufeff"))
    fence = None
    span_end = 0
    html_end = 0
    comment = False
    inspect_inline = mask_code or "<!--" in text
    previous_blank = True
    lines = physical_lines(text[offset:])
    metadata_end = front_matter_end(lines) if skip_metadata else 0
    for number, line in enumerate(lines, 1):
        if number <= metadata_end:
            offset += len(line)
            continue
        content = line.rstrip("\r\n")
        end = offset + len(content)
        prefix = 0
        if skip_html_literals and fence is None and offset >= span_end:
            start = max(offset, html_end)
            while start < end:
                literal = HTML_LITERAL_BLOCK.match(text, start)
                if not literal:
                    break
                start = html_end = literal.end()
            prefix = max(0, min(html_end, end) - offset)
            if html_end > offset and not content[prefix:].strip():
                offset += len(line)
                previous_blank = True
                continue
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", content) if offset >= span_end and not prefix else None
        was_fenced = fence is not None
        if marker:
            run, tail = marker.groups()
            if fence is None and (run[0] != "`" or "`" not in tail):
                fence = (run[0], len(run))
            elif fence and run[0] == fence[0] and len(run) >= fence[1] and not tail.strip():
                fence = None
        if fence is None and not was_fenced:
            visible = "\0" * prefix + line[prefix:] if prefix else line
            indented_code = previous_blank and content.expandtabs(4).startswith("    ")
            if inspect_inline and (span_end > offset or not indented_code):
                pos = offset + prefix
                while pos < end:
                    if pos < span_end:
                        stop = min(span_end, end)
                        if comment or mask_code:
                            visible = visible[:pos - offset] + "\0" * (stop - pos) + visible[stop - offset:]
                        pos = stop
                        continue
                    token = INLINE_MARKER.search(text, pos, end)
                    if not token:
                        break
                    pos = token.end()
                    if token[0] == "<!--":
                        closing = text.find("-->", pos)
                        span_end = len(text) if closing < 0 else closing + 3
                        comment = True
                        pos = token.start()
                    elif token[0].startswith("`"):
                        code = CODE_SPAN.match(text, token.start())
                        if code:
                            span_end = code.end()
                            comment = False
                            pos = token.start()
            if not (mask_code and indented_code):
                yield number, offset, visible if mask_comments or mask_code or prefix else line
            previous_blank = not visible.strip(" \t\r\n\0") or indented_code or atx_heading(visible) is not None
        else:
            previous_blank = True
        offset += len(line)


def atx_heading(line):
    heading = re.match(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t]*$", line.rstrip("\r\n"))
    if heading:
        title = re.sub(r"(?:^|[ \t]+)#+[ \t]*$", "", heading[2] or "").strip()
        return len(heading[1]), title
    return None


def markdown_headings(text, *, include_aliases=False):
    """Yield source offsets and titles, optionally pairing source titles with their visible aliases."""
    paragraph = []
    previous_line = 0
    previous_boundary = True
    for number, offset, line in markdown_prose_lines(text, mask_comments=True, skip_metadata=True, skip_html_literals=True):
        interrupted = number != previous_line + 1
        starts_block = previous_boundary or interrupted
        if interrupted:
            paragraph.clear()
        previous_line = number
        literal_prefix = len(line) - len(line.lstrip("\0"))
        if literal_prefix and HTML_LITERAL_CLOSE.search(text, offset, offset + literal_prefix):
            paragraph.clear()
            starts_block = True
            offset += literal_prefix
            line = line[literal_prefix:]
        else:
            literal_prefix = 0
        heading = None if literal_prefix and line.startswith((" ", "\t")) else atx_heading(line)
        underline = SETEXT_LINE.fullmatch(line.rstrip("\r\n"))
        if "\0" in line:
            if line.lstrip(" \t").startswith("\0"):  # A comment cannot introduce a heading on its closing line.
                paragraph.clear()
                previous_boundary = True
                continue
            line = re.sub(r"(?<=[ \t])\x00+[ \t]+", "", line).replace("\0", "")
            if heading:
                heading = atx_heading(line)
        content = line.rstrip("\r\n")
        previous_boundary = not content.strip() or heading is not None
        if heading:
            level, title = heading
            if include_aliases:
                title = (title, atx_heading(heading_title(content))[1])
            yield offset, level, title
        elif underline and paragraph:
            level = 1 if underline[1][0] == "=" else 2
            title = " ".join(paragraph)
            yield paragraph_start, level, (title, heading_title(title)) if include_aliases else title
        elif (starts_block and re.match(r" {0,3}\d{1,9}[.)][ \t]+\S", content)
              and SETEXT_LINE.match(text, offset + len(line))):
            # A single numbered line immediately above its underline is a Pandoc section title.
            paragraph_start = offset
            paragraph[:] = [content.strip()]
            continue
        elif (content.strip() and not underline
              and (paragraph or not content.expandtabs(4).startswith("    "))
              and not re.match(r" {0,3}(?:>|[-+*](?:\s|$)|\d{1,9}[.)](?:\s|$)|<!--)", content)
              and not re.fullmatch(r" {0,3}(?:(?:\*[ \t]*){3,}|(?:_[ \t]*){3,}|(?:-[ \t]*){3,})", content)):
            if not paragraph:
                paragraph_start = offset
            paragraph.append(line.strip())
            continue
        paragraph.clear()


def section_span(text, section):
    """Select a unique Markdown heading and its children, ignoring fenced code."""
    if section is None:
        return 0, len(text)
    headings = list(markdown_headings(text, include_aliases=True))
    wanted = section.strip().casefold()
    matches = [h for h in headings if any(title.casefold() == wanted for title in h[2])]
    if len(matches) != 1:
        raise ValueError(f"Expected one Markdown heading {section!r}; found {len(matches)}")
    start, level, _ = matches[0]
    end = next((pos for pos, depth, _ in headings if pos > start and depth <= level), len(text))
    return start, end


LINE_LOCATION = re.compile(r"\blines?\s+(\d+)(?:\s*,?\s*col(?:umn)?\.?\s+(\d+))?\b", re.I)


def single_line_location(location):
    """Recognize a single line inside a descriptive locator; keep ranges as prose."""
    location = location or ""
    matches = list(LINE_LOCATION.finditer(location))
    if len(matches) != 1 or re.match(r"\s*(?:[-–—,]|to\b|and\b)\s*\d", location[matches[0].end():], re.I):
        return None
    return matches[0]


def quote_offsets(text, quote, position, first_line):
    """Yield occurrences beginning at the supplied line/column, or anywhere if omitted."""
    start, end = 0, len(text)
    if position:
        lines = physical_lines(text)
        index = int(position[1]) - first_line
        if not 0 <= index < len(lines):
            return
        start = sum(map(len, lines[:index]))
        end = start + len(lines[index])
        if position[2]:
            column = int(position[2]) - 1
            if 0 <= column < len(lines[index]) and text.startswith(quote, start + column):
                yield start + column
            return
    offset = text.find(quote, start)
    while 0 <= offset < end:
        yield offset
        offset = text.find(quote, offset + 1)


def located_occurrence(text, quote, position, first_line, *, unique=False):
    offsets = quote_offsets(text, quote, position, first_line)
    first = next(offsets, None)
    if unique and next(offsets, None) is not None:
        return None
    return first


def replacement_offsets(text, quote, location, first_line, change_id):
    offsets = list(quote_offsets(text, quote, single_line_location(location), first_line))
    if not offsets:
        raise ValueError(f"{change_id}: replacement text missing from its stated {location}")
    return offsets


def init_run(input_path, output_root, section=None, references=None, reference_list=None, evidence_sources=None, *, brief=None):
    if (input_path is None) == (brief is None):
        raise ValueError("Supply exactly one manuscript path or writing brief")
    if brief is None:
        source = Path(input_path).resolve(strict=True)
        if source.suffix.lower() != ".md" or not source.is_file():
            raise ValueError("Input must be an existing UTF-8 Markdown file")
        original = source.read_bytes()
    else:
        if not brief.strip():
            raise ValueError("Writing brief must contain text")
        original = brief.encode("utf-8")
    section_span(original.decode("utf-8"), section)
    bundle = None
    if references or reference_list:
        from selected_references import collect, read_selection
        paths = list(references or [])
        provenance = None
        if reference_list:
            provenance, named_paths = read_selection(reference_list)
            paths.extend(named_paths)
        bundle = collect(paths, original)
        bundle["selection_list"] = provenance
        direct_count = len(references or [])
        for i, row in enumerate(bundle["references"]):
            row["selected_via"] = "argument" if i < direct_count else "reference_list"
    root = Path(output_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="apling-", dir=root))
    if brief is not None:
        source = run / "brief.md"
        write_new(source, brief)
    (run / "original.md").write_bytes(original)
    selection = {}
    if bundle:
        attachment = run / "selected-references.json"
        write_json(attachment, bundle)
        selection["selected_references_sha256"] = digest(attachment.read_bytes())
    if evidence_sources:
        from local_evidence import snapshot
        attachment = run / "source-evidence.json"
        write_json(attachment, snapshot(evidence_sources))
        selection["source_evidence_sha256"] = digest(attachment.read_bytes())
    write_json(run / "manifest.json", {
        **selection,
        "source_kind": "brief" if brief is not None else "file",
        "run_id": run.name,
        "input_path": str(source),
        "input_sha256": digest(original),
        "section": section,
        "write_policy": "propose_only",
        "revision_trace_version": 2,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
    return run


def require(record, fields, label):
    if not isinstance(record, dict) or any(field not in record for field in fields):
        raise ValueError(f"Missing fields in {label}: {', '.join(fields)}")


def validate_context(context):
    require(context, ["primary_task", "pipeline", "loaded_rules", "host", "model", "tools", "limitations"], "context")
    taxonomy = json.loads((Path(__file__).resolve().parents[1] / "taxonomy.yaml").read_bytes())
    tasks = taxonomy["tasks"]
    if context["primary_task"] is not None and context["primary_task"] not in tasks:
        raise ValueError(f"Unknown primary_task. Use null for an unsupported main task or one of: {', '.join(tasks)}")
    if not isinstance(context["pipeline"], list) or any(task not in tasks for task in context["pipeline"]):
        raise ValueError(f"pipeline must be an ordered list of task IDs from the taxonomy: {', '.join(tasks)}")
    if context["primary_task"] is not None and context["pipeline"] and context["primary_task"] != context["pipeline"][0]:
        raise ValueError("primary_task must be the first task in a declared pipeline")
    if context.get("depth") is not None and context["depth"] not in taxonomy["depths"]:
        raise ValueError(f"Unknown depth. Use null if unknown or one of: {', '.join(taxonomy['depths'])}")


def validate_records(revisions, evidence, audit):
    """Check protocol invariants, not the truth or completeness of model judgments."""
    if not isinstance(revisions, list) or not isinstance(evidence, list):
        raise ValueError("Revision log and evidence ledger must be lists")
    change_ids = set()
    for item in revisions:
        require(item, ["change_id", "original_location", "proposed_location", "original_text",
                       "proposed_text", "reason", "meaning_changed", "confirmation"], "revision")
        if not isinstance(item["change_id"], str) or not item["change_id"] or item["change_id"] in change_ids:
            raise ValueError("Revision change_id must be a unique nonempty string")
        change_ids.add(item["change_id"])
        if item["confirmation"] not in {"pending", "accepted", "rejected"}:
            raise ValueError("Invalid revision confirmation")
        if not isinstance(item["meaning_changed"], bool):
            raise ValueError("meaning_changed must be boolean")
        for field in ("original_text", "proposed_text", "reason"):
            if not isinstance(item[field], str) or (field == "reason" and not item[field].strip()):
                raise ValueError(f"Invalid revision {field}")
        for field in ("original_location", "proposed_location"):
            if item[field] is not None and not isinstance(item[field], str):
                raise ValueError(f"Invalid revision {field}")
    enums = {
        "claim_version": {"original", "proposed", "deleted"},
        "source_type": {"manuscript", "literature"},
        "purpose": {"evidence", "exemplar"},
        "read_scope": {"metadata", "abstract", "excerpt", "full_text"},
        "citation_match": {"matched", "mismatch", "unverified", "not_applicable"},
        "source_identity": {"verified", "conflict", "unverified", "not_applicable"},
        "support_level": {"supports", "partial", "unsupported", "contradicts", "unverified"},
    }
    for item in evidence:
        require(item, ["claim_id", "claim_text", "manuscript_location", "related_claim_ids", "source_id",
                       "source_location", "reason", *enums], "evidence")
        for field, values in enums.items():
            if not isinstance(item[field], str) or item[field] not in values:
                raise ValueError(f"Invalid evidence {field}")
        for field in ("claim_id", "claim_text", "manuscript_location", "source_id", "reason"):
            if not isinstance(item[field], str) or not item[field].strip():
                raise ValueError(f"Missing evidence {field}")
        if not isinstance(item["related_claim_ids"], list) or any(not isinstance(x, str) for x in item["related_claim_ids"]):
            raise ValueError("related_claim_ids must be a string list")
        if item["source_location"] is not None and not isinstance(item["source_location"], str):
            raise ValueError("source_location must be a string or null")
        if item["support_level"] != "unverified":
            if item["purpose"] == "exemplar":
                raise ValueError("A writing exemplar cannot establish research claim support")
            if item["read_scope"] == "metadata" or not item["source_location"] or not item["source_location"].strip():
                raise ValueError("Support judgments require read content and a source location")
    require(audit, ["result", "checked_scope", "checks", "limitations"], "audit")
    if audit["result"] not in {"complete", "partial", "failed"}:
        raise ValueError("Invalid audit result")
    if not isinstance(audit["checked_scope"], str) or not audit["checked_scope"].strip():
        raise ValueError("Audit must name checked scope")
    if not isinstance(audit["limitations"], list) or any(not isinstance(x, str) for x in audit["limitations"]):
        raise ValueError("Audit limitations must be a string list")
    if not isinstance(audit["checks"], list) or not audit["checks"]:
        raise ValueError("Audit needs at least one check")
    for check in audit["checks"]:
        require(check, ["name", "status", "reason"], "audit check")
        if check["status"] not in {"pass", "fail", "not_run", "not_applicable"}:
            raise ValueError("Invalid check status")
        if any(not isinstance(check[x], str) or not check[x].strip() for x in ("name", "reason")):
            raise ValueError("Check name and reason must be nonempty strings")
        if check["status"] == "not_run" and audit["result"] == "complete":
            raise ValueError("A run with requested checks not_run cannot be complete")


def verify_targets(bundle, evidence, section, before, after):
    if bundle.get("trace_version", 1) < 2:
        return
    from selected_references import PREFIX
    rows = [row for row in evidence if row["source_id"].startswith(PREFIX)]
    for proposed in (False, True):
        group = [row for row in rows if (row["claim_version"] == "proposed") == proposed]
        if not group:
            continue
        text = after if proposed else before
        if text is None:
            raise ValueError("A proposed exemplar target needs a candidate; use an original target for advice")
        start, end = section_span(text, section)
        first_line = line_number(text, start)
        lines = [line.rstrip("\r\n") for line in physical_lines(text[start:end])]
        for row in group:
            line, quote = row.get("manuscript_line"), row.get("manuscript_quote")
            if (type(line) is not int or not first_line <= line < first_line + len(lines)
                    or not isinstance(quote, str) or not quote.strip() or quote not in lines[line - first_line]):
                raise ValueError("Selected exemplar needs an exact manuscript quote on its stated line within scope")


def quote_alignment(text, quote):
    """Keep exact occurrences indivisible when aligning surrounding manuscript lines."""
    tokens, offsets = [], {}
    end = 0
    for match in re.finditer(re.escape(quote), text):
        tokens.extend(physical_lines(text[end:match.start()]))
        offsets[len(tokens)] = match.start()
        tokens.append(None)
        end = match.end()
    tokens.extend(physical_lines(text[end:]))
    return tokens, offsets


def verify_one_sided_edits(edits, source, other, first_line):
    for quote, records in edits.items():
        occurrences = [m.start() for m in re.finditer(re.escape(quote), source)]
        remaining = other.count(quote)
        if len(occurrences) - remaining < len(records):
            raise ValueError(f"{records[0][0]}: the text difference does not show the recorded insertion or deletion")
        changed = set(occurrences)
        if remaining:
            tokens, offsets = quote_alignment(source, quote)
            other_tokens, _ = quote_alignment(other, quote)
            matcher = difflib.SequenceMatcher(None, tokens, other_tokens, autojunk=False)
            for start, _, size in matcher.get_matching_blocks():
                changed.difference_update(offsets[i] for i in range(start, start + size) if i in offsets)
        unlocated = []
        for change_id, location in records:
            anchor = single_line_location(location)
            if anchor:
                matches = list(quote_offsets(source, quote, anchor, first_line))
            else:
                unlocated.append(change_id)
                continue
            if len(matches) > 1 and len(changed.intersection(matches)) == 1:
                matches = list(changed.intersection(matches))
            if len(matches) != 1:
                raise ValueError(f"{change_id}: locate the exact quote with its manuscript line and, if needed, column")
            if matches[0] not in changed:
                raise ValueError(f"{change_id}: this occurrence was unchanged or already recorded")
            changed.remove(matches[0])
        if unlocated and (len(unlocated) != 1 or len(changed) != 1):
            raise ValueError(f"{unlocated[0]}: several occurrences are possible; give the manuscript line and column")


def text_alignment(before, after):
    """Align physical lines, refining only changed blocks to character positions."""
    a, b = physical_lines(before), physical_lines(after)
    left = list(accumulate(map(len, a), initial=0))
    right = list(accumulate(map(len, b), initial=0))
    for tag, i, j, k, l in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        x, y = left[i], right[k]
        if tag == "replace":
            matcher = difflib.SequenceMatcher(None, before[x:left[j]], after[y:right[l]], autojunk=False)
            for part, a0, a1, b0, b1 in matcher.get_opcodes():
                yield part, x + a0, x + a1, y + b0, y + b1
        else:
            yield tag, x, left[j], y, right[l]


def preceding_span(later, earlier, start, end):
    """Project a nonempty excerpt of an intermediate revision back to its earlier wording."""
    spans = []
    for tag, a, b, c, d in text_alignment(later, earlier):
        left, right = max(start, a), min(end, b)
        if left < right:
            if tag == "equal":
                spans.append((c + left - a, c + right - a))
            else:
                spans.append((c, d))
    return spans[0][0], spans[-1][1]


def aligned_replacement(alignment, old_offsets, new_offsets, old, new, both_reworded):
    old_size, new_size = len(old), len(new)

    def contains(offsets, low, high):
        index = bisect_left(offsets, low)
        return index < len(offsets) and offsets[index] <= high

    def mapped_boundary(x):
        index = bisect_left(alignment, x, key=lambda opcode: opcode[2])
        low = high = None
        while index < len(alignment):
            tag, a, _, c, d = alignment[index]
            if a > x:
                break
            if tag == "equal":
                c = d = c + x - a
            if low is None:
                low = c
            high = d
            index += 1
        return low, high

    for x in old_offsets:
        low, high = mapped_boundary(x)
        end_low, end_high = mapped_boundary(x + old_size)
        end_low, end_high = end_low - new_size, end_high - new_size
        if contains(new_offsets, max(low, end_low), min(high, end_high)):
            return True
        # An adjacent insertion or deletion can absorb the other edge of a rewritten sentence.
        if both_reworded and (contains(new_offsets, low, high) or contains(new_offsets, end_low, end_high)):
            return True
    # Adjacent revisions can share a changed block. Compare the portions differing in the log.
    prefix = len(os.path.commonprefix((old, new)))
    suffix = len(os.path.commonprefix((old[prefix:][::-1], new[prefix:][::-1])))
    for tag, a, b, c, d in alignment:
        if tag == "replace" and old_size > prefix + suffix and new_size > prefix + suffix:
            if (contains(old_offsets, a - old_size + suffix + 1, b - prefix - 1)
                    and contains(new_offsets, c - new_size + suffix + 1, d - prefix - 1)):
                return True
    # A paragraph can be moved away from its original neighbours and revised in the same proposal.
    removed = any(contains(old_offsets, a, b - old_size) for tag, a, b, _, _ in alignment if tag == "delete")
    added = any(contains(new_offsets, c, d - new_size) for tag, _, _, c, d in alignment if tag == "insert")
    return removed and added


def verify_revision_texts(revisions, original_section, candidate_section, original_line=1, candidate_line=1):
    """Check text for active proposals. Earlier versions can have different wording."""
    def normalized(text):
        return text.replace("\r\n", "\n").replace("\r", "\n")

    before, after = normalized(original_section), normalized(candidate_section)
    by_id = {row["change_id"]: row for row in revisions}
    superseded = set()
    for row in revisions:
        previous = row.get("supersedes")
        if previous is not None and (not isinstance(previous, str) or not previous.strip()):
            raise ValueError("Invalid supersedes value in revision log")
        if previous and row["confirmation"] != "rejected":
            superseded.add(previous)
    checked = set()
    deletions, insertions = defaultdict(list), defaultdict(list)
    alignment = None
    for row in revisions:
        current_id = row["change_id"]
        chain = set()
        parent = current_id
        while parent in by_id and parent not in checked:
            if parent in chain:
                raise ValueError("Revision supersedes links contain a cycle")
            chain.add(parent)
            parent = by_id[parent].get("supersedes")
        checked.update(chain)
        if row["confirmation"] == "rejected":
            continue
        old, new = normalized(row["original_text"]), normalized(row["proposed_text"])
        previous = by_id.get(row.get("supersedes"))
        if not old and not new:
            raise ValueError(f"{current_id}: revision has no original or proposed text")
        if old not in before and (not previous or old not in normalized(previous["proposed_text"])):
            raise ValueError(f"{current_id}: original text missing from the authorized section or preceding proposal")
        if current_id not in superseded and new not in after:
            raise ValueError(f"{current_id}: proposed text missing from the final authorized section")
        if current_id in superseded:
            continue
        # Compare an uninterrupted chain of replacements to its first snapshot.
        origin = row
        while previous and previous["confirmation"] != "rejected" and old == normalized(previous["proposed_text"]):
            origin = previous
            old = normalized(origin["original_text"])
            previous = by_id.get(origin.get("supersedes"))
        if old and new and old != new:
            # A later stage can quote a shorter excerpt of an earlier proposal. Use the enclosing
            # original to retain the right occurrence when several groups reported the same value.
            container, start, end = old, 0, len(old)
            while previous and previous["confirmation"] != "rejected" and start < end:
                intermediate = normalized(previous["proposed_text"])
                offset = intermediate.find(container)
                if offset < 0 or intermediate.find(container, offset + 1) >= 0:
                    break
                container = normalized(previous["original_text"])
                start, end = preceding_span(intermediate, container, offset + start, offset + end)
                origin = previous
                previous = by_id.get(origin.get("supersedes"))
            old = container[start:end]
            if old == new:
                continue
            if before == after:
                raise ValueError(f"{current_id}: the unchanged section does not show the recorded replacement")
            new_offsets = replacement_offsets(after, new, row.get("proposed_location"), candidate_line, current_id)
            if old and (not previous or container not in normalized(previous["proposed_text"])):
                locations = replacement_offsets(before, container, origin.get("original_location"), original_line, current_id)
                old_offsets = [offset + start for offset in locations]
                if alignment is None:
                    alignment = list(text_alignment(before, after))
                reworded = old not in after and new not in before
                if not aligned_replacement(alignment, old_offsets, new_offsets, old, new, reworded):
                    raise ValueError(f"{current_id}: the text difference does not show the recorded replacement at the cited location")
        if old and not new and old in before:
            deletions[old].append((current_id, origin.get("original_location")))
        if new and not old:
            insertions[new].append((current_id, row.get("proposed_location")))
    verify_one_sided_edits(deletions, before, after, original_line)
    verify_one_sided_edits(insertions, after, before, candidate_line)


def verify_supplements(run, audit):
    """Verify additional run-local observations named in the sealed audit."""
    files = audit.get("supplemental_output_sha256", {})
    if not isinstance(files, dict):
        raise ValueError("Supplemental outputs need a filename-to-SHA256 mapping")
    if os.path.lexists(run / "section-draft.md") and "section-draft.md" not in files:
        raise ValueError("Register section-draft.md in the audit's supplemental_output_sha256")
    reserved = {*BASE_FILES, "candidate.md", "changes.diff", "selected-references.json",
                "source-evidence.json", "finalized.json"}
    for name, sha in files.items():
        if (not isinstance(name, str) or not name or name in {".", ".."} or name in reserved
                or "/" in name or "\\" in name or ":" in name or "\0" in name
                or not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{64}", sha)):
            raise ValueError("Invalid run-local supplemental filename or checksum")
        path = run / name
        if path.is_symlink() or not path.is_file() or digest(path.read_bytes()) != sha:
            raise ValueError(f"Missing or changed supplemental output: {name}")
    return len(files)


def verify_local_brief(run, manifest):
    if manifest.get("source_kind") == "brief":
        path = run / "brief.md"
        if path.is_symlink() or not path.is_file() or digest(path.read_bytes()) != manifest["input_sha256"]:
            raise ValueError("Run-local brief.md is missing or changed")


def finalize_run(run_path):
    run = Path(run_path).resolve(strict=True)
    manifest_bytes = (run / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    require(manifest, ["input_path", "input_sha256", "section", "write_policy"], "manifest")
    if manifest["write_policy"] != "propose_only":
        raise ValueError("Only propose_only is implemented")
    if (run / "finalized.json").exists() or (run / "changes.diff").exists():
        raise ValueError("Final outputs already exist; create a new run")
    original = (run / "original.md").read_bytes()
    if digest(original) != manifest["input_sha256"]:
        raise ValueError("Original snapshot changed")
    verify_local_brief(run, manifest)
    if digest(Path(manifest["input_path"]).read_bytes()) != manifest["input_sha256"]:
        raise ValueError("Source manuscript changed; create a new run and redo the diff")
    inputs = {"manifest.json": manifest_bytes, "original.md": original}
    for filename in RECORD_FILES:
        if not (run / filename).is_file():
            raise ValueError(f"Missing required output: {filename}")
        inputs[filename] = (run / filename).read_bytes()
    if not inputs["report.md"].decode("utf-8").strip():
        raise ValueError("Report must not be empty")
    context = json.loads(inputs["context.json"])
    validate_context(context)
    revisions = json.loads(inputs["revision-log.json"])
    evidence = [json.loads(line) for line in physical_lines(inputs["evidence-ledger.jsonl"].decode("utf-8")) if line.strip()]
    audit = json.loads(inputs["audit.json"])
    validate_records(revisions, evidence, audit)
    verify_supplements(run, audit)
    tasks = {context["primary_task"], *context["pipeline"]}
    if "section-writer" in tasks:
        draft = run / "section-draft.md"
        has_candidate = (run / "candidate.md").is_file()
        separate_edit = draft.is_file() and not tasks.isdisjoint(
            {"language-editor", "structural-editor", "journal-adapter", "submission-checker"})
        if has_candidate and (manifest.get("source_kind") == "brief"
                              or (manifest["section"] is None and not separate_edit)):
            raise ValueError("Deliver new prose as section-draft.md. Use --input and --section for a replacement.")
        if draft.is_file() and not draft.read_text(encoding="utf-8").strip():
            raise ValueError("A delivered section-draft.md must contain text")
        if audit["result"] == "complete" and not has_candidate and not draft.is_file():
            raise ValueError("A completed new section needs a nonempty sealed section-draft.md")
    def read_attachment(name, checksum_field, label, fallback):
        path = run / name
        checksum = manifest.get(checksum_field)
        if checksum is None and not path.exists():
            return fallback
        if not path.is_file():
            raise ValueError(f"{label} snapshot changed or is missing")
        inputs[name] = path.read_bytes()
        if digest(inputs[name]) != checksum:
            raise ValueError(f"{label} snapshot changed or is missing")
        return json.loads(inputs[name])

    bundle = read_attachment("selected-references.json", "selected_references_sha256", "Selected reference", {"references": []})
    from selected_references import verify_usage
    verify_usage(bundle, evidence)
    research_sources = read_attachment("source-evidence.json", "source_evidence_sha256", "Research source", {})
    if research_sources or manifest.get("revision_trace_version") == 2:
        from local_evidence import verify_quotes
        verify_quotes(research_sources, evidence)
    diff_text = None
    candidate = run / "candidate.md"
    before = original.decode("utf-8")
    after = None
    if candidate.exists():
        inputs[candidate.name] = candidate.read_bytes()
        after = inputs[candidate.name].decode("utf-8")
        start, end = section_span(before, manifest["section"])
        new_start, new_end = section_span(after, manifest["section"])
        if before[:start] != after[:new_start] or before[end:] != after[new_end:]:
            raise ValueError("Candidate changes text outside the authorized section")
        if manifest.get("revision_trace_version") == 2:
            verify_revision_texts(revisions, before[start:end], after[new_start:new_end],
                                  line_number(before, start), line_number(after, new_start))
        # Mark missing final newlines so patch tools can reconstruct the candidate.
        # Unified patches use LF records. CR-only newlines and Unicode separators remain file content.
        lines = difflib.unified_diff(io.StringIO(before).readlines(), io.StringIO(after).readlines(),
                                     fromfile="original.md", tofile="candidate.md")
        diff_text = "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n" for line in lines)
    elif revisions:
        raise ValueError("A revision log requires candidate.md")
    verify_targets(bundle, evidence, manifest["section"], before, after)
    hashes = {name: digest(data) for name, data in inputs.items()}
    for name in inputs:
        if (run / name).is_symlink() or digest((run / name).read_bytes()) != hashes[name]:
            raise ValueError(f"Run input changed or is a symbolic link: {name}")
    if digest(Path(manifest["input_path"]).read_bytes()) != manifest["input_sha256"]:
        raise ValueError("Source manuscript changed; create a new run and redo the diff")
    if diff_text is not None:
        write_new(run / "changes.diff", diff_text)
        hashes["changes.diff"] = digest(diff_text.encode())
    seal = {
        "result": audit["result"],
        "automatic_checks": {"source_unchanged": "pass", "snapshot_unchanged": "pass",
                             "outside_scope_unchanged": "pass" if after is not None else "not_applicable",
                             "record_invariants": "pass"},
        "not_proven": ["semantic_preservation", "evidence_truth", "revision_log_completeness", "journal_compliance"],
        "files": hashes,
        "finalized_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        write_json(run / "finalized.json", seal)
    except OSError:
        if diff_text is not None and not (run / "finalized.json").exists():
            (run / "changes.diff").unlink()
        raise
    return run / "finalized.json"


def verify_run(run_path, seal_sha256=None):
    """Check archived bytes without reopening the author's live manuscript."""
    run = Path(run_path)
    seal_path = run / "finalized.json"
    if seal_path.is_symlink():
        raise ValueError("Expected a run-local seal")
    data = seal_path.read_bytes()
    if seal_sha256 is not None and digest(data) != seal_sha256:
        raise ValueError("Seal checksum differs from the supplied checksum")
    seal = json.loads(data)
    hashes = seal["files"]
    expected = set(BASE_FILES)
    if any((run / name).exists() for name in ("candidate.md", "changes.diff")):
        expected.update(("candidate.md", "changes.diff"))
    for name in ("selected-references.json", "source-evidence.json"):
        if (run / name).exists():
            expected.add(name)
    if not isinstance(hashes, dict) or set(hashes) != expected:
        raise ValueError("Seal file list differs from the run artifacts")
    audit = None
    for name, checksum in hashes.items():
        file = run / name
        if file.is_symlink() or not file.is_file():
            raise ValueError(f"Missing or changed sealed file: {name}")
        contents = file.read_bytes()
        if digest(contents) != checksum:
            raise ValueError(f"Missing or changed sealed file: {name}")
        if name == "manifest.json":
            verify_local_brief(run, json.loads(contents))
        if name == "audit.json":
            audit = json.loads(contents)
    result = {"files_verified": len(hashes), "seal_sha256": digest(data)}
    supplements = verify_supplements(run, audit)
    if supplements:
        result["supplemental_files_verified"] = supplements
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init")
    source = init.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path)
    source.add_argument("--brief", help="Verbatim writing brief for a new standalone output")
    init.add_argument("--output-root", required=True, type=Path)
    init.add_argument("--section")
    init.add_argument("--reference", action="append", type=Path, help="Selected local writing exemplar (repeatable)")
    init.add_argument("--reference-list", type=Path, help="Named JSON list of selected local writing exemplars")
    init.add_argument("--evidence-source", action="append", type=Path, help="Local research evidence in Markdown, TXT, PDF, CSV or TSV (repeatable)")
    seal = commands.add_parser("finalize")
    seal.add_argument("--run", required=True, type=Path)
    verify = commands.add_parser("verify", help="Check the files of a sealed run, including older runs")
    verify.add_argument("--run", required=True, type=Path)
    verify.add_argument("--seal-sha256", help="Compare with a separately recorded seal checksum")
    args = parser.parse_args()
    try:
        if args.command == "init":
            result = init_run(args.input, args.output_root, args.section, args.reference, args.reference_list, args.evidence_source, brief=args.brief)
        elif args.command == "verify":
            result = json.dumps(verify_run(args.run, args.seal_sha256))
        else:
            result = finalize_run(args.run)
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"apling: {error}", file=sys.stderr)
        return 1
    print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
