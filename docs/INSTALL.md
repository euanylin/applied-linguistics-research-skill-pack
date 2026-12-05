# Install in a Codex project

English | [简体中文](INSTALL.zh-CN.md)

The current standalone file `applied-linguistics-skills.pyz` installs 13 skills, 27 shared rules, 12 Python helpers, four journal records, and the schemas and taxonomy they use. It requires Python 3.10 or newer and installs offline. Manuscripts, article full texts, test cases and run outputs stay outside the archive.

## Use the archive

Open a terminal in the project where you keep your working manuscript. Run the following with the actual path to the archive.

```sh
python3 "/path/to/applied-linguistics-skills.pyz" --project .
```

The installer verifies each file and puts the complete pack under `.agents/skills/applied-linguistics-research/` in that project. Running the same archive again verifies the installed files. If an older installation or a local edit differs from the archive, the installer stops and identifies the differing file. It also reports the path of any extra `SKILL.md` inside this pack. If an old skill folder was left there, move it to a backup outside the project and retry. Personal notes and separate project skills can stay in place.

Open a new Codex chat in the project. The following request works with a draft and an attendance register in that directory.

> Check draft.md against attendance.txt. Correct the morning and afternoon counts in Results only. Save the full English proposal separately and give me the evidence and the diff. Keep the original.

Open the returned `candidate.md` and `changes.diff`. The run's `evidence-ledger.jsonl` identifies the source lines, and `finalized.json` records the checksums. Each manuscript task gets its own run directory.

## Use the teacher archive with your own manuscript

Extract the teacher archive and open a terminal in the folder containing `先读我.md`. Replace the example project path with the full path to your existing manuscript folder and keep the quotation marks.

```sh
python3 "试用与源码/applied-linguistics-skills.pyz" --project "/path/to/your manuscript project"
```

After `Installed:` or `Already installed:` appears, open your manuscript folder in Codex and start a new chat. Name your actual file in the request. For example, “Check the author and acknowledgments lines in classroom-observations.md for information that could identify the authors during anonymous review. List the locations and preserve the manuscript.”

## Update an installed project

1. Create an empty backup folder outside the manuscript project. Find `.agents/skills/applied-linguistics-research/` inside the project. In macOS Finder, press `Command + Shift + .` to show hidden folders.
2. Move the entire `applied-linguistics-research` folder into the backup and confirm it has moved out of its original location. Leave the manuscript, previous run directories and other skills in place. The backup includes local changes to the old skill files.
3. Run the install command above from the new teacher archive, using the same manuscript project path. The first run should print `Installed:` and a repeat should print `Already installed:`. Open a new Codex chat in the project to use the updated pack.

## Build from the source repository

Build and verify the standalone installer from the source root.

```sh
python3 scripts/build_skill_pack.py
python3 tests/verify_package.py --archive outputs/distribution/applied-linguistics-skills.pyz
```

Then follow the steps above to install the generated archive in your manuscript project. In a maintainer workspace with the teacher package and acceptance archives, use `python3 scripts/build_skill_pack.py --refresh-teacher` to refresh the existing teacher package. Run `python3 tests/verify_package.py` to check both installer copies, the teacher package, and acceptance records.

## Verified scope

The update procedure was tested in a project containing a synthetic manuscript and a sealed literature synthesis. All 74 updated files matched the installer. The manuscript, prior run and a separate project skill stayed byte-identical. The external backup retained a local edit to the old pack.

On macOS, Codex 0.157.1 discovered all nine enabled project skills in a clean Git workspace. A fresh CLI session received the request above without a skill name, loaded the installed structural editor and produced a sealed proposal. It corrected the morning count to 12 and the afternoon count to 18, preserved the total of 30 and left all other text intact. The 55 installed runtime files matched the archive after the task.

The installer writes only to the specified project. Opening an unfamiliar project in Codex can create a host-managed trust entry. The CLI test created one for its temporary workspace. Removing that entry restored the global config file byte for byte. Other operating systems and hosts remain untested.

A subsequent installed-project evaluation covered additional tasks, a published peer-review comparison and source protection.
