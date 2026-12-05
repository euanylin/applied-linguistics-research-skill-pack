# 在 Codex 项目中安装

[English](INSTALL.md) | 简体中文

当前单文件安装包 `applied-linguistics-skills.pyz` 包含 13 个技能、27 份共享规则、12 个 Python 辅助脚本、4 份期刊档案，以及配套的契约和分类表。使用 Python 3.10 或更高版本即可离线安装。稿件、论文全文、测试案例和历次运行输出均留在包外。

## 使用安装包

在存放工作稿件的项目目录打开终端，把下面的路径换成安装包的实际位置。

```sh
python3 "/安装包所在目录/applied-linguistics-skills.pyz" --project .
```

安装器逐项校验文件，将完整技能包写入该项目的 `.agents/skills/applied-linguistics-research/`。再次运行同一安装包时会复核已安装文件。遇到有差异的旧版或本地修改时，安装器会停止并指出有差异的文件。 包内有额外的 `SKILL.md` 时，安装器也会指出它的路径。如果那是旧技能留下的目录，把该目录移到项目外备份后即可重试。个人笔记和独立安装的其他项目技能可留在原处。

在这个项目里新开一次 Codex 对话。若目录中有稿件和出勤记录，可以直接发出下面的请求。

> 用 attendance.txt 核对 draft.md，只纠正 Results 中上午和下午的人数。另存完整英文建议稿，给我证据和差异，保留原稿。

在返回的运行目录中，`candidate.md` 是完整建议稿，`changes.diff` 显示具体改动，`evidence-ledger.jsonl` 定位到记录原文，`finalized.json` 保存校验值。每次稿件任务使用独立目录。

## 把教师包用于自己的稿件

解压教师包，在含有 `先读我.md` 的文件夹打开终端。把引号内的示例项目路径换成已有稿件文件夹的完整路径，保留引号。

```sh
python3 "试用与源码/applied-linguistics-skills.pyz" --project "/你的稿件项目路径"
```

看到 `Installed:` 或 `Already installed:` 后，在 Codex 中打开自己的稿件文件夹，新建对话。请求里写明实际文件名，例如「请检查《课堂观察.md》的作者署名和致谢，把可能影响匿名送审的位置列出来，保留原稿。」

## 更新已安装的项目

1. 在项目外新建一个空的备份文件夹。在稿件项目中找到 `.agents/skills/applied-linguistics-research/`。macOS 访达可按 `Command + Shift + .` 显示隐藏文件夹。
2. 将整个 `applied-linguistics-research` 文件夹移入备份，确认它已移出原位置。稿件、历次运行目录和其他技能均留在原处。旧技能中的本地修改也会随目录备份。
3. 从新版教师包重新执行上面的安装命令，项目路径仍指向原稿件文件夹。首次应显示 `Installed:`，再运行一次应显示 `Already installed:`。在该项目中新开 Codex 对话即可使用新版。

## 从源码构建

在源码根目录构建并核对独立安装包。

```sh
python3 scripts/build_skill_pack.py
python3 tests/verify_package.py --archive outputs/distribution/applied-linguistics-skills.pyz
```

再按上面的安装步骤，将生成的安装包用于稿件项目。若维护工作区同时保存教师包和验收归档，可用 `python3 scripts/build_skill_pack.py --refresh-teacher` 更新现有教师包，再运行 `python3 tests/verify_package.py` 校验两份安装器、教师包和验收记录。

## 已验证范围

在含合成稿件和已封存文献综合结果的旧项目中，按上述步骤更新后，74 个新版文件都与安装包吻合。稿件、历史结果和另一个项目技能逐字节相同，项目外备份也保留了旧技能里的本地修改。

在 macOS 空白 Git 项目中，Codex 0.157.1 识别并启用了全部 9 个项目技能。新的 CLI 会话收到上述请求的英文版本，没有指定技能名，自行加载了安装后的结构编辑技能并封存建议稿。上午人数纠正为 12，下午为 18，总数 30 和其余文字均保留。任务结束后，55 个运行文件均与安装包吻合。

安装器只向指定项目写入文件。Codex 打开新项目时可能自行记录项目信任设置。本次 CLI 实测产生了一条临时项目信任记录，撤回该条目后，全局配置与测试前逐字节相同。其他操作系统和宿主尚待验证。

后续验收在安装后的项目中覆盖了更多任务、公开审稿记录对照和原稿保护。
