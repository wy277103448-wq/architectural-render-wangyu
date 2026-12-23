# 成图复核

使用本次底图和实际下载的原件。在装有 Pillow 的 Python 环境下执行。每个版本、每张结果单独指定一个目录，单图时省去 `--style` 和它的参数。

```powershell
& $envReport.paths.uv run --offline --no-python-downloads --no-project --python 3.12 --with pillow python -B -X utf8 (Join-Path $skill 'scripts/verify_render.py') --base $basePng --render $original --style $styleImage --out-dir $verifyDir
```

- `verify.json` 记录文件真实格式、原始像素、按 EXIF 方向显示的尺寸、宽高比及文件摘要。`ratio_diff_pct` 为两个显示宽高比之差的绝对值除以底图宽高比，再乘 100。只要不完全一致，`ratio_warning` 就为真。另行核对实际分辨率是否满足用户要求。
- `verify_overlay.png` 保留底图显示尺寸。成图等比居中完整放入，重合区域各占 50%，未覆盖区域显示原底图。`render_box` 记录成图覆盖矩形的左、上、右、下边界。宽高比误差为零也不能证明几何一致。检查轮廓、门窗、楼层、屋顶、首层退界、道路或室内布局是否重影。
- `compare_triptych.jpg` 并列显示底图、参考图和成图。无参考图时生成 `compare_diptych.jpg`。核对天光、明暗、材质、配景与细部，报告观察到的偏差。

相同输入和完整验收文件可直接复查。若目录已有其他版本、验收文件损坏或不全，改用新的空目录重新复核。复核完全在本地进行，不触发生成。
