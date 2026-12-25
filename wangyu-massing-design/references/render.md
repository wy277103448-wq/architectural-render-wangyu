# RunningHub 体块版

仅用本机签名 CLI。沿用主文 `$skill`、`$runner`、`$design`。新任务建独立 `$work`，恢复用原目录。有 `request.json` 直接 `resume`，已有成图只下载。不要因超时、修图或交付问题重提。CLI 授权失效时提示用户重新授权。

```powershell
$r = & "$skill/scripts/environment.ps1" -PassThru
if (!$r.ready) { $r.checks; $r.account; throw '检查依赖和 CLI 授权' }
$uv = $r.paths.uv
$py = @('run','--offline','--no-python-downloads','--no-project','--python','3.12','--with','pillow','python','-B','-X','utf8')
$rh = $py + @($runner)
function Invoke-MassingCanvas {
    $prior = $env:PSModulePath
    try { $env:PSModulePath = $null; & $r.paths.CLI @args }
    finally { $env:PSModulePath = $prior }
}
```

核对本项目画布 `$cid`，必要时用 `Invoke-MassingCanvas project list` 或 `project create $canvasName --team-id 0 --folder-id 0`。用 `node list -p $cid --type image --limit 50` 核对已传图片，只补缺项。以下逐条执行，使用唯一名称。

```powershell
Invoke-MassingCanvas upload $baseName --file $basePng -p $cid --type image --x 0 --y 0
Invoke-MassingCanvas upload $styleName --file $styleImage -p $cid --type image --x 0 --y 500
```

只传获准的底图和参考图。核实 `ATTACHED` 和两个不同的节点 ID。中断先用 `operation get --operation-id $op` 查原上传。只用本版 `massing.py` 创建节点，固定底图在前。正常保留两个本地路径，通道在别处加 `--material-id $material`。只有截图且没有通道时将 `$localImages` 设为空数组。

```powershell
$localImages = @('--base-image',$basePng,'--style-image',$styleImage)
& $uv @rh prepare --work $work --project $cid --name $nodeName --prompt $design --base-id $baseId --style-id $styleId @localImages
```

默认个人账户 V3 一张 4K，自适应，高思考，按实际用量计费。仅询价在 prepare 加 `--quote` 后停止。创建结果不明查 `edit.json` 原命令。用户明确要求新出图、满足预算及等待条件且 prepare 成功后执行一次。

```powershell
& $uv @rh run --brief --work $work
```

- 中断用 `& $uv @rh resume --brief --work $work`。已有节点单独下载用 `& $uv @rh download --brief --work $newDir --project $cid --node $nodeId @localImages`。多张时 prepare、download 均指定对应 `--count`。
- 核对数量、像素、格式和比例提醒。给出最终交付目录、成图及三联图。说明 03 仅对应底图原有分区。截图无通道则取 `download.json` 的原件 `$image`，用 `& $uv @py "$skill/scripts/verify_render.py" --base $basePng --style $styleImage --render $image --out-dir $newCheck` 做三联图，不补造通道。异常保留回执和原件，按共用 `references/verify.md` 本地补交。仅按要求审图。
