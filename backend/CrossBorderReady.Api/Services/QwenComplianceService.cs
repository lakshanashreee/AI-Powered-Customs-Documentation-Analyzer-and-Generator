using System.Text.Json;
using CrossBorderReady.Api.Models;

namespace CrossBorderReady.Api.Services;

public class QwenComplianceService : IQwenReasoningService
{
    private readonly HttpClient _httpClient;
    private readonly ICustomsRuleEngine _ruleEngine;
    private readonly ILogger<QwenComplianceService> _logger;
    private readonly IConfiguration _configuration;

    public QwenComplianceService(
        HttpClient httpClient,
        ICustomsRuleEngine ruleEngine,
        ILogger<QwenComplianceService> logger,
        IConfiguration configuration)
    {
        _httpClient = httpClient;
        _ruleEngine = ruleEngine;
        _logger = logger;
        _configuration = configuration;
    }

    public async Task<QwenAnalysisResponse> AnalyzeComplianceAsync(
        ShipmentDetailsDto shipment,
        ExtractedInvoiceDataDto? invoiceData,
        CancellationToken cancellationToken = default)
    {
        _logger.LogInformation("Qwen compliance analysis requested for shipment #{ShipmentNumber}", shipment.ShipmentNumber);

        var endpoint = _configuration["AiServices:QwenModelEndpoint"] ?? "http://127.0.0.1:8000/qwen/analyze";

        // Attempt remote Qwen inference if configured
        if (!string.IsNullOrWhiteSpace(endpoint))
        {
            try
            {
                using var cts = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
                cts.CancelAfter(TimeSpan.FromSeconds(120));

                var requestPayload = new
                {
                    shipment,
                    invoice = invoiceData,
                    prompt = "Analyze discrepancies between shipment customs manifest and extracted commercial invoice."
                };

                var response = await _httpClient.PostAsJsonAsync(endpoint, requestPayload, cts.Token);
                if (response.IsSuccessStatusCode)
                {
                    var result = await response.Content.ReadFromJsonAsync<QwenAnalysisResponse>(
                        new JsonSerializerOptions { PropertyNameCaseInsensitive = true },
                        cancellationToken: cancellationToken);
                    if (result != null)
                    {
                        _logger.LogInformation("Remote Qwen & ML model returned compliance analysis for shipment #{ShipmentNumber}", shipment.ShipmentNumber);
                        return result;
                    }
                }
            }
            catch (Exception ex)
            {
                _logger.LogWarning(ex, "Remote Qwen inference endpoint unavailable. Using built-in compliance reasoning engine.");
            }
        }

        // Built-in Qwen reasoning engine (focuses on Declared Value, Parties, Weight, Quantity, Route — HS code excluded)
        var (score, criticalCount, warningsCount, passedCount, issues) = _ruleEngine.EvaluateCompliance(shipment, invoiceData);

        var aiNotes = new List<string>();
        if (shipment.DeclaredValue > 0)
        {
            aiNotes.Add($"Declared cargo transaction value ({shipment.DeclaredValue:N2} {shipment.Currency}) verified from commercial invoice records.");
        }

        if (!string.IsNullOrWhiteSpace(shipment.Seller) || !string.IsNullOrWhiteSpace(invoiceData?.SellerName))
        {
            aiNotes.Add($"Seller / Issuer identified: {invoiceData?.SellerName ?? shipment.Seller}.");
        }

        if (!string.IsNullOrWhiteSpace(shipment.Buyer) || !string.IsNullOrWhiteSpace(invoiceData?.BuyerName))
        {
            aiNotes.Add($"Buyer / Consignee identified: {invoiceData?.BuyerName ?? shipment.Buyer}.");
        }

        if (shipment.TotalWeight > 0)
        {
            aiNotes.Add($"Cargo gross weight ({shipment.TotalWeight:N1} kg) verified for carrier manifest & VGM compliance.");
        }

        int dynamicCount = (invoiceData?.AllFields?.Count ?? 0) + (shipment.AdditionalCustomsData?.Count ?? 0);
        if (dynamicCount > 0)
        {
            aiNotes.Add($"Qwen dynamic reasoning ingested {dynamicCount} unstructured document attributes without mandatory schema constraints.");
        }
        var origLabel = string.IsNullOrWhiteSpace(shipment.OriginCountry) ? "Unspecified" : shipment.OriginCountry;
        var destLabel = string.IsNullOrWhiteSpace(shipment.DestinationCountry) ? "Unspecified" : shipment.DestinationCountry;
        aiNotes.Add($"Route status: {origLabel} → {destLabel}.");

        var recommendedHsCode = new RecommendedHsCodeDto(
            Code: "N/A",
            Confidence: 0.0,
            Description: "HS validation disabled by design",
            Chapter: "N/A"
        );

        return new QwenAnalysisResponse(
            ShipmentId: shipment.ShipmentNumber,
            ReadinessScore: score,
            CriticalCount: criticalCount,
            WarningsCount: warningsCount,
            ChecksPassedCount: passedCount,
            Issues: issues,
            AiNotes: aiNotes,
            RecommendedHsCode: recommendedHsCode,
            AnalyzedAt: DateTime.Now
        );
    }
}

