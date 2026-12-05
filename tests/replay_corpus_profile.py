"""Reproduce the archived CALL profiles and check today's behavior on the same manifests."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from replay_accepted_runs import ROOT, RESULTS, verify_installed_files
from stylometrics import build_profile

LEGACY_PACK = ROOT / "outputs/mixed-methods-review/MX01/.agents/skills/applied-linguistics-research"
LANGUAGE_WARNING = "Declare and match paper languages before using a legacy pool for style comparison"


def read(path):
    return json.loads(path.read_bytes())


def engine_hashes(scripts):
    return {field: hashlib.sha256((scripts / name).read_bytes()).hexdigest()
            for field, name in (("script_sha256", "stylometrics.py"), ("validator_sha256", "validate_corpus.py"))}


def replay_archived_profile(manifest_path, archived_profile_path):
    """Check both editions against all archived paper-level measurements and formal metric gates."""
    archived = read(archived_profile_path)
    records = read(archived_profile_path.with_name("article-metrics.json"))
    audit = read(archived_profile_path.with_name("corpus-audit.json"))
    legacy = LEGACY_PACK / "scripts"
    verify_installed_files(LEGACY_PACK, read(RESULTS / "mixed-methods/scores.json")["archive_sha256"])
    for field, actual in engine_hashes(legacy).items():
        if archived["provenance"][field] != actual:
            raise ValueError(f"The archived profile requires a different engine: {field}")

    with tempfile.TemporaryDirectory(prefix="apling-corpus-replay-") as temp:
        work = Path(temp)
        for name in ("stylometrics.py", "validate_corpus.py", "run_workspace.py"):
            shutil.copyfile(legacy / name, work / name)
        run = subprocess.run([sys.executable, "-E", "-s", "-B", work / "stylometrics.py",
                              "--manifest", Path(manifest_path).resolve(), "--output-root", work],
                             capture_output=True, text=True)
        if run.returncode:
            raise ValueError(f"Historical BUILD failed: {run.stderr.strip()}")
        output = Path(run.stdout.strip())
        rebuilt = read(output / "profile.json")
        expected = copy.deepcopy(archived)
        expected["provenance"]["built_at"] = rebuilt["provenance"]["built_at"]
        if rebuilt != expected or read(output / "article-metrics.json") != records or read(output / "corpus-audit.json") != audit:
            raise ValueError(f"Historical BUILD differs from archived outputs: {archived_profile_path}")

    # These four manifests predate the explicit publication-language field. State the
    # expected diagnostic change, so missing warnings and changes to eligibility still fail.
    current, current_rows = build_profile(manifest_path)
    expected["provenance"].update(engine_hashes(ROOT / "scripts"), built_at=current["provenance"]["built_at"])
    expected["corpus_info"]["warnings"].append(LANGUAGE_WARNING)
    if current != expected or current_rows != records:
        raise ValueError(f"Current BUILD differs from the expected legacy-corpus results: {archived_profile_path}")
    return rebuilt, records
