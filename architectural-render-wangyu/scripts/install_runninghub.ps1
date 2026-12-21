# Windows PowerShell 5.1. Dot-sourcing this file performs no installation.
# -VerifyOnly verifies the download in a disposable folder and never launches it.
function Install-CanvasDesktop {
    [CmdletBinding()]
    param([switch]$VerifyOnly)
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $tmp = (Get-Item -LiteralPath ([IO.Path]::GetTempPath())).FullName
    $work = Join-Path $tmp ('arch-rh-' + [guid]::NewGuid().ToString('N'))
    $null = New-Item -ItemType Directory -Path $work
    $tls = [Net.ServicePointManager]::SecurityProtocol
    try {
        [Net.ServicePointManager]::SecurityProtocol = $tls -bor [Net.SecurityProtocolType]::Tls12
        $base = 'https://rh-canvas-files-1252422369.cos.ap-beijing.myqcloud.com/canvas_desktop/windows'
        $manifest = Invoke-WebRequest -UseBasicParsing -Uri "$base/latest.yml" -MaximumRedirection 0 -TimeoutSec 45
        $yml = if ($manifest.Content -is [byte[]]) { [Text.Encoding]::UTF8.GetString($manifest.Content) } else { $manifest.Content }
        $name = [regex]::Matches($yml, '(?m)^path: (RHTV-[0-9]+\.[0-9]+\.[0-9]+-x64-Setup\.exe)\r?$')
        $hash = [regex]::Matches($yml, '(?m)^sha512: ([A-Za-z0-9+/]{86}==)\r?$')
        if ($name.Count -ne 1 -or $hash.Count -ne 1) { throw 'Unexpected RunningHub desktop update manifest.' }
        $expected = [BitConverter]::ToString([Convert]::FromBase64String($hash[0].Groups[1].Value)).Replace('-','')
        $file = $name[0].Groups[1].Value
        $exe = Join-Path $work $file
        Invoke-WebRequest -UseBasicParsing -Uri "$base/$file" -MaximumRedirection 0 -TimeoutSec 900 -OutFile $exe
        if ((Get-FileHash -LiteralPath $exe -Algorithm SHA512).Hash -ne $expected) { throw 'Desktop SHA512 mismatch.' }
        $signature = Get-AuthenticodeSignature -LiteralPath $exe
        $publisher = -join [char[]]@(23433,24509,28023,39532,20113,31185,25216,32929,20221,26377,38480,20844,21496)
        if ($signature.Status -ne 'Valid' -or
            $signature.SignerCertificate.GetNameInfo('SimpleName', $false) -cne $publisher -or
            (Get-Item -LiteralPath $exe).VersionInfo.ProductName -cne 'RunningHub') {
            throw 'RunningHub desktop publisher or product validation failed.'
        }
        if ($VerifyOnly) { return "Verified $file" }
        # The user interacts with setup. Do not wait on a launched desktop application.
        $setup = Start-Process -FilePath $exe -WorkingDirectory $work -PassThru
        $setup.WaitForExit()
        if ($setup.ExitCode -ne 0) { throw "RunningHub desktop setup returned $($setup.ExitCode)." }
    } finally {
        [Net.ServicePointManager]::SecurityProtocol = $tls
        $item = Get-Item -LiteralPath $work -Force
        if ($item.FullName -eq $work -and $item.Parent.FullName.TrimEnd('\') -eq $tmp.TrimEnd('\') -and
            !($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            Remove-Item -LiteralPath $item.FullName -Recurse -Force
        }
    }
}

function Install-CanvasCli {
    [CmdletBinding()]
    param([switch]$VerifyOnly)
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $tmp = (Get-Item -LiteralPath ([IO.Path]::GetTempPath())).FullName
    $work = Join-Path $tmp ('arch-rh-' + [guid]::NewGuid().ToString('N'))
    $null = New-Item -ItemType Directory -Path $work
    $tls = [Net.ServicePointManager]::SecurityProtocol
    try {
        [Net.ServicePointManager]::SecurityProtocol = $tls -bor [Net.SecurityProtocolType]::Tls12
        $url = 'https://rh-canvas-files-1252422369.cos.ap-beijing.myqcloud.com/rhtv-clients/rhtv-canvas-clients-0.7.1-build-24.zip'
        $zip = Join-Path $work 'clients.zip'
        Invoke-WebRequest -UseBasicParsing -Uri $url -MaximumRedirection 0 -TimeoutSec 120 -OutFile $zip
        if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne 'C58B9803E2641569D5337305A6E61A190153C4FD414EFA783E05D5F29686CD76') {
            throw 'RunningHub client bundle SHA256 mismatch.'
        }
        $parts = @{
            'rhtv-bootstrap-652a41e583bde89bca01.zip' = '762C09B8D94F41BDCCAB9C31CF466FC718F0363C7FDC2235048145F89733B699'
            'rhtvcli-0.7.1.zip' = 'F4A04290CFA183F28929F569B41E34086237154A5C7891B12A2EF4941193B1D1'
        }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $archive = [IO.Compression.ZipFile]::OpenRead($zip)
        try {
            foreach ($part in $parts.Keys) {
                $path = Join-Path $work $part
                [IO.Compression.ZipFileExtensions]::ExtractToFile($archive.GetEntry($part), $path)
                if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $parts[$part]) {
                    throw "RunningHub SHA256 mismatch for $part"
                }
                [IO.Compression.ZipFile]::ExtractToDirectory($path, $work)
            }
        } finally { $archive.Dispose() }
        $install = Join-Path $work 'rhtv-bootstrap-652a41e583bde89bca01\install.ps1'
        $cli = Join-Path $work 'rhtvcli-0.7.1'
        if (!(Test-Path -LiteralPath $install -PathType Leaf) -or
            !(Test-Path -LiteralPath (Join-Path $cli 'package-manifest.json') -PathType Leaf)) {
            throw 'Invalid RunningHub CLI payload.'
        }
        if ($VerifyOnly) { return 'Verified RunningHub CLI 0.7.1 build 24 and bootstrap archives.' }
        # Official bootstrap verifies signatures and selects or installs compatible Node.
        $previous = $env:PSModulePath
        try {
            $env:PSModulePath = $null
            & "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -File $install $cli install
            if ($LASTEXITCODE -ne 0) { throw "RunningHub CLI setup returned $LASTEXITCODE." }
        } finally { $env:PSModulePath = $previous }
    } finally {
        [Net.ServicePointManager]::SecurityProtocol = $tls
        $item = Get-Item -LiteralPath $work -Force
        if ($item.FullName -eq $work -and $item.Parent.FullName.TrimEnd('\') -eq $tmp.TrimEnd('\') -and
            !($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            Remove-Item -LiteralPath $item.FullName -Recurse -Force
        }
    }
}
