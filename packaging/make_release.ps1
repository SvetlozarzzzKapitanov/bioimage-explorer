# Zips the built app (<parent folder>\BioImage Explorer) for a GitHub release and opens
# the release page. GitHub allows at most 2 GiB per file, so the app and each
# collection go into separate zips; extracted into one folder they form the whole app.
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$out = Split-Path $project -Parent
$app = 'BioImage Explorer'
$version = 'v1.2'
$release = Join-Path $out 'release'
if (-not (Test-Path -LiteralPath (Join-Path $out $app))) { throw "Липсва '$app'. Първо пуснете packaging\build.cmd." }
New-Item -ItemType Directory -Force -Path $release | Out-Null
Set-Location -LiteralPath $out          # relative paths only: tar sees no non-ASCII path

function Zip($name, $items) {
    $zip = "release\BioImage-Explorer-$version-$name.zip"
    if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip }
    Write-Host "  $zip"
    & tar.exe -a -c -f $zip @items
    if ($LASTEXITCODE) { throw "Архивирането на $name не успя." }
    $size = (Get-Item -LiteralPath $zip).Length
    Write-Host ("    {0:N2} GiB" -f ($size / 1GB))
    if ($size -ge 2GB) { throw "$zip е над 2 GiB и GitHub няма да го приеме." }
}

Write-Host '=== Архиви' -ForegroundColor Cyan
Zip 'app' @("$app/BioImage Explorer.exe", "$app/_internal", "$app/models", "$app/README.md", "$app/EVALUATION.md")
foreach ($collection in Get-ChildItem -LiteralPath "$app\dataset" -Directory) {
    $items = @("$app/dataset/$($collection.Name)")
    if (Test-Path -LiteralPath "$app\.cache\$($collection.Name)") { $items += "$app/.cache/$($collection.Name)" }
    Zip ($collection.Name -replace '_', '-') $items
}

Write-Host "`nГотово: $release" -ForegroundColor Green
Write-Host 'Отваря се страницата за нова версия в GitHub: плъзнете трите zip файла в полето за файлове и натиснете "Publish release".'
Start-Process 'https://github.com/SvetlozarzzzKapitanov/bioimage-explorer/releases/new?tag=v1.2&title=BioImage+Explorer+v1.2&body=%D0%93%D0%BE%D1%82%D0%BE%D0%B2%D0%BE+%D0%BF%D1%80%D0%B8%D0%BB%D0%BE%D0%B6%D0%B5%D0%BD%D0%B8%D0%B5+%D0%B7%D0%B0+Windows+10%2F11+%2864-bit%29.+%D0%9D%D0%B5+%D0%B8%D0%B7%D0%B8%D1%81%D0%BA%D0%B2%D0%B0+Python+%D0%B8+%D0%B8%D0%BD%D1%82%D0%B5%D1%80%D0%BD%D0%B5%D1%82.%0A%0A%2A%2A%D0%98%D0%BD%D1%81%D1%82%D0%B0%D0%BB%D0%B8%D1%80%D0%B0%D0%BD%D0%B5%2A%2A%0A1.+%D0%98%D0%B7%D1%82%D0%B5%D0%B3%D0%BB%D0%B5%D1%82%D0%B5+%D1%82%D1%80%D0%B8%D1%82%D0%B5+zip+%D1%84%D0%B0%D0%B9%D0%BB%D0%B0+%D0%BF%D0%BE-%D0%B4%D0%BE%D0%BB%D1%83.%0A2.+%D0%A0%D0%B0%D0%B7%D0%B0%D1%80%D1%85%D0%B8%D0%B2%D0%B8%D1%80%D0%B0%D0%B9%D1%82%D0%B5+%D0%B3%D0%B8+%D0%B2+%D0%B5%D0%B4%D0%BD%D0%B0+%D0%B8+%D1%81%D1%8A%D1%89%D0%B0+%D0%BF%D0%B0%D0%BF%D0%BA%D0%B0+%28%D0%BD%D0%B0%D0%BF%D1%80%D0%B8%D0%BC%D0%B5%D1%80+Desktop%29.+%D0%9F%D0%BE%D0%BB%D1%83%D1%87%D0%B0%D0%B2%D0%B0+%D1%81%D0%B5+%D0%B5%D0%B4%D0%BD%D0%B0+%D0%BF%D0%B0%D0%BF%D0%BA%D0%B0+%60BioImage+Explorer%60.%0A3.+%D0%A1%D1%82%D0%B0%D1%80%D1%82%D0%B8%D1%80%D0%B0%D0%B9%D1%82%D0%B5+%60BioImage+Explorer.exe%60.+%D0%90%D0%BA%D0%BE+Windows+SmartScreen+%D0%BF%D1%80%D0%B5%D0%B4%D1%83%D0%BF%D1%80%D0%B5%D0%B4%D0%B8%2C+%D0%B8%D0%B7%D0%B1%D0%B5%D1%80%D0%B5%D1%82%D0%B5+%E2%80%9EMore+info%E2%80%9C+%E2%86%92+%E2%80%9ERun+anyway%E2%80%9C+%28%D1%84%D0%B0%D0%B9%D0%BB%D1%8A%D1%82+%D0%BD%D0%B5+%D0%B5+%D0%BF%D0%BE%D0%B4%D0%BF%D0%B8%D1%81%D0%B0%D0%BD%29.%0A%0A%7C+%D0%A4%D0%B0%D0%B9%D0%BB+%7C+%D0%A1%D1%8A%D0%B4%D1%8A%D1%80%D0%B6%D0%B0%D0%BD%D0%B8%D0%B5+%7C%0A%7C---%7C---%7C%0A%7C+%60BioImage-Explorer-v1.2-app.zip%60+%7C+%D0%BF%D1%80%D0%BE%D0%B3%D1%80%D0%B0%D0%BC%D0%B0%D1%82%D0%B0+%D0%B8+%D1%82%D0%B5%D0%B3%D0%BB%D0%B0%D1%82%D0%B0+%D0%BD%D0%B0+%D0%BD%D0%B5%D0%B2%D1%80%D0%BE%D0%BD%D0%BD%D0%B8%D1%82%D0%B5+%D0%BC%D1%80%D0%B5%D0%B6%D0%B8+%7C%0A%7C+%60BioImage-Explorer-v1.2-chest-xray.zip%60+%7C+%D0%BA%D0%BE%D0%BB%D0%B5%D0%BA%D1%86%D0%B8%D1%8F+%E2%80%9E%D0%93%D1%80%D1%8A%D0%B4%D0%BD%D0%B8+%D1%80%D0%B5%D0%BD%D1%82%D0%B3%D0%B5%D0%BD%D0%BE%D0%B3%D1%80%D0%B0%D1%84%D0%B8%D0%B8%E2%80%9C+%285824+%D0%B8%D0%B7%D0%BE%D0%B1%D1%80%D0%B0%D0%B6%D0%B5%D0%BD%D0%B8%D1%8F%29+%7C%0A%7C+%60BioImage-Explorer-v1.2-brain-mri.zip%60+%7C+%D0%BA%D0%BE%D0%BB%D0%B5%D0%BA%D1%86%D0%B8%D1%8F+%E2%80%9E%D0%AF%D0%9C%D0%A0+%D0%BD%D0%B0+%D0%B3%D0%BB%D0%B0%D0%B2%D0%B5%D0%BD+%D0%BC%D0%BE%D0%B7%D1%8A%D0%BA%E2%80%9C+%283064+%D0%B8%D0%B7%D0%BE%D0%B1%D1%80%D0%B0%D0%B6%D0%B5%D0%BD%D0%B8%D1%8F%29+%7C%0A%0A%D0%9A%D0%BE%D0%BB%D0%B5%D0%BA%D1%86%D0%B8%D0%B8%D1%82%D0%B5+%D1%81%D0%B0+%D0%BE%D1%82%D0%B4%D0%B5%D0%BB%D0%BD%D0%B8+%D0%B7%D0%B0%D1%80%D0%B0%D0%B4%D0%B8+%D0%BE%D0%B3%D1%80%D0%B0%D0%BD%D0%B8%D1%87%D0%B5%D0%BD%D0%B8%D0%B5%D1%82%D0%BE+%D0%BD%D0%B0+GitHub+%D0%BE%D1%82+2+GiB+%D0%BD%D0%B0+%D1%84%D0%B0%D0%B9%D0%BB%3B+%D0%BF%D1%80%D0%B8%D0%BB%D0%BE%D0%B6%D0%B5%D0%BD%D0%B8%D0%B5%D1%82%D0%BE+%D1%80%D0%B0%D0%B1%D0%BE%D1%82%D0%B8+%D0%B8+%D1%81%D0%B0%D0%BC%D0%BE+%D1%81+%D0%B5%D0%B4%D0%BD%D0%B0+%D0%BE%D1%82+%D1%82%D1%8F%D1%85.%0A%0A%2A%2A%D0%A0%D0%B5%D0%B7%D1%83%D0%BB%D1%82%D0%B0%D1%82%D0%B8%2A%2A+%28macro+P%405%2C+%D0%B7%D0%B0%D1%8F%D0%B2%D0%BA%D0%B8+%D0%BE%D1%82+%D0%B4%D1%80%D1%83%D0%B3%D0%B8+%D0%BF%D0%B0%D1%86%D0%B8%D0%B5%D0%BD%D1%82%D0%B8%29%3A+%D1%80%D0%B5%D0%BD%D1%82%D0%B3%D0%B5%D0%BD%D0%BE%D0%B3%D1%80%D0%B0%D1%84%D0%B8%D0%B8+%E2%80%94+DenseNet121+0.911%2C+ResNet50+0.879%2C+HOG+0.854%3B+%D0%AF%D0%9C%D0%A0+%E2%80%94+HOG+0.804%2C+ResNet50+0.765.+%D0%9F%D0%BE%D0%B4%D1%80%D0%BE%D0%B1%D0%BD%D0%BE%D1%81%D1%82%D0%B8%3A+%60docs%2FEVALUATION.md%60.%0A%0A%D0%94%D0%B0%D0%BD%D0%BD%D0%B8%3A+Kermany+et+al.%2C+2018+%28Mendeley+Data%29%3B+Cheng+et+al.%2C+2015+%28figshare%2C+doi%3A10.6084%2Fm9.figshare.1512427%29.'
Start-Process explorer.exe $release
