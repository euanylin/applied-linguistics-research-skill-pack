"""Install the complete applied linguistics skill pack in one existing Codex project."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
import zipfile

PACK = "applied-linguistics-research"
RECEIPT = ".pack-manifest.json"


def load_payload(archive):
    raw = archive.read("manifest.json")
    manifest = json.loads(raw)
    files = manifest["files"]
    if manifest.get("format") != 1 or not isinstance(files, dict) or not files:
        raise ValueError("Unsupported pack manifest")
    members = archive.namelist()
    expected = {"__main__.py", "manifest.json", *("payload/" + name for name in files)}
    if len(members) != len(expected) or set(members) != expected:
        raise ValueError("Archive contents differ from its manifest")
    payload = {}
    for name, checksum in files.items():
        parts = PurePosixPath(name).parts
        if not parts or "/".join(parts) != name or not all(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", p) for p in parts):
            raise ValueError("Invalid runtime path in manifest")
        data = archive.read("payload/" + name)
        if hashlib.sha256(data).hexdigest() != checksum:
            raise ValueError(f"Checksum mismatch: {name}")
        payload[name] = data
    payload[RECEIPT] = raw
    return payload


def existing_install(target, payload):
    if target.is_symlink() or not target.is_dir():
        raise ValueError(f"Installation path is already in use: {target}")
    for name, data in payload.items():
        dest = target / name
        if dest.resolve() != dest or not dest.is_file() or dest.read_bytes() != data:
            raise ValueError(f"An existing pack differs at {name}. Use a fresh project or reconcile the copies first.")
    for skill in target.rglob("SKILL.md"):
        name = skill.relative_to(target).as_posix()
        if name not in payload and skill.is_file():
            raise ValueError(f"Extra skill in the installed pack: {name}. Move its folder to a backup outside the project before retrying.")
    return "Already installed"


def install(archive_path, project):
    project = Path(project).expanduser().resolve(strict=True)
    home = Path.home().resolve()
    if not project.is_dir() or project == home or project in home.parents or {".codex", ".agents"} & set(project.parts):
        raise ValueError("Choose an existing project directory outside user configuration directories")
    with zipfile.ZipFile(archive_path) as archive:
        payload = load_payload(archive)
    agents = project / ".agents"
    skills = agents / "skills"
    for directory in (agents, skills):
        if directory.is_symlink():
            raise ValueError(f"Project installation directory is a symbolic link: {directory}")
        directory.mkdir(exist_ok=True)
    target = skills / PACK
    if target.exists() or target.is_symlink():
        return existing_install(target, payload), target
    # Build outside the skill search path. Concurrent installers only expose complete trees.
    with tempfile.TemporaryDirectory(prefix=".apling-stage-", dir=agents) as temp:
        staging = Path(temp) / PACK
        for name, data in payload.items():
            dest = staging / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        if target.exists() or target.is_symlink():
            return existing_install(target, payload), target
        try:
            staging.rename(target)
        except OSError:
            if target.exists() or target.is_symlink():
                return existing_install(target, payload), target
            raise
    return "Installed", target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path, help="Existing project directory")
    args = parser.parse_args()
    try:
        status, target = install(Path(sys.argv[0]), args.project)
    except (OSError, ValueError, KeyError, RuntimeError, zipfile.BadZipFile) as error:
        parser.exit(1, f"Installation failed: {error}\n")
    print(f"{status}: {target}")


if __name__ == "__main__":
    main()
