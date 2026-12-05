"""Compare an installer with a fresh build and optionally verify local archives."""

import argparse
import json
from pathlib import Path
import sys
import zipfile

from replay_accepted_runs import check_hashes

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_skill_pack import DEFAULT_OUTPUT, TEACHER_ARCHIVE, build, check_teacher_layout, teacher_members
from run_workspace import digest

RECORD = Path("tests/results/stage4-acceptance/closeout.json")
EVIDENCE = Path("tests/results/evidence-sha256.json")


def verify_package(root, archive=None):
    check_teacher = archive is None
    archive = root / DEFAULT_OUTPUT if check_teacher else archive
    installer = build(root)
    if archive.read_bytes() != installer:
        raise ValueError(f"Archive differs from the source build: {archive}")
    result = {"archive": str(archive), "sha256": digest(installer)}
    if not check_teacher:
        return result
    record = json.loads((root / RECORD).read_bytes())
    evidence = json.loads((root / EVIDENCE).read_bytes())
    result.update(stage_four_evidence_files=check_hashes(root, record["evidence_sha256"]),
                  behavior_evidence_files=check_hashes(root, evidence))
    path = root / TEACHER_ARCHIVE
    expected = teacher_members(root, installer)
    with zipfile.ZipFile(path) as teacher:
        check_teacher_layout(teacher, expected)
        members = set(teacher.namelist())
        for name, data in expected.items():
            if name not in members or teacher.read(name) != data:
                raise ValueError(f"Missing or stale teacher archive member: {name}")
    result.update(teacher_archive=str(path), teacher_source_files=len(expected) - 1)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Check this .pyz using only the source files")
    args = parser.parse_args()
    try:
        result = verify_package(ROOT, args.archive)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        parser.exit(1, f"Package verification failed: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
