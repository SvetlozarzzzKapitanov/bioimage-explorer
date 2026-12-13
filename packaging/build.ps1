# Builds the standalone app: <parent folder>\BioImage Explorer\BioImage Explorer.exe
# with the data, the gallery indexes and the network weights next to it.
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$out = Split-Path $project -Parent
$dist = Join-Path $out 'BioImage Explorer'
$py = Join-Path $project '.venv\Scripts\python.exe'
Set-Location -LiteralPath $project

function Copy-Tree($source, $target, $filter = '*', $exclude = @()) {
    if (-not (Test-Path -LiteralPath $source)) { return }
    $arguments = @($source, $target, $filter, '/E', '/NFL', '/NDL', '/NJH', '/NJS', '/NP')
    if ($exclude) { $arguments += @('/XD') + $exclude }
    robocopy @arguments | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "Копирането на $source не успя ($LASTEXITCODE)." }
}

Write-Host '=== PyInstaller' -ForegroundColor Cyan
& $py -m pip install --disable-pip-version-check -q pyinstaller
if ($LASTEXITCODE) { throw 'Инсталирането на PyInstaller не успя.' }
Push-Location (Join-Path $project 'packaging')
& $py -m PyInstaller --noconfirm --clean --log-level WARN `
    --workpath (Join-Path $env:TEMP 'bioimage-build') --distpath $out bioimage.spec
$code = $LASTEXITCODE
Pop-Location
if ($code) { throw 'PyInstaller не успя.' }

Write-Host '=== Данни, индекси и тегла' -ForegroundColor Cyan
foreach ($collection in Get-ChildItem -LiteralPath (Join-Path $project 'dataset') -Directory) {
    if (-not (Test-Path -LiteralPath (Join-Path $collection.FullName 'collection.json'))) { continue }
    Write-Host "  $($collection.Name)"
    Copy-Tree $collection.FullName (Join-Path $dist "dataset\$($collection.Name)") '*' @('excluded')
    Copy-Tree (Join-Path $project ".cache\$($collection.Name)") (Join-Path $dist ".cache\$($collection.Name)") 'gallery-*.npz'
}
Copy-Tree (Join-Path $env:USERPROFILE '.torchxrayvision\models_data') (Join-Path $dist 'models\torchxrayvision') '*.pt'
Copy-Tree (Join-Path $env:USERPROFILE '.cache\torch\hub\checkpoints') (Join-Path $dist 'models\torch\checkpoints') 'resnet50-*.pth'
Copy-Item -LiteralPath (Join-Path $project 'README.md') -Destination $dist
Copy-Item -LiteralPath (Join-Path $project 'docs\EVALUATION.md') -Destination $dist

$size = (Get-ChildItem -LiteralPath $dist -Recurse -File | Measure-Object Length -Sum).Sum / 1GB
Write-Host ("`nГотово: {0} ({1:N1} GB). Стартира се с 'BioImage Explorer.exe'." -f $dist, $size) -ForegroundColor Green
