"""
Domain RAG Knowledge Base for Autonomous Customs Copilot & Helpline
-------------------------------------------------------------------
Uses scikit-learn TF-IDF cosine similarity to retrieve verified customs
regulations, trade corridor rules, tariff notes, and CrossBorder Ready
platform guidance for any arbitrary user question before calling crossborder-qwen.
"""

from typing import List, Tuple
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

KNOWLEDGE_DOCS = [
    (
        "WCO Harmonized System (HS) Code Classification",
        "An HS (Harmonized System) code is a 6-digit international commodity number governed by the World Customs Organization (WCO). Digits 1-2 represent the Chapter (e.g., 84 Machinery, 85 Electrical/Electronics, 87 Automotive, 90 Medical/Optical, 52 Cotton, 42 Leather, 30 Pharma), Digits 3-4 are the Heading, and Digits 5-6 are the Subheading. National customs schedules add 2-4 more digits (US HTSUS 10-digit, EU CN 8-digit, India ITC-HS 8-digit). Missing or incorrect HS codes block electronic entry (ACE / CDS / ICEGATE)."
    ),
    (
        "Exporter / Seller and Importer / Consignee Party Identification",
        "Under 19 CFR 141.86 (US CBP) and EU/UK Union Customs Code Article 145, commercial invoices must state the verified legal name and address of both the Seller/Exporter and Buyer/Consignee (Importer of Record), along with tax/customs IDs such as EORI (UK/EU), EIN/IRS (USA), or IEC/GST (India). CrossBorder Ready never invents placeholder company names; if missing from the uploaded file, Qwen flags it as a Critical Blocker in Step 3."
    ),
    (
        "WTO Customs Valuation Agreement (Article VII) & Declared Value",
        "Customs duties are calculated ad valorem on the actual Transaction Value (price actually paid or payable for the goods when sold for export), per WTO Article VII. Invoices must declare total amount > 0, valid 3-letter ISO currency code (USD, EUR, GBP, CAD, INR, JPY), and unit price x quantity consistency. Assists, tooling, royalties, and CIF freight/insurance may be dutiable depending on Incoterms and destination jurisdiction."
    ),
    (
        "Cargo Weight, Net vs Gross Weight, and SOLAS VGM Compliance",
        "SOLAS (Safety of Life at Sea) and air carrier security rules require Verified Gross Mass (VGM) for every shipment. Commercial invoices often show Net Weight (merchandise only) while carrier manifests record Gross Weight (including pallets, crates, and packaging). If gross weight exceeds net weight due to packaging tare, document a Packaging Tare Exception Note in Step 4 so customs audits accept the variance without holding cargo."
    ),
    (
        "Incoterms 2020 (EXW, FOB, CIF, DAP, DDP)",
        "Incoterms 2020 govern cost, risk, and customs responsibility: EXW (buyer handles all export/import), FOB (seller clears export and loads vessel; risk passes on board), CIF (seller pays cost, insurance, freight to destination port; buyer clears import), DAP (seller delivers to named destination; buyer pays import duty/taxes), DDP (seller bears maximum responsibility including import customs clearance, duties, and VAT/GST)."
    ),
    (
        "Dangerous Goods, Lithium-Ion Batteries (UN3480 / UN3481) & Chemicals",
        "Lithium-ion batteries (HS 8507.60) and hazardous chemicals require UN38.3 Test Summary, MSDS/SDS (Material Safety Data Sheet), and potentially an IATA/IMDG Dangerous Goods Declaration (DGD). Standalone lithium-ion cells/batteries are UN3480 (Class 9); packed with/in equipment are UN3481. Air freight often restricts state-of-charge to <= 30% for UN3480."
    ),
    (
        "US CBP Formal Entry ($2,500), Section 321, and FDA / FCC Controls",
        "Shipments entering the USA via CBP ACE: goods over $2,500 USD generally require Formal Entry with a customs bond. Medical devices/food/cosmetics (Chapters 21, 30, 33, 90) require US FDA Prior Notice or medical device listing (510k). Radio/wireless electronics (HS 8517, 8525) may require FCC declaration. Textiles/apparel require manufacturer identification (MID)."
    ),
    (
        "UK / EU Customs (CDS, EORI, EUR.1, CBAM, CE Marking)",
        "Shipments entering the UK (CDS) or EU require an EORI number (e.g. GB... or DE...). Preferential origin certificates like EUR.1 or REX Statement on Origin reduce duty under Free Trade Agreements. Industrial iron, steel, aluminum, and fertilizers (Chapters 72, 73, 76) entering the EU may be subject to CBAM (Carbon Border Adjustment Mechanism) reporting. Electronics and machinery require CE/UKCA conformity."
    ),
    (
        "India Customs (ICEGATE, IEC, AD Code, GST LUT, RoDTEP)",
        "Exports/imports in India clear through ICEGATE using an Importer Exporter Code (IEC), Authorized Dealer (AD) Code registered at the port, Shipping Bill / Bill of Entry, Commercial Invoice, and Packing List. GST exports can proceed under LUT (Letter of Undertaking) without IGST payment."
    ),
    (
        "Supported Document Formats & Dynamic Schema-less PaddleOCR Ingestion",
        "CrossBorder Ready ingests ANY commercial document format without rigid templates: PDF (digital or scanned), smartphone photos and handwritten slips (JPG, PNG, WEBP, BMP), Word (.docx), Excel (.xlsx), CSV, TSV, TXT, and JSON. Step 1 extracts every key-value pair dynamically (even 50+ columns) into Structured Attributes and Tabular Line Items."
    ),
    (
        "How to Fix Flagged Discrepancies & 1-Click AI Fixes (Step 3)",
        "In Step 3 (Review & Fix Workbench), click any flagged Critical or Warning issue or click its bounding box on the interactive document viewer. Click 'Accept fix' to apply the AI-recommended correction (such as WCO HS classification) immediately, click 'Edit manually' to enter verified supplier figures, or click 'Ignore' with a documented exception note. Readiness Score updates in real time."
    ),
    (
        "Certification Dossier, Audit Trail, PDF/CSV Export & SQLite Persistence (Step 4)",
        "Step 4 generates a 4-stage Customs Certification Dossier containing: (1) All dynamically extracted attributes, (2) AI compliance eligibility status and score, (3) Field-by-field audit trail (original vs corrected), and (4) Statutory legal justifications. Clicking 'Submit for customs clearance' saves the permanent report to SQLite (crossborder.db) with local system date & time and unlocks PDF/CSV download."
    ),
    (
        "Account Profile, Security, PBKDF2 Authentication & SQLite Database",
        "Account settings store real user and shipper details (EORI, EIN, IEC/GST, Broker Account, default Incoterms, validation strictness) in SQLite WAL mode. User passwords use PBKDF2 SHA-256 with 100,000 iterations, 128-bit salts, and constant-time comparison. Session tokens use the cb_jwt_ prefix."
    ),
    (
        "CrossBorder Ready Architecture, Tech Stack & API Endpoints",
        "CrossBorder Ready runs on three coordinated tiers: (1) React 18 + Vite + TypeScript + Tailwind CSS frontend (port 5173), (2) .NET 10 Minimal API backend (CrossBorderEngine.dll, port 5000) managing SQLite crossborder.db tables (Users, ShipperProfiles, ValidationReports, FaqItems), compliance checks, sequential report persistence, and live RAG enrichment, and (3) Python FastAPI AI/OCR microservice (port 8000) running Two-Pass Spatial RapidOCR/PaddleOCR, scikit-learn ML WCO HS Classifier & Risk predictor, TF-IDF RAG retriever, and Ollama crossborder-qwen LLM on GPU."
    ),
    (
        "Sequential Report IDs, Invoice Rename & Soft-Red Delete Confirmation",
        "Generated Reports in CrossBorder Ready are assigned unique sequential Report IDs starting from RPT-1, RPT-2, RPT-3 upward, guaranteed unique even when the same invoice is submitted multiple times. In Step 1 Customs Summary, uploaders can optionally click Rename Invoice Name to give a friendly name stored with the report. In the Generated Reports view, users can inspect reports in a Slide-Over Drawer (Readiness, Critical, Warnings, Passed, Detected Issues, Audit Trail), export PDF or CrossBorder_Customs_Reports.csv, or delete a report via a soft light-red confirmation dialog (DELETE /api/reports/{id})."
    ),
    (
        "Proportional Readiness Score & Non-Blocking Warnings Philosophy",
        "CrossBorder Ready never enforces rigid mandatory templates for diverse customs invoices. Readiness Score starts at 100 and deducts -20 per open Critical issue, -6 per open Warning/Advisory notice, and -3 per Ignored notice (clamped 10-100), synchronized identically across Python AI, .NET API, Step 2, Step 3, Submission Modal, and Reports. Whenever Critical Issues = 0, Step 2 Proceed to Report and Step 4 Submit are enabled automatically; any unfixed warnings are logged transparently inside the report."
    ),
    (
        "Multi-Product Extraction, Native Currency & Optional Manual Places (Step 1)",
        "Two-Pass Spatial OCR preserves horizontal table alignment so multi-item invoices extract Product 1, Product 2, Product 3... with individual quantities, rates, and amounts in the exact native currency written on the document (INR / ₹, GBP / £, EUR / €, USD / $, JPY / ¥) without forcing USD. If Source/Origin or Destination is missing from an invoice, CrossBorder Ready never guesses India/USA/Germany; instead Step 1 provides optional inline manual fields tagged (Manual) in reports and AI notes."
    ),
    (
        "Live Reports Lookup & Audit Trail Analysis in Copilot AI",
        "Whenever you ask the AI Copilot or Help & Support Chatbot about reports, report names, recent fixes, warnings, or any specific invoice by name or RPT-ID, the .NET backend (AiChatService) injects all saved SQLite ValidationReports rows, AuditRecordsJson (Fixed/Corrected, Updated, Ignored, and Open Warnings), ShipperProfiles, and FaqItems directly into the prompt so crossborder-qwen answers accurately from live stored records."
    ),
]


class CustomsKnowledgeRetriever:
    def __init__(self):
        self.titles = [t for t, _ in KNOWLEDGE_DOCS]
        self.texts = [f"{t}: {body}" for t, body in KNOWLEDGE_DOCS]
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        self.matrix = self.vectorizer.fit_transform(self.texts)

    def retrieve(self, query: str, top_k: int = 3) -> List[Tuple[str, float]]:
        if not query or not query.strip():
            return []
        q_vec = self.vectorizer.transform([query])
        sims = cosine_similarity(q_vec, self.matrix).flatten()
        ranked = sims.argsort()[::-1][:top_k]
        results = []
        for idx in ranked:
            score = float(sims[idx])
            if score > 0.04:
                results.append((self.texts[idx], score))
        return results
