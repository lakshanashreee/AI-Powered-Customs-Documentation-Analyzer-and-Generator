# CrossBorder Ready — Complete Beginner-to-Master Guide (Backend, AI & Database)

> **Who this guide is for:** Anyone who wants to understand **every technology, every file, every concept, and every data flow** in CrossBorder Ready—from complete beginner basics up to explaining the architecture confidently to officials or technical evaluators.

---

## Table of Contents
1. [The Big Picture: How the Entire Project Works](#1-the-big-picture-how-the-entire-project-works)
2. [Complete Technology Stack Inventory](#2-complete-technology-stack-inventory)
3. [Part 1: THE DATABASE (SQLite Dual-Database Architecture)](#3-part-1-the-database-sqlite-dual-database-architecture)
   - [3.1 What is SQLite and Why Did We Use Two Separate Databases?](#31-what-is-sqlite-and-why-did-we-use-two-separate-databases)
   - [3.2 Database 1: `crossborder_users.db` (Tables & Columns)](#32-database-1-crossborder_usersdb-tables--columns)
   - [3.3 Database 2: `crossborder_admin.db` (Tables & Columns)](#33-database-2-crossborder_admindb-tables--columns)
   - [3.4 Report Lifecycle: Submit vs. User Delete vs. Admin Delete](#34-report-lifecycle-submit-vs-user-delete-vs-admin-delete)
   - [3.5 Password Security (PBKDF2 SHA-256) & SQL Injection Protection](#35-password-security-pbkdf2-sha-256--sql-injection-protection)
4. [Part 2: THE BACKEND (.NET 10 & C# Explained Simply)](#4-part-2-the-backend-net-10--c-explained-simply)
   - [4.1 What Does the .NET Backend Actually Do?](#41-what-does-the-net-backend-actually-do)
   - [4.2 Core .NET & C# Concepts Used (With Simple Explanations)](#42-core-net--c-concepts-used-with-simple-explanations)
   - [4.3 Every Backend File Explained (`Backend/CrossBorderReady.Api`)](#43-every-backend-file-explained-backendcrossborderreadyapi)
   - [4.4 All 25 Backend API Endpoints](#44-all-25-backend-api-endpoints)
5. [Part 3: THE AI SYSTEM (OCR, Machine Learning, RAG & LLM)](#5-part-3-the-ai-system-ocr-machine-learning-rag--llm)
   - [5.1 How the AI Side Works Across 4 Layers](#51-how-the-ai-side-works-across-4-layers)
   - [5.2 Layer 1 — Document & OCR Extraction (`POST /ocr`)](#52-layer-1--document--ocr-extraction-post-ocr)
   - [5.3 Layer 2 — Trained Machine Learning Models (`train_models.py`)](#53-layer-2--trained-machine-learning-models-train_modelspy)
   - [5.4 Layer 3 — Validation Rules & Readiness Score (`POST /qwen/analyze`)](#54-layer-3--validation-rules--readiness-score-post-qwenanalyze)
   - [5.5 Layer 4 — Dual-Layer RAG & Custom `crossborder-qwen` Chatbot (`POST /qwen/chat`)](#55-layer-4--dual-layer-rag--custom-crossborder-qwen-chatbot-post-qwenchat)
   - [5.6 Every AI File Explained (`ai_service/`)](#56-every-ai-file-explained-ai_service)
6. [Part 4: Frontend Bridge & How All Servers Connect](#6-part-4-frontend-bridge--how-all-servers-connect)
7. [Step-by-Step End-to-End Request Journeys](#7-step-by-step-end-to-end-request-journeys)
8. [How to Run the Project & Quick Official Presentation Q&A](#8-how-to-run-the-project--quick-official-presentation-qa)

---

## 1. The Big Picture: How the Entire Project Works

Think of **CrossBorder Ready** like a secure **4-department office**:

```
┌─────────────────────────────────────────────────────────────────────────┐
│  1. FRONTEND (Reception Desk) — React + TypeScript + Vite (Port 5173)   │
│     What the user sees: Login, Upload Invoice, Review/Fix, PDF Export,  │
│     User Reports, Admin Oversight Dashboard, Account Profile, AI Chat.  │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ HTTP / JSON / Multipart File Upload
                                │ + Identity Headers (X-User-Id, X-User-Role)
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  2. BACKEND (Operations & Security Manager) — .NET 10 API (Port 5000)   │
│     • Checks login passwords (PBKDF2 SHA-256)                           │
│     • Enforces who can see/delete what (User vs. Admin isolation)       │
│     • Coordinates AI calls + provides C# fallback if AI is offline      │
│     • Reads and writes to TWO separate SQLite databases                 │
└───────────┬───────────────────────────────────────────┬─────────────────┘
            │ Reads / Writes                            │ HTTP (Port 8000)
            ▼                                           ▼
┌───────────────────────────────┐     ┌───────────────────────────────────┐
│  3. DATABASES (Filing Vaults) │     │  4. PYTHON AI ENGINE (Port 8000)  │
│                               │     │  FastAPI + RapidOCR + scikit-learn│
│  • crossborder_users.db       │     │                                   │
│    (2 Users, Shipper Profiles,│     │  Talks to:                        │
│     Active User Reports, FAQs)│     │  Ollama GPU LLM (Port 11434)      │
│  • crossborder_admin.db       │     │  Model: crossborder-qwen          │
│    (1 Admin, Master Reports   │     │  (built from qwen2.5:1.5b)        │
│     including User-Deleted)   │     └───────────────────────────────────┘
└───────────────────────────────┘
```

**Why split into these 4 parts instead of putting everything in one place?**
- **React (Frontend)** is great at fast interactive screens, tables, invoice previews, and generating PDFs in the browser (`jsPDF`).
- **.NET 10 (Backend)** is fast, strictly typed, secure, handles authentication, enforces business/role rules, and manages SQLite reliably.
- **Python (AI Service)** has the best ecosystem for computer vision (`OpenCV`, `RapidOCR`), PDF/Office parsing (`PyMuPDF`, `python-docx`, `openpyxl`), and ML (`scikit-learn`, `joblib`).
- **Ollama (`crossborder-qwen`)** runs a local AI language model privately on your machine/GPU so invoice data and questions never leak to public cloud APIs.

---

## 2. Complete Technology Stack Inventory

| Layer | Technology / Package | Version / File | Role in CrossBorder Ready |
| :--- | :--- | :--- | :--- |
| **Frontend UI** | React + TypeScript | `react` `^18.3.1`, `typescript` `^5.7.3` | Interactive SPA UI, role-based views, state management |
| **Build Tool** | Vite | `vite` `^6.1.0` | Dev server (port `5173`) and production bundler |
| **Styling & Icons** | Tailwind CSS, `lucide-react`, `clsx`, `tailwind-merge` | `tailwindcss` `^3.4.17`, `lucide-react` `^0.475.0` | Clean responsive UI and icons |
| **PDF Generation** | `jspdf` | `^2.5.2` | Exports single PDF, selected multi-report combined PDF, and Export All combined PDF |
| **Backend Runtime** | .NET 10 (`net10.0`) / ASP.NET Core | `CrossBorderReady.Api.csproj` (`CrossBorderEngine`) | Minimal API REST server on port `5000` |
| **API Docs** | `Swashbuckle.AspNetCore` | `10.3.1` | Interactive Swagger UI at `http://localhost:5000/swagger` |
| **Database Driver** | `Microsoft.Data.Sqlite` | `11.0.0` | Direct parameterized ADO.NET access to dual SQLite databases |
| **Databases** | SQLite (WAL mode) | `crossborder_users.db` & `crossborder_admin.db` | Physically separated operational user DB and admin oversight DB |
| **AI Web Framework** | FastAPI + Uvicorn | `ai_service/app.py` (port `8000`) | Async Python microservice for `/ocr`, `/qwen/analyze`, `/qwen/chat`, `/health` |
| **OCR & Vision** | `rapidocr_onnxruntime`, `opencv-python` (`cv2`), `numpy` | `ai_service/app.py` | Two-pass spatial OCR (normal + 2x CLAHE upscaled pass) for photos & handwritten receipts |
| **Doc Parsers (Python)** | `pymupdf`, `python-docx`, `openpyxl`, `csv`, `json` | `ai_service/app.py` | Extracts text/tables from PDF, Word, Excel, CSV/TSV, TXT, JSON |
| **Machine Learning** | `scikit-learn`, `joblib`, `numpy` | `ai_service/train_models.py`, `models/*.joblib` | Trained Clearance Risk Predictor (`GradientBoostingClassifier`) & HS Classifier (`LinearSVC`) |
| **RAG Retriever** | `scikit-learn` TF-IDF + Cosine Similarity | `ai_service/knowledge_base.py` | Retrieves matching platform guides & trade law docs before LLM generation |
| **Local LLM** | Ollama (`crossborder-qwen` on `qwen2.5:1.5b`) | `Modelfile.crossborder` (port `11434`) | Domain-tuned local LLM powering both Copilot & Help Chatbot |

---

## 3. Part 1: THE DATABASE (SQLite Dual-Database Architecture)

### 3.1 What is SQLite and Why Did We Use Two Separate Databases?
**Beginner explanation:** Most apps use a big separate database server like PostgreSQL or SQL Server that must be installed and managed separately. **SQLite** is a relational database stored inside a normal `.db` file on disk—yet it still supports full SQL tables, queries, ACID transactions, and concurrent reads/writes (via **WAL — Write-Ahead Logging** mode).

In CrossBorder Ready, we use **two physically separate SQLite database files** inside `Backend/CrossBorderReady.Api/Data/` (created automatically by `DatabaseInitializer.cs`):

1. **`crossborder_users.db`** — Strictly for the **2 operational user accounts** (`Customs Shipper Lead` and `Licensed Customs Broker`), their admin-verified company profiles, their active reports, and Help FAQs.
2. **`crossborder_admin.db`** — Strictly for the **1 administrator account** (`Admin Officer`) and the **master oversight report archive**.

> **Automatic Migration:** If an older `crossborder.db` file already exists from earlier runs, `MigrateFromLegacySingleDbIfNeeded()` in `DatabaseInitializer.cs` safely copies existing accounts and reports into `crossborder_users.db` and `crossborder_admin.db` on startup so nothing is lost.

---

### 3.2 Database 1: `crossborder_users.db` (Tables & Columns)

#### Table 1: `Users` (2 Non-Admin Credentials)
Stores login credentials and editable personal preferences for `user-1` (`user@customs-ready.com`) and `user-3` (`broker@crossborder.io`).

| Column | Type | Purpose |
| :--- | :--- | :--- |
| `Id` | `TEXT PRIMARY KEY` | `'user-1'` or `'user-3'` |
| `Email` | `TEXT UNIQUE NOT NULL` | Login email (locked/uneditable in UI & backend `UPDATE`) |
| `PasswordHash` | `TEXT NOT NULL` | Base64 PBKDF2-SHA256 password hash (never plaintext!) |
| `Salt` | `TEXT NOT NULL` | Unique 16-byte cryptographic random salt per user |
| `FullName` | `TEXT NOT NULL` | Display name (editable in Account Profile) |
| `Role` | `TEXT NOT NULL` | `'Logistics Manager'` or `'Brokerage Operations'` |
| `JobTitle` | `TEXT NOT NULL` | Job title (editable in Account Profile) |
| `PhoneNumber` | `TEXT NOT NULL DEFAULT ''` | Phone number (persisted in SQLite) |
| `PreferredLanguage` | `TEXT NOT NULL` | Preferred language (persisted in SQLite) |
| `TimeZone` | `TEXT NOT NULL` | Time zone (persisted in SQLite) |
| `CreatedAt` | `TEXT NOT NULL` | ISO-8601 creation timestamp |

#### Table 2: `ShipperProfiles` (Admin-Verified Read-Only Company Records)
Stores pre-verified company & customs registration details for `user-1` (`Apex Global Exports Pvt. Ltd.`) and `user-3` (`Meridian Brokerage & Customs Associates`). Admin (`user-2`) intentionally has **no** `ShipperProfiles` row, and regular users **cannot edit** these fields.

| Column | Purpose |
| :--- | :--- |
| `Id`, `UserId` | `'profile-user-1'` / `'user-1'`, `'profile-user-3'` / `'user-3'` |
| `CompanyName`, `BrokerAccountNumber`, `CompanyAddress`, `Country` | Legal business identity |
| `EoriNumber`, `Ein`, `IecGstNumber` | International tax & customs registration numbers |
| `DefaultShipperName`, `DefaultShipperContact`, `DefaultCurrency`, `DefaultIncoterms`, `DefaultCountryOfOrigin` | Verified defaults |

#### Table 3: `ValidationReports` (Active User-Visible Reports)
Stores active submitted reports (`RPT-1`, `RPT-2`, ...). Each row records ownership (`CreatedByUserId`, `CreatedByUserName`, `CreatedByRole`) so a user only sees **their own** active reports. When a user deletes a report—or Admin permanently deletes it—the row is removed from this table.

| Column | Purpose |
| :--- | :--- |
| `ReportId` | Primary key (`RPT-1`, `RPT-2`, ...) |
| `ShipmentId`, `InvoiceName`, `GeneratedDateTime`, `Route`, `Status` | Core shipment/report summary |
| `IssuesCount`, `ReadinessScore`, `CriticalIssues`, `Warnings`, `PassedChecks` | Validation score & counts |
| `Seller`, `Buyer`, `LineItems` | Extracted/corrected parties and goods |
| `DetectedIssuesJson`, `SuggestedCorrectionsJson`, `AuditRecordsJson` | JSON arrays storing every finding & audit change |
| `SubmittedAt` | Submission reference (`CB-2026-...`) |
| `CreatedByUserId`, `CreatedByUserName`, `CreatedByRole` | Submitter ownership tracking |

#### Table 4: `FaqItems`
Stores searchable Help & Support FAQs (`Id`, `Category`, `Question`, `Answer`, `SortOrder`).

---

### 3.3 Database 2: `crossborder_admin.db` (Tables & Columns)

#### Table 1: `AdminAccounts` (1 Admin Credential)
Stores ONLY `user-2` (`admin@crossborder.io`, `Global Customs Admin`) with the exact same `Id`, `Email`, `PasswordHash`, `Salt`, `FullName`, `Role`, `JobTitle`, `PhoneNumber`, `PreferredLanguage`, `TimeZone`, `CreatedAt` schema.

#### Table 2: `AdminReports` (Master Oversight Archive)
Has all columns of `ValidationReports` **plus 3 lifecycle audit columns**:

| Extra Column | Type | Purpose |
| :--- | :--- | :--- |
| `IsDeletedByUser` | `INTEGER NOT NULL DEFAULT 0` | `0` = active in user portal; `1` = deleted by user |
| `UserLifecycleStatus` | `TEXT NOT NULL DEFAULT 'Active'` | `'Active'` or `'Deleted by Customs Shipper Lead'` / `'Deleted by Licensed Customs Broker'` |
| `DeletedByUserAt` | `TEXT` | Timestamp when the user deleted the report from their dashboard |

---

### 3.4 Report Lifecycle: Submit vs. User Delete vs. Admin Delete

This is one of the most important workflows in the project:

1. **When a User (`user-1` or `user-3`) clicks Submit in Step 4:**
   - `ReportService.AddReportAsync()` writes the report into **BOTH**:
     - `crossborder_users.db` -> `ValidationReports`
     - `crossborder_admin.db` -> `AdminReports` (with `IsDeletedByUser = 0`, `UserLifecycleStatus = 'Active'`)
   - **Who sees it?** Only that submitting user sees it in their Reports tab, AND Admin Officer sees it (labeled with the submitter's name + `Active`). Another user (e.g., Broker vs. Shipper) **cannot** see it.

2. **When a User deletes a report (Single Delete OR Bulk Delete):**
   - `ReportService.DeleteReportAsync()` / `DeleteReportsBulkAsync()` runs two steps:
     - **Users DB (`crossborder_users.db`)**: `DELETE FROM ValidationReports WHERE ReportId = @Id;` -> The report is **gone from the user's dashboard**.
     - **Admin DB (`crossborder_admin.db`)**: `UPDATE AdminReports SET IsDeletedByUser = 1, UserLifecycleStatus = 'Deleted by <UserName>', DeletedByUserAt = @DeletedAt WHERE ReportId = @Id;` -> The report **stays in the Admin Oversight Dashboard**, clearly marked **`Deleted by <UserName>`**!

3. **When Admin Officer (`user-2`) deletes a report (Single Delete OR Bulk Delete):**
   - `ReportService.DeleteReportAsync()` / `DeleteReportsBulkAsync()` runs:
     - **Admin DB (`crossborder_admin.db`)**: `DELETE FROM AdminReports WHERE ReportId = @Id;`
     - **Users DB (`crossborder_users.db`)**: `DELETE FROM ValidationReports WHERE ReportId = @Id;`
   - **Result:** Permanently removed from **both** the Admin Oversight Dashboard AND that user's dashboard.

---

### 3.5 Password Security (PBKDF2 SHA-256) & SQL Injection Protection
- **No Plaintext Passwords:** When seeding users in `DatabaseInitializer.HashPassword()`:
  1. Generates a unique **16-byte random salt** (`RandomNumberGenerator.GetBytes(16)`).
  2. Runs **PBKDF2** (`Rfc2898DeriveBytes.Pbkdf2`) with **SHA-256** for **100,000 iterations** to produce a 32-byte hash.
  3. On login (`AuthService.VerifyPassword()`), compares bytes using `CryptographicOperations.FixedTimeEquals()` so attackers cannot measure timing differences to guess passwords.
- **Zero SQL Injection:** Every SQL command uses `@ParamName` parameters (`cmd.Parameters.AddWithValue(...)`) instead of string concatenation.

---

## 4. Part 2: THE BACKEND (.NET 10 & C# Explained Simply)

### 4.1 What Does the .NET Backend Actually Do?
The backend (`Backend/CrossBorderReady.Api`, compiled as `CrossBorderEngine`) is the **single gateway** on port `5000`. Even though Python runs AI models on port `8000`, the React frontend talks ONLY to `.NET` on port `5000` (which manages auth, session state, compliance rules, dual-DB persistence, and AI proxying).

### 4.2 Core .NET & C# Concepts Used (With Simple Explanations)

| Concept | Simple Beginner Explanation | Where Used in Our Project |
| :--- | :--- | :--- |
| **Minimal APIs** | Instead of heavy MVC Controller classes, you map URLs directly with `app.MapGet(...)`, `app.MapPost(...)`, `app.MapPut(...)`, `app.MapDelete(...)`. | `Program.cs` (all 25 endpoints) |
| **Dependency Injection (DI)** | You register services once (`AddSingleton<IReportService, ReportService>()`) and ASP.NET automatically injects them wherever needed—making code modular and easy to swap. | `Program.cs` & all service constructors |
| **Interfaces (`I...Service`)** | A "contract" listing *what* a service does without tying callers to *how* it does it. | `IAuthService`, `IReportService`, `IShipmentService`, `IAccountService`, `IOcrExtractionService`, `IQwenReasoningService`, `ICustomsRuleEngine`, `IAiChatService` |
| **C# `record` & `with`** | Compact, immutable data objects. Using `current with { Status = "corrected" }` creates an updated copy safely without corrupting existing data. | `ShipmentModels.cs`, `ReportModels.cs`, `ChatModels.cs`, `ShipmentService.cs`, `ReportService.cs` |
| **C# `class` DTOs** | Mutable objects with default initializers used when partial JSON updates come in. | `AccountModels.cs` (`PersonalInfoDto`, `CompanyShipperDetailsDto`, `AccountProfileDto`) |
| **`async` / `await` & `CancellationToken`** | Lets the server handle other users while waiting for database queries, file reads, or AI calls—and cleanly cancels slow AI calls after a timeout (`30s` / `35s`). | Every service & `Program.cs` |
| **`ConcurrentDictionary`** | A thread-safe dictionary so multiple users uploading/editing shipments at the same time never crash or overwrite each other's memory. | `ShipmentService.cs` (`_shipments`, `_documents`, `_issues`, `_auditTrails`) |
| **ADO.NET (`using var`)** | Direct SQL commands (`SqliteConnection`, `SqliteCommand`, `SqliteDataReader`) with `using var` so connections close automatically even if errors happen. | `DatabaseInitializer.cs`, `AuthService.cs`, `AccountService.cs`, `ReportService.cs`, `AiChatService.cs` |
| **Native OpenXML (`ZipArchive` + `XDocument`)** | Word `.docx` and Excel `.xlsx` files are actually `.zip` archives of XML files! .NET opens them directly without needing Microsoft Office installed. | `PaddleOcrExtractionService.cs` (`ExtractDocxLines`, `ExtractXlsxLines`) |
| **`IHttpClientFactory` + Proxy Bypass** | Reuses HTTP connections safely (`AddHttpClient()`) and disables system proxies (`UseProxy = false`) so local calls to `127.0.0.1:8000` and `localhost:11434` never get hijacked. | `Program.cs` |
| **CORS (`AllowReactApp`)** | Browser security rule letting our React frontend (`localhost:5173`) send JSON, files, and `X-User-*` headers to `.NET` (`localhost:5000`). | `Program.cs` |

---

### 4.3 Every Backend File Explained (`Backend/CrossBorderReady.Api`)

- **`CrossBorderReady.Api.csproj`**: Project blueprint targeting `net10.0`, enabling nullable checks (`<Nullable>enable</Nullable>`) and implicit usings, naming the output `CrossBorderEngine`, and referencing `Microsoft.Data.Sqlite` (`11.0.0`) and `Swashbuckle.AspNetCore` (`10.3.1`).
- **`appsettings.json`**: Stores the URLs for Python OCR (`127.0.0.1:8000/ocr`), Qwen Analyze (`127.0.0.1:8000/qwen/analyze`), Qwen Chat (`127.0.0.1:8000/qwen/chat`), Ollama (`127.0.0.1:11434/api/chat`), and model name `crossborder-qwen`.
- **`Program.cs`**: Boots `DatabaseInitializer.Initialize()`, configures DI/CORS/Swagger/HttpClient, and defines all 25 Minimal API endpoints.
- **`Data/DatabaseInitializer.cs`**: Resolves paths to `crossborder_users.db` and `crossborder_admin.db`, creates all tables in WAL mode, runs `ALTER TABLE` schema migrations, migrates legacy `crossborder.db` data if present, and seeds the 2 users + 1 admin + 2 read-only shipper profiles + FAQs.
- **`Models/*.cs`** (`ShipmentModels.cs`, `ReportModels.cs`, `AccountModels.cs`, `ChatModels.cs`): Define the exact request/response data shapes shared across services and JSON APIs.
- **`Services/AuthService.cs`**: Verifies login credentials against `AdminAccounts` (`crossborder_admin.db`) and `Users` (`crossborder_users.db`).
- **`Services/AccountService.cs`**: Loads & saves user-scoped Personal Info (`AdminAccounts` for Admin, `Users` for users), returns read-only `ShipperProfiles` only to non-admin users, and ignores any client attempt to alter `Email` or `ShipperProfiles`.
- **`Services/ReportService.cs`**: Manages `_userReports` (`crossborder_users.db`) and `_adminReports` (`crossborder_admin.db`), enforcing role visibility, sequential `RPT-1..N` IDs, soft-delete archival (`Deleted by <UserName>`), and Admin permanent deletion (single & bulk).
- **`Services/ShipmentService.cs`**: Holds multi-step wizard state (`Upload -> Validate -> Fix -> Submit`), handles `ApplyFix`, `EditManually`, `IgnoreIssue`, `SaveExceptionNote`, computes score formulas, and submits finalized reports to `ReportService` with creator metadata.
- **`Services/PaddleOcrExtractionService.cs`**: Sends uploaded files to Python `/ocr`, with built-in C# stream parsing fallback for CSV/TSV/TXT/JSON/DOCX/XLSX/PDF.
- **`Services/QwenComplianceService.cs`**: Sends shipment + invoice data to Python `/qwen/analyze`, falling back cleanly to `CustomsComplianceEngine`.
- **`Services/CustomsComplianceEngine.cs`**: Pure C# rules engine evaluating Declared Value + Native Currency, Weight, Quantity, Seller, Buyer, Corridor (without forcing default countries), and Dynamic Attributes—with HS code deductions removed by design.
- **`Services/AiChatService.cs`**: Enriches user/admin chat questions with live SQLite reports (strictly scoped by `UserId`/`UserRole`), FAQs, and shipper metadata, then queries Python RAG (`/qwen/chat`) -> direct Ollama GPU -> C# emergency fallback.

---

### 4.4 All 25 Backend API Endpoints

- **System & Help:** `GET /api/health`, `GET /api/help/faqs`
- **Auth:** `POST /api/auth/login`, `GET /api/auth/users`
- **AI Pipelines:** `POST /api/ocr/extract`, `POST /api/qwen/analyze`, `POST /api/chat/ask`
- **Shipments Wizard:** `GET /api/shipments/{id}`, `POST /api/shipments`, `POST /api/shipments/{id}/validate`, `POST /api/shipments/{id}/apply-fix`, `POST /api/shipments/{id}/edit-field`, `POST /api/shipments/{id}/ignore-issue`, `POST /api/shipments/{id}/exception-note`, `GET /api/shipments/{id}/audit`, `POST /api/shipments/{id}/submit`, `GET /api/shipments/{id}/documents`
- **Reports & Deletion:** `GET /api/reports`, `GET /api/reports/export/csv`, `GET /api/reports/export.csv`, `GET /api/reports/{id}`, `DELETE /api/reports/{id}`, `POST /api/reports/bulk-delete`
- **Account:** `GET /api/account/profile`, `PUT /api/account/profile`

---

## 5. Part 3: THE AI SYSTEM (OCR, Machine Learning, RAG & LLM)

### 5.1 How the AI Side Works Across 4 Layers
Instead of relying on one fragile tool, `ai_service/` (`FastAPI` v2.2.0 on port `8000`) combines **4 distinct AI techniques**:

1. **Computer Vision + Document Parsers (`/ocr`)** — Reads messy photos, handwritten receipts, PDFs, Word, Excel, and CSVs.
2. **Trained Scikit-Learn ML Models (`models/*.joblib`)** — Fast statistical predictions trained on real invoice datasets.
3. **Rule + AI Validation (`/qwen/analyze`)** — Produces structured issues, explanations, and readiness scores.
4. **Dual-Layer RAG + Local LLM (`/qwen/chat`)** — Grounds answers in retrieved documentation + live SQLite data before calling Ollama `crossborder-qwen`.

---

### 5.2 Layer 1 — Document & OCR Extraction (`POST /ocr`)
When you upload any document in Step 1:
- **Structured Files:**
  - `.csv` / `.tsv`: parsed with Python `csv.reader`, building multi-product line items and dynamic key-value pairs.
  - `.xlsx`: parsed with `openpyxl.load_workbook(..., data_only=True)`.
  - `.docx`: parsed with `python-docx` (paragraphs + two-column/multi-column tables).
  - `.txt` / `.json`: decoded and scanned for key-value pairs.
- **PDFs (`.pdf`):** Opened with **PyMuPDF** (`pymupdf.open`). If digital text exists, it extracts text directly; if scanned/image-based, it renders pages at **200 DPI** and feeds them to **RapidOCR**.
- **Images & Handwritten Receipts (`.png`, `.jpg`, `.webp`, `.bmp`, `.tif`):**
  - Decoded with **OpenCV** (`cv2.imdecode`) and run through **Two-Pass Spatial RapidOCR (`rapidocr_onnxruntime`)**:
    - *Pass 1*: Runs OCR on the original image.
    - *Pass 2*: Upscales & enhances local contrast using **CLAHE** so faint handwriting and small receipt print become sharp, then deduplicates spatial bounding boxes.
- **Currency Intelligence (`detect_currency_from_text`):** Automatically preserves native currency (`INR ₹`, `GBP £`, `EUR €`, `USD $`, `JPY ¥`, `CNY ¥`, `CAD`, `AUD`, `SGD`) and fixes common OCR character misreads (such as handwritten `₹` read as `天` before numbers).
- **LLM Fallback Extraction (`qwen_extract_unstructured`):** Helps structure messy unstructured invoices when regex key-value rules aren't enough.

---

### 5.3 Layer 2 — Trained Machine Learning Models (`train_models.py`)
`ai_service/train_models.py` trains two scikit-learn pipelines and saves them with `joblib` alongside verified metrics in `ai_service/models/training_metrics.json`:

1. **Clearance Risk & Anomaly Model (`models/clearance_risk_model.joblib`)**
   - **Algorithm:** `GradientBoostingClassifier` (`140` decision trees, `max_depth=4`, `learning_rate=0.08`).
   - **Training Data:** `6,000` labeled compliance scenarios grounded in **15,000 real invoice rows** sampled from `dataset.csv`.
   - **11 Engineered Features:** `has_hs_code`, `has_seller`, `has_buyer`, `has_description`, `log_declared_value`, `log_gross_weight`, `log_quantity`, `log_unit_price`, `log_value_per_kg`, `valid_currency`, `restricted_or_dg_cargo`.
   - **Accuracy:** **97.55% (0.9755)** 5-fold Stratified Cross-Validation accuracy.
2. **HS Tariff Classifier (`models/hs_classifier.joblib`)**
   - **Algorithm:** `FeatureUnion` combining Word TF-IDF + Character N-gram TF-IDF fed into a calibrated `LinearSVC` (`CalibratedClassifierCV`).
   - **Training Data:** `2,376` augmented product descriptions across `50` WCO/Indian 8-digit HS classes (`100%` / `1.0` 5-fold CV accuracy in `training_metrics.json`).
   - **Important Project Policy Note:** Even though the ML tariff classifier exists inside `ai_service`, **HS code checks, warnings, and point deductions are intentionally excluded from the active validation & scoring pipeline** because most uploaded receipts/invoices omit HS codes.

---

### 5.4 Layer 3 — Validation Rules & Readiness Score (`POST /qwen/analyze`)
Both Python (`/qwen/analyze`) and C# (`CustomsComplianceEngine` / `ShipmentService`) share the **exact same proportional readiness scoring formula**:

$$\text{ReadinessScore} = \max\Big(10,\ \min\big(100,\ 100 - (\text{Critical}_{\text{open}} \times 20) - (\text{Warnings}_{\text{open or needs verify}} \times 6) - (\text{Ignored} \times 3)\big)\Big)$$

- **Checked Fields:** Declared Total Value & Native Currency, Exporter/Seller, Consignee/Buyer, Origin & Destination (preserving manual entries, zero assumed defaults), Extracted Products (`Product 1..N`), Weight, and Quantity.
- **Non-Blocking Warnings:** Missing optional fields (like Seller, Buyer, or Location when omitted on a local receipt) deduct `-6` points as advisory notices, while still letting you proceed cleanly (`Critical = 0`).

---

### 5.5 Layer 4 — Dual-Layer RAG & Custom `crossborder-qwen` Chatbot (`POST /qwen/chat`)

**What is RAG (Retrieval-Augmented Generation)?**
A small local LLM doesn't automatically know *your* saved reports or *your* app's screens. Instead of guessing (hallucinating), **RAG** retrieves exact verified facts first and hands them to the LLM:

1. **Layer A — Static Platform & Trade Knowledge RAG (`knowledge_base.py`)**:
   - Uses `TfidfVectorizer` (word 1–2 n-grams) + `cosine_similarity` to find the top relevant guides from `KNOWLEDGE_DOCS` (app workflows, score math, Incoterms, CBP ACE, UK CDS, India ICEGATE, SOLAS VGM, dangerous goods).
2. **Layer B — Live Role-Scoped SQLite Context (`AiChatService.cs` in .NET)**:
   - Reads the active Step 1–4 workbench state PLUS live SQLite rows (`AdminReports` for Admin Officer, or user-owned `ValidationReports` for regular users—never leaking another user's reports!).
3. **Layer C — Custom Ollama Model (`Modelfile.crossborder`)**:
   - Built via `FROM qwen2.5:1.5b` with tuned parameters (`temperature 0.18`, `top_p 0.88`, `repeat_penalty 1.35`, `num_ctx 4096`) and custom `SYSTEM` instructions + few-shot examples (`crossborder-qwen`).
   - For general out-of-box questions (drafting emails, math, general trade), it seamlessly answers with `qwen2.5:1.5b` without forcing dashboard jargon.
   - If Ollama or Python is offline, `.NET` automatically falls back to `BuildEmergencyFallback` so the chatbots still respond using SQLite context!

---

### 5.6 Every AI File Explained (`ai_service/`)

| File | Purpose |
| :--- | :--- |
| `ai_service/app.py` | FastAPI server (port `8000`) hosting `/health`, `/ocr`, `/qwen/analyze`, and `/qwen/chat` |
| `ai_service/knowledge_base.py` | `KNOWLEDGE_DOCS` corpus + `CustomsKnowledgeRetriever` (scikit-learn TF-IDF cosine search) |
| `ai_service/train_models.py` | Trains & cross-validates both ML models using `dataset.csv` and `HS_CATALOG` |
| `ai_service/Modelfile.crossborder` | Ollama model recipe defining `crossborder-qwen` on top of `qwen2.5:1.5b` |
| `ai_service/models/clearance_risk_model.joblib` | Serialized 140-tree GradientBoosting risk predictor |
| `ai_service/models/hs_classifier.joblib` | Serialized TF-IDF + Calibrated LinearSVC classifier |
| `ai_service/models/training_metrics.json` | Recorded training metrics (`0.9755` risk CV accuracy, `1.0` HS CV accuracy) |

---

## 6. Part 4: Frontend Bridge & How All Servers Connect

Key frontend files in `frontend/src/` that tie directly into Backend, AI, and Database:
- **`services/api.ts`**: Sends all HTTP requests to `http://localhost:5000/api` and automatically attaches `X-User-Id`, `X-User-Role`, and `X-User-Name` headers from the authenticated session (`getAuthHeaders()`).
- **`context/ShipmentContext.tsx`**: Stores active auth state, per-user scoped report cache (`crossborder_reports_<userId>`), 4-step pipeline locking (`canAccessStep`), automatic scroll-to-top, single-submission lock (`isSubmitted`), and verified single/bulk report deletion (`deleteReport`, `deleteReportsBulk` returning `boolean` only after DB confirmation).
- **`components/reports/GeneratedReportsView.tsx`**: User Reports Dashboard (shows only the logged-in user's active reports, multi-select checkboxes, **`Delete (N)`** before **`Export PDF (N)`**, and **`Export All`** combining multiple reports into a single multi-page PDF via `jsPDF`).
- **`components/reports/AdminReportsDashboardView.tsx`**: Exclusive Admin Oversight Dashboard shown immediately after Admin sign-in (hides Shipments & Help tabs via `Header.tsx` & `App.tsx`), displaying all submitters, **Active vs. `Deleted by <UserName>`** status, per-user summary cards, multi-select **`Delete (N)`**, **`Export PDF (N)`**, **`Export All`**, and permanent dual-DB deletion.
- **`components/account/AccountProfileView.tsx`**: Displays committed `savedPersonalInfo` separately from form draft edits (so nothing changes until **Save Changes**), locks `Email` as uneditable for every credential, hides `Phone number` & `Company & Shipper Details` for Admin Officer, and renders admin-verified `Company & Shipper Details` strictly read-only for Shipper Lead and Broker.

---

## 7. Step-by-Step End-to-End Request Journeys

1. **Sign-In:** `LoginPage` -> `POST /api/auth/login` -> `.NET AuthService` checks `AdminAccounts` (`crossborder_admin.db`) or `Users` (`crossborder_users.db`) with PBKDF2-SHA256 -> returns `AuthUserDto` -> Admin lands on **Admin Reports Oversight Dashboard**; Users land on **Shipments Step 1**.
2. **Upload & Extract:** `Step1UploadDetails` -> `POST /api/ocr/extract` -> `.NET PaddleOcrExtractionService` -> Python `POST /ocr` (Two-Pass RapidOCR / PyMuPDF / OpenPyXL / python-docx, or C# OpenXML fallback) -> structured fields & multi-products returned.
3. **Validate & Fix:** `Step2` & `Step3` -> `POST /api/qwen/analyze` -> Python ML + rules (or `.NET CustomsComplianceEngine`) -> `apply-fix` / `edit-field` / `ignore-issue` update `ShipmentService` concurrent dictionaries & audit trail.
4. **Submit Report:** `Step4` -> `POST /api/shipments/{id}/submit` -> `.NET ReportService` writes `RPT-N` to BOTH `crossborder_users.db` (`ValidationReports`) and `crossborder_admin.db` (`AdminReports`).
5. **User Delete vs. Admin Delete:**
   - User deletes in `GeneratedReportsView` -> `crossborder_users.db` row deleted; `crossborder_admin.db` row marked `Deleted by <UserName>`.
   - Admin deletes in `AdminReportsDashboardView` -> row deleted permanently from BOTH `crossborder_admin.db` and `crossborder_users.db`.

---

## 8. How to Run the Project & Quick Official Presentation Q&A

### Running Everything (`start_all.ps1`)
From the repository root, `start_all.ps1` launches all 4 local processes:
1. **Ollama Daemon** (`http://localhost:11434`, `crossborder-qwen` model)
2. **Python FastAPI AI & OCR Service** (`http://127.0.0.1:8000/health`)
3. **.NET 10 Minimal API Backend** (`http://localhost:5000/swagger`)
4. **React + Vite Frontend** (`http://localhost:5173`)

### Quick Answers to Common Official Questions
- **"How are user credentials and admin credentials separated?"** -> Physically stored in two separate SQLite databases: `crossborder_users.db` (`Users` table with 2 accounts) and `crossborder_admin.db` (`AdminAccounts` table with 1 admin account), hashed with PBKDF2-HMAC-SHA256 (`100,000` iterations + random 16-byte salt).
- **"Can one regular user see or delete another user's reports?"** -> No. Both the `.NET` API (`ReportService.cs`, `AiChatService.cs`) and React UI scope every query/action by `X-User-Id` and `X-User-Role`. Only Admin Officer can view across users.
- **"What happens if a user deletes a report to hide mistakes?"** -> It disappears from the user's dashboard (`crossborder_users.db`), but remains preserved in `crossborder_admin.db` (`AdminReports`) flagged `Deleted by <UserName>` with timestamp—only Admin can permanently remove records from both databases.
- **"Does the system depend on external cloud AI APIs?"** -> No. All OCR (`RapidOCR`), ML (`scikit-learn`), RAG (`TF-IDF`), and LLM (`Ollama crossborder-qwen`) execute locally—with built-in C# fallbacks inside `.NET` if Python or Ollama is offline.
