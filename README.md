# 建筑效果图生成器-wangyu

**[下载体块版 V1.0 和共用工具 2.7.1（ZIP）](https://github.com/wy277103448-wq/architectural-render-wangyu/releases/download/massing-v1.0.0/Wangyu-Massing-V1.0.0.zip)**　[体块版说明](wangyu-massing-design/SKILL.md)

体块版适合白模和半精模。它沿用 SU 机位、建筑体量与已知层数，按参考图重新组织立面、材质和光影。精模版适合立面已经确定的项目。两者共用底图制作、RunningHub 和 GIMP 工具。

解压后在含 `install-massing.ps1` 的文件夹中打开 PowerShell，运行 `.\install-massing.ps1 -Update`。脚本安装体块版，按需安装或更新共用工具。安装不会上传图片或发起付费任务。新建 Codex 对话并附上 SKP 或底图和一张参考图，首次可先试以下指令。

```text
用 $wangyu-massing-design 体块版，保留已有入口和窗洞，按参考图设计立面。
只看底图和提示词，暂不上传或出图。
```

首次使用需要准备本机依赖并在本机授权 RunningHub，详见[环境检查](architectural-render-wangyu-v2/references/environment.md)。明确要求出图时，体块版默认通过 RunningHub 个人账户生成一张 4K 图片，按实际用量计费。

**[Wangyu V2.7.2 · 安装与使用](docs/wangyu-v2.md)**　[精模版技能目录](architectural-render-wangyu-v2/SKILL.md)　[原版技能目录](architectural-render-wangyu/SKILL.md)

**[下载 Skill V2.7.2（ZIP）](https://github.com/wy277103448-wq/architectural-render-wangyu/releases/download/v2.7.2/Wangyu-V2.7.2.zip)**　[下载 SketchUp 画幅助手 2.1.0（RBZ）](https://github.com/wy277103448-wq/architectural-render-wangyu/releases/download/v2.7.2/WangyuSafeFrame-2.1.0.rbz)　[版本说明](https://github.com/wy277103448-wq/architectural-render-wangyu/releases/tag/v2.7.2)

**精模版 V2.7.2** 默认用 RunningHub **全能图片 V3 经济版**，也可指定[贞贞 Seedance MCP](architectural-render-wangyu-v2/references/zhenzhen-mcp.md) 的 Nano Banana 3 低价版。

- **改稿**　同一机位优先复用原底图和参考图，只改 HyLan v2.4 九字段提示词中的相关内容。外围空地用疏密有致的植物表达，已有建筑体块保持原位。
- **可选后期**　需要[按参考图分区精修](architectural-render-wangyu-v2/references/optional.md#按参考图分区精修)时，直接说“用 GIMP 精修”。也可以只调整已有成图的指定区域。常规出图默认关闭精修。

**费用**　明确要求出图后，V2 默认通过 RunningHub 个人账户直接生成 1 张 4K 图，按实际用量计费。需要先看价格时请说“只报价，暂不生成”。贞贞 MCP 在提交前估价，按预算和平台要求确认。下方原版指南的报价确认步骤仅适用于原版。

| 版本 | 在仓库根目录安装 | 新对话中调用 |
| --- | --- | --- |
| 体块版和共用工具 | `.\install-massing.ps1 -Update` | `$wangyu-massing-design` |
| V2 | `.\install-v2.ps1 -CheckEnvironment` | `$architectural-render-wangyu-v2` |
| 原版 | `.\install.ps1 -CheckEnvironment` | `$architectural-render-wangyu` |

**更新已有 V2**　解压新版 ZIP，在安装脚本所在文件夹运行 `.\install-v2.ps1 -Update`，再新建 Codex 对话。已安装画幅助手 2.1.0 的用户无需重装插件。

**V2 四图交付**　每张效果图的「最终交付」目录按顺序集中存放三联对比、最终成图、材质颜色通道和 Base 底图。后两张图自动匹配成图的像素尺寸，方便在 Photoshop 中叠放。修订成图后可[在本地重新整理](architectural-render-wangyu-v2/references/verify.md)。无参考图时自动使用双联对比。

**V2 随附 [Wangyu 画幅助手 2.1.0](architectural-render-wangyu-v2/extras/WangyuSafeFrame_安装说明.md)**。在 SketchUp 扩展程序管理器中安装或更新 [RBZ 安装包](architectural-render-wangyu-v2/extras/WangyuSafeFrame.rbz) 后重启。新工具栏可直接切换 8 种画幅，支持自定义比例。两点透视默认锁定构图，切换比例保留平移和缩放。

## 原版使用指南

**给 Codex 一个 SketchUp 模型和一张风格参考图，沿用已保存的机位生成建筑效果图。**

`$architectural-render-wangyu` 是面向建筑设计师的 Windows x64 工作流。Blender 先把 SU 模型渲染成底图，Codex 对照底图和参考图写出提示词。经授权后，RunningHub 接收两张图和提示词，确认费用后生成效果图，并下载到本地。

![建筑模型生成底图，参考图提供风格，两路汇合生成提示词，再由 RunningHub 出图](docs/workflow.png)

[查看高清流程图](docs/workflow.png) · [矢量图](docs/workflow.svg) · [Mermaid 源码](docs/workflow.md)

[开始安装](#install) · [第一次出图](#first) · [常用指令](#recipes) · [工作原理](#logic) · [结果与恢复](#results) · [排查问题](#faq)

## 先看一次完整的操作

假设你做了一个展厅，已经在 SU 里保存了名为「主入口」的场景。把 `展厅.skp` 和 `傍晚参考.jpg` 放进同一个项目文件夹，在 Codex 中打开该文件夹，发送下面的指令。

```text
使用 $architectural-render-wangyu 处理“展厅.skp”，沿用“主入口”场景。
用“傍晚参考.jpg”作为风格参考，保留原来的退台、入口和窗格。
先给我看底图小样，暂不上传，也不提交生成。
```

核对小样后，如果有权将两张图片用于云端生成，就可以继续。

```text
小样确认。制作正式底图和九字段提示词。
允许本次向 RunningHub 上传底图和风格参考图，默认生成 1 张。
请核对连线、模型、账户和预估费用，等我确认后再提交。
```

看完报价，决定是否继续。认可本次费用时可回复「同意这次报价，生成一张，完成后下载到本地，并核对楼层、窗格和入口」。只想做本地底图，可以在第一步结束。

> **关于费用和项目资料**
> 生成使用你自己的 RunningHub 账户和可用额度。环境安装、素材上传、付费生成分别确认。准备报价时，云端画布已接收获准上传的图像和提示词内容。SKP、Blender 工程及原始 JSON 文件保留在本地。涉及保密项目时，先核对委托要求与所用服务的数据处理规则。

<a id="install"></a>
## 1. 安装与检测

### 1.1 安装或更新 Skill

在 GitHub 仓库页面选择 **Code → Download ZIP**，将压缩包解压到普通文件夹。也可以通过 Git 克隆仓库。进入包含 [install.ps1](install.ps1) 的仓库根目录。

#### 在 Codex 里安装

打开解压后的仓库文件夹，发送下面的指令。

```text
请检查当前仓库的 architectural-render-wangyu，使用仓库根目录的 install.ps1 安装到用户级 Codex skills 目录。
如果检测到本工作流旧版，请备份并更新。运行离线检查，报告本机缺少的依赖，暂不安装其他软件、不上传、不出图。
```

#### 在 PowerShell 里安装

首次安装运行下面的命令。`-CheckEnvironment` 会在安装完成后执行本地检查。只想复制 Skill 时可省略此选项。

```powershell
.\install.ps1 -CheckEnvironment
```

#### 从旧版升级

如果之前装过 `architectural-render` 或需要更新现有版本，请在新版仓库根目录执行以下命令。用 Git 克隆的用户先运行 `git pull --ff-only`。使用下载包的用户只需解压新版。

```powershell
.\install.ps1 -Update -CheckEnvironment
```

如果只安装了旧版，`-Update` 会把它改为 `architectural-render-wangyu`，先将即将被替换的文件备份到 Codex 主目录下的 `skill-backups`，再更新受管理的文件。若新旧目录同时存在，请先核对各自内容，脚本只会更新同名新版。每台安装过旧版的电脑都需更新一次。

安装脚本只复制运行需要的文件。默认位置为 `%USERPROFILE%\.codex\skills\architectural-render-wangyu`。如果设置了 `CODEX_HOME`，则使用其下的 `skills` 目录。也可以手动复制仓库内层包含 [SKILL.md](architectural-render-wangyu/SKILL.md) 的整个 `architectural-render-wangyu` 文件夹。

在新的 Codex 对话里输入 `$architectural-render-wangyu`，或查找「建筑效果图生成器-wangyu」。如尚未识别，可重启 Codex。详细用法见 [Codex 技能说明](https://developers.openai.com/codex/skills/)。

### 1.2 检查依赖

| 组件 | 用途 | 本包的要求 |
| --- | --- | --- |
| Windows 与 PowerShell | 执行环境检查、协调整套流程 | Windows x64，64 位 PowerShell 5.1 或 7 |
| SketchUp 与 SketchUpAPI.dll | 读取模型和相机 | 同目录的匹配版本，能够读取目标 SKP |
| Blender | Cycles 渲染，保存可编辑的底图工程 | 4.3 或以上，配套 Python 与 NumPy |
| uv、Python、Pillow | 校验提示词，检查图片和转存 PNG | 脚本使用 Python 3.12 |
| RunningHub 无限画布 CLI | 连接画布、报价、提交和下载 | `rhtvcli` 及其登记的 Node.js 运行时 |
| RunningHub 桌面端 | 可视化查看画布 | 可选，命令行独立执行出图 |

可直接让 Codex 处理检查。

```text
使用 $architectural-render-wangyu，只做离线环境检查。
列出缺项和检测到的程序路径，不安装软件、不登录、不上传。
```

也可手动运行。在新的 PowerShell 窗口里，先设置目录再执行。

```powershell
$codex = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skill = Join-Path $codex 'skills\architectural-render-wangyu'
$check = Join-Path $skill 'scripts\environment.ps1'
$report = & $check -Offline -PassThru
$report | Select-Object mode, localReady, account, ready, plan, attention
$report.checks
```

- 离线检查以 `localReady` 为准。`account = not-checked` 和 `ready = False` 表示尚未核对在线账户。离线模式仍检查 CLI 和 Node.js 是否安装。
- `plan` 列出可补装项。`attention` 指向位置或兼容性问题。先确认自定义路径，避免重复安装。
- 已同意补装软件及相关安装协议时，在同一窗口运行 `& $check -InstallMissing`。该操作会下载所需依赖，可能触发管理员确认，完成后会重新检查。不要与 `-Offline` 同时使用。
- 安装细节、程序来源、路径变量和各项错误码见 [Windows 环境指南](architectural-render-wangyu/references/environment.md)。

### 1.3 连接 RunningHub

在线生成前，在同一个 PowerShell 窗口检查账户状态。

```powershell
$report = & $check -PassThru
$report | Select-Object localReady, account, ready
```

当本机检查通过、网络正常且 CLI 提示未登录时，运行 `& $report.paths.CLI login`，在官方页面自行授权。回到终端，再运行 `$report = & $check -PassThru`，确认 `$report.ready` 为 `True`。无需把令牌、授权链接或账户截图发给别人。

<a id="first"></a>
## 2. 第一次出图前，先检查这三件事

1. **确定机位。** 在 SU 里保存当前视角，或给场景起一个明确的名字。指定名称时读取对应相机，未指定时读取模型保存时的当前相机。普通透视和平行投影最容易核对。
2. **挑选风格参考。** 观察你真正想借用的两三个特点。比如低角度暖光、偏冷的玻璃反射、树荫下仍能看清的入口。参考建筑无需和你的模型长得一样。
3. **把项目放在技能目录以外。** 原模型、参考图和交付结果都归项目所有。模型较多时直接写文件名。画幅有要求时在指令里告诉 Codex，让 Blender 先处理裁切。

```text
展厅方案/
├── 展厅.skp
├── 傍晚参考.jpg
└── 出图/                 每次尝试按版本分目录
```

首次操作可复制本文开头的指令。检查小样时，先看屋顶有无切掉、透视是否一致，再看首层入口是否被遮挡、玻璃和实体墙能否区分。小样不合适时，先修正底图，再进入生成阶段。

<a id="recipes"></a>
## 3. 六种常用指令

### 只渲染底图

```text
使用 $architectural-render-wangyu，读取当前文件夹的展厅.skp。
用“沿街视角”场景，只做本地小样和正式阴天底图，保留 .blend。
不向 RunningHub 上传素材，不生成效果图。
```

### 已经有底图

```text
使用 $architectural-render-wangyu。底图用 base.png，参考图用 style.jpg。
跳过 SU 导入和 Blender 渲染，先给我九字段提示词，不上传。
```

### 同一机位换风格

```text
使用 $architectural-render-wangyu，复用上一次确认的 base.png。
改用雨后参考.jpg，突出湿润铺地和入口暖光。保留原版，另存新分支。
先展示新提示词，不提交生成。
```

### 没有风格参考图

```text
使用 $architectural-render-wangyu，只用我指定的 base.png。
气氛是晴天清晨，阳光从左侧进入，玻璃反射偏冷，屋檐下保留暗部细节。
按单图模式写提示词，只给我本地 JSON。
```

### 继续未完成的任务

```text
使用 $architectural-render-wangyu，找到本项目中含 request.json 的那一次任务。
核实目录后用 resume 查询并下载原结果，不重新提交。
```

### 取回已有画布结果

```text
使用 $architectural-render-wangyu，只下载指定画布与已完成节点的原始结果。
画布 ID 和节点 ID 由我提供。请保存到新的下载目录，不建节点、不生成。
```

<a id="logic"></a>
## 4. 底层逻辑

### 为什么先做一张均匀阴天底图

拿同一个入口做两版气氛。如果底图已带有很强的西晒、长阴影和高光，再要求模型表现均匀阴天，两个光照条件就会互相干扰。这里先让 Blender 表达墙体、转角、玻璃和接触阴影，最终的天气与时间交给风格描述。换风格时，只要机位、模型版本和材质没变，就能复用底图。

| 输入 | 影响哪些内容 | 怎么检查 |
| --- | --- | --- |
| 图 1，底图 | 机位、透视、构图、建筑轮廓和空间关系 | 对照原模型看层数、柱网、窗格与屋顶 |
| 图 2，参考图 | 天气、材质质感、光影与色调 | 观察受光面、玻璃反射和阴影层次 |
| 九字段提示词 | 说明怎样把参考图的表现应用到当前建筑 | 逐项核对是否写进了参考项目独有的构件 |

举个例子，参考图是一栋红砖楼，原方案是浅色石材。可以借用红砖楼檐下的暖色反光，同时明确要求保留浅色石材和原窗格。参考图里独有的拱门就不应该写进描述。

### 每一步究竟由谁完成

[SKILL.md](architectural-render-wangyu/SKILL.md) 负责告诉 Codex 先做什么、何时停下来核对、出了问题从哪里继续。Codex 要看图、理解设计要求，并判断生成结果是否符合要求。程序负责读模型、渲染、校验和传输。最终的效果图由云端图生图模型生成。

| 阶段 | 执行者 | 能看到的中间结果 |
| --- | --- | --- |
| 环境检查 | [environment.ps1](architectural-render-wangyu/scripts/environment.ps1) | 依赖检查报告、程序路径和账号状态 |
| 读取模型 | [export_skp.py](architectural-render-wangyu/scripts/export_skp.py) 调用 SketchUp API | 几何、材质与 `cameras.json` 中的相机数据 |
| 生成底图 | [render_base.py](architectural-render-wangyu/scripts/render_base.py) 运行在 Blender 内 | 小样、正式底图、可编辑的工程与视角记录 |
| 描述风格 | Codex 对照两张图，遵循[提示词规范](architectural-render-wangyu/references/prompt.md) | 当前项目专用的九字段 JSON |
| 校验输入 | [prepare_node.py](architectural-render-wangyu/scripts/prepare_node.py) | 检查缺项、重复、空值与常见画幅参数，组织节点输入 |
| 提交与追踪 | [rhtv.py](architectural-render-wangyu/scripts/rhtv.py) 通过 CLI 连接 RunningHub | 节点配置、报价、请求号、任务号 |
| 下载与复核 | [rh_download.py](architectural-render-wangyu/scripts/rh_download.py) 处理文件，Codex 和设计师检查画面 | 原始文件、PNG 和下载回执 |

**只想换个傍晚的光，哪些步骤可以省？** 如果建筑、机位和底图材质都没有变，就从已确认的 `base.png` 开始。用新的参考图重写光线和色调，核对新报价。已经完成的任务若只是缺少本地文件，则直接取回已有结果。

### 九个字段分别写什么

| 字段 | 说明 |
| --- | --- |
| `structure_control` | 图 1 中要保留的相机、轮廓、位置和边界 |
| `weather` | 云量、通透度、地面干湿 |
| `atmosphere` | 视觉焦点、配景、人的尺度和空间氛围 |
| `sky_color` | 天空明度、色彩和反射 |
| `time_period` | 时段、太阳高度、自然光与人工光的关系 |
| `image_quality` | 材质细节、近远景层次、建筑摄影质感 |
| `overall_tone` | 整体色调、反差、最亮和最暗的位置 |
| `light_type` | 主光方向和补光方式 |
| `light_effect` | 光照落在玻璃、石材、金属和铺地上的具体效果 |

[完整 JSON 示例](examples/daylight.json) 描述的是虚构的三层展厅。换项目时按实际建筑重写。双图用 `@Image 1` 和 `@Image 2`，单图删去对第二张图的指代。九项必须齐全、唯一、内容非空。画幅和分辨率由底图与生成参数管理，写入描述可能导致校验失败。

可以在解压后的仓库根目录运行以下命令，只检查示例格式。已配置好 Python 3.12 的用户可直接使用本机 Python。

```powershell
python .\architectural-render-wangyu\scripts\prepare_node.py .\examples\daylight.json
```

期望输出 `OK: 9 fields`。这一步只检查 JSON 和部分写法，不验证画面是否正确。

### 哪一步产生费用

1. **本地准备。** 核对底图和提示词。只做本地步骤时可以到此结束。
2. **允许上传后。** 上传已确认的图片，配置提示词，在画布上核对模型、张数、账户和预估费用。
3. **确认本次费用后。** 复核参数与报价，记录请求号并提交一次。中断时查回原任务，避免重复生成。

默认使用 RunningHub 无限画布的全能图片 V3 图生图，首轮 1 张，画幅自适应，目标 4K、PNG，背景自动，思考深度高。实际可用性与费用以当次画布返回为准。`prepare` 会配置云端节点并获取预估费用，`run` 才会提交生成。已存在请求号时先查原任务。

<a id="results"></a>
## 5. 结果保存在哪里

通常保存在项目出图目录中。不同操作会产生其中一部分文件。可直接指定输出文件夹。

| 文件 | 用途 |
| --- | --- |
| `preview/preview.png` | 快速核对机位、遮挡和模型完整性 |
| `final/base.png` | 作为图 1 使用的正式底图 |
| `final/base.blend`、`final/view.json` | 可继续调整的 Blender 工程和相机记录 |
| 单独保存的提示词 JSON | 复盘、换风格、核对九个字段 |
| `RunningHub_…/quote.json` | 核对费用、账户和生成数量 |
| `RunningHub_…/request.json`、`task.json` | 请求号与受理后的任务号，用于中断恢复 |
| `RunningHub_…/成图/result-01.*` | 原始成图。若原件为其他支持的图片格式，会另存同尺寸 PNG |
| `RunningHub_…/download.json` | 下载回执，包含本地路径、尺寸、文件格式等 |

提交后网络中断，请保留**整次任务目录**。`resume` 会查询原任务。云端已经完成而本地缺图时，优先用 `download` 取回原结果。不要因为下载超时再次生成。转存 PNG 不会增加图像细节，最终尺寸以下载文件实测为准。

<a id="faq"></a>
## 6. 常见问题

**装了 SketchUp，为什么还显示缺失？**
先核对 `SketchUp.exe` 所在目录和同目录的 `SketchUpAPI.dll`。检测脚本也支持版本目录下多一层 `SketchUp` 的布局。自定义安装可在当前 PowerShell 会话指定实际可执行文件，再做完整离线检查。下面的路径仅为示例。

```powershell
$env:ARCH_RENDER_SKETCHUP = 'C:\Program Files\SketchUp\SketchUp 2025\SketchUp\SketchUp.exe'
$codex = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skill = Join-Path $codex 'skills\architectural-render-wangyu'
& (Join-Path $skill 'scripts\environment.ps1') -Full -Offline
```

**为什么场景里的剖切或隐藏图层没有复现？**
按名称选择场景时读取的是该场景的相机。模型几何来自文件当前可见内容。独立标签开关、场景样式、剖切和双点透视可能有差异，先用 SU 原生视图核对，必要时提供已确认的底图。

**能保证 AI 不改门窗和层数吗？**
不能。底图和提示词可以约束几何关系，仍需逐项核对。尤其要检查入口、栏杆、楼板、窗格和檐口。生成结果适合方案表达，正式设计以图纸和模型为准。

**没有 RunningHub 账号能试什么？**
可以阅读工作流、校验 JSON，或在依赖齐备时只渲染本地底图。CLI 账户授权在使用云端出图时检查。离线环境检测只跳过 RunningHub 账号请求，使用 Codex 时仍应遵守所选服务的数据处理要求。

**遇到报错怎么反馈？**
记录出错步骤、错误码和组件版本，分享前隐去客户名称、项目图纸、个人路径、画布和任务标识、账户信息及授权链接。不要把项目目录、令牌或完整日志上传到公开仓库。

## 7. 深入阅读

| 入口 | 内容 |
| --- | --- |
| [SKILL.md](architectural-render-wangyu/SKILL.md) | Codex 执行工作流时遵守的顺序与边界 |
| [环境检测](architectural-render-wangyu/references/environment.md) | Windows 安装、版本和路径 |
| [Blender 底图](architectural-render-wangyu/references/blender.md) | 相机、HDRI、样图、材质修正和正式输出 |
| [提示词规范](architectural-render-wangyu/references/prompt.md) | 各字段的编写和校验规则 |
| [RunningHub 操作](architectural-render-wangyu/references/runninghub.md) | 画布、连线、报价、提交、恢复和下载 |
| [端到端检查表](docs/checklist.md) | 演示前准备、出图检查和失败恢复 |

本仓库只包含技能代码、文档和通用示例。第三方软件许可和服务费用由各自提供方管理。
