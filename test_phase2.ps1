$dllPath = "backend/CrossBorderReady.Api/bin/Debug/net10.0/CrossBorderEngine.dll"
$proc = Start-Process -FilePath "dotnet" -ArgumentList $dllPath -PassThru
Start-Sleep -Seconds 4
try {
    Write-Host "=== TEST 1: dataset.csv (19 Columns Dynamic Extraction) ==="
    $res1 = curl.exe -s -F "document=@dataset.csv" http://localhost:5000/api/ocr/extract
    $obj1 = $res1 | ConvertFrom-Json
    Write-Host ("  File: " + $obj1.fileName)
    Write-Host ("  Structured Fields Extracted: " + $obj1.extractedFields.structuredFields.Count)
    Write-Host ("  Tabular Rows Extracted: " + $obj1.extractedFields.tabularRows.Count)

    Write-Host "`n=== TEST 2: sample_invoice.txt (Key-Value Dynamic Extraction) ==="
    $res2 = curl.exe -s -F "document=@sample_invoice.txt" http://localhost:5000/api/ocr/extract
    $obj2 = $res2 | ConvertFrom-Json
    Write-Host ("  File: " + $obj2.fileName)
    Write-Host ("  Structured Fields Extracted: " + $obj2.extractedFields.structuredFields.Count)
    Write-Host ("  Extracted Invoice No: " + $obj2.extractedFields.invoiceNumber)
    Write-Host ("  Extracted Buyer: " + $obj2.extractedFields.buyerName)
    Write-Host ("  Extracted HS Code: " + $obj2.extractedFields.hsCode)
    Write-Host ("  Extracted Weight: " + $obj2.extractedFields.grossWeightKg + " kg")
    Write-Host ("  Extracted Total: " + $obj2.extractedFields.currency + " " + $obj2.extractedFields.totalAmount)

    Write-Host "`n  Sample Categorized Fields from sample_invoice.txt:"
    $obj2.extractedFields.structuredFields | Select-Object -First 6 | ForEach-Object {
        Write-Host ("    [{0}] {1}: {2} (Conf: {3})" -f $_.category, $_.normalizedLabel, $_.value, $_.confidence)
    }
}
finally {
    if ($proc -and -not $proc.HasExited) {
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    }
}
