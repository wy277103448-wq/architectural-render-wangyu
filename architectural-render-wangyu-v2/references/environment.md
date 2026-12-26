# Windows 首次环境检查

适用于 Windows x64 的 Windows PowerShell 5.1 或 PowerShell 7。工作流从这里开始，无需预先安装 Python。把 `$skill` 设为本次加载的技能根目录。新会话不能沿用旧 PowerShell 变量。

## 检测

```powershell
$check = Join-Path $skill 'scripts/environment.ps1'
$envReport = & $check -PassThru
$envReport | Select-Object mode,localReady,account,ready,plan,attention,installErrors
$envReport.checks
```

- 首次运行自动全检。以后按安装路径、文件大小、修改时间和脚本变动切换快检或全检。快检仍检查文件、加载 SketchUp API、导入 NumPy 和 Pillow。使用 `-Full` 可强制重验版本。只在本机 `%LOCALAPPDATA%\Codex\architectural-render-wangyu-v2\readiness.json` 保存通过检测的文件指纹和版本，不写入技能包。
- 默认用 CLI 的 `account --json` 只读核实当前授权，每次重新检查。脚本只给出检查状态，不保存账号内容。只做本地工作、用户只要求本地检查时追加 `-Offline`，以 `localReady` 为准，此时 `ready` 为假表示未核实联网状态。使用 RunningHub 画布前重新检查 `ready`。贞贞 MCP 出图只需满足本次底图所需的本地依赖和[贞贞连接要求](zhenzhen-mcp.md)，无需 RunningHub 账户或客户端。
- 直接运行脚本显示表格，`-Json` 返回机器可读报告。退出码 0 表示本次检查通过，2 表示本机环境不齐，3 表示需要检查登录或网络。使用 `-PassThru` 时读取对象字段。不会上传素材、建画布或触发计费。

## 仅补装缺失项

向用户汇总 `plan`，说明下载来源、涉及的安装协议、可能的管理员提示及需要手动完成的步骤。已有本次补装授权则按授权执行，否则一次性询问是否同意安装这些缺项及相应的软件包和源协议。用户只授权检测时不安装。若已安装在自定义位置，先用下表的路径变量重新检测，避免重复安装。

```powershell
$envReport = & $check -InstallMissing -PassThru
$envReport | Select-Object localReady,account,ready,plan,attention,installErrors
$envReport.checks
```

每项最多尝试一次，随即本地复检，跳过已齐备的组件。最后全检并核对 CLI 授权。不要写入系统 PATH、自动卸载、降级或覆盖其他版本。失败时保留已装项，报告失败原因。当前会话通过 `$envReport.paths` 使用检测到的程序绝对路径。

| 必检组件 | 新机缺失时的处理 |
| --- | --- |
| SketchUp、同目录 SketchUpAPI.dll | 用 WinGet 安装 `Trimble.SketchUp.2026`，按官方安装界面完成。已有兼容版本可直接使用。自定义 `ARCH_RENDER_SKETCHUP`。 |
| Blender 4.3+、配套 64 位 Python 和 NumPy | 用 WinGet 安装 `BlenderFoundation.Blender.LTS.4.5`。用自带 Python 加载 SDK 并检查相机接口。自定义 `ARCH_RENDER_BLENDER`。 |
| uv、Python 3.12、Pillow | 用 WinGet 安装 `astral-sh.uv`，用 uv 补装 Python 3.12 并准备独立 Pillow 环境。自定义 `ARCH_RENDER_UV`。 |
| 无限画布 rhtvcli 和配套 Node.js | 从[官方安装页](https://rhtv.runninghub.cn/projects/mcp)对应的 CLI 0.7.1 build 24 发布包中只取引导程序和 CLI，核对总包及两个子包的 SHA-256，执行官方签名校验安装流程。引导程序会复用或下载匹配的 Node。检查使用 CLI 登记的运行时。 |

路径变量在本次 PowerShell 会话中指向对应 exe 的绝对路径，例如 `$env:ARCH_RENDER_BLENDER = $userProvidedBlenderExe`。

RunningHub 桌面客户端可从[官网](https://rhtv.runninghub.cn/projects/desktop)按需另装，路径可用 `ARCH_RENDER_RHTV` 指定。`checks.Desktop` 仅报告检测状态，缺失或路径无效时仍可通过必需依赖检测，`-InstallMissing` 只补装必需组件。出图和下载始终由 CLI 执行。

## 处理未通过项

- `attention` 表示已有软件残缺、版本不兼容或需检查位置。分别核实安装路径、安装器的修复选项、运行库和 SDK 兼容性。不要从第三方站点单独下载 DLL。完整性校验失败时停止该项，不绕过签名、执行策略或组织权限。修复后用 `-Full` 复查。
- 缺少 WinGet 时先核实 Windows 的[应用安装程序](https://apps.microsoft.com/detail/9nblggh4nns1)，或使用 [SketchUp](https://help.sketchup.com/en/installing-sketchup)、[Blender](https://www.blender.org/download/)、[uv](https://docs.astral.sh/uv/getting-started/installation/) 的官方安装渠道。管理员确认、第三方许可和账号登录由用户操作。仅检查可执行文件和 SDK，无法据此确认 SketchUp 许可或具体 SKP 版本兼容性。
- `account=check-login-or-network` 时先检查连接及 CLI 授权状态，避免反复安装。首次需要登录时在 Windows PowerShell 中执行 `& $envReport.paths.CLI login`，保持命令运行，让用户在官方页面核对账号与范围。不得自动退出已有账号，勿索取令牌、读取浏览器缓存或记录授权链接。完成后重跑检查。环境检测与账号登录都不代表用户授权付费出图。
