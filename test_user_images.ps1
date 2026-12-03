$ErrorActionPreference = "Stop"
Remove-Item Env:http_proxy -ErrorAction SilentlyContinue
Remove-Item Env:https_proxy -ErrorAction SilentlyContinue

$pyExe = "D:\AI-Powered-Customs-Documentation-Analyzer-and-Generator\ai_service\.venv\Scripts\python.exe"
$aiProc = Start-Process -FilePath $pyExe -ArgumentList @("-u", "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", "8000") -WorkingDirectory "D:\AI-Powered-Customs-Documentation-Analyzer-and-Generator\ai_service" -PassThru

$dllPath = "D:\AI-Powered-Customs-Documentation-Analyzer-and-Generator\backend\CrossBorderReady.Api\bin\Debug\net10.0\CrossBorderEngine.dll"
$apiProc = Start-Process -FilePath "dotnet" -ArgumentList @($dllPath) -WorkingDirectory "D:\AI-Powered-Customs-Documentation-Analyzer-and-Generator" -PassThru

$ready = $false
for ($i = 0; $i -lt 45; $i++) {
    Start-Sleep -Seconds 1
    try {
        $h1 = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 2
        $h2 = Invoke-RestMethod -Uri "http://localhost:5000/api/health" -TimeoutSec 2
        if ($h1.status -eq "healthy" -and $h2.status -eq "Healthy") { $ready = $true; break }
    } catch {}
}
if (-not $ready) { throw "Servers failed to start." }

Add-Type -AssemblyName System.Net.Http
$handler = New-Object System.Net.Http.HttpClientHandler
$handler.UseProxy = $false
$http = New-Object System.Net.Http.HttpClient($handler)
$http.Timeout = [TimeSpan]::FromSeconds(60)

function Test-Image($imgPath, $shipNo, $label) {
    Write-Host "`n================================================================="
    Write-Host (" IMAGE TEST: " + $label)
    Write-Host "================================================================="
    $mp = New-Object System.Net.Http.MultipartFormDataContent
    $fs = [System.IO.File]::OpenRead($imgPath)
    $sc = New-Object System.Net.Http.StreamContent($fs)
    $mp.Add($sc, "document", [System.IO.Path]::GetFileName($imgPath))
    $resp = $http.PostAsync("http://localhost:5000/api/ocr/extract?shipmentNumber=$shipNo", $mp).Result
    $raw = $resp.Content.ReadAsStringAsync().Result
    $fs.Dispose()
    $ocr = $raw | ConvertFrom-Json

    Write-Host ("  Engine            : " + $ocr.engine)
    Write-Host ("  Invoice No        : '" + $ocr.extractedFields.invoiceNumber + "'")
    Write-Host ("  Invoice Date      : '" + $ocr.extractedFields.invoiceDate + "'")
    Write-Host ("  Seller Name       : '" + $ocr.extractedFields.sellerName + "'")
    Write-Host ("  Seller Address    : '" + $ocr.extractedFields.sellerAddress + "'")
    Write-Host ("  Buyer Name        : '" + $ocr.extractedFields.buyerName + "'")
    Write-Host ("  Buyer Address     : '" + $ocr.extractedFields.buyerAddress + "'")
    Write-Host ("  Currency          : '" + $ocr.extractedFields.currency + "'")
    Write-Host ("  Total Amount      : " + $ocr.extractedFields.totalAmount)
    Write-Host ("  Origin Country    : '" + $ocr.extractedFields.originCountry + "'")
    Write-Host ("  Destination       : '" + $ocr.extractedFields.destinationCountry + "'")
    Write-Host ("  Products Extracted: " + $ocr.extractedFields.items.Count)
    foreach ($p in $ocr.extractedFields.items) {
        Write-Host ("    -> Product {0}: {1} | Qty={2} | Rate={3} | Amount={4} {5}" -f $p.productIndex, $p.description, $p.quantityText, $p.rate, $p.totalPrice, $p.currency)
    }
    Write-Host ("  AllFields (" + ($ocr.extractedFields.allFields.PSObject.Properties | Measure-Object).Count + "):")
    foreach ($prop in $ocr.extractedFields.allFields.PSObject.Properties) {
        Write-Host ("    [" + $prop.Name + "] = " + $prop.Value)
    }

    # Run next-round analysis
    $val = Invoke-RestMethod -Uri "http://localhost:5000/api/shipments/$shipNo/validate" -Method Post -TimeoutSec 40
    Write-Host ("`n  [Next-Round Analysis] Score=" + $val.readinessScore + "% | Critical=" + $val.criticalCount + " | AdvisoryWarnings=" + $val.warningsCount)
    foreach ($n in $val.aiNotes) {
        Write-Host ("    * " + $n)
    }
}

try {
    Test-Image "C:/Users/Lakshana/.gemini/antigravity/brain/674d059e-df6a-4c56-8282-856ab2d87cbf/.user_uploaded/media_1796316704479_440bed34.jpg" "520" "FreshMart Handwritten Receipt (INR)"
    Test-Image "C:/Users/Lakshana/.gemini/antigravity/brain/674d059e-df6a-4c56-8282-856ab2d87cbf/.user_uploaded/media_1796320742073_b583a668.webp" "1347" "Boiler Repair Job Sheet (GBP)"
}
finally {
    $http.Dispose()
    if ($apiProc -and -not $apiProc.HasExited) { Stop-Process -Id $apiProc.Id -Force -ErrorAction SilentlyContinue }
    if ($aiProc -and -not $aiProc.HasExited) { Stop-Process -Id $aiProc.Id -Force -ErrorAction SilentlyContinue }
}
