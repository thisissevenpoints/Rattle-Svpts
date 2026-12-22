# Build antt and antt-core for Windows, without touching PATH.
#
#   ./build-windows.ps1
#   ./build-windows.ps1 -Release
#
$ErrorActionPreference = 'Stop'
param(
    [switch]$Release
)

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$toolchain = Join-Path $env:USERPROFILE '.rustup\toolchains\nightly-2026-08-15-x86_64-pc-windows-msvc\bin'

if (-not (Test-Path (Join-Path $toolchain 'cargo.exe'))) {
    Write-Host 'the pinned toolchain is not installed; running rustup'
    & rustup.exe toolchain install nightly-2026-08-15 --profile minimal
    if ($LASTEXITCODE -ne 0) { throw 'rustup failed' }
}

$env:PATH = "$toolchain;$env:PATH"
Push-Location $root
try {
    if ($Release) {
        & cargo build --release -p antt -p antt-core
    } else {
        & cargo build -p antt -p antt-core
    }
    if ($LASTEXITCODE -ne 0) { throw 'cargo failed' }
}
finally {
    Pop-Location
}

$profile = if ($Release) { 'release' } else { 'debug' }
Get-ChildItem (Join-Path $root "target\$profile\antt*.exe") |
    Select-Object Name, @{ n = 'MiB'; e = { [math]::Round($_.Length / 1MB, 1) } } |
    Format-Table -AutoSize
