#!/usr/bin/env python3
"""Validate a local, explicitly classified journal corpus without changing sources."""

import argparse
from collections import Counter, defaultdict
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import unicodedata

from run_workspace import write_json


QUALITY = {"unreviewed", "reviewed", "needs_revision"}
BODY_ROLES = {"introduction", "methods", "results", "discussion", "results_and_discussion", "conclusion", "other"}
NON_BODY = {"abstract", "title", "references", "figure", "table", "caption", "note", "appendix", "metadata"}
TOKEN = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*", re.UNICODE)


def words(text):
    return TOKEN.findall(unicodedata.normalize("NFC", text))


def sample_tier(size):
    if size < 15:
        return "insufficient"
    if size < 30:
        return "exploratory"
    if size < 60:
        return "standard"
    return "extended"


def canonical_doi(value):
    value = re.sub(r"^https?://(?:dx\.)?doi\.org/|^doi:\s*", "", (value or "").strip(), flags=re.I)
    return value.casefold()


def local_path(root, value):
    if not isinstance(value, str) or not value:
        raise ValueError("A nonempty local path is required")
    path = (root / value).resolve(strict=True)
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError("Corpus paths must name files inside the manifest directory")
    return path


def validate_document(document):
    """Body sections are explicitly mapped; excluded material never enters the denominator."""
    coverage = document.get("page_coverage")
    if coverage is not None:
        count, pages = coverage.get("source_page_count"), coverage.get("extracted_pages")
        if type(count) is not int or count < 1 or not isinstance(pages, list) or any(type(p) is not int for p in pages):
            raise ValueError("Invalid source/extracted page coverage")
        if len(pages) != count or set(pages) != set(range(1, count + 1)):
            raise ValueError("Missing, duplicate, or out-of-range extracted pages")
    sections = document.get("sections")
    if not isinstance(sections, list) or not sections:
        raise ValueError("Document needs explicit sections")
    ids = set()
    for section in sections:
        if not isinstance(section, dict):
            raise ValueError("Each section must be an object")
        sid = section.get("id")
        if not isinstance(sid, str) or not sid or sid in ids:
            raise ValueError("Section IDs must be nonempty and unique")
        ids.add(sid)
        kind = section.get("kind")
        if kind not in {"body", *NON_BODY}:
            raise ValueError("Unknown section kind")
        if kind == "body" and section.get("role") not in BODY_ROLES:
            raise ValueError("Body sections require a recognized role")
        if not isinstance(section.get("text"), str) or not section.get("source_location"):
            raise ValueError("Each section needs text and a source location")
        text = section["text"]
        if "\ufffd" in text or any(ord(c) < 32 and c not in "\t\n\r" for c in text):
            raise ValueError("Corrupted or control characters require extraction repair")
        level = section.get("heading_level")
        if level is not None and (type(level) is not int or not 1 <= level <= 6):
            raise ValueError("heading_level must be 1..6 or null")
    if not any(words(s["text"]) for s in sections if s["kind"] == "body"):
        raise ValueError("No readable body text")
    return sections


def review_record(value):
    if not isinstance(value, dict) or value.get("status") != "reviewed":
        return False
    if not all(isinstance(value.get(key), str) and value[key].strip() for key in ["reviewer", "checked_at", "basis"]):
        return False
    try:
        date.fromisoformat(value["checked_at"][:10])
    except ValueError:
        return False
    return True


def work_versions(papers, as_of):
    """Group explicit DOI/canonical aliases and collect publisher status at the snapshot."""
    aliases = defaultdict(set)
    publications = defaultdict(list)
    for paper in papers:
        try:
            if date.fromisoformat(paper["published_at"]) > as_of:
                continue
            doi = canonical_doi(paper.get("doi"))
            canonical = canonical_doi(paper.get("canonical_id")) or doi
        except (KeyError, AttributeError, TypeError, ValueError):
            continue  # The per-record audit reports malformed dates and identities.
        if not canonical or (doi and not re.fullmatch(r"10\.\d{4,9}/\S+", doi)):
            continue
        alias = doi or canonical
        aliases[canonical].add(alias)
        aliases[alias].add(canonical)
        if paper.get("version") == "published":
            publications[canonical].append(paper)

    groups = {}
    for identity in aliases:
        if identity in groups:
            continue
        pending = [identity]
        members = set()
        versions = []
        while pending:
            current = pending.pop()
            if current not in members:
                members.add(current)
                versions.extend(publications[current])
                pending.extend(aliases[current] - members)
        if any(p.get("retraction_status") == "retracted" for p in versions):
            restriction = "published_work_retracted"
        elif versions and not any(p.get("retraction_status") == "not_retracted" for p in versions):
            restriction = "published_retraction_status_unverified"
        elif any(p.get("correction_status") in ("unresolved", "applied") for p in versions):
            restriction = "current_corrected_publication_required"
        elif versions and not any(p.get("correction_status") == "none_identified" for p in versions):
            restriction = "published_correction_status_unverified"
        else:
            restriction = None
        for member in members:
            groups[member] = (identity, restriction)
    return groups


def validate_corpus(manifest_path):
    manifest_path = Path(manifest_path).resolve(strict=True)
    root = manifest_path.parent
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("scope"), dict):
        raise ValueError("Manifest and scope must be objects")
    if not isinstance(manifest.get("journal_id"), str) or not manifest["journal_id"].strip():
        raise ValueError("A journal_id is required")
    scope = manifest["scope"]
    as_of = date.fromisoformat(manifest["as_of"])
    try:
        cutoff = as_of.replace(year=as_of.year - 5)
    except ValueError:
        cutoff = as_of.replace(year=as_of.year - 5, day=28)
    if manifest.get("quality_status", "unreviewed") not in QUALITY:
        raise ValueError("Unknown corpus quality_status")
    if not isinstance(manifest.get("example_only"), bool):
        raise ValueError("Manifest must explicitly declare example_only")
    if not isinstance(manifest.get("papers"), list):
        raise ValueError("papers must be a list")
    if not all(isinstance(paper, dict) for paper in manifest["papers"]):
        raise ValueError("Every paper record must be an object")
    if not all(field in scope for field in ["article_type", "orientation", "designs", "study_tags", "stage"]):
        raise ValueError("Scope must separate article type, orientation, designs, tags, and stage")
    if not isinstance(scope["designs"], list) or not isinstance(scope["study_tags"], list):
        raise ValueError("Scope designs and study_tags must be lists")
    if not all(isinstance(x, str) for x in scope["designs"] + scope["study_tags"]):
        raise ValueError("Scope designs and study_tags must contain strings")
    if not isinstance(manifest.get("spot_checks", []), list):
        raise ValueError("spot_checks must be a list")
    taxonomy = json.loads((Path(__file__).resolve().parents[1] / "taxonomy.yaml").read_bytes())
    designs, tags = scope["designs"], scope["study_tags"]
    registered = "registered-report" in tags
    orientation = scope["orientation"]
    # Null can mean inapplicable in a purely theoretical pool, never an unknown empirical orientation.
    language = scope.get("language")
    scope_complete = (language in (None, "en", "zh")
                      and (language != "zh" or (isinstance(scope.get("tokenization_id"), str) and bool(scope["tokenization_id"].strip())))
                      and scope["article_type"] in taxonomy["article_types"]
                      and (orientation in [v for v in taxonomy["orientations"] if v is not None]
                           or (orientation is None and designs == ["theoretical"]))
                      and bool(designs) and len(set(designs)) == len(designs)
                      and set(designs) <= set(taxonomy["designs"])
                      and len(set(tags)) == len(tags) and set(tags) <= set(taxonomy["study_tags"])
                      and (scope["stage"] in taxonomy["registered_report_stages"] if registered
                           else scope["stage"] is None))
    eligible, excluded = [], []
    groups = work_versions(manifest["papers"], as_of)
    seen_identity, seen_content, seen_ids = set(), set(), set()
    version_rank = {"published": 0, "accepted": 1, "preprint": 2}
    candidates = sorted(enumerate(manifest["papers"]), key=lambda item: (version_rank.get(item[1].get("version"), 3), item[0]))
    for _, paper in candidates:
        pid = paper.get("paper_id")
        reasons = []
        try:
            if not scope_complete:
                reasons.append("unsupported_or_incomplete_pool_scope")
            if not isinstance(pid, str) or not pid or pid in seen_ids:
                raise ValueError("Missing or duplicate paper_id")
            seen_ids.add(pid)
            if paper.get("journal_id") != manifest["journal_id"]:
                reasons.append("journal_mismatch")
            if language and paper.get("language") != language:
                reasons.append("language_mismatch")
            for field in ["article_type", "orientation", "stage"]:
                if paper.get(field) != scope[field]:
                    reasons.append(field + "_mismatch")
            for field in ["designs", "study_tags"]:
                if not isinstance(paper.get(field), list) or set(paper[field]) != set(scope[field]):
                    reasons.append(field + "_mismatch")
            authors = paper.get("authors")
            if (not isinstance(paper.get("title"), str) or not paper["title"].strip()
                    or not isinstance(authors, list) or not authors
                    or not all(isinstance(author, str) and author.strip() for author in authors)
                    or paper.get("first_author") not in authors):
                reasons.append("missing_bibliographic_metadata")
            elif paper["first_author"] != authors[0]:
                reasons.append("first_author_order_conflict")
            corresponding = paper.get("corresponding_authors")
            if corresponding is not None and (not isinstance(corresponding, list)
                                              or not all(author in (authors or []) for author in corresponding)):
                reasons.append("invalid_corresponding_authors")
            if not paper.get("source_url"):
                reasons.append("missing_fulltext_provenance")
            if paper.get("version") not in version_rank:
                reasons.append("unknown_source_version")
            if paper.get("retraction_status") != "not_retracted":
                reasons.append("retracted_or_status_unverified")
            if paper.get("correction_status") not in {"none_identified", "applied"}:
                reasons.append("correction_status_unresolved")
            if not review_record(paper.get("classification_review")):
                reasons.append("classification_not_reviewed")
            published = date.fromisoformat(paper["published_at"])
            if published > as_of:
                reasons.append("published_after_snapshot")
            doi = canonical_doi(paper.get("doi"))
            if doi and not re.fullmatch(r"10\.\d{4,9}/\S+", doi):
                reasons.append("invalid_doi")
            canonical = canonical_doi(paper.get("canonical_id")) or doi
            if not canonical:
                raise ValueError("DOI or canonical stable identifier is required")
            work, restriction = groups.get(canonical, (canonical, None))
            if restriction and not (restriction == "current_corrected_publication_required"
                                    and paper.get("version") == "published" and paper.get("correction_status") == "applied"):
                reasons.append(restriction)
            source = local_path(root, paper["source_path"])
            if hashlib.sha256(source.read_bytes()).hexdigest() != paper.get("source_sha256"):
                reasons.append("source_checksum_mismatch")
            document_path = local_path(root, paper["document_path"])
            document_bytes = document_path.read_bytes()
            document = json.loads(document_bytes)
            if source.suffix.casefold() == ".pdf" and document.get("page_coverage") is None:
                reasons.append("pdf_page_coverage_unverified")
            sections = validate_document(document)
            if language == "zh" and document.get("tokenization_id") != scope.get("tokenization_id"):
                reasons.append("tokenization_mismatch")
            if not review_record(document.get("extraction_review")):
                reasons.append("extraction_not_reviewed")
            body = "\n".join(s["text"] for s in sections if s["kind"] == "body")
            fingerprint = hashlib.sha256(" ".join(unicodedata.normalize("NFKC", body).split()).encode()).hexdigest()
            if work in seen_identity or fingerprint in seen_content:
                reasons.append("duplicate_work_or_body")
            if reasons:
                excluded.append({"paper_id": pid, "reasons": reasons})
                continue
            seen_identity.add(work)
            seen_content.add(fingerprint)
            eligible.append({"paper_id": pid, "canonical_id": canonical, "document_path": paper["document_path"],
                             "document_sha256": hashlib.sha256(document_bytes).hexdigest(),
                             "source_sha256": paper["source_sha256"], "published_at": paper["published_at"],
                             "recent": published >= cutoff, "first_author": paper["first_author"],
                             "corresponding_authors": paper.get("corresponding_authors")})
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            excluded.append({"paper_id": pid, "reasons": reasons + [str(error)]})
    size = len(eligible)
    minimum_checks = min(size, max(5, math.ceil(size * .10)))
    by_id = {p["paper_id"]: p for p in eligible}
    checks = [x for x in manifest.get("spot_checks", [])
              if isinstance(x, dict) and isinstance(x.get("paper_id"), str) and x["paper_id"] in by_id
              and review_record(x) and x.get("source_location")]
    checked_ids = {x["paper_id"] for x in checks}
    human_ids = {x["paper_id"] for x in checks if x.get("reviewer_type") == "human"
                 and all(x.get(key) == by_id[x["paper_id"]][key]
                         for key in ("source_sha256", "document_sha256"))}
    warnings = []
    recent = sum(p["recent"] for p in eligible)
    if size and recent / size < .80:
        warnings.append("Recent-five-year target below 80%; do not claim representative sampling")
    authors = Counter()
    for paper in eligible:
        authors.update({str(x).strip().casefold() for x in [paper["first_author"], *(paper["corresponding_authors"] or [])]})
    author_limit = 2 if size < 30 else math.floor(size * .08)
    concentration = {name: n for name, n in authors.items() if n > author_limit}
    if concentration:
        warnings.append("First/corresponding-author concentration target exceeded; report the selection bias")
    corresponding_known = sum(p["corresponding_authors"] is not None for p in eligible)
    if corresponding_known < size:
        warnings.append("Corresponding-author coverage is incomplete; concentration check is partial")
    requested_quality = manifest.get("quality_status", "unreviewed")
    quality = requested_quality
    if not scope_complete:
        warnings.append("The implemented article-type/orientation/design scope is incomplete or unsupported")
        if quality == "reviewed":
            quality = "needs_revision"
    if requested_quality == "reviewed" and (not review_record(manifest.get("pool_review")) or len(checked_ids) < minimum_checks):
        quality = "needs_revision"
        warnings.append("Pool review or required source spot checks are incomplete")
    if size and not manifest["example_only"] and len(human_ids) < minimum_checks:
        if quality == "reviewed":
            quality = "unreviewed"
        warnings.append("Original-source human spot checks are pending or refer to earlier files")
    if size and not manifest["example_only"] and language is None:
        if quality == "reviewed":
            quality = "unreviewed"
        warnings.append("Declare and match paper languages before using a legacy pool for style comparison")
    if not size:
        quality = "unreviewed"
    return {"journal_id": manifest["journal_id"], "scope": scope, "as_of": as_of.isoformat(),
            "example_only": manifest["example_only"], "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
            "candidate_count": len(manifest["papers"]), "sample_size": size, "sample_tier": sample_tier(size),
            "quality_status": quality, "scope_complete": scope_complete, "eligible_papers": eligible, "excluded_papers": excluded,
            "spot_checks": {"required": minimum_checks, "completed": len(checked_ids), "human_completed": len(human_ids)},
            "recent_window": {"from": cutoff.isoformat(), "recent_n": recent, "share": recent / size if size else None},
            "author_distribution": {"target_max_count": author_limit, "exceedances": concentration,
                                    "corresponding_author_coverage": corresponding_known / size if size else None},
            "warnings": warnings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = validate_corpus(args.manifest)
        if args.output:
            write_json(args.output, result)
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"validate_corpus: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
