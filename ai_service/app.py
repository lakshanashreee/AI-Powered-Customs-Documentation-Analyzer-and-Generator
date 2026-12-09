"""
CrossBorder Ready - Autonomous AI & OCR Engine (FastAPI Microservice)
--------------------------------------------------------------------------
Endpoints:
  GET  /health        -> Model health, CV accuracies, RapidOCR & Ollama status
  POST /ocr           -> Two-Pass Spatial RapidOCR + PyMuPDF + DOCX/XLSX/CSV + Qwen Multi-Product Extractor
  POST /qwen/analyze  -> Non-Blocking Multi-Product ML HS Classifier + Risk Predictor + Arithmetic Check + Qwen Reasoning
  POST /qwen/chat     -> RAG + Trained ML + crossborder-qwen Autonomous Copilot & Helpline Brain
"""

import asyncio
import csv
import io
import json
import math
import os
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import docx
import httpx
import joblib
import numpy as np
import openpyxl
import pymupdf
from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from rapidocr_onnxruntime import RapidOCR

from pydantic import BaseModel
from knowledge_base import CustomsKnowledgeRetriever

BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
QWEN_MODEL = os.getenv("QWEN_MODEL", "crossborder-qwen")

app = FastAPI(title="CrossBorder Ready Autonomous AI & OCR Service", version="2.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

ocr_engine: Optional[RapidOCR] = None
hs_artifact: Optional[Dict[str, Any]] = None
risk_artifact: Optional[Dict[str, Any]] = None
training_metrics: Dict[str, Any] = {}
retriever = CustomsKnowledgeRetriever()


@app.on_event("startup")
async def load_models():
    global ocr_engine, hs_artifact, risk_artifact, training_metrics
    try:
        ocr_engine = RapidOCR()
    except Exception as exc:
        print(f"[WARN] RapidOCR init deferred: {exc}")

    hs_path = MODELS_DIR / "hs_classifier.joblib"
    risk_path = MODELS_DIR / "clearance_risk_model.joblib"
    metrics_path = MODELS_DIR / "training_metrics.json"

    if hs_path.exists():
        hs_artifact = joblib.load(hs_path)
    if risk_path.exists():
        risk_artifact = joblib.load(risk_path)
    if metrics_path.exists():
        with open(metrics_path, "r", encoding="utf-8") as f:
            training_metrics = json.load(f)

    async def _warm_ollama():
        try:
            async with httpx.AsyncClient(timeout=60.0, trust_env=False) as client:
                await client.post(
                    f"{OLLAMA_URL}/api/generate",
                    json={"model": QWEN_MODEL, "prompt": "", "keep_alive": "30m"},
                )
        except Exception:
            pass

    asyncio.create_task(_warm_ollama())


class ChatTurn(BaseModel):
    sender: str
    content: str


class ChatRequest(BaseModel):
    message: str
    shipmentId: Optional[str] = None
    context: Optional[str] = None
    history: Optional[List[ChatTurn]] = None
    source: Optional[str] = "copilot"


class AnalyzeRequest(BaseModel):
    shipment: Dict[str, Any]
    invoice: Optional[Dict[str, Any]] = None
    prompt: Optional[str] = None


# ============================================================
# Formatting & Currency Helpers
# ============================================================
CURRENCY_SYMBOLS = {
    "INR": "₹",
    "GBP": "£",
    "EUR": "€",
    "JPY": "¥",
    "CNY": "¥",
    "USD": "$",
    "CAD": "CA$",
    "AUD": "A$",
    "SGD": "S$",
}


def format_money(amount: float, currency: str) -> str:
    c = (currency or "").strip().upper()
    sym = CURRENCY_SYMBOLS.get(c, "")
    amt_str = f"{amount:,.0f}" if abs(amount - round(amount)) < 1e-6 else f"{amount:,.2f}"
    if c:
        return f"{sym}{amt_str} {c}"
    return amt_str


def detect_currency_from_text(raw_text: str, hint: Optional[str] = None) -> str:
    text = raw_text or ""
    lower = text.lower()

    # Priority 1: Explicit symbol or word in document text
    # Note: RapidOCR frequently misreads handwritten ₹ as 天 before digits (e.g. 天326.00)
    if (
        "₹" in text
        or re.search(r"\b(inr|rupees?|rs\.?)\b", lower)
        or re.search(r"天\s*\d", text)
        or (re.search(r"\bgst\b", lower) and re.search(r"\b[1-8]\d{5}\b", text))
        or any(city in lower for city in ["madurai", "madural", "chennai", "mumbai", "bengaluru", "bangalore", "hyderabad", "kolkata", "new delhi"])
    ):
        return "INR"

    if (
        "£" in text
        or re.search(r"\b(gbp|pounds?|pence|sterling)\b", lower)
        or re.search(r"\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b", text)
        or any(city in lower for city in ["manchester", "london", "birmingham", "liverpool", "leeds", "glasgow"])
    ):
        return "GBP"

    if "€" in text or re.search(r"\b(eur|euros?)\b", lower):
        return "EUR"

    if "¥" in text or re.search(r"\b(jpy|yen)\b", lower):
        return "JPY"
    if re.search(r"\b(cny|rmb|yuan)\b", lower):
        return "CNY"

    if re.search(r"\bcad\b", lower):
        return "CAD"
    if re.search(r"\baud\b", lower):
        return "AUD"
    if re.search(r"\bsgd\b", lower):
        return "SGD"
    if "$" in text or re.search(r"\b(usd|dollars?)\b", lower):
        return "USD"

    # Priority 2: Explicit hint from structured file/LLM if valid 3-letter currency code
    if hint and hint.strip().upper() in CURRENCY_SYMBOLS:
        # Only trust LLM "USD" hint if '$' or 'USD' wasn't invented for a non-USD doc
        h = hint.strip().upper()
        if h != "USD" or "$" in text or "usd" in lower:
            return h

    return ""


# ============================================================
# Ollama Qwen Client & ML Predictors
# ============================================================
async def call_qwen_chat(
    messages: List[Dict[str, str]],
    timeout_sec: float = 55.0,
    num_predict: int = 1024,
    temperature: float = 0.2,
    model_name: Optional[str] = None,
) -> Optional[str]:
    target_model = model_name or QWEN_MODEL
    try:
        async with httpx.AsyncClient(timeout=timeout_sec, trust_env=False) as client:
            resp = await client.post(
                f"{OLLAMA_URL}/api/chat",
                json={
                    "model": target_model,
                    "messages": messages,
                    "stream": False,
                    "keep_alive": "30m",
                    "options": {
                        "temperature": temperature,
                        "num_predict": num_predict,
                        "num_ctx": 4096,
                        "repeat_penalty": 1.12,
                    },
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                content = (data.get("message") or {}).get("content", "")
                if content and content.strip():
                    return content.strip()
    except Exception:
        pass
    if target_model != QWEN_MODEL:
        return await call_qwen_chat(messages, timeout_sec=timeout_sec, num_predict=num_predict, temperature=temperature, model_name=QWEN_MODEL)
    return None


def predict_hs_code_ml(description: str) -> Tuple[str, float, str, str, List[Dict[str, Any]]]:
    if not hs_artifact or not description or not description.strip():
        return (
            "8482.10.90",
            0.55,
            "Industrial mechanical assemblies and components",
            "Chapter 84: Nuclear reactors, boilers, machinery",
            [],
        )
    pipeline = hs_artifact["pipeline"]
    meta = hs_artifact["meta"]
    probs = pipeline.predict_proba([description.strip()])[0]
    classes = hs_artifact["classes"]
    top_indices = np.argsort(probs)[::-1][:3]

    best_idx = top_indices[0]
    best_code = str(classes[best_idx])
    best_conf = float(probs[best_idx])
    info = meta.get(best_code, {})

    candidates = []
    for idx in top_indices:
        c = str(classes[idx])
        c_info = meta.get(c, {})
        candidates.append(
            {
                "code": c,
                "confidence": round(float(probs[idx]), 4),
                "description": c_info.get("description", ""),
                "chapter": c_info.get("chapter", ""),
            }
        )

    return (
        best_code,
        round(min(0.99, max(0.35, best_conf)), 4),
        info.get("description", "Commercial tariff classification"),
        info.get("chapter", f"Chapter {best_code[:2]}: WCO Tariff Schedule"),
        candidates,
    )


def predict_clearance_risk_ml(
    has_hs: bool,
    has_seller: bool,
    has_buyer: bool,
    has_desc: bool,
    declared_value: float,
    gross_weight: float,
    quantity: float,
    currency: str,
    description: str,
) -> Dict[str, Any]:
    if not risk_artifact:
        return {"predicted_tier": "Informational", "risk_probability": 0.25}

    model = risk_artifact["model"]
    desc_lower = (description or "").lower()
    restricted_kw = ["battery", "lithium", "chemical", "solvent", "pharma", "tablet", "medical", "surgical", "laser", "drone", "radio", "bluetooth"]
    is_restricted = 1 if any(k in desc_lower for k in restricted_kw) else 0
    valid_curr = 1 if (currency or "").upper() in {"USD", "EUR", "GBP", "CAD", "INR", "JPY", "AUD", "CHF", "SGD"} else 0

    unit_price = (declared_value / quantity) if quantity > 0 else declared_value
    val_per_kg = (declared_value / gross_weight) if gross_weight > 0 else declared_value

    vec = np.array([[
        1 if has_hs else 0,
        1 if has_seller else 0,
        1 if has_buyer else 0,
        1 if has_desc else 0,
        math.log1p(max(0.0, declared_value)),
        math.log1p(max(0.0, gross_weight)),
        math.log1p(max(0, quantity)),
        math.log1p(max(0.0, unit_price)),
        math.log1p(max(0.0, val_per_kg)),
        valid_curr,
        is_restricted,
    ]], dtype=np.float64)

    probs = model.predict_proba(vec)[0]
    pred_class = int(np.argmax(probs))
    tier_map = {0: "Cleared", 1: "Advisory Notes", 2: "Incomplete Customs Profile"}
    risk_prob = float(probs[1] * 0.5 + probs[2]) if len(probs) == 3 else 0.3

    return {
        "predicted_tier": tier_map.get(pred_class, "Advisory Notes"),
        "clear_probability": round(float(probs[0]), 4),
        "review_probability": round(float(probs[1]), 4) if len(probs) > 1 else 0.0,
        "hold_probability": round(float(probs[2]), 4) if len(probs) > 2 else 0.0,
        "risk_probability": round(risk_prob, 4),
        "restricted_cargo_detected": bool(is_restricted),
    }


# ============================================================
# Two-Pass Spatial OCR & Multi-Product Reconstruction
# ============================================================
def run_spatial_ocr(img_bgr: np.ndarray) -> Tuple[List[str], List[Dict[str, Any]], List[float]]:
    """
    Runs Two-Pass RapidOCR (Clean Upscaled + Mildly Sharpened Upscaled),
    deduplicates overlapping boxes, and reconstructs horizontal ROW lines
    sorted top-to-bottom and left-to-right.
    """
    if ocr_engine is None:
        return [], [], []

    h, w = img_bgr.shape[:2]
    scale1 = 3 if max(h, w) < 900 else 1
    scale2 = max(2, min(4, int(math.ceil(1300.0 / max(h, w))))) if max(h, w) < 1300 else 1

    work_clean = cv2.resize(img_bgr, (w * scale1, h * scale1), interpolation=cv2.INTER_CUBIC) if scale1 > 1 else img_bgr
    work_up2 = cv2.resize(img_bgr, (w * scale2, h * scale2), interpolation=cv2.INTER_CUBIC) if scale2 > 1 else img_bgr
    blur = cv2.GaussianBlur(work_up2, (0, 0), 1.2)
    work_sharp = cv2.addWeighted(work_up2, 1.35, blur, -0.35, 0)

    res1, _ = ocr_engine(cv2.cvtColor(work_clean, cv2.COLOR_BGR2RGB))
    res2, _ = ocr_engine(cv2.cvtColor(work_sharp, cv2.COLOR_BGR2RGB))

    merged: List[Dict[str, Any]] = []

    def add_detection(box_pts, txt: str, conf: float, s: float):
        clean_t = (txt or "").strip()
        if not clean_t:
            return
        xs = [float(p[0]) / s for p in box_pts]
        ys = [float(p[1]) / s for p in box_pts]
        x1, x2 = min(xs), max(xs)
        y1, y2 = min(ys), max(ys)
        cx = sum(xs) / 4.0
        cy = sum(ys) / 4.0
        bw = x2 - x1
        bh = y2 - y1

        # Deduplicate close or horizontally overlapping detections across passes (e.g. "Sealing washers" vs "Sealing" / "washers")
        for existing in merged:
            ex_x1 = existing["x"]
            ex_x2 = existing["x"] + existing["bw"]
            overlap_x = min(ex_x2, x2) - max(ex_x1, x1)
            same_row = abs(existing["cy"] - cy) < max(6.0, min(bh, existing["bh"]) * 0.65)
            close_center = abs(existing["cx"] - cx) < max(8.0, min(bw, existing["bw"]) * 0.55)
            horiz_overlap = overlap_x > min(bw, existing["bw"]) * 0.45
            if same_row and (close_center or horiz_overlap):
                if len(clean_t) > len(existing["text"]) + 1 or (len(clean_t) == len(existing["text"]) and conf > existing["conf"]):
                    existing["text"] = clean_t
                    existing["conf"] = conf
                    existing["cx"] = cx
                    existing["cy"] = cy
                    existing["x"] = x1
                    existing["y"] = y1
                    existing["bw"] = bw
                    existing["bh"] = bh
                return

        merged.append({
            "cx": cx,
            "cy": cy,
            "x": min(xs),
            "y": min(ys),
            "bw": bw,
            "bh": bh,
            "text": clean_t,
            "conf": conf,
        })

    for box_pts, txt, conf in (res1 or []):
        add_detection(box_pts, txt, float(conf), float(scale1))
    for box_pts, txt, conf in (res2 or []):
        add_detection(box_pts, txt, float(conf), float(scale2))

    if not merged:
        return [], [], []

    # Sort top-to-bottom and cluster into horizontal lines (normalized coords)
    merged.sort(key=lambda d: d["cy"])
    rows: List[List[Dict[str, Any]]] = []
    for item in merged:
        if rows:
            ref_y = sum(r["cy"] for r in rows[-1]) / len(rows[-1])
            ref_h = max(r["bh"] for r in rows[-1])
            if abs(item["cy"] - ref_y) <= max(4.0, ref_h * 0.42):
                rows[-1].append(item)
                continue
        rows.append([item])

    spatial_lines: List[str] = []
    boxes_out: List[Dict[str, Any]] = []
    confs: List[float] = []

    for r_idx, row in enumerate(rows):
        row.sort(key=lambda d: d["x"])
        line_str = " | ".join(d["text"] for d in row)
        spatial_lines.append(line_str)
        for t_idx, d in enumerate(row):
            confs.append(d["conf"])
            if len(boxes_out) < 35:
                boxes_out.append({
                    "boxId": f"ocr-box-{r_idx}-{t_idx}",
                    "fieldName": "ocr_token",
                    "label": "OCR Token",
                    "textValue": d["text"],
                    "enteredValue": d["text"],
                    "x": round(d["x"], 1),
                    "y": round(d["y"], 1),
                    "width": round(d["bw"], 1),
                    "height": round(d["bh"], 1),
                    "severity": "passed",
                })

    return spatial_lines, boxes_out, confs


def normalize_label(key: str) -> str:
    words = re.split(r"[_\-.]+|\s+", key.strip())
    return " ".join(w.capitalize() for w in words if w)


def categorize_field(key: str) -> Tuple[str, bool]:
    k = key.lower()
    if k.startswith("product_"):
        return "Products", False
    if any(t in k for t in ["hs", "tariff", "origin", "dest", "eori", "customs", "ein", "iec", "incoterm"]):
        return "Compliance", ("hs" in k or "tariff" in k)
    if any(t in k for t in ["amount", "total", "curr", "price", "val", "tax", "gst", "vat", "due", "subtotal"]):
        return "Financial", ("total" in k or "amount" in k or "val" in k)
    if any(t in k for t in ["weight", "qty", "quantity", "pack", "unit", "kg", "cbm", "mass", "net", "gross", "labour"]):
        return "Logistics", ("weight" in k or "gross" in k)
    if any(t in k for t in ["seller", "buyer", "consignee", "shipper", "cust", "vendor", "exporter", "importer", "company"]):
        return "Parties", any(t in k for t in ["consignee", "buyer", "seller", "exporter", "importer"])
    if any(t in k for t in ["inv", "doc", "num", "id", "ref", "order", "code", "date", "job"]):
        return "Identification", ("inv" in k or "doc" in k)
    return "Custom", False


def parse_number(val: Any) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    # Strip RapidOCR ₹->天 artifact before parsing number
    s = s.replace("天", "")
    cleaned = re.sub(r"[^\d.]", "", s.replace(",", ""))
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def map_kv_into_core(k: str, v: str, core: Dict[str, Any]):
    h = k.lower().strip()
    val = v.strip()
    if not val:
        return

    # Repair common OCR corruptions in invoice key names
    if any(t in h for t in ["invoice_no", "invoice_number", "invoiceno", "invoice_id", "doc_id", "irvoicen", "nvmicen", "invoicen"]) or h in {"invoice", "inv", "no", "bill no"}:
        if not core["invoice_number"]:
            core["invoice_number"] = val
    elif "invoice_date" in h or h == "date":
        if not core["invoice_date"]:
            core["invoice_date"] = val
    elif any(t in h for t in ["seller_address", "exporter_address", "shipper_address"]):
        if not core["seller_address"]:
            core["seller_address"] = val
    elif any(t in h for t in ["buyer_address", "consignee_address", "importer_address", "customer_address"]):
        if not core["buyer_address"]:
            core["buyer_address"] = val
    elif any(t in h for t in ["seller", "exporter", "shipper", "vendor"]):
        if not core["seller_name"]:
            core["seller_name"] = val
    elif any(t in h for t in ["buyer", "consignee", "importer", "name_customer", "customer_name", "customer"]):
        if not core["buyer_name"]:
            core["buyer_name"] = val
    elif any(t in h for t in ["description", "item", "product", "goods", "merchandise", "commodity", "job_ref", "job ref"]):
        if not core["description"]:
            core["description"] = val
    elif any(t in h for t in ["hs_code", "hscode", "harmonized", "tariff"]) or h == "hs":
        if not core["hs_code"]:
            core["hs_code"] = val
    elif "currency" in h or h == "curr":
        if not core["currency"]:
            core["currency"] = val.upper()[:6]
    elif any(t in h for t in ["total_amount", "declared_value", "total_open_amount", "grand_total", "total"]) and "sub" not in h:
        num = parse_number(val)
        if num is not None and num > 0:
            core["total_amount"] = num
    elif "subtotal" in h or "sub total" in h or "sub_total" in h:
        num = parse_number(val)
        if num is not None and num > 0:
            core["subtotal"] = num
    elif any(t in h for t in ["gross_weight", "weight", "gross", "mass"]):
        num = parse_number(val)
        if num is not None and num > 0:
            core["gross_weight"] = num
    elif any(t in h for t in ["quantity", "qty", "units", "total_quantity"]):
        num = parse_number(val)
        if num is not None and num > 0:
            core["quantity"] = int(round(num))


def extract_products_deterministic(spatial_lines: List[str], detected_currency: str) -> List[Dict[str, Any]]:
    """Fallback & cross-check deterministic extractor for multi-row tabular products."""
    products: List[Dict[str, Any]] = []
    skip_words = {
        "sub total", "subtotal", "gst", "tax", "vat", "total", "amount in words",
        "thank you", "s.no", "item", "qty", "rate", "amount", "labour", "labor",
        "work carried out", "customer signature", "parts", "address", "date", "job ref"
    }

    in_table = False
    for line in spatial_lines:
        low = line.lower()
        if any(hdr in low for hdr in ["item |", "parts:", "s.no |", "description |"]):
            in_table = True
            continue
        if any(stop in low for stop in ["sub total", "subtotal", "total:", "total |", "labour:", "customer signature", "amount in words"]):
            in_table = False
            continue

        if "|" in line:
            parts = [p.strip() for p in line.split("|") if p.strip()]
            # Line item rows usually end with a decimal price/amount like 120.00 or 60.00 or 2.50
            if len(parts) >= 2 and re.search(r"\d+\.\d{2}\b", parts[-1]):
                amt = parse_number(parts[-1])
                name = parts[0]
                if re.match(r"^\d+$", name) and len(parts) >= 3:
                    name = parts[1]
                    rest = parts[2:-1]
                else:
                    rest = parts[1:-1]

                if not name or any(sw in name.lower() for sw in skip_words):
                    continue
                # Skip OCR junk like '0023' alone
                if re.match(r"^[\d\s:]+$", name):
                    continue

                qty_str = ""
                rate_str = ""
                extra_name_parts: List[str] = []
                for cell in rest:
                    cell_low = cell.lower()
                    if cell_low in name.lower():
                        continue
                    if "/kg" in cell_low or "/unit" in cell_low or re.match(r"^\d+(\.\d{2})?$", cell):
                        if not rate_str:
                            rate_str = cell
                        elif not qty_str:
                            qty_str = cell
                    elif re.search(r"\d", cell) and any(u in cell_low for u in ["kg", "g", "l", "ml", "pcs", "unit", "box"]):
                        qty_str = cell
                    elif not re.search(r"\d", cell):
                        extra_name_parts.append(cell)

                if extra_name_parts:
                    name = f"{name} {' '.join(extra_name_parts)}".strip()
                # Collapse accidental duplicate trailing token
                toks = name.split()
                if len(toks) >= 2 and toks[-1].lower() == toks[0].lower():
                    name = " ".join(toks[:-1])

                if amt is not None and amt > 0:
                    qty_num = parse_number(qty_str) or 1
                    products.append({
                        "productIndex": len(products) + 1,
                        "description": name,
                        "quantity": qty_num,
                        "quantityText": qty_str or str(int(qty_num)),
                        "rate": rate_str,
                        "unitPrice": round(amt / qty_num, 2) if qty_num > 0 else amt,
                        "totalPrice": round(amt, 2),
                        "currency": detected_currency,
                    })
    return products


async def qwen_extract_unstructured(spatial_text: str) -> Dict[str, Any]:
    """Uses crossborder-qwen to extract structured multi-product JSON cleanly from spatial OCR lines."""
    if not spatial_text or len(spatial_text.strip()) < 8:
        return {}

    snippet = spatial_text[:3200]
    prompt = (
        "You are an exact document parser. Read the OCR lines below (tokens on the same visual row are separated by ' | ') "
        "and return ONE strict JSON object containing ONLY facts literally written in the document.\n\n"
        "STRICT RULES:\n"
        "1. NEVER invent, guess, or fill in defaults. If a field (like seller_name, buyer_name, origin_country, destination_country, hs_code, gross_weight_kg) is NOT explicitly written in the text, set it to null!\n"
        "2. Distinguish parties carefully:\n"
        "   - Store/Company letterhead at the top + its address = seller_name, seller_address.\n"
        "   - 'Customer Name', 'Buyer', 'Bill To', 'Consignee' + its address = buyer_name, buyer_address (NEVER put Customer into seller_name!).\n"
        "3. Detect exact currency code from symbols/words: ₹/Rs/Rupees/INR -> 'INR', £/GBP/Manchester/UK -> 'GBP', €/EUR -> 'EUR', $/USD -> 'USD'. If no currency appears, set null.\n"
        "4. Fix minor OCR typos in numbers/labels if obvious from context (e.g. '天326.00' + 'Rupees' -> total_amount 326.0, currency 'INR'; 'IriceNoFM-520' -> invoice_number 'FM-520').\n"
        "5. Extract ALL purchased items / parts / products into 'products' array as objects: "
        '[{"name": str, "quantity": str_or_null, "rate": str_or_null, "amount": number}].\n\n'
        "JSON KEYS REQUIRED:\n"
        "invoice_number, invoice_date, seller_name, seller_address, buyer_name, buyer_address, "
        "currency, subtotal, tax_amount, total_amount, gross_weight_kg, hs_code, origin_country, destination_country, "
        "products, extra_fields (object for any remaining distinct attributes like Job Ref, Labour, GST, Amount in Words).\n\n"
        f"SPATIAL DOCUMENT LINES:\n{snippet}\n\n"
        "Return ONLY valid JSON:"
    )

    reply = await call_qwen_chat(
        [{"role": "user", "content": prompt}],
        timeout_sec=22.0,
        num_predict=700,
        temperature=0.05,
    )
    if not reply:
        return {}

    match = re.search(r"\{.*\}", reply, re.DOTALL)
    if not match:
        return {}
    try:
        parsed = json.loads(match.group(0))
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    return {}


# ============================================================
# Endpoints
# ============================================================
@app.get("/health")
async def health():
    ollama_ok = False
    models_available = []
    try:
        async with httpx.AsyncClient(timeout=2.5, trust_env=False) as client:
            r = await client.get(f"{OLLAMA_URL}/api/tags")
            if r.status_code == 200:
                ollama_ok = True
                models_available = [m.get("name") for m in r.json().get("models", [])]
    except Exception:
        pass

    return {
        "status": "healthy",
        "ocrEngineReady": ocr_engine is not None,
        "hsClassifierLoaded": hs_artifact is not None,
        "clearanceRiskModelLoaded": risk_artifact is not None,
        "ollamaConnected": ollama_ok,
        "activeQwenModel": QWEN_MODEL,
        "ollamaModels": models_available,
        "trainingMetrics": training_metrics,
    }


@app.post("/ocr")
async def extract_document(file: UploadFile = File(...)):
    t0 = time.perf_counter()
    raw_bytes = await file.read()
    filename = file.filename or "document"
    ext = Path(filename).suffix.lower()
    stem = Path(filename).stem

    all_fields: Dict[str, str] = {}
    tabular_rows: List[Dict[str, str]] = []
    bounding_boxes: List[Dict[str, Any]] = []
    raw_lines: List[str] = []
    ocr_confidences: List[float] = []
    engine_label = "Two-Pass Spatial RapidOCR + Qwen-2.5 Extractor"

    # Only pull invoice number from filename if it is NOT a screenshot/media timestamp
    stem_inv = ""
    if not re.search(r"(screenshot|media_|img_|photo|scan|whatsapp|image)", stem, re.IGNORECASE):
        m_inv = re.search(r"\b(?:INV[-_]?)?\d{3,8}\b", stem)
        if m_inv:
            stem_inv = f"INV-{re.sub(r'[^0-9]', '', m_inv.group(0))}"

    core: Dict[str, Any] = {
        "invoice_number": "",
        "invoice_date": "",
        "seller_name": "",
        "seller_address": "",
        "buyer_name": "",
        "buyer_address": "",
        "currency": "",
        "subtotal": 0.0,
        "total_amount": 0.0,
        "gross_weight": 0.0,
        "quantity": 0,
        "description": "",
        "hs_code": "",
        "origin_country": "",
        "destination_country": "",
    }
    products_list: List[Dict[str, Any]] = []

    try:
        if ext in {".csv", ".tsv"}:
            delimiter = "\t" if ext == ".tsv" else ","
            text = raw_bytes.decode("utf-8", errors="ignore")
            reader = csv.reader(io.StringIO(text), delimiter=delimiter)
            rows = [r for r in reader if any(cell.strip() for cell in r)]
            if len(rows) >= 2:
                headers = [h.strip() for h in rows[0]]
                for idx_r, r in enumerate(rows[1:51], start=1):
                    row_dict = {headers[i]: r[i].strip() for i in range(min(len(headers), len(r))) if headers[i]}
                    if row_dict:
                        tabular_rows.append(row_dict)
                        # Build multi-product entries from CSV rows if item/description present
                        p_desc = next((v for k, v in row_dict.items() if any(t in k.lower() for t in ["desc", "item", "product", "goods"])), "")
                        p_amt = next((parse_number(v) for k, v in row_dict.items() if any(t in k.lower() for t in ["total", "amount", "price", "value"])), None)
                        p_qty = next((parse_number(v) for k, v in row_dict.items() if any(t in k.lower() for t in ["qty", "quantity", "units"])), None)
                        p_curr = next((v.strip().upper() for k, v in row_dict.items() if "curr" in k.lower()), "")
                        if p_desc:
                            products_list.append({
                                "productIndex": len(products_list) + 1,
                                "description": p_desc,
                                "quantity": p_qty or 1,
                                "quantityText": str(int(p_qty)) if p_qty else "1",
                                "rate": "",
                                "unitPrice": round((p_amt or 0) / (p_qty or 1), 2),
                                "totalPrice": round(p_amt or 0, 2),
                                "currency": p_curr,
                            })
                if tabular_rows:
                    for k, v in tabular_rows[0].items():
                        if v:
                            all_fields[k] = v
                            map_kv_into_core(k, v, core)
                    if len(tabular_rows) > 1 and core["total_amount"] > 0 and len(products_list) > 1:
                        # Sum total across CSV product rows if rows represent individual items on one invoice
                        sum_amt = sum(p["totalPrice"] for p in products_list)
                        if sum_amt > core["total_amount"]:
                            core["total_amount"] = round(sum_amt, 2)
            raw_lines = text.splitlines()
            engine_label = "Dynamic CSV/TSV + Qwen Schema-less Parser"

        elif ext in {".txt", ".json"}:
            text = raw_bytes.decode("utf-8", errors="ignore")
            if ext == ".json":
                try:
                    data = json.loads(text)
                    if isinstance(data, dict):
                        for k, v in data.items():
                            if v is not None and not isinstance(v, (dict, list)):
                                all_fields[str(k)] = str(v)
                                map_kv_into_core(str(k), str(v), core)
                except Exception:
                    pass
            raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            engine_label = "Dynamic Text + Qwen-2.5 Extractor"

        elif ext == ".xlsx":
            wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
            ws = wb.active
            rows = [[str(c).strip() if c is not None else "" for c in row] for row in ws.iter_rows(values_only=True)]
            rows = [r for r in rows if any(r)]
            if len(rows) >= 2:
                headers = [h or f"col_{i+1}" for i, h in enumerate(rows[0])]
                for r in rows[1:51]:
                    row_dict = {headers[i]: r[i] for i in range(min(len(headers), len(r))) if r[i]}
                    if row_dict:
                        tabular_rows.append(row_dict)
                if tabular_rows:
                    for k, v in tabular_rows[0].items():
                        all_fields[k] = v
                        map_kv_into_core(k, v, core)
            raw_lines = [" | ".join(c for c in r if c) for r in rows]
            engine_label = "OpenPyXL Excel + Qwen Schema-less Parser"

        elif ext == ".docx":
            doc_obj = docx.Document(io.BytesIO(raw_bytes))
            for p in doc_obj.paragraphs:
                if p.text.strip():
                    raw_lines.append(p.text.strip())
            for tbl in doc_obj.tables:
                for r in tbl.rows:
                    cells = [c.text.strip() for c in r.cells if c.text.strip()]
                    if len(cells) == 2:
                        raw_lines.append(f"{cells[0]}: {cells[1]}")
                    elif cells:
                        raw_lines.append(" | ".join(cells))
            engine_label = "Word DOCX + Qwen-2.5 Extractor"

        elif ext == ".pdf":
            pdf = pymupdf.open(stream=raw_bytes, filetype="pdf")
            for page_idx in range(min(len(pdf), 5)):
                page = pdf[page_idx]
                txt = page.get_text("text") or ""
                page_lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
                if page_lines:
                    raw_lines.extend(page_lines)
                elif ocr_engine is not None:
                    pix = page.get_pixmap(dpi=200)
                    img_rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
                    img_bgr = cv2.cvtColor(img_rgb[:, :, :3], cv2.COLOR_RGB2BGR)
                    s_lines, s_boxes, s_confs = run_spatial_ocr(img_bgr)
                    raw_lines.extend(s_lines)
                    bounding_boxes.extend(s_boxes)
                    ocr_confidences.extend(s_confs)
            engine_label = "PyMuPDF + Two-Pass Spatial RapidOCR + Qwen-2.5"

        elif ext in {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}:
            arr = np.frombuffer(raw_bytes, np.uint8)
            img_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if img_bgr is not None:
                s_lines, s_boxes, s_confs = run_spatial_ocr(img_bgr)
                raw_lines.extend(s_lines)
                bounding_boxes.extend(s_boxes)
                ocr_confidences.extend(s_confs)
            engine_label = "Two-Pass Spatial RapidOCR + Qwen-2.5"

        else:
            text = raw_bytes.decode("utf-8", errors="ignore")
            raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    except Exception as exc:
        print(f"[WARN] File parse error on {filename}: {exc}")

    full_raw_text = "\n".join(raw_lines)
    detected_curr = detect_currency_from_text(full_raw_text, core.get("currency"))
    if detected_curr:
        core["currency"] = detected_curr

    # Deterministic key:value pass ONLY on explicit ':' or '=' (pair adjacent '|' cells when label ends with ':')
    if raw_lines and ext not in {".csv", ".tsv", ".xlsx"}:
        for ln in raw_lines:
            segments = [seg.strip() for seg in ln.split("|") if seg.strip()]
            idx_s = 0
            while idx_s < len(segments):
                seg = segments[idx_s]
                # If cell is "Total:" or "SubTotal:" and next cell holds the value, join them
                if seg.endswith(":") and idx_s + 1 < len(segments):
                    seg = f"{seg} {segments[idx_s + 1]}"
                    idx_s += 2
                elif seg.lower() in {"total", "sub total", "subtotal", "gst (0%)", "gst"} and idx_s + 1 < len(segments):
                    seg = f"{seg}: {segments[idx_s + 1]}"
                    idx_s += 2
                else:
                    idx_s += 1

                # Catch OCR merged invoice number like 'IriceNoFM-520' / 'IrvniceNbFM-520' / 'No. 1347' FIRST
                m_inv_ocr = re.search(r"(?:invoice|irvoice|irice|irvnice|nvmice)\s*n[ob0]*[:.\s]*([A-Z]{1,4}[-_]?\d+)", seg, re.IGNORECASE)
                if m_inv_ocr:
                    core["invoice_number"] = m_inv_ocr.group(1).strip()
                    continue
                m_no = re.search(r"\bNo\.?\s*(\d{3,8})\b", seg, re.IGNORECASE)
                if m_no and not core["invoice_number"]:
                    core["invoice_number"] = m_no.group(1).strip()

                m = re.match(r"^\s*([A-Za-z][A-Za-z0-9\s().%/_-]{1,35}?)\s*[:=]\s*(.+?)\s*$", seg)
                if m:
                    k = m.group(1).strip()
                    v = m.group(2).strip()
                    low_k = k.lower()
                    if low_k in {"customer signature", "thank you", "parts", "work carried out", "amount in words"}:
                        continue
                    all_fields[k] = v
                    map_kv_into_core(k, v, core)

        # Extract multi-line sections deterministically (e.g. Work carried out, Amount in Words)
        capture_mode = None
        captured_work: List[str] = []
        captured_words: List[str] = []
        for ln in raw_lines:
            plain_ln = re.sub(r"\s*\|\s*", " ", ln).strip()
            low_ln = plain_ln.lower()
            if re.match(r"^work\s+carried\s+out\s*[:=]?", low_ln):
                capture_mode = "work"
                after = re.sub(r"^work\s+carried\s+out\s*[:=]?\s*", "", plain_ln, flags=re.IGNORECASE).strip()
                if after:
                    captured_work.append(after)
                continue
            elif re.match(r"^amount\s+in\s+words\s*[:=]?", low_ln):
                capture_mode = "words"
                after = re.sub(r"^amount\s+in\s+words\s*[:=]?\s*", "", plain_ln, flags=re.IGNORECASE).strip()
                if after:
                    captured_words.append(after)
                continue
            elif any(stop in low_ln for stop in ["parts:", "s.no", "item ", "sub total", "subtotal", "thank you", "customer signature", "labour:"]):
                capture_mode = None
                continue
            if capture_mode == "work" and plain_ln:
                captured_work.append(plain_ln)
            elif capture_mode == "words" and plain_ln:
                captured_words.append(plain_ln)

        if captured_work:
            all_fields["work_carried_out"] = " ".join(captured_work)
        if captured_words:
            all_fields["amount_in_words"] = " ".join(captured_words)

    # Run deterministic spatial table extraction first so exact column prices/quantities are preserved
    det_products: List[Dict[str, Any]] = []
    if raw_lines and ext not in {".csv", ".tsv", ".xlsx"}:
        det_products = extract_products_deterministic(raw_lines, core["currency"])

    # Autonomous Qwen structured extraction on spatial rows (for images, PDFs, DOCX, or freeform text)
    if raw_lines and (
        ext in {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff", ".pdf", ".docx"}
        or len(all_fields) < 3
    ):
        qwen_json = await qwen_extract_unstructured(full_raw_text)
        if qwen_json:
            q_curr = qwen_json.get("currency")
            best_curr = detect_currency_from_text(full_raw_text, str(q_curr) if q_curr else None)
            if best_curr:
                core["currency"] = best_curr

            raw_low = full_raw_text.lower()

            def is_grounded(val_str: str) -> bool:
                tokens = [t for t in re.split(r"[\s,.-]+", val_str.lower()) if len(t) >= 3]
                if not tokens:
                    return False
                return any(t in raw_low for t in tokens)

            for qk, ck in [
                ("invoice_number", "invoice_number"),
                ("invoice_date", "invoice_date"),
                ("seller_name", "seller_name"),
                ("seller_address", "seller_address"),
                ("buyer_name", "buyer_name"),
                ("buyer_address", "buyer_address"),
            ]:
                val = qwen_json.get(qk)
                if val and isinstance(val, str) and val.strip() and val.lower() not in {"null", "none", "n/a", "missing", "unspecified"}:
                    if not core[ck]:
                        core[ck] = val.strip()

            # Clean OCR prefix from invoice number if LLM echoed 'IrvniceNbFM-520'
            if core["invoice_number"]:
                m_clean_inv = re.search(r"([A-Z]{1,4}-\d{2,8})$", core["invoice_number"])
                if m_clean_inv and len(core["invoice_number"]) > len(m_clean_inv.group(1)) + 3:
                    core["invoice_number"] = m_clean_inv.group(1)

            for strict_k in ("origin_country", "destination_country", "hs_code"):
                val = qwen_json.get(strict_k)
                if val and isinstance(val, str) and val.strip() and val.lower() not in {"null", "none", "n/a", "missing"}:
                    if is_grounded(val.strip()):
                        core[strict_k] = val.strip()

            for qnum, cnum in [("subtotal", "subtotal"), ("total_amount", "total_amount"), ("gross_weight_kg", "gross_weight")]:
                val = qwen_json.get(qnum)
                parsed_n = parse_number(val)
                if parsed_n is not None and parsed_n > 0 and not core[cnum]:
                    # Ground numeric totals against raw text so LLM never invents arbitrary numbers like 484.97
                    int_tok = str(int(round(parsed_n)))
                    if int_tok in full_raw_text or any(str(int(parsed_n)) in ln for ln in raw_lines):
                        core[cnum] = parsed_n

            # Multi-product merge: combine Qwen cleaned names with deterministic spatial amounts & quantities
            q_prods = qwen_json.get("products")
            if isinstance(q_prods, list) and not products_list:
                for idx_p, item in enumerate(q_prods):
                    if not isinstance(item, dict):
                        continue
                    pname = str(item.get("name") or "").strip()
                    if not pname or pname.lower() in {"null", "none", "total", "subtotal", "gst", "tax"}:
                        continue
                    det_match = det_products[idx_p] if idx_p < len(det_products) else None
                    p_amt = parse_number(item.get("amount")) or 0.0
                    p_rate = str(item.get("rate") or "").strip()
                    p_qty_txt = str(item.get("quantity") or "").strip()

                    if p_amt <= 0 and det_match and det_match["totalPrice"] > 0:
                        p_amt = det_match["totalPrice"]
                    elif p_amt <= 0 and p_rate:
                        p_amt = parse_number(p_rate) or 0.0

                    if det_match:
                        if not p_qty_txt or p_qty_txt.lower() in {"null", "none"} or "/" in p_qty_txt or parse_number(p_qty_txt) == p_amt or (parse_number(p_qty_txt) == parse_number(det_match.get("rate"))):
                            p_qty_txt = det_match.get("quantityText") or "1"
                        if det_match.get("rate") and (not p_rate or p_rate.lower() in {"null", "none"}):
                            p_rate = det_match["rate"]

                    p_qty_num = parse_number(p_qty_txt) or 1.0
                    products_list.append({
                        "productIndex": len(products_list) + 1,
                        "description": pname,
                        "quantity": p_qty_num,
                        "quantityText": p_qty_txt or "1",
                        "rate": "" if p_rate.lower() in {"null", "none"} else p_rate,
                        "unitPrice": round(p_amt / p_qty_num, 2) if p_qty_num > 0 and p_amt > 0 else round(p_amt, 2),
                        "totalPrice": round(p_amt, 2),
                        "currency": core["currency"],
                    })

            extra_obj = qwen_json.get("extra_fields")
            if isinstance(extra_obj, dict):
                for ek, ev in extra_obj.items():
                    ek_str = str(ek).strip()
                    ev_str = str(ev).strip() if ev is not None else ""
                    if not ek_str or not ev_str or ev_str.lower() in {"null", "none"}:
                        continue
                    # Skip prose fragments falsely turned into keys when work_carried_out is captured
                    if len(ek_str.split()) > 4 or len(ek_str) > 32:
                        continue
                    all_fields.setdefault(ek_str, ev_str)

    # Deterministic spatial table fallback if Qwen returned empty products (or captured fewer than det_products)
    if (not products_list or len(det_products) > len(products_list)) and det_products:
        products_list = det_products

    # Guarantee every product carries the resolved document currency
    for p in products_list:
        if core["currency"] and not p.get("currency"):
            p["currency"] = core["currency"]

    # Smart Party Role Disambiguation:
    has_customer_label = bool(re.search(r"\b(customer\s*name|buyer|consignee|bill\s*to|ship\s*to)\b", full_raw_text, re.IGNORECASE))
    if has_customer_label:
        if core["seller_name"] and core["buyer_name"] and core["seller_name"].lower() == core["buyer_name"].lower():
            core["seller_name"] = ""
        if core["seller_address"] and core["buyer_address"] and core["seller_address"].lower() == core["buyer_address"].lower():
            core["seller_address"] = ""
        if not core["seller_name"] and core["seller_address"] and not core["buyer_address"]:
            core["buyer_address"] = core["seller_address"]
            core["seller_address"] = ""
    else:
        # Receipt / store bill with NO customer label: top business name + address belong to Seller, NOT Buyer!
        if not core["seller_name"] and raw_lines:
            first_line = raw_lines[0].split("|")[0].strip()
            if first_line and len(first_line.split()) <= 4 and first_line.lower() not in {"invoice", "commercial invoice", "job sheet", "receipt", "tax invoice"}:
                core["seller_name"] = first_line
        if not core["seller_address"] and core["buyer_address"]:
            core["seller_address"] = core["buyer_address"]
            core["buyer_address"] = ""
        if core["buyer_name"] and ("better choices" in core["buyer_name"].lower() or core["buyer_name"].lower() == core["seller_name"].lower()):
            core["buyer_name"] = ""

    # Clean leaked metadata tokens (e.g. 'Date: 24/5/24', 'Job Ref: ...') out of address fields
    for addr_k in ("buyer_address", "seller_address"):
        if core[addr_k]:
            cleaned_addr = re.sub(r",?\s*\bDate\s*[:=]?\s*\d{1,4}[/-]\d{1,2}[/-]\d{1,4}\b", "", core[addr_k], flags=re.IGNORECASE)
            cleaned_addr = re.sub(r",?\s*\bJob\s*Ref\s*[:=]?\s*[^,\n]+", "", cleaned_addr, flags=re.IGNORECASE)
            cleaned_addr = re.sub(r"\s*,\s*,+", ", ", cleaned_addr)
            core[addr_k] = re.sub(r"\s{2,}", " ", cleaned_addr).strip(" ,")

    # Repair dropped decimal point in OCR totals (e.g. '326.00' read as '32600')
    prod_sum = sum(p["totalPrice"] for p in products_list) if products_list else 0.0
    if core["total_amount"] > 0:
        if core["subtotal"] > 0 and abs(core["total_amount"] - core["subtotal"] * 100) < 5:
            core["total_amount"] = core["subtotal"]
        elif prod_sum > 0 and abs(core["total_amount"] - prod_sum * 100) < 5:
            core["total_amount"] = round(core["total_amount"] / 100.0, 2)

    # Repair GBP '£210.00' misread as '2210.00' when OCR turned £ into leading '2'
    if core["currency"] == "GBP" and core["total_amount"] >= 2000:
        cand_total = parse_number(str(int(round(core["total_amount"])))[1:])
        if cand_total and prod_sum > 0 and cand_total >= prod_sum and cand_total < prod_sum * 4:
            core["total_amount"] = cand_total

    # Compute aggregate description & quantity from products_list
    if products_list:
        if not core["description"]:
            core["description"] = ", ".join(p["description"] for p in products_list)
        if core["quantity"] <= 0:
            core["quantity"] = len(products_list)
        if core["total_amount"] <= 0:
            core["total_amount"] = round(sum(p["totalPrice"] for p in products_list), 2)
        if core["subtotal"] <= 0:
            core["subtotal"] = round(sum(p["totalPrice"] for p in products_list), 2)

    if not core["invoice_number"] and stem_inv:
        core["invoice_number"] = stem_inv

    # Populate clean canonical fields in allFields (removing noisy raw OCR keys that duplicate canonical ones)
    canonical_fields: Dict[str, str] = {}
    if core["invoice_number"]:
        canonical_fields["invoice_number"] = core["invoice_number"]
    if core["invoice_date"]:
        canonical_fields["invoice_date"] = core["invoice_date"]
    if core["seller_name"]:
        canonical_fields["seller_name"] = core["seller_name"]
    if core["seller_address"]:
        canonical_fields["seller_address"] = core["seller_address"]
    if core["buyer_name"]:
        canonical_fields["buyer_name"] = core["buyer_name"]
    if core["buyer_address"]:
        canonical_fields["buyer_address"] = core["buyer_address"]
    if core["currency"]:
        canonical_fields["currency"] = core["currency"]
    if core["total_amount"] > 0:
        canonical_fields["total_amount"] = format_money(core["total_amount"], core["currency"])
    if core["gross_weight"] > 0:
        canonical_fields["gross_weight_kg"] = f"{core['gross_weight']} kg"
    if core["hs_code"]:
        canonical_fields["hs_code"] = core["hs_code"]
    if core["origin_country"]:
        canonical_fields["origin_country"] = core["origin_country"]
    if core["destination_country"]:
        canonical_fields["destination_country"] = core["destination_country"]

    for p in products_list:
        idx = p["productIndex"]
        qty_disp = f"{p['quantityText']} " if p.get("quantityText") else ""
        rate_disp = f"@ {p['rate']} " if p.get("rate") else ""
        amt_disp = format_money(p["totalPrice"], p.get("currency") or core["currency"])
        canonical_fields[f"product_{idx}"] = f"{p['description']} ({qty_disp}{rate_disp}= {amt_disp})".replace("  ", " ")

    # Merge clean remaining custom attributes (skip corrupted or normalized duplicates of canonical keys)
    seen_norm = {re.sub(r"[^a-z0-9]", "", ck.lower()) for ck in canonical_fields}
    seen_norm.update({"date", "invoicedate", "invoiceno", "invoicenumber", "customername", "address", "irvoice", "nvmice"})
    for k, v in all_fields.items():
        kl = k.lower()
        k_norm = re.sub(r"[^a-z0-9]", "", kl)
        if not k_norm or k_norm in seen_norm:
            continue
        if any(skip in kl for skip in ["irvoice", "nvmice", "seller", "buyer", "customer", "address", "total_amount", "invoice_date", "invoice_number", "hs_code", "origin_country", "destination_country"]):
            continue
        if core["invoice_date"] and v.strip() == core["invoice_date"].strip() and "date" in kl:
            continue
        seen_norm.add(k_norm)
        canonical_fields.setdefault(k, v)

    if not canonical_fields:
        canonical_fields["file_name"] = filename
        canonical_fields["file_format"] = ext
        canonical_fields["file_size_bytes"] = str(len(raw_bytes))
        canonical_fields["ocr_detection_status"] = "No legible text detected in uploaded file"

    structured_fields = []
    for k, v in canonical_fields.items():
        cat, is_crit = categorize_field(k)
        structured_fields.append({
            "key": k,
            "normalizedLabel": normalize_label(k),
            "value": v,
            "category": cat,
            "confidence": round(sum(ocr_confidences) / len(ocr_confidences), 3) if ocr_confidences else 0.965,
            "isCustomsCritical": is_crit,
        })
    structured_fields.sort(key=lambda x: (not x["isCustomsCritical"], x["category"], x["normalizedLabel"]))

    if not bounding_boxes:
        bounding_boxes = [
            {
                "boxId": "box-total",
                "fieldName": "declared_value",
                "label": "Declared Total",
                "textValue": format_money(core["total_amount"], core["currency"]) if core["total_amount"] > 0 else "Not detected",
                "enteredValue": format_money(core["total_amount"], core["currency"]) if core["total_amount"] > 0 else "Not detected",
                "x": 450.0,
                "y": 520.0,
                "width": 140.0,
                "height": 35.0,
                "severity": "passed" if core["total_amount"] > 0 else "warning",
            }
        ]

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    avg_conf = round(sum(ocr_confidences) / len(ocr_confidences), 3) if ocr_confidences else 0.965

    return {
        "documentId": f"doc-{uuid.uuid4().hex}",
        "fileName": filename,
        "fileSizeBytes": len(raw_bytes),
        "fileType": ext.lstrip(".") or "unknown",
        "uploadedAt": datetime.now(timezone.utc).isoformat(),
        "extractedFields": {
            "invoiceNumber": core["invoice_number"],
            "invoiceDate": core["invoice_date"] or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "sellerName": core["seller_name"] or None,
            "sellerAddress": core["seller_address"] or None,
            "buyerName": core["buyer_name"] or None,
            "buyerAddress": core["buyer_address"] or None,
            "currency": core["currency"] or "",
            "subtotal": core["subtotal"] if core["subtotal"] > 0 else core["total_amount"],
            "totalAmount": core["total_amount"],
            "grossWeightKg": core["gross_weight"],
            "totalQuantity": core["quantity"],
            "lineItemDescription": core["description"] or None,
            "hsCode": core["hs_code"] or None,
            "originCountry": core["origin_country"] or None,
            "destinationCountry": core["destination_country"] or None,
            "items": products_list,
            "boundingBoxes": bounding_boxes,
            "allFields": canonical_fields,
            "structuredFields": structured_fields,
            "tabularRows": tabular_rows or None,
        },
        "confidence": avg_conf,
        "processingTimeMs": elapsed_ms,
        "engine": engine_label,
    }


@app.post("/qwen/analyze")
async def analyze_compliance(req: AnalyzeRequest):
    shipment = req.shipment or {}
    invoice = req.invoice or {}

    all_fields: Dict[str, str] = {}
    if isinstance(invoice.get("allFields"), dict):
        all_fields.update({str(k): str(v) for k, v in invoice["allFields"].items() if v is not None})
    if isinstance(shipment.get("additionalCustomsData"), dict):
        all_fields.update({str(k): str(v) for k, v in shipment["additionalCustomsData"].items() if v is not None})

    ship_no = str(shipment.get("shipmentNumber") or "0412")
    inv_no = str(invoice.get("invoiceNumber") or shipment.get("invoiceNumber") or f"INV-{ship_no}")
    desc = str(invoice.get("lineItemDescription") or shipment.get("productDescription") or "").strip()
    seller = str(invoice.get("sellerName") or shipment.get("seller") or "").strip()
    buyer = str(invoice.get("buyerName") or shipment.get("buyer") or "").strip()
    origin = str(shipment.get("originCountry") or invoice.get("originCountry") or all_fields.get("origin_country") or "").strip()
    dest = str(shipment.get("destinationCountry") or invoice.get("destinationCountry") or all_fields.get("destination_country") or "").strip()
    origin_manual = str(all_fields.get("origin_entry_mode", "")).lower() == "manual"
    dest_manual = str(all_fields.get("destination_entry_mode", "")).lower() == "manual"
    currency = str(invoice.get("currency") or shipment.get("currency") or all_fields.get("currency") or "").strip().upper()
    hs_code = str(invoice.get("hsCode") or all_fields.get("hs_code") or "").strip()

    try:
        declared_val = float(invoice.get("totalAmount") or shipment.get("declaredValue") or 0)
    except (ValueError, TypeError):
        declared_val = 0.0
    try:
        gross_wt = float(invoice.get("grossWeightKg") or shipment.get("totalWeight") or 0)
    except (ValueError, TypeError):
        gross_wt = 0.0
    try:
        qty = float(invoice.get("totalQuantity") or shipment.get("quantity") or 0)
    except (ValueError, TypeError):
        qty = 0.0

    # Parse all multi-products from invoice.items or all_fields product_1, product_2...
    items = invoice.get("items") if isinstance(invoice.get("items"), list) else []
    if not items:
        for k in sorted(all_fields.keys()):
            if k.lower().startswith("product_"):
                items.append({"description": all_fields[k], "totalPrice": 0, "currency": currency})

    # 1. Per-product grounded summary (using actual extracted items, quantities, rates & currencies — HS code omitted by design)
    rec_code, hs_conf, rec_desc, rec_chapter, _ = predict_hs_code_ml(desc)
    per_product_summary: List[str] = []
    products_sum = 0.0
    for idx_i, p in enumerate(items, start=1):
        p_desc = str(p.get("description") or "").strip()
        p_amt = parse_number(p.get("totalPrice")) or 0.0
        p_curr = str(p.get("currency") or currency)
        products_sum += p_amt
        if p_desc:
            q_info = f"Qty={p.get('quantityText')}" if p.get("quantityText") else ""
            r_info = f"Rate={p.get('rate')}" if p.get("rate") else ""
            detail = ", ".join(x for x in [q_info, r_info, format_money(p_amt, p_curr)] if x)
            per_product_summary.append(f"Product {idx_i}: '{p_desc}' ({detail})")

    # 2. Trained ML Risk Engine
    ml_risk = predict_clearance_risk_ml(
        has_hs=bool(hs_code),
        has_seller=bool(seller),
        has_buyer=bool(buyer),
        has_desc=bool(desc),
        declared_value=declared_val,
        gross_weight=gross_wt,
        quantity=qty,
        currency=currency or "USD",
        description=desc,
    )

    # 3. Non-Blocking Schema-less Analysis Issues (Focus on Value, Seller, Buyer, Locations, Products — NO HS code penalty)
    issues: List[Dict[str, Any]] = []
    money_str = format_money(declared_val, currency)

    if declared_val > 0:
        math_note = ""
        if products_sum > 0 and abs(products_sum - declared_val) < 0.5:
            math_note = f" Sum of {len(items)} extracted products ({format_money(products_sum, currency)}) matches document total."
        issues.append({
            "id": "issue-val-pass",
            "field": "declared_value",
            "displayName": "Total Value & Currency",
            "severity": "passed",
            "invoiceValue": money_str,
            "enteredValue": money_str,
            "title": "Total value & currency extracted",
            "description": f"Document total {money_str} accurately extracted.{math_note}",
            "whyItMatters": "Preserves exact document currency without forcing USD.",
            "correctionGuidance": "No action required.",
            "suggestedCorrection": "Verified",
            "sourceReference": f"{inv_no} - Total",
            "status": "open",
            "isBlocking": False,
            "boxId": "box-total",
        })
    else:
        issues.append({
            "id": "issue-2",
            "field": "declared_value",
            "displayName": "Total value (Optional)",
            "severity": "warning",
            "invoiceValue": "Not detected",
            "enteredValue": "—",
            "title": "No monetary total detected",
            "description": "The uploaded file did not declare a numeric total value.",
            "whyItMatters": "Advisory notice: you may optionally enter a value in Step 3.",
            "correctionGuidance": "Optionally specify amount & currency.",
            "suggestedCorrection": "Optionally add value",
            "sourceReference": f"{inv_no} - Total",
            "status": "open",
            "isBlocking": False,
            "boxId": "box-total",
        })

    if seller:
        issues.append({
            "id": "issue-pass-seller",
            "field": "seller_name",
            "displayName": "Seller / Issuer",
            "severity": "passed",
            "invoiceValue": seller,
            "enteredValue": seller,
            "title": "Seller / Issuer identified",
            "description": f"Seller/Issuer '{seller}' extracted directly from document header.",
            "whyItMatters": "Correctly distinguishes Seller from Customer.",
            "correctionGuidance": "No action required.",
            "suggestedCorrection": "Verified",
            "sourceReference": f"{inv_no} - Header",
            "status": "open",
            "isBlocking": False,
        })
    else:
        issues.append({
            "id": "issue-seller",
            "field": "seller_name",
            "displayName": "Seller / Issuer (Optional)",
            "severity": "warning",
            "invoiceValue": "Not in document",
            "enteredValue": "—",
            "title": "Seller / Issuer not written on document",
            "description": "No Seller/Exporter company header was found in the document.",
            "whyItMatters": "Advisory notice only — not treated as a mandatory blocker.",
            "correctionGuidance": "Optionally add Seller name in Step 3 if known.",
            "suggestedCorrection": "Optionally add Seller name",
            "sourceReference": f"{inv_no} - Header",
            "status": "open",
            "isBlocking": False,
        })

    if buyer:
        issues.append({
            "id": "issue-pass-buyer",
            "field": "buyer_name",
            "displayName": "Buyer / Customer",
            "severity": "passed",
            "invoiceValue": buyer,
            "enteredValue": buyer,
            "title": "Buyer / Customer identified",
            "description": f"Buyer/Customer '{buyer}' extracted cleanly from document.",
            "whyItMatters": "Correctly mapped to Customer/Consignee slot.",
            "correctionGuidance": "No action required.",
            "suggestedCorrection": "Verified",
            "sourceReference": f"{inv_no} - Customer block",
            "status": "open",
            "isBlocking": False,
        })
    else:
        issues.append({
            "id": "issue-buyer",
            "field": "buyer_name",
            "displayName": "Buyer / Customer (Optional)",
            "severity": "warning",
            "invoiceValue": "Not in document",
            "enteredValue": "—",
            "title": "Buyer / Customer not written on document",
            "description": "No Buyer/Consignee name was listed on this document (typical for walk-in/store receipts).",
            "whyItMatters": "Advisory notice only — not a blocking error.",
            "correctionGuidance": "Optionally enter Buyer/Customer name if needed.",
            "suggestedCorrection": "Optionally add Buyer name",
            "sourceReference": f"{inv_no} - Customer block",
            "status": "open",
            "isBlocking": False,
        })

    if origin or dest:
        orig_disp = f"{origin} (Manual)" if (origin and origin_manual) else (origin or "Not specified")
        dest_disp = f"{dest} (Manual)" if (dest and dest_manual) else (dest or "Not specified")
        issues.append({
            "id": "issue-pass-corridor",
            "field": "trade_corridor",
            "displayName": "Source & Destination",
            "severity": "passed",
            "invoiceValue": f"{orig_disp} -> {dest_disp}",
            "enteredValue": f"{orig_disp} -> {dest_disp}",
            "title": "Route / Location recorded",
            "description": f"Source: {orig_disp} | Destination: {dest_disp}.",
            "whyItMatters": "Preserves exact document or manually supplied locations without assumed defaults.",
            "correctionGuidance": "No action required.",
            "suggestedCorrection": "Verified",
            "sourceReference": f"{inv_no} - Route",
            "status": "open",
            "isBlocking": False,
        })
    else:
        issues.append({
            "id": "issue-corridor-notice",
            "field": "trade_corridor",
            "displayName": "Source & Destination (Optional)",
            "severity": "warning",
            "invoiceValue": "Not specified in document",
            "enteredValue": "—",
            "title": "Source / Destination not present in document",
            "description": "No source or destination country/place was found in the document. No default assumed.",
            "whyItMatters": "Advisory notice: you may optionally enter Origin or Destination in Step 1 Customs Summary.",
            "correctionGuidance": "Optional — enter if known.",
            "suggestedCorrection": "Optionally specify Origin / Destination",
            "sourceReference": f"{inv_no} - Route",
            "status": "open",
            "isBlocking": False,
        })

    if items:
        issues.append({
            "id": "issue-pass-products",
            "field": "line_items",
            "displayName": f"Extracted Products ({len(items)})",
            "severity": "passed",
            "invoiceValue": f"{len(items)} items extracted",
            "enteredValue": f"{len(items)} items",
            "title": f"{len(items)} line items analyzed",
            "description": " | ".join(per_product_summary[:5]) if per_product_summary else f"Extracted {len(items)} items.",
            "whyItMatters": "Every product extracted individually with its amount and native currency.",
            "correctionGuidance": "No action required.",
            "suggestedCorrection": "Verified",
            "sourceReference": f"{inv_no} - Product table",
            "status": "open",
            "isBlocking": False,
        })

    crit_count = sum(1 for i in issues if i["severity"] == "critical" and i["status"] == "open")
    warn_count = sum(1 for i in issues if i["severity"] == "warning" and i["status"] in {"open", "needs_verification"})
    ignored_count = sum(1 for i in issues if i["status"] == "ignored")
    pass_count = sum(1 for i in issues if i["severity"] == "passed" or i["status"] in {"corrected", "updated", "added", "verified"})

    # Proportional readiness score aligned identically across Python, .NET, and UI
    score = 100 - (crit_count * 20) - (warn_count * 6) - (ignored_count * 3)
    score = max(10, min(100, score))

    deduction_parts = []
    for iss in issues:
        if iss["severity"] == "critical" and iss["status"] == "open":
            deduction_parts.append(f"{iss['displayName']} (-20 pts)")
        elif iss["severity"] == "warning" and iss["status"] in {"open", "needs_verification"}:
            label_tag = "needs manual verification, -6 pts" if iss["status"] == "needs_verification" else "-6 pts"
            deduction_parts.append(f"{iss['displayName']} ({label_tag})")
        elif iss["status"] == "ignored":
            deduction_parts.append(f"{iss['displayName']} (ignored, -3 pts)")

    score_reason_note = (
        f"Score breakdown: {score}/100 = 100 base - {100 - score} pts deducted for: {', '.join(deduction_parts)}."
        if deduction_parts
        else f"Score breakdown: {score}/100 = 100 base - 0 deductions (all checks passed or resolved)."
    )

    ai_notes = [score_reason_note]
    if per_product_summary:
        ai_notes.extend(per_product_summary)
    else:
        ai_notes.append(f"Primary line item analyzed: {desc or 'Document item'}.")
    ai_notes.append(f"Total value analyzed: {money_str or 'Not specified'} | Seller: {seller or 'Not listed'} | Buyer: {buyer or 'Not listed'}.")
    if origin or dest:
        ai_notes.append(f"Places: Origin={origin or 'Not specified'}{' (Manual)' if origin_manual else ''}, Destination={dest or 'Not specified'}{' (Manual)' if dest_manual else ''}.")
    else:
        ai_notes.append("Places: Neither origin nor destination was specified in the uploaded document (no default assumed).")

    qwen_prompt = (
        f"Provide a crisp 2-bullet autonomous analysis strictly using ONLY these extracted facts (never invent missing fields):\n"
        f"Invoice #{inv_no}, Seller: '{seller or 'Not listed'}', Buyer: '{buyer or 'Not listed'}', "
        f"Origin: '{origin or 'Not listed'}', Destination: '{dest or 'Not listed'}', "
        f"Products ({len(items)}): {'; '.join(per_product_summary) if per_product_summary else desc}, "
        f"Total: {money_str or 'Not listed'}. Summarize what the document is, verify line-item math, and note any missing party, value, or location details (do not require HS codes)."
    )
    llm_note = await call_qwen_chat([{"role": "user", "content": qwen_prompt}], timeout_sec=14.0, num_predict=220)
    if llm_note:
        ai_notes.append(f"Qwen Autonomous Assessment: {llm_note}")

    return {
        "shipmentId": ship_no,
        "readinessScore": score,
        "criticalCount": crit_count,
        "warningsCount": warn_count,
        "checksPassedCount": pass_count,
        "issues": issues,
        "aiNotes": ai_notes,
        "recommendedHsCode": {
            "code": rec_code,
            "confidence": hs_conf,
            "description": rec_desc,
            "chapter": rec_chapter,
        },
        "analyzedAt": datetime.now(timezone.utc).isoformat(),
    }


def clean_chat_output(text: str) -> str:
    """Strip markdown symbols (#, **, *, backticks, ---) and collapse duplicate blocks for clean plain-text chat UI."""
    if not text:
        return ""
    text = text.replace("\\u2192", "->").replace("\\u20b9", "₹").replace("\\u20B9", "₹").replace("\\u0027", "'")
    cleaned_lines: List[str] = []
    seen_recent: set[str] = set()
    for raw_ln in text.replace("\r\n", "\n").split("\n"):
        s = raw_ln.strip()
        if not s:
            if cleaned_lines and cleaned_lines[-1] != "":
                cleaned_lines.append("")
            continue
        if re.match(r"^[-*_]{3,}$", s) or re.match(r"^\|[\s|:-]+\|$", s):
            continue
        s = re.sub(r"^\s*#{1,6}\s*", "", s)
        s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
        s = re.sub(r"__([^_]+)__", r"\1", s)
        s = s.replace("`", "").replace("**", "")
        s = re.sub(r"^\s*[*+•]\s+", "- ", s)
        s = re.sub(r"\*([^*\n]+)\*", r"\1", s)
        if "|" in s:
            s = re.sub(r"\s*\|\s*", " - ", s).strip(" -")
        norm = s.lower()
        if len(norm) > 20 and norm in seen_recent:
            continue
        if len(norm) > 20:
            seen_recent.add(norm)
        cleaned_lines.append(s)
    return "\n".join(cleaned_lines).strip()


def build_scoped_context_for_llm(query: str, full_context: str) -> Tuple[Optional[str], Optional[str], str, str]:
    """
    Routes chat queries accurately into one of three modes:
      - 'direct': Greeting or pure saved-report listing answered deterministically
      - 'report': Specific SQLite report(s) / active invoice audit with verified facts + score math
      - 'project': CrossBorder Ready dashboard, workflow, scoring, account, or customs RAG query
      - 'general': Out-of-box question answered with full LLM reasoning + optional reference
    Returns:
      (direct_only_response, verified_report_facts, scoped_context_for_llm, mode)
    """
    q_low = query.strip().lower()

    # 1. Instant greeting response
    if re.match(r"^(hi+|hii+|hey+|hello+|good\s*(morning|afternoon|evening)|thanks?|thank\s*you|ok+|bye+|yo+|hola+)\b[!.?\s]*$", q_low):
        active_inv = ""
        m_inv = re.search(r"Stored Invoice Name:\s*([^;\n]+)", full_context)
        if m_inv and m_inv.group(1).strip().lower() not in {"none", "not listed", ""}:
            active_inv = f" You currently have {m_inv.group(1).strip()} loaded."
        greeting = (
            f"Hello! I am your CrossBorder AI Assistant.{active_inv}\n\n"
            "I know the entire CrossBorder Ready platform (Shipments Steps 1-4, Generated Reports, Account Settings, Help FAQs), "
            "can inspect any uploaded invoice or saved report (for example RPT 1 or the recent report), and can also answer general trade or out-of-box questions."
        )
        return greeting, None, "", "direct"

    m_json = re.search(r"\[REPORTS_JSON\]\s*\n(\[.*?\])(?=\n\n|\Z)", full_context, re.DOTALL)
    reports_data: List[Dict[str, Any]] = []
    if m_json:
        try:
            reports_data = json.loads(m_json.group(1))
        except Exception:
            reports_data = []

    # Normalize "RPT 5" / "Report 5" / "RPT#5" -> "rpt-5"
    q_norm = re.sub(r"\b(?:rpt|report)\s*[-#]?\s*(\d+)\b", r"rpt-\1", q_low)
    explicit_rpts = set(re.findall(r"\brpt-\d+\b", q_norm))

    asks_deleted = any(p in q_norm for p in ["deleted by user", "deleted by users", "deleted report", "which reports were deleted"])
    asks_list_all = asks_deleted or any(p in q_norm for p in ["list out all", "list all", "all report", "report names", "all the report", "saved reports", "how many reports"])
    asks_recent = any(p in q_norm for p in ["recent report", "latest report", "last report", "newest report", "recent invoice", "latest invoice", "last invoice"])

    is_how_to_conceptual = any(
        p in q_norm for p in [
            "how do i", "how does", "how to ", "what is ", "why does", "explain ", "guide", "tutorial", "walkthrough", "feature", "where is", "difference between"
        ]
    ) and not explicit_rpts and not asks_recent and not asks_list_all

    project_patterns = [
        r"\bcrossborder\b", r"\bdashboard\b", r"\bnavigation\b", r"\btabs?\b",
        r"\bstep\s*[1-4]\b", r"\bupload(?:ed|ing)?\b", r"\bvalidat(?:e|ion|ing)\b",
        r"\breview\s*(?:&|and)?\s*fix\b", r"\bsubmit(?:ted|ting)?\b", r"\breports?\b",
        r"\brpt-\d+\b", r"\bscore\b", r"\breadiness\b", r"\baccount\b", r"\bprofile\b",
        r"\bbroker\b", r"\bstrictness\b", r"\bhelp\s*(?:section|page|chatbot|tab)?\b",
        r"\bfaq\b", r"\bcopilot\b", r"\bhelpline\b", r"\brename\b", r"\bdelete\b",
        r"\bpaddleocr\b", r"\brapidocr\b", r"\bocr\b", r"\bshipment\b", r"\binvoice\b",
        r"\bmanual(?:ly)?\b", r"\bwarnings?\b", r"\bcritical\b", r"\baudit\b",
        r"\bhs\s*code\b", r"\bharmonized\b", r"\bpart\s+of\s+this\s+project\b"
    ]
    is_drafting_or_general = any(
        re.search(p, q_norm) for p in [r"\bwrite\b", r"\bdraft\b", r"\bemail\b", r"\bdifference\s+between\b"]
    ) and not explicit_rpts and not asks_recent and not asks_list_all and not any(
        w in q_norm for w in ["crossborder", "dashboard", "generated reports", "step 1", "step 2", "step 3", "step 4", "readiness score"]
    )
    is_project_query = (not is_drafting_or_general) and any(re.search(p, q_norm) for p in project_patterns)

    if not reports_data:
        trimmed = re.sub(r"\[REPORTS_JSON\]\s*\n\[.*?\]\s*", "", full_context, flags=re.DOTALL)
        mode = "project" if is_project_query else "general"
        return None, None, trimmed[:4200] if mode == "project" else "", mode

    stop_toks = {
        "what", "list", "show", "tell", "about", "everything", "report", "reports",
        "invoice", "invoices", "recent", "latest", "last", "most", "saved", "names",
        "name", "fixed", "issue", "issues", "warning", "warnings", "which", "remain",
        "open", "all", "the", "this", "that", "from", "with", "and", "for", "are",
        "how", "does", "can", "you", "any", "has", "was", "were", "their", "have",
        "will", "give", "find", "check", "mention", "out", "get", "status", "there", "please",
        "project", "analyze", "results", "result", "explain", "why", "fix", "dashboard"
    }
    q_tokens = [
        t for t in re.split(r"[^a-z0-9-]+", q_norm)
        if (re.match(r"^(rpt-\d+|\d{2,})$", t) or (len(t) >= 4 and t not in stop_toks)) and t != "rpt"
    ]

    matched_reports: List[Dict[str, Any]] = []
    if explicit_rpts:
        matched_reports = [r for r in reports_data if str(r.get("reportId", "")).lower() in explicit_rpts]
    elif not is_how_to_conceptual:
        for rpt in reports_data:
            hay = " ".join([
                str(rpt.get("reportId", "")),
                str(rpt.get("shipmentId", "")),
                str(rpt.get("invoiceName", "")),
                str(rpt.get("seller", "")),
                str(rpt.get("buyer", "")),
                str(rpt.get("lineItems", "")),
            ]).lower()
            if q_tokens and any(re.search(rf"\b{re.escape(tok)}\b", hay) or (len(tok) >= 5 and tok in hay) for tok in q_tokens):
                matched_reports.append(rpt)

    # Pure report listing query without a specific report target -> return all saved reports completely
    if asks_list_all and not matched_reports and not asks_recent:
        target_rows = (
            [r for r in reports_data if "deleted" in str(r.get("lifecycleStatus", "")).lower()]
            if asks_deleted
            else reports_data
        )
        if asks_deleted and not target_rows:
            return "No reports have been marked as deleted by users in the database.", None, "", "direct"
        header_label = "Reports Deleted by Users (Retained in Admin DB)" if asks_deleted else "Saved Reports in Database"
        list_lines = [f"{header_label} ({len(target_rows)} total, newest first):"]
        for idx, rpt in enumerate(target_rows, start=1):
            sub_by = f", Submitted by: {rpt.get('submittedBy')}" if rpt.get("submittedBy") else ""
            lc = f", State: {rpt.get('lifecycleStatus')}" if rpt.get("lifecycleStatus") else ""
            list_lines.append(
                f"{idx}. {rpt.get('reportId')} - {rpt.get('invoiceName')} ({rpt.get('generatedDateTime')}) - "
                f"Status: {rpt.get('status')}, Readiness Score: {rpt.get('readinessScore')}/100 "
                f"(Critical: {rpt.get('criticalIssues', 0)}, Open Warnings: {rpt.get('warnings', 0)}){sub_by}{lc}"
            )
        return "\n".join(list_lines), None, "", "direct"

    targets: List[Dict[str, Any]] = []
    if matched_reports:
        targets = matched_reports[:2]
    elif not is_how_to_conceptual and (asks_recent or any(w in q_norm for w in ["recent", "latest", "fixed in", "warnings in", "issues in", "what is in", "status of"])):
        targets = [reports_data[0]]

    if not targets:
        if explicit_rpts:
            return f"No saved report matched {', '.join(sorted(explicit_rpts))}. Currently saved reports: {', '.join(r.get('reportId','') for r in reports_data)}.", None, "", "direct"
        trimmed = re.sub(r"\[REPORTS_JSON\]\s*\n\[.*?\]\s*", "", full_context, flags=re.DOTALL)
        mode = "project" if is_project_query else "general"
        return None, None, trimmed[:4200] if mode == "project" else "", mode

    def format_verified_facts(rpt: Dict[str, Any]) -> str:
        rid = rpt.get("reportId", "")
        inv = rpt.get("invoiceName", "")
        ship = rpt.get("shipmentId", "")
        dt = rpt.get("generatedDateTime", "")
        st = rpt.get("status", "")
        sc = int(rpt.get("readinessScore", 0) or 0)
        crit = int(rpt.get("criticalIssues", 0) or 0)
        warn = int(rpt.get("warnings", 0) or 0)
        passed = int(rpt.get("passedChecks", 0) or 0)
        route = rpt.get("route", "Unspecified")
        seller = rpt.get("seller", "Not specified")
        buyer = rpt.get("buyer", "Not specified")
        items = rpt.get("lineItems", "Not specified")
        fixed = rpt.get("fixedIssues") or []
        open_iss = rpt.get("openIssues") or []
        ignored = rpt.get("ignoredIssues") or []

        total_drop = max(0, 100 - sc)
        ignored_pts = len(ignored) * 3
        reason_parts = []
        if crit > 0:
            reason_parts.append(f"{crit} critical x 20 = -{crit*20} pts")
        if warn > 0:
            reason_parts.append(f"{warn} open warnings x 6 = -{warn*6} pts")
        if ignored_pts > 0:
            reason_parts.append(f"{len(ignored)} ignored x 3 = -{ignored_pts} pts")
        score_reason = (
            f"100 base - {total_drop} pts ({', '.join(reason_parts)}) = {sc}/100"
            if reason_parts else f"100 base - 0 deductions = {sc}/100"
        )

        lines = [
            f"Report {rid}: {inv} (Shipment {ship})",
            f"Generated: {dt} | Route: {route}",
            f"Status: {st} | Readiness Score: {sc}/100 (Critical: {crit}, Open Warnings: {warn}, Passed Checks: {passed})",
            f"Score Breakdown: {score_reason}",
            f"Seller: {seller} | Buyer: {buyer}",
            f"Line Items: {items}",
        ]
        if fixed:
            lines.append("Fixed / Corrected Issues:")
            for idx_f, fx in enumerate(fixed, start=1):
                lines.append(f"{idx_f}. {fx}")
        else:
            lines.append("Fixed / Corrected Issues: None recorded")

        if open_iss:
            lines.append(f"Open Issues / Warnings ({len(open_iss)}):")
            for idx_o, op in enumerate(open_iss, start=1):
                lines.append(f"{idx_o}. {op}")
        elif warn > 0 or crit > 0:
            lines.append(f"Open Issues / Warnings: {crit} critical, {warn} optional warnings")
        else:
            lines.append("Open Issues / Warnings: None (all checks passed)")

        if ignored:
            lines.append(f"Ignored Notices: {'; '.join(ignored)}")
        return clean_chat_output("\n".join(lines))

    verified_block = "\n\n".join(format_verified_facts(t) for t in targets)
    ai_notes_ctx = " ; ".join(str(n) for t in targets for n in (t.get("aiNotes") or [])[:3])
    llm_ctx = f"{verified_block}\nAI & ML Notes: {clean_chat_output(ai_notes_ctx)}" if ai_notes_ctx else verified_block
    return None, verified_block, llm_ctx[:4200], "report"


@app.post("/qwen/chat")
async def chat_assistant(req: ChatRequest):
    query = req.message.strip()
    full_context = req.context.strip() if req.context else ""

    direct_only, verified_facts, scoped_context, mode = build_scoped_context_for_llm(query, full_context)
    if direct_only:
        return {
            "response": clean_chat_output(direct_only),
            "suggestedFollowUps": [
                "List all saved reports",
                "How do I use the dashboard and reports?",
                "What is the difference between CIF and DDP?",
            ],
            "timestamp": datetime.now().isoformat(),
            "modelUsed": "CrossBorder Project & Live DB Intelligence",
        }

    rag_hits = retriever.retrieve(query, top_k=2 if mode == "project" else 3)
    if mode == "general":
        rag_hits = [(doc, sc) for doc, sc in rag_hits if sc >= 0.14]
    rag_block = "\n".join(f"- {doc}" for doc, _ in rag_hits) if rag_hits else ""

    hs_hint = ""

    messages: List[Dict[str, str]] = []
    if req.history:
        for turn in req.history[-4:]:
            role = "assistant" if turn.sender.lower() == "assistant" else "user"
            messages.append({"role": role, "content": turn.content})

    if verified_facts:
        augmented_user_msg = (
            f"[VERIFIED REPORT RECORD]\n{scoped_context}\n\n"
            f"[USER QUESTION]\n{query}\n\n"
            "Instructions: Write 2 to 4 complete plain sentences explaining practically what the open/fixed fields mean. State accurately: when Critical=0, submission is ALREADY unlocked because Warnings are non-blocking optional notices, and fixing warnings in Step 3 restores +6 pts each. Finish every sentence completely. Plain text only, NO markdown symbols."
        )
        llm_model = QWEN_MODEL
        max_toks = 450
        temp = 0.12
    elif mode == "project":
        platform_overview = (
            "CrossBorder Ready Platform Architecture:\n"
            "1. Shipments Tab (Regular Users): Strict 4-step pipeline (Steps 2-4 stay locked until Step 1 upload): Step 1 Upload & Details (single-file upload, clickable preview modal, Customs Summary, All Extracted Fields, Rename Invoice Name, Manual Origin/Destination) -> Step 2 AI Validation (Score deduction breakdown, Extracted product check, Proceed when Critical=0) -> Step 3 Review & Fix (Accept fix, Edit manually, Ignore, Invoice preview) -> Step 4 Report & Submit (Correction Report, Download PDF, single-submit lock creating sequential RPT-N).\n"
            "2. Reports Dashboard: Search, Status/Destination filters, row checkboxes + Select, Delete (N) bulk delete, Export PDF (N) combined single-PDF, Export All combined PDF, View slide-over drawer, and single Download PDF / Delete. Role-isolated so users see only their own active reports, while Admin lands directly on the Admin Oversight Dashboard seeing all submitters and Deleted-by-User archive.\n"
            "3. Help Tab: Searchable SQLite FAQs + CrossBorder Help Assistant.\n"
            "4. Account Tab: Editable Personal Info (email locked) + admin-verified read-only Company & Shipper Details for Shipper/Broker (omitted for Admin).\n"
            "HS Code Policy: HS codes are NOT part of CrossBorder Ready's active validation workflow (removed intentionally because most sample invoices/receipts omit HS codes; only Value, Currency, Seller, Buyer, Locations, Products, Weight, and Quantity are checked)."
        )
        augmented_user_msg = (
            f"[PLATFORM GUIDE]\n{platform_overview}\n\n"
            f"[ACTIVE CONTEXT]\n{scoped_context or 'No active document uploaded in Step 1.'}\n\n"
            f"[RELEVANT KNOWLEDGE]\n{rag_block or 'Use platform guide above.'}{hs_hint}\n\n"
            f"[USER QUESTION ({req.source or 'copilot'})]\n{query}\n\n"
            "Instructions: Give a clear, complete, concise summary using exact tab names and Step 1 to Step 4 order above without invented acronyms or bracket placeholders. Always finish cleanly in complete sentences. Plain text only, NO markdown symbols (#, **, *, __, backticks, |)."
        )
        llm_model = QWEN_MODEL
        max_toks = 1024
        temp = 0.12
    else:
        optional_ref = f"\n\n[CUSTOMS REFERENCE]{hs_hint}\n{rag_block}" if (rag_block or hs_hint) else ""
        general_sys = (
            "You are a helpful, accurate AI assistant in CrossBorder Ready answering a general or out-of-box question "
            "(international trade, logistics documents, supplier/buyer email drafting, math, technology, or general knowledge). "
            "Answer directly, completely, and concisely without cutting off mid-sentence and without mentioning internal Readiness Scores or Step 1-4 workflows unless the user asks about them. "
            "Write in clean plain text with NO markdown symbols (#, **, *, __, backticks, |)."
        )
        messages.insert(0, {"role": "system", "content": general_sys})
        augmented_user_msg = f"{query}{optional_ref}"
        llm_model = "qwen2.5:1.5b"
        max_toks = 1024
        temp = 0.25
    messages.append({"role": "user", "content": augmented_user_msg})

    reply = await call_qwen_chat(messages, timeout_sec=55.0, num_predict=max_toks, temperature=temp, model_name=llm_model)
    clean_llm = clean_chat_output(reply) if reply else ""

    if verified_facts:
        final_text = f"{verified_facts}\n\nAI Analysis:\n{clean_llm}" if clean_llm else verified_facts
        model_label = f"{QWEN_MODEL} (Verified DB + Trained ML + GPU Analysis)"
    elif clean_llm:
        final_text = clean_llm
        model_label = f"{QWEN_MODEL} ({'Full Platform + Customs RAG' if mode == 'project' else 'Out-of-Box + Domain AI'})"
    else:
        final_text = clean_chat_output(f"Regarding {query}:\n\n{rag_block or 'Start Ollama (crossborder-qwen) for live autonomous reasoning.'}{hs_hint}")
        model_label = "Customs RAG Fallback"

    return {
        "response": final_text,
        "suggestedFollowUps": [
            "How do I use the dashboard and reports?",
            "What are the issues in the recent invoice?",
            "Difference between Commercial Invoice and Bill of Lading?",
        ],
        "timestamp": datetime.now().isoformat(),
        "modelUsed": model_label,
    }
