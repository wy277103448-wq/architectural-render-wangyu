# SU 保存机位与均匀阴天底图

在 Windows 上使用已安装的 SketchUpAPI.dll、Blender 及其自带 Python 和 NumPy。脚本以只读方式打开 SKP。原始相机保存在本次缓存的 `cameras.json` 中。仅在本次任务目录中生成文件，使用新的输出目录以免覆盖。

## 运行

在 PowerShell 中设置 `$skill` 为本技能根目录，`$model` 为已指定 SKP 的绝对路径，`$job` 为当前任务自己的输出目录。路径变量均使用绝对路径。

```powershell
# $envReport 来自环境检测步骤。在新 PowerShell 会话中重新取报告。
$envReport = & (Join-Path $skill 'scripts/environment.ps1') -Offline -PassThru
if (!$envReport.localReady) { throw '请先处理环境检查报告中的缺项' }
$blender = Get-Item -LiteralPath $envReport.paths.Blender
$python = Get-Item -LiteralPath $envReport.paths.BlenderPython
$cache = Join-Path $job 'cache'
& $python.FullName -B -X utf8 (Join-Path $skill 'scripts/export_skp.py') $model $cache --dll $envReport.paths.API
if ($LASTEXITCODE -ne 0) { throw 'SU 读取失败' }
Get-Content -LiteralPath (Join-Path $cache 'cameras.json') -Raw -Encoding UTF8
```

- 默认 `active` 对应文件保存时的当前视角。明确指定场景时按场景原名选择，不切换相机寻找所谓更佳构图。不要再索取角度截图。
- 用户指定画幅时，将比例换算为底图宽高，用 `$view += @('--size', $width, $height)` 传给 Blender，小样和正式底图都核对四边范围。未指定时沿用 SU 固定宽高比，默认长边 4000 像素。无固定比例时先用本次提供的 SU 视窗或导出尺寸，仍未知且影响构图时再询问。不要用风格图比例改变构图，也不要让生成模型调整画幅。
- 已保存的普通透视和平行投影可直接渲染。脚本读取命名场景的相机，使用模型当前可见几何，不重现场景专属的剖切、标签开关或样式。遇到双点透视、场景没保存相机、所需几何缺失等情况，优先使用可用的原生 SketchUp 视图导出核查；不能忠实复现时说明具体限制，保留用户的机位选择。
- 若系统有多套 SDK，导出可显式传 `--dll`。模型版本过新时先找兼容 SDK。贴图读取报错时可用 `--geometry-only` 导出到新缓存，并说明改用材质基础色。

```powershell
$view = @()
# 只在用户指定场景时，令 $scene 为其原名并执行 $view += @('--scene', $scene)
# 无固定画幅时按上文追加 --size。若有自备阴天 HDRI，追加 $view += @('--hdri', $hdr)
$common = @('-b','--factory-startup','--disable-autoexec','-noaudio','--python-exit-code','1','--python',(Join-Path $skill 'scripts/render_base.py'),'--',$cache)
& $blender.FullName @common (Join-Path $job 'preview') @view --preview
```

查看 `preview/preview.png`，核对裁切、遮挡、贴图、面片缺失与相机。默认使用程序生成的全方位均匀阴天浮点 EXR，保留天顶与地平线的亮度差。自备全景光照可传 `--hdri` 指向 HDR 或 EXR。偏亮或偏暗用 `--exposure` 调整，GPU 不可用可传 `--cpu`。保持漫射光、材质分色、轻接触阴影，避免提前加入最终风格的太阳、雾和辉光。

根据本次缓存的 `materials.json` 识别玻璃、植被、铺装等。必要时新建材质覆盖 JSON，通过 `--materials` 传入。键为本次材质数组从 0 开始的序号，值可含 `rgb`（三个 0 至 255 整数）、`texture`（贴图混合比例）、`glass`（布尔）、`transparency`（透明混合比例）。占位物和缺失景观保留给提示词处理。无需把这类调整写回模型。

无材质白模可用 `{"-1":{"rgb":[175,179,183]}}` 调整默认材质。若转角难以辨认，先小样检查暗部和朝向差异。不要为了增加体积感给模型添加未经要求的构件。

## 正式渲染

```powershell
& $blender.FullName @common (Join-Path $job 'final') @view
```

检查进程退出码及 `final/base.png`。同目录的 `base.blend` 打包了贴图和环境光，`view.json` 记录相机、画幅和本次参数。机位、版本及材质未变时可复用同一底图。
