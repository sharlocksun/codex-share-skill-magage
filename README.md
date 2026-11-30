# Codex Skill 管理器

Windows x64 便携版。复制整个文件夹后，双击 **CodexSkillManager.exe**。请保留 EXE 旁的 `_internal` 目录；它随包提供运行环境，无需安装 Python 或原控制台。程序直接扫描运行它的电脑。

首次打开是 **个人 skill** 视图。用顶部标签切换到 **官方 skill** 或 **全部 skill**：

| 视图 | 扫描范围 |
| --- | --- |
| 个人 skill | `<Codex 目录>/skills` 与当前用户的 `~/.agents/skills` |
| 官方 skill | `<Codex 目录>/skills/.system` 与 `<Codex 目录>/plugins/cache`，包括插件自带 Skill |
| 全部 skill | 以上两类的并集 |

Codex 目录优先读取环境变量 `CODEX_HOME`，未设置时使用当前用户的 `~/.codex`。如果需要查看其他目录，在 PowerShell 中从本文件夹运行：

```powershell
.\CodexSkillManager.exe --codex-home "D:\我的 Codex"
```

可以搜索 Skill、查看描述和路径、打开目录、整理分组和批量启停。相同名称按完整路径区分。个人目录里的分类子文件夹也会扫描；链接指向的 Skill 只显示，不会被启停或删除。无效目录或无法读取的路径会跳过，并在状态栏提示。启停通过 Codex 原生 `config.toml` 的 Skill 规则写入，支持按名称和文件路径读取状态；重启 Codex 后生效。如果还没有配置文件，会在首次启停时创建。

批量删除时，勾选表格左侧的复选框，再点「删除已勾选」。确认窗口会列出这次删除的每个目录，包括切换搜索或分类后仍保留的勾选项。只能删除个人 Skill。删除组内的 Skill 会清理该项的分组记录，保留分组和其他成员。分组配置保存在 Codex 目录的 `.skill-manager-groups.json` 中；便携版不会新建 REA 自动组，但会识别已保存的规则和排除记录。

源码在 `src`。使用带 Tkinter 的 Python 3.11 或更新版本，先运行 `python -m pip install -r src/requirements.txt`，再用 `python src/app.py` 启动，或用 `python -B -m unittest discover -s src` 运行测试。重新生成 EXE 时，在已装 PyInstaller 的 Windows x64 环境运行：

```powershell
python -m PyInstaller --noconfirm --windowed --onedir --noupx --exclude-module yaml._yaml --icon src/app_icon.ico --name CodexSkillManager src/app.py
```

生成的程序和运行环境在 `dist/CodexSkillManager`。

独立版源自原项目的 Skill 管理模块，沿用 [MIT 许可](LICENSE)。打包依赖的许可文本见 `licenses`，包括 [Tcl](https://github.com/tcltk/tcl/blob/core-8-6-15/license.terms) 和 [Tk](https://github.com/tcltk/tk/blob/core-8-6-15/license.terms)。
