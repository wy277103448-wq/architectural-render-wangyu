# Install the massing skill alongside the shared Wangyu V2 tools. No external calls.
[CmdletBinding()]
param([switch]$Update)
$ErrorActionPreference = 'Stop'
$codex = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$root = Join-Path $codex 'skills'
$name = 'wangyu-massing-design'
$source = Join-Path $PSScriptRoot $name
$target = Join-Path $root $name
$shared = Join-Path $root 'architectural-render-wangyu-v2'
$files = @('SKILL.md','agents/openai.yaml','references/base.md','references/render.md','scripts/massing.py')

function Assert-PlainPath([string]$Path) {
    if ((Test-Path -LiteralPath $Path) -and
            ((Get-Item -LiteralPath $Path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Check the linked path before installing: $Path"
    }
}
foreach ($p in @($root,$shared,$source,$target)) { Assert-PlainPath $p }
if ([IO.Path]::GetFullPath($source) -eq [IO.Path]::GetFullPath($target)) {
    throw 'Run from a separate checkout or extracted package.'
}
if (Test-Path -LiteralPath $target) {
    $manifest = Join-Path $target 'SKILL.md'
    if (!(Test-Path -LiteralPath $manifest -PathType Leaf) -or
            !(Select-String -LiteralPath $manifest -Encoding UTF8 -Pattern '^name:\s*wangyu-massing-design\s*$' -Quiet)) {
        throw "Unrecognized existing folder: $target"
    }
}
$changed = foreach ($f in $files) {
    $src = Join-Path $source $f
    $dst = Join-Path $target $f
    foreach ($p in @($src,$dst)) {
        Assert-PlainPath (Split-Path -Parent $p)
        Assert-PlainPath $p
    }
    if (!(Test-Path -LiteralPath $src -PathType Leaf)) { throw "Incomplete package: $f" }
    if (!(Test-Path -LiteralPath $dst -PathType Leaf) -or
            (Get-FileHash -LiteralPath $src).Hash -ne (Get-FileHash -LiteralPath $dst).Hash) { $f }
}
if ($changed -and (Test-Path -LiteralPath $target) -and !$Update) {
    throw "Use -Update to back up and update $target"
}

# Keep the existing V2 installer in charge of backup and validation. Never downgrade a later release.
$sharedManifest = Join-Path $shared 'SKILL.md'
$installShared = !(Test-Path -LiteralPath $shared)
if (!$installShared) {
    $text = Get-Content -LiteralPath $sharedManifest -Raw -Encoding UTF8
    if ($text -notmatch '(?m)^name:\s*architectural-render-wangyu-v2\s*$' -or
            $text -notmatch 'Wangyu V(\d+\.\d+\.\d+)') {
        throw "Cannot identify the installed V2 version: $sharedManifest"
    }
    $installShared = [version]$Matches[1] -lt [version]'2.7.1'
}
if ($installShared) {
    & (Join-Path $PSScriptRoot 'install-v2.ps1') -Update:$Update
}
foreach ($tool in @('prepare_node.py','validate_prompt.py','rhtv.py','verify_render.py',
                     'environment.ps1','export_skp.py','render_base.py','gimp_finish.py','rh_download.py')) {
    if (!(Test-Path -LiteralPath (Join-Path $shared "scripts/$tool") -PathType Leaf)) {
        throw "Missing $tool. Repair the shared tools with install-v2.ps1 -Update."
    }
}
$backup = Join-Path (Join-Path $codex 'skill-backups') ($name + '-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
foreach ($f in $changed) {
    $dst = Join-Path $target $f
    if (Test-Path -LiteralPath $dst -PathType Leaf) {
        $saved = Join-Path $backup $f
        [void][IO.Directory]::CreateDirectory((Split-Path -Parent $saved))
        [IO.File]::Copy($dst,$saved,$false)
    }
}
if (Test-Path -LiteralPath $backup) { Write-Output "Backup: $backup" }
foreach ($f in $changed) {
    $src = Join-Path $source $f
    $dst = Join-Path $target $f
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $dst))
    [IO.File]::Copy($src,$dst,$Update.IsPresent)
    if ((Get-FileHash -LiteralPath $src).Hash -ne (Get-FileHash -LiteralPath $dst).Hash) {
        throw "Copy failed: $f"
    }
}
Write-Output "Ready: $target"
Write-Output 'Open a new Codex chat and invoke $wangyu-massing-design.'
