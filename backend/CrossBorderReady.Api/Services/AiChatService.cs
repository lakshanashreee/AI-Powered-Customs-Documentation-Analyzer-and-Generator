using System.Net.Http.Json;
using System.Text.Json;
using System.Text.RegularExpressions;
using CrossBorderReady.Api.Data;
using CrossBorderReady.Api.Models;
using Microsoft.Data.Sqlite;

namespace CrossBorderReady.Api.Services;

public class AiChatService : IAiChatService
{
    private readonly ILogger<AiChatService> _logger;
    private readonly IHttpClientFactory _httpClientFactory;
    private readonly IConfiguration _configuration;

    public AiChatService(
        ILogger<AiChatService> logger,
        IHttpClientFactory httpClientFactory,
        IConfiguration configuration)
    {
        _logger = logger;
        _httpClientFactory = httpClientFactory;
        _configuration = configuration;
    }

    public async Task<AiChatResponse> AskAssistantAsync(AiChatRequest request, CancellationToken cancellationToken = default)
    {
        _logger.LogInformation("Processing AI chat query ({Source}): {Query}", request.Source ?? "copilot", request.Message);

        // Enrich context with live SQLite FAQs when query comes from Helpline or asks general platform questions
        var enrichedContext = await BuildEnrichedContextAsync(request);

        // 1. Primary: Autonomous Python AI Engine (Trained ML + WCO RAG + crossborder-qwen on GPU)
        var chatEndpoint = _configuration["AiServices:QwenChatEndpoint"] ?? "http://127.0.0.1:8000/qwen/chat";
        if (!string.IsNullOrWhiteSpace(chatEndpoint))
        {
            try
            {
                var client = _httpClientFactory.CreateClient();
                using var cts = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
                cts.CancelAfter(TimeSpan.FromSeconds(75));

                var payload = new
                {
                    message = request.Message,
                    shipmentId = request.ShipmentId,
                    context = enrichedContext,
                    history = request.History?.Select(h => new { sender = h.Sender, content = h.Content }),
                    source = request.Source ?? "copilot"
                };

                var res = await client.PostAsJsonAsync(chatEndpoint, payload, cts.Token);
                if (res.IsSuccessStatusCode)
                {
                    var parsed = await res.Content.ReadFromJsonAsync<AiChatResponse>(
                        new JsonSerializerOptions { PropertyNameCaseInsensitive = true },
                        cts.Token);
                    if (parsed != null && !string.IsNullOrWhiteSpace(parsed.Response))
                    {
                        return parsed;
                    }
                }
            }
            catch (Exception ex)
            {
                _logger.LogWarning(ex, "Trained AI service endpoint ({Endpoint}) unreachable. Attempting direct Ollama inference.", chatEndpoint);
            }
        }

        // 2. Secondary: Direct Ollama Inference using our custom domain-trained crossborder-qwen model
        var ollamaEndpoint = _configuration["AiServices:OllamaEndpoint"] ?? "http://localhost:11434/api/chat";
        var ollamaModel = _configuration["AiServices:OllamaModel"] ?? "crossborder-qwen";
        try
        {
            var client = _httpClientFactory.CreateClient();
            using var cts = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
            cts.CancelAfter(TimeSpan.FromSeconds(60));

            var messages = new List<object>();
            if (request.History != null)
            {
                foreach (var turn in request.History.TakeLast(6))
                {
                    messages.Add(new
                    {
                        role = turn.Sender.Equals("assistant", StringComparison.OrdinalIgnoreCase) ? "assistant" : "user",
                        content = turn.Content
                    });
                }
            }

            var userPrompt = !enrichedContext.Contains("[OUT_OF_BOX_QUERY]")
                ? $"[ACTIVE SHIPMENT & PLATFORM CONTEXT]\n{enrichedContext}\n\n[USER QUESTION]\n{request.Message}\n\n" +
                  "Provide an accurate, helpful, customs-compliant answer grounded in the project context above without markdown symbols (#, **, *, |, backticks). Never invent fake companies or amounts."
                : $"[USER QUESTION]\n{request.Message}\n\n" +
                  "This is an out-of-box or general question. Answer accurately, clearly, and helpfully using plain text without markdown symbols (#, **, *, |, backticks).";
            messages.Add(new { role = "user", content = userPrompt });

            var ollamaPayload = new
            {
                model = ollamaModel,
                messages,
                stream = false,
                keep_alive = "30m",
                options = new { temperature = 0.2, num_predict = 1024, repeat_penalty = 1.12 }
            };

            var res = await client.PostAsJsonAsync(ollamaEndpoint, ollamaPayload, cts.Token);
            if (res.IsSuccessStatusCode)
            {
                var json = await res.Content.ReadAsStringAsync(cts.Token);
                using var doc = JsonDocument.Parse(json);
                string? generatedText = null;

                if (doc.RootElement.TryGetProperty("message", out var msgProp) &&
                    msgProp.TryGetProperty("content", out var contentProp))
                {
                    generatedText = contentProp.GetString();
                }
                else if (doc.RootElement.TryGetProperty("response", out var respProp))
                {
                    generatedText = respProp.GetString();
                }

                if (!string.IsNullOrWhiteSpace(generatedText))
                {
                    return new AiChatResponse(
                        Response: generatedText.Trim(),
                        SuggestedFollowUps: new List<string>
                        {
                            "List all report names and scores",
                            "What issues/warnings were fixed in the recent report?",
                            "How do I fix missing document fields?"
                        },
                        Timestamp: DateTime.Now,
                        ModelUsed: $"{ollamaModel} (Direct Ollama GPU)"
                    );
                }
            }
        }
        catch (Exception ex)
        {
            _logger.LogWarning(ex, "Direct Ollama inference failed. Using structured context emergency fallback.");
        }

        // 3. Emergency Fallback (if both Python AI service and Ollama are offline)
        return BuildEmergencyFallback(request, enrichedContext);
    }

    private async Task<string> BuildEnrichedContextAsync(AiChatRequest request)
    {
        var lowMsg = (request.Message ?? "").Trim().ToLowerInvariant();
        bool isGreeting = Regex.IsMatch(lowMsg, @"^(hi+|hii+|hey+|hello+|good\s*(morning|afternoon|evening)|thanks?|thank\s*you|ok+|bye+|yo+|hola+)\b[!.?\s]*$");
        if (isGreeting)
        {
            return $"[GREETING] User said: {request.Message}";
        }

        var parts = new List<string>();
        var normMsg = Regex.Replace(lowMsg, @"\b(?:rpt|report)\s*[-#]?\s*(\d+)\b", "rpt-$1");
        var explicitRptIds = Regex.Matches(normMsg, @"\brpt-\d+\b").Select(m => m.Value).ToHashSet();

        bool isDraftingOrOutOfBox = (Regex.IsMatch(normMsg, @"\b(write|draft|email|difference\s+between)\b")) &&
            explicitRptIds.Count == 0 &&
            !normMsg.Contains("crossborder") && !normMsg.Contains("dashboard") && !normMsg.Contains("generated reports");

        bool isProjectOrDashboardQuery =
            !isDraftingOrOutOfBox && (
                explicitRptIds.Count > 0 ||
                Regex.IsMatch(normMsg, @"\b(crossborder|dashboard|navigation|tabs?|step\s*[1-4]|uploads?|uploaded|uploading|validat(?:e|ion|ing)|review|fix|submit(?:ted|ting)?|reports?|score|readiness|account|profile|broker|strictness|help|faqs?|copilot|helpline|rename|delete|paddleocr|rapidocr|ocr|shipment|invoices?|manual|warnings?|critical|audit|hs\s*codes?|harmonized|this\s+project)\b")
            );

        if (isProjectOrDashboardQuery && !string.IsNullOrWhiteSpace(request.Context))
        {
            parts.Add($"[ACTIVE FRONTEND SHIPMENT & WORKBENCH STATE]\n{request.Context.Trim()}");
        }

        if (normMsg.Contains("dashboard") || normMsg.Contains("how to use") || normMsg.Contains("how do i") || normMsg.Contains("platform") || normMsg.Contains("project") || normMsg.Contains("step ") || normMsg.Contains("feature") || normMsg.Contains("tab") || normMsg.Contains("hs code") || normMsg.Contains("hs ") || normMsg.Contains("harmonized"))
        {
            parts.Add(
                "[CROSSBORDER READY FULL PLATFORM MAP]\n" +
                "Navigation Tabs: Shipments (4-step gated workflow), Generated Reports (SQLite archive + search/status/destination filters + multi-select checkboxes + Export PDF / Export All combined single-PDF + View drawer + soft-red Delete confirmation, strictly scoped so only Admin Officer sees all users' reports while Shipper & Broker see only their own), Help (SQLite FAQs + AI Chatbot), Account (Personal Info + admin-verified read-only Company & Shipper Details for Shipper/Broker only, omitted for Admin Officer).\n" +
                "Pipeline Steps: Step 1 Upload & Details (single-file upload & clickable preview, Customs Summary, All Extracted Fields, optional Rename Invoice Name, optional Manual Origin/Destination, multi-product Product 1..N extraction in native currency) -> Step 2 AI Validation (Readiness Score + Why score breakdown + Proceeds cleanly when Critical=0) -> Step 3 Review & Fix (Severity filter, Accept fix, Edit manually, Ignore, Invoice preview) -> Step 4 Report & Submit (Score Calculation breakdown, open warning badges, Exception Note, Download PDF, single-submit lock creating sequential RPT-1..N with local timestamp).\n" +
                "HS Code Policy: HS code validation is NOT part of CrossBorder Ready's active pipeline (removed intentionally because most uploaded invoices and sample receipts do not contain HS codes; the app checks Declared Value & Currency, Seller, Buyer, Locations, Products, Weight, and Quantity).\n" +
                "Score Formula: 100 base - 20 per open Critical - 6 per open Warning - 3 per Ignored notice (min floor 10)."
            );
        }

        try
        {
            bool isAdminChat = string.Equals(request.UserId, "user-2", StringComparison.OrdinalIgnoreCase) ||
                               (!string.IsNullOrWhiteSpace(request.UserRole) && request.UserRole.Contains("Admin", StringComparison.OrdinalIgnoreCase));

            using var conn = new SqliteConnection(DatabaseInitializer.UsersConnectionString);
            await conn.OpenAsync();
            using var adminConn = new SqliteConnection(DatabaseInitializer.AdminConnectionString);
            await adminConn.OpenAsync();

            // 1. Live SQLite ValidationReports (ordered newest first) + structured JSON for scoped AI reasoning
            var stopTokens = new HashSet<string> {
                "what", "list", "show", "tell", "about", "everything", "report", "reports",
                "invoice", "invoices", "recent", "latest", "last", "most", "saved", "names",
                "name", "fixed", "issue", "issues", "warning", "warnings", "which", "remain",
                "open", "all", "the", "this", "that", "from", "with", "and", "for", "are",
                "how", "does", "can", "you", "any", "has", "was", "were", "their", "have",
                "will", "give", "find", "check", "mention", "out", "get", "status", "there", "please", "project", "analyze", "result", "results"
            };
            var queryTokens = Regex.Split(normMsg, @"[^a-z0-9-]+")
                .Where(t => (Regex.IsMatch(t, @"^(rpt-\d+|\d{2,})$") || (t.Length >= 4 && !stopTokens.Contains(t))) && t != "rpt")
                .ToHashSet();
            bool isConceptualHowTo = (lowMsg.Contains("how does") || lowMsg.Contains("how do i") || lowMsg.Contains("how to ") || lowMsg.Contains("what is ") || lowMsg.Contains("why does") || lowMsg.Contains("calculate")) && !lowMsg.Contains("recent") && !lowMsg.Contains("list") && !lowMsg.Contains("saved") && !lowMsg.Contains("my ") && explicitRptIds.Count == 0;
            bool hasReportKeyword = lowMsg.Contains("report") || lowMsg.Contains("invoice") || lowMsg.Contains("recent") || lowMsg.Contains("latest") || lowMsg.Contains("fixed") || explicitRptIds.Count > 0 || lowMsg.Contains("warning") || lowMsg.Contains("issue") || lowMsg.Contains("submitted");
            bool asksRecentOnly = (lowMsg.Contains("recent") || lowMsg.Contains("latest") || lowMsg.Contains("last report")) && explicitRptIds.Count == 0;

            using (var rptCmd = isAdminChat ? adminConn.CreateCommand() : conn.CreateCommand())
            {
                if (isAdminChat)
                {
                    rptCmd.CommandText = @"
                        SELECT ReportId, ShipmentId, InvoiceName, GeneratedDateTime, Route, Status,
                               IssuesCount, ReadinessScore, CriticalIssues, Warnings, PassedChecks,
                               Seller, Buyer, LineItems, DetectedIssuesJson, SuggestedCorrectionsJson,
                               AuditRecordsJson, SubmittedAt, CreatedByUserName, UserLifecycleStatus
                        FROM AdminReports
                        ORDER BY GeneratedDateTime DESC, rowid DESC
                        LIMIT 30;
                    ";
                }
                else if (!string.IsNullOrWhiteSpace(request.UserId))
                {
                    rptCmd.CommandText = @"
                        SELECT ReportId, ShipmentId, InvoiceName, GeneratedDateTime, Route, Status,
                               IssuesCount, ReadinessScore, CriticalIssues, Warnings, PassedChecks,
                               Seller, Buyer, LineItems, DetectedIssuesJson, SuggestedCorrectionsJson,
                               AuditRecordsJson, SubmittedAt, CreatedByUserName, 'Active' AS UserLifecycleStatus
                        FROM ValidationReports
                        WHERE LOWER(CreatedByUserId) = LOWER(@ChatUserId)
                        ORDER BY GeneratedDateTime DESC, rowid DESC
                        LIMIT 30;
                    ";
                    rptCmd.Parameters.AddWithValue("@ChatUserId", request.UserId.Trim());
                }
                else
                {
                    rptCmd.CommandText = @"
                        SELECT ReportId, ShipmentId, InvoiceName, GeneratedDateTime, Route, Status,
                               IssuesCount, ReadinessScore, CriticalIssues, Warnings, PassedChecks,
                               Seller, Buyer, LineItems, DetectedIssuesJson, SuggestedCorrectionsJson,
                               AuditRecordsJson, SubmittedAt, CreatedByUserName, 'Active' AS UserLifecycleStatus
                        FROM ValidationReports
                        WHERE 1 = 0;
                    ";
                }
                var summaryLines = new List<string>();
                var matchedBlocks = new List<string>();
                var fallbackBlocks = new List<string>();
                var reportsJsonObjects = new List<object>();
                int rowIndex = 0;

                using var reader = await rptCmd.ExecuteReaderAsync();
                while (await reader.ReadAsync())
                {
                    rowIndex++;
                    string reportId = reader.IsDBNull(0) ? "" : reader.GetString(0);
                    string shipId = reader.IsDBNull(1) ? "" : reader.GetString(1);
                    string invName = reader.IsDBNull(2) ? "" : reader.GetString(2);
                    string genTime = reader.IsDBNull(3) ? "" : reader.GetString(3);
                    string route = reader.IsDBNull(4) ? "" : reader.GetString(4);
                    string status = reader.IsDBNull(5) ? "" : reader.GetString(5);
                    int issuesCount = reader.IsDBNull(6) ? 0 : reader.GetInt32(6);
                    int score = reader.IsDBNull(7) ? 0 : reader.GetInt32(7);
                    int critCount = reader.IsDBNull(8) ? 0 : reader.GetInt32(8);
                    int warnCount = reader.IsDBNull(9) ? 0 : reader.GetInt32(9);
                    int passCount = reader.IsDBNull(10) ? 0 : reader.GetInt32(10);
                    string seller = reader.IsDBNull(11) ? "" : reader.GetString(11);
                    string buyer = reader.IsDBNull(12) ? "" : reader.GetString(12);
                    string lineItems = reader.IsDBNull(13) ? "" : reader.GetString(13);
                    string detJson = reader.IsDBNull(14) ? "[]" : reader.GetString(14);
                    string corrJson = reader.IsDBNull(15) ? "[]" : reader.GetString(15);
                    string auditJson = reader.IsDBNull(16) ? "[]" : reader.GetString(16);
                    string subRef = reader.IsDBNull(17) ? "" : reader.GetString(17);
                    string submittedBy = reader.IsDBNull(18) ? "" : reader.GetString(18);
                    string lifecycleStatus = reader.IsDBNull(19) || string.IsNullOrWhiteSpace(reader.GetString(19)) ? "Active" : reader.GetString(19);

                    var detectedList = new List<string>();
                    var fixedList = new List<string>();
                    var ignoredList = new List<string>();
                    var openList = new List<string>();

                    try
                    {
                        detectedList = JsonSerializer.Deserialize<List<string>>(detJson) ?? new List<string>();
                        foreach (var d in detectedList)
                        {
                            var dl = d.ToLowerInvariant();
                            if (dl.Contains("[corrected]") || dl.Contains("[updated]") || dl.Contains("[added]"))
                                fixedList.Add(d);
                            else if (dl.Contains("[ignored]"))
                                ignoredList.Add(d);
                            else if (dl.Contains("[unresolved") || dl.Contains("warning") || dl.Contains("missing"))
                                openList.Add(d);
                        }
                    }
                    catch { }

                    var auditSummary = new List<string>();
                    try
                    {
                        var audits = JsonSerializer.Deserialize<List<AuditRecordDto>>(auditJson) ?? new List<AuditRecordDto>();
                        foreach (var a in audits)
                        {
                            var st = (a.Status ?? "").ToLowerInvariant();
                            string entry = $"{a.Field}: '{a.Original}' -> '{a.Corrected}' [{a.Status}]{(string.IsNullOrWhiteSpace(a.Note) ? "" : $" (Note: {a.Note})")}";
                            auditSummary.Add(entry);
                            if (st is "corrected" or "updated" or "added")
                                fixedList.Add(entry);
                            else if (st == "ignored")
                                ignoredList.Add(entry);
                            else if ((critCount > 0 || warnCount > 0) && (st.Contains("note") || a.Corrected.Contains("Pending")) && openList.Count == 0 && detectedList.Any(x => !x.Contains("cleared successfully", StringComparison.OrdinalIgnoreCase)))
                                openList.Add($"{a.Field}: Unresolved / Pending review");
                        }
                    }
                    catch { }

                    var sugList = new List<string>();
                    try { sugList = JsonSerializer.Deserialize<List<string>>(corrJson) ?? new List<string>(); } catch { }

                    reportsJsonObjects.Add(new
                    {
                        reportId,
                        shipmentId = shipId,
                        invoiceName = invName,
                        generatedDateTime = genTime,
                        route,
                        status,
                        issuesCount,
                        readinessScore = score,
                        criticalIssues = critCount,
                        warnings = warnCount,
                        passedChecks = passCount,
                        seller,
                        buyer,
                        lineItems,
                        submissionReference = subRef,
                        submittedBy,
                        lifecycleStatus,
                        fixedIssues = fixedList.Distinct().ToList(),
                        openIssues = openList.Distinct().ToList(),
                        ignoredIssues = ignoredList.Distinct().ToList(),
                        detectedIssues = detectedList,
                        aiNotes = sugList.Take(4).ToList()
                    });

                    summaryLines.Add(
                        $"{rowIndex}. ReportID={reportId} | InvoiceName=\"{invName}\" | Shipment={shipId} | SubmittedBy={submittedBy} | Lifecycle={lifecycleStatus} | Generated={genTime} | Status={status} | Score={score}/100 | OpenIssues={issuesCount} (Crit={critCount}, Warn={warnCount}, Passed={passCount}) | Route={route} | Seller={seller} | Buyer={buyer}"
                    );

                    string searchable = $"{reportId} {shipId} {invName} {seller} {buyer} {lineItems} {route}".ToLowerInvariant();
                    bool matchesQuery = explicitRptIds.Count > 0
                        ? explicitRptIds.Contains(reportId.ToLowerInvariant())
                        : (queryTokens.Count > 0 && queryTokens.Any(tok => Regex.IsMatch(searchable, $@"\b{Regex.Escape(tok)}\b") || (tok.Length >= 5 && searchable.Contains(tok))));

                    if (matchesQuery || (asksRecentOnly ? rowIndex == 1 : rowIndex <= 2))
                    {
                        string block =
                            $"--- {(rowIndex == 1 ? "MOST RECENT REPORT" : $"REPORT #{rowIndex}")} ({reportId}) ---\n" +
                            $"Invoice Name: {invName} | Shipment: {shipId} | Ref: {(string.IsNullOrWhiteSpace(subRef) ? "N/A" : subRef)}\n" +
                            $"Generated: {genTime} | Route: {route} | Status: {status} | Score: {score}/100 (Critical={critCount}, Warnings={warnCount}, Passed={passCount})\n" +
                            $"Seller: {seller} | Buyer: {buyer}\n" +
                            $"Line Items: {lineItems}\n" +
                            $"Fixed Issues: {(fixedList.Count > 0 ? string.Join(" ; ", fixedList.Distinct()) : "None")}\n" +
                            $"Open Issues: {(openList.Count > 0 ? string.Join(" ; ", openList.Distinct()) : "None")}\n" +
                            $"Ignored Exceptions: {(ignoredList.Count > 0 ? string.Join(" ; ", ignoredList.Distinct()) : "None")}\n" +
                            $"AI Notes: {(sugList.Count > 0 ? string.Join(" ; ", sugList.Take(4)) : "None")}";

                        if (matchesQuery && matchedBlocks.Count < 2)
                            matchedBlocks.Add(block);
                        else if ((asksRecentOnly ? rowIndex == 1 : rowIndex <= 2) && fallbackBlocks.Count < 2)
                            fallbackBlocks.Add(block);
                    }
                }

                var selectedDetails = matchedBlocks.Count > 0 ? matchedBlocks : fallbackBlocks;
                bool matchedSavedReportEntity = matchedBlocks.Count > 0;
                bool asksReportsOrInvoice = !isConceptualHowTo && (hasReportKeyword || matchedSavedReportEntity);
                if (asksReportsOrInvoice)
                {
                    var jsonOpts = new JsonSerializerOptions
                    {
                        Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping
                    };
                    parts.Add("[REPORTS_JSON]\n" + JsonSerializer.Serialize(reportsJsonObjects, jsonOpts));
                    if (summaryLines.Count > 0)
                    {
                        parts.Add($"[ALL SAVED VALIDATION REPORTS IN DATABASE ({summaryLines.Count} total, newest first)]\n" + string.Join("\n", summaryLines));
                        if (selectedDetails.Count > 0)
                        {
                            parts.Add("[DETAILED REPORT AUDIT & INVOICE RECORDS]\n" + string.Join("\n\n", selectedDetails));
                        }
                    }
                    else
                    {
                        parts.Add("[ALL SAVED VALIDATION REPORTS IN DATABASE]\nNo reports have been submitted/saved in the database yet.");
                    }
                }
            }

            // 2. Shipper Profile Metadata (when relevant)
            if (lowMsg.Contains("account") || lowMsg.Contains("company") || lowMsg.Contains("profile") || lowMsg.Contains("eori") || lowMsg.Contains("broker"))
            {
                using var shipCmd = conn.CreateCommand();
                shipCmd.CommandText = "SELECT CompanyName, BrokerAccountNumber, Country, EoriNumber, Ein, IecGstNumber, DefaultCurrency, DefaultIncoterms FROM ShipperProfiles LIMIT 1;";
                using var sr = await shipCmd.ExecuteReaderAsync();
                if (await sr.ReadAsync())
                {
                    parts.Add($"[ACCOUNT SHIPPER PROFILE]\nCompany={sr.GetString(0)}, BrokerAcct={sr.GetString(1)}, Country={sr.GetString(2)}, EORI={sr.GetString(3)}, EIN={sr.GetString(4)}, IEC/GST={sr.GetString(5)}, DefaultCurrency={sr.GetString(6)}, Incoterms={sr.GetString(7)}");
                }
            }

            // 3. SQLite FAQ entries (for Helpline or project workflow questions)
            if (isProjectOrDashboardQuery || (request.Source ?? "").Equals("helpline", StringComparison.OrdinalIgnoreCase))
            {
                using var cmd = conn.CreateCommand();
                cmd.CommandText = "SELECT Category, Question, Answer FROM FaqItems ORDER BY SortOrder ASC;";
                var faqLines = new List<string>();
                using var reader = await cmd.ExecuteReaderAsync();
                while (await reader.ReadAsync())
                {
                    faqLines.Add($"[{reader.GetString(0)}] Q: {reader.GetString(1)} A: {reader.GetString(2)}");
                }
                if (faqLines.Count > 0)
                {
                    parts.Add("[PLATFORM HELP FAQS]\n" + string.Join("\n", faqLines));
                }
            }
        }
        catch (Exception ex)
        {
            _logger.LogWarning(ex, "Database context enrichment warning.");
        }

        if (parts.Count == 0)
        {
            parts.Add($"[OUT_OF_BOX_QUERY] {request.Message}");
        }

        return string.Join("\n\n", parts);
    }

    private static AiChatResponse BuildEmergencyFallback(AiChatRequest request, string enrichedContext)
    {
        var msg = request.Message.Trim().ToLowerInvariant();
        string seller = "";
        string buyer = "";
        string cargo = "";

        var sellerM = Regex.Match(enrichedContext, @"Seller(?:\s*/\s*Exporter)?:\s*([^;\n]+)", RegexOptions.IgnoreCase);
        if (sellerM.Success) seller = sellerM.Groups[1].Value.Trim();
        var buyerM = Regex.Match(enrichedContext, @"Buyer(?:\s*/\s*Consignee)?:\s*([^;\n]+)", RegexOptions.IgnoreCase);
        if (buyerM.Success) buyer = buyerM.Groups[1].Value.Trim();
        var cargoM = Regex.Match(enrichedContext, @"Cargo:\s*""([^""]+)""", RegexOptions.IgnoreCase);
        if (cargoM.Success) cargo = cargoM.Groups[1].Value.Trim();

        string reply;
        if (msg.Contains("report") || msg.Contains("invoice") || msg.Contains("fixed") || msg.Contains("warning"))
        {
            var rptMatch = Regex.Match(enrichedContext, @"\[ALL SAVED VALIDATION REPORTS IN DATABASE[^\]]*\]\n([\s\S]*?)(?=\n\n\[|$)");
            var detMatch = Regex.Match(enrichedContext, @"\[DETAILED REPORT AUDIT & INVOICE RECORDS\]\n([\s\S]*?)(?=\n\n\[|$)");
            var sb = new System.Text.StringBuilder();
            if (rptMatch.Success)
            {
                sb.AppendLine("Saved Validation Reports");
                sb.AppendLine(rptMatch.Groups[1].Value.Trim());
            }
            if (detMatch.Success)
            {
                sb.AppendLine("\nDetailed Report Findings & Fixed Issues");
                sb.AppendLine(detMatch.Groups[1].Value.Trim());
            }
            reply = sb.Length > 0 ? sb.ToString().Trim() : enrichedContext;
        }
        else if (msg.Contains("company") || msg.Contains("seller") || msg.Contains("buyer"))
        {
            reply = $"Exporter / Seller: {(string.IsNullOrWhiteSpace(seller) ? "Not present in uploaded document" : seller)}\n" +
                    $"Importer / Consignee: {(string.IsNullOrWhiteSpace(buyer) ? "Not present in uploaded document" : buyer)}\n" +
                    $"Cargo: {(string.IsNullOrWhiteSpace(cargo) ? "Unspecified" : cargo)}";
        }
        else
        {
            reply = $"The local Qwen LLM runtime (`crossborder-qwen` / `ai_service`) is temporarily unreachable to answer \"{request.Message}\" dynamically. " +
                    "Start Ollama and the Python AI service (`ai_service/app.py` on port 8000) for full autonomous customs reasoning.";
        }

        return new AiChatResponse(
            Response: reply,
            SuggestedFollowUps: new List<string> { "List all report names", "What was fixed in the recent report?", "How do I use the dashboard and reports?" },
            Timestamp: DateTime.Now,
            ModelUsed: "Emergency Offline Fallback"
        );
    }
}
