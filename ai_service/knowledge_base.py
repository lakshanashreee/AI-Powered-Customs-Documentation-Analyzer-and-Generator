"""
Domain & Full-Platform RAG Knowledge Base for Autonomous Customs Copilot & Helpline
-----------------------------------------------------------------------------------
Uses scikit-learn TF-IDF (1,2-gram) cosine similarity to retrieve verified
CrossBorder Ready UI workflows, dashboard guides, scoring math, database specs,
ML/AI pipeline details, and international customs trade regulations before
generating answers with crossborder-qwen.
"""

from typing import List, Tuple
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

KNOWLEDGE_DOCS = [
    # ------------------------------------------------------------
    # 1. PLATFORM OVERVIEW, NAVIGATION & DASHBOARD
    # ------------------------------------------------------------
    (
        "CrossBorder Ready Dashboard Navigation Bar & App Sections",
        "CrossBorder Ready has 4 main top-navigation sections: (1) Shipments (the interactive 4-step customs analysis workspace: Step 1 Upload & Details, Step 2 AI Validation, Step 3 Review & Fix, Step 4 Report & Submit), (2) Generated Reports (full archive table of submitted RPT-1..RPT-N reports with search, filters, slide-over details drawer, PDF/CSV export, and delete), (3) Help (searchable SQLite FAQ center and the Help Support AI Chatbot), and (4) Account (Personal Info stats, Company/Shipper IDs, and Validation Preferences). There is also a persistent bottom-right Floating AI Customs Copilot accessible on every page."
    ),
    (
        "Strict 4-Step Gated Pipeline & Navigation Rules",
        "The Shipments workflow enforces a strict sequential 4-step pipeline in the top Stepper: Step 1 Upload & Details -> Step 2 AI Validation -> Step 3 Review & Fix -> Step 4 Report & Submit. Steps 2, 3, and 4 remain locked until a real document has been uploaded and extracted in Step 1. Clicking Start Another Shipment Check resets the workflow back to Step 1 for a fresh invoice."
    ),
    (
        "Login, Authentication & Demo User Accounts",
        "CrossBorder Ready secures sessions via POST /api/auth/login with PBKDF2 SHA-256 (100,000 iterations, 16-byte random salt, constant-time FixedTimeEquals verification) and cb_jwt_ session tokens. Available seeded accounts include user@customs-ready.com, admin@crossborder.io, and broker@crossborder.io, selectable on the Login page. Logging out clears the active session token."
    ),
    # ------------------------------------------------------------
    # 2. STEP-BY-STEP USER GUIDE (STEPS 1 TO 4)
    # ------------------------------------------------------------
    (
        "Step 1 Upload & Details: Multi-Format OCR, Customs Summary, Rename & Manual Places",
        "In Step 1 (Upload & Details), drag and drop or browse any document: PNG, JPG, WEBP, BMP photos or handwritten receipts, digital/scanned PDF, Word (.docx), Excel (.xlsx), CSV, TSV, TXT, or JSON. Uploaded files appear in the document queue where they can be removed. After extraction, the Live Extracted Customs Manifest card provides two tabs: (a) Customs Summary showing Invoice Number, Exporter/Seller, Buyer/Customer, optional Rename Invoice Name pencil control (stores a friendly custom name in Reports), optional inline manual inputs for Source/Origin and Destination (marked '(Manual)' in reports whenever edited), Declared Total in native currency, and itemized Product 1, Product 2... breakdown; and (b) All Extracted Fields showing every dynamic attribute filterable by category (All, Products, Compliance, Financial, Logistics, Parties, Identification, Custom) and searchable by keyword."
    ),
    (
        "Step 2 AI Validation: Document Analysis, Score Reason & Non-Blocking Warnings",
        "In Step 2 (AI Validation), CrossBorder Ready displays 3 summary KPI cards (Readiness Score, Errors - Critical issues, Advisory / Optional Notices) plus the 'Why the score is X / 100' calculation panel showing every exact point deduction. Below that, AI Document Analysis lists every extracted product individually with its quantity, rate, and native price. Top 3 issues appear ranked highest-priority first with 'Why it matters', 'Correction Guidance', and a 'Fix' button that jumps to Step 3. Bottom controls include Download report (.txt), Recheck corrections, Review & Fix, and Proceed to Report (automatically unlocked whenever Critical Issues = 0, even if optional warnings remain)."
    ),
    (
        "Step 3 Review & Fix Workbench: Interactive Issues Table, Fixes & Invoice Preview",
        "In Step 3 (Review & Fix), 4 KPI cards at the top show Clearance readiness (with progress bar and deduction total), Critical issues, Warnings, and Checks passed, followed by a live Score Breakdown strip showing the formula and per-item point impact. Below is a 2-column workbench: Left side lists all Issues found with a severity filter dropdown (All, Critical, Warning, Passed); Right side shows the AI EXPLANATION card with 3 actions: 'Accept fix' (applies the AI recommendation immediately), 'Edit manually' (opens a modal to type verified numbers/names), and 'Ignore' (marks the notice ignored at -3 pts instead of -6 pts). Clicking Re-validate or Download correction report updates/exports CSV. The interactive Invoice preview at the bottom highlights fields matching the selected issue."
    ),
    (
        "Step 4 Report & Submit: Dossier, Score Breakdown, Audit Badges, Exports & Submission",
        "In Step 4 (Report & Submit), the Correction Report page shows: (1) Extracted Document Attributes (collapsible dynamic PaddleOCR field grid), (2) AI Compliance Analysis card showing ACE/CDS eligibility badge, Readiness after fixes score, and the exact 'Why is the score X / 100?' breakdown listing every open/ignored deduction, (3) 3 severity cards showing exact open counts and point deductions plus corrected and ignored counts, (4) Field-by-field corrections table with exact status badges (Open warning (-6 pts), Critical (-20 pts), Ignored (-3 pts), Corrected, Added, Updated, Passed), (5) AI explanations & compliance notes, and (6) Right sidebar with dynamic Before you submit checklist, optional Additional Note / Justification textarea with Suggest note button, Download PDF (jsPDF) and Download CSV buttons, and the 'Submit for customs clearance' button which saves the permanent sequential RPT-N record to SQLite and opens the Submission Confirmation modal with reference CB-2026-..."
    ),
    # ------------------------------------------------------------
    # 3. GENERATED REPORTS, SEQUENTIAL IDS, RENAME & DELETE
    # ------------------------------------------------------------
    (
        "Generated Reports Dashboard: Filtering, Slide-Over Drawer, Export & Delete",
        "The Generated Reports page displays all saved compliance reports from SQLite ordered newest first. Users can search by Report ID (e.g. RPT-1), Shipment ID, Invoice Name, Seller, or Buyer; filter by Status (All, Passed, Needs Review, Failed) and Destination; clear filters; or export everything using Export All CSV (CrossBorder_Customs_Reports.csv). Every row has 3 actions: (1) View opens the Slide-Over Report Details drawer showing Invoice information, Validation findings (Readiness, Critical, Warnings, Passed) with the exact 'Score reason' formula, Detected issues, and Audit Trail with color-coded badges; (2) Download generates a standalone PDF (or CSV from the drawer); (3) Delete opens a soft light-red confirmation modal warning 'Once deleted, you cannot get this report back' and calls DELETE /api/reports/{id}."
    ),
    (
        "Sequential Report IDs, Invoice Rename & Accurate Local Timestamps",
        "Every report submitted in Step 4 receives a monotonically increasing unique Report ID starting from RPT-1, RPT-2, RPT-3 upward via SQLite sequence lookup—never reusing numbers even when the same invoice is re-submitted. Timestamps are recorded in accurate local system date and time (YYYY-MM-DD HH:MM). Custom invoice names entered via Rename Invoice Name in Step 1 appear in the Generated Reports table and slide-over drawer."
    ),
    # ------------------------------------------------------------
    # 4. READINESS SCORE FORMULA & POINT DEDUCTION RULES
    # ------------------------------------------------------------
    (
        "Proportional Readiness Score Formula & Exact Deduction Rules",
        "Readiness Score starts at a base of 100 points and deducts: -20 points for each open Critical error, -6 points for each open Warning / Advisory notice, and -3 points for each Ignored notice, clamped to a minimum floor of 10 and maximum of 100. Passed, Corrected, Added, and Updated items deduct 0 points. For example, 0 critical errors + 3 open warnings (such as missing Seller, Buyer, and Source/Destination) + 0 ignored items gives 100 - (3 x 6) = 82 / 100. Fixing any open warning restores +6 points immediately across Step 2, Step 3, Step 4, and Reports."
    ),
    # ------------------------------------------------------------
    # 5. ACCOUNT PROFILE, HELP & DUAL CHATBOTS
    # ------------------------------------------------------------
    (
        "Account Profile Page: Personal Metrics, Company Shipper IDs & Validation Strictness",
        "The Account Profile page stores user and shipper defaults in SQLite (ShipperProfiles table) via GET/PUT /api/account/profile: Personal Info displays live cumulative stats (InvoicesChecked, ErrorsFixed, ReportsSubmitted), name, email, phone, job title, language, and timezone; Company Shipper Details stores CompanyName, BrokerAccountNumber, Address, Country, EORI Number, EIN, IEC/GST Number, Default Currency, Default Incoterms, and Default Country of Origin; Validation Preferences configures strictness (Basic, Standard, Strict), auto-validate, currency mismatch checks, Origin & Destination route checks, AI explanations toggle, and default report format (PDF or Excel)."
    ),
    (
        "HS Code Removal Policy: Why HS Code Is Not Part of CrossBorder Ready",
        "HS code validation, HS code warnings, and HS code point deductions are NOT part of CrossBorder Ready. Because most uploaded sample invoices, receipts, and job sheets do not print HS codes, CrossBorder Ready intentionally removed HS code requirements from Steps 1-4, validation rules, and score deductions so users only verify the other real document fields: Declared Value & Native Currency, Seller / Issuer, Buyer / Customer, Source & Destination, Extracted Products, Quantities, and Weight."
    ),
    (
        "Help & Support Chatbot vs Floating AI Customs Copilot",
        "CrossBorder Ready provides two AI assistants sharing the same Dual-Layer RAG + crossborder-qwen engine: (1) The Help & Support AI Assistant on the Help tab pairs live SQLite FAQs with shipment, report, and platform knowledge; (2) The Floating AI Customs Copilot stays available across all tabs to inspect the active Step 1-4 invoice, explain score breakdowns, query any saved RPT-N report, guide users through every dashboard screen, and answer general out-of-box questions in clean plain text."
    ),
    # ------------------------------------------------------------
    # 6. TECHNICAL ARCHITECTURE, ML TRAINING & DUAL-LAYER RAG
    # ------------------------------------------------------------
    (
        "CrossBorder Ready Tech Stack, C# .NET 10 Backend & API Endpoints",
        "CrossBorder Ready uses a 3-tier architecture: (1) React 18 + TypeScript + Vite + Tailwind CSS frontend on port 5173, (2) ASP.NET Core .NET 10 Minimal API backend (CrossBorderEngine.dll) on port 5000 managing SQLite WAL database (crossborder.db with Users, ShipperProfiles, ValidationReports, FaqItems), PBKDF2 authentication, compliance scoring, and live RAG enrichment, and (3) Python FastAPI AI/OCR service (v2.2.0) on port 8000 running Two-Pass Spatial RapidOCR, scikit-learn Clearance Risk ML, TF-IDF RAG, and Ollama crossborder-qwen on GPU."
    ),
    (
        "Machine Learning Risk Model, Dual-Layer RAG & Custom LLM",
        "AI capabilities combine 3 main layers: (1) Two-Pass Spatial RapidOCR (original + 2x CLAHE upscaled pass with spatial box deduplication, table row clustering, currency repair, PyMuPDF, python-docx, and openpyxl); (2) Clearance Risk Predictor (140-tree GradientBoostingClassifier over 11 engineered features seeded from 15,000 real dataset.csv rows, 5-fold CV accuracy 0.9755); and (3) Dual-Layer RAG (Static TF-IDF Knowledge Retriever + Real-Time SQLite Report/Profile/FAQ RAG) feeding Ollama custom model crossborder-qwen (built from qwen2.5:1.5b via Modelfile.crossborder). HS code checks are intentionally excluded from active validation."
    ),
    (
        "Multi-Product Extraction, Native Currency & Zero-Assumption Policy",
        "CrossBorder Ready never invents fake seller names, buyer names, or assumed countries like USA or India when absent from a document. Multi-item invoices and handwritten receipts extract Product 1, Product 2, Product 3... with per-item quantities, rates, and amounts in the exact native currency detected (INR ₹, GBP £, EUR €, USD $, JPY ¥, CNY ¥, CAD CA$, AUD A$, SGD S$) without forcing USD. Missing optional fields are logged clearly as advisory notices."
    ),
    (
        "Live Reports Lookup & Audit Trail Analysis in Chatbots",
        "When asked about saved reports, report names, recent fixes, open warnings, or a specific invoice by RPT-N ID or filename, AiChatService in .NET fetches ValidationReports (including AuditRecordsJson and DetectedIssuesJson) directly from crossborder.db, normalizes queries (e.g., RPT 5 -> rpt-5), and scopes the exact target report(s) into crossborder-qwen so it reports true fixed vs open issues and score math."
    ),
    # ------------------------------------------------------------
    # 7. INTERNATIONAL CUSTOMS & TRADE DOMAIN KNOWLEDGE
    # ------------------------------------------------------------
    (
        "External Trade Term: Harmonized System (HS) Code (Not Enforced in This Project)",
        "Note: CrossBorder Ready does NOT enforce or include HS code checks in its validation workflow. In general global customs trade outside this app, an HS code is a 6-digit commodity number governed by the World Customs Organization (WCO) with optional national extensions (such as 8-digit ITC-HS in India or 10-digit HTSUS in the USA)."
    ),
    (
        "Exporter / Seller and Importer / Consignee Party Identification",
        "Under 19 CFR 141.86 (US CBP) and EU/UK Union Customs Code Article 145, international commercial invoices must state the verified legal name and address of both the Seller/Exporter and Buyer/Consignee (Importer of Record), along with tax/customs IDs such as EORI (UK/EU), EIN/IRS (USA), or IEC/GSTIN (India). On domestic receipts or job sheets where a party is absent, CrossBorder Ready records it as an optional advisory notice."
    ),
    (
        "WTO Customs Valuation Agreement (Article VII) & Landed Cost",
        "Customs duties are calculated ad valorem on Transaction Value (price actually paid or payable for goods sold for export) per WTO Article VII. Landed cost typically includes Product Value (FOB) + International Freight + Cargo Insurance = CIF Value, plus Import Duty (% of customs value by HS code) + Customs Processing/Brokerage Fees + Import VAT/GST (calculated on CIF + Duty). Invoices should state unit price, quantity, subtotal, tax/GST, total value, and valid 3-letter ISO currency."
    ),
    (
        "Cargo Weight, Net vs Gross Weight, and SOLAS VGM Compliance",
        "SOLAS (Safety of Life at Sea) and air freight rules require Verified Gross Mass (VGM). Commercial invoices often state Net Weight (goods only) while carrier manifests record Gross Weight (goods + pallets, cartons, packaging). If gross weight exceeds net weight due to packaging tare, brokers add an Exception Justification Note in Step 4."
    ),
    (
        "Incoterms 2020 (EXW, FCA, FOB, CIF, DAP, DDP)",
        "Incoterms 2020 define seller vs buyer cost, risk transfer, and customs responsibility: EXW (buyer handles all pickup, export, freight, and import), FCA (seller clears export and hands to carrier), FOB (seller clears export and loads onto vessel at origin port; risk transfers on board), CIF (seller pays cost, insurance, and freight to destination port; buyer clears import & pays duties), DAP (seller delivers ready for unloading at destination; buyer clears import & pays duty/tax), DDP (seller bears maximum obligation including destination import clearance, duties, and VAT/GST)."
    ),
    (
        "Shipping Documents: Commercial Invoice vs Packing List vs Bill of Lading vs Air Waybill vs Certificate of Origin",
        "Key international trade documents serve distinct purposes: (1) Commercial Invoice proves sale price, currency, parties, and terms for duty valuation; (2) Packing List details item counts, carton weights, Net/Gross weight, and dimensions; (3) Bill of Lading (B/L) is the ocean freight contract of carriage and negotiable document of title; (4) Air Waybill (AWB) is the non-negotiable air cargo receipt/contract; (5) Certificate of Origin (COO / EUR.1 / Form A) proves where goods were manufactured to claim preferential FTA duty rates."
    ),
    (
        "Dangerous Goods, Lithium-Ion Batteries (UN3480 / UN3481) & Chemicals",
        "Lithium-ion batteries (HS 8507.60) and hazardous chemicals require a UN38.3 Test Summary, Safety Data Sheet (SDS/MSDS), and IATA/IMDG Dangerous Goods Declaration (DGD). Standalone lithium-ion batteries ship under UN3480 (Class 9, often <= 30% state of charge by air); batteries packed with or inside equipment ship under UN3481."
    ),
    (
        "US CBP Entry (ACE, Formal Entry > $2,500, Section 321, FDA / FCC)",
        "US imports clear via CBP ACE: commercial shipments valued over $2,500 USD generally require Formal Entry with a continuous or single-entry customs bond. Food, cosmetics, and medical devices (Chapters 21, 30, 33, 90) require FDA Prior Notice or device registration; wireless/RF electronics (HS 8517, 8525) require FCC compliance; textiles require Manufacturer Identification Code (MID)."
    ),
    (
        "UK / EU Customs (CDS, EORI, EUR.1, CBAM, CE/UKCA)",
        "UK (CDS) and EU customs require an EORI number (e.g., GB... or DE...). Preferential origin certificates (EUR.1 or REX Statement on Origin) lower duties under FTAs. Iron, steel, aluminum, cement, hydrogen, and fertilizers (Chapters 72, 73, 76) entering the EU trigger CBAM carbon emissions reporting. Machinery and electronics require CE (EU) or UKCA (UK) conformity."
    ),
    (
        "India Customs (ICEGATE, IEC, AD Code, GSTIN, LUT, RoDTEP)",
        "Indian exports and imports clear through ICEGATE requiring an Importer Exporter Code (IEC), bank Authorized Dealer (AD) Code registered at the port, Shipping Bill or Bill of Entry, Commercial Invoice with GSTIN/LUT details, and Packing List. Exporters claim duty remission under RoDTEP and can export zero-rated under GST Letter of Undertaking (LUT)."
    ),
]


class CustomsKnowledgeRetriever:
    def __init__(self):
        self.titles = [t for t, _ in KNOWLEDGE_DOCS]
        self.texts = [f"{t}: {body}" for t, body in KNOWLEDGE_DOCS]
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        self.matrix = self.vectorizer.fit_transform(self.texts)

    def retrieve(self, query: str, top_k: int = 5) -> List[Tuple[str, float]]:
        if not query or not query.strip():
            return []
        q_vec = self.vectorizer.transform([query])
        sims = cosine_similarity(q_vec, self.matrix).flatten()
        ranked = sims.argsort()[::-1][:top_k]
        results = []
        for idx in ranked:
            score = float(sims[idx])
            if score > 0.035:
                results.append((self.texts[idx], score))
        return results
