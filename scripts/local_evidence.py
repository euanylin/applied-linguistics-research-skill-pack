"""Bind supplied research texts and PDF pages to quotations in one manuscript run."""
import csv
import hashlib
import io
from pathlib import Path
import re
import subprocess
import unicodedata

from selected_references import pdf_pages
from run_workspace import physical_lines

PREFIX = "local-source:"
NUMBER = re.compile(
    # A space after a label such as L2 can introduce a separate three-digit count.
    r"[+＋−－-]?(?:(?:(?<![A-Za-z0-9_])\d{1,3}(?:[., '’\u00a0\u2009\u202f]\d{3})+(?!\d)"
    r"|\d{1,3}(?:[.,]\d{3})+(?!\d)|\d+)(?:[.,．]\d+)?|[.,．]\d+)"
    r"(?:[eE][+＋−－-]?\d+|[^\S\r\n]*(?:[×·x]|\\times|\\cdot)[^\S\r\n]*10"
    r"(?:\s*\^\s*(?:[+＋−－-]?\d+|\{[+＋−－-]?\d+\})|[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))?"
    r"(?:[^\S\r\n]*[%％‰‱])?"
)
WORD_JOINER = re.compile(r"[-‐‑–\u00ad](?:[ \t]*\r?\n[ \t]*)?|['’]")


def term_character(char):
    return (char.isdecimal() or unicodedata.name(char, "").startswith("LATIN ")
            or unicodedata.category(char).startswith("M"))


def contains_quote(passage, quote, *, start=0, end=None, fold_whitespace=False):
    """Match inside the cited span, checking both edges against the original typography."""
    if not quote.strip():
        return False
    pattern = r"\s+".join(map(re.escape, quote.split())) if fold_whitespace else re.escape(quote)
    search = re.compile(pattern).search
    end = len(passage) if end is None else end
    match = search(passage, start, end)
    if match is None:
        return False
    blocked = {i for number in NUMBER.finditer(passage) for i in range(number.start() + 1, number.end())}
    for joiner in WORD_JOINER.finditer(passage):
        left, right = joiner.span()
        if left and right < len(passage):
            a, b = passage[left - 1], passage[right]
            if term_character(a) and term_character(b) and not (a.isdecimal() and b.isdecimal()):
                blocked.update(range(left, right + 1))

    def intact(edge):
        return edge not in blocked and (edge == 0 or edge == len(passage)
                                        or not (term_character(passage[edge - 1]) and term_character(passage[edge])))

    while match is not None:
        if all(intact(edge) for edge in match.span()):
            return True
        match = search(passage, match.start() + 1, end)
    return False


def read_table(text, suffix):
    """Number nonblank logical data records from one, after the named header."""
    reader = csv.reader(io.StringIO(text, newline=""), delimiter="," if suffix == ".csv" else "\t", strict=True)
    rows = (row for row in reader if row)
    headers = next(rows, [])
    if not headers or any(not h.strip() for h in headers) or len(headers) != len(set(headers)):
        raise ValueError("Table requires a nonempty, uniquely named header for every column")
    records = []
    for index, row in enumerate(rows, 1):
        if len(row) != len(headers):
            raise ValueError(f"Table record {index} has a different number of fields than the header")
        records.append(row)
    return {"headers": headers, "records": records}


def snapshot(paths):
    sources = []
    for n, selected in enumerate(paths, 1):
        path = Path(selected).expanduser()
        source = {"id": PREFIX + str(n), "path": str(path)}
        try:
            path = path.resolve()
            source["path"] = str(path)
            suffix = path.suffix.casefold()
            if suffix in {".csv", ".tsv"}:
                source["format"] = "table"
            if suffix not in {".md", ".txt", ".pdf", ".csv", ".tsv"} or not path.is_file():
                raise ValueError("Expected a readable Markdown, TXT, PDF, CSV or TSV source")
            data = path.read_bytes()
            source["sha256"] = hashlib.sha256(data).hexdigest()
            if suffix == ".pdf":
                source["pages"] = []
                pages = pdf_pages(data)
                source["pages"] = [p if p and "\0" not in p and "\ufffd" not in p else None for p in pages]
                if not any(source["pages"]):
                    raise ValueError("No readable PDF text; supply a page-located transcription")
            else:
                text = data.decode("utf-8-sig")
                if not text.strip() or "\0" in text or "\ufffd" in text:
                    raise ValueError("Empty or unreadable source text")
                if source.get("format") == "table":
                    source.update(read_table(text, suffix))
                else:
                    source["lines"] = [line.rstrip("\r\n") for line in physical_lines(text)]
            source["status"] = "available"
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError, csv.Error) as error:
            source.update(status="unavailable", reason=str(error))
        sources.append(source)
    return {"sources": sources}


def verify_pdf_quote(pages, row):
    location = row["source_location"]
    quote = row.get("source_quote")
    unquoted_gap = row["support_level"] == "unverified" and quote is None
    if row["read_scope"] == "full_text" and None in pages:
        raise ValueError("Incomplete PDF extraction cannot establish full-text reading")
    if location is None and unquoted_gap and (row["read_scope"] != "metadata" or not any(pages)):
        return
    match = re.fullmatch(r"PDF page ([1-9]\d*)", location or "")
    if not match or int(match[1]) > len(pages):
        raise ValueError("Use an existing physical PDF page N in the source snapshot")
    page = pages[int(match[1]) - 1]
    if not page and row["read_scope"] != "metadata":
        raise ValueError("An unreadable PDF page must remain an unverified metadata-only gap")
    if unquoted_gap:
        return
    if row["read_scope"] == "metadata" or not page or not isinstance(quote, str) or not quote.strip():
        raise ValueError("A PDF content quote requires a readable page and content reading scope")
    if not contains_quote(page, quote, fold_whitespace=True):
        raise ValueError("Local evidence quote differs from the cited PDF page or cuts through a number or word")


def verify_table_quote(source, row):
    location, quote = row["source_location"], row.get("source_quote")
    gap = row["support_level"] == "unverified" and quote is None
    if location is None and gap:
        return
    match = re.fullmatch(r"record ([1-9]\d*), column (.+)", location or "", re.S)
    if not match or int(match[1]) > len(source["records"]) or match[2] not in source["headers"]:
        raise ValueError("Use an existing table data record and its exact column header")
    value = source["records"][int(match[1]) - 1][source["headers"].index(match[2])]
    if gap:
        return
    if row["read_scope"] == "metadata" or not value.strip() or quote != value:
        raise ValueError("Table evidence requires the complete nonempty cell from the cited record and column")


def verify_quotes(bundle, evidence):
    sources = {source["id"]: source for source in bundle.get("sources", [])}
    for row in evidence:
        if not row["source_id"].startswith(PREFIX):
            continue
        source = sources.get(row["source_id"])
        if source is None or row["purpose"] != "evidence":
            raise ValueError("Use a registered local research source with purpose evidence")
        quote = row.get("source_quote")
        if source["status"] != "available":
            if row["support_level"] != "unverified" or quote is not None or row["read_scope"] != "metadata":
                raise ValueError("Unavailable local source has no readable passage")
            if row["source_location"] is not None:
                if "pages" not in source:
                    raise ValueError("An unavailable source has no verified text or cell location")
                verify_pdf_quote(source["pages"], row)
            continue
        if source.get("format") == "table":
            verify_table_quote(source, row)
            continue
        if "pages" in source:
            verify_pdf_quote(source["pages"], row)
            continue
        metadata_only = row["read_scope"] == "metadata"
        unquoted_gap = not metadata_only and quote is None and row["support_level"] == "unverified"
        if unquoted_gap and row["source_location"] is None:
            continue
        location = re.fullmatch(r"(?:line ([1-9]\d*)|lines ([1-9]\d*)-([1-9]\d*))", row["source_location"] or "")
        if location is None:
            raise ValueError("Use line N or lines N-M for the local source location")
        first, last = int(location[1] or location[2]), int(location[1] or location[3])
        lines = source["lines"]
        if not 1 <= first <= last <= len(lines):
            raise ValueError("Local source location falls outside the snapshot or has reversed bounds")
        if unquoted_gap:
            continue
        passage = "\n".join(lines[first - 1:last])
        if metadata_only:
            if not passage.strip():
                raise ValueError("Local metadata must point to a nonblank source passage")
            if quote is not None or row["support_level"] != "unverified":
                raise ValueError("Local metadata requires unverified support and no content quote")
        else:
            # A cited line can begin or end midway through a hyphenated word.
            prefix = lines[first - 2] + "\n" if first > 1 else ""
            suffix = "\n" + lines[last] if last < len(lines) else ""
            if not isinstance(quote, str) or not contains_quote(prefix + passage + suffix, quote,
                    start=len(prefix), end=len(prefix) + len(passage)):
                raise ValueError("Local evidence quote differs from the cited lines or cuts through a number or word")
