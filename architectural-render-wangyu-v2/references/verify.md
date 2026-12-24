# 本地文件检查与按需审图

常规任务由脚本检查图片能否读取、文件真实格式、EXIF 方向、像素、宽高比和文件摘要，按实际下载原件制作对比与交付。无需模型看成图或对比图。只凭技术结果报告张数、尺寸、转存、留边或文件异常，视觉效果由用户判断。文件检查失败只补做本地步骤。

- `verify.json` 记录实际尺寸及比例，`ratio_warning` 表示两图显示宽高比有差异。像素相同不证明内容对齐。
- `compare_triptych.jpg` 并列显示底图、风格参考和成图。无参考图时生成 `compare_diptych.jpg`。
- 旧目录中完整且匹配的对比图可以复用，旧叠图保持原状。需要新增叠图、输入变化、文件损坏或已有其他交付版本时，选独立新目录。所有本地检查均不提交生成任务。

## 四图交付与本地修订

下载流程自动整理。处理已有成图、离线补做或修改后的最终版本时，给 `--render` 传入实际交付的原尺寸图片，另设一个新的交付目录。对比图右栏和最终成图使用同一输入。

```powershell
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss_fff'
$review = Join-Path $job "verify/修订_$stamp"
$delivery = Join-Path $job "最终交付_$stamp"
& $envReport.paths.uv run --offline --no-python-downloads --no-project --python 3.12 --with pillow python -B -X utf8 (Join-Path $skill 'scripts/verify_render.py') --base $basePng --style $styleImage --render $finalImage --out-dir $review --delivery-dir $delivery
if ($LASTEXITCODE -ne 0) { throw '请核对本地图片与交付目录' }
```

| 交付文件 | 内容 |
| --- | --- |
| `01_三联对比.jpg` | 从左至右为 Base、参考图、最终成图。无参考图时省略 `--style` 及其值，输出 `01_双联对比.jpg`。 |
| `02_最终成图.png` | 保留最终成图的实际显示尺寸。常规 PNG 直接复制，其他格式或有方向标记的图片按正向显示转存。 |
| `03_材质颜色通道.png` | 从底图旁的 `passes/material_id.png` 读取，使用最近邻缩放至成图画布，避免颜色混合。其他路径用 `--material-id` 指定。 |
| `04_Base底图.png` | 将生成时的正式底图用 Lanczos 重采样至成图画布，原始底图保留。 |

交付目录与检查目录分开。相同文件可以复用，已有不同内容时另选新路径。原始通道与 Base 必须来自相同机位并具有相同尺寸。脚本只调整交付副本，保留正式渲染和本次源文件。

核实 02、03、04 三张 PNG 的尺寸均等于 `delivery.canvas_size`。成图有 PPI 标记时同步给两张辅助图，方便在 Photoshop 中按同一尺寸叠放。宽高比不同时，03、04 使用同一等比居中范围，未覆盖处透明。此时 `delivery.ratio_warning` 为真，`delivery.layer_box` 记录有效区域的左、上、右、下边界。提示用户存在透明留边，不推断几何对齐。以交付目录为首个链接，直接引用 02 预览和 01 对比。若生成时重塑了植物，原材质通道仍按底图轮廓制作。

## 仅按用户要求查看

只要几何叠图时，在新的检查目录额外使用 `--overlay`，无需再次交付或访问画布。

```powershell
$inspect = Join-Path $job ('verify/overlay_' + (Get-Date -Format 'yyyyMMdd_HHmmss_fff'))
& $envReport.paths.uv run --offline --no-python-downloads --no-project --python 3.12 --with pillow python -B -X utf8 (Join-Path $skill 'scripts/verify_render.py') --base $basePng --render $original --out-dir $inspect --overlay
```

`verify_overlay.png` 让成图等比居中，在底图尺寸上等权混合重叠部分，`render_box` 为覆盖范围。这一混合仅用于检查对位，不改变设计或成图。只要叠图就给文件。要求查几何时对照指定的轮廓、层数、门窗、开口或布局。要求审美建议时才阅读成图与参考图，聚焦用户关心的问题。未要求修改时止于反馈。
