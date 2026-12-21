# 建筑效果图生成器

`$architectural-render` 从 SketchUp 已保存的机位出发，在 Blender 渲染均匀阴天底图，按风格参考图编写九字段 JSON 提示词。RunningHub CLI 负责无限画布出图和本地下载。可以只做其中一步。

## 在另一台 Windows 电脑上安装

把整个包解压到普通文件夹，或者在已获授权的电脑上克隆这个私有仓库。用 Codex 打开这个文件夹，发送下面的一句话。

> 请检查当前目录里的 architectural-render，并把它安装到我的用户级 Codex skills 目录。检查本机 SketchUp、Blender、uv 和 RunningHub CLI 的可用性。只检查安装，不上传素材、不提交出图。

也可以在解压后的根目录用 PowerShell 运行下面的脚本。它只复制本包内列出的 10 个 Skill 文件，不安装第三方软件，也不连接远程服务。

```powershell
.\install.ps1
```

手动安装时，把内层含 `SKILL.md` 的整个 `architectural-render` 文件夹复制到 `%USERPROFILE%\.codex\skills\`。如已配置 `CODEX_HOME`，使用该目录下的 `skills`。最终层级应为 `skills\architectural-render\SKILL.md`。若已有不同版本，先检查本地改动。

## 在新对话中使用

> 使用 $architectural-render，按我在 SU 中保存的机位做建筑效果图。先出 Blender 均匀阴天底图，再按我附的参考图出图，并自动下载到当前项目目录。

- 完整流程适用于 Windows x64。读取 SKP 需要兼容的 SketchUp 和 `SketchUpAPI.dll`，渲染使用 Blender 及其自带的 Python 和 NumPy。
- 提示词校验与 RunningHub 步骤使用 uv、Python 3.12 和 Pillow。首次运行可能需要联网获取运行环境。使用已有底图时可以跳过 SU 导入和 Blender 渲染。
- 每台电脑分别安装并登录 RunningHub 官方 CLI。先用 `rhtvcli --version` 检查。默认安装位置为 `%USERPROFILE%\.runninghub-canvas\bin\rhtvcli.cmd`。只写提示词或做本地底图时无需登录。
- 画幅由底图决定。默认全能图片 V3 图生图，比例自适应，4K，PNG，背景自动，思考深度高，首轮一张。付费生成按实际用量结算。下载会保留平台原件，必要时另存同尺寸 PNG。

## 以后更新

如果使用 Git 克隆，在仓库根目录运行下列命令。如果使用迁移包，解压新版后只运行第二条。更新前脚本会把将被替换的旧文件备份到 Codex 主目录的 `skill-backups` 中，其他文件保持原样。

```powershell
git pull --ff-only
.\install.ps1 -Update
```

仓库与安装目录各自独立，更新仓库后需要在每台电脑重新安装新版。新开 Codex 对话使用更新后的 Skill。

本包仅包含通用工作流。请把项目模型、相机数据、底图、参考图、成图、生成任务记录和账号凭据保留在仓库之外。
