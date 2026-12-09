# Comprehensive Guide to .NET Architecture, C# Concepts & Code Walkthrough

> **Project:** CrossBorder Ready — AI-Powered Customs Documentation Analyzer & Generator  
> **Backend Project:** `Backend/CrossBorderReady.Api/CrossBorderReady.Api.csproj`  
> **Target Framework:** `.NET 10.0` (`net10.0`, compiled assembly `CrossBorderEngine`)  
> **Language:** Modern C# (Records, Pattern Matching, Tuples, Nullable Reference Types, Async/Await)  
> **Architecture:** ASP.NET Core Minimal APIs, Dependency Injection (IoC), Dual-SQLite Persistence (`Microsoft.Data.Sqlite`), Role-Based Data Isolation, and Resilient AI Microservice Orchestration  

---

## Table of Contents
1. [Executive Summary & Why .NET 10 Was Chosen](#1-executive-summary--why-net-10-was-chosen)
2. [System & Dual-Database Architecture](#2-system--dual-database-architecture)
3. [Quantitative Overview of the .NET Backend](#3-quantitative-overview-of-the-net-backend)
4. [Complete Inventory of .NET & C# Concepts Used](#4-complete-inventory-of-net--c-concepts-used)
   - [4.1 Project SDK & Compiler Configuration (`.csproj`)](#41-project-sdk--compiler-configuration-csproj)
   - [4.2 ASP.NET Core Minimal APIs, Routing & Middleware](#42-aspnet-core-minimal-apis-routing--middleware)
   - [4.3 Dependency Injection (IoC) & Service Lifetimes](#43-dependency-injection-ioc--service-lifetimes)
   - [4.4 Modern C# Language Features](#44-modern-c-language-features)
   - [4.5 Asynchronous Programming, Tasks & Concurrency](#45-asynchronous-programming-tasks--concurrency)
   - [4.6 ADO.NET (`Microsoft.Data.Sqlite`) & Dual-Database Design](#46-adonet-microsoftdatasqlite--dual-database-design)
   - [4.7 Cryptography, Authentication & Role-Based Access Control](#47-cryptography-authentication--role-based-access-control)
   - [4.8 File I/O, Streaming, Compression & XML Parsing](#48-file-io-streaming-compression--xml-parsing)
   - [4.9 JSON Serialization (`System.Text.Json`) & Hybrid Storage](#49-json-serialization-systemtextjson--hybrid-storage)
   - [4.10 Resilient HTTP Proxying & Multi-Tier AI Fallback](#410-resilient-http-proxying--multi-tier-ai-fallback)
   - [4.11 Compliance Rule Engine & Readiness Scoring](#411-compliance-rule-engine--readiness-scoring)
5. [Complete API Endpoint Catalog (25 Endpoints)](#5-complete-api-endpoint-catalog-25-endpoints)
6. [File-by-File Code Explanation](#6-file-by-file-code-explanation)
   - [`CrossBorderReady.Api.csproj`](#crossborderreadyapicsproj)
   - [`Program.cs`](#programcs)
   - [`Data/DatabaseInitializer.cs`](#datadatabaseinitializercs)
   - [`Models/ShipmentModels.cs`](#modelsshipmentmodelscs)
   - [`Models/ReportModels.cs`](#modelsreportmodelscs)
   - [`Models/AccountModels.cs`](#modelsaccountmodelscs)
   - [`Models/ChatModels.cs`](#modelschatmodelscs)
   - [`Services/AuthService.cs` & `IAuthService.cs`](#servicesauthservicecs--iauthservicecs)
   - [`Services/AccountService.cs` & `IAccountService.cs`](#servicesaccountservicecs--iaccountservicecs)
   - [`Services/ReportService.cs` & `IReportService.cs`](#servicesreportservicecs--ireportservicecs)
   - [`Services/ShipmentService.cs` & `IShipmentService.cs`](#servicesshipmentservicecs--ishipmentservicecs)
   - [`Services/PaddleOcrExtractionService.cs` & `IOcrExtractionService.cs`](#servicespaddleocrextractionservicecs--iocrextractionservicecs)
   - [`Services/QwenComplianceService.cs` & `IQwenReasoningService.cs`](#servicesqwencomplianceservicecs--iqwenreasoningservicecs)
   - [`Services/CustomsComplianceEngine.cs` & `ICustomsRuleEngine.cs`](#servicescustomscomplianceenginecs--icustomsruleenginecs)
   - [`Services/AiChatService.cs` & `IAiChatService.cs`](#servicesaichatservicecs--iaichatservicecs)
7. [Official Demo & Technical Viva Q&A](#7-official-demo--technical-viva-qa)

---

## 1. Executive Summary & Why .NET 10 Was Chosen

CrossBorder Ready processes commercial shipping invoices, runs AI/compliance checks, tracks shipment corrections, enforces user-vs-admin data isolation, and persists auditable validation reports. **.NET 10 (`net10.0`)** serves as the core backend server running on `http://localhost:5000` (`CrossBorderEngine.exe`).

Key engineering reasons for using .NET 10:

1. **Low-Latency Minimal APIs**: Routes HTTP requests directly via lambda delegates in `Program.cs` without MVC controller reflection overhead.
2. **Financial & Measurement Precision (`decimal`)**: Uses exact base-10 `decimal` types for declared invoice totals, subtotals, quantities, and cargo weights rather than binary floating-point types.
3. **Thread-Safe Session Concurrency**: Uses `ConcurrentDictionary<string, T>` in `ShipmentService` so concurrent document uploads, validations, and issue edits stay lock-free and race-free.
4. **Native Zero-Bloat Document Parsing**: Uses built-in .NET `System.IO.Compression.ZipArchive`, `System.Xml.Linq.XDocument`, and `StreamReader` to read `.docx`, `.xlsx`, `.csv`, `.tsv`, `.txt`, `.json`, and raw `.pdf` streams even when upstream Python AI services are offline.
5. **Cryptographic & SQL Security**: Implements PBKDF2-HMAC-SHA256 (`100,000` iterations) with constant-time comparison (`CryptographicOperations.FixedTimeEquals`) and strictly parameterized ADO.NET queries (`Microsoft.Data.Sqlite`).
6. **Clean Dual-Database Isolation**: Physically separates operational users (`crossborder_users.db`) from admin oversight (`crossborder_admin.db`), preserving user-deleted reports in the admin archive while allowing true permanent admin deletion across both databases.

---

## 2. System & Dual-Database Architecture

```
[ Frontend: React + TypeScript + Vite SPA ]
             │
             │ HTTP/JSON & Multipart FormData + Identity Headers
             │ (X-User-Id, X-User-Role, X-User-Name -> http://localhost:5000)
             ▼
┌────────────────────────────────────────────────────────────────────────────┐
│                   ASP.NET Core 10 Minimal API Host (Program.cs)            │
│   Swagger (/swagger) · CORS (AllowReactApp) · Custom HttpClientDefaults    │
├────────────────────────────────────────────────────────────────────────────┤
│   8 Singleton Domain Services Registered via Dependency Injection (IoC):   │
│     • IAuthService           -> AuthService                                │
│     • IAccountService        -> AccountService                             │
│     • IReportService         -> ReportService                              │
│     • IShipmentService       -> ShipmentService                            │
│     • IOcrExtractionService  -> PaddleOcrExtractionService                 │
│     • IQwenReasoningService  -> QwenComplianceService                      │
│     • ICustomsRuleEngine     -> CustomsComplianceEngine                    │
│     • IAiChatService         -> AiChatService                              │
├────────────────────────────────────────────────────────────────────────────┤
│   Upstream AI Services (with 30s/35s CancellationToken & C# Fallbacks):    │
│     • Python FastAPI OCR  (http://127.0.0.1:8000/ocr)                      │
│     • Python FastAPI Qwen (http://127.0.0.1:8000/qwen/analyze & /qwen/chat)│
│     • Direct Ollama GPU   (http://localhost:11434/api/chat, crossborder-qwen)
├────────────────────────────────────────────────────────────────────────────┤
│                     Dual SQLite Persistence Layer                          │
│                                                                            │
│   ┌─────────────────────────────────┐  ┌─────────────────────────────────┐ │
│   │      crossborder_users.db       │  │      crossborder_admin.db       │ │
│   ├─────────────────────────────────┤  ├─────────────────────────────────┤ │
│   │ • Users (2 creds: user-1,user-3)│  │ • AdminAccounts (1 cred: user-2)│ │
│   │ • ShipperProfiles (read-only)   │  │ • AdminReports (Master Vault)   │ │
│   │ • ValidationReports (active)    │  │   - Active & "Deleted by User"  │ │
│   │ • FaqItems (Help FAQs)          │  │   - Permanent Admin Delete sync │ │
│   └─────────────────────────────────┘  └─────────────────────────────────┘ │
└────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Quantitative Overview of the .NET Backend

| Metric | Verified Value | Details |
| :--- | :--- | :--- |
| **Target Framework** | `.NET 10.0` (`net10.0`) | Built with `Microsoft.NET.Sdk.Web` as `CrossBorderEngine` |
| **C# Source Files** | **22 `.cs` files** | `Program.cs`, `DatabaseInitializer.cs`, 4 model files, 8 interfaces, 8 services |
| **Total C# Code Size** | **4,226 lines** | Hand-written backend, rules, parsers, dual-DB logic, and AI orchestration |
| **Minimal API Endpoints** | **25 HTTP endpoints** | Health, FAQs, Auth, OCR, Qwen, Shipments, Reports (+ Bulk Delete), Account, Chat |
| **Service Interfaces** | **8 interfaces** | All registered as Singletons in `Program.cs` |
| **DTO Types** | **27 `record`s + 4 `class`es** (`Models/*.cs`) | Immutable `record`s for API/domain state + mutable DTO classes for `AccountProfile` binding (plus `DbStatusResult` in `Data/`) |
| **SQLite Databases** | **2 separate `.db` files** | `crossborder_users.db` (4 tables) and `crossborder_admin.db` (2 tables) |
| **NuGet Dependencies** | **2 packages** | `Microsoft.Data.Sqlite` (`11.0.0`), `Swashbuckle.AspNetCore` (`10.3.1`) |

---

## 4. Complete Inventory of .NET & C# Concepts Used

### 4.1 Project SDK & Compiler Configuration (`.csproj`)
Configured in `Backend/CrossBorderReady.Api/CrossBorderReady.Api.csproj`:
- **`<Project Sdk="Microsoft.NET.Sdk.Web">`**: Pulls in the ASP.NET Core shared framework (Kestrel web server, routing, DI, logging, configuration, JSON, HTTP client factory).
- **`<TargetFramework>net10.0</TargetFramework>`**: Compiles against .NET 10.
- **`<Nullable>enable</Nullable>`**: Enables compiler static null-flow analysis across all C# files, distinguishing `string` (non-null) from `string?` (nullable).
- **`<ImplicitUsings>enable</ImplicitUsings>`**: Automatically imports standard namespaces (`System`, `System.Collections.Generic`, `System.IO`, `System.Linq`, `System.Net.Http`, `System.Threading`, `Microsoft.AspNetCore.Builder`, etc.).
- **`<AssemblyName>CrossBorderEngine</AssemblyName>`**: Names the compiled executable/DLL `CrossBorderEngine.exe` / `CrossBorderEngine.dll`.

### 4.2 ASP.NET Core Minimal APIs, Routing & Middleware
Implemented in `Program.cs`:
- **Top-Level Statements & Builder Pattern**: `WebApplication.CreateBuilder(args)` and `var app = builder.Build();` replace legacy `Startup.cs`.
- **Configuration Layering**: Calls `builder.Configuration.AddJsonFile(Path.Combine(AppContext.BaseDirectory, "appsettings.json"), optional: true, reloadOnChange: true)` so AI endpoints load reliably whether launched via `dotnet run` or `dotnet CrossBorderEngine.dll`.
- **Explicit Host Binding**: `builder.WebHost.UseUrls("http://localhost:5000")`.
- **Middleware Pipeline**:
  - `app.UseSwagger()` & `app.UseSwaggerUI(...)` exposing interactive OpenAPI documentation at `/swagger`.
  - `app.UseCors("AllowReactApp")` configured with `policy.SetIsOriginAllowed(_ => true).AllowAnyHeader().AllowAnyMethod()` so React clients on any local Vite/React port can call endpoints with custom `X-User-*` headers and `DELETE`/`PUT` verbs.
- **Parameter & Header Binding**:
  - Route parameters: `app.MapGet("/api/shipments/{id}", ...)`
  - Query parameters: `[FromQuery] string? search`, `[FromQuery] string? userId`
  - JSON body binding: `[FromBody] LoginRequest request`
  - Multipart file binding: `IFormFile document` (with `.DisableAntiforgery()` on `/api/ocr/extract` for SPA multipart uploads)
  - Raw `HttpContext` inspection: Reading `context.Request.Headers["X-User-Id"]`, `"X-User-Role"`, `"X-User-Name"`, and fallback manual `StreamReader` JSON deserialization inside `/api/shipments/{id}/submit` and `/api/account/profile`.
- **Typed `IResult` Responses (`Results.*`)**:
  - `Results.Ok(...)` (200), `Results.BadRequest(...)` (400), `Results.Json(..., statusCode: 401)` (401), `Results.NotFound(...)` (404), `Results.File(bytes, "text/csv", filename)` (binary/CSV download).
- **Endpoint Metadata**: Fluent `.WithName(...)` and `.WithTags(...)` for Swagger grouping.

### 4.3 Dependency Injection (IoC) & Service Lifetimes
- **Constructor Injection**: Every service declares interface dependencies in its constructor (`ShipmentService` receives `IQwenReasoningService`, `IReportService`, `ILogger<ShipmentService>`; `AccountService` receives `ILogger<AccountService>`, `IShipmentService`; `QwenComplianceService` receives `HttpClient`, `ICustomsRuleEngine`, `ILogger<QwenComplianceService>`, `IConfiguration`).
- **Singleton Lifetime (`AddSingleton<TInterface, TImpl>`)**: All 8 domain services are registered as singletons in `Program.cs` so in-memory caches (`_userReports`, `_adminReports`, `_shipments`, `_issues`) persist cleanly across requests while persisting authoritative records to SQLite.
- **`IHttpClientFactory` & Proxy Bypass**: `builder.Services.AddHttpClient()` paired with `HttpClient.DefaultProxy = new WebProxy()` and `ConfigureHttpClientDefaults(http => http.ConfigurePrimaryHttpMessageHandler(() => new HttpClientHandler { UseProxy = false }))` prevents system/corporate HTTP proxies from intercepting local `127.0.0.1:8000` (FastAPI) or `localhost:11434` (Ollama) traffic.

### 4.4 Modern C# Language Features
1. **Positional `record` Types (27 across `Models/*.cs`, plus `DbStatusResult` in `Data/`)**:
   - Compiler-synthesized immutable properties, constructors, value-based `Equals`/`GetHashCode`, `ToString()`, and deconstruction (e.g., `ShipmentDetailsDto`, `ValidationIssueDto`, `ReportItemDto`, `SubmitClearanceRequest`, `AuthResponse`, `AiChatRequest`).
2. **Mutable Reference `class` DTOs with Property Initializers**:
   - `PersonalInfoDto`, `CompanyShipperDetailsDto`, `ValidationPreferencesDto`, `AccountProfileDto` in `AccountModels.cs` use `class` with default values and a parameterless constructor so `System.Text.Json` deserializes partial account updates safely without missing required positional parameters.
3. **Non-Destructive Mutation (`with` expressions)**:
   - Used extensively when updating immutable `record`s without mutating existing references:
     - `issueList[issueIndex] = current with { Status = "corrected", EnteredValue = resolvedValue, IsBlocking = false };` (`ShipmentService.cs`)
     - `_adminReports[adminIdx] = _adminReports[adminIdx] with { IsDeletedByUser = true, UserLifecycleStatus = lifecycleLabel, DeletedByUserAt = deletedAt };` (`ReportService.cs`)
     - `var enrichedReq = request with { UserId = resolvedUserId, UserRole = resolvedUserRole };` (`Program.cs`)
4. **Value Tuples & Deconstruction**:
   - Multiple return values without wrapper classes:
     - `EvaluateCompliance(...)` returns `(int ReadinessScore, int CriticalCount, int WarningsCount, int PassedCount, List<ValidationIssueDto> Issues)`
     - `HashPassword(...)` returns `(string Hash, string Salt)`
     - `GetActivityStatsAsync(...)` returns `(int InvoicesChecked, int ErrorsFixed, int ReportsSubmitted)`
5. **Switch Expressions & Pattern Matching**:
   - Currency symbol resolution in `CustomsComplianceEngine.FormatMoney`:
     ```csharp
     string sym = c switch
     {
         "INR" => "₹",
         "GBP" => "£",
         "EUR" => "€",
         "JPY" or "CNY" => "¥",
         "USD" or "CAD" or "AUD" or "SGD" => "$",
         _ => ""
     };
     ```
   - `is` patterns (`else if (id is "faq-3" or "faq-4")`, `if (st is "corrected" or "updated" or "added")`).
6. **Index & Range Operators (`^`, `..`)**:
   - `w[1..]` in `PaddleOcrExtractionService.NormalizeLabel` to capitalize words cleanly.
7. **Null Safety & Coalescing (`?`, `??`, `??=`)**:
   - `issueList ??= new List<ValidationIssueDto>();`, `reader.IsDBNull(i) ? "" : reader.GetString(i)`.
8. **Verbatim Multi-line Strings (`@"..."`) & String Interpolation (`$"..."`)**:
   - Clean parameterized SQL statements across `DatabaseInitializer`, `ReportService`, `AuthService`, and `AccountService`.

### 4.5 Asynchronous Programming, Tasks & Concurrency
- **Task-Based Asynchronous Pattern (`async`/`await`)**: Database I/O (`OpenAsync`, `ExecuteReaderAsync`, `ReadAsync`, `ExecuteNonQueryAsync`), HTTP calls (`PostAsJsonAsync`, `ReadFromJsonAsync`), and stream reading (`ReadLineAsync`) release worker threads while awaiting I/O.
- **`Task.FromResult<T>(...)`**: Used on synchronous in-memory methods (`GetShipmentAsync`, `RunAiValidationAsync` helpers, `GetReportsAsync`) to satisfy async interface contracts without state-machine allocation overhead.
- **Linked `CancellationTokenSource` Timeouts**:
  - `using var cts = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken); cts.CancelAfter(TimeSpan.FromSeconds(30));` (or `35` seconds in `AiChatService`) ensures HTTP requests abort cleanly if either the caller disconnects or an AI microservice hangs.
- **Lock-Free Thread-Safe Collections (`ConcurrentDictionary<string, T>`)**:
  - `ShipmentService` stores `_shipments`, `_documents`, `_issues`, `_auditTrails`, `_exceptionNotes`, and `_submittedStatus` in `ConcurrentDictionary` instances using atomic `TryGetValue` and `GetOrAdd`.
- **`Random.Shared`**: Thread-safe built-in PRNG used in `ShipmentService.SubmitForClearanceAsync` (`Random.Shared.Next(10, 99)`).

### 4.6 ADO.NET (`Microsoft.Data.Sqlite`) & Dual-Database Design
Instead of a heavy ORM, the backend uses direct **`Microsoft.Data.Sqlite`** ADO.NET (`SqliteConnection`, `SqliteCommand`, `SqliteDataReader`, `SqliteParameter`):

- **Deterministic Cleanup (`using var`)**: Every connection, command, and data reader implements `IDisposable` and is scoped with `using var` declarations.
- **SQL Injection Prevention**: Zero string concatenation of user input into SQL. Every query binds values strictly with `cmd.Parameters.AddWithValue("@Param", value)`.
- **Physical Dual-Database Segregation (`DatabaseInitializer.cs`)**:
  1. **`crossborder_users.db`** (`UsersConnectionString`):
     - `Users`: stores ONLY the **2 operational user accounts** (`user-1` Customs Shipper Lead, `user-3` Licensed Customs Broker), including `PhoneNumber`, `PreferredLanguage`, `TimeZone`.
     - `ShipperProfiles`: stores admin-verified, read-only company/shipper tax & registration records (`BrokerAccountNumber`, `EoriNumber`, `Ein`, `IecGstNumber`, `DefaultCurrency`, `DefaultIncoterms`, `DefaultCountryOfOrigin`) linked via `UserId`.
     - `ValidationReports`: stores ONLY active reports visible to users (`CreatedByUserId`, `CreatedByUserName`, `CreatedByRole`).
     - `FaqItems`: stores Help & Support FAQs.
  2. **`crossborder_admin.db`** (`AdminConnectionString`):
     - `AdminAccounts`: stores ONLY the **1 Admin Officer account** (`user-2` / `admin@crossborder.io`).
     - `AdminReports`: master oversight archive storing every report ever submitted, plus lifecycle tracking columns (`IsDeletedByUser`, `UserLifecycleStatus`, `DeletedByUserAt`).
- **Report Lifecycle Rules (`ReportService.cs`)**:
  - **Submit**: Persists to both `ValidationReports` (`crossborder_users.db`) and `AdminReports` (`crossborder_admin.db`, `IsDeletedByUser = 0`, `UserLifecycleStatus = 'Active'`).
  - **User Delete (Single or Bulk)**: Hard-deletes from `ValidationReports` (`crossborder_users.db`) so it vanishes from the user's dashboard, while updating `AdminReports` (`crossborder_admin.db`) to `IsDeletedByUser = 1`, `UserLifecycleStatus = 'Deleted by <UserName>'`, `DeletedByUserAt = '<timestamp>'`.
  - **Admin Delete (Single or Bulk)**: Hard-deletes from BOTH `AdminReports` (`crossborder_admin.db`) and `ValidationReports` (`crossborder_users.db`), permanently removing it from both Admin and User dashboards.
- **Dynamic Schema Auto-Migration & Legacy Upgrade**:
  - Inspects `PRAGMA table_info(...)` on startup and issues idempotent `ALTER TABLE ... ADD COLUMN ...` statements.
  - `MigrateFromLegacySingleDbIfNeeded()` automatically migrates prior data from `crossborder.db` if the separated databases are newly initialized.
  - Configures `PRAGMA journal_mode = WAL;` and `PRAGMA foreign_keys = ON;`.

### 4.7 Cryptography, Authentication & Role-Based Access Control
Implemented across `DatabaseInitializer.cs`, `AuthService.cs`, `AccountService.cs`, `ReportService.cs`, and `AiChatService.cs`:
- **Password Hashing**: `HashPassword(string password)` generates a 16-byte (`128-bit`) salt via `RandomNumberGenerator.GetBytes(16)` and derives a 32-byte (`256-bit`) key via `Rfc2898DeriveBytes.Pbkdf2(Encoding.UTF8.GetBytes(password), saltBytes, 100_000, HashAlgorithmName.SHA256, 32)`.
- **Constant-Time Verification**: `VerifyPassword` uses `CryptographicOperations.FixedTimeEquals(hashBytes, Convert.FromBase64String(storedHash))` to neutralize timing side-channel attacks.
- **Dual-Database Auth Routing (`AuthService.cs`)**: `LoginAsync` checks `AdminAccounts` in `crossborder_admin.db` first, then `Users` in `crossborder_users.db`.
- **Header-Based Identity & Ownership Scoping**:
  - Requests carry `X-User-Id`, `X-User-Role`, and `X-User-Name` (with query/body fallbacks).
  - `IsAdminUser(userId, userRole)` identifies `user-2` or `"Admin"` roles.
  - Non-admin users can only list, view, delete, or query (via AI chat) reports matching `CreatedByUserId == userId`.
  - **Admin-Verified Lock**: `AccountService.UpdateProfileAsync` updates only editable personal info (`FullName`, `JobTitle`, `PhoneNumber`, `PreferredLanguage`, `TimeZone`) for the authenticated `@UserId`; `Email` and `ShipperProfiles` cannot be modified by users, and Admin Officer (`user-2`) has no `ShipperProfiles` record.

### 4.8 File I/O, Streaming, Compression & XML Parsing
Implemented in `PaddleOcrExtractionService.cs` (no external Office/PDF NuGet dependencies):
- **`IFormFile.OpenReadStream()`**: Streams uploaded files directly without saving raw uploads to disk.
- **`StreamReader.ReadLineAsync(ct)`**: Line-by-line async ingestion for `.csv`, `.tsv`, `.txt`, and `.json`.
- **Native OpenXML Parsing (`ZipArchive` + `XDocument`)**:
  - `.docx`: Opens `word/document.xml` from `ZipArchive` and reads `w:p` / `w:t` XML elements via LINQ to XML (`XNamespace`).
  - `.xlsx`: Reads `xl/sharedStrings.xml` and `xl/worksheets/sheet1.xml` to reconstruct CSV-style rows natively.
- **PDF Token Extraction**: Reads PDF streams with `Encoding.Latin1` and extracts parenthesized literal text tokens via regex.
- **CSV Quote-Aware State Machine**: `ParseCsvLine` handles quoted fields containing embedded commas without splitting incorrectly.

### 4.9 JSON Serialization (`System.Text.Json`) & Hybrid Storage
- **HTTP JSON Helpers**: `PostAsJsonAsync` and `ReadFromJsonAsync<T>` with `PropertyNameCaseInsensitive = true`.
- **DOM Inspection (`JsonDocument`)**: `AiChatService` parses raw Ollama `/api/chat` JSON dynamically (`doc.RootElement.TryGetProperty("message", ...)`).
- **Hybrid Relational + JSON Columns**: `ReportService` serializes/deserializes `List<string>` (`DetectedIssuesJson`, `SuggestedCorrectionsJson`) and `List<AuditRecordDto>` (`AuditRecordsJson`) in SQLite, and `AiChatService` builds `[REPORTS_JSON]` using `JavaScriptEncoder.UnsafeRelaxedJsonEscaping`.

### 4.10 Resilient HTTP Proxying & Multi-Tier AI Fallback
- **2-Tier Extraction (`PaddleOcrExtractionService`)**: Calls FastAPI `/ocr` (`MultipartFormDataContent` + `StreamContent`) with 30s timeout -> falls back to native C# stream/OpenXML/PDF extraction.
- **2-Tier Compliance Analysis (`QwenComplianceService`)**: Calls FastAPI `/qwen/analyze` with 30s timeout -> falls back to C# `ICustomsRuleEngine`.
- **3-Tier AI Chatbot (`AiChatService`)**:
  1. Python FastAPI AI RAG engine (`http://127.0.0.1:8000/qwen/chat`) with enriched SQLite context.
  2. Direct Ollama GPU inference (`http://localhost:11434/api/chat`, model `crossborder-qwen`).
  3. Built-in C# regex/context emergency fallback (`BuildEmergencyFallback`) so the UI never breaks if both Python and Ollama are stopped.

### 4.11 Compliance Rule Engine & Readiness Scoring
Implemented in `CustomsComplianceEngine.cs`, `ShipmentService.cs`, and `QwenComplianceService.cs`:
- Evaluates **Declared Value & Native Currency**, **Gross Weight**, **Quantity**, **Exporter / Seller**, **Consignee / Buyer**, **Origin & Destination Route (Zero Default Country Assumptions)**, and **Dynamic Unstructured Attributes** (`allFields`).
- **HS Code Validation Excluded by Design**: Removed from active error/warning deductions because most real-world sample invoices/receipts omit tariff codes (`RecommendedHsCode` returns `"N/A"` / `"HS validation disabled by design"`).
- **Unified Readiness Score Formula** (aligned across `CustomsComplianceEngine`, `ShipmentService`, and React frontend):
  $$\text{ReadinessScore} = \operatorname{Clamp}\big(100 - (\text{CriticalOpen} \times 20) - (\text{WarningsOpenOrNeedsVerify} \times 6) - (\text{Ignored} \times 3),\ 10,\ 100\big)$$

---

## 5. Complete API Endpoint Catalog (25 Endpoints)

| Group | Method & Route | Purpose |
| :--- | :--- | :--- |
| **System** | `GET /api/health` | Verifies both `crossborder_users.db` and `crossborder_admin.db`, table list, user count, and report count |
| **Help** | `GET /api/help/faqs` | Returns FAQ records from `FaqItems` in `crossborder_users.db` |
| **Authentication** | `POST /api/auth/login` | PBKDF2 SHA-256 login against `AdminAccounts` (`crossborder_admin.db`) & `Users` (`crossborder_users.db`) |
| **Authentication** | `GET /api/auth/users` | Lists registered accounts across both databases |
| **OCR Pipeline** | `POST /api/ocr/extract` | Multipart `IFormFile` ingestion -> FastAPI OCR or native C# parser; records document in `ShipmentService` |
| **AI Reasoning** | `POST /api/qwen/analyze` | Saves shipment details & runs Qwen / `CustomsComplianceEngine` validation |
| **Shipments** | `GET /api/shipments/{id}` | Gets current in-memory shipment draft |
| **Shipments** | `POST /api/shipments` | Saves/updates `ShipmentDetailsDto` |
| **Shipments** | `POST /api/shipments/{id}/validate` | Re-runs validation analysis for a shipment |
| **Shipments** | `POST /api/shipments/{id}/apply-fix` | Marks an issue `"corrected"`, updates shipment totals/weights, logs audit trail, recalculates score |
| **Shipments** | `POST /api/shipments/{id}/edit-field` | Applies a manual user edit to an issue & syncs shipment/audit records |
| **Shipments** | `POST /api/shipments/{id}/ignore-issue` | Marks an issue `"ignored"` (-3 pts) with optional note |
| **Shipments** | `POST /api/shipments/{id}/exception-note` | Attaches an exception reason note to audit trail |
| **Shipments** | `GET /api/shipments/{id}/audit` | Returns audit trail records for the shipment |
| **Shipments** | `POST /api/shipments/{id}/submit` | Generates sequential `RPT-N`, binds creator `X-User-*`, persists to both Users DB & Admin DB |
| **Shipments** | `GET /api/shipments/{id}/documents` | Returns uploaded document metadata & extracted fields |
| **Reports** | `GET /api/reports` | Returns user-scoped active reports (`Users DB`) or full archive including deleted-by-user (`Admin DB`) |
| **Reports** | `GET /api/reports/export/csv` | Role-scoped CSV export stream |
| **Reports** | `GET /api/reports/export.csv` | Alias for CSV export stream |
| **Reports** | `GET /api/reports/{id}` | Role-enforced single report lookup |
| **Reports** | `DELETE /api/reports/{id}` | User: deletes from Users DB & flags `Deleted by <User>` in Admin DB. Admin: permanently deletes from both DBs |
| **Reports** | `POST /api/reports/bulk-delete` | Bulk-deletes selected `ReportIds` with identical role-specific dual-DB semantics |
| **Account** | `GET /api/account/profile` | Routes Admin (`user-2`) to `AdminAccounts` (no shipper profile); routes Users to `Users` + read-only `ShipperProfiles` |
| **Account** | `PUT /api/account/profile` | Updates editable personal fields (`FullName`, `JobTitle`, `PhoneNumber`, `PreferredLanguage`, `TimeZone`) only; `Email` & `ShipperProfiles` locked |
| **AI Assistant** | `POST /api/chat/ask` | Enriches prompt with role-scoped SQLite reports/FAQs/shipper profile & queries FastAPI -> Ollama -> C# fallback |

---

## 6. File-by-File Code Explanation

### `CrossBorderReady.Api.csproj`
- **Path:** `Backend/CrossBorderReady.Api/CrossBorderReady.Api.csproj`
- **Role:** Defines .NET 10 Web SDK settings, nullable/implicit usings, output assembly name `CrossBorderEngine`, and the two NuGet dependencies (`Microsoft.Data.Sqlite` `11.0.0`, `Swashbuckle.AspNetCore` `10.3.1`).

### `Program.cs`
- **Path:** `Backend/CrossBorderReady.Api/Program.cs`
- **What it does:**
  1. Calls `DatabaseInitializer.Initialize()` at startup before building the web host.
  2. Configures Kestrel URL (`http://localhost:5000`), `appsettings.json` loading, CORS (`AllowReactApp`), proxy-free `HttpClient`, 8 Singleton DI services, and Swagger.
  3. Maps all 25 Minimal API endpoints, extracting `X-User-Id`, `X-User-Role`, and `X-User-Name` headers (or query fallbacks) so authentication/role ownership flows cleanly into services.

### `Data/DatabaseInitializer.cs`
- **Path:** `Backend/CrossBorderReady.Api/Data/DatabaseInitializer.cs`
- **What it does:**
  - **`ResolveDataDir()`**: Resolves the `Data/` directory consistently whether run from `dotnet run`, repository root, `bin/Debug/net10.0`, or via `CROSSBORDER_DB_PATH`.
  - **`Initialize()`**: Creates & migrates `crossborder_users.db` (`Users`, `ShipperProfiles`, `ValidationReports`, `FaqItems`) and `crossborder_admin.db` (`AdminAccounts`, `AdminReports`) in WAL mode.
  - **`MigrateFromLegacySingleDbIfNeeded()`**: Automatically copies legacy `crossborder.db` rows into the split DBs if the new tables are empty.
  - **`SeedNonAdminUsers()` & `SeedAdminAccount()`**: Seeds `user-1` (`user@customs-ready.com`) and `user-3` (`broker@crossborder.io`) strictly into `crossborder_users.db`, and `user-2` (`admin@crossborder.io`) strictly into `crossborder_admin.db` using PBKDF2-SHA256 (`100,000` iterations, 16-byte random salt).
  - **`SeedShipperProfile()` & `SeedFaqs()`**: Seeds separate admin-verified read-only `ShipperProfiles` for `user-1` (`Apex Global Exports Pvt. Ltd.`) and `user-3` (`Meridian Brokerage & Customs Associates`)—explicitly omitting any company profile for Admin (`user-2`).
  - **`TestConnection()`**: Queries both SQLite databases for `/api/health`.

### `Models/ShipmentModels.cs`
- **Path:** `Backend/CrossBorderReady.Api/Models/ShipmentModels.cs`
- **Records defined:** `ShipmentDetailsDto`, `ValidationIssueDto`, `BoundingBoxDto`, `ExtractedCustomsFieldDto`, `ExtractedLineItemDto`, `ExtractedInvoiceDataDto`, `PaddleOcrExtractionResponse`, `QwenAnalysisResponse`, `RecommendedHsCodeDto`, `ApplyFixRequest`, `ManualEditRequest`, `IgnoreIssueRequest`, `ExceptionNoteRequest`, `AuditRecordDto`, `SubmitClearanceRequest` (including `CreatedByUserId`, `CreatedByUserName`, `CreatedByRole`), and `CustomsSubmissionResponse`.

### `Models/ReportModels.cs`
- **Path:** `Backend/CrossBorderReady.Api/Models/ReportModels.cs`
- **Records defined:**
  - `ReportItemDto` (includes `CreatedByUserId`, `CreatedByUserName`, `CreatedByRole`, `IsDeletedByUser`, `UserLifecycleStatus`, `DeletedByUserAt`).
  - `ReportQueryFilter` (carries `UserId` and `UserRole` for backend ownership filtering).
  - `ReportSummaryStatsDto`, `ReportsResponse`, and `BulkDeleteReportsRequest`.

### `Models/AccountModels.cs`
- **Path:** `Backend/CrossBorderReady.Api/Models/AccountModels.cs`
- **Types defined:** Mutable `class` DTOs (`PersonalInfoDto`, `CompanyShipperDetailsDto`, `ValidationPreferencesDto`, `AccountProfileDto`) and auth `record`s (`LoginRequest`, `AuthUserDto`, `AuthResponse`).

### `Models/ChatModels.cs`
- **Path:** `Backend/CrossBorderReady.Api/Models/ChatModels.cs`
- **Records defined:** `AiChatMessage`, `AiChatRequest` (includes `Source`, `UserId`, `UserRole`), and `AiChatResponse`.

### `Services/AuthService.cs` & `IAuthService.cs`
- **Path:** `Backend/CrossBorderReady.Api/Services/AuthService.cs`
- **What it does:** `LoginAsync` verifies email + PBKDF2-SHA256 password hash sequentially against `AdminAccounts` (`crossborder_admin.db`) and `Users` (`crossborder_users.db`), issuing a token (`cb_jwt_<guid>_<unixTime>`) and `AuthUserDto`. `GetRegisteredUsersAsync` aggregates accounts from both databases.

### `Services/AccountService.cs` & `IAccountService.cs`
- **Path:** `Backend/CrossBorderReady.Api/Services/AccountService.cs`
- **What it does:**
  - `GetProfileAsync(userId, userRole)`: Queries `AdminAccounts` (`crossborder_admin.db`) for Admin (`user-2`) with empty `CompanyShipperDetailsDto`, or `Users` + `ShipperProfiles` (`crossborder_users.db`) for `user-1` / `user-3`, attaching live role-scoped stats via `IShipmentService.GetActivityStatsAsync`.
  - `UpdateProfileAsync(updated, userId, userRole)`: Persists ONLY editable personal fields (`FullName`, `JobTitle`, `PhoneNumber`, `PreferredLanguage`, `TimeZone`) for the active `@UserId`; ignores `Email` and `CompanyDetails` so login emails and admin-verified company records remain tamper-proof.

### `Services/ReportService.cs` & `IReportService.cs`
- **Path:** `Backend/CrossBorderReady.Api/Services/ReportService.cs`
- **What it does:**
  - Maintains `_userReports` (`crossborder_users.db -> ValidationReports`) and `_adminReports` (`crossborder_admin.db -> AdminReports`).
  - `GetNextReportIdAsync()` scans `AdminReports` + in-memory lists so `RPT-1..N` IDs never collide even after user deletions.
  - `AddReportAsync()` writes new reports into both DBs via `BindCommonReportParams`.
  - `GetReportsAsync(filter)` & `GetReportByIdAsync(id, userId, userRole)` return all reports (active + user-deleted) for Admin, or only matching `CreatedByUserId` active reports for regular users.
  - `DeleteReportAsync()` & `DeleteReportsBulkAsync()` perform dual-DB permanent removal for Admin vs. Users-DB deletion + Admin-DB `Deleted by <UserName>` archival for regular users.

### `Services/ShipmentService.cs` & `IShipmentService.cs`
- **Path:** `Backend/CrossBorderReady.Api/Services/ShipmentService.cs`
- **What it does:** Manages thread-safe per-shipment wizard state (`ConcurrentDictionary`), invokes `IQwenReasoningService`, handles `ApplyFixAsync`, `EditManuallyAsync`, `IgnoreIssueAsync`, `SaveExceptionNoteAsync`, computes unified score breakdowns (`RecalculateAnalysisResponseAsync`), and constructs/saves sequential `ReportItemDto` records (with creator attribution) on `SubmitForClearanceAsync`.

### `Services/PaddleOcrExtractionService.cs` & `IOcrExtractionService.cs`
- **Path:** `Backend/CrossBorderReady.Api/Services/PaddleOcrExtractionService.cs`
- **What it does:** Streams multipart uploads to the Python OCR service (30s timeout) and falls back to native C# `.csv`/`.tsv`/`.txt`/`.json`/`.docx`/`.xlsx`/`.pdf` extraction, normalizing keys into `ExtractedCustomsFieldDto` categories (`Compliance`, `Financial`, `Logistics`, `Parties`, `Identification`, `Custom`) and generating visualizer `BoundingBoxDto` coordinates.

### `Services/QwenComplianceService.cs` & `IQwenReasoningService.cs`
- **Path:** `Backend/CrossBorderReady.Api/Services/QwenComplianceService.cs`
- **What it does:** Calls remote `/qwen/analyze` with 30s linked cancellation timeout; if offline, runs `ICustomsRuleEngine.EvaluateCompliance` and constructs `AiNotes` covering declared value, seller/buyer, gross weight, dynamic attribute count, and route status (with HS validation disabled).

### `Services/CustomsComplianceEngine.cs` & `ICustomsRuleEngine.cs`
- **Path:** `Backend/CrossBorderReady.Api/Services/CustomsComplianceEngine.cs`
- **What it does:** Pure C# rule engine extracting values from structured invoice fields and dynamic `AllFields`, validating Declared Value + Native Currency (`FormatMoney`), Gross Weight, Quantity, Exporter/Seller, Consignee/Buyer, Trade Corridor (`(Manual)` tracking, zero assumed country defaults), and Dynamic Schema Integrity, then scoring with `Math.Clamp(100 - (criticalCount * 20) - (warningsCount * 6) - (ignoredCount * 3), 10, 100)`.

### `Services/AiChatService.cs` & `IAiChatService.cs`
- **Path:** `Backend/CrossBorderReady.Api/Services/AiChatService.cs`
- **What it does:** Builds role-aware context (`BuildEnrichedContextAsync`) querying `AdminReports` (`crossborder_admin.db`) for Admin or user-scoped `ValidationReports` + `ShipperProfiles` + `FaqItems` (`crossborder_users.db`) for regular users, plus full platform map awareness (including HS exclusion and single/bulk PDF export). Routes queries through Python FastAPI -> direct Ollama GPU -> C# `BuildEmergencyFallback`.

---

## 7. Official Demo & Technical Viva Q&A

### Q1: How are user accounts separated from the administrator account in the database?
> **Answer:** `DatabaseInitializer.cs` creates two physically separate SQLite database files in `Data/`: `crossborder_users.db` stores only the 2 operational user credentials (`Users`), their read-only company records (`ShipperProfiles`), active user reports (`ValidationReports`), and FAQs (`FaqItems`), while `crossborder_admin.db` stores only the 1 admin credential (`AdminAccounts`) and the master compliance vault (`AdminReports`).

### Q2: What happens in the backend when a user deletes a report vs. when the Admin deletes a report?
> **Answer:** In `ReportService.DeleteReportAsync` (and `DeleteReportsBulkAsync`), when a non-admin user deletes a report, it is hard-deleted from `ValidationReports` in `crossborder_users.db` (immediately disappearing from the user's dashboard), while `AdminReports` in `crossborder_admin.db` retains the full record updated with `IsDeletedByUser = 1`, `UserLifecycleStatus = 'Deleted by <UserName>'`, and `DeletedByUserAt`. When the Admin Officer deletes a report (single or bulk), `ReportService` deletes it from **both** `crossborder_admin.db` and `crossborder_users.db`, removing it permanently from both portals.

### Q3: How does the backend ensure users cannot tamper with their email or company/shipper tax IDs?
> **Answer:** In `AccountService.UpdateProfileAsync`, the parameterized SQL `UPDATE` statement updates only `FullName`, `JobTitle`, `PhoneNumber`, `PreferredLanguage`, and `TimeZone` on the authenticated `@UserId` row—`Email` is never included in the `UPDATE`, and `ShipperProfiles` is never writable from the user profile endpoint.

### Q4: How are passwords stored and verified without exposing plaintext?
> **Answer:** Both `Users` and `AdminAccounts` store a unique 16-byte random cryptographic salt (`RandomNumberGenerator.GetBytes(16)`) alongside a 32-byte PBKDF2-HMAC-SHA256 hash (`Rfc2898DeriveBytes.Pbkdf2` with `100,000` iterations). `AuthService.LoginAsync` verifies passwords using constant-time byte comparison (`CryptographicOperations.FixedTimeEquals`).

### Q5: How does the backend prevent SQL Injection without an ORM like Entity Framework?
> **Answer:** Every database operation in `DatabaseInitializer.cs`, `AuthService.cs`, `AccountService.cs`, `ReportService.cs`, and `AiChatService.cs` uses `Microsoft.Data.Sqlite` parameterized commands (`cmd.Parameters.AddWithValue("@Param", value)`), ensuring SQLite treats user input strictly as literal values rather than executable SQL.

### Q6: How is thread safety maintained across concurrent users and requests?
> **Answer:** `ShipmentService` stores active shipment drafts, documents, validation issues, audit trails, exception notes, and submission flags in `ConcurrentDictionary<string, T>` instances, while SQLite operates in Write-Ahead Logging mode (`PRAGMA journal_mode = WAL`).

### Q7: How does the backend parse Word (`.docx`) and Excel (`.xlsx`) invoices natively in C#?
> **Answer:** `PaddleOcrExtractionService` uses .NET's built-in `System.IO.Compression.ZipArchive` and `System.Xml.Linq.XDocument` (`word/document.xml` for Word, `xl/sharedStrings.xml` and `xl/worksheets/sheet1.xml` for Excel) alongside `StreamReader.ReadLineAsync` for text/CSV/TSV and `CancellationToken`-bounded `HttpClient` calls to external AI microservices.
