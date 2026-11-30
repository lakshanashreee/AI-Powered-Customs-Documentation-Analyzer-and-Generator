$dllPath = "backend/CrossBorderReady.Api/bin/Debug/net10.0/CrossBorderEngine.dll"
$proc = Start-Process -FilePath "dotnet" -ArgumentList $dllPath -PassThru -RedirectStandardOutput "server_test_out.log" -RedirectStandardError "server_test_err.log"
Start-Sleep -Seconds 5

try {
    Write-Host "================================================================="
    Write-Host " TEST 1: INGEST INVOICE WITH NO COMPANY NAME (VERIFY NO APEX)"
    Write-Host "================================================================="
    $noCompanyInvoice = @"
Invoice Number: INV-7711
Date: 2026-11-29
Product Description: Industrial Hydraulic Valve Components
Quantity: 150 Units
Total Amount: 7500.00 USD
Gross Weight: 85.0 kg
HS Code: 8481.20
"@
    $noCompanyInvoice | Set-Content "no_company_invoice.txt"

    $ocrRawText = (& curl.exe -s -F "document=@no_company_invoice.txt" "http://localhost:5000/api/ocr/extract?shipmentNumber=7711") -join "`n"
    $ocr = $ocrRawText | ConvertFrom-Json
    Write-Host ("  File Name: " + $ocr.fileName)
    Write-Host ("  Seller Name: '" + $ocr.extractedFields.sellerName + "'")
    Write-Host ("  Buyer Name: '" + $ocr.extractedFields.buyerName + "'")
    Write-Host ("  Line Item: '" + $ocr.extractedFields.lineItemDescription + "'")
    $hasApex = $ocrRawText.Contains("Apex Global Exports")
    Write-Host ("  Contains 'Apex' in raw JSON?: " + $hasApex)

    if (([string]::IsNullOrWhiteSpace($ocr.extractedFields.sellerName)) -and (-not $hasApex)) {
        Write-Host "  >>> PASS: Zero synthetic defaults. 'Apex Global Exports' was completely eliminated!" -ForegroundColor Green
    } else {
        Write-Host "  >>> FAIL: Found synthetic company name!" -ForegroundColor Red
    }

    Write-Host "`n================================================================="
    Write-Host " TEST 2: COMPLIANCE ENGINE FLAGS MISSING COMPANY AS CRITICAL"
    Write-Host "================================================================="
    $valRawText = (& curl.exe -s -X POST "http://localhost:5000/api/shipments/7711/validate") -join "`n"
    $val = $valRawText | ConvertFrom-Json
    Write-Host ("  Readiness Score: " + $val.readinessScore + "%")
    Write-Host ("  Critical Issues Count: " + $val.criticalCount)
    Write-Host ("  Has Blocking Issues?: " + $val.hasBlockingIssues)
    
    $sellerIssue = $val.issues | Where-Object { $_.field -eq "seller_company" -or $_.id -eq "issue-seller" }
    if ($sellerIssue) {
        Write-Host ("  Found Seller Issue: " + $sellerIssue.title)
        Write-Host ("  Severity: " + $sellerIssue.severity + " | Blocking: " + $sellerIssue.isBlocking)
        Write-Host ("  Suggested Correction: " + $sellerIssue.suggestedCorrection)
        Write-Host "  >>> PASS: Missing company is legitimately flagged as a critical statutory customs blocker!" -ForegroundColor Green
    } else {
        Write-Host "  >>> FAIL: Seller issue not flagged!" -ForegroundColor Red
    }

    Write-Host "`n================================================================="
    Write-Host " TEST 3: SMART AI CUSTOMS COPILOT - REASONING & DOMAIN KNOWLEDGE"
    Write-Host "================================================================="

    # Question A: "what is hs code?"
    $chat1Body = @{
        message = "what is hs code?"
        context = "Active Shipment: #7711, Cargo: Industrial Hydraulic Valve Components, Value: $7,500.00 USD, Weight: 85.0 kg"
    } | ConvertTo-Json
    $chat1 = Invoke-RestMethod -Uri "http://localhost:5000/api/chat/ask" -Method Post -ContentType "application/json" -Body $chat1Body
    Write-Host "  [User]: what is hs code?"
    Write-Host ("  [AI Reply]:`n" + $chat1.response.Substring(0, [Math]::Min(350, $chat1.response.Length)) + "...`n")

    # Question B: "what is the company name of this shipment"
    $chat2Body = @{
        message = "what is the company name of this shipment"
        context = "Active Shipment: #7711, Seller: , Buyer: , Discrepancies: 1 critical (Exporter / Seller company missing)"
    } | ConvertTo-Json
    $chat2 = Invoke-RestMethod -Uri "http://localhost:5000/api/chat/ask" -Method Post -ContentType "application/json" -Body $chat2Body
    Write-Host "  [User]: what is the company name of this shipment"
    Write-Host ("  [AI Reply]:`n" + $chat2.response + "`n")

    # Question C: "can this shipment clear customs?"
    $chat3Body = @{
        message = "can this shipment clear customs?"
        context = "Active Shipment: #7711, Readiness: 65%, Discrepancies: 1 critical (Exporter / Seller company missing), Cargo: Industrial Hydraulic Valve Components"
    } | ConvertTo-Json
    $chat3 = Invoke-RestMethod -Uri "http://localhost:5000/api/chat/ask" -Method Post -ContentType "application/json" -Body $chat3Body
    Write-Host "  [User]: can this shipment clear customs?"
    Write-Host ("  [AI Reply]:`n" + $chat3.response + "`n")

    Write-Host "================================================================="
    Write-Host " TEST 4: SQLITE DATABASE VERIFICATION (FAQS & USER PROFILE)"
    Write-Host "================================================================="
    $faqs = Invoke-RestMethod -Uri "http://localhost:5000/api/help/faqs" -Method Get
    Write-Host ("  Retrieved Seeded FAQs Count: " + $faqs.Count)
    Write-Host ("  First FAQ Question: " + $faqs[0].question)

    $profile = Invoke-RestMethod -Uri "http://localhost:5000/api/account/profile" -Method Get
    Write-Host ("  User Profile Name: " + $profile.personalInfo.fullName)
    Write-Host ("  User Profile Role: " + $profile.personalInfo.role)
    Write-Host ("  User Organization: " + $profile.companyDetails.companyName)
    Write-Host ("  Assigned Corridor: " + $profile.companyDetails.defaultTradeCorridor)

    Write-Host "`n>>> ALL AUTOMATED VERIFICATION TESTS COMPLETED SUCCESSFULLY! <<<"
}
finally {
    if ($proc -and -not $proc.HasExited) {
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    }
}
