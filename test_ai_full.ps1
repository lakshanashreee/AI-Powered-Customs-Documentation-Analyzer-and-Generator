$ErrorActionPreference = "Stop"
Remove-Item Env:http_proxy -ErrorAction SilentlyContinue
Remove-Item Env:https_proxy -ErrorAction SilentlyContinue

# Launch Python AI service (8000) and .NET 10 API (5000) for end-to-end verification
$pyExe = "D:\AI-Powered-Customs-Documentation-Analyzer-and-Generator\ai_service\.venv\Scripts\python.exe"
$aiProc = Start-Process -FilePath $pyExe -ArgumentList @("-u", "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", "8000") -WorkingDirectory "D:\AI-Powered-Customs-Documentation-Analyzer-and-Generator\ai_service" -PassThru -RedirectStandardOutput "ai_test_out.log" -RedirectStandardError "ai_test_err.log"

$dllPath = "D:\AI-Powered-Customs-Documentation-Analyzer-and-Generator\backend\CrossBorderReady.Api\bin\Debug\net10.0\CrossBorderEngine.dll"
$apiProc = Start-Process -FilePath "dotnet" -ArgumentList @($dllPath) -WorkingDirectory "D:\AI-Powered-Customs-Documentation-Analyzer-and-Generator" -PassThru -RedirectStandardOutput "api_test_out.log" -RedirectStandardError "api_test_err.log"

# Wait for both servers to come up
$ready = $false
for ($i = 0; $i -lt 45; $i++) {
    Start-Sleep -Seconds 1
    try {
        $h1 = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 3
        $h2 = Invoke-RestMethod -Uri "http://localhost:5000/api/health" -TimeoutSec 3
        if ($h1.status -eq "healthy" -and $h2.status -eq "Healthy") {
            $ready = $true
            break
        }
    } catch {}
}

try {
    if (-not $ready) { throw "Servers failed to start in time." }

    Write-Host "================================================================="
    Write-Host " 1. TRAINED AI & OCR SERVICE HEALTH CHECK"
    Write-Host "================================================================="
    $aiHealth = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health"
    Write-Host ("  OCR Engine Ready      : " + $aiHealth.ocrEngineReady)
    Write-Host ("  HS Classifier Loaded  : " + $aiHealth.hsClassifierLoaded + " (CV Acc: " + $aiHealth.trainingMetrics.hs_classifier.cv_5fold_accuracy + ")")
    Write-Host ("  Risk Model Loaded     : " + $aiHealth.clearanceRiskModelLoaded + " (CV Acc: " + $aiHealth.trainingMetrics.clearance_risk_model.cv_5fold_accuracy + ")")
    Write-Host ("  Ollama Connected      : " + $aiHealth.ollamaConnected + " (Model: " + $aiHealth.activeQwenModel + ")")

    Write-Host "`n================================================================="
    Write-Host " 2. REAL IMAGE OCR TEST (PNG INVOICE WITH NO COMPANY NAME)"
    Write-Host "================================================================="
    # Generate a real PNG commercial invoice image with NO company name using Pillow
    & $pyExe -c "
from PIL import Image, ImageDraw, ImageFont
img = Image.new('RGB', (900, 420), 'white')
d = ImageDraw.Draw(img)
lines = [
    'COMMERCIAL INVOICE',
    'Invoice Number: INV-9088',
    'Date: 2026-12-03',
    'Product Description: Lithium Ion Battery Pack 48V',
    'Quantity: 40 Units',
    'Gross Weight: 120.5 kg',
    'Total Amount: 9600.00 USD'
]
y = 30
for ln in lines:
    d.text((40, y), ln, fill='black', font_size=24)
    y += 48
img.save('test_ocr_no_company.png')
"
    Add-Type -AssemblyName System.Net.Http
    $handler = New-Object System.Net.Http.HttpClientHandler
    $handler.UseProxy = $false
    $http = New-Object System.Net.Http.HttpClient($handler)
    $mp = New-Object System.Net.Http.MultipartFormDataContent
    $fs = [System.IO.File]::OpenRead((Resolve-Path "test_ocr_no_company.png"))
    $sc = New-Object System.Net.Http.StreamContent($fs)
    $mp.Add($sc, "document", "test_ocr_no_company.png")
    $ocrResp = $http.PostAsync("http://localhost:5000/api/ocr/extract?shipmentNumber=9088", $mp).Result
    $ocrRaw = $ocrResp.Content.ReadAsStringAsync().Result
    $fs.Dispose()
    $http.Dispose()
    $ocr = $ocrRaw | ConvertFrom-Json
    Write-Host ("  OCR Engine Used       : " + $ocr.engine)
    Write-Host ("  Extracted Invoice No  : " + $ocr.extractedFields.invoiceNumber)
    Write-Host ("  Extracted Product     : " + $ocr.extractedFields.lineItemDescription)
    Write-Host ("  Extracted Seller Name : '" + $ocr.extractedFields.sellerName + "' (Expect empty/null - NO Apex!)")
    Write-Host ("  Extracted Total       : " + $ocr.extractedFields.totalAmount + " " + $ocr.extractedFields.currency)
    Write-Host ("  Extracted Weight      : " + $ocr.extractedFields.grossWeightKg + " kg")

    if (-not [string]::IsNullOrWhiteSpace($ocr.extractedFields.sellerName) -or $ocrRaw.Contains("Apex")) {
        throw "FAIL: Fake company name leaked!"
    }

    Write-Host "`n================================================================="
    Write-Host " 3. AUTONOMOUS ML + QWEN COMPLIANCE ANALYSIS"
    Write-Host "================================================================="
    $val = Invoke-RestMethod -Uri "http://localhost:5000/api/shipments/9088/validate" -Method Post -TimeoutSec 40
    Write-Host ("  Readiness Score       : " + $val.readinessScore + "%")
    Write-Host ("  Critical Blockers     : " + $val.criticalCount + " | Warnings: " + $val.warningsCount)
    Write-Host ("  ML Recommended HS     : " + $val.recommendedHsCode.code + " (" + $val.recommendedHsCode.description + ") conf=" + $val.recommendedHsCode.confidence)
    foreach ($n in $val.aiNotes) {
        Write-Host ("  * " + $n)
    }

    Write-Host "`n================================================================="
    Write-Host " 4. COPILOT & HELPLINE CHATBOT ON BRAND-NEW QUESTIONS"
    Write-Host "================================================================="
    $q1 = @{
        message = "I am shipping lithium battery packs from India to Germany. What safety certificates do I need and what HS code applies?"
        context = "Shipment #9088; Seller: MISSING; Buyer: MISSING; Cargo: Lithium Ion Battery Pack 48V; Value: 9600 USD; Weight: 120.5 kg"
        source = "copilot"
    } | ConvertTo-Json
    $r1 = Invoke-RestMethod -Uri "http://localhost:5000/api/chat/ask" -Method Post -ContentType "application/json" -Body $q1 -TimeoutSec 40
    Write-Host ("  [Copilot ModelUsed]   : " + $r1.modelUsed)
    Write-Host ("  [Copilot Answer]      :`n" + $r1.response + "`n")

    $q2 = @{
        message = "What is the company name on this invoice and can it pass customs right now?"
        context = "Shipment #9088; Seller: MISSING; Buyer: MISSING; Cargo: Lithium Ion Battery Pack 48V; Open Discrepancies: HS code (critical); Exporter / Seller (critical); Consignee / Buyer (critical)"
        source = "copilot"
    } | ConvertTo-Json
    $r2 = Invoke-RestMethod -Uri "http://localhost:5000/api/chat/ask" -Method Post -ContentType "application/json" -Body $q2 -TimeoutSec 40
    Write-Host ("  [Copilot Party Check] :`n" + $r2.response + "`n")

    $q3 = @{
        message = "Explain the difference between DAP and DDP Incoterms when clearing EU customs with EORI."
        context = "Helpline Context: general inquiry"
        source = "helpline"
    } | ConvertTo-Json
    $r3 = Invoke-RestMethod -Uri "http://localhost:5000/api/chat/ask" -Method Post -ContentType "application/json" -Body $q3 -TimeoutSec 40
    Write-Host ("  [Helpline ModelUsed]  : " + $r3.modelUsed)
    Write-Host ("  [Helpline Answer]     :`n" + $r3.response + "`n")

    Write-Host ">>> ALL END-TO-END AI, OCR, ML, COPILOT & HELPLINE TESTS PASSED! <<<" -ForegroundColor Green
}
finally {
    if ($apiProc -and -not $apiProc.HasExited) { Stop-Process -Id $apiProc.Id -Force -ErrorAction SilentlyContinue }
    if ($aiProc -and -not $aiProc.HasExited) { Stop-Process -Id $aiProc.Id -Force -ErrorAction SilentlyContinue }
}
