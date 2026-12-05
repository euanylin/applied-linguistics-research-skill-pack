"""Rebuild the current CALL manifest from publisher language declarations and verify its receipt."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from run_workspace import write_new
from stylometrics import build_profile

DIRECTORY = ROOT / "outputs/stage3-expansion"
BASE = DIRECTORY / "manifest-delegated-review.json"
CURRENT = DIRECTORY / "manifest-current.json"
RECEIPT = HERE / "results.json"
LANG = "{http://www.w3.org/XML/1998/namespace}lang"


def serialized(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def verify_or_create(path, value, create):
    text = serialized(value)
    if create and not path.exists():
        write_new(path, text)
    if path.read_bytes() != text.encode():
        raise ValueError(f"Existing artifact differs from replay: {path.name}")


def publisher_language(paper, source):
    checksum = hashlib.sha256(source).hexdigest()
    if checksum != paper["source_sha256"]:
        raise ValueError(f"Source changed: {paper['paper_id']}")
    article = ElementTree.fromstring(source)
    article_dois = [n.text for n in article.findall('./front/article-meta/article-id[@pub-id-type="doi"]')]
    language = article.get(LANG)
    if (article.tag != "article" or article_dois != [paper["doi"]] or not language
            or language.lower() != "en" or article.find(".//body//p") is None):
        raise ValueError(f"Unresolved journal article identity, body or language: {paper['paper_id']}")
    return {"paper_id": paper["paper_id"], "doi": paper["doi"], "source_sha256": checksum,
            "locator": "/article/@xml:lang", "declared": language, "language": language.lower()}


def run(create=False):
    original = BASE.read_bytes()
    manifest = json.loads(original)
    observations = []
    for paper in manifest["papers"]:
        source = (BASE.parent / paper["source_path"]).read_bytes()
        observed = publisher_language(paper, source)
        paper["language"] = observed["language"]
        observations.append(observed)
    if len({p["doi"] for p in observations}) != len(observations):
        raise ValueError("Duplicate DOI in selected pool")
    manifest["scope"]["language"] = "en"
    verify_or_create(CURRENT, manifest, create)
    profile, _ = build_profile(CURRENT)
    corpus = profile["corpus_info"]
    if (corpus["sample_size"] != len(observations) or corpus["excluded_papers"]
            or any("language" in w.lower() for w in corpus["warnings"])):
        raise ValueError("The current pool did not pass the language check")
    result = {"basis": "Publisher JATS article metadata checked against source SHA-256, article DOI and body presence.",
              "base_manifest": BASE.relative_to(ROOT).as_posix(), "base_sha256": hashlib.sha256(original).hexdigest(),
              "current_manifest": CURRENT.relative_to(ROOT).as_posix(), "current_sha256": corpus["manifest_sha256"],
              "journal": profile["journal_id"], "eligible": corpus["sample_size"], "scope": corpus["scope"],
              "pool_quality": corpus["quality_status"], "human_completed": corpus["spot_checks"]["human_completed"],
              "enabled_metrics": [n for k in ("quantitative_profile", "rhetorical_profile")
                                  for n, m in profile[k].items() if m["enabled"]], "observations": observations}
    verify_or_create(RECEIPT, result, create)
    return {k:result[k] for k in ("eligible", "pool_quality", "human_completed", "enabled_metrics")}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", action="store_true", help="Create missing artifacts without replacing existing files")
    print(json.dumps(run(cli.parse_args().create)))
