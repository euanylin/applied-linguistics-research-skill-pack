#!/usr/bin/env python3
"""Conservative Pandoc citekey/BibTeX matching; identity and support remain unverified."""

import argparse
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys

from run_workspace import ATTRIBUTES, HEADING_ATTRIBUTES, atx_heading, markdown_prose_lines, physical_lines

BIB_ENTRY = re.compile(r"@(\w+)\s*([{(])")
BIB_COMMENT = re.compile(r"%[^\r\n]*")
BIB_GAP = r"(?:\s|%[^\r\n]*(?:\r\n?|\n|\Z))*"
BIB_KEY = re.compile(BIB_GAP + r"([^\s,{}%]+)" + BIB_GAP + ",")
LINK_DELIMITER = re.compile(r"\\.|[()\n]")
EXAMPLE_MARKER = re.compile(r" {0,3}(?:\((@[\w-]+)\)|(@[\w-]+)[.)])(?:[ \t]+|$)")
INLINE_ATTRIBUTES = re.compile(ATTRIBUTES)
INLINE = re.compile(
    r"\\[^\w\s]"                                           # Escaped punctuation, including @ and backslash
    r"|<!--[\s\S]*?(?:-->|\Z)"
    r"|(?<!`)(?P<ticks>`+)(?!`)(?:(?!\n[ \t]*\n)[\s\S])*?(?<!`)(?P=ticks)(?!`)"
    r"|\$\$(?:\\[^\n]|(?!\n[ \t]*\n|\$\$)[^\\])*\$\$"
    r"|\$(?![\s$])(?:\\[^\n]|(?!\n[ \t]*\n)[^\\$])*(?<!\s)\$(?![0-9])"
    r"|<[^\s<>@]+@[^\s<>@]+>"                             # Angle-bracket email, including numeric local parts
    r"|</?[A-Za-z][^<>\n]*>"                              # HTML tags and angle-bracket autolinks
    r"|(?:https?://|mailto:)[^\s<>\[\]{}]+"
    r"|(?<!\^)\[\^[^\s\[\]]+\]"                            # Footnote identifiers are not citations
    r"|(?P<destination>\]\()"
    r"|(?P<bracket>[\[\]])|(?P<paragraph_break>\n[ \t]*\n)"
    r"|(?<![^\W_])@"                                      # Pandoc permits a key after _, but not after a letter or digit
    r"(?:\{(?P<braced>[^{}\s]+)\}|(?P<plain>\w+(?:[:.#$%&+?<>~/\-]\w+)*))"
)
LABEL_TOKEN = re.compile(INLINE.pattern + r"|;")


def reference_definition(line):
    label = re.match(r" {0,3}\[(?!\^)([^\]\n]+)\]:[ \t]*\S", line)
    if not label or "@" not in label[1]:
        return bool(label)
    # A citation group followed by a colon can introduce an annotated reference.
    cited = False
    for token in LABEL_TOKEN.finditer(label[1]):
        if token[0] == ";":
            if not cited:
                return True
            cited = False
        elif token["plain"] or token["braced"]:
            cited = True
    return not cited


def citation_mentions(manuscript):
    """Locate explicit keys in manuscript prose; positions refer to the original visible lines."""
    text = manuscript.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = physical_lines(text)
    prose = {n: line for n, _, line in markdown_prose_lines(text, skip_metadata=True, skip_html_literals=True)}

    visible, starts = [], []
    example_positions = set()
    offset = 0
    block_start = True
    in_examples = False
    for number, line in enumerate(lines, 1):
        starts.append(offset)
        offset += len(line)
        line = prose.get(number, line)
        indented_code = block_start and line.expandtabs(4).startswith("    ")
        if number not in prose or indented_code or reference_definition(line):
            visible.append(re.sub(r"[^\n]", " ", line))
            block_start = True
            in_examples = False
        else:
            if atx_heading(line):
                line = HEADING_ATTRIBUTES.sub(lambda m: " " * len(m[0]), line)
            visible.append(line)
            marker = EXAMPLE_MARKER.match(line.rstrip("\n")) if block_start or in_examples else None
            if marker:
                example_positions.add(starts[-1] + marker.start(marker.lastindex))
                in_examples = True
            if not line.strip():
                in_examples = False
            block_start = not line.strip()

    body = "".join(visible)
    mentions, example_labels = [], set()
    bracket_depth = 0
    pos = 0
    while match := INLINE.search(body, pos):
        pos = match.end()
        can_have_attributes = match["ticks"] or (match["bracket"] == "]" and bracket_depth)
        if match["paragraph_break"]:
            bracket_depth = 0
        elif match["bracket"] == "[":
            bracket_depth += 1
        elif match["bracket"] == "]" or match["destination"]:
            bracket_depth = max(0, bracket_depth - 1)
        if match["destination"]:
            # Balanced parentheses are legal inside a Markdown link destination.
            depth = 1
            for part in LINK_DELIMITER.finditer(body, pos):
                if part[0] == "\n":
                    break
                if part[0] == "(":
                    depth += 1
                elif part[0] == ")":
                    depth -= 1
                    if depth == 0:
                        pos = part.end()
                        can_have_attributes = True
                        break
        if can_have_attributes and (attrs := INLINE_ATTRIBUTES.match(body, pos)):
            pos = attrs.end()
        key = match["braced"] or match["plain"]
        if key:
            line = bisect_right(starts, match.start())
            if match.start() in example_positions:
                example_labels.add(key)
            mentions.append(({"key": key, "line": line, "column": match.start() - starts[line - 1] + 1},
                             bracket_depth > 0))
    # A numbered linguistic example may be referenced before its declaration.
    return [row for row, bracketed in mentions if bracketed or row["key"] not in example_labels]


def bibtex_entry_keys(text):
    """Separate citable entry keys from BibLaTeX shared-data keys."""
    keys, xdata = [], []
    saw_entry = False
    pos = 0
    while pos < len(text):
        if text[pos] == "%":
            pos = BIB_COMMENT.match(text, pos).end()
            continue
        match = BIB_ENTRY.match(text, pos)
        if not match:
            pos += 1
            continue
        kind, opening = match.groups()
        kind = kind.casefold()
        start = match.end()
        pos = start
        key = None
        if kind not in {"comment", "preamble", "string"}:
            match = BIB_KEY.match(text, start)
            if not match or (opening == "(" and re.search(r"[()]", match[1])):
                raise ValueError(f"Invalid BibTeX entry key near offset {start}")
            key = match[1]
            pos = match.end()
        depth = 1
        braces = 0
        quoted = False
        while pos < len(text) and depth:
            char = text[pos]
            if char == "\\":
                pos += 2
                continue
            if char == "%" and depth == 1 and not braces and not quoted and kind != "comment":
                pos = BIB_COMMENT.match(text, pos).end()
                continue
            if opening == "{":
                if char == '"' and depth == 1 and kind != "comment":
                    quoted = not quoted
                elif char == "{":
                    depth += 1
                elif char == "}":
                    depth -= 1
            else:
                if char == '"' and braces == 0 and kind != "comment":
                    quoted = not quoted
                elif char == "{" and not quoted:
                    braces += 1
                elif char == "}" and not quoted:
                    braces -= 1
                elif braces == 0 and not quoted:
                    if char == "(":
                        depth += 1
                    elif char == ")":
                        depth -= 1
            pos += 1
        if depth or quoted or braces:
            raise ValueError(f"Unbalanced BibTeX entry near offset {start}")
        saw_entry = True
        if key is not None:
            if kind == "xdata":
                xdata.append(key)
            else:
                keys.append(key)
    if not saw_entry and BIB_COMMENT.sub("", text).strip():
        raise ValueError("No recognizable BibTeX entries")
    return keys, xdata


def bibtex_keys(text):
    """Return citable keys in source order, preserving duplicate entries."""
    return bibtex_entry_keys(text)[0]


def pandoc_body_keys(manuscript, counts):
    """Inspect the local Markdown reader's body AST, before citation processing."""
    def keys_in(node):
        if isinstance(node, list):
            for child in node:
                yield from keys_in(child)
        elif isinstance(node, dict):
            if node.get("t") == "Cite":
                for citation in node["c"][0]:
                    yield from keys_in(citation["citationPrefix"])
                    yield citation["citationId"]
                    yield from keys_in(citation["citationSuffix"])
            else:
                for child in node.values():
                    yield from keys_in(child)

    try:
        parsed = subprocess.run(["pandoc", "--sandbox", "--from=markdown", "--to=json"],
                                input=manuscript.encode("utf-8"), capture_output=True, timeout=90, check=True)
        blocks = json.loads(parsed.stdout)["blocks"]
        if not isinstance(blocks, list):
            raise ValueError("Missing Pandoc body blocks")
        keys = list(keys_in(blocks))
        if not all(isinstance(key, str) and key for key in keys):
            raise ValueError("Invalid Pandoc citation identifiers")
    except (OSError, ValueError, TypeError, KeyError, IndexError, subprocess.SubprocessError) as error:
        return {"status": "unverified", "reason": str(error)}
    missing = sorted(set(keys) - counts.keys())
    ambiguous = sorted({key for key in keys if counts[key] > 1})
    return {"status": "fail" if missing or ambiguous else "pass" if keys else "no_citations",
            "keys_in_order": keys, "missing_keys": missing, "duplicate_cited_keys": ambiguous}


def citation_check(manuscript, bibliography, *, pandoc_body=False):
    keys, xdata = bibtex_entry_keys(bibliography)
    counts = Counter(keys)
    mentions = citation_mentions(manuscript)
    cited = sorted({m["key"] for m in mentions})
    result = {
        "check": "pandoc_citekey_matching",
        "status": "fail" if set(cited) - counts.keys() or any(n > 1 for n in counts.values()) else "pass" if cited else "not_run",
        "cited_keys": cited,
        "mentions": mentions,
        "bibtex_keys": sorted(counts),
        "missing_keys": sorted(set(cited) - counts.keys()),
        "duplicate_keys": sorted(key for key, n in counts.items() if n > 1),
        "uncited_keys": sorted(counts.keys() - set(cited)),
        "source_identity": "unverified",
        "claim_support": "unverified",
        "limitations": ["Screens explicit bracketed and narrative Pandoc keys in Markdown prose. Review rendered author-year citations, metadata, complex markup and ambiguous @ handles separately.",
                        "Footnote definitions are screened at their source locations, including notes omitted from the rendered document.",
                        "BibTeX fields, DOI metadata, publication status and claim support were not verified.",
                        "Uncited entries are candidates for review, not instructions to delete."],
    }
    if xdata:
        result["xdata_keys"] = sorted(set(xdata))
    if pandoc_body:
        result["pandoc_body"] = pandoc_body_keys(manuscript, counts)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--bib", required=True, type=Path)
    parser.add_argument("--pandoc-body", action="store_true",
                        help="Also check citations in the body parsed by the local Pandoc Markdown reader")
    args = parser.parse_args()
    try:
        result = citation_check(args.input.read_text(encoding="utf-8"), args.bib.read_text(encoding="utf-8"),
                                pandoc_body=args.pandoc_body)
    except (OSError, ValueError) as error:
        print(f"citation_check: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
