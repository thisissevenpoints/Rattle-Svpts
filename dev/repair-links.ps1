# Rebuilds the one junction this repository needs.
#
# `cargo miri`'s runner hard-codes `<workspace>/target`, so `rust-backend/miri/target`
# has to exist. It points at `temp/rust-backend/miri`, which is where every other
# build product goes.
#
# A junction stores an **absolute** path — `mklink /J` resolves a relative one to
# absolute, and there is no relative form to store. So moving the repository breaks
# it, and this script is the repair: run it after moving, or after cloning.
#
# It is safe to run repeatedly: it removes the link and recreates it.

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$link = Join-Path $root "rust-backend\miri\target"
$target = Join-Path $root "temp\rust-backend\miri"

if (-not (Test-Path $target)) {
    New-Item -ItemType Directory -Path $target -Force | Out-Null
}

if (Test-Path $link) {
    $item = Get-Item $link -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        # Removing a link leaves its target alone.
        cmd /c rmdir "`"$link`"" | Out-Null
        Write-Host "removed the old link"
    } else {
        throw "$link exists and is not a link; refusing to replace it."
    }
}

New-Item -ItemType Junction -Path $link -Target $target | Out-Null

$now = (Get-Item $link -Force).Target
Write-Host "linked $link"
Write-Host "     -> $now"
if ($now -ne $target) {
    Write-Host "warning: the target resolves somewhere else than expected." -ForegroundColor Yellow
}
