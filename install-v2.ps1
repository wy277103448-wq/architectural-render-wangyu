# Wangyu V2. Installs alongside the original. No SketchUp registration or software installs.
[CmdletBinding()]
param([switch]$Update,[switch]$CheckEnvironment)
$ErrorActionPreference = 'Stop'
$skill = 'architectural-render-wangyu-v2'
$codex = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$src = Join-Path $PSScriptRoot $skill
$dst = Join-Path (Join-Path $codex 'skills') $skill
$files = @(
    'SKILL.md',
    'agents/openai.yaml',
    'assets/compare.html',
    'assets/hdri/LICENSE.txt',
    'assets/hdri/kloofendal_misty_morning_puresky_2k.hdr',
    'examples/daylight.json',
    'examples/exterior_golden.json',
    'examples/interior_golden.json',
    'extras/WangyuSafeFrame.rbz',
    'extras/WangyuSafeFrame_安装说明.md',
    'references/blender.md',
    'references/environment.md',
    'references/optional.md',
    'references/prompt-interior.md',
    'references/prompt.md',
    'references/runninghub.md',
    'references/verify.md',
    'references/zhenzhen-mcp.md',
    'scripts/api_render.py',
    'scripts/camera_utils.py',
    'scripts/environment.ps1',
    'scripts/export_skp.py',
    'scripts/frame_math.py',
    'scripts/gimp_finish.py',
    'scripts/install_runninghub.ps1',
    'scripts/prepare_node.py',
    'scripts/refresh_cameras.py',
    'scripts/render_base.py',
    'scripts/rh_download.py',
    'scripts/rhtv.py',
    'scripts/validate_prompt.py',
    'scripts/verify_render.py',
    'scripts/zhenzhen_mcp.py'
)

function Show-SkillStartup {
    Write-Output 'Open a new Codex chat and invoke $architectural-render-wangyu-v2. First run checks all required software.'
    Write-Output ("Optional SketchUp extension saved at " + (Join-Path $dst 'extras/WangyuSafeFrame.rbz'))
    Write-Output 'To install or update it in SketchUp, use Extension Manager and restart SketchUp.'
    if ($CheckEnvironment) {
        & (Join-Path $dst 'scripts/environment.ps1') -Offline
        if ($LASTEXITCODE -ne 0) { Write-Warning 'Skill installed. Some local requirements are missing. See references/environment.md.' }
    }
}

function Get-SkillFileHash([string]$File) {
    return (Get-FileHash -LiteralPath $File -Algorithm SHA256).Hash
}
function Assert-OrdinaryItem([string]$File) {
    if ((Test-Path -LiteralPath $File) -and
            ((Get-Item -LiteralPath $File -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Check the linked path before installing: $File"
    }
}
Assert-OrdinaryItem $src
Assert-OrdinaryItem (Split-Path -Parent $dst)
Assert-OrdinaryItem $dst
Assert-OrdinaryItem (Join-Path $src 'assets')
Assert-OrdinaryItem (Join-Path $dst 'assets')
if ([IO.Path]::GetFullPath($src) -eq [IO.Path]::GetFullPath($dst)) {
    throw 'Run the installer from a separate checkout or extracted package.'
}

$changed = @()
foreach ($f in $files) {
    $a = Join-Path $src $f
    $b = Join-Path $dst $f
    foreach ($item in @($a,$b)) {
        Assert-OrdinaryItem (Split-Path -Parent $item)
        Assert-OrdinaryItem $item
    }
    if (!(Test-Path -LiteralPath $a -PathType Leaf)) { throw "Missing package file: $f" }
    if (!(Test-Path -LiteralPath $b -PathType Leaf) -or ((Get-SkillFileHash $a) -ne (Get-SkillFileHash $b))) {
        $changed += $f
    }
}
if ($changed.Count -eq 0) {
    Write-Output "Already installed: $dst"
    Show-SkillStartup
    return
}
if (Test-Path -LiteralPath $dst) {
    if (!$Update) { throw "A different version exists in $dst. Use -Update to back up and update its managed files." }
    if (!(Test-Path -LiteralPath (Join-Path $dst 'SKILL.md') -PathType Leaf) -or
            !(Select-String -LiteralPath (Join-Path $dst 'SKILL.md') -Encoding UTF8 -Pattern '^name:\s*architectural-render-wangyu-v2\s*$' -Quiet)) {
        throw "Unrecognized existing folder: $dst"
    }
    $backup = Join-Path (Join-Path $codex 'skill-backups') ($skill + '-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
    foreach ($f in $changed) {
        $old = Join-Path $dst $f
        if (Test-Path -LiteralPath $old -PathType Leaf) {
            $copy = Join-Path $backup $f
            [void][IO.Directory]::CreateDirectory((Split-Path -Parent $copy))
            [IO.File]::Copy($old, $copy, $false)
        }
    }
    if (Test-Path -LiteralPath $backup) { Write-Output "Backup: $backup" }
}
foreach ($f in $changed) {
    $a = Join-Path $src $f
    $b = Join-Path $dst $f
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $b))
    [IO.File]::Copy($a, $b, $Update.IsPresent)
    if ((Get-SkillFileHash $a) -ne (Get-SkillFileHash $b)) { throw "Copy failed: $f" }
}
Write-Output "Installed: $dst"
Show-SkillStartup
