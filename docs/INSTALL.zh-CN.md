# 在 Codex 项目中安装技能包

[English](INSTALL.md) | 简体中文

需要 Python 3.10 或更高版本、Codex，以及一个已有的项目目录。安装器可离线运行，将完整技能包写入所选项目的 `.agents/skills/applied-linguistics-research/`。

## 从 GitHub 源码构建

克隆仓库，或下载源码 ZIP 后解压。在源码目录运行以下命令。

```sh
python3 scripts/build_skill_pack.py
python3 tests/verify_package.py --archive outputs/distribution/applied-linguistics-skills.pyz
```

第二条命令将安装包与同一份源码重新构建的结果逐字节比较。手上已有独立安装包时，可以直接进入下一步。

## 安装到稿件项目

在源码目录执行下面的命令，把示例项目路径替换成你自己的稿件项目路径。路径含空格时保留引号。

```sh
python3 outputs/distribution/applied-linguistics-skills.pyz --project "/你的稿件项目路径"
```

如果安装包在别处，把 `python3` 后面的文件参数换成安装包的实际路径。看到 `Installed:` 表示安装完成。再次运行会核对已安装的文件，成功后显示 `Already installed:`。在 Codex 打开稿件项目并新建对话，即可使用技能包。

## 用合成示例试跑

在源码目录执行下面的命令，将示例复制到一个新的临时项目，再把技能包安装进去。

```sh
demo_project=$(mktemp -d)
cp tests/fixtures/stage4-install/draft.md tests/fixtures/stage4-install/attendance.txt "$demo_project/"
python3 outputs/distribution/applied-linguistics-skills.pyz --project "$demo_project"
printf '%s\n' "$demo_project"
```

在 Codex 打开命令最后打印的目录，新建对话并发送下面的请求。

> 用 attendance.txt 核对 draft.md，只纠正 Results 中上午和下午的人数。另存完整建议稿、差异和证据，保留原稿。

打开 Codex 返回的运行目录。在 `candidate.md` 和 `changes.diff` 中确认上午为 12、下午为 18、总人数仍为 30。用 `evidence-ledger.jsonl` 核对证据位置，并把项目中的 `draft.md` 与原始示例比较，确认原稿完好。

## 更新已安装的项目

1. 从希望使用的源码构建新版安装包，或准备对应的独立安装包。
2. 将项目内的 `.agents/skills/applied-linguistics-research/` 整个移到项目外备份。如果改过安装后的文件，请保留备份。其他技能目录可留在原处。
3. 将新版安装包安装到同一个项目，再在 Codex 新建对话。重复安装可复核新版文件。

现有技能包与安装包不一致，或其中含有额外的 `SKILL.md` 时，安装器会停止并报告路径，便于找到需要备份的安装目录。在 macOS 访达中可按 Command + Shift + 句点显示隐藏目录。

部分稿件检查按需调用本机工具。Pandoc 可检查渲染后的 Markdown，`pdftotext` 适用于可提取文字的 PDF。涉及应用程序的操作见 [Word 与 Zotero 说明](../references/word-and-zotero.md)。
