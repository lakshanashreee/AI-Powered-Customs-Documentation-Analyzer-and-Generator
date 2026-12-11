using CrossBorderReady.Api.Data;
using CrossBorderReady.Api.Models;
using CrossBorderReady.Api.Services;
using Microsoft.AspNetCore.Mvc;

// Initialize SQLite Database and Seed Users
DatabaseInitializer.Initialize();

var builder = WebApplication.CreateBuilder(args);

// Ensure appsettings.json is loaded reliably, while allowing environment variables (e.g. Docker Compose) to override it
builder.Configuration.AddJsonFile(
    Path.Combine(AppContext.BaseDirectory, "appsettings.json"),
    optional: true,
    reloadOnChange: true);
builder.Configuration.AddEnvironmentVariables();

// Explicitly bind to port 5000 on localhost locally, or allow ASPNETCORE_URLS override in containers
if (string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("ASPNETCORE_URLS")))
{
    builder.WebHost.UseUrls("http://localhost:5000");
}

// ==========================================
// 1. Dependency Injection Configuration
// ==========================================

// Add CORS Policy for React Frontend
builder.Services.AddCors(options =>
{
    options.AddPolicy("AllowReactApp", policy =>
    {
        policy.SetIsOriginAllowed(_ => true)
              .AllowAnyHeader()
              .AllowAnyMethod();
    });
});

// Bypass system proxy for local AI microservices (FastAPI port 8000 & Ollama port 11434)
HttpClient.DefaultProxy = new System.Net.WebProxy();
builder.Services.AddHttpClient();
builder.Services.ConfigureHttpClientDefaults(http =>
{
    http.ConfigurePrimaryHttpMessageHandler(() => new HttpClientHandler { UseProxy = false });
});

// Register Core Domain Services & AI Pipelines
builder.Services.AddSingleton<IAuthService, AuthService>();
builder.Services.AddSingleton<IOcrExtractionService, PaddleOcrExtractionService>();
builder.Services.AddSingleton<ICustomsRuleEngine, CustomsComplianceEngine>();
builder.Services.AddSingleton<IQwenReasoningService, QwenComplianceService>();
builder.Services.AddSingleton<IShipmentService, ShipmentService>();
builder.Services.AddSingleton<IReportService, ReportService>();
builder.Services.AddSingleton<IAccountService, AccountService>();
builder.Services.AddSingleton<IAiChatService, AiChatService>();

// Swagger / OpenAPI Setup
builder.Services.AddEndpointsApiExplorer();
builder.Services.AddSwaggerGen();

var app = builder.Build();

// ==========================================
// 2. HTTP Request Pipeline & Middleware
// ==========================================

app.UseSwagger();
app.UseSwaggerUI(c =>
{
    c.SwaggerEndpoint("/swagger/v1/swagger.json", "CrossBorder Ready v1");
    c.RoutePrefix = "swagger";
});

app.UseCors("AllowReactApp");

// ==========================================
// 3. API Endpoints
// ==========================================

// --- Group: Health Check & SQLite Live Verification ---
app.MapGet("/api/health", () =>
{
    var dbStatus = DatabaseInitializer.TestConnection();
    return Results.Ok(new
    {
        Status = dbStatus.Connected ? "Healthy" : "Degraded",
        Service = "CrossBorder Ready .NET 10 API",
        Timestamp = DateTime.Now,
        Port = 5000,
        Database = new
        {
            Type = "SQLite (crossborder_users.db + crossborder_admin.db)",
            Connected = dbStatus.Connected,
            Path = dbStatus.Path,
            UserCount = dbStatus.UserCount,
            ReportsCount = dbStatus.ReportsCount,
            Tables = dbStatus.Tables,
            Error = dbStatus.ErrorMessage
        },
        Features = new[] { "PaddleOCR Ingestion", "Qwen-2.5 Discrepancy Reasoning", "Customs Tariff Validation Engine", "SQLite Auth" }
    });
})
.WithName("HealthCheck")
.WithTags("System");

// --- Group: Help FAQs (SQLite Database) ---
app.MapGet("/api/help/faqs", async () =>
{
    var faqs = new List<object>();
    using var conn = new Microsoft.Data.Sqlite.SqliteConnection(DatabaseInitializer.UsersConnectionString);
    await conn.OpenAsync();
    using var cmd = conn.CreateCommand();
    cmd.CommandText = "SELECT Id, Category, Question, Answer, SortOrder FROM FaqItems ORDER BY SortOrder ASC;";
    using var reader = await cmd.ExecuteReaderAsync();
    while (await reader.ReadAsync())
    {
        faqs.Add(new
        {
            id = reader.GetString(0),
            category = reader.GetString(1),
            question = reader.GetString(2),
            answer = reader.GetString(3),
            sortOrder = reader.GetInt32(4)
        });
    }
    return Results.Ok(faqs);
})
.WithName("GetFaqs")
.WithTags("Help");

// --- Group: Authentication (SQLite Database) ---
app.MapPost("/api/auth/login", async ([FromBody] LoginRequest request, IAuthService authService) =>
{
    var response = await authService.LoginAsync(request);
    return response.Success ? Results.Ok(response) : Results.Json(response, statusCode: 401);
})
.WithName("Login")
.WithTags("Authentication");

app.MapGet("/api/auth/users", async (IAuthService authService) =>
{
    var users = await authService.GetRegisteredUsersAsync();
    return Results.Ok(users);
})
.WithName("GetRegisteredUsers")
.WithTags("Authentication");

// --- Group: PaddleOCR Document Ingestion ---
app.MapPost("/api/ocr/extract", async (
    IFormFile document,
    IOcrExtractionService ocrService,
    IShipmentService shipmentService,
    [FromQuery] string? shipmentNumber,
    CancellationToken ct) =>
{
    if (document == null || document.Length == 0)
    {
        return Results.BadRequest(new { Error = "No document provided for OCR extraction." });
    }

    var extraction = await ocrService.ExtractInvoiceAsync(document, ct);
    var targetShipment = shipmentNumber ?? "0412";
    await shipmentService.RecordDocumentUploadAsync(targetShipment, extraction);

    return Results.Ok(extraction);
})
.WithName("ExtractDocumentWithPaddleOcr")
.WithTags("OCR Pipeline")
.DisableAntiforgery();

// --- Group: Qwen Compliance Reasoning & Analysis ---
app.MapPost("/api/qwen/analyze", async (
    [FromBody] ShipmentDetailsDto shipment,
    IQwenReasoningService qwenService,
    IShipmentService shipmentService,
    CancellationToken ct) =>
{
    await shipmentService.SaveShipmentDetailsAsync(shipment);
    var docs = await shipmentService.GetUploadedDocumentsAsync(shipment.ShipmentNumber);
    var lastDoc = docs.LastOrDefault();

    var analysis = await qwenService.AnalyzeComplianceAsync(shipment, lastDoc?.ExtractedFields, ct);
    shipmentService.SetAnalysisIssues(shipment.ShipmentNumber, analysis.Issues);
    return Results.Ok(analysis);
})
.WithName("RunQwenComplianceAnalysis")
.WithTags("AI Reasoning");

// --- Group: Shipments Management & Wizard Actions ---
app.MapGet("/api/shipments/{id}", async (string id, IShipmentService shipmentService) =>
{
    var shipment = await shipmentService.GetShipmentAsync(id);
    return shipment != null ? Results.Ok(shipment) : Results.NotFound(new { Message = $"Shipment #{id} not found." });
})
.WithName("GetShipmentById")
.WithTags("Shipments");

app.MapPost("/api/shipments", async ([FromBody] ShipmentDetailsDto details, IShipmentService shipmentService) =>
{
    var saved = await shipmentService.SaveShipmentDetailsAsync(details);
    return Results.Ok(saved);
})
.WithName("SaveShipmentDetails")
.WithTags("Shipments");

app.MapPost("/api/shipments/{id}/validate", async (string id, IShipmentService shipmentService) =>
{
    var analysis = await shipmentService.RunAiValidationAsync(id);
    return Results.Ok(analysis);
})
.WithName("ValidateShipment")
.WithTags("Shipments");

app.MapPost("/api/shipments/{id}/apply-fix", async (string id, [FromBody] ApplyFixRequest request, IShipmentService shipmentService) =>
{
    var updated = await shipmentService.ApplyFixAsync(id, request.IssueId);
    return Results.Ok(updated);
})
.WithName("ApplyFix")
.WithTags("Shipments");

app.MapPost("/api/shipments/{id}/edit-field", async (string id, [FromBody] ManualEditRequest request, IShipmentService shipmentService) =>
{
    var updated = await shipmentService.EditManuallyAsync(id, request.IssueId, request.NewValue);
    return Results.Ok(updated);
})
.WithName("EditFieldManually")
.WithTags("Shipments");

app.MapPost("/api/shipments/{id}/ignore-issue", async (string id, [FromBody] IgnoreIssueRequest request, IShipmentService shipmentService) =>
{
    var updated = await shipmentService.IgnoreIssueAsync(id, request.IssueId, request.Note);
    return Results.Ok(updated);
})
.WithName("IgnoreIssue")
.WithTags("Shipments");

app.MapPost("/api/shipments/{id}/exception-note", async (string id, [FromBody] ExceptionNoteRequest request, IShipmentService shipmentService) =>
{
    var success = await shipmentService.SaveExceptionNoteAsync(id, request.Reason, request.Field ?? "gross_weight");
    return Results.Ok(new { Success = success, ShipmentId = id, SavedAt = DateTime.Now });
})
.WithName("SaveExceptionNote")
.WithTags("Shipments");

app.MapGet("/api/shipments/{id}/audit", async (string id, IShipmentService shipmentService) =>
{
    var audit = await shipmentService.GetAuditRecordsAsync(id);
    return Results.Ok(audit);
})
.WithName("GetAuditTrail")
.WithTags("Shipments");

app.MapPost("/api/shipments/{id}/submit", async (string id, HttpContext context, IShipmentService shipmentService) =>
{
    SubmitClearanceRequest? req = null;
    try
    {
        using var reader = new StreamReader(context.Request.Body);
        var body = await reader.ReadToEndAsync();
        if (!string.IsNullOrWhiteSpace(body))
        {
            req = System.Text.Json.JsonSerializer.Deserialize<SubmitClearanceRequest>(
                body,
                new System.Text.Json.JsonSerializerOptions { PropertyNameCaseInsensitive = true });
        }
    }
    catch { }

    var hdrUserId = context.Request.Headers["X-User-Id"].FirstOrDefault();
    var hdrUserName = context.Request.Headers["X-User-Name"].FirstOrDefault();
    var hdrUserRole = context.Request.Headers["X-User-Role"].FirstOrDefault();

    if (req == null)
    {
        req = new SubmitClearanceRequest(
            CreatedByUserId: hdrUserId,
            CreatedByUserName: hdrUserName,
            CreatedByRole: hdrUserRole
        );
    }
    else
    {
        req = req with
        {
            CreatedByUserId = !string.IsNullOrWhiteSpace(req.CreatedByUserId) ? req.CreatedByUserId : hdrUserId,
            CreatedByUserName = !string.IsNullOrWhiteSpace(req.CreatedByUserName) ? req.CreatedByUserName : hdrUserName,
            CreatedByRole = !string.IsNullOrWhiteSpace(req.CreatedByRole) ? req.CreatedByRole : hdrUserRole
        };
    }

    var response = await shipmentService.SubmitForClearanceAsync(id, req);
    return Results.Ok(response);
})
.WithName("SubmitForCustomsClearance")
.WithTags("Shipments");

app.MapGet("/api/shipments/{id}/documents", async (string id, IShipmentService shipmentService) =>
{
    var docs = await shipmentService.GetUploadedDocumentsAsync(id);
    return Results.Ok(docs);
})
.WithName("GetUploadedDocuments")
.WithTags("Shipments");

// --- Group: Generated Reports Section ---
app.MapGet("/api/reports", async (
    HttpContext context,
    [FromQuery] string? search,
    [FromQuery] string? dateRange,
    [FromQuery] string? status,
    [FromQuery] string? destination,
    [FromQuery] string? sortBy,
    [FromQuery] string? userId,
    [FromQuery] string? userRole,
    IReportService reportService) =>
{
    var resolvedUserId = !string.IsNullOrWhiteSpace(userId) ? userId : context.Request.Headers["X-User-Id"].FirstOrDefault();
    var resolvedUserRole = !string.IsNullOrWhiteSpace(userRole) ? userRole : context.Request.Headers["X-User-Role"].FirstOrDefault();
    var filter = new ReportQueryFilter(search, dateRange, status, destination, sortBy, resolvedUserId, resolvedUserRole);
    var reports = await reportService.GetReportsAsync(filter);
    return Results.Ok(reports);
})
.WithName("GetReports")
.WithTags("Reports");

app.MapGet("/api/reports/export/csv", async (
    HttpContext context,
    [FromQuery] string? search,
    IReportService reportService) =>
{
    var resolvedUserId = context.Request.Headers["X-User-Id"].FirstOrDefault();
    var resolvedUserRole = context.Request.Headers["X-User-Role"].FirstOrDefault();
    var filter = new ReportQueryFilter(SearchQuery: search, UserId: resolvedUserId, UserRole: resolvedUserRole);
    var csv = await reportService.ExportReportsCsvAsync(filter);
    return Results.File(System.Text.Encoding.UTF8.GetBytes(csv), "text/csv", "CrossBorder_Customs_Reports.csv");
})
.WithName("ExportReportsCsv")
.WithTags("Reports");

app.MapGet("/api/reports/export.csv", async (
    HttpContext context,
    [FromQuery] string? search,
    IReportService reportService) =>
{
    var resolvedUserId = context.Request.Headers["X-User-Id"].FirstOrDefault();
    var resolvedUserRole = context.Request.Headers["X-User-Role"].FirstOrDefault();
    var filter = new ReportQueryFilter(SearchQuery: search, UserId: resolvedUserId, UserRole: resolvedUserRole);
    var csv = await reportService.ExportReportsCsvAsync(filter);
    return Results.File(System.Text.Encoding.UTF8.GetBytes(csv), "text/csv", "CrossBorder_Customs_Reports.csv");
})
.WithName("ExportReportsCsvFile")
.WithTags("Reports");

app.MapGet("/api/reports/{id}", async (string id, HttpContext context, IReportService reportService) =>
{
    var resolvedUserId = context.Request.Headers["X-User-Id"].FirstOrDefault();
    var resolvedUserRole = context.Request.Headers["X-User-Role"].FirstOrDefault();
    var report = await reportService.GetReportByIdAsync(id, resolvedUserId, resolvedUserRole);
    return report != null ? Results.Ok(report) : Results.NotFound(new { Message = $"Report {id} not found." });
})
.WithName("GetReportDetails")
.WithTags("Reports");

app.MapDelete("/api/reports/{id}", async (string id, HttpContext context, IReportService reportService) =>
{
    var resolvedUserId = context.Request.Headers["X-User-Id"].FirstOrDefault();
    var resolvedUserRole = context.Request.Headers["X-User-Role"].FirstOrDefault();
    var deleted = await reportService.DeleteReportAsync(id, resolvedUserId, resolvedUserRole);
    return deleted ? Results.Ok(new { Success = true, DeletedId = id }) : Results.NotFound(new { Message = $"Report {id} not found." });
})
.WithName("DeleteReport")
.WithTags("Reports");

app.MapPost("/api/reports/bulk-delete", async ([FromBody] BulkDeleteReportsRequest request, HttpContext context, IReportService reportService) =>
{
    var resolvedUserId = context.Request.Headers["X-User-Id"].FirstOrDefault();
    var resolvedUserRole = context.Request.Headers["X-User-Role"].FirstOrDefault();
    var deletedCount = await reportService.DeleteReportsBulkAsync(request.ReportIds ?? new List<string>(), resolvedUserId, resolvedUserRole);
    return Results.Ok(new { Success = true, DeletedCount = deletedCount });
})
.WithName("BulkDeleteReports")
.WithTags("Reports");

// --- Group: Account Profile & Preferences ---
app.MapGet("/api/account/profile", async (HttpContext context, [FromQuery] string? userId, [FromQuery] string? userRole, IAccountService accountService) =>
{
    var resolvedUserId = !string.IsNullOrWhiteSpace(userId) ? userId : context.Request.Headers["X-User-Id"].FirstOrDefault();
    var resolvedUserRole = !string.IsNullOrWhiteSpace(userRole) ? userRole : context.Request.Headers["X-User-Role"].FirstOrDefault();
    var profile = await accountService.GetProfileAsync(resolvedUserId, resolvedUserRole);
    return Results.Ok(profile);
})
.WithName("GetAccountProfile")
.WithTags("Account");

app.MapPut("/api/account/profile", async (HttpContext context, IAccountService accountService) =>
{
    try
    {
        using var reader = new StreamReader(context.Request.Body);
        var body = await reader.ReadToEndAsync();
        var options = new System.Text.Json.JsonSerializerOptions { PropertyNameCaseInsensitive = true };
        var updated = string.IsNullOrWhiteSpace(body)
            ? new AccountProfileDto()
            : System.Text.Json.JsonSerializer.Deserialize<AccountProfileDto>(body, options) ?? new AccountProfileDto();
        var resolvedUserId = context.Request.Headers["X-User-Id"].FirstOrDefault();
        var resolvedUserRole = context.Request.Headers["X-User-Role"].FirstOrDefault();
        var profile = await accountService.UpdateProfileAsync(updated, resolvedUserId, resolvedUserRole);
        return Results.Ok(profile);
    }
    catch (Exception ex)
    {
        return Results.BadRequest(new { error = ex.Message });
    }
})
.WithName("UpdateAccountProfile")
.WithTags("Account");

// --- Group: AI Customs Chatbot ---
app.MapPost("/api/chat/ask", async (HttpContext context, [FromBody] AiChatRequest request, IAiChatService chatService, CancellationToken ct) =>
{
    var resolvedUserId = !string.IsNullOrWhiteSpace(request.UserId) ? request.UserId : context.Request.Headers["X-User-Id"].FirstOrDefault();
    var resolvedUserRole = !string.IsNullOrWhiteSpace(request.UserRole) ? request.UserRole : context.Request.Headers["X-User-Role"].FirstOrDefault();
    var enrichedReq = request with { UserId = resolvedUserId, UserRole = resolvedUserRole };
    var reply = await chatService.AskAssistantAsync(enrichedReq, ct);
    return Results.Ok(reply);
})
.WithName("AskAiCustomsAssistant")
.WithTags("AI Assistant");

app.Run();
