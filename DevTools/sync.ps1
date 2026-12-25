# Re-pull anthropics/rattle and refresh Rattle / AnTT / x86-model in place.
# Keeps each project's .git, rebuilds the NTFS junctions, then cleans up.
#
#   ./sync.ps1        (from this directory)
#
$ErrorActionPreference = 'Stop'
# this script lives in DevTools/, the repository root is one level up
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$tar  = Join-Path $root 'rattle.tar.gz'
$tmp  = Join-Path $root '_sync_tmp'

$urls = @(
    'https://gh-proxy.com/https://github.com/anthropics/rattle/archive/refs/heads/main.tar.gz',
    'https://codeload.github.com/anthropics/rattle/tar.gz/refs/heads/main'
)

Write-Host '== download'
$ok = $false
foreach ($u in $urls) {
    Write-Host "  $u"
    Remove-Item $tar -ErrorAction SilentlyContinue
    & curl.exe -sS -L --max-time 3600 -o $tar $u
    if ($LASTEXITCODE -eq 0 -and (Test-Path $tar) -and ((Get-Item $tar).Length -gt 100MB) -and
        (& tar tzf $tar 2>$null | Select-Object -First 1)) {
        $ok = $true
        break
    }
    Write-Host '  failed, trying next mirror'
}
if (-not $ok) { throw 'download failed (both mirrors)' }
Write-Host ("  ok, {0:N1} MB" -f ((Get-Item $tar).Length / 1MB))

Write-Host '== extract'
Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Path $tmp | Out-Null
& python (Join-Path $root 'tools\extract_tarball.py') $tar $tmp
if ($LASTEXITCODE -ne 0) { throw 'extract failed (dangling symlinks)' }

$src = Join-Path $tmp 'rattle-main'
$map = @(
    @{ src = 'rattle';     dst = 'Rattle' },
    @{ src = 'antt';       dst = 'AnTT' },
    @{ src = 'x86-model';  dst = 'Legacy/x86-model' }
)

Write-Host '== copy'
foreach ($m in $map) {
    $s = Join-Path $src $m.src
    $d = Join-Path $root $m.dst
    Write-Host "  $($m.src) -> $($m.dst)"
    & robocopy $s $d /MIR /XD .git /NFL /NDL /NJH /NJS /NP /R:1 /W:1 | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed for $($m.dst)" }
}

Write-Host '== junctions'
$j = @(
    @{ link = 'AnTT\mathlib\src';                target = 'AnTT\mathlib\third_party\mathlib\src' },
    @{ link = 'AnTT\mathlib\tools\port\base\ov'; target = 'AnTT\mathlib\third_party\mathlib\overrides' },
    @{ link = 'Rattle\antt\lib';                 target = 'AnTT\lib' },
    @{ link = 'Rattle\antt\port';                target = 'AnTT\port' }
)
foreach ($x in $j) {
    $link = Join-Path $root $x.link
    $tgt  = Join-Path $root $x.target
    if (Test-Path $link) { [System.IO.Directory]::Delete($link, $false) }
    New-Item -ItemType Junction -Path $link -Target $tgt | Out-Null
    Write-Host "  $($x.link) -> $($x.target)"
}

Write-Host '== status'
foreach ($m in $map) {
    Push-Location (Join-Path $root $m.dst)
    $n = (git status --short | Measure-Object).Count
    $c = (git ls-files | Measure-Object).Count
    Pop-Location
    Write-Host ("  {0,-10} files={1,-6} dirty={2}" -f $m.dst, $c, $n)
}

Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item $tar -Force -ErrorAction SilentlyContinue
Write-Host 'done'
