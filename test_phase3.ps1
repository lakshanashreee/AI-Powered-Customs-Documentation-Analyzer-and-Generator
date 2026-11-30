$dllPath = "backend/CrossBorderReady.Api/bin/Debug/net10.0/CrossBorderEngine.dll"
$proc = Start-Process -FilePath "dotnet" -ArgumentList $dllPath -PassThru -RedirectStandardOutput "server_out.log" -RedirectStandardError "server_err.log"
Start-Sleep -Seconds 5

try {
    Write-Host "=== TEST 1: Ingest sample_invoice.txt into Shipment #9941 ==="
    $ocrRaw = curl.exe -s -F "document=@sample_invoice.txt" "http://localhost:5000/api/ocr/extract?shipmentNumber=9941"
    $ocr = $ocrRaw | ConvertFrom-Json
    Write-Host ("  Uploaded: " + $ocr.fileName)
    Write-Host ("  Extracted Structured Fields Count: " + $ocr.extractedFields.structuredFields.Count)
    Write-Host ("  Extracted Invoice No: " + $ocr.extractedFields.invoiceNumber)
    Write-Host ("  Extracted Product: " + $ocr.extractedFields.lineItemDescription)
    Write-Host ("  Extracted HS Code: " + $ocr.extractedFields.hsCode)

    Write-Host "`n=== TEST 2: Run Qwen AI Compliance Reasoning on Shipment #9941 ==="
    $valRaw = curl.exe -s -X POST "http://localhost:5000/api/shipments/9941/validate"
    $val = $valRaw | ConvertFrom-Json
    Write-Host ("  Readiness Score: " + $val.readinessScore + "%")
    Write-Host ("  Critical Issues Count: " + $val.criticalCount)
    Write-Host ("  Warnings Count: " + $val.warningsCount)
    Write-Host ("  Passed Checks Count: " + $val.checksPassedCount)
    Write-Host ("  Recommended HS Code: " + $val.recommendedHsCode.code + " (" + $val.recommendedHsCode.description + ")")

    Write-Host "`n  --- Generated Compliance Checks ---"
    foreach ($issue in $val.issues) {
        Write-Host ("    [{0}] {1} (status: {2}, blocking: {3}) -> {4}" -f $issue.severity.ToUpper(), $issue.displayName, $issue.status, $issue.isBlocking, $issue.title)
    }

    Write-Host "`n  --- Qwen AI Notes ---"
    foreach ($note in $val.aiNotes) {
        Write-Host ("    * " + $note)
    }

    Write-Host "`n=== TEST 3: Ingest Document WITHOUT HS Code into Shipment #1200 ==="
    # Create an invoice without HS Code
    $noHsInvoice = @"
Invoice Number: INV-1200
Exporter: Delta Industrial Bearings Corp.
Consignee: Global Aero Assemblies Inc.
Product Description: High Precision Tapered Ball Bearings
Quantity: 350 Units
Total Amount: 14200.00 USD
Gross Weight: 210.5 kg
"@
    $noHsInvoice | Set-Content "no_hs_invoice.txt"
    $ocrNoHsRaw = curl.exe -s -F "document=@no_hs_invoice.txt" "http://localhost:5000/api/ocr/extract?shipmentNumber=1200"
    
    $valNoHsRaw = curl.exe -s -X POST "http://localhost:5000/api/shipments/1200/validate"
    $valNoHs = $valNoHsRaw | ConvertFrom-Json
    Write-Host ("  Shipment #1200 Initial Readiness Score: " + $valNoHs.readinessScore + "%")
    Write-Host ("  Critical Issues Count: " + $valNoHs.criticalCount)
    $hsIssue = $valNoHs.issues | Where-Object { $_.field -eq "hs_code" }
    Write-Host ("  HS Issue Severity: " + $hsIssue.severity)
    Write-Host ("  HS Issue Status: " + $hsIssue.status)
    Write-Host ("  HS Issue Suggested Fix: " + $hsIssue.suggestedCorrection)

    Write-Host "`n=== TEST 4: Apply 1-Click Fix to HS Code Blocker for Shipment #1200 ==="
    $fix = Invoke-RestMethod -Uri "http://localhost:5000/api/shipments/1200/apply-fix" -Method Post -ContentType "application/json" -Body '{"issueId":"issue-1"}'
    Write-Host ("  Recalculated Readiness Score: " + $fix.readinessScore + "%")
    Write-Host ("  Remaining Critical Count: " + $fix.criticalCount)
    Write-Host ("  Remaining Warnings Count: " + $fix.warningsCount)

    $fixedHs = $fix.issues | Where-Object { $_.field -eq "hs_code" }
    Write-Host ("  Fixed Issue Status: " + $fixedHs.status)
    Write-Host ("  Fixed Entered Value: " + $fixedHs.enteredValue)
    Write-Host ("  Is Blocking: " + $fixedHs.isBlocking)

    Write-Host "`n=== TEST 5: Audit Trail Verification for Shipment #1200 ==="
    $audit = Invoke-RestMethod -Uri "http://localhost:5000/api/shipments/1200/audit" -Method Get
    Write-Host ("  Audit Records Count: " + $audit.Count)
    foreach ($rec in $audit) {
        Write-Host ("    * Field: {0} | Original: {1} | Corrected: {2} | Status: {3}" -f $rec.field, $rec.original, $rec.corrected, $rec.status)
    }
}
finally {
    if ($proc -and -not $proc.HasExited) {
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    }
}
