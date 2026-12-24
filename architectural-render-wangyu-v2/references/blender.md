# SU 相机和 Blender 底图

`$skill` 指向本技能目录，`$model` 为 SKP 绝对路径。`$job` 是仅属于本模型与视角的工作目录，所有输出使用新建的子目录。Windows PowerShell 中使用 `-LiteralPath` 读取已有文件。仅测试环境不会启动渲染或联网生成。

## 读取和选取相机

```powershell
$envReport = & (Join-Path $skill 'scripts/environment.ps1') -Offline -PassThru
if (!$envReport.localReady) { throw '请处理检查报告中的缺项' }
$bp = $envReport.paths.BlenderPython
$blender = $envReport.paths.Blender
$cache = Join-Path $job 'cache'
& $bp -B -X utf8 (Join-Path $skill 'scripts/export_skp.py') $model $cache --dll $envReport.paths.API --strict-saved
if ($LASTEXITCODE -ne 0) { throw '导出未完成，请核对机位、保存状态和 SDK' }
Get-Content -LiteralPath (Join-Path $cache 'cameras.json') -Raw -Encoding UTF8
```

- 默认 `active` 为保存时的当前机位。用户点名场景时逐字匹配名称。若该场景未保存机位或有 `error`，说明具体原因，不自行改用其他视角。
- `--strict-saved` 检查同名 SketchUp 窗口标题中的星号，只读磁盘文件。标题检测不能识别全部未保存状态。模型版本过新时先寻找兼容的本机 SDK。若贴图读取失败，可在新缓存中用 `--geometry-only` 并说明使用基础色。
- 读取模型当前可见几何。场景专属剖切、标签可见性、样式不一定随相机切换。室内剖切视角尤其要检查背墙遮挡。必要时核对原生视图。
- 相机已固定比例时直接使用。未固定时按用户指定比例或已知 SU 视口传 `--size W H`，例如 4:3 用 `--size 4096 3072`。不能从风格图推断机位和画幅。固定比例与用户要求冲突时，先说明冲突，沿用经确认的安全框或原生底图。需要在 SU 中预览不同画幅时参见 [Wangyu 画幅助手](../extras/WangyuSafeFrame_安装说明.md)。
- **保存的安全框**。在画幅助手 2.1.0 中执行「更新选中场景相机与安全框」并保存 SKP。按场景名重新导出或刷新缓存。`frame_owner` 标识 Wangyu 或 HyLan，`native_aspect` 是原生比例，`frame_source_aspect` 是原生画框或保存视口比例，`aspect` 是目标比例。脚本按居中裁切换算镜头、平行投影宽度和两点透视移轴，对底图和各通道统一应用。普通预览不会写入文件。若旧版只有目标比例，日志会出现 `frame_warning`，应对照原生导出核对四边。活动视角不会擅自套用其他场景的安全框。
- 两点透视会读取 `center2d`、`scale2d`，用 Blender 移轴和调整后的焦距近似复现，`view.json` 标记 `native_frame_check_required`。缺字段、非有限值或无效缩放会中止。核对原生同画幅 SU 视图中分布在四周的楼角、檐口和窗格，检查透视与裁边。无法核实时明确说明，必要时用原生视图作底图，不宣称像素对齐。

## 小样与正式底图

```powershell
$common = @('-b','--factory-startup','--disable-autoexec','-noaudio','--python-exit-code','1','--python',(Join-Path $skill 'scripts/render_base.py'),'--',$cache)
$view = @()
# 指定了场景时追加 $view += @('--scene',$scene)
# 无固定画幅时按当前需求追加 $view += @('--size',$width,$height)
& $blender @common (Join-Path $job 'preview') @view --preview
if ($LASTEXITCODE -ne 0) { throw '小样失败' }
```

打开 `preview/preview.png`，核对 `preview/view.json` 的相机、画幅、`mode` 和 `geometry_cleanup`。主题与环境的分色应清晰，玻璃、退台、挑檐、天花和洞口应可辨识。根据小样调整后再渲染正式底图。

```powershell
& $blender @common (Join-Path $job 'final') @view
if ($LASTEXITCODE -ne 0) { throw '正式渲染未完整输出' }
$basePng = Join-Path $job 'final/base.png'
Get-Content -LiteralPath (Join-Path $job 'final/view.json') -Raw -Encoding UTF8
```

正式输出 `base.png`、打包的 `base.blend`、`view.json`、`passes/material_id.png` 和 `passes/material_id_map.json`。预览长边最多 1600，指定正式尺寸也会缩小。正式底图以 `--size` 优先，否则按固定比例默认长边 3840，可用 `--2k` 或 `--long-edge N` 改变。画布 4K 为独立生成参数，下载后以实际像素为准。

| 功能 | 设置与边界 |
| --- | --- |
| 场景 | 默认 `--mode auto` 参考名称、相机与模型包围盒、材质名。用户明确时采用 `--mode exterior` 或 `--mode interior`。自动判断不能识别所有嵌套室内。 |
| 光线 | 内置低饱和薄雾天空 [HDRI](../assets/hdri/LICENSE.txt)。`--procedural` 恢复程序化阴天，`--hdri` 接受自己的 HDR/EXR。可调 `--exposure`、`--ao-strength`、`--ao-distance`。室内加强反弹、允许天光穿过玻璃和纱帘，暗室按需加 `--interior-fill`。GPU 不可用时可用 `--cpu`。 |
| 材质 | 根据 `cache/materials.json` 的从零开始的序号，在 `--materials` 指定的 JSON 中调整 `rgb`、`texture`、`glass`、`transparency`。未赋材质的白模示例为 `{"-1":{"rgb":[175,179,183]}}`。 |
| 表面 | 默认平直着色，明显多边形曲面可试 `--smooth-angle 30`。默认清理同材质与同 UV 重面和同图层同变换的重复实例。`--no-coplanar-fix` 关闭清理。 |
| 共面 | **默认微移为零**。按需用 `--auto-coplanar` 开启 2 毫米自动微移，保留原模型。仅在确认重叠闪烁后于独立输出中试 `--coplanar-step 0.002 --coplanar-max-offset 0.004`。按主平面与包围盒近似判断，移动整个 Blender 对象，硬上限 15 毫米。检查 `geometry_cleanup.offsets`，发现错位就退回无偏移版。 |
| 辅助图 | `--passes ao,depth,normal,material_id` 追加环境遮蔽、归一化深度和法线可视化。深度 PNG 不代表绝对距离。`--passes none` 只要底图。材质 ID 中黑色为背景。通道图均保留本地。完整交付时保留 material_id，缺失则使用相同机位、可见性和尺寸在本地补出。 |

## 只更换机位

仅当已知同一模型只改相机或原生画幅时，复用 V2 完整导出的缓存。换模型、改变几何、材质、可见性或不能确定时完整重导到新目录。路径、顶层实体、包围盒、图层等检查不能发现所有嵌套修改。刷新会更新该缓存的两个相机记录，保留既有渲染目录，并将本次输出另存。

```powershell
& $bp -B -X utf8 (Join-Path $skill 'scripts/refresh_cameras.py') $model --dll $envReport.paths.API --strict-saved --sync-cache $cache --camera-only-confirmed
if ($LASTEXITCODE -ne 0) { throw '核查保存状态和缓存来源，必要时完整重导' }
```

只查机位时省略 `--sync-cache $cache --camera-only-confirmed`，不写入缓存。只变更参考风格时继续用已确认的底图即可。
