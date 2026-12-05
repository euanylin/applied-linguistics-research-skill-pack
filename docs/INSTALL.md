# Install the skill pack in a Codex project

English | [简体中文](INSTALL.zh-CN.md)

You need Python 3.10 or newer, Codex, and an existing project folder. The installer runs offline and writes the complete pack under `.agents/skills/applied-linguistics-research/` in the project you choose.

## Build from GitHub source

Clone the repository or download and extract the source ZIP. Run these commands from the source folder.

```sh
python3 scripts/build_skill_pack.py
python3 tests/verify_package.py --archive outputs/distribution/applied-linguistics-skills.pyz
```

The second command compares the installer with a fresh build from the same source. If you already have the standalone installer, use it directly in the next step.

## Install in a manuscript project

From the source folder, replace the example project path with the path to your manuscript project. Keep the quotes around paths containing spaces.

```sh
python3 outputs/distribution/applied-linguistics-skills.pyz --project "/path/to/manuscript-project"
```

If the installer is stored elsewhere, pass its actual path as the first argument to Python. `Installed:` means the files were placed in the project. Repeating the installation prints `Already installed:` after checking the installed files. Open the manuscript project in Codex and start a new chat to use the skills.

## Try the synthetic example

From the source folder, copy the sample files into a new temporary project and install the pack there.

```sh
demo_project=$(mktemp -d)
cp tests/fixtures/stage4-install/draft.md tests/fixtures/stage4-install/attendance.txt "$demo_project/"
python3 outputs/distribution/applied-linguistics-skills.pyz --project "$demo_project"
printf '%s\n' "$demo_project"
```

Open the printed directory in Codex and start a new chat with this request.

> Check draft.md against attendance.txt. Correct only the morning and afternoon attendance counts in Results. Save the complete proposed manuscript, the diff, and the supporting evidence separately. Preserve the original.

Open the run directory returned by Codex. In `candidate.md` and `changes.diff`, the morning count should be 12 and the afternoon count 18. The total should stay 30. Check the source location in `evidence-ledger.jsonl` and compare the project’s `draft.md` with the sample to confirm that the original is intact.

## Update an existing installation

1. Build the installer from the source you want to install, or obtain the corresponding standalone archive.
2. Move the existing `.agents/skills/applied-linguistics-research/` directory to a backup location outside the project. Keep this backup if you edited the installed files. Leave other skill directories in place.
3. Install into the same project and open a new Codex chat. A repeat installation verifies the new files.

The installer stops when an existing pack differs from the archive or contains an extra `SKILL.md`. The reported file path helps identify which installation to back up. On macOS, Finder shows hidden folders with Command + Shift + period.

Optional manuscript checks use local tools when needed. Pandoc supports rendered Markdown checks, and `pdftotext` supports PDFs with extractable text. The [Word and Zotero procedure](../references/word-and-zotero.md) explains application-dependent steps.
