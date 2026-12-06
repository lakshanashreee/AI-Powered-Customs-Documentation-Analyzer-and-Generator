# Making of the Project: AI-Powered Customs Documentation Analyzer & Generator (`CrossBorder Ready`)

A complete, end-to-end engineering record of how **CrossBorder Ready** was built from an initial prototype into a multi-tier **React + TypeScript + .NET 10 (C#) + SQLite + Python AI/ML + Dual-Layer RAG + Local LLM (Ollama)** customs document intelligence platform.

---

## Table of Contents

1. [Chronology: From Scratch to Current Platform](#1-chronology-from-scratch-to-current-platform)
2. [System Topology & Architecture](#2-system-topology--architecture)
3. [Frontend Engineering (React + TypeScript + Tailwind CSS)](#3-frontend-engineering-react--typescript--tailwind-css)
4. [Backend Engineering (.NET 10 / C#): Concepts & Why C#/.NET Matters](#4-backend-engineering-net-10--c-concepts--why-cnet-matters)
5. [AI, OCR, Machine Learning, LLM & RAG Architecture](#5-ai-ocr-machine-learning-llm--rag-architecture)
6. [Database & Security Architecture](#6-database--security-architecture)
7. [API Reference & Key File Index](#7-api-reference--key-file-index)

---

## 1. Chronology: From Scratch to Current Platform

Every major capability in the application evolved through concrete problem-solving iterations:

### Phase 1 — Foundational 3-Tier Split & Schema-Less Ingestion
- Separated the application into three independent runtimes:
  - **Frontend (`frontend/`)**: React 18 + TypeScript + Vite SPA on port `5173`.
  - **Backend (`backend/CrossBorderReady.Api/`)**: ASP.NET Core `.NET 10` Minimal API (`CrossBorderEngine`) on port `5000` with SQLite persistence (`crossborder.db`).
  - **AI Microservice (`ai_service/`)**: Python FastAPI (`v2.2.0`) on port `8000` backed by local Ollama (`localhost:11434`).
- Replaced fixed/brittle form schemas with a **dynamic schema-less manifest** (`ExtractedField`, `CustomSummary`) so the system ingests arbitrary commercial invoices, handwritten receipts, job sheets, PDFs, `.docx` files, `.xlsx` spreadsheets, and `.csv` manifests without forcing missing fields.

### Phase 2 — Real OCR & Handwritten Document Intelligence
- Upgraded single-pass OCR to a **Two-Pass Spatial RapidOCR** pipeline (`app.py`): runs inference on both the original image and a `2x` upscaled CLAHE grayscale image, deduplicates bounding boxes by spatial `(x, y)` coordinates, and clusters horizontal table rows so multi-column handwritten receipts and noisy scans are read accurately.
- Solved real-world OCR corruption patterns:
  - Fixed misread currency symbols such as `£` being OCR-corrupted into digit `2` (`£ -> 2` price/currency repair).
  - Added multi-currency detection (`INR`, `GBP`, `EUR`, `USD`, `JPY`, `CNY`, `CAD`, `AUD`, `SGD`) so local invoices in Rupees (`₹`) or Pounds (`£`) are never coerced into USD (`$`).
  - Built multi-product extraction (`Product 1`, `Product 2`, ...) preserving per-item descriptions, quantities, unit rates, and native line totals.

### Phase 3 — Real Data Analysis & Optional Manual Overrides
- Enforced a strict **Zero-Assumption Policy**: if an uploaded document has no Seller, Buyer, Source, or Destination, the system marks it honestly as *Not in document (Optional)* rather than fabricating placeholders.
- Added **optional manual editing** for Source/Origin and Destination directly inside Step 1 (`Customs Summary`), marking user-provided values with `[Manual]` so auditors can distinguish extracted vs. user-supplied data.
- Connected Step 1 extracted products and totals directly into Step 2 & Step 3 AI validation so ML HS code recommendations and customs notices analyze the *actual* extracted document data.

### Phase 4 — Scoring Precision, Gating, Sequential Reporting & Brand Cleanup
- **Removed Brand Hardcoding**: Eliminated all legacy third-party carrier (`UPS`) references across UI strings, shipment references (`CB-2026-{shipmentNumber}-X{nn}`), broker account fields (`BrokerAccountNumber`), and model defaults.
- **Proportional Readiness Scoring**: Replaced jumpy static scores with a deterministic formula shared across Step 2, Step 3, and Step 4:
  $$\text{Score} = \text{clamp}(100 - (\text{criticalCount} \times 20) - (\text{warningsCount} \times 6) - (\text{ignoredCount} \times 3),\; 10,\; 100)$$
- **Non-Blocking Warnings**: Advisory warnings (e.g., missing optional HS code on a local receipt, missing optional Seller/Route) no longer block the `Proceed to Review & Fix` or `Submit for Clearance` workflow once critical errors reach `0`; unresolved warnings are transparently documented in the final report.
- **Sequential Report IDs & Local Time**: Replaced random report IDs with monotonically increasing `RPT-1`, `RPT-2`, ..., `RPT-N` sequences via SQLite (`GetNextReportIdAsync`) and switched report timestamps to accurate local system time (`DateTime.Now`).
- **Report Management**: Added optional **Invoice Rename** in Step 1 Custom Summary and **Delete Report** with a soft-red confirmation modal warning that deletion is permanent.
- **Strict Pipeline Gating**: Locked Step 2 (`AI Validation`), Step 3 (`Review & Fix`), and Step 4 (`Report & Submit`) in both `Stepper.tsx` and `ShipmentContext.tsx` until a real document is uploaded and extracted in Step 1—preventing phantom `70/100` submissions with no uploaded file.

### Phase 5 — Supervised ML Training, Ollama Fine-Tuning & Dual-Layer RAG
- Trained two real `scikit-learn` models (`train_models.py`) instead of rule-only stubs:
  1. **HS Code Classifier**: `FeatureUnion(Word + Char TF-IDF) + Calibrated LinearSVC` (`2,240` samples, `47` HS chapters/codes, `5-fold CV = 1.0`).
  2. **Clearance Risk Predictor**: `GradientBoostingClassifier` (`140` trees, `11` engineered features seeded from `15,000` real rows of `dataset.csv`, `5-fold CV = 0.9755`).
- Built custom Ollama model `crossborder-qwen` (`Modelfile.crossborder` over `qwen2.5:1.5b`) with low-hallucination decoding parameters and plain-text anti-placeholder rules.
- Built **Dual-Layer RAG** combining a static `TfidfVectorizer` customs knowledge base (`knowledge_base.py`, 18 documents) with **Live SQLite Database RAG** (`AiChatService.cs` + `build_scoped_context_for_llm` in `app.py`) so both the Floating Copilot and Help Chatbot analyze real reports (`RPT-1`..`RPT-N`), fixed issues, pending warnings, and active shipments without inventing placeholders or leaking raw Markdown symbols (`clean_chat_output` + `FormattedChatMessage`).

---

## 2. System Topology & Architecture

```
+-----------------------------------------------------------------------+
|  FRONTEND (React 18 + TypeScript + Vite + Tailwind CSS)               |
|  http://localhost:5173                                                |
|  - Gated 4-Step Pipeline (Upload -> AI Validate -> Review -> Submit)  |
|  - Reports Archive, Help & FAQ Chatbot, Floating Copilot, Account     |
+-----------------------------------+-----------------------------------+
                                    | REST / JSON / Multipart (CORS)
                                    v
+-----------------------------------------------------------------------+
|  BACKEND (.NET 10 Minimal API - Assembly: CrossBorderEngine)          |
|  http://localhost:5000                                                |
|  - Auth & PBKDF2 Security       - Live SQLite DB (crossborder.db WAL) |
|  - Compliance Scoring Engine    - Report Sequencing & CSV Export      |
|  - Live DB RAG Context Builder  - Resilient Timeouts & Fallbacks      |
+-----------------+---------------------------------+-------------------+
                  | HTTP Multipart / JSON           | Direct Fallback
                  v                                 v
+-----------------------------------+    +------------------------------+
|  PYTHON AI SERVICE (FastAPI v2.2) |    |  OLLAMA RUNTIME              |
|  http://127.0.0.1:8000            |--->|  http://localhost:11434      |
|  - Two-Pass Spatial RapidOCR      |    |  Model: crossborder-qwen     |
|  - PyMuPDF / python-docx / xlsx   |    |  (Base: qwen2.5:1.5b +       |
|  - scikit-learn HS + Risk ML      |    |   Modelfile.crossborder)     |
|  - TF-IDF Customs RAG (18 docs)   |    +------------------------------+
|  - Scoped LLM Context Builder     |
+-----------------------------------+
```

---

## 3. Frontend Engineering (React + TypeScript + Tailwind CSS)

Located in `frontend/`, built with **React `18.3.1`**, **TypeScript `5.7.3`**, **Vite `6.1.0`**, **Tailwind CSS `3.4.17`**, **`lucide-react` `0.475.0`**, **`jspdf` `2.5.2`**, **`clsx` `2.1.1`**, and **`tailwind-merge` `3.0.1`**.

### Core Frontend Architecture

1. **Centralized Workflow State Machine (`frontend/src/context/ShipmentContext.tsx`)**
   - Manages the single source of truth for `currentStep`, `extractedData`, `validationResult`, `shipmentId`, `reportId`, `customInvoiceName`, `manualSource`, `manualDestination`, `reportsHistory`, `selectedReport`, and active pipeline locks.
   - Prevents navigation (`goToStep`) to Steps `2`, `3`, or `4` unless `extractedData` / `validationResult` exist for the current upload—enforced visually in `frontend/src/components/common/Stepper.tsx` and programmatically in context handlers.

2. **Typed API Service Layer (`frontend/src/services/api.ts`)**
   - Strictly typed REST client covering authentication (`/api/auth/login`, `/api/auth/users`), OCR upload (`/api/ocr/extract`), shipment validation & resolution (`/api/shipments/*`), report retrieval/export/deletion (`/api/reports*`), AI Copilot/Helpline (`/api/ai/chat`), FAQ lookup (`/api/help/faqs`), and shipper profile updates (`/api/account/profile`).

3. **Multi-Currency Formatting (`frontend/src/utils/currency.ts`)**
   - `getCurrencySymbol` and `formatMoney` map ISO codes (`INR -> ₹`, `GBP -> £`, `EUR -> €`, `JPY/CNY -> ¥`, `USD -> $`, `CAD -> CA$`, `AUD -> A$`, `SGD -> S$`) so extracted values always display in their authentic invoice currency rather than defaulting to `$`.

4. **The 4-Step Gated User Pipeline**
   - **Step 1 (`Step1UploadDetails.tsx`)**: Drag-and-drop multi-format upload (PNG, JPG, WEBP, PDF, DOCX, XLSX, CSV); switches between *Customs Summary* (invoice ref, seller, buyer, optional manual Source/Destination editing, optional Invoice Rename, itemized Product 1..N breakdown) and *All Extracted Fields* (searchable schema-less manifest grouped by Compliance, Financial, Logistics, Parties, Identification, Custom).
   - **Step 2 (`Step2ValidationSummary.tsx`)**: Displays Critical Issues vs. Advisory/Optional Notices, real product-level ML HS Code & Risk analysis, proportional readiness score (`0–100`), top issues with guidance, and unlocked progression once `criticalCount === 0`.
   - **Step 3 (`Step3ReviewWorkbench.tsx`)**: Split-pane Review & Fix workbench with issue list, AI explanation card, `Accept fix`, `Edit manually`, `Ignore`, and synchronized live invoice preview highlighting active fields.
   - **Step 4 (`Step4ReportSubmit.tsx`)**: Final readiness score verification, sequential clearance submission generating `RPT-{N}` & `CB-2026-...`, client-side PDF export (`jspdf`), CSV download, and archive persistence.

5. **Supporting Views & Conversational UI**
   - **Reports Archive (`GeneratedReportsView.tsx`)**: Lists SQLite-persisted `RPT-{N}` records with accurate timestamps, fixed-vs-open warning breakdowns, PDF/CSV export, and soft-red confirmation deletion modal.
   - **Floating Copilot (`FloatingAiChatWidget.tsx`) & Help Chatbot (`HelpSupportView.tsx`)**: Context-aware conversational assistants grounded in live shipment & SQLite report data.
   - **Clean Output Renderer (`frontend/src/utils/formatChatMessage.tsx`)**: `FormattedChatMessage` parses structured lines and strips stray Markdown symbols (`**`, `#`, `*`) so responses render cleanly without raw formatting noise.
   - **Auth & Profile (`LoginPage.tsx`, `AccountProfileView.tsx`)**: Session login, demo account switching, personal metrics tracking (`InvoicesChecked`, `ErrorsFixed`, `ReportsSubmitted`), and default shipper preferences (`BrokerAccountNumber`, EORI, EIN, IEC/GST).

---

## 4. Backend Engineering (.NET 10 / C#): Concepts & Why C#/.NET Matters

Located in `backend/CrossBorderReady.Api/` (`CrossBorderReady.Api.csproj`), targeting `<TargetFramework>net10.0</TargetFramework>` with `<Nullable>enable</Nullable>`, `<ImplicitUsings>enable</ImplicitUsings>`, `<AssemblyName>CrossBorderEngine</AssemblyName>`, `Microsoft.Data.Sqlite` (`11.0.0`), and `Swashbuckle.AspNetCore` (`10.3.1`).

### A. C# and .NET Concepts Implemented in This Project

| C# / .NET Concept | Where Used in Codebase | How It Works & Benefit |
| :--- | :--- | :--- |
| **1. ASP.NET Core Minimal APIs** | `Program.cs` (`app.MapGet`, `app.MapPost`, `app.MapPut`, `app.MapDelete`) | Maps clean HTTP endpoints (`/api/ocr/extract`, `/api/shipments/*`, `/api/reports*`, `/api/ai/chat`, `/api/auth/login`, `/api/account/profile`) directly to async delegates with automatic DI parameter binding and OpenAPI/Swagger generation (`Swashbuckle.AspNetCore`). |
| **2. Dependency Injection (IoC) & Interfaces** | `Program.cs` (`builder.Services.AddSingleton<IInterface, Concrete>()`) | Decouples every business module behind interfaces (`IAuthService`, `IOcrExtractionService`, `ICustomsRuleEngine`, `IQwenReasoningService`, `IShipmentService`, `IReportService`, `IAccountService`, `IAiChatService`). Services stay modular, mockable, and cleanly wired at startup. |
| **3. Immutable C# `record` Types & `with` Expressions** | `Models/ChatModels.cs`, `Models/AccountModels.cs`, `Models/ShipmentModels.cs`, `Models/ReportModels.cs` | Concise value-semantics DTOs (`public record AiChatRequest(...)`, `LoginRequest`, `AuthResponse`) eliminate mutable-state bugs; non-destructive updates use `with` expressions when transforming shipment and issue records. |
| **4. Nullable Reference Types (`<Nullable>enable</Nullable>`)** | Project-wide (`CrossBorderReady.Api.csproj`) | Compile-time null-safety analysis catches `null` dereferences on optional invoice fields (like `ShipmentId?`, `Context?`, `AvatarUrl?`) before runtime—critical for schema-less documents where fields are intentionally optional. |
| **5. `async`/`await` & `CancellationTokenSource` Timeouts** | `QwenComplianceService.cs`, `AiChatService.cs`, `PaddleOcrExtractionService.cs` | Non-blocking I/O handles slow OCR scans and local LLM inference safely. For example, `QwenComplianceService` bounds `POST /qwen/analyze` with a `30s` `CancellationTokenSource` so a busy GPU never hangs the web server. |
| **6. `ConcurrentDictionary` Thread-Safe State** | `Services/ShipmentService.cs` | Stores active in-memory shipment workflows across concurrent HTTP requests without coarse locks or race conditions. |
| **7. Cryptographic Key Derivation & Constant-Time Comparison** | `Data/DatabaseInitializer.cs` (`HashPassword`, `VerifyPassword`) | Uses `RandomNumberGenerator.GetBytes(16)` per-user salts, `Rfc2898DeriveBytes.Pbkdf2` (`100,000` iterations, `HashAlgorithmName.SHA256`, `32`-byte output), and `CryptographicOperations.FixedTimeEquals` to defeat rainbow tables and timing side-channel attacks. |
| **8. Parameterized ADO.NET & SQLite WAL Mode** | `Data/DatabaseInitializer.cs`, `ReportService.cs`, `AccountService.cs` | `Microsoft.Data.Sqlite` runs with `PRAGMA journal_mode=WAL;` for concurrent reads/writes, `RunSchemaMigrations()` for additive idempotent `ALTER TABLE` upgrades, and `$param` SQL binding to prevent SQL injection. |
| **9. Custom `HttpClient` Proxy Bypass & Streaming Multipart Upload** | `Program.cs`, `PaddleOcrExtractionService.cs` | Disables corporate/environment HTTP proxies on loopback (`HttpClient.DefaultProxy = new WebProxy { UseProxy = false }`) and streams uploaded files via `MultipartFormDataContent` + `StreamContent` directly to Python without buffering huge payloads unnecessarily. |
| **10. Native Binary & Document Fallback Parsers (`System.IO.Compression` / OpenXML)** | `Services/PaddleOcrExtractionService.cs` | Includes native C# extractors (`ExtractDocxLines`, `ExtractXlsxLines`, `ExtractPdfTextLines`, `ParseCsvLine`) so structured Office/PDF/CSV parsing still operates in `.NET` even if the Python OCR container is offline. |
| **11. `System.Text.Json` with Unicode Preservation** | `Services/AiChatService.cs` | Uses `JavaScriptEncoder.UnsafeRelaxedJsonEscaping` when building `[REPORTS_JSON]` payloads so currency symbols like `₹`, `£`, `€`, and `→` remain intact instead of `\u20b9` escapes inside LLM prompts. |
| **12. Pattern Matching, LINQ & Deterministic Clamp Logic** | `CustomsComplianceEngine.cs`, `AiChatService.cs`, `ReportService.cs` | Expressive LINQ filtering/projection for dynamic schema-less fields, `Math.Clamp` proportional scoring, and regex/switch expressions for `RPT-N` normalization and currency formatting (`FormatMoney`). |

### B. How Important Is C# / .NET in This Project?

Python handles OCR and machine learning well, **but C# / .NET 10 is the architectural backbone that turns scripts into a reliable enterprise platform**:

1. **System Orchestrator & Resilience Layer**: The frontend never has to manage raw Ollama sockets, OCR fallbacks, or SQLite transactions. The `.NET` backend orchestrates `Python FastAPI -> Ollama -> Rule Engine / Emergency Fallback` with bounded timeouts (`CancellationTokenSource`), guaranteeing that **zero requests fail silently** even if the GPU or Python service restarts.
2. **Authoritative Business Rules & Audit Consistency**: Readiness scores, critical vs. non-blocking warnings, `RPT-1..N` numbering, local timestamps (`DateTime.Now`), and `CB-2026-...` reference generation live in **one compiled, strongly-typed C# domain layer** (`CustomsComplianceEngine`, `ShipmentService`), eliminating UI-vs-DB score drift.
3. **Security & Data Integrity Boundary**: Password hashing (`PBKDF2 SHA-256`, `100,000` iterations), fixed-time signature/hash checks, parameterized SQLite persistence, and schema migrations are isolated inside compiled `.NET` services rather than exposed to client code or stateless Python workers.
4. **Live RAG Data Feeder**: `AiChatService.cs` bridges SQLite and the LLM—fetching real `ValidationReports`, `ShipperProfiles`, and `FaqItems`, normalizing report IDs (`RPT 5 -> rpt-5`), and passing verified structured ground truth to `ai_service` before any token is generated.
5. **Performance & Native Fallbacks**: High-throughput Minimal API routing, lock-free `ConcurrentDictionary` shipment caching, and pure-.NET DOCX/XLSX/CSV readers provide resilient production behavior.

---

## 5. AI, OCR, Machine Learning, LLM & RAG Architecture

This project does **not** rely on a single black-box prompt. It uses a **4-stage AI pipeline**: Vision/OCR -> Classical Supervised ML -> Dual-Layer RAG -> Fine-Tuned Local LLM.

### A. Document Ingestion & Two-Pass Spatial OCR (`ai_service/app.py`)
- **Multi-Format Support**:
  - **Images (`PNG`, `JPG`, `WEBP`)**: Processed with **Two-Pass Spatial RapidOCR** (`rapidocr_onnxruntime`):
    - **Pass 1**: Original image OCR.
    - **Pass 2**: Image upscaled `2x` and enhanced via OpenCV **CLAHE** grayscale contrast normalization to recover faint handwriting and low-contrast receipts.
    - Boxes from both passes are deduplicated spatially `(x, y)` and clustered into horizontal table rows so multi-column tables (Item, Qty, Rate, Amount) stay aligned.
  - **PDFs**: `PyMuPDF` extracts native text layers or renders scanned pages to OCR.
  - **Office / Tabular**: `python-docx` parses `.docx` paragraphs and tables; `openpyxl` parses `.xlsx` workbooks; built-in CSV reader handles manifests.
- **Anti-Hallucination & Grounding**:
  - Structured extraction prompts `crossborder-qwen` to organize raw OCR tokens into JSON (`seller`, `buyer`, `products[]`, `currency`, `total_amount`, `hs_code`, etc.), backed by a **token-grounded fallback parser** that preserves native currencies (`₹`, `£`, `€`, `$`), repairs common OCR typos (e.g., `£ -> 2` in numeric amounts), and extracts every line item individually (`Product 1`, `Product 2`, ...).

### B. Classical Supervised Machine Learning Models (`ai_service/train_models.py`)

Trained offline and saved as `.joblib` artifacts (`ai_service/models/hs_classifier.joblib` & `clearance_risk_model.joblib`), with verified metrics recorded in `ai_service/models/training_metrics.json` (trained `2026-12-03`):

#### 1. HS Tariff Code Classifier (`hs_classifier.joblib`)
- **Algorithm**: `FeatureUnion` combining **Word n-gram TF-IDF + Character n-gram TF-IDF**, feeding a **Calibrated `LinearSVC`** (`CalibratedClassifierCV`) to output well-calibrated probability confidences alongside 6-digit HS codes.
- **Training Dataset**: `2,240` curated/augmented commercial product & trade descriptions spanning **`47` HS code classes** (electronics, apparel, machinery/valves, gauges, chemicals, medical, groceries/food, etc.).
- **Verified Evaluation**: `5-fold Cross-Validation Accuracy = 1.0` (`100%`).
- **Runtime Role**: Scores every individual line item (`Product 1`, `Product 2`, ...) in Step 2 & Step 3 with an HS code suggestion and exact calibrated confidence percentage.

#### 2. Customs Clearance Risk Classifier (`clearance_risk_model.joblib`)
- **Algorithm**: `GradientBoostingClassifier` (`n_estimators=140`, `learning_rate=0.08`, `max_depth=4`).
- **Training Dataset**: `6,000` feature-engineered training samples seeded from **`15,000` real rows** of `dataset.csv`.
- **Verified Evaluation**: `5-fold Cross-Validation Accuracy = 0.9755` (`97.55%`).
- **11 Engineered Features & Exact Learned Importances**:

| Feature | Type | Learned Importance |
| :--- | :--- | :---: |
| `has_hs_code` | Binary completeness indicator | `0.3005` |
| `log_gross_weight` | `log1p` normalized weight | `0.1867` |
| `has_seller` | Binary party indicator | `0.1566` |
| `restricted_or_dg_cargo` | Dangerous goods / restriction flag | `0.0994` |
| `log_quantity` | `log1p` unit count | `0.0981` |
| `has_buyer` | Binary consignee indicator | `0.0838` |
| `valid_currency` | Verified currency code flag | `0.0327` |
| `has_description` | Item description presence | `0.0112` |
| `log_unit_price` | `log1p` per-unit price | `0.0106` |
| `log_value_per_kg` | `log1p` value-to-weight anomaly ratio | `0.0103` |
| `log_declared_value` | `log1p` total shipment value | `0.0101` |

### C. Local Generative LLM (`crossborder-qwen` on Ollama)
- Defined in `ai_service/Modelfile.crossborder`, built on **`qwen2.5:1.5b`**:
  - `PARAMETER temperature 0.2` (factual, deterministic compliance answers)
  - `PARAMETER top_p 0.9`
  - `PARAMETER repeat_penalty 1.25` (prevents repetitive looping)
  - `PARAMETER num_ctx 4096` (long context window for live report & KB injection)
  - `PARAMETER num_predict 420`
- **Custom System Prompt & Few-Shot Alignment**: Embeds strict anti-placeholder instructions (never write `[Invoice ID]`, never invent missing prices or parties), forces **plain-text output without raw Markdown symbols**, and includes **4 multi-turn few-shot conversation turns** modeling exact customs & project behavior.
- **Post-Processing Safety (`clean_chat_output` in `app.py`)**: Scrubs any stray `**`, `###`, backticks, or weird formatting characters before responses reach either chatbot.

### D. Yes — We Have Dual-Layer RAG (Retrieval-Augmented Generation)

Instead of leaving the `1.5B` parameter LLM to guess from pretraining memory, **CrossBorder Ready implements two complementary RAG layers**:

#### Layer 1: Static TF-IDF Domain & Platform Knowledge RAG (`ai_service/knowledge_base.py`)
- **`CustomsKnowledgeRetriever`** indexes **`18` curated `(title, body)` knowledge documents** (`KNOWLEDGE_DOCS`) covering:
  - Customs rules (HS classification, Incoterms `FOB`/`CIF`/`DDP`, EORI, IEC/GST, commercial invoices vs. local job sheets/receipts).
  - Project architecture & workflows (4-step gated pipeline, proportional readiness score formula, non-blocking warnings, `RPT-{N}` sequential IDs, rename/delete report behavior, security).
- At query time, `TfidfVectorizer(ngram_range=(1, 2), stop_words="english")` embeds the user's question and computes **`cosine_similarity`** against all 18 documents, retrieving only the top matching knowledge snippets to inject into the LLM system context.

#### Layer 2: Live SQLite Database RAG (`AiChatService.cs` + `build_scoped_context_for_llm` in `app.py`)
- Because compliance reports, fixed issues, and uploaded shipments change continuously at runtime, static vector files alone go stale. Every Copilot or Help Chatbot question triggers **real-time structured retrieval**:
  1. **Query Normalization & SQLite Fetch (`AiChatService.cs`)**: Normalizes queries like `"RPT 5"` or `"report #5"` -> `rpt-5`, reads `ValidationReports` (including full serialized `AuditRecordsJson`, `ReadinessScore`, `CriticalCount`, `WarningsCount`, `CorrectedCount`, `AiSummary`), `ShipperProfiles`, and `FaqItems` directly from `crossborder.db`, and includes active Step 1–3 session context.
  2. **Context Scoping for Precision (`build_scoped_context_for_llm` in `app.py`)**: Small `1.5B` LLMs suffer attention drift if handed every report's raw line items at once. `build_scoped_context_for_llm` parses `[REPORTS_JSON]`, detects whether the user asked for a specific report (e.g., `RPT-5`), the **most recent** report (`RPT-N`), or an **aggregate overview** across all reports, and **scopes the injected prompt strictly to the target report(s)** alongside exact counts of `[FIXED]` corrections vs. `[OPEN WARNING]` items.
  3. **Grounded Generation (`POST /qwen/chat`)**: Injects *both* the retrieved TF-IDF knowledge snippets (Layer 1) and the scoped SQLite report facts (Layer 2) into `crossborder-qwen`, producing answers grounded in real project data—with `AiChatService.cs` providing resilient fallbacks (direct Ollama -> deterministic DB analyzer `BuildEmergencyFallback`) if `ai_service` is momentarily unreachable.

---

## 6. Database & Security Architecture

`crossborder.db` runs in **SQLite WAL (Write-Ahead Logging)** mode (`DatabaseInitializer.cs`) with 4 core tables:

1. **`Users`**: Stores `Id`, `Email`, `FullName`, `Role`, `JobTitle`, salted `PasswordHash`, `Salt`, and `CreatedAt`. Seeded demo accounts (`user@customs-ready.com`, `admin@crossborder.io`, `broker@crossborder.io`) use `PBKDF2` (`SHA-256`, `100,000` iterations, 16-byte `RandomNumberGenerator` salt, `CryptographicOperations.FixedTimeEquals` verification).
2. **`ShipperProfiles`**: Stores company details (`BrokerAccountNumber`, `EoriNumber`, `Ein`, `IecGstNumber`), `DefaultCurrency`, `DefaultIncoterms`, validation strictness preferences, and cumulative counters (`InvoicesChecked`, `ErrorsFixed`, `ReportsSubmitted`).
3. **`ValidationReports`**: Stores persistent `RPT-{N}` records (`Id`, `ShipmentNumber`, `InvoiceNumber`, `Origin`, `Destination`, `Status`, `ReadinessScore`, `CriticalCount`, `WarningsCount`, `CorrectedCount`, `AuditRecordsJson`, `AiSummary`, `GeneratedAt`).
4. **`FaqItems`**: Stores dynamic help knowledge base entries served to `/api/help/faqs` and injected into Help Chatbot context.

---

## 7. API Reference & Key File Index

### Key Endpoints (`.NET 10` on `:5000` -> `FastAPI` on `:8000`)

| Endpoint | Service Owner | Purpose |
| :--- | :--- | :--- |
| `POST /api/auth/login` | `AuthService.cs` | PBKDF2 password verification & `cb_jwt_` session issuance |
| `POST /api/ocr/extract` | `PaddleOcrExtractionService.cs` -> `/ocr` | Multi-format ingestion, Two-Pass Spatial RapidOCR & grounded extraction |
| `POST /api/shipments/validate` | `QwenComplianceService.cs` -> `/qwen/analyze` | Runs ML HS classifier, Risk GBM, compliance rules & proportional score |
| `POST /api/shipments/{id}/fix` | `ShipmentService.cs` | Applies AI fix / manual edit / ignore and recalculates readiness score |
| `POST /api/shipments/{id}/submit` | `ShipmentService.cs` + `ReportService.cs` | Generates sequential `RPT-{N}`, local timestamp & persists to SQLite |
| `GET / DELETE /api/reports*` | `ReportService.cs` | Lists reports, exports CSV, or permanently deletes a report |
| `POST /api/ai/chat` | `AiChatService.cs` -> `/qwen/chat` | Executes Dual-Layer RAG (SQLite Live DB + TF-IDF KB) with `crossborder-qwen` |
| `GET / PUT /api/account/profile` | `AccountService.cs` | Reads/updates shipper profile & compliance preferences |

### Key Project Files

- **Frontend**: `frontend/src/App.tsx`, `frontend/src/context/ShipmentContext.tsx`, `frontend/src/services/api.ts`, `frontend/src/utils/currency.ts`, `frontend/src/utils/formatChatMessage.tsx`, `frontend/src/components/common/Stepper.tsx`, `frontend/src/components/step1_upload/Step1UploadDetails.tsx`, `frontend/src/components/step2_validation_summary/Step2ValidationSummary.tsx`, `frontend/src/components/step3_review_workbench/Step3ReviewWorkbench.tsx`, `frontend/src/components/step4_report_submit/Step4ReportSubmit.tsx`, `frontend/src/components/reports/GeneratedReportsView.tsx`, `frontend/src/components/common/FloatingAiChatWidget.tsx`, `frontend/src/components/help/HelpSupportView.tsx`
- **Backend (.NET 10)**: `backend/CrossBorderReady.Api/CrossBorderReady.Api.csproj`, `Program.cs`, `Data/DatabaseInitializer.cs`, `Models/ShipmentModels.cs`, `Models/ReportModels.cs`, `Models/AccountModels.cs`, `Models/ChatModels.cs`, `Services/AuthService.cs`, `Services/AccountService.cs`, `Services/PaddleOcrExtractionService.cs`, `Services/CustomsComplianceEngine.cs`, `Services/QwenComplianceService.cs`, `Services/ShipmentService.cs`, `Services/ReportService.cs`, `Services/AiChatService.cs`
- **AI / ML / RAG**: `ai_service/app.py`, `ai_service/train_models.py`, `ai_service/knowledge_base.py`, `ai_service/Modelfile.crossborder`, `ai_service/models/training_metrics.json`, `ai_service/models/hs_classifier.joblib`, `ai_service/models/clearance_risk_model.joblib`

