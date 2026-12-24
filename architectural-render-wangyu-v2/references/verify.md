# 成图复核

使用本次底图和实际下载的原件。在装有 Pillow 的 Python 环境下执行。每个版本、每张结果单独指定一个目录，单图时省去 `--style` 和它的参数。

```powershell
& $envReport.paths.uv run --offline --no-python-downloads --no-project --python 3.12 --with pillow python -B -X utf8 (Join-Path $skill 'scripts/verify_render.py') --base $basePng --render $original --style $styleImage --out-dir $verifyDir
```

- `verify.json` 记录文件真实格式、原始像素、按 EXIF 方向显示的尺寸、宽高比及文件摘要。`ratio_diff_pct` 为两个显示宽高比之差的绝对值除以底图宽高比，再乘 100。只要不完全一致，`ratio_warning` 就为真。另行核对实际分辨率是否满足用户要求。
- `verify_overlay.png` 保留底图显示尺寸。成图等比居中完整放入，重合区域各占 50%，未覆盖区域显示原底图。`render_box` 记录成图覆盖矩形的左、上、右、下边界。宽高比误差为零也不能证明几何一致。检查轮廓、门窗、楼层、屋顶、首层退界、道路或室内布局是否重影。
- `compare_triptych.jpg` 并列显示底图、参考图和成图。无参考图时生成 `compare_diptych.jpg`。核对天光、明暗、材质、配景与细部，报告观察到的偏差。

相同输入和完整验收文件可直接复查。若目录已有其他版本、验收文件损坏或不全，改用新的空目录重新复核。复核完全在本地进行，不触发生成。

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

交付目录与验收目录分开。相同文件可以复用，已有不同内容时另选新路径。原始通道与 Base 必须来自相同机位并具有相同尺寸。脚本只调整交付副本，保留正式渲染和验收源文件。

核实 02、03、04 三张 PNG 的尺寸均等于 `delivery.canvas_size`。成图有 PPI 标记时同步给两张辅助图，方便在 Photoshop 中按同一尺寸叠放。宽高比不同时，03、04 使用同一等比居中范围，未覆盖处透明。此时 `delivery.ratio_warning` 为真，`delivery.layer_box` 记录有效区域的左、上、右、下边界。请说明留边并核对建筑轮廓，缩放不会修复生成图中的局部位移。核实四个文件后，把交付文件夹的绝对路径作为首个链接。
