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
        "CrossBorder Ready Dashboard Navigation Bar & Role-Based Views",
        "For regular operational users (Customs Shipper Lead and Licensed Customs Broker), CrossBorder Ready has 4 top-navigation tabs: (1) Shipments (the interactive 4-step workflow: Step 1 Upload & Details, Step 2 AI Validation, Step 3 Review & Fix, Step 4 Report & Submit), (2) Reports (shows ONLY the logged-in user's own active reports with search, filters, checkboxes, Select, Delete (N) bulk delete, Export PDF (N) combined PDF, Export All combined PDF, slide-over View drawer, PDF download, and single Delete), (3) Help (searchable SQLite FAQ center and CrossBorder AI Assistant), and (4) Account (Personal Info where Email is locked + admin-verified read-only Company & Shipper Details). For Admin Officer (admin@crossborder.io), Shipments and Help tabs are removed: Admin lands directly on the Admin Reports Oversight Dashboard showing all submitters and Active vs Deleted-by-User records. A persistent Floating AI Customs Copilot stays available across pages."
    ),
    (
        "Strict 4-Step Gated Pipeline & Navigation Rules",
        "The Shipments workflow enforces a strict sequential 4-step pipeline in the top Stepper: Step 1 Upload & Details -> Step 2 AI Validation -> Step 3 Review & Fix -> Step 4 Report & Submit. Steps 2, 3, and 4 remain locked until a single document has been uploaded and extracted in Step 1. Every navigation change automatically scrolls cleanly to the top of the page. Clicking Start Another Shipment Check resets the workflow back to Step 1 for a fresh invoice."
    ),
    (
        "Login, Authentication & Dual-Database Accounts",
        "CrossBorder Ready secures restricted-access sign-in via POST /api/auth/login with PBKDF2 HMAC-SHA256 (100,000 iterations, 16-byte random salt, constant-time FixedTimeEquals verification). Operational accounts (user@customs-ready.com and broker@crossborder.io) live in crossborder_users.db, while the Admin Officer account (admin@crossborder.io) lives separately in crossborder_admin.db. Logging out clears the active session token."
    ),
    # ------------------------------------------------------------
    # 2. STEP-BY-STEP USER GUIDE (STEPS 1 TO 4)
    # ------------------------------------------------------------
    (
        "Step 1 Upload & Details: Single-File Upload, Preview, Customs Summary & Manual Places",
        "In Step 1 (Upload & Details), drag and drop or browse one document at a time (JPG, PNG, WEBP, Handwritten Notes, DOCX, XLSX, CSV, TXT, or JSON); uploading another file replaces the current file cleanly. Clicking any uploaded file opens an inline Uploaded Document Preview modal. After extraction, the Live Extracted Customs Manifest card provides two tabs: (a) Customs Summary showing Invoice Number, Exporter/Seller, Buyer/Customer, optional Rename Invoice Name pencil control, optional inline manual inputs for Source/Origin and Destination (marked '(Manual)' in reports whenever edited), Declared Total in native currency, and itemized Product 1, Product 2... breakdown; and (b) All Extracted Fields filterable by category and searchable by keyword."
    ),
    (
        "Step 2 AI Validation: Document Analysis, Score Reason & Non-Blocking Warnings",
        "In Step 2 (AI Validation), CrossBorder Ready displays 3 summary KPI cards (Readiness Score, Errors - Critical issues, Advisory / Optional Notices) plus the 'Why the score is X / 100' calculation panel showing every exact point deduction. Below that, AI Document Analysis lists every extracted product individually with its quantity, rate, and native price. Top 3 issues appear ranked highest-priority first with 'Why it matters', 'Correction Guidance', and a 'Fix' button that jumps to Step 3. Bottom controls include Download report (.txt), Recheck corrections, Review & Fix, and Proceed to Report (automatically unlocked whenever Critical Issues = 0, even if optional warnings remain)."
    ),
    (
        "Step 3 Review & Fix Workbench: Interactive Issues Table, Fixes & Invoice Preview",
        "In Step 3 (Review & Fix), 4 KPI cards at the top show Clearance readiness (with progress bar and deduction total), Critical issues, Warnings, and Checks passed, followed by a live Score Breakdown strip showing the formula and per-item point impact. Below is a 2-column workbench: Left side lists all Issues found with a severity filter dropdown (All, Critical, Warning, Passed); Right side shows the AI EXPLANATION card with 3 actions: 'Accept fix' (applies the AI recommendation immediately), 'Edit manually' (opens a modal to type verified numbers/names), and 'Ignore' (marks the notice ignored at -3 pts instead of -6 pts). The interactive Invoice preview at the bottom highlights fields matching the selected issue."
    ),
    (
        "Step 4 Report & Submit: Dossier, Score Breakdown, Audit Badges, PDF Download & Single-Submit Lock",
        "In Step 4 (Report & Submit), the Correction Report page shows: (1) Extracted Document Attributes, (2) AI Compliance Analysis card showing ACE/CDS eligibility badge, Readiness after fixes score, and the exact 'Why is the score X / 100?' breakdown listing every open/ignored deduction, (3) 3 severity cards showing exact open counts and point deductions plus corrected and ignored counts, (4) Field-by-field corrections table with exact status badges (Open warning (-6 pts), Critical (-20 pts), Ignored (-3 pts), Corrected, Added, Updated, Passed), (5) AI explanations & compliance notes, and (6) Right sidebar with dynamic Before you submit checklist, optional Additional Note / Justification textarea with Suggest note button, Download PDF button (jsPDF), and 'Submit for customs clearance'. Once submitted, a unique sequential RPT-N record is stored in both SQLite databases and the submit button locks permanently to prevent duplicate filing."
    ),
    # ------------------------------------------------------------
    # 3. GENERATED REPORTS, COMBINED PDF EXPORT & DUAL-DB DELETE
    # ------------------------------------------------------------
    (
        "Generated Reports & Admin Oversight Dashboard: Multi-Select Delete, Combined PDF & Dual-DB Isolation",
        "The Reports page is strictly role-isolated: regular users see only their own active reports (crossborder_users.db), whereas Admin Officer sees all reports across all submitters with Submitted By attribution and Active vs Deleted-by-User lifecycle badges (crossborder_admin.db). Row checkboxes and the Select button reveal Delete (N) right before Export PDF (N), while Export All stays always open; both Export PDF (N) and Export All combine selected or all reports into one single multi-page PDF. When a user deletes a report, it is removed from their dashboard and crossborder_users.db while remaining archived in Admin's dashboard marked 'Deleted by <UserName>'; only Admin deletion permanently removes a report from both databases."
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
        "Account Profile Page: Editable Personal Info, Locked Email & Admin-Verified Company Record",
        "In Account Profile, changes made in Personal Info only apply to the profile header and SQLite after clicking Save Changes (PUT /api/account/profile), while Email is locked uneditable for every credential. For Customs Shipper Lead and Licensed Customs Broker, Company & Shipper Details (CompanyName, BrokerAccountNumber, EORI, EIN, IEC/GST, Default Currency, Incoterms, Country of Origin) are strictly read-only because they are verified by an administrator during credential issuance. For Admin Officer, Phone number, Company & Shipper Details, Validation Preferences, and Security are removed."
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
        "CrossBorder Ready Tech Stack, C# .NET 10 Backend & Dual-Database Design",
        "CrossBorder Ready uses a 3-tier architecture: (1) React 18 + TypeScript + Vite + Tailwind CSS + jsPDF frontend on port 5173, (2) ASP.NET Core .NET 10 Minimal API backend (CrossBorderEngine) on port 5000 managing two separate SQLite WAL databases (crossborder_users.db for 2 user accounts, read-only ShipperProfiles, active user reports, and FAQs; crossborder_admin.db for 1 Admin account and the master AdminReports archive), PBKDF2 authentication, compliance scoring, and live RAG enrichment, and (3) Python FastAPI AI/OCR service (v2.2.0) on port 8000 running Two-Pass Spatial RapidOCR, scikit-learn Clearance Risk ML, TF-IDF RAG, and Ollama crossborder-qwen."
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
