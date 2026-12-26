# GIMP 精修与可选图像接口

以下示例从技能根目录执行。变量都指向本项目的实际本地路径。每次新任务用全新工作目录，保留上次结果。

```powershell
$runner = @('run','--offline','--no-project','--no-python-downloads','--python','3.12','--with','pillow','python','-B','-X','utf8')
```

## 本地精修

明确要求修图时优先使用已有的最终成图。GIMP 3 负责图像编辑。脚本使用独立进程和配置，不控制正在编辑的窗口，不上传图片。自动查找本机控制台，也可传 `--gimp` 或设置 `WANGYU_GIMP` 指定可信的 GIMP 3 控制台。每轮首次使用尚不存在的 `--out-dir`。同一张原图的试调和定稿复用这个目录，配方与蒙版放在目录外。

过程稿只用下面的预览命令。脚本按原图应用蒙版，合并后输出长边不超过 1800 像素的 `预览.png`，同时记录校验信息。重复预览只替换同一原图的未修改预览。用户要求先审小样时，发预览后等待。

```powershell
& uv @runner scripts/gimp_finish.py --render $image --out-dir $newDir --preset natural --preview
```

定稿时用同一原图和选定配方去掉 `--preview`，只运行一次。无需试调时直接运行定稿命令。

```powershell
& uv @runner scripts/gimp_finish.py --render $image --out-dir $newDir --preset natural --base $basePng --style $styleImage --material-id $material
```

- `natural` 轻调明暗与冷暖。`bluehour` 适合暮色冷影暖窗。预设对整张图片生效，参考图仅用于对比。要贴近参考图，先比较光源、黑白场、玻璃反差与暖光位置，再选配方和蒙版。
- 原图放在最底层。每个精修层由原图复制，应用曲线与不透明度，按顺序向上叠加。默认只保存一份分层 PSD，图层是带可选蒙版的像素图层。仅当用户要求额外保留 GIMP 工程时，定稿命令加 `--xcf`。
- 用 `--recipe 路径` 替换 `--preset natural` 可传入自定义 UTF-8 JSON。每个通道为 2 至 18 组依次排开的 x、y 值，范围 0 至 1，x 严格递增。通道可用 value、red、green、blue。透明 PNG 蒙版与成图等大，使用 Alpha 选区，路径相对配方目录。无选区时省略 mask。原始材质分色图需先提取相应透明选区。

```json
[
  {"name":"整体明暗","opacity":56,"curves":{"value":[0,0,0.26,0.22,0.72,0.75,1,1]}},
  {"name":"后排玻璃弱化","opacity":65,"mask":"rear-alpha.png","curves":{"value":[0,0.13,0.5,0.53,1,0.92],"blue":[0,0.03,0.5,0.54,1,1]}}
]
```

提供 Base 后会重建四图。未传 `--material-id` 时读取底图旁的 `passes/material_id.png`。无风格参考图则省略 `--style`。仅精修单张图片且无配套文件时省略 base、style 和 material-id，跳过四图打包。精修交付另含 06 分层 PSD、07 修前原图和 08 滑动对比。05 编号仅用于按需额外导出的 XCF。02、07、08 必须同目录并保持文件名，双击 HTML 可离线使用。

脚本校验画布、分层和图片后才发布定稿，自动清理当前工作副本、独立 GIMP 配置、重复图片和本轮预览。失败时保留诊断和中间文件。若发现预览被改动、目录有其他内容或已有定稿，保留现有文件并换新目录。额外生成的检查截图、试验配方和选区放在本轮专用临时目录，定稿验证后只清理自己创建的临时文件。保留用户输入、其他项目、已有交付和用户指定保留的版本。成图链接直接使用 02，滑动对比链接使用 08。

按用户要求处理相应区域，完成后核对文件和尺寸。只有用户要求审图时才单独查几何或评价效果。示例配方的强度只用于演示，不作为出图或其他修图任务的预设。

### 按参考图分区精修

仅在用户选择 GIMP 或本地后期时使用。优先取指定成图或最近确认的定稿。以本次参考图的明暗分布、色温、玻璃与金属反射、灯光范围为依据，保留原机位和建筑形态。无需沿用其他项目的蓝调参数。

- 先区分项目主体和外围配景。项目内的塔楼、裙房、配套与沿街低层要有协调的受光关系。分别处理亮边、屋面、背光面和暖窗，保留层次。环境只按需要调整，避免把项目内低层当作背景统一压暗。
- 结合圈选范围、建筑轮廓和亮度制作选区。可用同机位的 `03_材质颜色通道.png` 辅助分离材质，先核对与成图是否对齐，错位时以成图实际轮廓为准。局部精修使用与成图等大的透明 PNG 蒙版，选区内保留不透明度，选区外完全透明。检查边缘溢色和圈外变化。
- 按区域编写 `--recipe` 配方。各层都从原图复制，重叠时检查上层是否盖住下层。先用 `--preview` 看整体亮度关系，再检查窗框、檐口与暗部细节。定稿沿用同一配方和原尺寸。`--style` 和 `--material-id` 用于交付整理，调色与选区需写进配方。

## 可选 API

用户选择贞贞 Nano Banana 3 低价版时优先使用[贞贞 MCP](zhenzhen-mcp.md)。下表的贞贞密钥接口单独计费，仅按用户明确指定使用。

用户明确指定平台时才使用。画布 CLI 失败时不自动转发给其他服务商。API 会把本次明确指定的底图、可选参考图和提示词发给相应服务，使用该平台账户独立计费。不要上传工程、分色图或本地交接包。所有接口默认请求一张 4K，按账户实际可用的模型和规格执行。预览在本地完成，不检查线上额度。

| 平台 | 选择参数 | 本机环境变量与设置 |
| --- | --- | --- |
| RunningHub OpenAPI | `--provider runninghub` | `RUNNINGHUB_API_KEY`，另用 `RUNNINGHUB_ENDPOINT` 或 `--endpoint` 指定控制台给出的 `/openapi/v2/模型名/image-to-image` 路径。画布登录与 API 密钥独立。 |
| 贞贞密钥 API | `--provider zhenzhen` | `ZHENZHEN_API_KEY`，默认 `zhenzhen-image-nb-3-lowprice`。可用 `--model` 指定模型，`--ratio match-base` 匹配最接近底图的可选比例。 |
| Gemini | `--provider gemini --model 模型ID` | `GEMINI_API_KEY`，显式指定本账号支持图片输出的模型。同步响应无可续查的异步任务号。 |

```powershell
$argsApi = @('--provider','runninghub','--work',$work,'--prompt',$promptFile,'--base',$basePng,'--style',$styleImage,'--material-id',$material)
& uv @runner scripts/api_render.py preview @argsApi
# 仅在明确要求该平台出图时执行一次
& uv @runner scripts/api_render.py run @argsApi
# 仅在原异步任务中断或需要从已下载原图恢复交付时使用
& uv @runner scripts/api_render.py resume --work $work
```

不要在命令行、回执、项目文件或对话中写密钥。`preview` 仅做本地参数检查。`run` 先排他保存请求记录，再提交。`resume` 只查已记录的原任务或从已下载的原件重建交付。结果不明且没有回执时查平台记录，禁止换目录重提。可选路线依据用户提供的 HyLan-Su-AIRender v2.4 接口格式实现，服务端变更时应复核相应平台返回。
