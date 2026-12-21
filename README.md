# 建筑效果图生成器

`$architectural-render` 从 SketchUp 已保存的机位出发，在 Blender 渲染均匀阴天底图，按风格参考图编写九字段 JSON 提示词。RunningHub CLI 负责无限画布出图和本地下载。可以只做其中一步。

## 在另一台 Windows 电脑上安装

把整个包解压到普通文件夹，或者在已获授权的电脑上克隆这个私有仓库。用 Codex 打开这个文件夹，发送下面的一句话。

> 请检查当前目录里的 architectural-render，并把它安装到我的用户级 Codex skills 目录。安装后运行一次本地环境检测，列出缺少的必选项，暂不安装其他软件或出图。

也可以在解压后的根目录用 PowerShell 运行下面的脚本。它只复制工作流文件。加上 `-CheckEnvironment` 可以提前检查本机依赖，不安装第三方软件、不访问云端。

```powershell
.\install.ps1
```

手动安装时，把内层含 `SKILL.md` 的整个 `architectural-render` 文件夹复制到 `%USERPROFILE%\.codex\skills\`。如已配置 `CODEX_HOME`，使用该目录下的 `skills`。最终层级应为 `skills\architectural-render\SKILL.md`。若已有不同版本，先检查本地改动。

## 在新对话中使用

> 使用 $architectural-render，按我在 SU 中保存的机位做建筑效果图。先出 Blender 均匀阴天底图，再按我附的参考图出图，并自动下载到当前项目目录。

## 首次运行

首次实际调用时，Skill 在 Windows x64 上自动全检。以下各项均为必选。安装检测脚本随 Skill 分发，软件本体按需从官方渠道下载。

- SketchUp 与 SketchUpAPI.dll，Blender 4.3+ 与自带的 Python 和 NumPy。
- uv、Python 3.12 和 Pillow。
- RunningHub 无限画布 CLI 和 CLI 登记的 Node.js。画布操作和下载都使用 CLI。RunningHub 桌面客户端可按需安装。

缺项时会汇总安装计划，经你同意后只补装缺少的软件，每项安装后复检。Windows 管理员提示、软件许可和首次账号授权需本人操作。已有安装不完整时会提示需要修复的组件。以后启动自动快检，安装文件有变化时重新全检。在线出图前另行核实 CLI 授权。只做本地步骤时检查所有本机依赖，跳过账号请求。

需要手动检查时，可在安装后的 Skill 目录执行 `.\scripts\environment.ps1 -Full`。本地检测用 `-Offline`，同意安装缺项及相应协议后用 `-InstallMissing`。详见[检测、补装与修复说明](architectural-render/references/environment.md)。

## 出图

- 画幅由底图决定。默认全能图片 V3 图生图，比例自适应，4K，PNG，背景自动，思考深度高，首轮一张。付费生成按实际用量结算。下载会保留平台原件，必要时另存同尺寸 PNG。

## 以后更新

如果使用 Git 克隆，在仓库根目录运行下列命令。如果使用迁移包，解压新版后只运行第二条。更新前脚本会把将被替换的旧文件备份到 Codex 主目录的 `skill-backups` 中，其他文件保持原样。

```powershell
git pull --ff-only
.\install.ps1 -Update
```

仓库与安装目录各自独立，更新仓库后需要在每台电脑重新安装新版。新开 Codex 对话使用更新后的 Skill。

本包仅包含通用工作流。请把项目模型、相机数据、底图、参考图、成图、生成任务记录和账号凭据保留在仓库之外。
