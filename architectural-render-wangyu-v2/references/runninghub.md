# RunningHub CLI 出图与本地交付

所有画布业务使用本机签名版 `rhtvcli`。不调用 MCP，不使用网页传输，画布操作过程中不改账户、全局环境或安装包。若 CLI 不可用，先检查版本、授权与安装路径。保留已完成的底图、提示词与请求号，报告具体阻塞。

## 1. 选择画布与素材

先区分新生成和恢复。已有 `request.json` 时复用原 `$work`，直接执行第 3 节的 `resume`。同一笔生成授权不得另开目录重新提交。仅下载已有节点时直接使用 `download`。只有新生成才新建版本目录。

在 Windows PowerShell 中将 `$skill` 设为技能目录，`$job` 设为本次项目的输出目录。每版在项目下使用独立的 `$work`，绝不把项目写进技能目录。用户未指定保存位置时，在 SU 文件同级的项目出图目录下按版本保存。以下命令逐条执行，根据返回值填入本次的实际参数。

```powershell
# 新会话或距上次检测已久时重新取报告，优先复用刚完成的在线检测结果。
$envReport = & (Join-Path $skill 'scripts/environment.ps1') -PassThru
if (!$envReport.ready) { throw '请先处理运行环境或 CLI 授权' }
$cli = $envReport.paths.CLI
$uv = $envReport.paths.uv
$runner = Join-Path $skill 'scripts/rhtv.py'
$rh = @('run','--offline','--no-python-downloads','--no-project','--python','3.12','--with','pillow','python','-B','-X','utf8',$runner)
# 下列三行仅用于新生成。恢复时将 $work 指向原版本目录，仅下载时另设 $downloadDir。
$work = Join-Path $job ('RunningHub_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
New-Item -ItemType Directory -Path $work | Out-Null
Set-Location -LiteralPath $work
function Invoke-RunningHubCanvas {
    $previous = $env:PSModulePath
    try {
        $env:PSModulePath = $null
        & $cli @args
    } finally { $env:PSModulePath = $previous }
}
Invoke-RunningHubCanvas --version
```

`uv --offline` 只限制 uv 下载依赖，CLI 正常联网。这可避免 PowerShell 7 的模块路径干扰 CLI 所依赖的 Windows PowerShell。Python 脚本会自行处理子进程环境，调用安装器登记的 Node 和官方 `bin/rhtvcli.mjs` 入口，保留签名校验。校验仍失败时停止，勿直接加载内部组件。完整命令帮助见本机 `~/.runninghub-canvas/docs/cli/default/USAGE.md`。

- 复用本次项目已确认的画布 ID。需要查找时用 `Invoke-RunningHubCanvas project list`，有多个子画布时选定目标子画布。始终显式传 `-p $cid`，不依赖其他项目的目录绑定。
- 仅在需要新建时用 `Invoke-RunningHubCanvas project create $canvasName --team-id 0 --folder-id 0`。个人空间为 0，团队用本次指定的团队 ID。以返回的实际画布 ID 为准。结果不明先查原操作和项目列表，不重复创建。
- 用 `Invoke-RunningHubCanvas node list -p $cid --type image --limit 50` 核对素材和可用位置。只上传缺少的图片。底图和参考图分别使用唯一名称，路径为本地绝对路径。不要上传 SU、Blender 工程、提示词文件或其他项目素材。

```powershell
Invoke-RunningHubCanvas upload $baseName --file $basePng -p $cid --type image --x 0 --y 0
Invoke-RunningHubCanvas upload $styleName --file $styleImage -p $cid --type image --x 0 --y 500
```

检查上传结果 `ATTACHED` 及实际节点 ID。上传结果不明，用 `operation get --operation-id` 查原操作。CLI 逐条调用，遇 `LOCAL_BUSY` 等待后先查询。不要保存凭据、临时 URL 或原始网络响应。

## 2. 校验并创建节点

传入已通过 HyLan `--strict-rich` 校验的九字段 JSON 文件。画布直接使用交接包对应的 `compact_json`，不追加或改写提示词。脚本默认一张、个人账户。仅在明确要求时用 `--count` 或 `--team-id` 指定其他数量或账户。新分支请设置合适的 `--x` 和 `--y` 避免重叠。

```powershell
$inputs = @('--base-id',$baseId,'--base-image',$basePng,'--style-id',$styleId,'--style-image',$styleImage)
& $uv @rh prepare --work $work --project $cid --prompt $promptFile --name $nodeName @inputs
```

单图省去 `--style-id`、`--style-image` 和对应值。仅预览时加 `--preview`。请使用与画布节点相符的原始本地图片，保留到交付完成。两个图片路径只记在本地 `node.json` 的 `verificationInputs` 中，不会随参数上传，也不改变节点连线。旧命令仍可省略本地路径，此时只下载，不自动制对比图。

新建节点默认使用全能图片 V3 经济版（`image-image-google-nano-banana-3-economy`）。模型不可用或参数不匹配时停止并说明，不自动切换型号。已受理的普通版任务（`image-image-google-nano-banana-3-edit`）用原目录 `resume`，按原计划核实模型并取回结果，不重提。

正常 prepare 读取模型配置、创建独立的经济版图生图节点、按底图在前的顺序连线，读回核对提示词、图像来源及自适应、4K、PNG、背景自动、思考深度高。默认不询价，此步骤不会生成图片。用户明确要询价才在 prepare 后加 `--quote`，检查 `quote.json` 中的账户、金额、币种和数量。只询价时停在此处。报价按实际用量结算。节点创建结果不明用 `edit.json` 的原命令 ID 和 `command` 查询。

## 3. 提交一次并自动下载

用户明确要求出图时在 prepare 成功后直接执行下条命令，无需重复向用户询问报价或费用。前一步失败、仅预览、仅询价或要求等候时不执行。

```powershell
& $uv @rh run --brief --work $work
```

脚本核对节点和本次计划。仅当用户主动询价且存在 `quote.json` 时比对旧报价，提交前排他保存 `request.json`，受理后保存 `task.json`。轮询原任务，确认完成后自动下载至 `$work/成图`，保存本地 `download.json`。有显式报价且参数或费用改变时停止，告知差异。等待期间保持进程运行。

- 若中断、超时或状态不明，用同一目录执行 `& $uv @rh resume --brief --work $work` 继续查询和下载。没有任务 ID 时按原请求号查，绝不自动重提。状态仍不明确时查 `run-request`、`results` 和 `node outputs`。失败保留错误码和原文。若回执和节点不一致，核对节点来源、实际参数及产物是否是本次所需，明确告知不一致。不得用旧图冒充新图。
- 用户只要已有成图，或只需重新下载时，使用独立目录执行下面这条命令，无需生成授权，不建节点、不扣生成费用。

```powershell
& $uv @rh download --brief --work $downloadDir --project $cid --node $outputNodeId
# 有对应底图和风格图、希望一并整理交付时改用此命令。多图节点按实际数量加 --count 2 或 --count 4。
& $uv @rh download --brief --work $downloadDir --project $cid --node $outputNodeId --base-image $basePng --style-image $styleImage
```

## 4. 文件检查与交付

完整出图需提供 `--base-image`，有对应参考图时提供 `--style-image`。脚本默认在底图旁查找 `passes/material_id.png`。其他位置可在 `prepare` 或 `download` 加 `--material-id $materialPath`，此路径只用于本地整理。核对通道与正式底图来自同一机位。

优先用 CLI 的 `download`。若它报 `MEDIA_SOURCE_DENIED`，脚本检查 `node outputs` 返回的同一已完成节点和成功产物，只取已验证的公开 HTTPS 图片，不传凭据、不跟随重定向。其他下载错误先核对原因，保留云端结果和请求号，禁止重新出图。

原件按真实文件格式保留。JPEG 等格式另存同尺寸 PNG，原件是 PNG 时只保存一份。

常规出图使用 `--brief`，仅输出张数、每张原始格式、显示像素、状态、交付位置和必要提醒。对照用户要求检查数量和分辨率。状态 `ready` 表示已打包，`downloaded` 表示仅下载，`failed` 请读取 `warnings` 并保留原件。宽高比变化另有 `ratio_warning`，交付的两张辅助图可能有透明留边。按路径给用户展示成图和对比图，不将成图交给视觉模型再分析。按需检查见[交付说明](verify.md)。

完整模式省略 `--brief`，返回 `verification` 数组与每张的 `delivery`。提供底图时，脚本在下载回执保存后按张生成 `verify/result-01/verify.json` 和双联或三联图。默认省略叠图。交付目录为工作目录下的 `最终交付`，多张时分别为 `最终交付_01`、`最终交付_02` 等。对比图、成图、材质颜色通道和 Base 底图由脚本一起整理。

本地步骤失败时保留 `成图` 与 `download.json`，按提示修正路径后在新目录[离线补做交付](verify.md)。使用下载回执中的 `original` 路径，勿重新提交或发起新任务。
