# GIMP 精修与可选图像接口

以下示例从技能根目录执行。变量都指向本项目的实际本地路径。每次新任务用全新工作目录，保留上次结果。

```powershell
$runner = @('run','--offline','--no-project','--no-python-downloads','--python','3.12','--with','pillow','python','-B','-X','utf8')
```

## 本地精修

明确要求修图时优先使用已有的最终成图。GIMP 3 负责图像编辑。脚本使用独立进程和配置，不控制正在编辑的窗口，不上传图片。自动查找本机控制台，也可传 `--gimp` 或设置 `WANGYU_GIMP` 指定可信的 GIMP 3 控制台。`--out-dir` 必须是尚不存在的新目录。

```powershell
& uv @runner scripts/gimp_finish.py --render $image --out-dir $newDir --preset natural --base $basePng --style $styleImage --material-id $material
```

- `natural` 轻调明暗与冷暖。`bluehour` 适合暮色冷影暖窗。预设对整张图片生效，参考图仅用于对比。要贴近参考图，先比较光源、黑白场、玻璃反差与暖光位置，再选配方和蒙版。
- 原图放在最底层。每个精修层由原图复制，应用曲线与不透明度，按顺序向上叠加。XCF 和 PSD 保存可开关的像素图层和选配蒙版。曲线数值保存在工作目录的 `finish.scm`，并非 Photoshop 调整图层。
- 用 `--recipe 路径` 替换 `--preset natural` 可传入自定义 UTF-8 JSON。每个通道为 2 至 18 组依次排开的 x、y 值，范围 0 至 1，x 严格递增。通道可用 value、red、green、blue。透明 PNG 蒙版与成图等大，使用 Alpha 选区，路径相对配方目录。无选区时省略 mask。原始材质分色图需先提取相应透明选区。

```json
[
  {"name":"整体明暗","opacity":56,"curves":{"value":[0,0,0.26,0.22,0.72,0.75,1,1]}},
  {"name":"后排玻璃弱化","opacity":65,"mask":"rear-alpha.png","curves":{"value":[0,0.13,0.5,0.53,1,0.92],"blue":[0,0.03,0.5,0.54,1,1]}}
]
```

提供 Base 后会重建四图。未传 `--material-id` 时读取底图旁的 `passes/material_id.png`。无风格参考图则省略 `--style`。仅精修单张图片且无配套文件时省略 base、style 和 material-id，跳过四图打包。精修交付另含 05 分层 XCF、06 分层 PSD、07 修前原图和 08 滑动对比。将它们和 02 成图保留在同一文件夹，双击 HTML 可离线使用。按用户要求处理相应区域，完成后核对文件和尺寸。只有用户要求审图时才单独查几何或评价效果。示例配方的强度只用于演示，不作为出图或其他修图任务的预设。

## 可选 API

用户明确指定平台时才使用。画布 CLI 失败时不自动转发给其他服务商。API 会把本次明确指定的底图、可选参考图和提示词发给相应服务，使用该平台账户独立计费。不要上传工程、分色图或本地交接包。所有接口默认请求一张 4K，按账户实际可用的模型和规格执行。预览在本地完成，不检查线上额度。

| 平台 | 选择参数 | 本机环境变量与设置 |
| --- | --- | --- |
| RunningHub OpenAPI | `--provider runninghub` | `RUNNINGHUB_API_KEY`，另用 `RUNNINGHUB_ENDPOINT` 或 `--endpoint` 指定控制台给出的 `/openapi/v2/模型名/image-to-image` 路径。画布登录与 API 密钥独立。 |
| 贞贞 | `--provider zhenzhen` | `ZHENZHEN_API_KEY`，默认 `zhenzhen-image-nb-3-lowprice`。可用 `--model` 指定模型，`--ratio match-base` 匹配最接近底图的可选比例。 |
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
