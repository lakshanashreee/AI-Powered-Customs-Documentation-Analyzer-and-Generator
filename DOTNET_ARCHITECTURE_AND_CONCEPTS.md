# Comprehensive Guide to .NET Architecture, Concepts, and Implementation

> **Project:** CrossBorder Ready — AI-Powered Customs Documentation Analyzer & Generator  
> **Target Framework:** `.NET 10.0` (`net10.0`)  
> **Language Version:** C# 12 / Modern C#  
> **Architecture Pattern:** Clean Architecture, Service-Oriented Minimal APIs, Repository Pattern, Dependency Injection (IoC)  
> **Database:** SQLite (`Microsoft.Data.Sqlite`) with Parameterized SQL & PBKDF2 Cryptography  

---

## Table of Contents
1. [Executive Summary & Why .NET Was Chosen](#1-executive-summary--why-net-was-chosen)
2. [High-Level System & Project Architecture](#2-high-level-system--project-architecture)
3. [Quantitative Overview: "How Much .NET is Used?"](#3-quantitative-overview-how-much-net-is-used)
4. [Master Inventory of .NET Concepts Implemented](#4-master-inventory-of-net-concepts-implemented)
   - [4.1 ASP.NET Core Minimal APIs & Web Host](#41-aspnet-core-minimal-apis--web-host)
   - [4.2 Dependency Injection & Service Lifetimes](#42-dependency-injection--service-lifetimes)
   - [4.3 Modern C# Language Features](#43-modern-c-language-features)
   - [4.4 Asynchronous Programming & Concurrency](#44-asynchronous-programming--concurrency)
   - [4.5 ADO.NET Data Access & SQLite Persistence](#45-adonet-data-access--sqlite-persistence)
   - [4.6 Security, Cryptography & Authentication](#46-security-cryptography--authentication)
   - [4.7 File I/O, Streaming & Multipart Document Ingestion](#47-file-io-streaming--multipart-document-ingestion)
   - [4.8 JSON Serialization & Dynamic Data Models](#48-json-serialization--dynamic-data-models)
   - [4.9 Microservice Proxying & Resilient HTTP](#49-microservice-proxying--resilient-http)
   - [4.10 Domain Logic & Algorithmic Rules Engine](#410-domain-logic--algorithmic-rules-engine)
5. [Deep Dive: File-by-File Technical Breakdown](#5-deep-dive-file-by-file-technical-breakdown)
   - [`Program.cs`](#programcs)
   - [`DatabaseInitializer.cs`](#databaseinitializercs)
   - [`CustomsComplianceEngine.cs` & `ICustomsRuleEngine.cs`](#customscomplianceenginecs--icustomsruleenginecs)
   - [`PaddleOcrExtractionService.cs` & `IOcrExtractionService.cs`](#paddleocrextractionservicecs--iocrextractionservicecs)
   - [`QwenComplianceService.cs` & `IQwenReasoningService.cs`](#qwencomplianceservicecs--iqwenreasoningservicecs)
   - [`ShipmentService.cs` & `IShipmentService.cs`](#shipmentservicecs--ishipmentservicecs)
   - [`ReportService.cs` & `IReportService.cs`](#reportservicecs--ireportservicecs)
   - [`AuthService.cs` & `IAuthService.cs`](#authservicecs--iauthservicecs)
   - [`AccountService.cs` & `IAccountService.cs`](#accountservicecs--iaccountservicecs)
   - [`AiChatService.cs` & `IAiChatService.cs`](#aichatservicecs--iaichatservicecs)
   - [Model Definitions (`ShipmentModels.cs`, `AccountModels.cs`, `ReportModels.cs`, `ChatModels.cs`)](#model-definitions)
6. [Assessment & Technical Viva Interview Prep Guide](#6-assessment--technical-viva-interview-prep-guide)

---

## 1. Executive Summary & Why .NET Was Chosen

In customs brokerage and international supply chain systems (such as those handling DHL, FedEx, or international carriers, or national customs systems like US CBP ACE or UK HMRC CDS), performance, memory safety, statutory accuracy, and cryptographic compliance are non-negotiable. 

**.NET 10** was selected as the backend backbone for the following key engineering advantages:

1. **Ultra-Low Latency Minimal APIs**: Eliminates MVC reflection overhead, providing fast routing and low memory footprint for document uploads and compliance scoring.
2. **Type Safety & Statutory Precision**: Uses strict value records and decimal types (`decimal`) for commercial valuation and tariff calculations, avoiding floating-point rounding errors.
3. **Enterprise Asynchronous Pipelines**: Full asynchronous I/O (`async`/`await`, `CancellationToken`, streaming `StreamReader`) ensures that heavy document uploads do not block web server thread pools.
4. **Resilient Microservice Orchestration**: Seamlessly coordinates upstream computer vision (`PaddleOCR`) and generative reasoning (`Qwen`) models with local offline fallback engines.
5. **Zero-Overhead Thread-Safe In-Memory Caching**: Leverages `System.Collections.Concurrent` for lock-free session state across multi-step wizard screens.
6. **Embedded Relational Storage**: Direct SQLite integration via `Microsoft.Data.Sqlite` provides self-contained ACID transactions with parameterized security without requiring heavy external database services.

---

## 2. High-Level System & Project Architecture

```
[ Frontend: React 18 + Vite SPA ]
             │
             │ HTTPS / JSON & Multipart Form Data (CORS: 5173 -> 5000)
             ▼
┌────────────────────────────────────────────────────────────────────────┐
│                        ASP.NET Core Minimal APIs                       │
│                        (backend/CrossBorderReady.Api)                  │
├────────────────────────────────────────────────────────────────────────┤
│  Routing & HTTP Pipeline:                                              │
│    • /api/auth/*     • /api/ocr/*       • /api/qwen/*                  │
│    • /api/shipments/* • /api/reports/*   • /api/chat/*  • /api/account/*│
├────────────────────────────────────────────────────────────────────────┤
│  Dependency Injection Container (IoC):                                  │
│    ├── IAuthService               ──> AuthService                      │
│    ├── IOcrExtractionService      ──> PaddleOcrExtractionService       │
│    ├── ICustomsRuleEngine         ──> CustomsComplianceEngine          │
│    ├── IQwenReasoningService      ──> QwenComplianceService            │
│    ├── IShipmentService           ──> ShipmentService                  │
│    ├── IReportService             ──> ReportService                    │
│    ├── IAccountService            ──> AccountService                   │
│    └── IAiChatService             ──> AiChatService                    │
├────────────────────────────────────────────────────────────────────────┤
│  Domain & Core Business Logic:                                         │
│    • WCO 6-digit Harmonized Tariff Schedule Classification             │
│    • Pure Customs Clearance Rules Engine (Statutory Validation)        │
│    • Document Stream Parsing & Regex Field Extraction                  │
│    • Dynamic Clearance Readiness Metric Calculator (0-100)             │
│    • Audit Trail Exception Logging & Reason Tracking                   │
├────────────────────────────────────────────────────────────────────────┤
│  Data Access & Cryptography Layer:                                     │
│    • Microsoft.Data.Sqlite (crossborder.db)                            │
│    • Parameterized SQL Commands (Anti-SQLi)                            │
│    • PBKDF2 / SHA-256 Key Derivation with Secure Salt                  │
│    • ConcurrentDictionary<string, T> Lock-Free Thread-Safe Cache       │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Quantitative Overview: "How Much .NET is Used?"

| Metric | Measurement | Description |
| :--- | :--- | :--- |
| **Target Framework** | `.NET 10.0` | Latest LTS/Current high-performance runtime |
| **C# Source Files** | **17 C# Files** | Spanning Data, Models, Services, and Host |
| **Lines of C# Code** | **~2,400+ LOC** | Pure C# code written from scratch |
| **REST Endpoints Exposed** | **17 HTTP Endpoints** | Covering Ingestion, AI Reasoning, Shipments, Reports, Auth, Profile |
| **Domain Interfaces** | **8 Interfaces** | Fully abstracted for loose coupling and testability |
| **Data Transfer Objects (DTOs)** | **24 `record` types** | Immutable models with value semantics |
| **Database Tables Managed** | **3 Relational Tables** | `Users`, `ShipperProfiles`, `ValidationReports` |
| **NuGet Packages** | `Microsoft.Data.Sqlite`, `Swashbuckle.AspNetCore` | Minimal dependencies, avoiding bloat |

---

## 4. Master Inventory of .NET Concepts Implemented

### 4.1 ASP.NET Core Minimal APIs & Web Host
- **`WebApplicationBuilder` and `WebApplication`**: Replaces legacy `Startup.cs` with the top-level builder pattern.
- **Route Mapping via Extension Methods**: Uses `app.MapGet()`, `app.MapPost()`, `app.MapPut()` with lambda route handlers.
- **Parameter Binding**:
  - `[FromBody]` for incoming JSON payloads (`ShipmentDetailsDto`, `LoginRequest`).
  - `[FromQuery]` for query string filtering (`string? search`, `string? status`).
  - Route Parameters (`/api/shipments/{id}`) bound automatically as string method arguments.
  - Dependency Injection Parameter Binding (e.g. `(string id, IShipmentService service)` auto-resolves from container).
- **Typed HTTP Results (`Results.<T>`)**:
  - `Results.Ok(data)` (HTTP 200)
  - `Results.NotFound(new { Message = ... })` (HTTP 404)
  - `Results.BadRequest(new { Error = ... })` (HTTP 400)
  - `Results.Json(obj, statusCode: 401)` (HTTP 401 Unauthorized)
  - `Results.File(bytes, "text/csv", fileName)` for CSV export streaming
- **OpenAPI / Swagger Generation**: Fluent endpoint metadata using `.WithName(...)` and `.WithTags(...)`.
- **CORS Middleware**: Explicit cross-origin resource sharing policy (`AllowReactApp`) configured for Vite dev server (`http://localhost:5173`).

---

### 4.2 Dependency Injection & Service Lifetimes
- **Inversion of Control (IoC)**: Every service implements an interface, ensuring full decoupling.
- **Service Lifetimes**:
  - `builder.Services.AddSingleton<TInterface, TImplementation>()`: Used for stateful in-memory cache services (`ShipmentService`, `ReportService`) and stateless rules engines (`CustomsComplianceEngine`).
- **Constructor Injection**: All services declare their dependencies in primary or standard constructors (e.g., `ShipmentService(IQwenReasoningService, IReportService, ILogger<ShipmentService>)`).
- **`IHttpClientFactory`**: Registered via `builder.Services.AddHttpClient()` to handle socket exhaustion and DNS refresh issues when calling upstream AI endpoints.

---

### 4.3 Modern C# Language Features
- **Positional Records (`public record DtoName(...)`)**: Creates immutable classes with compiler-synthesized:
  - Value-based equality (`Equals()` and `GetHashCode()`)
  - Formatted `ToString()` representation
  - Deconstruct methods
  - Positional constructors with init-only properties
- **Non-Destructive Mutation (`with` expression)**:
  ```csharp
  issueList[issueIndex] = current with { 
      Status = "corrected", 
      EnteredValue = resolvedValue, 
      IsBlocking = false 
  };
  ```
- **Tuple Deconstruction**:
  ```csharp
  var (recCode, recDesc) = RecommendHsCode(description);
  var (score, criticalCount, warningsCount, passedCount, issues) = _ruleEngine.EvaluateCompliance(shipment, invoiceData);
  ```
- **Pattern Matching & Range Operators**:
  - Switch expressions and substring ranges: `Chapter: $"Chapter {recCode[..2]}: Statutory Tariff Schedule"`.
- **Nullable Reference Types (`#nullable enable`)**:
  - Compiler-enforced null safety with `string?` vs `string`, null-coalescing operators (`??`, `??=`), and null-conditional operators (`?.`).
- **Raw String Literals (`""" ... """` / `@""`)**:
  - Clean, unescaped multi-line SQL queries in `DatabaseInitializer` and `ReportService`.

---

### 4.4 Asynchronous Programming & Concurrency
- **Task-Based Asynchronous Pattern (TAP)**: Every I/O or database call returns `Task` or `Task<T>`.
- **`async` / `await`**: Prevents blocking of thread-pool worker threads during file reads, network calls, and database operations.
- **`Task.FromResult<T>()`**: Efficiently returns completed tasks without allocating state machine objects for synchronous in-memory paths.
- **`CancellationToken` Propagation**: Cancellation tokens are accepted across endpoints and services, supporting client disconnect cancellation and timeout management (`cts.CancelAfter(TimeSpan.FromSeconds(3))`).
- **Thread-Safe Collections (`ConcurrentDictionary<TKey, TValue>`)**:
  - Replaces traditional locking (`lock(obj)`) with lock-free, highly concurrent hash tables for shipment drafts, documents, audit logs, and exception notes.

---

### 4.5 ADO.NET Data Access & SQLite Persistence
- **Direct Low-Level Control**: Uses `Microsoft.Data.Sqlite` instead of heavy ORMs for transparent execution and minimal overhead.
- **Safe Resource Management (`IDisposable` & `using var`)**:
  - Automatic deterministic disposal of `SqliteConnection`, `SqliteCommand`, and `SqliteDataReader` using C# 8+ `using var` declarations.
- **Parameterized SQL Commands (SQL Injection Defense)**:
  - Prevents SQL injection by strictly using `@Parameters.AddWithValue(...)` for all user-supplied input.
- **Schema Auto-Migration**: `DatabaseInitializer.Initialize()` ensures database tables and indexes exist on startup.
- **Data Conversion & Handling**: Safe retrieval using `reader.GetString()`, `reader.GetInt32()`, and handling nulls with `ExecuteScalar() ?? 0`.

---

### 4.6 Security, Cryptography & Authentication
- **Cryptographic Key Derivation**:
  - Generates a 128-bit cryptographically secure random salt using `System.Security.Cryptography.RandomNumberGenerator.GetBytes(16)`.
  - Derives password hashes via **PBKDF2** (`Rfc2898DeriveBytes.Pbkdf2`) using `SHA-256` with 100,000 iterations.
- **Constant-Time Verification**: Uses `CryptographicOperations.FixedTimeEquals()` to protect against side-channel timing attacks during password checks.
- **Token-Based Session Identifiers**: Issues secure session tokens (`cb_jwt_<guid>_<timestamp>`).
- **Role-Based User Modeling**: Multi-role support (`Logistics Manager`, `Global Customs Admin`, `Licensed Customs Broker`).

---

### 4.7 File I/O, Streaming & Multipart Document Ingestion
- **`IFormFile` Ingestion**: Direct memory stream reading of uploaded documents without intermediate disk buffering.
- **Stream-Based Processing**: Reads CSV, TXT, TSV line-by-line using `StreamReader.ReadLineAsync(ct)` to support memory-efficient ingestion of large invoices.
- **Regular Expression Tokenization**: Uses compiled `Regex` patterns (`Regex.Match`, `Regex.Replace`) to locate invoice numbers (`INV-\d+`), amounts, and gross weights.

---

### 4.8 JSON Serialization & Dynamic Data Models
- **High-Performance `System.Text.Json`**: Zero-allocation JSON reader/writer.
- **Case-Insensitive Deserialization**: Configured with `PropertyNameCaseInsensitive = true` to accept JSON regardless of client naming convention.
- **Hybrid Relational-Document Storage**: Complex lists (`List<string> DetectedIssues`, `List<string> SuggestedCorrections`) are serialized to JSON strings when saved to SQLite and deserialized back into strong C# collections.

---

### 4.9 Microservice Proxying & Resilient HTTP
- **Graceful Degradation Pattern**:
  - The .NET backend attempts to reach remote microservices (PaddleOCR v4 endpoint and Qwen reasoning endpoint) with a strict 3-second timeout.
  - If the external endpoint is unreachable or times out, the backend gracefully catches the exception, logs a warning via `ILogger`, and executes local dynamic parsing/rules without failing the user's request.

---

### 4.10 Domain Logic & Algorithmic Rules Engine
- **Decoupled Customs Rules Engine**: Enforces international trade rules independent of the web/transport layer.
- **Harmonized Tariff Classification Algorithm**: Maps extracted merchandise descriptions (bearings, leather goods, cotton textiles, machine tools, integrated circuits) to statutory 6-digit WCO HS codes.
- **Readiness Scoring Formula**:
  $$\text{ReadinessScore} = \max\left(10, \min\left(100, 100 - (\text{CriticalIssues} \times 18) - (\text{Warnings} \times 6)\right)\right)$$
- **Non-Destructive Fix Application**: Applying a fix promotes an issue from `"open"` to `"corrected"`, updates the underlying shipment record, and logs an entry in the compliance audit trail.

---

## 5. Deep Dive: File-by-File Technical Breakdown

### `Program.cs`
- **Location:** `backend/CrossBorderReady.Api/Program.cs`
- **Concepts Demonstrated:**
  - `DatabaseInitializer.Initialize()` executed before host startup.
  - Service container registration via `builder.Services.AddSingleton<T>()`.
  - CORS policy registration via `builder.Services.AddCors(...)`.
  - Swagger/OpenAPI setup via `builder.Services.AddSwaggerGen()`.
  - 17 endpoint definitions using ASP.NET Core Minimal API routing.

---

### `DatabaseInitializer.cs`
- **Location:** `backend/CrossBorderReady.Api/Data/DatabaseInitializer.cs`
- **Concepts Demonstrated:**
  - `System.IO.Path` and `AppContext.BaseDirectory` for reliable cross-platform database path resolution.
  - Table creation (`CREATE TABLE IF NOT EXISTS`) for `Users`, `ShipperProfiles`, and `ValidationReports`.
  - Cryptographic password hashing using `Rfc2898DeriveBytes.Pbkdf2` with `HashAlgorithmName.SHA256`.
  - Seeding initial users and default Meridian Trade Ltd. shipper profile.

---

### `CustomsComplianceEngine.cs` & `ICustomsRuleEngine.cs`
- **Location:** `backend/CrossBorderReady.Api/Services/CustomsComplianceEngine.cs`
- **Concepts Demonstrated:**
  - Pure domain service evaluating customs compliance.
  - Enforces statutory requirements: mandatory HS tariff code, total declared value $> 0$, and cargo gross weight $> 0$.
  - Implements `(string Code, string Description) RecommendHsCode(string? productDescription)` providing AI classification guidance.
  - Returns tuple of computed metrics and strongly-typed issue records.

---

### `PaddleOcrExtractionService.cs` & `IOcrExtractionService.cs`
- **Location:** `backend/CrossBorderReady.Api/Services/PaddleOcrExtractionService.cs`
- **Concepts Demonstrated:**
  - `IFormFile` inspection, file extension normalization, and streaming.
  - Asynchronous stream parsing with `StreamReader`.
  - Dynamic deterministic hashing (`Math.Abs(file.FileName.GetHashCode())`) to ensure dynamic properties for any uploaded format (PDF, JPG, PNG, handwritten receipt, CSV, TXT).
  - Proxying to external PaddleOCR endpoints using `HttpClient` with multipart stream content.

---

### `QwenComplianceService.cs` & `IQwenReasoningService.cs`
- **Location:** `backend/CrossBorderReady.Api/Services/QwenComplianceService.cs`
- **Concepts Demonstrated:**
  - Orchestrates AI reasoning requests.
  - Connects to `ICustomsRuleEngine` to evaluate compliance.
  - Formulates contextual AI notes and recommendations based on evaluated issues.
  - Returns immutable `QwenAnalysisResponse`.

---

### `ShipmentService.cs` & `IShipmentService.cs`
- **Location:** `backend/CrossBorderReady.Api/Services/ShipmentService.cs`
- **Concepts Demonstrated:**
  - Multi-tenant thread-safe session caching using `ConcurrentDictionary<string, T>`.
  - Implements the complete wizard state machine (Upload $\rightarrow$ AI Validation $\rightarrow$ Review & Fix $\rightarrow$ Submit).
  - Non-destructive record mutation via C# `with` expressions.
  - Integration with `IReportService` to persist reports into SQLite upon submission.

---

### `ReportService.cs` & `IReportService.cs`
- **Location:** `backend/CrossBorderReady.Api/Services/ReportService.cs`
- **Concepts Demonstrated:**
  - ADO.NET query execution using `SqliteCommand` and `SqliteDataReader`.
  - LINQ filtering (`Where`, `OrderByDescending`, `Skip`, `Take`) on report datasets.
  - Dynamic KPI aggregation (calculates Total, Passed, Needs Review, Failed counts from actual database records).
  - CSV string generation and byte streaming for spreadsheet export.

---

### `AuthService.cs` & `IAuthService.cs`
- **Location:** `backend/CrossBorderReady.Api/Services/AuthService.cs`
- **Concepts Demonstrated:**
  - Asynchronous SQL execution (`OpenAsync()`, `ExecuteReaderAsync()`, `ReadAsync()`).
  - Cryptographic verification against stored salt and hash.
  - Generates session tokens and returns structured `AuthResponse`.

---

### `AccountService.cs` & `IAccountService.cs`
- **Location:** `backend/CrossBorderReady.Api/Services/AccountService.cs`
- **Concepts Demonstrated:**
  - Manages company profile, customs registration IDs (EORI, EIN, IEC/GST), and AI validation preferences.
  - Persists and reads shipper preferences from SQLite `ShipperProfiles` table.

---

### `AiChatService.cs` & `IAiChatService.cs`
- **Location:** `backend/CrossBorderReady.Api/Services/AiChatService.cs`
- **Concepts Demonstrated:**
  - Contextual domain assistant replying to questions regarding HS codes, weight discrepancies, and customs clearance procedures.
  - Rule-based keyword matching with intelligent fallback guidance.

---

### Model Definitions
- **Location:** `backend/CrossBorderReady.Api/Models/*.cs`
- **Files:** `ShipmentModels.cs`, `AccountModels.cs`, `ReportModels.cs`, `ChatModels.cs`
- **Concepts Demonstrated:**
  - C# positional `record` types.
  - Concise declarative syntax avoiding boilerplate getters, setters, and constructors.
  - Full immutability for thread-safe state sharing.

---

## 6. Assessment & Technical Viva Interview Prep Guide

This section provides sample technical questions and model answers demonstrating deep mastery of the .NET implementation.

---

### Q1: Why did you choose Minimal APIs over traditional MVC Controllers?
> **Answer:**  
> Minimal APIs in ASP.NET Core provide a streamlined approach with significantly lower memory allocations and faster startup/request routing. Traditional MVC controllers rely on reflection, action filters, model binding pipelines, and controller factories that introduce unnecessary overhead. Minimal APIs map lambdas directly to the request routing tree using Source Generators, which improves throughput—critical for high-volume customs document ingestion.

---

### Q2: How does the application prevent SQL Injection without an ORM like Entity Framework?
> **Answer:**  
> The application uses `Microsoft.Data.Sqlite` with parameterized commands. In `AuthService.cs`, `ReportService.cs`, and `DatabaseInitializer.cs`, values are never concatenated directly into SQL strings. Instead, we use `command.Parameters.AddWithValue("@ParamName", value)`. The SQLite engine treats parameter values strictly as literal values rather than executable code, eliminating SQL injection vulnerabilities.

---

### Q3: Why did you use C# `record` types instead of standard `class` for your DTOs?
> **Answer:**  
> C# `record` types are reference types that provide compiler-synthesized value-based equality semantics and immutability by default. When validating shipments and passing compliance issues across services, immutability ensures data integrity. Furthermore, records support non-destructive mutation via the `with` keyword, allowing us to update issue statuses (`current with { Status = "corrected" }`) cleanly without side effects.

---

### Q4: How is thread safety ensured when multiple users upload documents simultaneously?
> **Answer:**  
> In `ShipmentService.cs`, shared in-memory collections use `ConcurrentDictionary<TKey, TValue>`. Standard dictionaries (`Dictionary<TKey, TValue>`) throw exceptions or corrupt memory when concurrent read/write operations occur. `ConcurrentDictionary` utilizes fine-grained internal bucket locking, ensuring high read/write concurrency without blocking the entire application.

---

### Q5: How is user authentication secured in this application?
> **Answer:**  
> Passwords are never stored in plaintext. In `DatabaseInitializer.cs`, we use the cryptographically secure PBKDF2 key derivation function (`Rfc2898DeriveBytes.Pbkdf2`) with SHA-256 and 100,000 iterations. Each password receives a unique 128-bit cryptographically random salt generated via `RandomNumberGenerator.GetBytes(16)`. During login, the entered password is hashed with the stored salt and compared using constant-time comparison to prevent timing attacks.

---

### Q6: How does the .NET backend handle large file uploads without exhausting server memory?
> **Answer:**  
> Rather than buffering entire documents into byte arrays or strings in memory, the backend accepts files via `IFormFile` and accesses the underlying data using `file.OpenReadStream()`. For text-based invoices (CSV/TXT), we read line-by-line using `StreamReader.ReadLineAsync(cancellationToken)`. This streams the file chunk by chunk, keeping memory consumption low regardless of file size.

---

### Q7: What design pattern is used to handle external AI model unavailability?
> **Answer:**  
> We use the **Graceful Degradation / Fallback Pattern**. In `PaddleOcrExtractionService.cs` and `QwenComplianceService.cs`, the service attempts to call the external AI endpoints with a strict 3-second `CancellationToken`. If the remote endpoint fails or is offline, the exception is caught and logged via `ILogger`, and execution falls back seamlessly to our built-in C# stream parser and rule engine, ensuring the user experience remains uninterrupted.

---

*Document generated for CrossBorder Ready .NET Technical Assessment & Knowledge Repository.*

