param([switch]$TestInstaller)

$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$version = (& python -c "from xmeltunnel import __version__; print(__version__)").Trim()
if ($LASTEXITCODE -ne 0 -or !$version) { throw 'Cannot find application version' }
$dist = (Resolve-Path -LiteralPath 'dist').Path

function Assert-ReleaseFile([string]$Path) {
    $file = Get-Item -LiteralPath $Path
    if ($file.VersionInfo.ProductVersion.Trim() -ne $version) {
        throw "Unexpected version in $($file.Name)"
    }
}

foreach ($name in @('XmelTunnel.exe', 'XmelTunnel-Setup.exe')) {
    $path = Join-Path $dist $name
    Assert-ReleaseFile $path
    $expected = ((Get-Content -LiteralPath "$path.sha256" -Raw).Trim() -split '\s+')[0]
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $expected) {
        throw "Checksum mismatch in $name"
    }
}

# The smoke test builds real Qt windows and never starts the VPN engine.
$scratch = Join-Path ([IO.Path]::GetTempPath()) ('xmeltunnel-release-' + [Guid]::NewGuid().ToString('N'))
foreach ($folder in @('appdata', 'localappdata', 'profile')) {
    New-Item -ItemType Directory -Path (Join-Path $scratch $folder) | Out-Null
}
$env:APPDATA = Join-Path $scratch 'appdata'
$env:LOCALAPPDATA = Join-Path $scratch 'localappdata'
$env:USERPROFILE = Join-Path $scratch 'profile'
$env:QT_QPA_PLATFORM = 'offscreen'

function Test-Executable([string]$Path) {
    Assert-ReleaseFile $Path
    $process = Start-Process -FilePath $Path -ArgumentList '--self-test' -WorkingDirectory $scratch -WindowStyle Hidden -PassThru
    if (!$process.WaitForExit(60000)) {
        $process.Kill()
        throw "Self-test timed out in $Path"
    }
    if ($process.ExitCode -ne 0) { throw "Self-test failed with exit code $($process.ExitCode)" }
    Write-Host "Self-test passed for $Path"
}

Test-Executable (Join-Path $dist 'XmelTunnel.exe')
Test-Executable (Join-Path $dist 'XmelTunnel\XmelTunnel.exe')

if ($TestInstaller) {
    if ($env:GITHUB_ACTIONS -ne 'true') {
        throw 'Installer testing is intended for the clean GitHub Actions runner'
    }
    $target = Join-Path $scratch 'installed'
    $setup = Join-Path $dist 'XmelTunnel-Setup.exe'
    $arguments = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/XTNORESTART=1', "/DIR=""$target""", '/TASKS=""')
    $process = Start-Process -FilePath $setup -ArgumentList $arguments -WindowStyle Hidden -PassThru
    if (!$process.WaitForExit(120000)) {
        $process.Kill()
        throw 'Test installation timed out'
    }
    if ($process.ExitCode -ne 0) { throw "Test installation failed with exit code $($process.ExitCode)" }
    Test-Executable (Join-Path $target 'XmelTunnel.exe')
}
