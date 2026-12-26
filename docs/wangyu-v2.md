# 建筑效果图生成器 · Wangyu V2.7.2

RunningHub 无限画布新任务默认使用**全能图片 V3 经济版**，GIMP 分区精修可选。原版 `$architectural-render-wangyu` 与新版 `$architectural-render-wangyu-v2` 可以并存。

## 安装

下载并解压 [Wangyu-V2.7.2.zip](https://github.com/wy277103448-wq/architectural-render-wangyu/releases/download/v2.7.2/Wangyu-V2.7.2.zip)，或克隆仓库。在含有 [install-v2.ps1](../install-v2.ps1) 的目录打开 PowerShell。以下命令仅安装 V2 并进行本地检测，不安装其他程序或注册 SketchUp 扩展。

```powershell
.\install-v2.ps1 -CheckEnvironment
```

再次安装相同内容会跳过复制。更新 V2 可执行 `.\install-v2.ps1 -Update -CheckEnvironment`，改动的同名文件先备份到 Codex 的 `skill-backups`。原版仍使用 `install.ps1`。

在 Windows x64 上制作 SU 底图需要 SketchUp 及 API、Blender、uv、Python 和 Pillow。使用 RunningHub 无限画布需安装并授权签名 CLI，桌面客户端可选。只用贞贞 MCP 或本地 GIMP 精修时无需登录 RunningHub。详见[依赖与检测](../architectural-render-wangyu-v2/references/environment.md)。

安装后新建 Codex 对话。如需手动复制，保留 [architectural-render-wangyu-v2](../architectural-render-wangyu-v2) 整个子目录，包括 assets、scripts、references、agents 和 extras。

## 可选安装 Wangyu 画幅助手 2.1.0

在 SketchUp 的扩展程序管理器中选择 [WangyuSafeFrame.rbz](../architectural-render-wangyu-v2/extras/WangyuSafeFrame.rbz)。更新 V2 只会更新随附的安装包。已安装早期版的电脑也需要在 SketchUp 中更新扩展并重启。新版在 Windows 上提供独立工具栏，关闭后可从 **扩展程序 → Wangyu 画幅助手 → 显示工具栏** 找回。

打开 **扩展程序 → Wangyu 画幅助手 → 锁定构图（遮罩预览）**。在两点透视下默认勾选，切换横幅、竖幅或自定义比例时，遮罩在现有画面内居中变化。普通透视下可以手动开启。

可切换九宫格、十字线、组合辅助线，按框导出 PNG/JPG。执行「更新选中场景相机与安全框」并保存 SKP，再按场景名出图。详见[安装与使用说明](../architectural-render-wangyu-v2/extras/WangyuSafeFrame_安装说明.md)。

## 先在本地试一次

把模型和参考图放进项目文件夹，改用自己的文件名和实际场景。

```text
使用 $architectural-render-wangyu-v2，读取“办公楼.skp”当前保存的相机。
画幅 4:3，先给我看室外底图小样、材质分色图，暂不上传和付费生成。
```

若 SU 已保存其他固定比例，先核对原生安全框。脚本只读取磁盘上已保存的模型和相机。

```text
小样通过，按原机位渲染正式底图，保留主楼层数、裙房入口和道路。
用“日景.jpg”作风格参考。允许把这两张图片和提示词送入 RunningHub 无限画布。
请用全能图片 V3 经济版生成一张 4K 图，完成四图交付。
```

RunningHub 默认用个人账户生成一张，自适应画幅、4K、PNG、自动背景、思考深度高，按实际用量计费。只想看价格时说“只报价，暂不生成”，流程会停在 `prepare --quote`。普通版已受理的任务可在原目录用 `resume` 继续查询、下载。升级不会重新提交这些任务。

如需使用[贞贞 Seedance MCP](../architectural-render-wangyu-v2/references/zhenzhen-mcp.md)，请明确指定“贞贞 Nano Banana 3 低价版”。技能使用已授权的 `seedance` 连接，默认自动画幅、4K、单张。先按底图、参考图的顺序准备素材，再用实际输入估价，遵守预算和平台确认要求。平台不可用时不会自动换用其他服务。

## 出图与改稿

提示词采用 HyLan v2.4 的室内外模板和九字段校验。室外锁定建筑规划、形态、体量、机位与材质。周边已有体块保留原位和高度，空地只安排乔木群、灌丛、地被和留白草地，保留道路、水面及出入口。参考图中的城市楼群不会作为补楼依据。室内保留空间框架、硬装与主要家具，允许调整绿植和生活细节。

同机位反馈默认复用原底图和参考图，修改相关提示词并另存。调整氛围、材质观感或植物疏密时无需重跑 Blender。换机位或改建筑时先查找匹配的底图，缺少时才补做。仅反馈不提交生成。

```text
沿用上一版的原始底图和参考图，增强玻璃反射，林缘再疏一些。
只给我看修订后的提示词，暂不出图。
```

成图交给你判断。默认只检查文件、实际格式、像素和交付尺寸，保留四图。不自动审图、精修或重出。可以单独提出“把已有图和底图叠起来检查首层入口”或“看这张图的光影有什么问题”，都不会追加生成。

## 找到最终交付文件

常规出图后直接打开本次工作目录下的 **最终交付**。每个文件夹中只有以下四张图。

1. `01_三联对比.jpg`，从左到右是 Base 底图、参考图和最终成图。无参考图时改为双联对比。
2. `02_最终成图.png`，保留成图实际尺寸。
3. `03_材质颜色通道.png`，用最近邻缩放，避免材质 ID 之间出现混色。
4. `04_Base底图.png`，用 Lanczos 缩放对应的正式底图。

**Photoshop 叠图**　将 02、03、04 作为图层载入同一文档。三张 PNG 的像素宽高都按最终成图输出，成图有 PPI 标记时一并同步。若原始底图与成图宽高比不同，辅助图等比居中，空白处透明。请核对实际轮廓，尤其是生成时调整过的区域。原始底图与分色通道仍保存在工作目录中。

多张结果分存到 `最终交付_01`、`最终交付_02` 等文件夹。修图后可[离线重建对比与交付](../architectural-render-wangyu-v2/references/verify.md)，旧版保留。原件和回执仍在各自的工作目录中。

## 功能与边界

| 需求 | V2 的处理 |
| --- | --- |
| 同一模型只改了相机 | 核对 V2 缓存来源后更新相机。有几何、材质或图层改动时重新导出。 |
| 两点透视 | 从 SU 读取移轴和缩放。参数缺失时中止，有效参数仍要与 SU 原生视图核对。 |
| 建筑硬边和曲面 | 默认平直着色，曲面可按角度平滑。保留对象位置，共面微移须单独开启。 |
| 室内场景 | 可手动指定室内模式，调整天光穿透、灯具、反弹和材质。剖切面需单独确认。 |
| 后期选区 | 默认输出 Material ID 和颜色表，可选 AO、深度及法线示意图。辅助图仅供本地使用。 |
| 付费前后 | RunningHub 按需询价，贞贞 MCP 提交前估价。保留双图顺序，原任务中断后按原号续查。验收失败时单独重做本地验收。 |
| 多张或多轮 | 每个出图目录内按 `verify/result-01/` 等分别保存双联或三联图和 JSON。叠图按需制作。比例相同不能证明轮廓、门窗、透视相同。 |

## 可选的 GIMP 本地精修

GIMP 3 精修默认关闭。可在出图时一并指定，也可单独精修已有成图。在本地用材质通道辅助选区，结合参考图分开调整主体、环境和灯光。项目内的低层、裙房和塔楼应保持亮度协调。指定局部时保留选区外的效果。

```text
用 GIMP 按参考图精修已有成图，只提亮圈内低层建筑的屋面和立面。
保持沿街暖光和其他区域不变，先给我预览，不重新生图。
```

试调时只更新一张预览，定稿保留原尺寸、分层 PSD、修前原图和滑动对比。需要 GIMP 工程时可要求加存 XCF。详见[按参考图分区精修](../architectural-render-wangyu-v2/references/optional.md#按参考图分区精修)。另有[可选 API](../architectural-render-wangyu-v2/references/optional.md#可选-api)，仅在明确指定时使用。

## 操作参考

[相机和 Blender](../architectural-render-wangyu-v2/references/blender.md) · [室外提示词](../architectural-render-wangyu-v2/references/prompt.md) · [室内提示词](../architectural-render-wangyu-v2/references/prompt-interior.md) · [无限画布与恢复](../architectural-render-wangyu-v2/references/runninghub.md) · [交付与按需复核](../architectural-render-wangyu-v2/references/verify.md)

V2 在 Wangyu 原版工作流上融合了 HyLan（宏雷）v2.4 的阴天布光、材质分色、室内模式与验收思路。随包 HDRI 为 Greg Zaal / Poly Haven 的 [Kloofendal Misty Morning (Pure Sky)](../architectural-render-wangyu-v2/assets/hdri/LICENSE.txt)。Wangyu 画幅助手独立打包，Ruby 源码可直接查看。
