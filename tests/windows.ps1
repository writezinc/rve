# Builds every RVE example and test on Windows and runs what needs no screen.
# It needs Zinc, and these from MSYS2 (CLANG64), with its bin folder on PATH:
#   clang lld llvm-tools sdl3 pango cairo fontconfig glib2
# Set $env:ZINC to use a Zinc that is not on PATH.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$zinc = if ($env:ZINC) { $env:ZINC } else { 'zinc' }
$out = Join-Path $root 'build\windows'
New-Item -ItemType Directory -Force $out | Out-Null
$env:SDL_VIDEO_DRIVER = 'dummy'
$env:SDL_AUDIO_DRIVER = 'dummy'
$env:SDL_RENDER_DRIVER = 'software'

function Invoke-Zinc {
    & $zinc @args
    if ($LASTEXITCODE) { throw "zinc $args failed" }
}
function Invoke-Test([string]$name) {
    Write-Host "== $name"
    & "$out\$name.exe" @args
    if ($LASTEXITCODE) { throw "$name failed with $LASTEXITCODE" }
}
function Assert-File($path) {
    if (!(Test-Path $path) -or !(Get-Item $path).Length) { throw "$path was not written" }
}
function Build-Package($dir) {
    $name = Split-Path -Leaf $dir
    Write-Host "== build $name"
    Invoke-Zinc build --offline --locked (Join-Path $root $dir) -o "$out\$name.exe"
}
function Build-File($file) {
    $name = [IO.Path]::GetFileNameWithoutExtension($file)
    Write-Host "== build $name"
    Invoke-Zinc (Join-Path $root $file) -o "$out\$name.exe"
}

foreach ($name in 'animation', 'calculator', 'calculator_format', 'calculator_history', 'grapheme',
        'repaint', 'virtual', 'virtual_scroll', 'scroll_index', 'scroll_drag', 'wheel', 'layout') {
    Build-File "tests\rve_$name.zn"
    Invoke-Test "rve_$name"
}
Build-File 'tests\rve_inspection_format.zn'
Invoke-Test 'rve_inspection_format' "$out\format.snapshot"

$env:RVE_SCROLL_SNAPSHOT = "$out\scroll.bmp"
foreach ($name in 'rve-smoke', 'rve-controls', 'rve-scroll', 'rve-tabs', 'rve-textarea', 'rve-virtual-events') {
    Build-Package "tests\packages\$name"
    Invoke-Test $name
}
Build-Package 'tests\packages\rve-inspection-live'
Invoke-Test 'rve-inspection-live' "$out\watch" "$out\replacement"

Build-Package 'examples\rve-order'
$env:RVE_ORDER_SNAPSHOT = "$out\order.bmp"
$env:RVE_INSPECT_SNAPSHOT = "$out\order.inspect"
Invoke-Test 'rve-order'
Assert-File "$out\order.bmp"
Assert-File "$out\order.inspect"
Build-Package 'examples\rve-inspector'
$env:RVE_INSPECTOR_CAPTURE = "$out\inspector.bmp"
Invoke-Test 'rve-inspector' "$out\order.inspect"
Assert-File "$out\inspector.bmp"
Build-Package 'examples\rve-calculator'
$env:RVE_CALCULATOR_CAPTURE = "$out\calculator.bmp"
Invoke-Test 'rve-calculator'
Assert-File "$out\calculator.bmp"
Build-Package 'examples\rve-virtual'
$env:RVE_VIRTUAL_CAPTURE = "$out\virtual.bmp"
Invoke-Test 'rve-virtual'
Assert-File "$out\virtual.bmp"

Build-File 'tests\rve_stage.zn'
$env:RVE_STAGE_TEST_SHOT = "$out\stage.bmp"
Invoke-Test 'rve_stage'
Build-Package 'examples\rve-stage'
$env:RVE_STAGE_SHOT = "$out\page.bmp"
Invoke-Test 'rve-stage'
Assert-File "$out\page.bmp"
Write-Host 'RVE passed on Windows'
