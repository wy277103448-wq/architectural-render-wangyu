# Windows PowerShell 5.1+. No dependency on Python, Node or a package manager to start.
[CmdletBinding()]
param([switch]$Full, [switch]$Offline, [switch]$InstallMissing, [switch]$Json, [switch]$PassThru)
$ErrorActionPreference = 'Stop'
$script:stateFile = Join-Path $env:LOCALAPPDATA 'Codex\architectural-render-wangyu-v2\readiness.json'
$script:canvas = Join-Path $HOME '.runninghub-canvas'
$script:probeFile = $PSCommandPath
$script:packages = [ordered]@{
    SketchUp = 'Trimble.SketchUp.2026'
    Blender  = 'BlenderFoundation.Blender.LTS.4.5'
    uv       = 'astral-sh.uv'
}
$script:pillowArgs = @('run','--no-project','--python','3.12','--with','pillow','python','-I','-B','-X','utf8','-c',
    'import sys,struct,PIL,PIL.Image;assert sys.version_info[:2]==(3,12) and struct.calcsize(chr(80))==8;print(PIL.__version__)')

function Find-RenderProgram([string]$Name, [string[]]$Patterns, [string]$Override, [switch]$Optional) {
    if ($Override) {
        if (Test-Path -LiteralPath $Override -PathType Leaf -ErrorAction SilentlyContinue) {
            return (Get-Item -LiteralPath $Override).FullName
        }
        if ($Optional) { return }
        throw "Invalid explicit location for $Name. Check the ARCH_RENDER_* variable."
    }
    foreach ($pattern in $Patterns) {
        $found = Get-Item -Path $pattern -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -First 1
        if ($found) { return $found.FullName }
    }
    foreach ($hive in @('HKCU:', 'HKLM:')) {
        $key = Get-Item -LiteralPath "$hive\Software\Microsoft\Windows\CurrentVersion\App Paths\$Name" -ErrorAction SilentlyContinue
        if ($key) {
            $path = [string]$key.GetValue('')
            $path = $path.Trim('"')
            if ($path -and (Test-Path -LiteralPath $path -PathType Leaf)) { return $path }
        }
    }
    $cmd = Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd) { return $cmd.Source }
}

function Get-RenderPaths {
    $pf = $env:ProgramFiles
    $apps = "$env:LOCALAPPDATA\Programs"
    $su = Find-RenderProgram SketchUp.exe @("$pf\SketchUp\SketchUp *\SketchUp\SketchUp.exe","$pf\SketchUp\SketchUp *\SketchUp.exe","$apps\SketchUp\SketchUp *\SketchUp\SketchUp.exe","$apps\SketchUp\SketchUp *\SketchUp.exe") $env:ARCH_RENDER_SKETCHUP
    $bl = Find-RenderProgram blender.exe @("$pf\Blender Foundation\Blender *\blender.exe","$apps\Blender Foundation\Blender *\blender.exe") $env:ARCH_RENDER_BLENDER
    $sdk = if ($su) { Join-Path (Split-Path $su) 'SketchUpAPI.dll' }
    $bp = if ($bl) {
        $folder = [System.Management.Automation.WildcardPattern]::Escape((Split-Path $bl))
        (Get-Item -Path "$folder\*\python\bin\python.exe" -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -First 1).FullName
    }
    $uv = Find-RenderProgram uv.exe @("$env:LOCALAPPDATA\Microsoft\WinGet\Links\uv.exe",
        "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\astral-sh.uv_*\uv.exe","$HOME\.local\bin\uv.exe") $env:ARCH_RENDER_UV
    $app = Find-RenderProgram RHTV.exe @("$apps\RHTV\RHTV.exe","$pf\RHTV\RHTV.exe") $env:ARCH_RENDER_RHTV -Optional
    $reg = "$script:canvas\installations.json"
    $entry = $null
    if (Test-Path -LiteralPath $reg -PathType Leaf) {
        try { $entry = (Get-Content -Raw -LiteralPath $reg -Encoding UTF8 | ConvertFrom-Json).entries.'cli:default' }
        catch { $entry = $null }
    }
    # The registered runtime, not necessarily the first node.exe on PATH, runs rhtv.py.
    return [ordered]@{
        SketchUp=$su; API=$sdk; Blender=$bl; BlenderPython=$bp; uv=$uv
        Desktop=$app; Node=$entry.node; CLI="$script:canvas\bin\rhtvcli.cmd"
        Launcher="$script:canvas\bin\rhtvcli.mjs"; Registry=$reg
    }
}

function Invoke-RenderProbe([string]$Exe,[string[]]$Params) {
    # Suppress native diagnostics: neither a CLI account body nor login data belong in reports.
    $ErrorActionPreference = 'Continue'
    $previous = $env:PSModulePath
    try {
        if ($Exe -like '*rhtvcli.cmd') { $env:PSModulePath = $null }
        $output = & $Exe @Params 2>$null
        if ($LASTEXITCODE -eq 0) { return ($output -join [Environment]::NewLine).Trim() }
    } catch { return $null }
    finally { $env:PSModulePath = $previous }
}

function Get-RenderSignature($Paths) {
    $rows = foreach ($file in @($script:probeFile) + @($Paths.Values)) {
        if ($file -and (Test-Path -LiteralPath $file -PathType Leaf)) {
            $info = Get-Item -LiteralPath $file
            "$file|$($info.Length)|$($info.LastWriteTimeUtc.Ticks)"
        } else { '-' }
    }
    $hash = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($hash.ComputeHash([Text.Encoding]::UTF8.GetBytes(($rows -join '|')))) }
    finally { $hash.Dispose() }
}

function Get-CanvasAccount([string]$Cli) {
    $body = Invoke-RenderProbe $Cli @('account','--json')
    if ($body) {
        try {
            $result = $body | ConvertFrom-Json
            if ($result.ok -eq $true -and $null -ne $result.data) { return 'ok' }
        } catch {}
    }
    return 'check-login-or-network'
}

function Get-RenderReport([switch]$Force, [switch]$LocalOnly) {
    $paths = Get-RenderPaths
    $signature = Get-RenderSignature $paths
    $cached = $null
    if (!$Force -and (Test-Path -LiteralPath $script:stateFile -PathType Leaf)) {
        try { $cached = Get-Content -LiteralPath $script:stateFile -Raw | ConvertFrom-Json } catch {}
    }
    $fast = $cached.signature -ceq $signature -and $cached.schema -eq 1
    $checks = [ordered]@{}
    $versions = @{}
    foreach ($name in @('SketchUp','API','Blender','BlenderPython','uv','Node','CLI')) {
        $path = $paths[$name]
        $checks[$name] = if ($path -and (Test-Path -LiteralPath $path -PathType Leaf)) { 'ok' } else { 'missing' }
    }
    if (!(Test-Path -LiteralPath $paths.Launcher -PathType Leaf) -and $checks.CLI -eq 'ok') { $checks.CLI = 'repair' }
    $desktop = if ($paths.Desktop) { Get-Item -LiteralPath $paths.Desktop -ErrorAction SilentlyContinue }
    $checks.Desktop = if ($desktop) {
        if ($desktop.VersionInfo.ProductName -eq 'RunningHub') { 'ok' } else { 'check-product' }
    } elseif ($env:ARCH_RENDER_RHTV) { 'invalid-path' } else { 'missing' }
    if ($fast) {
        foreach ($prop in $cached.versions.PSObject.Properties) { $versions[$prop.Name] = $prop.Value }
    } else {
        if ($checks.SketchUp -eq 'ok') {
            $versions.SketchUp = (Get-Item -LiteralPath $paths.SketchUp).VersionInfo.ProductVersion
        }
        if ($checks.Blender -eq 'ok') {
            $v = Invoke-RenderProbe $paths.Blender @('--version')
            if ($v -match '^Blender (\d+\.\d+\.\d+)') {
                $versions.Blender = $Matches[1]
                if ([version]$versions.Blender -lt [version]'4.3') { $checks.Blender = 'needs-4.3+' }
            } else { $checks.Blender = 'repair' }
        }
        if ($checks.uv -eq 'ok') {
            $v = Invoke-RenderProbe $paths.uv @('--version')
            if ($v -match '^uv ([0-9.]+)') { $versions.uv = $Matches[1] } else { $checks.uv = 'repair' }
        }
        if ($checks.Node -eq 'ok') {
            $v = Invoke-RenderProbe $paths.Node @('--version')
            if ($v -match '^v(\d+\.\d+\.\d+)$') { $versions.Node = $Matches[1] } else { $checks.Node = 'repair' }
        }
        if ($checks.CLI -eq 'ok') {
            $v = Invoke-RenderProbe $paths.CLI @('--version')
            if ($v -match '^rhtvcli (\d+\.\d+\.\d+)') { $versions.CLI = $Matches[1] } else { $checks.CLI = 'repair' }
        }
        if ($versions.CLI -eq '0.7.1' -and $versions.Node) {
            $nv = [version]$versions.Node
            if (!(($nv.Major -eq 22 -and $nv -ge [version]'22.23.4') -or
                  ($nv.Major -eq 24 -and $nv -ge [version]'24.22.1'))) { $checks.Node = 'incompatible' }
        }
    }
    if ($desktop) { $versions.Desktop = $desktop.VersionInfo.ProductVersion }
    # Import packages even on a cache hit, since they can be removed independently.
    if ($checks.BlenderPython -eq 'ok') {
        $argsPy = @('-I','-B','-X','utf8','-c')
        $numpy = Invoke-RenderProbe $paths.BlenderPython ($argsPy + 'import struct,numpy;assert struct.calcsize(chr(80))==8;print(numpy.__version__)')
        if ($numpy) { $versions.BlenderPython = "NumPy $numpy" } else { $checks.BlenderPython = 'check-numpy-x64' }
        if ($checks.API -eq 'ok') {
            $load = 'import os,sys,ctypes;p=sys.argv[1];d=os.add_dll_directory(os.path.dirname(p));s=ctypes.CDLL(p);s.SUModelCreateFromFile;s.SUCameraGetOrientation;print(1)'
            if ((Invoke-RenderProbe $paths.BlenderPython ($argsPy + @($load,$paths.API))) -ne '1') { $checks.API = 'check-sdk-runtime' }
        }
    } elseif ($checks.API -eq 'ok') { $checks.API = 'pending-blender' }
    $checks.Python = 'pending-uv'
    $checks.Pillow = 'pending-python'
    if ($checks.uv -eq 'ok') {
        $py = Invoke-RenderProbe $paths.uv @('python','find','--offline','--no-python-downloads','--no-project','3.12')
        if ($py -and (Test-Path -LiteralPath $py -PathType Leaf)) {
            $paths.Python = $py
            $checks.Python = 'ok'
            $versions.Python = '3.12'
            $pil = Invoke-RenderProbe $paths.uv (@('--offline','--no-python-downloads') + $script:pillowArgs)
            if ($pil -match '^\d+\.\d+\.\d+') { $checks.Pillow = 'ok'; $versions.Pillow = $pil }
            else { $checks.Pillow = 'missing' }
        } else { $checks.Python = 'missing' }
    }
    $localReady = @($checks.Keys | Where-Object { $_ -ne 'Desktop' -and $checks[$_] -ne 'ok' }).Count -eq 0
    $account = 'pending-cli'
    if ($LocalOnly) { $account = 'not-checked' }
    elseif ($checks.CLI -eq 'ok' -and $checks.Node -eq 'ok') { $account = Get-CanvasAccount $paths.CLI }
    if ($localReady -and !$fast) {
        # Only a successful local check is cached. Never cache authentication, account or project state.
        $cacheDir = Split-Path $script:stateFile
        try {
            [void][IO.Directory]::CreateDirectory($cacheDir)
            $record = @{schema=1; signature=$signature; versions=$versions} | ConvertTo-Json -Compress
            [IO.File]::WriteAllText($script:stateFile,$record)
        } catch { Write-Warning 'Cannot cache the check. Next run will perform a full check.' }
    } elseif (!$localReady -and (Test-Path -LiteralPath $script:stateFile -PathType Leaf)) {
        Remove-Item -LiteralPath $script:stateFile -ErrorAction SilentlyContinue
    }
    $plan = @(Get-RenderPlan $checks)
    $attention = @(
        foreach ($component in $checks.Keys) {
            $status = $checks[$component]
            if ($status -eq 'ok' -or $status -like 'pending-*' -or $component -in $plan) { continue }
            if ($component -eq 'Desktop') {
                if ($status -ne 'missing') { "Desktop (optional: $status)" }
                continue
            }
            if ($component -eq 'API' -and 'SketchUp' -in $plan) { continue }
            if ($component -eq 'BlenderPython' -and 'Blender' -in $plan) { continue }
            if ($component -in @('CLI','Node') -and 'CLI+Node' -in $plan) { continue }
            "$component ($status)"
        }
    )
    [pscustomobject]@{
        mode=$(if ($fast) {'quick'} else {'full'}); checks=$checks; versions=$versions; paths=$paths
        localReady=$localReady; account=$account; ready=($localReady -and $account -eq 'ok')
        plan=$plan; attention=$attention; installErrors=@()
    }
}

function Get-RenderPlan($Checks) {
    foreach ($name in $script:packages.Keys) {
        if ($Checks[$name] -eq 'missing') { $name }
    }
    if ($Checks.uv -in @('ok','missing')) {
        if ($Checks.Python -ne 'ok') { 'Python' }
        if ($Checks.Pillow -ne 'ok') { 'Pillow' }
    }
    if ($Checks.CLI -eq 'missing' -or $Checks.Node -eq 'missing') { 'CLI+Node' }
}

function Write-SetupOutput {
    process { if (!$Json -and !$PassThru) { $_ | Out-Host } }
}

function Install-RenderComponent([string]$Name,$Report) {
    if ($script:packages.Contains($Name)) {
        $manager = Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (!$manager) { throw 'Windows App Installer (winget) is unavailable. See references/environment.md.' }
        $options = @('install','--exact','--id',$script:packages[$Name],'--source','winget','--architecture','x64',
            '--no-upgrade','--accept-source-agreements','--accept-package-agreements')
        if ($Name -eq 'SketchUp') { $options += '--interactive' }
        else { $options += @('--silent','--disable-interactivity') }
        & $manager.Source @options | Write-SetupOutput
        if ($LASTEXITCODE -ne 0) { throw "winget returned $LASTEXITCODE for $Name." }
        return
    }
    switch ($Name) {
        'Python' {
            if ($Report.checks.uv -ne 'ok') { throw 'Waiting for uv.' }
            & $Report.paths.uv python install 3.12 | Write-SetupOutput
            if ($LASTEXITCODE -ne 0) { throw 'uv could not install Python 3.12.' }
        }
        'Pillow' {
            if ($Report.checks.Python -ne 'ok') { throw 'Waiting for Python 3.12.' }
            if (!(Invoke-RenderProbe $Report.paths.uv $script:pillowArgs)) { throw 'Cannot prepare the isolated Pillow environment.' }
        }
        'CLI+Node' { Install-CanvasCli | Write-SetupOutput }
        default { throw 'Unknown installation action.' }
    }
}

function Invoke-RenderSetup {
    [CmdletBinding()]
    param([switch]$Force,[switch]$LocalOnly,[switch]$Install)
    if ($Install -and $LocalOnly) { throw 'Cannot install in offline mode.' }
    if (![Environment]::Is64BitProcess -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw 'Run in Windows x64 PowerShell.' }
    if (!$Install) { return Get-RenderReport -Force:$Force -LocalOnly:$LocalOnly }
    . (Join-Path $PSScriptRoot 'install_runninghub.ps1')
    $report = Get-RenderReport -Force -LocalOnly
    $failures = @()
    # Freeze the original plan. A successful install may also satisfy later checks.
    foreach ($action in $report.plan) {
        if ($action -notin $report.plan) { continue }
        try { Install-RenderComponent $action $report }
        catch { $failures += "$action - $($_.Exception.Message)" }
        $report = Get-RenderReport -Force -LocalOnly
        if ($action -in $report.plan -and !($failures -like "$action - *")) {
            $failures += "$action - Still missing after setup. Check installer, location and reboot requirements."
        }
    }
    $result = Get-RenderReport -Force
    $result.installErrors = $failures
    return $result
}

if ($MyInvocation.InvocationName -ne '.') {
    $report = Invoke-RenderSetup -Force:$Full -LocalOnly:$Offline -Install:$InstallMissing
    if ($PassThru) { return $report }
    if ($Json) { $report | ConvertTo-Json -Depth 6 }
    else {
        "Windows x64 | $($report.mode) check"
        $report.checks.Keys | ForEach-Object {
            $label = if ($_ -eq 'Desktop') { 'Desktop (optional)' } else { $_ }
            [pscustomobject]@{Component=$label; Status=$report.checks[$_]; Version=$report.versions[$_]}
        } | Format-Table -AutoSize | Out-Host
        "RunningHub account: $($report.account)"
        if ($report.plan.Count) { "Install plan: $($report.plan -join ', ')" }
        if ($report.attention.Count) { "Inspect or repair: $($report.attention -join ', ')" }
        foreach ($msg in $report.installErrors) { Write-Warning $msg }
        "Local ready: $($report.localReady) | Online ready: $($report.ready)"
    }
    if (!$report.localReady) { exit 2 }
    if (!$Offline -and !$report.ready) { exit 3 }
    exit 0
}
