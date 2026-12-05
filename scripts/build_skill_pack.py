"""Build the standalone project installer from the reviewed runtime files."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path("outputs/distribution/applied-linguistics-skills.pyz")
TEACHER_ARCHIVE = DEFAULT_OUTPUT.with_name("应用语言学研究技能包.zip")
TEACHER_INSTALLER = "应用语言学研究技能包/试用与源码/" + DEFAULT_OUTPUT.name
TEACHER_SOURCE = "应用语言学研究技能包/试用与源码/源码/"
SCRIPTS = (
    "merge_proposal", "citation_check", "corpus_review", "local_evidence", "run_workspace",
    "selected_references", "stats_auditor", "stylometrics", "submission_preflight",
    "validate_corpus", "word_revisions", "zotero_evidence",
)
RULES = (
    "authoring", "genre-design", "journal-apply", "journal-build", "protocol", "research-reporting",
    "reviewer-response", "submission-checks", "word-and-zotero", "workflow",
    "methods/corpus-based", "methods/mixed-methods", "methods/qualitative", "methods/quantitative",
    "methods/registered-reports", "methods/replication", "sections/empirical",
)


def source_bytes(root, name):
    path = root / name
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError(f"Expected a regular source file in the pack: {name}")
    return path.read_bytes()


def runtime_files(root):
    taxonomy = json.loads(source_bytes(root, "taxonomy.yaml"))
    skills = [taxonomy["entrypoint"], *taxonomy["tasks"]]
    for name in [*skills, *taxonomy["fields"], *taxonomy["journal_profiles"]]:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
            raise ValueError(f"Invalid taxonomy name: {name!r}")
    paths = {"taxonomy.yaml", "schemas/corpus.schema.json", "schemas/outputs.schema.json",
             "journals/README.md", "journals/README.zh-CN.md"}
    paths.update(f"skills/{name}/{file}" for name in skills for file in ("SKILL.md", "agents/openai.yaml"))
    paths.update(f"scripts/{name}.py" for name in SCRIPTS)
    paths.update(f"references/{rule}.md" for rule in RULES)
    paths.update(f"references/fields/{name}.md" for name in taxonomy["fields"])
    paths.update(f"journals/{name}.json" for name in taxonomy["journal_profiles"])
    return {name: source_bytes(root, name) for name in sorted(paths)}


def build(root):
    root = Path(root).resolve()
    files = runtime_files(root)
    manifest = {"format": 1, "files": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}}
    entries = {"__main__.py": source_bytes(root, "distribution/install.py"),
               "manifest.json": (json.dumps(manifest, indent=2) + "\n").encode()}
    entries.update({f"payload/{name}": data for name, data in files.items()})
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w") as archive:
        for name, data in entries.items():
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data)
    return result.getvalue()


def save_new(path, data, *, refresh=False):
    def check_existing():
        if path.is_file() and not path.is_symlink():
            if path.read_bytes() == data:
                return True
            if refresh and zipfile.is_zipfile(path):
                with zipfile.ZipFile(path) as previous:
                    if {"__main__.py", "manifest.json", "payload/skills/apling/SKILL.md"} <= set(previous.namelist()):
                        return False
        raise ValueError(f"Output already exists with different contents: {path}")

    if os.path.lexists(path) and check_existing():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        ready = Path(temp) / "package.pyz"
        ready.write_bytes(data)
        try:
            os.link(ready, path)
        except FileExistsError:
            if not check_existing():
                os.replace(ready, path)


def teacher_members(root, installer):
    """Managed members of the curated teacher archive for a freshly built installer."""
    with zipfile.ZipFile(io.BytesIO(installer)) as pack:
        members = {TEACHER_INSTALLER: installer}
        members.update({TEACHER_SOURCE + name: pack.read("payload/" + name)
                        for name in json.loads(pack.read("manifest.json"))["files"]})
        members[TEACHER_SOURCE + "distribution/install.py"] = pack.read("__main__.py")
    members[TEACHER_SOURCE + "scripts/build_skill_pack.py"] = source_bytes(root, "scripts/build_skill_pack.py")
    return members


def check_teacher_layout(archive, expected):
    names = archive.namelist()
    if len(set(names)) != len(names):
        raise ValueError("Teacher archive contains duplicate member names")
    if [n for n in names if n.lower().endswith(".pyz")] != [TEACHER_INSTALLER]:
        raise ValueError(f"Teacher archive must contain one installer at {TEACHER_INSTALLER}")
    if "应用语言学研究技能包/先读我.md" not in names:
        raise ValueError("Missing teacher archive reading guide")
    extra = [n for n in names if n.startswith(TEACHER_SOURCE) and not n.endswith("/") and n not in expected]
    if extra:
        raise ValueError(f"Unrecognized teacher source member: {extra[0]}")
    try:
        unreadable = archive.testzip()
    except zlib.error as error:
        raise ValueError("Damaged compressed data in teacher archive") from error
    if unreadable:
        raise ValueError(f"Unreadable teacher archive member: {unreadable}")


def refresh_teacher(root, installer):
    target = root / TEACHER_ARCHIVE
    if target.resolve(strict=True) != target:
        raise ValueError("Teacher archive must be a regular project file")
    if (root / DEFAULT_OUTPUT).read_bytes() != installer:
        raise ValueError("Build the standalone installer from the current source first")
    original = target.read_bytes()
    expected = teacher_members(root, installer)
    with zipfile.ZipFile(io.BytesIO(original)) as source:
        check_teacher_layout(source, expected)
        existing = set(source.namelist())
        missing = expected.keys() - existing
        if not missing and all(source.read(name) == data for name, data in expected.items()):
            return
        with tempfile.TemporaryDirectory(dir=target.parent) as temp:
            ready = Path(temp) / target.name
            with zipfile.ZipFile(ready, "w", compression=zipfile.ZIP_DEFLATED) as output:
                output.comment = source.comment
                for member in source.infolist():
                    data = source.read(member)
                    output.writestr(member, expected.get(member.filename, data))
                for name in sorted(missing):
                    output.writestr(name, expected[name])
            if target.is_symlink() or target.read_bytes() != original:
                raise ValueError("Teacher archive changed during refresh")
            ready.chmod(target.stat().st_mode & 0o777)
            os.replace(ready, target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--output", type=Path, default=ROOT / DEFAULT_OUTPUT, help="Destination .pyz file")
    mode.add_argument("--refresh-teacher", action="store_true", help="Update runtime files in the existing teacher archive")
    args = parser.parse_args()
    try:
        data = build(ROOT)
        if args.refresh_teacher:
            refresh_teacher(ROOT, data)
            print(f"Teacher runtime matches the current installer: {ROOT / TEACHER_ARCHIVE}")
            return
        refresh = args.output.absolute() == ROOT / DEFAULT_OUTPUT
        if refresh and args.output.parent.resolve() != ROOT / DEFAULT_OUTPUT.parent:
            raise ValueError("The local package directory is a symbolic link")
        save_new(args.output, data, refresh=refresh)
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        parser.exit(1, f"Build failed: {error}\n")
    print(f"{hashlib.sha256(data).hexdigest()}  {args.output}")


if __name__ == "__main__":
    main()
