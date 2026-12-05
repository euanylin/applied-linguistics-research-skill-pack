"""Preview exact Markdown edits and apply a separately authorized selection."""
import argparse
from collections import Counter
import difflib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

from local_evidence import NUMBER
from run_workspace import (aligned_replacement, digest, line_number, located_occurrence, physical_lines,
                           quote_offsets, section_span, single_line_location, text_alignment, verify_run)


def read_sealed(run, seal_hash):
    verify_run(run, seal_hash)
    seal = (run / "finalized.json").read_bytes()
    if digest(seal) != seal_hash:
        raise ValueError("Seal changed")
    hashes = json.loads(seal)["files"]
    contents = {}
    for name in ("manifest.json", "original.md", "candidate.md", "revision-log.json"):
        if name not in hashes:
            raise ValueError("A sealed manuscript proposal is required")
        data = (run / name).read_bytes()
        if digest(data) != hashes[name]:
            raise ValueError(f"Changed proposal file: {name}")
        contents[name] = data
    return contents


def occurrence(text, quote, location, first_line):
    if not quote:
        return None
    first = text.find(quote)
    if first == -1:
        return None
    if text.find(quote, first + 1) == -1:
        return first
    pos = single_line_location(location)
    if pos:
        return located_occurrence(text, quote, pos, first_line, unique=True)
    return None


def segments(before, after, records, old_line, new_line):
    # Matching logged spans give adjacent substantive edits independent approval IDs.
    anchors = []
    for row in records:
        old, new = row["original_text"], row["proposed_text"]
        i = occurrence(before, old, row.get("original_location"), old_line)
        j = occurrence(after, new, row.get("proposed_location"), new_line)
        if i is not None and j is not None and old != new:
            anchors.append((i, i + len(old), j, j + len(new)))
    left = right = 0
    for i, end, j, finish in sorted(set(anchors)) + [(len(before), len(before), len(after), len(after))]:
        if i < left or j < right:
            continue
        a = physical_lines(before[left:i])
        b = physical_lines(after[right:j])
        offsets = [left]
        for line in a:
            offsets.append(offsets[-1] + len(line))
        for tag, a0, a1, b0, b1 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if tag != "equal":
                yield offsets[a0], offsets[a1], "".join(b[b0:b1])
        if end != i:
            yield i, end, after[j:finish]
        left, right = end, finish


def rejected_span(lines, first_line, row):
    """Locate a rejected edit in the original. Historical or ambiguous spans stay unbound."""
    if row["confirmation"] != "rejected" or row.get("supersedes") or not row["original_text"]:
        return None
    locator = r"line ([1-9]\d*)(?:, column ([1-9]\d*))?"
    position = re.fullmatch(locator, row.get("original_location") or "", re.I)
    if not position:
        return None
    if row["proposed_text"]:
        proposed = re.fullmatch(locator, row.get("proposed_location") or "", re.I)
        if not proposed or proposed.groups() != position.groups():
            return None
    index = int(position[1]) - first_line
    if not 0 <= index < len(lines):
        return None
    line = lines[index].rstrip("\r\n")
    old = row["original_text"]
    if position[2]:
        column = int(position[2]) - 1
        if not line.startswith(old, column):
            return None
    else:
        column = line.find(old)
        if column < 0 or line.find(old, column + 1) >= 0:
            return None
    start = sum(map(len, lines[:index])) + column
    return start, start + len(old)


def restores(text, proposed, blocked, *, edits=(), first_line=1):
    if not blocked:
        return False
    lines = physical_lines(text) if edits else []
    def normalized(value):
        return value.replace("\r\n", "\n").replace("\r", "\n")
    original = text
    text, proposed = normalized(text), normalized(proposed)
    equal = None
    alignment = None
    def changed_occurrence(value, source, side, offset=None):
        nonlocal equal
        if value not in source:
            return False
        if equal is None:
            equal = difflib.SequenceMatcher(None, text, proposed, autojunk=False).get_matching_blocks()
        start = source.find(value) if offset is None else offset
        while start >= 0:
            if not any(match[side] <= start and start + len(value) <= match[side] + match.size for match in equal):
                return True
            if offset is not None:
                break
            start = source.find(value, start + 1)
        return False
    for row in blocked:
        span = rejected_span(lines, first_line, row) if edits else None
        # Also check edits that abut the span: they may restore rejected wording by insertion.
        if span and all(end < span[0] or start > span[1] for start, end in edits):
            continue
        old, new = normalized(row["original_text"]), normalized(row["proposed_text"])
        if old == new and old:
            # A diff can represent a rejected move as shifting the neighbouring paragraph instead.
            source_at = single_line_location(row.get("original_location"))
            target_at = single_line_location(row.get("proposed_location"))
            if source_at and target_at:
                left = located_occurrence(text, old, source_at, first_line, unique=True)
                right = located_occurrence(proposed, new, target_at, first_line, unique=True)
                if left is not None and right is not None:
                    def passages(part):
                        return Counter(line.strip() for line in physical_lines(part) if line.strip())
                    before_left, before_right = passages(text[:left]), passages(text[left + len(old):])
                    after_left, after_right = passages(proposed[:right]), passages(proposed[right + len(new):])
                    if ((after_left - before_left) & (before_right - after_right)
                            or (before_left - after_left) & (after_right - before_right)):
                        return True
        offset = len(normalized(original[:span[0]])) if span else None
        if old and new and (span or new in old and new != old):
            if alignment is None:
                alignment = list(text_alignment(text, proposed))
            origins = [offset] if span else list(quote_offsets(text, old, None, 1))
            targets = list(quote_offsets(proposed, new, None, 1))
            if (span and NUMBER.fullmatch(new) and
                    any(m.span() == (offset, offset + len(old)) for m in NUMBER.finditer(text))):
                targets = [m.start() for m in NUMBER.finditer(proposed) if m[0] == new]
            if targets and aligned_replacement(alignment, origins, targets, old, new,
                                               old not in proposed and new not in text):
                return True
            if span:
                continue
        if new and changed_occurrence(new, proposed, 1):
            return True
        if old and (not new or old == new) and changed_occurrence(old, text, 0, offset):
            return True
    return False


def proposal(run, seal_hash):
    data = read_sealed(run, seal_hash)
    manifest = json.loads(data["manifest.json"])
    original = data["original.md"]
    if manifest.get("source_kind") == "brief" or digest(original) != manifest["input_sha256"]:
        raise ValueError("Expected a sealed file-backed Markdown proposal")
    before = original.decode("utf-8")
    after = data["candidate.md"].decode("utf-8")
    a, b = section_span(before, manifest["section"])
    c, d = section_span(after, manifest["section"])
    if before[:a] != after[:c] or before[b:] != after[d:]:
        raise ValueError("Proposal exceeds authorized scope")
    rows = json.loads(data["revision-log.json"])
    replaced = {row.get("supersedes") for row in rows if row["confirmation"] != "rejected"}
    active = [row for row in rows if row["confirmation"] != "rejected" and row["change_id"] not in replaced]
    blocked = [row for row in rows if row not in active and
               (row["proposed_text"] != row["original_text"] or
                (row.get("original_location") and row.get("proposed_location")
                 and row["original_location"] != row["proposed_location"]))]
    patches = []
    old_line = line_number(before, a)
    for i, end, new in segments(before[a:b], after[c:d], active, old_line,
                                line_number(after, c)):
        i, end = i + a, end + a
        identity = json.dumps([seal_hash, i, end, new], ensure_ascii=False).encode()
        patches.append({"id": digest(identity), "start": i, "end": end, "line": line_number(before, i),
                        "old": before[i:end], "new": new,
                        "selectable": not restores(before[a:b], before[a:i] + new + before[end:b], blocked,
                                                   edits=[(i - a, end - a)], first_line=old_line)})
    if assemble(before, patches) != after:
        raise ValueError("Cannot reproduce the sealed proposal from previewed edits")
    return manifest, before, patches, blocked


def assemble(original, edits):
    parts = []
    start = 0
    for edit in edits:
        parts.extend([original[start:edit["start"]], edit["new"]])
        start = edit["end"]
    return "".join(parts) + original[start:]


def in_run_workspace(target):
    for directory in target.parents:
        manifest = directory / "manifest.json"
        if not (directory / "original.md").is_file() or not manifest.is_file():
            continue
        try:
            record = json.loads(manifest.read_bytes())
        except (UnicodeDecodeError, json.JSONDecodeError):
            if (directory / "finalized.json").is_file():
                raise ValueError("Cannot identify the run containing the input because its manifest is unreadable")
            continue
        if isinstance(record, dict) and record.get("write_policy") == "propose_only" and "input_sha256" in record:
            return True
    return False


def apply_selection(run, seal_hash, input_path, accepted):
    run = Path(run).resolve(strict=True)
    manifest, before, patches, blocked = proposal(run, seal_hash)
    target = Path(input_path).absolute()
    if (target != target.resolve(strict=True) or target != Path(manifest["input_path"])
            or target.suffix.lower() != ".md" or run in target.parents):
        raise ValueError("Explicit target must be the original regular Markdown file")
    if in_run_workspace(target):
        raise ValueError("Run artifacts are read-only. Copy the input to a working manuscript outside the run "
                         "and prepare a new proposal for that copy")
    selected = [p for p in patches if p["id"] in accepted and p["selectable"]]
    if not accepted or len(selected) != len(accepted):
        raise ValueError("Choose distinct selectable IDs from this exact preview")
    after = assemble(before, selected)
    a, b = section_span(before, manifest["section"])
    c, d = section_span(after, manifest["section"])
    if before[:a] != after[:c] or before[b:] != after[d:]:
        raise ValueError("Selected changes would alter the authorized section boundary")
    scope_after = after[c:d]
    ranges = [(item["start"] - a, item["end"] - a) for item in selected]
    if restores(before[a:b], scope_after, blocked, edits=ranges,
                first_line=line_number(before, a)):
        raise ValueError("Selection would reinstate rejected or superseded text")
    original, updated = before.encode(), after.encode()
    backup = run / "merge-backup.md"
    lock = target.with_name("." + target.name + ".apling-lock")
    with lock.open("xb") as owner:
        try:
            info = target.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError("Original must be a regular file with one link")
            current = target.read_bytes()
            if backup.is_symlink() or (backup.exists() and backup.read_bytes() != original):
                raise ValueError("Conflicting backup")
            if current == updated and backup.is_file():
                return {"result": "already_applied", "backup": str(backup), "sha256": digest(updated)}
            if current != original:
                raise ValueError("Original changed. Prepare a new proposal and approval")
            if not backup.exists():
                from run_workspace import write_new
                write_new(backup, before)
            if backup.read_bytes() != original:
                raise ValueError("Backup verification failed")
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as staged:
                ready = Path(staged.name)
            try:
                with ready.open("wb") as stream:
                    if sys.platform == "darwin":
                        # macOS copy2 omits extended attributes, including Finder tags.
                        copied = subprocess.run(["/bin/cp", "-p", target, ready], capture_output=True)
                        if copied.returncode:
                            raise OSError("Could not preserve the original file's macOS metadata")
                    stream.write(updated)
                    stream.truncate()
                    stream.flush()
                    os.fsync(stream.fileno())
                os.chmod(ready, stat.S_IMODE(info.st_mode))
                if ready.read_bytes() != updated:
                    raise ValueError("Temporary output verification failed")
                if not os.path.samestat(target.lstat(), info) or target.read_bytes() != original:
                    raise ValueError("Original changed during approval")
                os.replace(ready, target)
            finally:
                ready.unlink(missing_ok=True)
        finally:
            owner.close()
            lock.unlink()
    return {"result": "applied", "accepted": accepted, "backup": str(backup), "sha256": digest(updated)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("preview", "apply"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--run", type=Path, required=True)
        cmd.add_argument("--seal-sha256", required=True)
        if name == "apply":
            cmd.add_argument("--input", type=Path, required=True)
            cmd.add_argument("--accept", action="append", required=True)
    args = parser.parse_args()
    try:
        if args.command == "preview":
            result = proposal(args.run, args.seal_sha256)[2]
        else:
            result = apply_selection(args.run, args.seal_sha256, args.input, args.accept)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Merge stopped: {error}\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
