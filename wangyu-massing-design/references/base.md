# 仅从 SKP 取底图时使用

`$skill` 指同级 `architectural-render-wangyu-v2`，`$model` 为 SKP，`$job` 为独立项目目录。使用 PowerShell 7，`$scene` 先设为指定场景原名，未指定用 `'active'`。分步执行，任一脚本失败即查原因。

```powershell
$r = & "$skill/scripts/environment.ps1" -Offline -PassThru
if (!$r.localReady) { $r.checks; throw '检查本机依赖' }
$cache = Join-Path $job 'cache'
& $r.paths.BlenderPython -B -X utf8 "$skill/scripts/export_skp.py" $model $cache --dll $r.paths.API --strict-saved
if ($LASTEXITCODE) { throw '导出失败' }
$cams = Get-Content -LiteralPath "$cache/cameras.json" -Raw -Encoding UTF8 | ConvertFrom-Json -AsHashtable
$cams.Keys
$cams[$scene]
```

相机未保存、有错误或名称不符时不可替换。优先沿用保存的安全框。无固定比例时按用户指定比例或已知 SU 视口在 `$view` 加 `--size W H`，禁止按参考图取景。两点透视核对原生移轴、缩放与四边，无法核实时说明。特殊相机、可见性、材质或缓存问题再查共用 `references/blender.md`。

```powershell
$common = @('-b','--factory-startup','--disable-autoexec','-noaudio','--python-exit-code','1','--python',"$skill/scripts/render_base.py",'--',$cache)
$view = @('--scene',$scene,'--mode','exterior')
# 无固定比例时追加 $view += @('--size',$width,$height)
& $r.paths.Blender @common "$job/preview" @view --preview --passes none
if ($LASTEXITCODE) { throw '预览失败' }
```

看 `preview/preview.png`，核对轮廓、遮挡、退台、层线和保留洞口，保持体块明暗可辨。只要求小样则到此。确认无误后沿用同一组参数。

```powershell
& $r.paths.Blender @common "$job/final" @view
if ($LASTEXITCODE) { throw '底图失败' }
$basePng = Join-Path $job 'final/base.png'
```

保留 `final/passes/material_id.png` 与工程，通道仅供本地使用。
