# 贞贞 Seedance MCP · Nano Banana 3 低价版

按用户指定的平台执行。贞贞 MCP 复用 Codex 的 `seedance` 连接，费用计入该连接。仅修改技能、查型号、看预览或本地整理时，不上传素材或创建任务。用户明确要求出图后，只用其指定的素材和数量。已有任务按原号续查。

## 单张建筑效果图

成图反馈按[提示词改稿](../SKILL.md#成图反馈先改提示词)执行。优先复用目标机位已有的底图和参考图，仅在缺少匹配底图且需要出图时补做 [SU 基础底图](blender.md)。提交前校验修订后的九字段。底图固定为第一张，风格图为可选的第二张。前者控制机位、体量及布局，后者提供氛围。设置截图不作风格图。SKP、工程、材质通道和交接包均留在本地。

Windows 可使用 `scripts/zhenzhen_mcp.py`。需 Codex CLI 支持 `app-server --stdio`、curl.exe 和本技能原有的 Python 3.12、Pillow。脚本启动临时会话调用同一 MCP 的工具，不启动对话生成。首次连接时运行 `codex mcp get seedance` 核对地址 `https://api.seedance.nz/mcp`。缺授权时使用 `codex mcp login seedance --scopes models:read,generate,assets:write`，由用户在授权页设置权限和预算。不在项目中存放登录凭证。

### 1. 准备并估价

以下 PowerShell 变量沿用当前技能目录、出图工作目录和本次素材绝对路径。`$job` 指向当前版本的交接包目录，改稿时由交接包引用已有底图。每个独立生成请求使用独立的 `$output`。无风格图时去掉 `--style` 和对应路径。使用已有底图且无本轮环境报告时，可将 `$uv` 设为本机 uv 可执行文件。

```powershell
$uv = (Get-Command uv).Source  # 自定义安装时使用已知的 uv 绝对路径
$runner = @('run','--offline','--no-project','--no-python-downloads','--python','3.12','--with','pillow','python','-B','-X','utf8')
$mcpScript = Join-Path $skill 'scripts/zhenzhen_mcp.py'
$handoff = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $job 'handoff.json') | ConvertFrom-Json
$output = Join-Path $job 'renders'
$basePng = $handoff.inputs.base_image.path
$styleImage = $handoff.inputs.style_image.path
$promptFile = $handoff.prompt.json_path
& $uv @runner $mcpScript prepare --work $output --base $basePng --prompt $promptFile --style $styleImage --ratio auto --resolution 4k
```

`prepare` 复核九字段，检查实际连接的可用模型与参数，上传指定的图片并估价。它会把有序素材回执、估价、参数与唯一请求键保存在本次输出目录。单纯询价到此结束。只询问通用价格时，直接用 MCP 做不含项目素材的示例估价，说明是假设条件。

### 2. 按授权提交

先核对 `prepared.json` 内的模型、顺序、规格、张数和报价。向用户说明预估金额，执行其预算限制。已明确要求出一张图且费用在授权范围内时，只运行一次下列命令。用户指定单次上限时加 `--max-cost 数值`，单位为网站显示币种。通过 Codex 终端工具执行 `run` 时使用 `tty=true` 保留可写标准输入。若服务返回 `confirmation_required`，保留交互进程，向用户展示费用并等其明确同意后再在**同一进程**输入 `APPROVE`。未确认不得继续。出现预算提示时告知用户并给出[连接管理](https://api.seedance.nz/console/agent-connect)。

```powershell
& $uv @runner $mcpScript run --work $output
```

### 3. 续查与交付

`run` 先排他写入 `submitted.json`，受理后保存 `task.json`。已受理、下载中断、等待超时或需要利用已下载原件补交付时，只执行下列命令。已有本地原件时全程离线。失败和取消均停止。

若提交回包丢失或确认进程中断，只有 `submitted.json` 而无任务号，先对照贞贞作品页、提交时间、模型与 `list_tasks` 找到唯一匹配的原任务。核实后，给下方 `resume` 命令追加 `--task-id <已核实的原任务号>` 绑定并取回，脚本只查当前连接最近 100 项中的同型号图片记录。无法确认对应关系或确认已过期时停下说明，不按最近一条猜测、不删除提交锁或换目录重提。

```powershell
& $uv @runner $mcpScript resume --work $output
```

回执 `result.json` 保存平台报告的结算金额和可用作品页。保留下载原件，以实测尺寸为准，按[本地交付](verify.md)交付 `最终交付` 文件夹、02 预览、01 对比与贞贞作品页。通道与 Base 依照实际成图画布等比适配。回执、日志与回复均不包含签名地址、临时确认令牌或密钥。

## 使用原生 MCP 工具时

原生工具和脚本是同一通路的两种入口，每次只用一个入口提交。脚本针对单张低价版。用户指定不同型号时通过工具核对该型号，不能把低价版参数直接套用到其他型号。

1. 调用 `get_account`、`list_models(kind="image", query="banana")` 和 `get_model_schema`。低价版 ID 是 `zhenzhen-image-nb-3-lowprice`。默认 `params` 为 `{"size":"auto","metadata.resolution":"4k","batch":1}`，外层 `count=1`。保留带点的字段名和小写枚举。指定比例时先核对 SU 安全框与支持的枚举。
2. 按真实 MIME、字节数与文件名逐张调用 `create_upload`，按返回的方法和请求头将原文件发送到签名地址。上传失败时只重取对应上传票据。以 `{"kind":"image","role":"reference","asset_id":"…"}` 按原序组装 `inputs`。
3. 将已校验的 `handoff.json` 中 `prompt.compact_json` 作为字符串，用实际模型、提示词、参数、素材和张数先调 `estimate_cost`。按第 2 步的授权范围使用 `generate_image`，落盘稳定的 `idempotency_key` 和返回的任务号。遇到平台二次确认，只在获准后原样附加 `confirm_token`。
4. 通过 `get_task(task_id, wait_seconds=25)` 等待原任务，设合理等待上限。成功后下载图片地址到本次目录并执行 `verify_render.py`。保留原件与作品页。超时、取消、不明结果或效果问题均不自动追加计费。
