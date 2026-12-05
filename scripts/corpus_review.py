#!/usr/bin/env python3
"""Prepare a private source-review packet for a local journal corpus edition."""

import argparse
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import quote

from run_workspace import digest, write_json, write_new
from stylometrics import build_profile
from validate_corpus import local_path, review_record


def compare_editions(previous, current):
    old, new = (p["corpus_info"] for p in (previous, current))
    differences = []
    for field in ("journal_id", "example_only"):
        if old[field] != new[field]:
            differences.append(field)
    for field in old["scope"].keys() | new["scope"].keys():
        left, right = old["scope"].get(field), new["scope"].get(field)
        if isinstance(left, list) and isinstance(right, list):
            left, right = sorted(left), sorted(right)
        if left != right:
            differences.append(field)
    if not current.get("selection_criteria") or previous.get("selection_criteria") != current.get("selection_criteria"):
        differences.append("selection_criteria")
    if old["as_of"] > new["as_of"]:
        differences.append("snapshot_order")
    result = {"previous_profile_id": previous["profile_id"], "previous_size": old["sample_size"],
              "current_size": new["sample_size"], "differences": sorted(differences)}
    if differences:
        return result

    before, after = ({p["canonical_id"]: p for p in edition["eligible_papers"]} for edition in (old, new))
    if len(before) != old["sample_size"] or len(after) != new["sample_size"]:
        raise ValueError("Edition has inconsistent work identities or sample size")
    changed, retained = {}, []
    for key in sorted(before.keys() & after.keys()):
        hashes = {field: {"previous": before[key][field], "current": after[key][field]}
                  for field in ("source_sha256", "document_sha256") if before[key][field] != after[key][field]}
        if hashes:
            changed[key] = hashes
        else:
            retained.append(key)
    result.update(added=sorted(after.keys() - before.keys()), removed=sorted(before.keys() - after.keys()),
                  changed=changed, retained=retained)
    return result


def review_queue(manifest, profile, articles, root):
    corpus = profile["corpus_info"]
    remaining = corpus["spot_checks"]["required"] - corpus["spot_checks"]["human_completed"]
    if remaining <= 0:
        return []
    by_id = {p["paper_id"]: p for p in corpus["eligible_papers"]}
    complete = set()
    for check in manifest.get("spot_checks", []):
        if not isinstance(check, dict):
            continue
        pid = check.get("paper_id")
        if (isinstance(pid, str) and pid in by_id and check.get("reviewer_type") == "human"
                and review_record(check) and check.get("source_location")
                and all(check.get(k) == by_id[pid][k] for k in ("source_sha256", "document_sha256"))):
            complete.add(pid)

    # Sample distinct layouts and positive, negative and undetermined observations.
    # Include coverage already supplied by current human checks.
    moves = {p: {} for p in by_id}
    for move, metric in profile["rhetorical_profile"].items():
        for anchor in metric["anchors"]:
            moves[anchor["paper_id"]][move] = {k: anchor[k] for k in
                                               ("present", "source_location", "text", "reviewed_section_ids") if k in anchor}
        for item in metric["exclusions"]:
            moves[item["paper_id"]][move] = {"present": None, "reason": item["reason"]}
    features = {}
    for row in articles:
        metrics = row["metrics"]
        pid = row["paper_id"]
        features[pid] = {("merged_results_discussion", metrics["results_and_discussion_word_share"] is not None),
                         ("heading_depth", metrics["max_heading_depth"])}
        features[pid].update((move, record["present"]) for move, record in moves[pid].items())
    # Read source paths from eligible records only. Duplicate paper_id rows may be excluded.
    papers = {}
    for p in manifest["papers"]:
        pid = p.get("paper_id")
        if (isinstance(pid, str) and pid in by_id and p.get("source_sha256") == by_id[pid]["source_sha256"]
                and p.get("document_path") == by_id[pid]["document_path"] and pid not in papers):
            papers[pid] = p
            features[pid].add(("original_format", Path(p["source_path"]).suffix.casefold()))
    covered = {feature for pid in complete for feature in features[pid]}
    pending = set(by_id) - complete
    queue = []
    while pending and len(queue) < remaining:
        pid = min(pending, key=lambda p: (-len(features[p] - covered), p))
        pending.remove(pid)
        covered.update(features[pid])
        paper, audited = papers[pid], by_id[pid]
        queue.append({"paper_id": pid, "title": paper["title"], "canonical_id": audited["canonical_id"],
                      "source": str(local_path(root, paper["source_path"])),
                      "normalized": str(local_path(root, audited["document_path"])),
                      "source_sha256": audited["source_sha256"], "document_sha256": audited["document_sha256"],
                      "classification_basis": paper["classification_review"]["basis"],
                      "moves_to_check": moves[pid]})
    return queue


def make_packet(manifest_path, previous_profile=None, search_log=None, screening_log=None):
    path = Path(manifest_path).resolve(strict=True)
    data = path.read_bytes()
    manifest = json.loads(data)
    profile, articles = build_profile(path)
    corpus = profile["corpus_info"]
    if corpus["manifest_sha256"] != digest(data):
        raise ValueError("Manifest changed during BUILD")
    comparison = None
    if previous_profile is not None:
        previous_bytes = Path(previous_profile).read_bytes()
        comparison = compare_editions(json.loads(previous_bytes), profile)
        comparison["previous_profile_sha256"] = digest(previous_bytes)
    metrics = {}
    for kind, denominator in (("quantitative_profile", "n_eligible"), ("rhetorical_profile", "eligible")):
        for name, values in profile[kind].items():
            n = values[denominator]
            metrics[name] = {"kind": kind, "scorable": n, "missing": corpus["sample_size"] - n,
                             "quality_status": values["quality_status"], "enabled": values["enabled"]}
            if kind == "rhetorical_profile":
                metrics[name]["present"] = values["present"]
    logs = {}
    for label, selected in (("search", search_log), ("screening", screening_log)):
        if selected is not None:
            log = Path(selected).resolve(strict=True)
            logs[label] = {"path": str(log), "sha256": digest(log.read_bytes())}
    return {"profile_id": profile["profile_id"], "manifest": str(path), "manifest_sha256": digest(data),
            "selection_criteria": profile["selection_criteria"], "example_only": corpus["example_only"],
            "candidate_count": corpus["candidate_count"], "sample_size": corpus["sample_size"],
            "sample_tier": corpus["sample_tier"], "quality_status": corpus["quality_status"],
            "excluded_papers": corpus["excluded_papers"], "warnings": corpus["warnings"],
            "spot_checks": corpus["spot_checks"], "comparison": comparison, "metrics": metrics,
            "move_definitions": manifest.get("move_definitions", {}), "discovery_records": logs,
            "review_queue": review_queue(manifest, profile, articles, path.parent)}


def worksheet(packet, directory):
    checks = packet["spot_checks"]
    lines = ["# Original-source spot checks", "",
             f'{packet["profile_id"]} · {packet["sample_size"]} eligible papers · '
             f'{checks["human_completed"]}/{checks["required"]} current human checks', "",
             "Compare the original with its normalized sections, including merged headings, exclusions and each "
             "listed move. Read all relevant subsections before recording an absence. Record discrepancies "
             "and their effect on each metric. An undetermined observation needs its own review.", ""]
    for row in packet["review_queue"]:
        lines.extend([f'## {row["paper_id"]} — {row["title"]}', ""])
        for key, label in (("source", "Open original"), ("normalized", "Open normalized text")):
            link = quote(os.path.relpath(row[key], directory), safe="/.")
            lines.append(f"- [{label}]({link})")
        if row["canonical_id"].startswith("10."):
            lines.append("- [Publisher landing page](https://doi.org/" + quote(row["canonical_id"], safe="/.") + ")")
        lines.extend(["", row["classification_basis"], ""])
        for move, record in row["moves_to_check"].items():
            status = {True: "present", False: "absent", None: "undetermined"}[record["present"]]
            lines.append(f'- {move} ({status}) — {record.get("source_location") or record["reason"]}')
            if record.get("text"):
                lines.append("  Normalized passage to check — " + record["text"])
            if record.get("reviewed_section_ids"):
                lines.append("  Subsections to inspect — " + ", ".join(record["reviewed_section_ids"]))
        lines.extend(["", "Reviewer, date, original locations, findings and disposition", ""])
    if not packet["review_queue"]:
        lines.extend(["No additional papers are needed for the current numerical spot-check threshold.", ""])
    lines.extend(["The JSON packet records the corresponding file hashes. Enter completed checks with their "
                  "reviewer, date, original location and basis in a new manifest edition. Rebuild after corrections.", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--previous-profile", type=Path, help="Earlier BUILD profile for the same selection")
    parser.add_argument("--search-log", type=Path, help="Snapshot of search requests, hit counts and failures")
    parser.add_argument("--screening-log", type=Path, help="Full-text decisions, exclusions and corrections")
    parser.add_argument("--output-root", required=True, type=Path)
    args = parser.parse_args()
    try:
        packet = make_packet(args.manifest, args.previous_profile, args.search_log, args.screening_log)
        args.output_root.mkdir(parents=True, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix="corpus-review-", dir=args.output_root))
        write_json(directory / "review.json", packet)
        write_new(directory / "source-checks.md", worksheet(packet, directory))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"corpus_review: {error}\n")
    print(directory)


if __name__ == "__main__":
    main()
