# Start All CrossBorder Ready Services (Python AI/OCR Engine + .NET 10 API + React Frontend)
$ErrorActionPreference = "Continue"
Remove-Item Env:http_proxy -ErrorAction SilentlyContinue
Remove-Item Env:https_proxy -ErrorAction SilentlyContinue
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "1. Ensuring Ollama 'crossborder-qwen' model is ready..." -ForegroundColor Cyan
$tags = Invoke-RestMethod -Uri "http://localhost:11434/api/tags" -ErrorAction SilentlyContinue
if (-not $tags) {
    Write-Host "   Starting Ollama daemon..." -ForegroundColor Yellow
    Start-Process -FilePath "ollama" -ArgumentList "serve" -WindowStyle Hidden
    Start-Sleep -Seconds 3
}

Write-Host "2. Starting Autonomous Python AI & RapidOCR (PaddleOCR ONNX) Service on http://127.0.0.1:8000..." -ForegroundColor Cyan
$pyExe = Join-Path $root "ai_service\.venv\Scripts\python.exe"
$aiDir = Join-Path $root "ai_service"
Start-Process -FilePath $pyExe -ArgumentList @("-u", "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", "8000") -WorkingDirectory $aiDir

Write-Host "3. Starting .NET 10 CrossBorder Ready Web API on http://localhost:5000..." -ForegroundColor Cyan
$apiDir = Join-Path $root "backend\CrossBorderReady.Api"
Start-Process -FilePath "dotnet" -ArgumentList "run --no-build" -WorkingDirectory $apiDir

Write-Host "4. Starting React Frontend on http://localhost:5173..." -ForegroundColor Cyan
$feDir = Join-Path $root "frontend"
Start-Process -FilePath "cmd.exe" -ArgumentList "/c npm run dev" -WorkingDirectory $feDir

Write-Host "`nAll services launched!" -ForegroundColor Green
Write-Host "  - AI & OCR Engine : http://localhost:8000/health"
Write-Host "  - .NET 10 API     : http://localhost:5000/swagger"
Write-Host "  - React Web App   : http://localhost:5173"
