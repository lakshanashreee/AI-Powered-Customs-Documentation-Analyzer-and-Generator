# CrossBorder Ready — AI-Powered Customs Documentation Analyzer & Generator

An end-to-end AI-powered customs compliance platform for shippers, customs brokers, and compliance administrators. **CrossBorder Ready** extracts structured commercial data from multi-format invoices and receipts, evaluates compliance against deterministic and ML risk checks, guides field-level remediation, generates sequential PDF correction reports, and provides dual RAG-grounded AI assistants.

---

## Key Features

- **4-Step Gated Compliance Workflow (Shippers & Brokers)**
  1. **Upload & Extraction**: Single-document upload supporting images (`.jpg`, `.jpeg`, `.png`, `.webp`), `.docx`, `.xlsx`, `.csv`, `.tsv`, `.txt`, and `.json`, with clickable in-app document preview, multi-product line-item breakdown, native currency preservation, and optional manual route/name overrides.
  2. **AI Validation Summary**: Dynamic `0–100` Readiness Score with transparent point deduction breakdown (`-20` per open Critical issue, `-6` per open Warning, `-3` per Ignored notice), extracted product summary, and top priority fixes.
  3. **Review & Fix Workbench**: Split-screen workbench with **Accept Fix**, **Edit Manually**, **Ignore**, severity filters, and interactive document preview.
  4. **Report & Submit**: Field-by-field audit table, optional exception note, client-side PDF generation (`jsPDF`), and single-submit locking that creates sequential `RPT-N` clearance reports.
- **Role-Based Dashboards & Dual SQLite Isolation**
  - **Shippers & Brokers** view and manage only their own active reports in `crossborder_users.db`, with bulk delete, combined single-PDF export (`Export PDF (N)`), and `Export All`.
  - **Admin Officer** lands directly on the Admin Oversight Dashboard (`crossborder_admin.db`) tracking all submitters and preserving an audit trail of user-deleted reports (`Active` vs `Deleted by User`).
- **Hybrid Local AI, OCR & RAG Stack**
  - **OCR Engine**: RapidOCR (`PP-OCRv4` ONNX) + OpenCV preprocessing + PyMuPDF / `python-docx` / `openpyxl` + Qwen fallback for unstructured layouts.
  - **Trained ML Model**: `GradientBoostingClassifier` (`clearance_risk_model.joblib`) trained on shipment records.
  - **Dual AI Chatbots**: **Floating AI Copilot** and **Help Assistant** backed by TF-IDF + cosine similarity RAG (`CustomsKnowledgeRetriever`) and custom `crossborder-qwen` (`qwen2.5:1.5b` via Ollama).
- **Security**: Salted PBKDF2 HMAC-SHA256 (`100,000` iterations) authentication verified against SQLite.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite 6, Tailwind CSS, Lucide Icons, jsPDF |
| **Backend API** | ASP.NET Core 10 Minimal API (`CrossBorderEngine`), Swashbuckle / Swagger UI |
| **Database** | SQLite (`Microsoft.Data.Sqlite`, WAL mode) — isolated `crossborder_users.db` & `crossborder_admin.db` |
| **AI / OCR Service** | Python 3.14, FastAPI, Uvicorn, RapidOCR (`rapidocr-onnxruntime`), OpenCV, PyMuPDF, `python-docx`, `openpyxl`, `scikit-learn` |
| **Local LLM** | Ollama (`crossborder-qwen` built from `qwen2.5:1.5b` via `ai_service/Modelfile.crossborder`) |
| **Deployment** | Docker, Docker Compose, Nginx reverse proxy |

---

## Project Structure

```text
├── frontend/                        # React + TypeScript + Vite + Nginx config
│   ├── src/
│   │   ├── components/              # Auth, Steps 1-4, Reports, Help, Account, Common UI
│   │   ├── context/                 # Workflow & app state providers
│   │   ├── services/                # REST API client (services/api.ts)
│   │   ├── types/                   # TypeScript interfaces
│   │   └── utils/                   # Currency, score breakdown, chat formatting
│   ├── Dockerfile
│   └── nginx.conf
├── backend/CrossBorderReady.Api/    # ASP.NET Core 10 Minimal API
│   ├── Data/                        # DatabaseInitializer.cs (dual SQLite schema + seeding)
│   ├── Models/                      # DTOs (Shipment, Report, Account, Chat)
│   ├── Services/                    # Auth, OCR bridge, Rule Engine, Qwen, Chat, Reports, Shipments
│   ├── Program.cs
│   └── Dockerfile
├── ai_service/                      # Python FastAPI AI, OCR, RAG & ML microservice
│   ├── app.py                       # /health, /ocr, /qwen/analyze, /qwen/chat
│   ├── knowledge_base.py            # TF-IDF RAG retriever
│   ├── train_models.py              # Scikit-learn classifier training script
│   ├── Modelfile.crossborder        # Custom Ollama crossborder-qwen definition
│   ├── models/                      # Trained .joblib artifacts & metrics
│   ├── requirements.txt
│   └── Dockerfile
├── docker-compose.yml               # Full 5-container orchestration (Ollama + AI + .NET + Nginx)
├── deploy_aws.sh                    # Ubuntu EC2 Docker bootstrap script
└── start_all.ps1                    # Local Windows startup launcher
```

---

## How to Run

### Option 1: Docker Compose (Recommended for Deployment / Linux)

**Prerequisites:** Docker & Docker Compose v2

```bash
docker compose up -d --build
```

This automatically:
1. Starts **Ollama** and runs `ollama-init` to pull `qwen2.5:1.5b` and create `crossborder-qwen`
2. Builds and starts **FastAPI AI/OCR** (`:8000`)
3. Builds and starts **.NET 10 API** (`:5000`) with persistent SQLite volume `/app/data`
4. Builds and serves **React + Nginx** on port **`80`** (`http://localhost` or `http://<SERVER-IP>`)

Verify health:
```bash
curl http://localhost/api/health
```

---

### Option 2: Local Development (Windows)

**Prerequisites:**
- [.NET 10 SDK](https://dotnet.microsoft.com/download)
- [Node.js 20+](https://nodejs.org/)
- [Python 3.11+](https://www.python.org/)
- [Ollama](https://ollama.com/)

#### 1. Prepare Ollama Model (One-Time Setup)
```powershell
ollama pull qwen2.5:1.5b
ollama create crossborder-qwen -f ai_service/Modelfile.crossborder
```

#### 2. Set Up AI Service Environment (One-Time Setup)
```powershell
cd ai_service
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..
```

#### 3. Install Frontend Dependencies (One-Time Setup)
```powershell
cd frontend
npm install
cd ..
```

#### 4. Launch All Services
Run the one-click PowerShell launcher from the repository root:
```powershell
powershell -ExecutionPolicy Bypass -File .\start_all.ps1
```

Or run each service in its own terminal:
- **AI Microservice (`:8000`)**: `cd ai_service ; .\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000`
- **.NET 10 Backend (`:5000`)**: `cd backend\CrossBorderReady.Api ; dotnet run`
- **React Frontend (`:5173`)**: `cd frontend ; npm run dev`

Open **`http://localhost:5173`** in your browser (Swagger API docs available at **`http://localhost:5000/swagger`**).

---

## Core API Endpoints

- `GET /api/health` — Backend, dual SQLite DB, and service health check
- `POST /api/auth/login` — PBKDF2-SHA256 user/admin authentication
- `POST /api/ocr/extract` — Multi-format invoice upload and OCR extraction
- `POST /api/qwen/analyze` — Compliance & readiness evaluation
- `POST /api/shipments/{id}/validate` | `apply-fix` | `edit-field` | `ignore-issue` | `submit` — 4-step workflow actions
- `GET /api/reports` | `DELETE /api/reports/{id}` | `POST /api/reports/bulk-delete` — Role-scoped report management
- `GET /api/account/profile` | `PUT /api/account/profile` — Profile persistence
- `POST /api/chat/ask` — RAG + `crossborder-qwen` assistant endpoint
