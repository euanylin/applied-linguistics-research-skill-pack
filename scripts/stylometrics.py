#!/usr/bin/env python3
"""Build descriptive, quality-gated journal profiles from normalized local full texts."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys
import tempfile

from run_workspace import write_json
from validate_corpus import BODY_ROLES, TOKEN, local_path, review_record, validate_corpus, validate_document, words


METRICS = [*(role + "_word_share" for role in sorted(BODY_ROLES - {"other"})),
           "max_heading_depth", "first_person_per_1000_words", "parenthetical_citation_share", "hedges_per_1000_words"]
HEDGE_CANDIDATES = re.compile(r"\b(?:may|might|could|perhaps|possibly|probably|likely|suggests?|appears?|seems?)\b", re.I)


def distribution(values):
    values = [x for x in values if x is not None]
    if not values:
        return {"n_eligible": 0, "median": None, "q1": None, "q3": None}
    q1, _, q3 = statistics.quantiles(values, n=4, method="inclusive") if len(values) > 1 else [values[0]] * 3
    return {"n_eligible": len(values), "median": statistics.median(values), "q1": q1, "q3": q3}


def reviewed_spans(document, name, sections):
    """An empty reviewed list is zero occurrences; missing coverage is unknown."""
    if not review_record(document.get(name + "_review")):
        return None
    spans = document.get(name)
    if not isinstance(spans, list):
        raise ValueError(name + " must be a list when its coverage is reviewed")
    seen = defaultdict(list)
    for span in spans:
        sid = span["section_id"]
        if sid not in sections:
            raise ValueError(name + " points outside body sections")
        start, end = span["start"], span["end"]
        if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(sections[sid]["text"]):
            raise ValueError("Invalid " + name + " span")
        if sections[sid]["text"][start:end] != span.get("text") or not span.get("source_location"):
            raise ValueError(name + " quote/location does not match its section")
        if any(start < b and end > a for a, b in seen[sid]):
            raise ValueError("Duplicate or overlapping " + name + " locations")
        seen[sid].append((start, end))
    return spans


def chinese_tokens(section):
    """Require supplied segmentation to tile each lexical span of the source exactly."""
    tokens = section.get("word_tokens")
    if not isinstance(tokens, list) or any(not isinstance(t, str) or not TOKEN.fullmatch(t) for t in tokens):
        return None
    index = 0
    for span in TOKEN.finditer(section["text"]):
        offset = span.start()
        while offset < span.end():
            if index == len(tokens) or not section["text"].startswith(tokens[index], offset, span.end()):
                return None
            offset += len(tokens[index])
            index += 1
    return tokens if index == len(tokens) else None


def article_metrics(document, language="en"):
    sections = {s["id"]: s for s in document["sections"] if s["kind"] == "body"}
    token_lists = {}
    for sid, section in sections.items():
        if language == "zh":
            token_lists[sid] = chinese_tokens(section) if review_record(document.get("tokenization_review")) else None
        else:
            token_lists[sid] = words(section["text"])
    complete = all(tokens is not None for tokens in token_lists.values())
    total = sum(map(len, token_lists.values())) if complete else None
    roles = defaultdict(int)
    if complete:
        for sid, section in sections.items():
            roles[section["role"]] += len(token_lists[sid])
    metrics = {name: None for name in METRICS}
    for role in BODY_ROLES - {"other"}:
        metrics[role + "_word_share"] = roles[role] / total if total and role in roles else None
    levels = [s.get("heading_level") for s in sections.values()]
    if levels and all(level is not None for level in levels):
        metrics["max_heading_depth"] = max(levels)
    if total:
        forms = {"我", "我们", "我們"} if language == "zh" else {"i", "we"}
        count = sum(word.casefold() in forms for tokens in token_lists.values() for word in tokens)
        metrics["first_person_per_1000_words"] = count * 1000 / total
    warnings = []
    for name, metric in [("citations", "parenthetical_citation_share"), ("hedges", "hedges_per_1000_words")]:
        try:
            spans = reviewed_spans(document, name, sections)
            if spans is None:
                continue
            if name == "citations":
                if any(x.get("kind") not in {"parenthetical", "narrative"} for x in spans):
                    raise ValueError("Citation kind must be parenthetical or narrative")
                metrics[metric] = sum(x["kind"] == "parenthetical" for x in spans) / len(spans) if spans else None
            else:
                metrics[metric] = len(spans) * 1000 / total if total else None
        except (ValueError, TypeError, KeyError) as error:
            warnings.append({"metric": metric, "reason": str(error)})
    candidates = [{"section_id": s["id"], "start": match.start(), "end": match.end(), "text": match.group(), "status": "candidate_only"}
                  for s in sections.values() if language != "zh" for match in HEDGE_CANDIDATES.finditer(s["text"])]
    return {"body_words": total, "metrics": metrics, "warnings": warnings, "hedge_candidates": candidates}


def build_profile(manifest_path, normative_path=None):
    path = Path(manifest_path).resolve(strict=True)
    manifest_bytes = path.read_bytes()
    corpus = validate_corpus(path)
    if hashlib.sha256(manifest_bytes).hexdigest() != corpus["manifest_sha256"]:
        raise ValueError("Manifest changed during BUILD")
    manifest = json.loads(manifest_bytes)
    records = []
    documents = {}
    for paper in corpus["eligible_papers"]:
        data = local_path(path.parent, paper["document_path"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != paper["document_sha256"]:
            raise ValueError(f"Normalized document changed during BUILD: {paper['paper_id']}")
        document = json.loads(data)
        documents[paper["paper_id"]] = document
        records.append({"paper_id": paper["paper_id"], **article_metrics(document, corpus["scope"].get("language") or "en")})
    quant = {}
    reviews = manifest.get("metric_reviews", {})
    definitions = manifest.get("move_definitions", {})
    if not isinstance(reviews, dict) or not isinstance(definitions, dict):
        raise ValueError("metric_reviews and move_definitions must be objects")
    for metric in METRICS:
        stats = distribution([r["metrics"][metric] for r in records])
        reviewed = review_record(reviews.get(metric))
        invalid = any(w["metric"] == metric for r in records for w in r["warnings"])
        quality = "needs_revision" if invalid else "reviewed" if reviewed else "unreviewed"
        enabled = (not corpus["example_only"] and corpus["quality_status"] == "reviewed"
                   and quality == "reviewed" and stats["n_eligible"] >= 15)
        exclusions = []
        for record in records:
            if record["metrics"][metric] is None:
                reasons = [w["reason"] for w in record["warnings"] if w["metric"] == metric]
                exclusions.append({"paper_id": record["paper_id"],
                                   "reason": "; ".join(reasons) or "Section absent/not separable, incomplete coverage, or zero denominator"})
        quant[metric] = {**stats, "quality_status": quality, "enabled": enabled, "exclusions": exclusions}
    rhetoric = {}
    for move_id, definition in definitions.items():
        if (not isinstance(definition, dict) or not isinstance(definition.get("definition"), str)
                or not definition["definition"].strip() or definition.get("section_role") not in BODY_ROLES):
            raise ValueError("Moves require a definition and recognized section_role")
        anchors, exclusions = [], []
        invalid = False
        for pid, document in documents.items():
            sections = {s["id"]: s for s in document["sections"] if s["kind"] == "body"}
            moves = document.get("moves", [])
            if not isinstance(moves, list) or any(not isinstance(item, dict) for item in moves):
                invalid = True
                exclusions.append({"paper_id": pid, "reason": "Move annotations must be a list of records"})
                continue
            annotations = [x for x in moves if x.get("move_id") == move_id]
            if not annotations:
                exclusions.append({"paper_id": pid, "reason": "No reviewed annotation for this move"})
                continue
            try:
                if len(annotations) != 1:
                    raise ValueError("Duplicate move annotations")
                item = annotations[0]
                if "paper_id" in item and item["paper_id"] != pid:
                    raise ValueError("Move annotation belongs to a different paper")
                if not review_record(item) or type(item.get("present")) is not bool:
                    raise ValueError("Move occurrence has not been reviewed")
                section = sections[item["section_id"]]
                if section["role"] != definition["section_role"]:
                    raise ValueError("Move anchor does not match its defined section role")
                if item["present"]:
                    start, end = item.get("start"), item.get("end")
                    if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(section["text"]):
                        raise ValueError("Invalid move span")
                    if section["text"][start:end] != item.get("text"):
                        raise ValueError("Move quote does not match its section")
                elif item.get("read_scope") != "full_section":
                    raise ValueError("Absence requires reading the full target section")
                elif ({sid for sid, s in sections.items() if s["role"] == definition["section_role"]} != {item["section_id"]}
                      and set(item.get("reviewed_section_ids", [])) != {sid for sid, s in sections.items() if s["role"] == definition["section_role"]}):
                    raise ValueError("Absence requires reviewed coverage of every subsection with the target role")
                if not item.get("source_location"):
                    raise ValueError("Move needs an original source location")
                anchors.append({"paper_id": pid, **item})
            except (ValueError, KeyError, TypeError) as error:
                invalid = True
                exclusions.append({"paper_id": pid, "reason": str(error)})
        count = sum(x["present"] for x in anchors)
        n = len(anchors)
        reviewed = review_record(reviews.get(move_id))
        quality = "needs_revision" if invalid else "reviewed" if reviewed else "unreviewed"
        rhetoric[move_id] = {"definition": definition, "present": count, "eligible": n,
                             "proportion": count / n if n else None, "quality_status": quality,
                             "enabled": not corpus["example_only"] and corpus["quality_status"] == "reviewed" and quality == "reviewed" and n >= 15,
                             "anchors": anchors, "exclusions": exclusions}
    normative = {"rules": []}
    if normative_path:
        source = json.loads(Path(normative_path).read_text(encoding="utf-8"))
        if source["journal_id"] != corpus["journal_id"]:
            raise ValueError("Normative and corpus journal IDs differ")
        normative = source.get("normative", normative)
    profile = {"profile_id": manifest["journal_id"] + "-" + corpus["as_of"] + "-" + corpus["manifest_sha256"][:12],
               "journal_id": manifest["journal_id"], "example_only": corpus["example_only"], **corpus["scope"],
               "selection_criteria": manifest.get("selection_criteria"),
               "normative": normative, "corpus_info": corpus, "quantitative_profile": quant, "rhetorical_profile": rhetoric,
               "provenance": {"manifest_sha256": corpus["manifest_sha256"], "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                              "validator_sha256": hashlib.sha256(Path(__file__).with_name("validate_corpus.py").read_bytes()).hexdigest(),
                              "tokenization": "Reviewed Chinese word tokens" if corpus["scope"].get("language") == "zh" else "Unicode words; internal apostrophes/hyphens retained; headings and all non-body kinds excluded",
                              "quartiles": "statistics.quantiles(method='inclusive')", "model": manifest.get("model"),
                              "built_at": datetime.now(timezone.utc).isoformat()},
               "interpretation": "Enabled metrics are descriptive references, not compliance intervals. Q1–Q3 is not a pass range; frequent rhetorical moves are not mandatory."}
    return profile, records


def compare_target(profile, target):
    """Use the freshly built profile and the same measurement definitions as BUILD."""
    corpus = profile["corpus_info"]
    result = {"profile_id": profile["profile_id"], "manifest_sha256": corpus["manifest_sha256"],
              "sample_tier": corpus["sample_tier"], "quantitative": {}, "rhetorical_references": {},
              "limitations": []}
    scope = target.get("scope", {})
    for name, expected in corpus["scope"].items():
        actual = scope.get(name)
        if isinstance(expected, list) and isinstance(actual, list):
            actual, expected = sorted(actual), sorted(expected)
        if name not in scope or actual != expected:
            result["limitations"].append("Scope mismatch: " + name)
    if target.get("journal_id") != profile["journal_id"]:
        result["limitations"].append("Journal mismatch")
    criteria = profile.get("selection_criteria")
    if (not criteria or target.get("selection_criteria") != criteria
            or not review_record(target.get("selection_review"))):
        result["limitations"].append("Manuscript fit to the operational selection criteria needs review")
    if corpus["quality_status"] != "reviewed" or corpus["example_only"]:
        result["limitations"].append("Pool quality or real-source gate is closed")
    if result["limitations"]:
        return result
    document = target["document"]
    validate_document(document)
    if not review_record(document.get("extraction_review")):
        result["limitations"].append("Target extraction needs review")
        return result
    if scope.get("language") == "zh" and document.get("tokenization_id") != scope.get("tokenization_id"):
        result["limitations"].append("Target segmentation differs from the reviewed corpus convention")
        return result
    roles = {s.get("role") for s in document["sections"] if s["kind"] == "body"}
    for name, move in profile["rhetorical_profile"].items():
        if move["enabled"] and move["definition"]["section_role"] in roles:
            result["rhetorical_references"][name] = {
                key: move[key] for key in ("definition", "present", "eligible", "proportion", "anchors")}
    if target.get("body_coverage") != "complete":
        result["limitations"].append("Whole-body quantitative comparisons require complete body coverage")
    else:
        measured = article_metrics(document, corpus["scope"].get("language") or "en")
        result["measurement_warnings"] = measured["warnings"]
        for name, metric in profile["quantitative_profile"].items():
            value = measured["metrics"][name]
            if metric["enabled"] and value is not None:
                result["quantitative"][name] = {"manuscript": value, **{
                    key: metric[key] for key in ("n_eligible", "q1", "median", "q3")}}
    if not result["quantitative"] and not result["rhetorical_references"]:
        result["limitations"].append("No comparable approved indicator for this material")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--normative", type=Path)
    parser.add_argument("--compare-target", type=Path, help="Locally classified normalized manuscript JSON")
    parser.add_argument("--output-root", required=True, type=Path)
    args = parser.parse_args()
    try:
        profile, records = build_profile(args.manifest, args.normative)
        comparison = None
        if args.compare_target:
            data = args.compare_target.read_bytes()
            comparison = compare_target(profile, json.loads(data))
            comparison["target_sha256"] = hashlib.sha256(data).hexdigest()
        args.output_root.mkdir(parents=True, exist_ok=True)
        run = Path(tempfile.mkdtemp(prefix="journal-profile-", dir=args.output_root))
        write_json(run / "profile.json", profile)
        write_json(run / "article-metrics.json", records)
        write_json(run / "corpus-audit.json", profile["corpus_info"])
        if comparison is not None:
            write_json(run / "comparison.json", comparison)
        print(run)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"stylometrics: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
