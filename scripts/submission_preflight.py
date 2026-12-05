#!/usr/bin/env python3
"""Collect local submission-check observations from Markdown or a Word review copy."""
import argparse
from collections import defaultdict
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import subprocess
import unicodedata
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from run_workspace import SETEXT_LINE, atx_heading, digest, heading_title, markdown_prose_lines, physical_lines, write_json
from word_revisions import PENDING

LABEL = re.compile(r"^((?:corresponding\s+)?authors?|affiliations?|funding|acknowledg(?:e)?ments?"
                   r"|通[讯信]作者|作者(?:信息|简介|单位)?|署名|基金(?:项目)?|致谢)\s*(?:[:：]|$)", re.I)
LEADING_EMPHASIS = re.compile(r"^(\*{1,3}|_{1,3})(?=\S)(.+?)(?<=\S)\1(?:(?<=\*)|(?!\w))")
PIPE_DIVIDER = re.compile(r"[ \t]*\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*")
TOKEN = re.compile(r"[^\W_]+(?:[-–.'’][^\W_]+)*")
WML = {"http://schemas.openxmlformats.org/wordprocessingml/2006/main",
       "http://purl.oclc.org/ooxml/wordprocessingml/main"}
CORE = "{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}"
EXTENDED = {"http://schemas.openxmlformats.org/officeDocument/2006/extended-properties",
            "http://purl.oclc.org/ooxml/officeDocument/extendedProperties"}


def selected_ranges(values, count):
    if not values:
        return [(1, count)] if count else []
    ranges = []
    for value in values:
        match = re.fullmatch(r"([1-9]\d*)(?:-([1-9]\d*))?", value)
        if not match:
            raise ValueError("Select a line N or an inclusive range N-M")
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= count:
            raise ValueError("Line range is outside the supplied Markdown")
        ranges.append((first, last))
    ranges.sort()
    if any(b >= c for (_, b), (c, _) in zip(ranges, ranges[1:])):
        raise ValueError("Overlapping line ranges would count text twice")
    return ranges


def identity_label(line, table_row=False, setext=False):
    line = line.replace("\0", "").strip()
    if table_row:
        line = line.removeprefix("|").partition("|")[0].strip()
    line = re.sub(r"^(?:[-+*]|[0-9]{1,9}[.)])[ \t]+", "", line, count=1)
    heading = atx_heading(line)
    if heading or setext:
        line = heading_title(heading[1] if heading else line)
    return LABEL.match(LEADING_EMPHASIS.sub(r"\2", line, count=1))


def list_contents(lines, hidden=()):
    """Strip list containers so a loose item's own indentation governs code blocks."""
    indents = []
    fence = None
    for number, raw in enumerate(lines, 1):
        line = raw.expandtabs(4)
        if not line.strip():
            yield ""
            continue
        indent = len(line) - len(line.lstrip(" "))
        if fence:
            start, delimiter = fence
            if indent >= start:
                end = line.strip()
                if indent - start < 4 and len(end) >= len(delimiter) and not end.strip(delimiter[0]):
                    fence = None
                yield ""
                continue
            fence = None
        while indents and indent < indents[-1]:
            indents.pop()
        base = indents[-1] if indents else 0
        content = line[base:]
        marker = re.match(r"^ {0,3}(?:[-+*]|[0-9]{1,9}[.)])( +)", content)
        if marker and number not in hidden:
            gap = len(marker[1])
            # Five spaces after the marker start indented code inside the new item.
            base += marker.start(1) + 1 if gap > 4 else marker.end()
            indents.append(base)
            content = "" if gap > 4 else content[marker.end():]
        opening = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", content)
        if opening and number not in hidden and not (opening[1][0] == "`" and "`" in opening[2]):
            fence = (base, opening[1])
            content = ""
        yield content


def text_counts(content):
    # Use NFC only for the Latin token measure. Character counts retain the source spelling.
    latin = "".join(c if c.isdecimal() or unicodedata.name(c, "").startswith("LATIN ")
                    or c in "-–.'’" else " " for c in unicodedata.normalize("NFC", content))
    return {"nonspace_characters": sum(not c.isspace() for c in content),
            "han_ideographs": sum(unicodedata.name(c, "").startswith(("CJK UNIFIED IDEOGRAPH-", "CJK COMPATIBILITY IDEOGRAPH-")) or c == "〇" for c in content),
            "latin_numeric_tokens": len(TOKEN.findall(latin))}


class PandocBodyText(HTMLParser):
    """Collect body text without markup or generated footnote markers."""

    boundaries = set("address article aside blockquote br caption dd details div dl dt figcaption figure h1 h2 h3 h4 h5 h6 hr li mi mn mtext ol p pre section summary table td th tr ul".split())
    void = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip_tag = None
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.skip_tag:
            if tag == self.skip_tag:
                self.skip_depth += 1
            return
        if tag in self.boundaries:
            self.parts.append(" ")
        if tag in self.void:
            return
        if ("hidden" in attrs or tag in {"annotation", "annotation-xml", "script", "style", "template"}
                or attrs.get("role") in {"doc-noteref", "doc-backlink"}):
            self.skip_tag, self.skip_depth = tag, 1

    def handle_endtag(self, tag):
        if self.skip_tag:
            if tag == self.skip_tag:
                self.skip_depth -= 1
                if not self.skip_depth:
                    self.skip_tag = None
            return
        if tag in self.boundaries:
            self.parts.append(" ")

    def handle_data(self, data):
        if self.skip_tag is None:
            self.parts.append(data)


def exclude_heading_sections(node, matches):
    """Remove each selected heading and its lower-level sections in the same block list."""
    if isinstance(node, dict):
        exclude_heading_sections(node.get("c"), matches)
    elif isinstance(node, list):
        kept = []
        skip_level = None
        for child in node:
            exclude_heading_sections(child, matches)
            if isinstance(child, dict) and child.get("t") == "Header":
                level, attrs, _ = child["c"]
                if skip_level is not None and level <= skip_level:
                    skip_level = None
                if attrs[0] in matches:
                    matches[attrs[0]] += 1
                    if skip_level is None:
                        skip_level = level
            if skip_level is None:
                kept.append(child)
        node[:] = kept


def pandoc_body_counts(data, exclude_ids):
    def convert(source, *formats):
        process = subprocess.run(["pandoc", "--sandbox", *formats], input=source,
                                 capture_output=True, timeout=90, check=True)
        if re.search(rb"^\[WARNING\] Could not convert TeX math\b", process.stderr, re.M):
            raise ValueError("Pandoc could not render a formula. Check the equation and measure the final submission copy.")
        return process.stdout

    try:
        reader = "--from=markdown"
        if exclude_ids:
            document = json.loads(convert(data, reader, "--to=json"))
            matches = dict.fromkeys(exclude_ids, 0)
            exclude_heading_sections(document["blocks"], matches)
            for heading, count in matches.items():
                if count != 1:
                    raise ValueError(f"Expected exactly one Pandoc heading with ID {heading!r}, found {count}")
            data = json.dumps(document, ensure_ascii=False).encode("utf-8")
            reader = "--from=json"
        rendered = convert(data, reader, "--to=html5", "--mathml", "--wrap=none", "--no-highlight")
    except FileNotFoundError as error:
        raise ValueError("--pandoc-body requires a local pandoc executable") from error
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise ValueError("Pandoc could not render the Markdown body") from error
    parser = PandocBodyText()
    parser.feed(rendered.decode("utf-8"))
    parser.close()
    return text_counts("".join(parser.parts))


def markdown_observations(data, ranges):
    text = data.decode("utf-8-sig")
    lines = [line.rstrip("\r\n") for line in physical_lines(text)]
    sections = selected_ranges(ranges, len(lines))
    blocks = list(list_contents(lines))
    block_text = "\n".join(blocks)
    if "<!--" in text:
        hidden = {n for n, _, line in markdown_prose_lines(block_text, mask_comments=True)
                  if line.lstrip(" \t").startswith("\0")}
        blocks = list(list_contents(lines, hidden))
        block_text = "\n".join(blocks)
    prose = {}
    # A code span may cross a physical line. Keep its text from supplying a label
    # while preserving visible code delimiters that interrupt would-be labels.
    outside_code = None if "`" not in text else {
        n: line for n, _, line in markdown_prose_lines(block_text, mask_comments=True, mask_code=True)}
    last_paragraph_line = None
    last_table_line = None
    for number, _, masked in markdown_prose_lines(block_text, mask_comments=True):
        raw = lines[number - 1]
        # Indented code can start at a block boundary, but cannot interrupt a paragraph.
        block = blocks[number - 1]
        if not block.strip() or (block.startswith("    ") and last_paragraph_line != number - 1):
            continue
        heading = atx_heading(raw)
        table_row = "|" in block and (last_table_line == number - 1 or (
            last_paragraph_line != number - 1 and number < len(blocks) and "|" in blocks[number]
            and PIPE_DIVIDER.fullmatch(blocks[number]) is not None))
        if table_row:
            last_table_line = number
        setext = (last_paragraph_line != number - 1 and number < len(blocks)
                  and SETEXT_LINE.fullmatch(blocks[number]) is not None)
        label = identity_label(masked, table_row, setext)
        if label and outside_code is not None and not identity_label(outside_code.get(number, ""), table_row, setext):
            label = None
        prose[number] = (heading, label)
        last_paragraph_line = None if heading else number
    selected, labels = [], []
    for first, last in sections:
        for number in range(first, last + 1):
            line = lines[number - 1]
            heading, label = prose.get(number, (None, None))
            if heading:
                line = heading[1]
            selected.append(line)
            if label:
                labels.append({"line": number, "label": label[1]})
    return {"format": "markdown", "source_lines": len(lines), "included_lines": sections,
            "local_counts": text_counts("\n".join(selected)),
            "counting_method": "ATX heading delimiters removed. Other markup and punctuation retained. Latin letters and decimal digits are grouped with internal apostrophes, periods or hyphen/dash.",
            "visible_identity_labels": labels,
            "limits": ["Counts describe selected Markdown lines. Journal counting rules, unseen components, file metadata and unlabeled identifying text require separate review."]}


def word_observations(data):
    findings, inspected, other_stories = [], [], []
    with ZipFile(io.BytesIO(data)) as package:
        names = package.namelist()
        if "word/document.xml" not in names or len(names) != len(set(names)):
            raise ValueError("Expected a Word package with an unambiguous main document")
        for part in sorted(names):
            if part in {"docProps/core.xml", "docProps/app.xml"}:
                root = ET.fromstring(package.read(part))
                if part == "docProps/core.xml":
                    if root.tag != CORE + "coreProperties":
                        raise ValueError("Unrecognized Word core properties")
                    fields = [("{http://purl.org/dc/elements/1.1/}creator", "creator"),
                              (CORE + "lastModifiedBy", "last_modified_by")]
                else:
                    namespace, _, tag = root.tag[1:].partition("}")
                    if namespace not in EXTENDED or tag != "Properties":
                        raise ValueError("Unrecognized Word extended properties")
                    fields = [(f"{{{namespace}}}Company", "company"), (f"{{{namespace}}}Manager", "manager")]
                inspected.append(part)
                for tag, kind in fields:
                    n = sum(bool((node.text or "").strip()) for node in root.findall(tag))
                    if n:
                        findings.append({"part": part, "field": kind, "occurrences": n})
                continue
            if not re.fullmatch(r"word/(?:document|comments|footnotes|endnotes|header\d+|footer\d+)\.xml", part):
                continue
            root = ET.fromstring(package.read(part))
            ns, _, name = root.tag[1:].partition("}")
            prefix = "{" + ns + "}"
            if ns not in WML or (part == "word/document.xml" and
                                 (name != "document" or root.find(prefix + "body") is None)):
                raise ValueError(f"Unrecognized WordprocessingML part: {part}")
            inspected.append(part)
            if name in {"hdr", "ftr", "footnotes", "endnotes"}:
                other_stories.append(part)
            locations = defaultdict(list)
            paragraphs = {p: i for i, p in enumerate(root.iter(prefix + "p"), 1)}
            parents = {child: parent for parent in root.iter() for child in parent}
            for ordinal, node in enumerate(root.iter(), 1):
                if not node.tag.startswith(prefix):
                    continue
                tag = node.tag[len(prefix):]
                fields = []
                if tag == "comment":
                    fields.append("comment")
                if tag in {"commentRangeStart", "commentReference"}:
                    fields.append("comment_anchor")
                if PENDING.fullmatch(tag):
                    fields.append("tracked_revision")
                if node.get(prefix + "author", "").strip():
                    fields.append("author_attribute")
                if fields:
                    position = {"element": ordinal}
                    ancestor = node
                    while ancestor is not None and ancestor not in paragraphs:
                        ancestor = parents.get(ancestor)
                    if ancestor is not None:
                        position["paragraph"] = paragraphs[ancestor]
                    for field in fields:
                        locations[field].append(position)
            findings.extend({"part": part, "field": kind, "occurrences": len(positions), "locations": positions}
                            for kind, positions in sorted(locations.items()))
    return {"format": "docx", "inspected_parts": inspected, "findings": findings,
            "additional_stories_for_visible_text_review": other_stories,
            "limits": ["Inspect visible names, title page, other properties, modern comments/people parts, embedded files, layout and supplements separately."]}


def inspect_file(path, ranges=(), *, pandoc_body=False, exclude_ids=()):
    path = Path(path)
    data = path.read_bytes()
    suffix = path.suffix.casefold()
    if exclude_ids and not pandoc_body:
        raise ValueError("--exclude-section-id requires --pandoc-body")
    if pandoc_body and (ranges or suffix != ".md"):
        raise ValueError("--pandoc-body uses a complete Markdown input without --lines")
    if suffix == ".md":
        results = markdown_observations(data, ranges)
        if pandoc_body:
            results["pandoc_body_counts"] = pandoc_body_counts(data, exclude_ids)
            results["pandoc_excluded_section_ids"] = list(exclude_ids)
            results["pandoc_counting_method"] = (
                "Pandoc HTML body text with included headings, captions, table cells and rendered footnotes. "
                "Displayed Latin identifiers and numbers in formulas are counted separately. "
                "Metadata, image contents, generated note markers and explicitly excluded sections are omitted. "
                "Check separate materials, metadata-only abstracts, citation formatting and CSS-dependent visibility separately.")
    elif suffix == ".docx" and not ranges:
        results = word_observations(data)
    else:
        raise ValueError("Use Markdown with optional --lines, or a DOCX without line ranges")
    return {"input_sha256": digest(data), **results, "journal_compliance": "not_assessed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--lines", action="append", help="Inclusive physical Markdown line range, repeatable")
    parser.add_argument("--pandoc-body", action="store_true", help="Also count the locally rendered Markdown body")
    parser.add_argument("--exclude-section-id", action="append", default=[],
                        help="Exclude this Pandoc heading ID and its subsections from rendered counts only (repeatable)")
    parser.add_argument("--output", type=Path, help="New private JSON file; defaults to stdout")
    args = parser.parse_args()
    try:
        result = inspect_file(args.input, args.lines, pandoc_body=args.pandoc_body, exclude_ids=args.exclude_section_id)
        if args.output is None:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            write_json(args.output, result)
    except (OSError, ValueError, RuntimeError, BadZipFile, ET.ParseError) as error:
        parser.exit(1, f"submission_preflight: {error}\n")


if __name__ == "__main__":
    main()
