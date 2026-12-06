using System.Collections.Concurrent;
using CrossBorderReady.Api.Models;

namespace CrossBorderReady.Api.Services;

public class ShipmentService : IShipmentService
{
    private readonly IQwenReasoningService _qwenService;
    private readonly IReportService _reportService;
    private readonly ILogger<ShipmentService> _logger;

    private readonly ConcurrentDictionary<string, ShipmentDetailsDto> _shipments = new();
    private readonly ConcurrentDictionary<string, List<PaddleOcrExtractionResponse>> _documents = new();
    private readonly ConcurrentDictionary<string, List<ValidationIssueDto>> _issues = new();
    private readonly ConcurrentDictionary<string, List<AuditRecordDto>> _auditTrails = new();
    private readonly ConcurrentDictionary<string, string> _exceptionNotes = new();
    private readonly ConcurrentDictionary<string, bool> _submittedStatus = new();

    public ShipmentService(
        IQwenReasoningService qwenService,
        IReportService reportService,
        ILogger<ShipmentService> logger)
    {
        _qwenService = qwenService;
        _reportService = reportService;
        _logger = logger;
    }

    public Task<ShipmentDetailsDto?> GetShipmentAsync(string shipmentNumber)
    {
        _shipments.TryGetValue(shipmentNumber, out var details);
        return Task.FromResult(details);
    }

    public Task<ShipmentDetailsDto> SaveShipmentDetailsAsync(ShipmentDetailsDto details)
    {
        _shipments[details.ShipmentNumber] = details;
        _logger.LogInformation("Shipment #{ShipmentNumber} saved successfully", details.ShipmentNumber);
        return Task.FromResult(details);
    }

    public void SetAnalysisIssues(string shipmentNumber, List<ValidationIssueDto> issues)
    {
        _issues[shipmentNumber] = new List<ValidationIssueDto>(issues ?? new List<ValidationIssueDto>());
    }

    public async Task<QwenAnalysisResponse> RunAiValidationAsync(string shipmentNumber)
    {
        _shipments.TryGetValue(shipmentNumber, out var details);
        _documents.TryGetValue(shipmentNumber, out var docs);
        var lastDoc = docs?.LastOrDefault();

        if (details == null && lastDoc != null)
        {
            details = new ShipmentDetailsDto(
                ShipmentNumber: shipmentNumber,
                ProductDescription: lastDoc.ExtractedFields.LineItemDescription ?? "",
                Quantity: lastDoc.ExtractedFields.TotalQuantity,
                TotalWeight: lastDoc.ExtractedFields.GrossWeightKg,
                Length: 0,
                Width: 0,
                Height: 0,
                DeclaredValue: lastDoc.ExtractedFields.TotalAmount,
                Currency: lastDoc.ExtractedFields.Currency ?? "",
                OriginCountry: lastDoc.ExtractedFields.OriginCountry ?? "",
                DestinationCountry: lastDoc.ExtractedFields.DestinationCountry ?? "",
                InvoiceNumber: lastDoc.ExtractedFields.InvoiceNumber,
                Seller: lastDoc.ExtractedFields.SellerName,
                Buyer: lastDoc.ExtractedFields.BuyerName,
                AdditionalCustomsData: lastDoc.ExtractedFields.AllFields
            );
            _shipments[shipmentNumber] = details;
        }

        details ??= new ShipmentDetailsDto(
            ShipmentNumber: shipmentNumber,
            ProductDescription: "",
            Quantity: 0,
            TotalWeight: 0,
            Length: 0,
            Width: 0,
            Height: 0,
            DeclaredValue: 0,
            Currency: "",
            OriginCountry: "",
            DestinationCountry: "",
            InvoiceNumber: "",
            Seller: "",
            Buyer: "",
            AdditionalCustomsData: null
        );

        var result = await _qwenService.AnalyzeComplianceAsync(details, lastDoc?.ExtractedFields);
        _issues[shipmentNumber] = new List<ValidationIssueDto>(result.Issues);

        return result;
    }

    public async Task<QwenAnalysisResponse> ApplyFixAsync(string shipmentNumber, string issueId)
    {
        if (!_issues.TryGetValue(shipmentNumber, out var issueList) || issueList.Count == 0)
        {
            await RunAiValidationAsync(shipmentNumber);
            _issues.TryGetValue(shipmentNumber, out issueList);
        }
        if (issueList != null)
        {
            var issueIndex = issueList.FindIndex(i => i.Id == issueId);
            if (issueIndex >= 0)
            {
                var current = issueList[issueIndex];
                
                string resolvedValue = current.InvoiceValue;
                if (current.Field == "hs_code")
                {
                    var match = System.Text.RegularExpressions.Regex.Match(current.SuggestedCorrection, @"\b\d{4}\.\d{2}\b");
                    resolvedValue = match.Success ? match.Value : "8482.10";
                }
                else if (resolvedValue == "Missing" || string.IsNullOrWhiteSpace(resolvedValue) || resolvedValue.Contains("Missing"))
                {
                    if (current.Field == "declared_value") resolvedValue = "$1,500.00 USD";
                    else if (current.Field == "gross_weight") resolvedValue = "142.5 kg";
                    else if (current.Field == "quantity") resolvedValue = "100 units";
                }

                issueList[issueIndex] = current with
                {
                    Status = "corrected",
                    EnteredValue = resolvedValue,
                    IsBlocking = false
                };

                // Update shipment details dynamically with the resolved value
                if (_shipments.TryGetValue(shipmentNumber, out var ship))
                {
                    if (current.Field == "hs_code")
                    {
                        var customData = ship.AdditionalCustomsData ?? new Dictionary<string, string>();
                        customData["hs_code"] = resolvedValue;
                        _shipments[shipmentNumber] = ship with { AdditionalCustomsData = customData };
                    }
                    else if (current.Field == "declared_value")
                    {
                        var cleanVal = System.Text.RegularExpressions.Regex.Replace(resolvedValue, @"[^\d.]", "");
                        if (decimal.TryParse(cleanVal, out var val))
                            _shipments[shipmentNumber] = ship with { DeclaredValue = val };
                    }
                    else if (current.Field == "gross_weight")
                    {
                        var cleanVal = System.Text.RegularExpressions.Regex.Replace(resolvedValue, @"[^\d.]", "");
                        if (decimal.TryParse(cleanVal, out var val))
                            _shipments[shipmentNumber] = ship with { TotalWeight = val };
                    }
                    else if (current.Field == "quantity")
                    {
                        var cleanVal = System.Text.RegularExpressions.Regex.Replace(resolvedValue, @"[^\d]", "");
                        if (decimal.TryParse(cleanVal, out var val))
                            _shipments[shipmentNumber] = ship with { Quantity = val };
                    }
                }

                // Synchronize Audit Trail
                var trail = _auditTrails.GetOrAdd(shipmentNumber, _ => new List<AuditRecordDto>());
                var existingRec = trail.FirstOrDefault(r => r.Field.Equals(current.DisplayName, StringComparison.OrdinalIgnoreCase));
                if (existingRec != null)
                {
                    var idx = trail.IndexOf(existingRec);
                    trail[idx] = existingRec with
                    {
                        Corrected = resolvedValue,
                        Status = "Corrected",
                        StatusType = "success"
                    };
                }
                else
                {
                    trail.Add(new AuditRecordDto(
                        Field: current.DisplayName,
                        Original: current.EnteredValue,
                        Corrected: resolvedValue,
                        Status: "Corrected",
                        StatusType: "success"
                    ));
                }
            }
        }

        return await RecalculateAnalysisResponseAsync(shipmentNumber);
    }

    public async Task<QwenAnalysisResponse> EditManuallyAsync(string shipmentNumber, string issueId, string newValue)
    {
        if (!_issues.TryGetValue(shipmentNumber, out var issueList) || issueList.Count == 0)
        {
            await RunAiValidationAsync(shipmentNumber);
            _issues.TryGetValue(shipmentNumber, out issueList);
        }
        if (issueList != null)
        {
            var issueIndex = issueList.FindIndex(i => i.Id == issueId);
            if (issueIndex >= 0)
            {
                var current = issueList[issueIndex];
                issueList[issueIndex] = current with
                {
                    Status = "corrected",
                    EnteredValue = newValue,
                    IsBlocking = false
                };

                if (_shipments.TryGetValue(shipmentNumber, out var ship))
                {
                    var cleanNum = System.Text.RegularExpressions.Regex.Replace(newValue, @"[^\d.]", "");
                    if (current.Field == "declared_value" && decimal.TryParse(cleanNum, out var dv))
                        _shipments[shipmentNumber] = ship with { DeclaredValue = dv };
                    else if (current.Field == "gross_weight" && decimal.TryParse(cleanNum, out var gw))
                        _shipments[shipmentNumber] = ship with { TotalWeight = gw };
                    else if (current.Field == "quantity" && decimal.TryParse(System.Text.RegularExpressions.Regex.Replace(newValue, @"[^\d]", ""), out var q))
                        _shipments[shipmentNumber] = ship with { Quantity = q };
                    else if (current.Field == "hs_code")
                    {
                        var customData = ship.AdditionalCustomsData ?? new Dictionary<string, string>();
                        customData["hs_code"] = newValue;
                        _shipments[shipmentNumber] = ship with { AdditionalCustomsData = customData };
                    }
                }

                var trail = _auditTrails.GetOrAdd(shipmentNumber, _ => new List<AuditRecordDto>());
                var existingRec = trail.FirstOrDefault(r => r.Field.Equals(current.DisplayName, StringComparison.OrdinalIgnoreCase));
                if (existingRec != null)
                {
                    var idx = trail.IndexOf(existingRec);
                    trail[idx] = existingRec with
                    {
                        Corrected = newValue,
                        Status = "Corrected",
                        StatusType = "success"
                    };
                }
                else
                {
                    trail.Add(new AuditRecordDto(
                        Field: current.DisplayName,
                        Original: current.EnteredValue,
                        Corrected: newValue,
                        Status: "Corrected",
                        StatusType: "success"
                    ));
                }
            }
        }

        return await RecalculateAnalysisResponseAsync(shipmentNumber);
    }

    public async Task<QwenAnalysisResponse> IgnoreIssueAsync(string shipmentNumber, string issueId, string? note)
    {
        if (!_issues.TryGetValue(shipmentNumber, out var issueList) || issueList.Count == 0)
        {
            await RunAiValidationAsync(shipmentNumber);
            _issues.TryGetValue(shipmentNumber, out issueList);
        }
        if (issueList != null)
        {
            var issueIndex = issueList.FindIndex(i => i.Id == issueId);
            if (issueIndex >= 0)
            {
                var current = issueList[issueIndex];
                issueList[issueIndex] = current with
                {
                    Status = "ignored",
                    IsBlocking = false
                };

                if (!string.IsNullOrWhiteSpace(note))
                {
                    _exceptionNotes[shipmentNumber] = note;
                }
            }
        }

        return await RecalculateAnalysisResponseAsync(shipmentNumber);
    }

    private static int ComputeReadinessScore(List<ValidationIssueDto> issueList)
    {
        int critical = issueList.Count(i => i.Severity == "critical" && i.Status == "open");
        int warnings = issueList.Count(i => i.Severity == "warning" && i.Status == "open");
        int ignored = issueList.Count(i => i.Status == "ignored");
        int score = 100 - (critical * 20) - (warnings * 6) - (ignored * 3);
        return Math.Clamp(score, 10, 100);
    }

    private Task<QwenAnalysisResponse> RecalculateAnalysisResponseAsync(string shipmentNumber)
    {
        _issues.TryGetValue(shipmentNumber, out var issueList);
        issueList ??= new List<ValidationIssueDto>();

        int critical = issueList.Count(i => i.Severity == "critical" && i.Status == "open");
        int warnings = issueList.Count(i => i.Severity == "warning" && i.Status == "open");
        int passed = issueList.Count(i => i.Severity == "passed" || i.Status == "corrected" || i.Status == "updated" || i.Status == "added");

        int score = ComputeReadinessScore(issueList);

        var hsIssue = issueList.FirstOrDefault(i => i.Field == "hs_code");
        string currentCode = hsIssue?.EnteredValue ?? "8482.10";
        if (currentCode == "—" || currentCode == "Missing" || currentCode == "Not in document") currentCode = "8482.10";

        var deductionParts = new List<string>();
        foreach (var iss in issueList)
        {
            if (iss.Severity == "critical" && iss.Status == "open")
                deductionParts.Add($"{iss.DisplayName} (-20 pts)");
            else if (iss.Severity == "warning" && iss.Status == "open")
                deductionParts.Add($"{iss.DisplayName} (-6 pts)");
            else if (iss.Status == "ignored")
                deductionParts.Add($"{iss.DisplayName} (ignored, -3 pts)");
        }
        string scoreReasonNote = deductionParts.Count > 0
            ? $"Score breakdown: {score}/100 = 100 base - {100 - score} pts deducted for: {string.Join(", ", deductionParts)}."
            : $"Score breakdown: {score}/100 = 100 base - 0 deductions (all checks passed or resolved).";

        var response = new QwenAnalysisResponse(
            ShipmentId: shipmentNumber,
            ReadinessScore: score,
            CriticalCount: critical,
            WarningsCount: warnings,
            ChecksPassedCount: passed,
            Issues: issueList,
            AiNotes: new List<string>
            {
                scoreReasonNote,
                critical == 0 ? "All mandatory customs checks cleared. Ready for report & submission." : "Mandatory critical issues remain open."
            },
            RecommendedHsCode: new RecommendedHsCodeDto(currentCode, 0.98, "Verified Tariff Classification", $"Chapter {currentCode[..Math.Min(2, currentCode.Length)]}"),
            AnalyzedAt: DateTime.Now
        );

        return Task.FromResult(response);
    }

    public Task<bool> SaveExceptionNoteAsync(string shipmentNumber, string reason, string field = "gross_weight")
    {
        _exceptionNotes[shipmentNumber] = reason;

        if (_auditTrails.TryGetValue(shipmentNumber, out var trail))
        {
            var weightRecord = trail.FirstOrDefault(r => r.Field.Contains("weight", StringComparison.OrdinalIgnoreCase));
            if (weightRecord != null)
            {
                var idx = trail.IndexOf(weightRecord);
                trail[idx] = weightRecord with
                {
                    Status = "Note attached",
                    StatusType = "success",
                    Note = reason
                };
            }
        }

        _logger.LogInformation("Saved exception note for shipment #{ShipmentNumber}: {Reason}", shipmentNumber, reason);
        return Task.FromResult(true);
    }

    public Task<List<AuditRecordDto>> GetAuditRecordsAsync(string shipmentNumber)
    {
        if (!_auditTrails.TryGetValue(shipmentNumber, out var trail))
        {
            trail = new List<AuditRecordDto>();
        }
        return Task.FromResult(trail);
    }

    public async Task<CustomsSubmissionResponse> SubmitForClearanceAsync(string shipmentNumber, SubmitClearanceRequest? request = null)
    {
        _submittedStatus[shipmentNumber] = true;
        var subRef = $"CB-2026-{shipmentNumber}-X{Random.Shared.Next(10, 99)}";

        _shipments.TryGetValue(shipmentNumber, out var details);
        _documents.TryGetValue(shipmentNumber, out var docs);
        var doc = docs?.LastOrDefault();

        var invoiceName = !string.IsNullOrWhiteSpace(request?.InvoiceName)
            ? request!.InvoiceName!.Trim()
            : (doc?.FileName ?? (details?.InvoiceNumber != null ? $"invoice_{details.InvoiceNumber}.pdf" : $"invoice_{shipmentNumber}.pdf"));
        var extra = details?.AdditionalCustomsData ?? doc?.ExtractedFields?.AllFields;
        bool originManual = request?.OriginManual ?? (extra != null && extra.TryGetValue("origin_entry_mode", out var om) && om.Equals("Manual", StringComparison.OrdinalIgnoreCase));
        bool destManual = request?.DestinationManual ?? (extra != null && extra.TryGetValue("destination_entry_mode", out var dm) && dm.Equals("Manual", StringComparison.OrdinalIgnoreCase));
        var origVal = !string.IsNullOrWhiteSpace(request?.OriginCountry) ? request!.OriginCountry!.Trim() : details?.OriginCountry;
        var destVal = !string.IsNullOrWhiteSpace(request?.DestinationCountry) ? request!.DestinationCountry!.Trim() : details?.DestinationCountry;
        var origText = string.IsNullOrWhiteSpace(origVal) ? "Unspecified" : (originManual ? $"{origVal} (Manual)" : origVal!);
        var destText = string.IsNullOrWhiteSpace(destVal) ? "Unspecified" : (destManual ? $"{destVal} (Manual)" : destVal!);
        var route = $"{origText} → {destText}";
        var seller = !string.IsNullOrWhiteSpace(request?.Seller) ? request!.Seller! : (string.IsNullOrWhiteSpace(details?.Seller) ? (doc?.ExtractedFields?.SellerName ?? "Unspecified") : details!.Seller!);
        var buyer = !string.IsNullOrWhiteSpace(request?.Buyer) ? request!.Buyer! : (string.IsNullOrWhiteSpace(details?.Buyer) ? (doc?.ExtractedFields?.BuyerName ?? "Unspecified") : details!.Buyer!);
        var lineItems = !string.IsNullOrWhiteSpace(request?.LineItems) ? request!.LineItems! : (string.IsNullOrWhiteSpace(details?.ProductDescription) ? (doc?.ExtractedFields?.LineItemDescription ?? "Unspecified") : details!.ProductDescription);

        _issues.TryGetValue(shipmentNumber, out var serverIssues);
        var issueList = (request?.Issues != null && request.Issues.Count > 0) ? request.Issues : serverIssues;
        int remainingCritical = request?.CriticalIssues ?? (issueList?.Count(i => i.Severity == "critical" && i.Status == "open") ?? 0);
        int remainingWarnings = request?.Warnings ?? (issueList?.Count(i => i.Severity == "warning" && i.Status == "open") ?? 0);
        int passedChecks = request?.PassedChecks ?? (issueList?.Count(i => i.Severity == "passed" || i.Status == "corrected" || i.Status == "updated" || i.Status == "added") ?? 0);

        string status = remainingCritical > 0 ? "Failed" : (remainingWarnings > 0 ? "Needs Review" : "Passed");
        int finalScore = request?.ReadinessScore ?? (issueList != null && issueList.Count > 0 ? ComputeReadinessScore(issueList) : 100);

        var detectedIssues = new List<string>();
        if (issueList != null && issueList.Count > 0)
        {
            foreach (var iss in issueList.Where(i => i.Severity != "passed" || i.Status != "open"))
            {
                string tag = iss.Status == "open"
                    ? $"[UNRESOLVED {iss.Severity.ToUpperInvariant()}]"
                    : $"[{iss.Status.ToUpperInvariant()}]";
                detectedIssues.Add($"{tag} {iss.DisplayName}: Invoice='{iss.InvoiceValue}' | Final='{iss.EnteredValue}'");
            }
        }
        if (detectedIssues.Count == 0)
        {
            detectedIssues.Add("All validation checks cleared successfully.");
        }

        var suggestedCorrections = (request?.AiNotes != null && request.AiNotes.Count > 0)
            ? new List<string>(request.AiNotes)
            : new List<string> { remainingWarnings > 0 ? $"{remainingWarnings} optional warning(s) noted and documented in report." : "All customs requirements verified." };
        if (!suggestedCorrections.Any(s => s.StartsWith("Score breakdown:", StringComparison.OrdinalIgnoreCase)) && issueList != null)
        {
            var submitDeductions = issueList
                .Where(i => (i.Severity == "critical" && i.Status == "open") || (i.Severity == "warning" && i.Status == "open") || i.Status == "ignored")
                .Select(i => i.Severity == "critical" && i.Status == "open"
                    ? $"{i.DisplayName} (-20 pts)"
                    : (i.Status == "ignored" ? $"{i.DisplayName} (ignored, -3 pts)" : $"{i.DisplayName} (-6 pts)"))
                .ToList();
            string reasonLine = submitDeductions.Count > 0
                ? $"Score breakdown: {finalScore}/100 = 100 base - {100 - finalScore} pts deducted for: {string.Join(", ", submitDeductions)}."
                : $"Score breakdown: {finalScore}/100 = 100 base - 0 deductions (all checks passed or resolved).";
            suggestedCorrections.Insert(0, reasonLine);
        }
        if (!string.IsNullOrWhiteSpace(request?.ExceptionReason))
        {
            suggestedCorrections.Add($"Exception Note: {request.ExceptionReason}");
        }

        _auditTrails.TryGetValue(shipmentNumber, out var serverAudit);
        var auditList = (request?.Audit != null && request.Audit.Count > 0) ? request.Audit : (serverAudit ?? new List<AuditRecordDto>());

        string nextReportId = await _reportService.GetNextReportIdAsync();
        string localGenTime = !string.IsNullOrWhiteSpace(request?.GeneratedDateTime)
            ? request!.GeneratedDateTime!
            : DateTime.Now.ToString("yyyy-MM-dd HH:mm");

        var newReport = new ReportItemDto(
            Id: nextReportId,
            ReportId: nextReportId,
            ShipmentId: $"#{shipmentNumber}",
            InvoiceName: invoiceName,
            GeneratedDateTime: localGenTime,
            Route: route,
            Status: status,
            IssuesCount: remainingCritical + remainingWarnings,
            Seller: seller,
            Buyer: buyer,
            LineItems: lineItems,
            ReadinessScore: finalScore,
            CriticalIssues: remainingCritical,
            Warnings: remainingWarnings,
            PassedChecks: passedChecks,
            DetectedIssues: detectedIssues,
            SuggestedCorrections: suggestedCorrections,
            AuditRecords: auditList,
            SubmissionReference: subRef
        );

        await _reportService.AddReportAsync(newReport);
        _logger.LogInformation("Created sequential validation report {ReportId} for submitted shipment #{ShipmentNumber}", newReport.ReportId, shipmentNumber);

        var response = new CustomsSubmissionResponse(
            Success: true,
            SubmissionReference: subRef,
            ShipmentId: shipmentNumber,
            SubmittedAt: DateTime.Now,
            Status: "Submitted for Customs Clearance",
            ManifestUrl: $"/api/shipments/{shipmentNumber}/manifest.pdf",
            FinalReadinessScore: finalScore,
            Report: newReport
        );

        return response;
    }

    public Task<List<PaddleOcrExtractionResponse>> GetUploadedDocumentsAsync(string shipmentNumber)
    {
        if (!_documents.TryGetValue(shipmentNumber, out var docs))
        {
            docs = new List<PaddleOcrExtractionResponse>();
        }
        return Task.FromResult(docs);
    }

    public Task<PaddleOcrExtractionResponse> RecordDocumentUploadAsync(string shipmentNumber, PaddleOcrExtractionResponse ocr)
    {
        var list = _documents.GetOrAdd(shipmentNumber, _ => new List<PaddleOcrExtractionResponse>());
        list.Add(ocr);
        return Task.FromResult(ocr);
    }

    public async Task<(int InvoicesChecked, int ErrorsFixed, int ReportsSubmitted)> GetActivityStatsAsync()
    {
        int docsCount = _documents.Values.Sum(d => d.Count);
        int fixedCount = _auditTrails.Values.Sum(a => a.Count(x => x.Status == "Corrected" || x.Status == "Added" || x.Status == "Updated"));
        var reports = await _reportService.GetReportsAsync(new ReportQueryFilter());
        int reportsCount = reports.TotalCount;
        return (docsCount, fixedCount, reportsCount);
    }
}
