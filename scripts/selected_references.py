"""Read only the exemplar files selected for one manuscript run."""
import hashlib
import io
import json
import subprocess
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from run_workspace import physical_lines
from word_revisions import OFF, PENDING, RUN_SEPARATORS, read_style_visibility


PREFIX = "user-ref:"
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def located(location, text):
    return {"location": location, "text": text.strip()}


def located_fragments(location, parts):
    fragments = [part for part in parts if part.strip()]
    return [located(location if len(fragments) == 1 else f"{location} (fragment {n})", part)
            for n, part in enumerate(fragments, 1)]


def jats_passages(data):
    article = ET.fromstring(data)
    # Some publishers qualify the whole article with a default JATS namespace.
    namespace, _, name = article.tag.rpartition("}")
    if name == "article" and namespace:
        for node in article.iter():
            if node.tag.startswith(namespace + "}"):
                node.tag = node.tag[len(namespace) + 1:]
    body = article.find("body")
    if article.tag != "article" or body is None:
        raise ValueError("Expected JATS article with body")
    passages = []

    def inline(node, parts):
        parts[-1] += node.text or ""
        for child in node:
            note_call = child.tag == "xref" and (
                child.get("ref-type") in {"fn", "table-fn"} or child.find(".//sup") is not None)
            superscript_link = child.tag == "sup" and child.find(".//xref") is not None
            if (note_call or superscript_link or child.tag in
                    {"fig", "table-wrap", "fn", "disp-formula", "inline-formula", "supplementary-material"}):
                parts.append("")
            else:
                inline(child, parts)
            parts[-1] += child.tail or ""

    def walk(parent, path):
        counts = {}
        for child in parent:
            counts[child.tag] = counts.get(child.tag, 0) + 1
            anchor = f"{path}/{child.tag}[{counts[child.tag]}]"
            if child.tag == "sec":
                walk(child, anchor)
            elif child.tag == "p":
                parts = [""]
                inline(child, parts)
                passages.extend(located_fragments(anchor, parts))

    walk(body, "/article/body")
    doi = article.findtext("./front/article-meta/article-id[@pub-id-type='doi']")
    from validate_corpus import canonical_doi
    return passages, canonical_doi(doi), ("Narrative body paragraphs use local JATS paths. Omitted objects, "
                                          "note calls and superscript cross-references separate fragments.")


def pdf_pages(data):
    """Extract physical pages from the supplied bytes, keeping empty pages in place."""
    out = subprocess.run(["pdftotext", "-enc", "UTF-8", "-", "-"], input=data,
                         capture_output=True, timeout=90, check=True)
    pages = out.stdout.decode("utf-8").split("\f")
    if pages and not pages[-1].strip():
        pages.pop()
    return [page.strip() for page in pages]


def extract(path, data):
    ext = path.suffix.lower()
    if ext in (".md", ".txt"):
        lines = physical_lines(data.decode("utf-8-sig"))
        return [located(f"line {n}", line) for n, line in enumerate(lines, 1)], "", "UTF-8 physical lines."
    if ext == ".xml":
        return jats_passages(data)
    if ext == ".pdf":
        pages = pdf_pages(data)
        empty = [str(i) for i, p in enumerate(pages, 1) if not p.strip()]
        note = "Check reading order and quoted passage against the PDF."
        if empty:
            note += " No extracted text on pages " + ", ".join(empty) + "."
        return [located(f"PDF page {n}", p) for n, p in enumerate(pages, 1)], "", note
    if ext == ".docx":
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            doc = ET.fromstring(package.read("word/document.xml"))
            visibility = read_style_visibility(package)
        parts = []
        body = doc.find(WORD + "body")
        if body is None:
            raise ValueError("Word document is missing its body")
        depth = n = 0
        for p in body:
            in_field = depth > 0
            for marker in p.iter(WORD + "fldChar"):
                kind = marker.get(WORD + "fldCharType")
                depth += (kind == "begin") - (kind == "end")
                if depth < 0:
                    raise ValueError("Unbalanced Word field")
            if p.tag != WORD + "p":
                continue
            n += 1
            if in_field or any(x.tag.startswith(WORD) and (
                    x.tag in {WORD+"fldChar", WORD+"instrText", WORD+"fldSimple", WORD+"txbxContent"}
                    or PENDING.fullmatch(x.tag[len(WORD):])) for x in p.iter()):
                continue
            fragments = [""]
            para_style = p.find(WORD + "pPr/" + WORD + "pStyle")
            para_id = para_style.get(WORD + "val") if para_style is not None else None

            def read_node(node, in_run=False):
                if node.tag == WORD + "r":
                    direct = node.find(WORD + "rPr/" + WORD + "vanish")
                    hidden = False
                    if direct is not None:
                        hidden = direct.get(WORD + "val") not in OFF
                    elif visibility is not None:
                        style = node.find(WORD + "rPr/" + WORD + "rStyle")
                        hidden = visibility(para_id, style.get(WORD + "val") if style is not None else None)
                    if hidden is not False:
                        fragments.append("")
                        return
                name = node.tag.removeprefix(WORD)
                if name == "t":
                    fragments[-1] += node.text or ""
                elif name in RUN_SEPARATORS:
                    value = RUN_SEPARATORS[name]
                    fragments[-1] += " " if value.isspace() else value
                elif name in {"pPr", "rPr"}:
                    return
                elif in_run or not node.tag.startswith(WORD):
                    # Font symbols and other non-text run content interrupt a quotable passage.
                    fragments.append("")
                else:
                    for child in node:
                        read_node(child, in_run=name == "r")

            read_node(p)
            parts.extend(located_fragments(f"Word body paragraph {n}", fragments))
        if depth:
            raise ValueError("Unclosed Word field")
        return parts, "", "Main body paragraphs only; tables, notes, fields and revised paragraphs omitted."
    raise ValueError("Unsupported exemplar format; provide located UTF-8 text or a supported local document")


def read_selection(path):
    path = Path(path).expanduser().resolve(strict=True)
    data = path.read_bytes()
    selected = json.loads(data)
    if not isinstance(selected, dict) or not isinstance(selected.get("name"), str) or not selected["name"].strip():
        raise ValueError("A reference list needs a nonempty name")
    paths = selected.get("references")
    if not isinstance(paths, list) or not paths or not all(isinstance(p, str) and p.strip() for p in paths):
        raise ValueError("references must be a nonempty list of explicit file paths")
    metadata = {"name": selected["name"], "path": str(path), "sha256": hashlib.sha256(data).hexdigest()}
    return metadata, [path.parent / Path(p).expanduser() for p in paths]


def collect(paths, manuscript_bytes):
    manuscript_text = " ".join(manuscript_bytes.decode("utf-8-sig").split())
    identities = []
    records = []
    for n, value in enumerate(paths, 1):
        path = Path(value).expanduser()
        row = {"id": PREFIX + str(n), "path": str(path), "purpose": "exemplar"}
        records.append(row)
        try:
            path = path.resolve()
            row["path"] = str(path)
            if not path.is_file():
                raise ValueError("Selected file is missing or is not a regular file")
            data = path.read_bytes()
            row["sha256"] = hashlib.sha256(data).hexdigest()
            if data == manuscript_bytes:
                raise ValueError("Selected file is the manuscript or an identical copy")
            passages, doi, note = extract(path, data)
            passages = [p for p in passages if p["text"]]
            if not passages or any("\ufffd" in p["text"] or "\x00" in p["text"] for p in passages):
                raise ValueError("No reliable readable text; supply a located transcription")
            content = " ".join(" ".join(p["text"] for p in passages).split())
            if content == manuscript_text:
                raise ValueError("Selected text duplicates the manuscript")
            keys = [("bytes", row["sha256"]), ("text", hashlib.sha256(content.encode()).hexdigest())]
            if doi:
                keys.append(("doi", doi))
            identities.append((n - 1, keys))
            row.update(status="available", doi=doi or None, extraction=note, passages=passages)
        except (OSError, RuntimeError, ValueError, ET.ParseError, zipfile.BadZipFile, KeyError, subprocess.SubprocessError) as error:
            row.update(status="unavailable", reason=str(error))
    # Editions can share a DOI with one file and identical text with another.
    # Resolve the whole selection before designating the earliest copy.
    owners = {}
    parents = list(range(len(records)))

    def first(i):
        while i != parents[i]:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    for i, keys in identities:
        group = {first(owners.setdefault(key, i)) for key in keys}
        group.add(i)
        primary = min(group)
        for member in group:
            parents[member] = primary
    for i, _ in identities:
        if first(i) != i:
            row = records[i]
            row.pop("passages")
            row.update(status="duplicate", duplicate_of=records[first(i)]["id"])
    return {"kind": "user_selected_exemplars", "trace_version": 2,
            "journal_sample_contribution": 0, "references": records}


def verify_usage(bundle, evidence):
    from local_evidence import contains_quote

    sources = {r["id"]: r for r in bundle["references"] if r["status"] == "available"}
    for item in evidence:
        if not str(item.get("source_id", "")).startswith(PREFIX):
            continue
        source = sources.get(item["source_id"])
        if not source or item.get("purpose") != "exemplar":
            raise ValueError("Selected source must be available and used as an exemplar")
        if item.get("read_scope") not in {"excerpt", "full_text"} or item.get("support_level") != "unverified":
            raise ValueError("A writing exemplar needs a read passage and cannot verify a research claim")
        passage = next((p for p in source["passages"] if p["location"] == item.get("source_location")), None)
        quote = item.get("source_quote")
        if not passage or not isinstance(quote, str) or not contains_quote(passage["text"], quote):
            raise ValueError("Selected exemplar needs an exact quote at its recorded location")
