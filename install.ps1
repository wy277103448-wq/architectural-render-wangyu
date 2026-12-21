# Copy the skill. Optional local preflight never installs third-party software.
[CmdletBinding()]
param([switch]$Update,[switch]$CheckEnvironment)
$ErrorActionPreference = 'Stop'
$skill = 'architectural-render'
$codex = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$src = Join-Path $PSScriptRoot $skill
$dst = Join-Path (Join-Path $codex 'skills') $skill
$files = @('SKILL.md','agents/openai.yaml','references/blender.md',
    'references/prompt.md','references/runninghub.md','references/environment.md',
    'scripts/environment.ps1','scripts/install_runninghub.ps1','scripts/export_skp.py',
    'scripts/render_base.py','scripts/prepare_node.py','scripts/rhtv.py','scripts/rh_download.py')

function Show-SkillStartup {
    Write-Output 'Open a new Codex chat and invoke $architectural-render. First run checks all required software.'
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
Assert-OrdinaryItem $dst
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
