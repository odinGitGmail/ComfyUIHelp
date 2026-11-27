# 生成 Windows 发布包到 publish/win/
# 用法: .\publish.ps1

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "[1/3] 检查 Python..." -ForegroundColor Cyan
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Error "未找到 python，请先安装并加入 PATH。"
    exit 1
}
python --version

Write-Host "[2/3] 安装/更新打包依赖..." -ForegroundColor Cyan
python -m pip install -r "$Root\requirements.txt" pyinstaller -q
if ($LASTEXITCODE -ne 0) {
    Write-Error "依赖安装失败。"
    exit $LASTEXITCODE
}

Write-Host "[3/3] 执行打包..." -ForegroundColor Cyan
python "$Root\tools\publish_win.py"
if ($LASTEXITCODE -ne 0) {
    Write-Error "打包失败。"
    exit $LASTEXITCODE
}

$zip = Get-ChildItem "$Root\publish\win\ComfyUIHelp-*-win.zip" |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1

if ($zip) {
    Write-Host ""
    Write-Host "完成: $($zip.FullName)" -ForegroundColor Green
    Write-Host ("大小: {0:N1} MB" -f ($zip.Length / 1MB))
} else {
    Write-Warning "未在 publish\win 下找到 zip 文件。"
}
