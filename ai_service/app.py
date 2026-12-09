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
    "PHP": "₱",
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


def detect_currency_from_text(
    raw_text: str,
    hint: Optional[str] = None,
    structured_hint: bool = True,
) -> str:
    text = normalize_ocr_spacing(raw_text or "")
    lower = text.lower()

    # Priority 1: Explicit structured currency column/KV hint (from CSV/XLSX/KV)
    h_up = (hint or "").strip().upper()
    if structured_hint and h_up in CURRENCY_SYMBOLS and (h_up != "USD" or "$" in text or re.search(r"\busd\b", lower)):
        return h_up

    # Priority 2: Explicit currency symbols & ISO 3-letter codes FIRST (so '$1,475' beats company names like 'Euro Tech')
    if "₹" in text or re.search(r"\b(inr|rs\.?)\b", lower) or re.search(r"天\s*\d", text):
        return "INR"
    if "£" in text or re.search(r"\bgbp\b", lower) or re.search(r"amount\s*\(\s*[£e]\s*\)", lower):
        return "GBP"
    if "€" in text or re.search(r"\beur\b", lower):
        return "EUR"
    if "¥" in text or re.search(r"\bjpy\b", lower):
        return "JPY"
    if re.search(r"\b(cny|rmb)\b", lower):
        return "CNY"
    if re.search(r"\bcad\b", lower):
        return "CAD"
    if re.search(r"\baud\b", lower):
        return "AUD"
    if re.search(r"\bsgd\b", lower):
        return "SGD"
    if "$" in text or re.search(r"\busd\b", lower):
        return "USD"

    # Priority 2b: Spelled currency words ONLY if no symbol/ISO code was present
    if re.search(r"\brupees?\b", lower):
        return "INR"
    if re.search(r"\b(pounds?|pence|sterling)\b", lower):
        return "GBP"
    if re.search(r"\beuros?\b", lower):
        return "EUR"
    if re.search(r"\byen\b", lower):
        return "JPY"
    if re.search(r"\byuan\b", lower):
        return "CNY"
    if re.search(r"\bdollars?\b", lower):
        return "USD"

    # Priority 3: Regional PIN/postcode & city fallbacks
    if (
        (re.search(r"\bgst\b", lower) and re.search(r"\b[1-8]\d{5}\b", text))
        or re.search(r"\bmumbai\b|\bchennai\b|\bmadurai\b|\bmadural\b|\bbengaluru\b|\bbangalore\b|\bhyderabad\b|\bkolkata\b|\bnew\s+delhi\b|\bpanno\b", lower)
    ):
        return "INR"
    if (
        "₱" in text
        or re.search(r"\b(?:php|pesos?)\b", lower)
        or any(tok in lower for tok in ["marikina", "osca/pwd", "oscapwd", "quezon city", "makati", "manila"])
    ):
        return "PHP"
    if (
        re.search(r"(?:^|[\s,])([A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2})\b", text)
        or re.search(r"\.co\.uk\b|\bengland\b|\bwales\b|\bscotland\b|\bkent\b|\bsort\s*code\b", lower)
        or any(city in lower for city in ["manchester", "london", "birmingham", "liverpool", "leeds", "glasgow", "ashford"])
    ):
        return "GBP"

    # Priority 4: Unstructured LLM fallback hint ONLY if nothing in the document identified currency
    if not structured_hint and h_up in CURRENCY_SYMBOLS and (h_up != "USD" or "$" in text or re.search(r"\busd\b", lower)):
        return h_up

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
def normalize_ocr_spacing(text: str) -> str:
    """Restores missing spaces in crammed OCR strings without altering structured codes, abbreviations (GmbH), or decimals."""
    s = (text or "").strip()
    if not s:
        return ""
    s = re.sub(r"([,;:])([A-Za-z])", r"\1 \2", s)
    s = re.sub(r"([A-Za-z])&([A-Za-z])", r"\1 & \2", s)
    s = re.sub(r"([a-z]{2,})([A-Z][a-z]+)", r"\1 \2", s)
    s = re.sub(r"([a-z]{2,})([A-Z]{1,2}\d)", r"\1 \2", s)
    s = re.sub(r"([A-Z]{2,})and([A-Z]{2,}|\b)", r"\1 and \2", s)
    s = re.sub(r"([A-Z]{2,})(No\b)", r"\1 \2", s)
    s = re.sub(r"\b(Rupees)(in)(Word)", r"\1 \2 \3", s, flags=re.IGNORECASE)
    s = re.sub(r"\.(?=[A-Za-z]{2,})", ". ", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def run_spatial_ocr_detailed(
    img_bgr: np.ndarray,
) -> Tuple[List[str], List[Dict[str, Any]], List[float], List[List[Dict[str, Any]]]]:
    """
    Fast Adaptive Multi-Pass RapidOCR (~1-3s):
    Runs a balanced ~1100px target-dimension pass (mildly sharpened), and conditionally
    runs a LAB-CLAHE contrast recovery pass ONLY when confidence/density is low.
    """
    if ocr_engine is None or img_bgr is None:
        return [], [], [], []

    h, w = img_bgr.shape[:2]
    max_dim = max(h, w)
    # Keep working resolution balanced around 1050-1300px max side so ONNX CPU stays ~1-2.5s per image
    if max_dim < 950:
        scale1 = min(1.65, max(1.1, 1050.0 / float(max_dim)))
    elif max_dim > 1400:
        scale1 = 1350.0 / float(max_dim)
    else:
        scale1 = 1.0

    w1 = max(1, int(round(w * scale1)))
    h1 = max(1, int(round(h * scale1)))
    work_base = cv2.resize(img_bgr, (w1, h1), interpolation=cv2.INTER_CUBIC if scale1 > 1.0 else cv2.INTER_AREA) if scale1 != 1.0 else img_bgr
    blur = cv2.GaussianBlur(work_base, (0, 0), 1.0)
    work_p1 = cv2.addWeighted(work_base, 1.28, blur, -0.28, 0)

    res1, _ = ocr_engine(cv2.cvtColor(work_p1, cv2.COLOR_BGR2RGB))

    merged: List[Dict[str, Any]] = []

    def add_detection(box_pts, txt: str, conf: float, s: float):
        clean_t = (txt or "").strip()
        if not clean_t:
            return
        if conf < 0.28 and len(clean_t) <= 2 and not re.search(r"[A-Za-z0-9]", clean_t):
            return
        xs = [float(p[0]) / s for p in box_pts]
        ys = [float(p[1]) / s for p in box_pts]
        x1, x2 = min(xs), max(xs)
        y1, y2 = min(ys), max(ys)
        cx = sum(xs) / 4.0
        cy = sum(ys) / 4.0
        bw = x2 - x1
        bh = y2 - y1

        for existing in merged:
            ex_x1 = existing["x"]
            ex_x2 = existing["x"] + existing["bw"]
            ex_y1 = existing["y"]
            ex_y2 = existing["y"] + existing["bh"]
            overlap_x = min(ex_x2, x2) - max(ex_x1, x1)
            overlap_y = min(ex_y2, y2) - max(ex_y1, y1)
            min_bh = max(1.0, min(bh, existing["bh"]))
            max_bh = max(1.0, max(bh, existing["bh"]))
            same_row = (
                abs(existing["cy"] - cy) <= max(9.0, min_bh * 0.50)
                and overlap_y > min_bh * 0.48
            )
            close_center = abs(existing["cx"] - cx) < max(10.0, min(bw, existing["bw"]) * 0.55)
            horiz_overlap = overlap_x > min(bw, existing["bw"]) * 0.45
            if same_row and (close_center or horiz_overlap):
                should_replace = (
                    (len(clean_t) > len(existing["text"]) + 2 and conf >= 0.45)
                    or (len(clean_t) == len(existing["text"]) and conf > existing["conf"])
                    or (conf > existing["conf"] + 0.08 and len(clean_t) >= max(2, len(existing["text"]) - 2))
                )
                if should_replace:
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
            "x": x1,
            "y": y1,
            "bw": bw,
            "bh": bh,
            "text": clean_t,
            "conf": conf,
        })

    for box_pts, txt, conf in (res1 or []):
        add_detection(box_pts, txt, float(conf), float(scale1))

    # Conditional Pass 2: LAB-CLAHE contrast recovery on low-contrast, dim, or handwritten/low-confidence photos
    avg_pass_conf = (sum(d["conf"] for d in merged) / len(merged)) if merged else 0.0
    gray_img = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    gray_mean = float(np.mean(gray_img))
    gray_std = float(np.std(gray_img))
    if len(merged) < 18 or avg_pass_conf < 0.87 or gray_mean < 208.0 or gray_std < 52.0:
        try:
            scale2 = max(scale1, min(1.40, 1380.0 / float(max_dim))) if max_dim < 1380 else scale1
            if abs(scale2 - scale1) > 0.05:
                work_p2 = cv2.resize(img_bgr, (int(round(w * scale2)), int(round(h * scale2))), interpolation=cv2.INTER_CUBIC)
            else:
                work_p2 = work_base
            lab = cv2.cvtColor(work_p2, cv2.COLOR_BGR2LAB)
            l_ch, a_ch, b_ch = cv2.split(lab)
            clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
            l_eq = clahe.apply(l_ch)
            work_clahe = cv2.cvtColor(cv2.merge((l_eq, a_ch, b_ch)), cv2.COLOR_LAB2BGR)
            res2, _ = ocr_engine(cv2.cvtColor(work_clahe, cv2.COLOR_BGR2RGB))
            for box_pts, txt, conf in (res2 or []):
                add_detection(box_pts, txt, float(conf), float(scale2))
        except Exception:
            pass

    if not merged:
        return [], [], [], []

    merged.sort(key=lambda d: d["cy"])
    rows: List[List[Dict[str, Any]]] = []
    for item in merged:
        if rows:
            ref_y = sum(r["cy"] for r in rows[-1]) / len(rows[-1])
            ref_h = max(r["bh"] for r in rows[-1])
            if abs(item["cy"] - ref_y) <= max(4.0, ref_h * 0.45):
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
            if len(boxes_out) < 60:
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

    return spatial_lines, boxes_out, confs, rows


def run_spatial_ocr(img_bgr: np.ndarray) -> Tuple[List[str], List[Dict[str, Any]], List[float]]:
    s_lines, boxes_out, confs, _ = run_spatial_ocr_detailed(img_bgr)
    return s_lines, boxes_out, confs


_NON_PRODUCT_RE = re.compile(
    r"(?:"
    r"\b(?:sub\s*-?\s*total|subtotal|grand\s*-?\s*total|net\s*-?\s*total|net\s*(?:amount|payable)|"
    r"amount\s*payable|amount\s*due|balance\s*due|round\s*off|rounding|"
    r"(?:c|s|i|ut)?g[s5]t|v[a4]t|cess|tds|tcs|sales\s*tax|service\s*tax|"
    r"discount|rebate|labour|labor|amount\s+in\s+words|thank\s+you|"
    r"authorized\s+signatory|authori[sz]ed\s+signature|customer\s+signature|"
    r"item\s+description|particulars|unit\s+price|s\.?\s*no\.?|sr\.?\s*no\.?|sl\.?\s*no\.?|"
    r"bill\s*to|billed\s*to|ship\s*to|sold\s*to|deliver\s*to|invoice\s*no|invoice\s*date|gstin)\b"
    r"|\(\s*%?\s*\d{1,2}\s*%?\s*\)"
    r"|^total\s*(?:amount|value|inr|usd|eur|gbp)?$"
    r"|\btotal\s*[:|]"
    r"|\b(?:shipping|freight|delivery|courier|handling|packing|packaging|insurance)\s*(?:charges?|fee|cost)?$"
    r"|\btax(?:\s*(?:amount|rate|charges?|@|\())"
    r"|^tax$"
    r")",
    re.IGNORECASE,
)


def is_non_product_line(text: str) -> bool:
    """Returns True when text represents taxes (GST/CGST/SGST/VAT), totals, fees, headers, or OCR tax noise like '(%81) 1S5'."""
    s = (text or "").strip()
    if not s:
        return True
    low = re.sub(r"\s+", " ", s.lower())
    if _NON_PRODUCT_RE.search(low):
        return True
    alpha_chars = len(re.findall(r"[A-Za-z]", s))
    if "%" in s and alpha_chars <= 5:
        return True
    if re.search(r"\(\s*%\s*\d+", s):
        return True
    if alpha_chars == 0:
        return True
    return False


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
    if not s:
        return None
    # If multiple whitespace-separated numbers appear (e.g. merged HSN + Rate + Amount: '1982169351 6975400'), take the LAST column token
    if re.search(r"\d\s+\d", s) and not re.match(r"^\d{1,3}(?:\s\d{3})+(?:\.\d+)?$", s):
        toks = [t for t in s.split() if re.search(r"\d", t)]
        if len(toks) > 1:
            s = toks[-1]
    # Strip RapidOCR ₹->天 artifact, Indian Rupee '/=00' / '-0' / '-00' / '=00' / '240-' suffixes, and OCR o/c in decimals
    s = s.replace("天", "")
    s = re.sub(r"(?<=\d)\s*[/=_]+\s*0{0,2}\s*[-–—]?\s*$", "", s)
    s = re.sub(r"(?<=\d)\s*[-–—]+\s*0{1,2}\s*$", "", s)
    s = re.sub(r"[-–—]+\s*[a-zA-Z]?\s*$", "", s)
    s = re.sub(r"(?<=\d)\.[cC0oO]{2}\.[0oO]{2}\b", "00.00", s)
    s = re.sub(r"(?<=\d)[.,:][cC0oO][0oO]\b", ".00", s)
    s = re.sub(r"(?<=\d):(?=\d{2}\b)", ".", s)
    if re.match(r"^[\d.,\s]+[oO]{1,2}$", s):
        s = re.sub(r"[oO]", "0", s)
    elif re.match(r"^\d{2,}[cCoO]$", s):
        s = s[:-1] + "0"
    cleaned = re.sub(r"[^\d.]", "", s.replace(",", ""))
    if not cleaned:
        return None
    if cleaned.count(".") > 1:
        parts = cleaned.split(".")
        cleaned = "".join(parts[:-1]) + "." + parts[-1]
    cleaned = cleaned.strip(".")
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def map_kv_into_core(k: str, v: str, core: Dict[str, Any]):
    h = k.lower().strip()
    h_norm = re.sub(r"[\s_-]+", "", h)
    val = v.strip()
    if not val:
        return

    is_tax_id = any(t in h_norm for t in ["gstin", "gstno", "gstnumber", "gstid", "taxid", "vatid", "vatreg", "regno"]) or h_norm in {"pan", "tin", "cin"}
    is_contact = any(t in h_norm for t in ["phone", "tel", "mobile", "mob", "fax", "email", "mail", "signature", "signatory"]) or h_norm == "ph"

    # Repair common OCR corruptions in invoice key names (works for CamelCase, snake_case, and space-separated keys)
    if any(t in h_norm for t in ["invoiceno", "invoicenumber", "invoiceid", "docid", "irvoicen", "nvmicen", "invoicen"]) or h_norm in {"invoice", "inv", "no", "billno"}:
        if not core["invoice_number"]:
            core["invoice_number"] = val
    elif "invoicedate" in h_norm or h_norm == "date":
        if not core["invoice_date"]:
            cleaned_dt = re.sub(r"(?<=\d)[lI|](?=\d)", "/", val).lstrip("_.- ")
            cleaned_dt = re.sub(r"(?<=[/\-])[sS](?=[/\-])", "5", cleaned_dt)
            has_digits = len(re.findall(r"\d", cleaned_dt)) >= 4
            has_month = bool(re.search(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b", cleaned_dt, re.IGNORECASE))
            if has_digits or has_month:
                core["invoice_date"] = cleaned_dt
    elif any(t in h_norm for t in ["selleraddress", "exporteraddress", "shipperaddress", "vendoraddress"]):
        if not core["seller_address"]:
            core["seller_address"] = val
    elif any(t in h_norm for t in ["buyeraddress", "consigneeaddress", "importeraddress", "customeraddress"]):
        if not core["buyer_address"]:
            core["buyer_address"] = val
    elif not is_tax_id and not is_contact and any(t in h_norm for t in ["seller", "exporter", "shipper", "vendor"]):
        if not core["seller_name"]:
            core["seller_name"] = val
    elif not is_tax_id and not is_contact and any(t in h_norm for t in ["buyer", "consignee", "importer", "namecustomer", "customername", "customer", "billto", "shipto", "soldto"]):
        if not core["buyer_name"]:
            core["buyer_name"] = val
    elif any(t in h_norm for t in ["origincountry", "countryoforigin", "sourcecountry", "origin"]):
        if not core["origin_country"]:
            core["origin_country"] = val
    elif any(t in h_norm for t in ["destinationcountry", "countryofdestination", "destcountry", "destination"]):
        if not core["destination_country"]:
            core["destination_country"] = val
    elif any(t in h_norm for t in ["portofloading", "loadingport", "sourceport"]):
        if not core["origin_country"]:
            core["origin_country"] = val
    elif any(t in h_norm for t in ["portofdischarge", "dischargeport", "destport"]):
        if not core["destination_country"]:
            core["destination_country"] = val
    elif any(t in h_norm for t in ["description", "item", "product", "goods", "merchandise", "commodity", "jobref"]):
        if not core["description"]:
            core["description"] = val
    elif any(t in h_norm for t in ["hscode", "harmonized", "tariff"]) or h_norm == "hs":
        if not core["hs_code"]:
            core["hs_code"] = val
    elif "currency" in h_norm or h_norm == "curr":
        if not core["currency"]:
            core["currency"] = val.upper()[:6]
    elif "subtotal" in h_norm:
        num = parse_number(val)
        if num is not None and num > 0:
            core["subtotal"] = num
    elif not is_tax_id and any(t in h_norm for t in ["cgst", "sgst", "igst", "utgst", "gst", "vat", "taxamount", "tax"]):
        num = parse_number(val)
        if num is not None and num > 0:
            core["tax_amount"] = round(core.get("tax_amount", 0.0) + num, 2) if any(p in h_norm for p in ["cgst", "sgst"]) else num
    elif any(t in h_norm for t in ["totalamount", "declaredvalue", "declaredtotalvalue", "totalopenamount", "grandtotal", "netpayable", "amountpayable"]) or h_norm in {"total", "amount"}:
        num = parse_number(val)
        if num is not None and num > 0:
            core["total_amount"] = num
    elif any(t in h_norm for t in ["grossweight", "weight", "gross", "mass"]) and "net" not in h_norm:
        num = parse_number(val)
        if num is not None and num > 0:
            core["gross_weight"] = num
    elif any(t in h_norm for t in ["quantity", "qty", "units", "totalquantity"]):
        num = parse_number(val)
        if num is not None and num > 0:
            core["quantity"] = int(round(num))


def extract_products_deterministic(spatial_lines: List[str], detected_currency: str) -> List[Dict[str, Any]]:
    """Parses tabular item lines from OCR/text/XLSX/DOCX rows, skipping all GST/tax/subtotal/total/fee rows."""
    products: List[Dict[str, Any]] = []
    in_table = False
    table_ended = False

    _header_markers = [
        "item description", "particulars", "articles", "description of goods",
        "s.no", "sr.no", "sr. no", "sl.no", "unit price", "rate (", "qty pcs"
    ]
    _stop_markers = [
        "sub total", "subtotal", "sub-total", "grand total", "net payable", "amount payable",
        "total amount due", "totalamount due", "total sales", "amount due", "less: vat", "less:vat",
        "add: vat", "add:vat", "vatable", "vat-exempt", "zero rated",
        "amount in words", "rupees in word", "rupeesinword", "rupees in words", "customer signature",
        "authorized signatory", "authori", "receiver's signature", "received in good order",
        "thank you", "cgst", "sgst", "igst", "gst (", "gst:", "vat (", "labour:", "labor:"
    ]
    _unit_cell_re = re.compile(
        r"^(?:pc\.?|pcs\.?|gal\.?|gals\.?|liter|liters|ltr|ltrs|kilo|kdo|kg|kgs|g|gm|gms|ml|"
        r"box|boxes|pkt|pkts|yd|yds|mtr|mtrs|nos|no|unit|units|set|sets|price|qty|qry|rs\.?|p\.?)$",
        re.IGNORECASE,
    )
    _qty_unit_re = re.compile(
        r"^\s*\d+(?:\.\d+)?\s*(?:kg|kgs|g|gm|gms|l|ltr|ml|pcs\.?|pc\.?|nos|no|unit|units|box|boxes|pkts|pkt|set|sets|sel)\s*$",
        re.IGNORECASE,
    )
    _pure_num_re = re.compile(
        r"^\s*[₹$€£₱天]?\s*(?:[\d,]+(?:[.:][\dcCoO]{1,2})*|[\d.,]+[oO]{1,2}|\d{2,}[cC])\s*[-–—]{0,2}\s*[mM]?(?:\s*/\s*\w+)?\s*$"
    )
    decimal_row_count = 0

    for line in spatial_lines:
        if table_ended:
            break
        plain = normalize_ocr_spacing(re.sub(r"\s*\|\s*", " ", line).strip())
        low = plain.lower()
        if not plain:
            continue

        if any(hdr in low for hdr in _header_markers) or ("item" in low and ("qty" in low or "amount" in low or "price" in low)):
            in_table = True
            continue

        if re.search(r"rupees\s*in\s*words?|amount\s*in\s*words?|in\s*words\s*:", low) or any(re.search(rf"\b{re.escape(st)}\b" if st.isalpha() else re.escape(st), low) for st in _stop_markers):
            if products or any(st in low for st in ["sub total", "subtotal", "sub-total", "total amount due", "amount in words", "rupees in word", "rupeesinword", "authorized signatory", "customer signature", "thank you"]) or re.search(r"rupees\s*in\s*word", low):
                table_ended = True
                break
            continue
        # Only end table on explicit Total/Tax/Discount/Fee summary rows (NEVER on lone wrapped numbers like '230')
        if len(products) > 0 and re.match(r"^(?:total|grand\s*total|sub\s*total|tax|gst|vat|discount|shipping|freight|delivery)\b", low):
            table_ended = True
            break

        if "|" in line:
            parts = [p.strip() for p in line.split("|") if p.strip()]
        elif re.search(r"\t|\s{2,}", line):
            parts = [p.strip() for p in re.split(r"\t|\s{2,}", line) if p.strip()]
        else:
            continue

        if len(parts) < 2:
            continue

        last_cell = parts[-1]
        has_dec_amt = bool(re.search(r"\d[.:]\d{2}\b", last_cell))
        amt = parse_number(last_cell)
        if amt is None or amt <= 0:
            continue
        if not has_dec_amt and not (in_table and (len(parts) >= 3 or (len(parts) == 2 and amt >= 10.0))):
            continue
        if not in_table and any(meta in low for meta in ["invoice no", "gstin", "panno", "pan no", "ph:", "phone", "date", "bill to", "ship to", "bill no", "total value", "specialist in"]):
            continue

        in_table = True

        start_idx = 0
        if len(parts) >= 3 and re.match(r"^(?:#?\d{1,3}[.)]?|<s|qry|qty)$", parts[0], re.IGNORECASE):
            start_idx = 1

        name_parts: List[str] = []
        unit_parts: List[str] = []
        num_cells: List[Tuple[str, float, bool]] = []
        qty_str = ""
        rate_str = ""

        for cell in parts[start_idx:-1]:
            if re.match(r"^0\d{2,}$", cell.strip()):
                # Ignore zero-padded crossed-out / reference fragments like '0023' or '0027'
                continue
            if _qty_unit_re.match(cell):
                qty_str = cell
            elif _unit_cell_re.match(cell):
                if cell.lower().rstrip(".") not in {"price", "rs", "p", "qty", "qry"}:
                    unit_parts.append(cell)
            elif _pure_num_re.match(cell):
                val = parse_number(cell)
                if val is not None and val > 0:
                    num_cells.append((cell, val, "." in cell or "/" in cell or ":" in cell))
            else:
                name_parts.append(cell)

        name = normalize_ocr_spacing(" ".join(name_parts)).strip()
        name = re.sub(r"^(?:#?\d{1,2}[.)]|<s)\s*(?=[A-Za-z])", "", name, flags=re.IGNORECASE).strip()
        # Strip leaked trailing Price/Rate header word or trailing dash-rate stuck inside OCR name box
        name = re.sub(r"\s+(?:Price|Rate|Rs\.?)\s*$", "", name, flags=re.IGNORECASE).strip()
        m_trail_rate = re.match(r"^(.+?)\s+(\d{2,5})\s*[-–—]$", name)
        if m_trail_rate:
            tr_val = parse_number(m_trail_rate.group(2))
            if tr_val and amt > 0 and (abs(tr_val - amt) < 2.0 or abs(round(amt / tr_val) * tr_val - amt) < 2.0):
                name = m_trail_rate.group(1).strip()
                if not rate_str:
                    rate_str = m_trail_rate.group(2)

        if not name or is_non_product_line(name) or is_non_product_line(plain):
            continue
        if re.match(r"^[\d\s.:,/-]+$", name):
            continue

        toks = name.split()
        if len(toks) >= 2 and toks[-1].lower() == toks[0].lower():
            name = " ".join(toks[:-1])

        qty_num = parse_number(qty_str) if qty_str else None
        if len(num_cells) >= 2:
            c0_raw, c0_val, c0_dec = num_cells[0]
            c1_raw, c1_val, c1_dec = num_cells[1]
            if abs(c0_val - c1_val) < 0.01 and abs(c0_val * c1_val - amt) > max(1.0, amt * 0.05):
                # Duplicate Rate box across OCR passes: treat as single Rate, not Qty = Rate!
                num_cells = [num_cells[1]]
            elif not c0_dec and c1_dec:
                qty_str = qty_str or c0_raw
                qty_num = qty_num or c0_val
                rate_str = c1_raw
            elif c0_dec and not c1_dec and abs(c0_val * c1_val - amt) <= max(1.0, amt * 0.03):
                rate_str = c0_raw
                qty_str = qty_str or c1_raw
                qty_num = qty_num or c1_val
            else:
                qty_str = qty_str or c0_raw
                qty_num = qty_num or c0_val
                rate_str = c1_raw
        if len(num_cells) == 1:
            c0_raw, c0_val, c0_dec = num_cells[0]
            # Repair dropped decimal in amt when c0 is the Rate (e.g. Rate 485 | Amt 48500 -> 485.00; Rate 836 | Amt 8367 -> 836.0)
            if amt >= 1000 and str(int(round(amt))).endswith("00") and c0_val > 0 and abs((amt / 100.0) - c0_val) <= max(1.0, c0_val * 0.05):
                amt = round(amt / 100.0, 2)
                rate_str = c0_raw
                qty_num = qty_num or 1.0
            elif c0_val >= 50 and amt > c0_val * 5 and int(round(amt)) // 10 == int(round(c0_val)):
                amt = float(c0_val)
                rate_str = c0_raw
                qty_num = qty_num or 1.0
            else:
                # Check if c0 behaves as Unit Price / Rate (amt / c0 is clean integer 1..100, e.g. 900/450=2, 3000/600=5, 240/240=1)
                ratio = (amt / c0_val) if c0_val > 0 else 0.0
                if 1.0 <= ratio <= 100.0 and abs(ratio - round(ratio)) < 0.04 and (c0_dec or "/" in c0_raw or c0_val >= 25 or ratio == 1.0):
                    rate_str = c0_raw
                    if not qty_num:
                        qty_num = round(ratio)
                        qty_str = str(int(qty_num))
                elif 1 <= c0_val <= 10000 and amt >= c0_val:
                    qty_str = qty_str or c0_raw
                    qty_num = qty_num or c0_val

        # Only fix dropped decimal on rightmost amount if earlier rows in the SAME table genuinely used decimals
        if has_dec_amt:
            decimal_row_count += 1
        elif decimal_row_count >= 2 and amt >= 2000 and str(int(round(amt))).endswith("00") and "-" not in last_cell and not rate_str:
            amt = round(amt / 100.0, 2)
        elif amt >= 100000 and re.search(r"[147][047]?0$", str(int(round(amt)))):
            # Strip handwritten Indian '/=00' misread as trailing '400'/'140'/'100'/'700' (e.g. '6975400' -> '6975', '2180140' -> '2180')
            amt = float(int(round(amt)) // 1000)

        # Guard against unspaced >=9-digit HSN+Rate+Amount glues (e.g. '19821693569337' -> ~6935)
        if amt >= 100_000_000:
            s_big = str(int(round(amt)))
            amt = float(int(s_big[-5:-1])) if len(s_big) >= 6 and s_big.endswith(("7", "4", "1", "0")) else float(int(s_big[-4:]))

        final_qty = qty_num if (qty_num is not None and qty_num > 0) else 1.0
        qty_disp = qty_str or (str(int(final_qty)) if float(final_qty).is_integer() else str(final_qty))
        if unit_parts and qty_disp.isdigit():
            qty_disp = f"{qty_disp} {unit_parts[0]}"
        rate_num = parse_number(rate_str) if rate_str else None
        unit_price = round(rate_num if (rate_num and rate_num > 0) else (amt / final_qty if final_qty > 0 else amt), 2)

        products.append({
            "productIndex": len(products) + 1,
            "description": name,
            "quantity": final_qty,
            "quantityText": qty_disp,
            "rate": rate_str,
            "unitPrice": unit_price,
            "totalPrice": round(amt, 2),
            "currency": detected_currency,
        })
    return products


def _clean_party_meta_text(line: str, all_fields: Optional[Dict[str, str]] = None, role_prefix: str = "seller") -> str:
    """Strips Ph/Phone/Tel/Email/GSTIN/PAN fragments out of letterhead/party strings while saving them to all_fields."""
    s = normalize_ocr_spacing(line)
    if not s:
        return ""
    for rx, fk in [
        (r"\b(?:ph|phone|tel|mob|mobile)\s*[:.\-]?\s*(\+?[\d\s\-()]{7,18})", f"{role_prefix}_phone"),
        (r"\b(?:gstin|gst\s*no|vat\s*reg\s*no\.?|vat\s*no)\s*[:.\-]?\s*([A-Z0-9\s]{6,20})", f"{role_prefix}_gstin"),
        (r"\b(?:pan\s*no\.?|pan)\s*[:.\-]?\s*([A-Z]{5}\d{4}[A-Z])", f"{role_prefix}_pan"),
        (r"\b(?:e-?mail)\s*[:.\-]?\s*([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})", f"{role_prefix}_email"),
    ]:
        m = re.search(rx, s, re.IGNORECASE)
        if m:
            if all_fields is not None and m.group(1).strip():
                all_fields.setdefault(fk, m.group(1).strip())
            s = re.sub(rx, "", s, flags=re.IGNORECASE).strip(" |,-;:")
    # Strip standalone 10-digit Indian mobile numbers (including comma pairs & icon prefix 'O9871872582, 9873018181') or UK landlines
    s = re.sub(r"\b[OCoc]?[6-9]\d{9}(?:\s*,\s*[OCoc]?[6-9]\d{9})*\b|\b0\d{3,4}\s*\d{3}\s*\d{3,4}\b", "", s).strip(" |,-;:")
    return re.sub(r"\s{2,}", " ", s).strip(" |,-;:")


def extract_layout_parties_and_totals(
    raw_lines: List[str],
    spatial_rows: List[List[Dict[str, Any]]],
    core: Dict[str, Any],
    all_fields: Dict[str, str],
) -> None:
    """
    Layout-aware deterministic extraction for top letterhead Seller, multi-line column-aligned
    Buyer / Bill To / Sold To / M/s. blocks, and financial summary rows (Sub Total, GST/VAT/Tax, Total Amount Due).
    """
    if not raw_lines:
        return

    _doc_titles = {
        "invoice", "lnvoice", "1nvoice", "tax invoice", "taxinvoice", "commercial invoice", "proforma invoice",
        "sales invoice", "receipt", "bill", "job sheet", "jobsheet", "packing list", "quotation", "estimate", "cash memo",
    }
    _doc_title_re = re.compile(r"^(?:(?:tax\s*|sales\s*|commercial\s*|proforma\s*)?[il1]nv[o0][il1]ce|job\s*sheet)\b", re.IGNORECASE)
    _party_stop_re = re.compile(
        r"\b(?:s\.?\s*no\.?|sr\.?\s*no\.?|item\s*description|description|particulars|articles|qty|qry|quantity|unit(?:\s*price)?|amount|"
        r"invoice\s*no|invoice\s*number|bill\s*no|invoice\s*date|date\s*:|checked\s*by|p\.?\s*o\.?\s*no|terms|work\s*carried|"
        r"contact\s*:|postcode\s*:|tel\s*:|bank\s*details|sub\s*total|subtotal|amount\s*in\s*words|rupees\s*in\s*word|rupeesinword)\b",
        re.IGNORECASE,
    )
    _form_noise_re = re.compile(
        r"\b(?:business\s*style|osca/?pwd|oscapwd|sc/?pwd|checked\s*by|p\.?\s*o\.?\s*no|terms|tin\b)\b",
        re.IGNORECASE,
    )
    _buyer_anchor_re = re.compile(
        r"^(?:bill\s*to|billed\s*to|ship\s*to|sold\s*to\s*m?|deliver\s*to|consignee|buyer|customer(?:\s*name)?|importer|m/?s\.{0,2}|to(?=\s*[:\-]))\s*[:\-]?\s*(.*)$",
        re.IGNORECASE,
    )
    _seller_anchor_re = re.compile(
        r"^(?:seller|exporter|shipper|vendor|from|billed\s*by|issued\s*by)\s*[:\-]?\s*(.*)$",
        re.IGNORECASE,
    )

    def _clean_form_tokens(txt: str) -> str:
        t = re.sub(r"\b(?:business\s*style|osca/?pwd\s*(?:id\s*no\.?)?|sc/?pwd\s*sig\.?|checked\s*by|address|tin)\b", "", txt, flags=re.IGNORECASE)
        return normalize_ocr_spacing(re.sub(r"\s*,\s*,+", ", ", t).strip(" |,-;:"))

    if spatial_rows:
        all_xs = [tok["x"] for r in spatial_rows for tok in r]
        all_x2s = [tok["x"] + tok["bw"] for r in spatial_rows for tok in r]
        page_left = min(all_xs) if all_xs else 0.0
        page_right = max(all_x2s) if all_x2s else 1000.0
        page_mid = page_left + (page_right - page_left) * 0.52

        letterhead_lines: List[str] = []
        specialty_lines: List[str] = []
        for row in spatial_rows[:10]:
            row_plain = normalize_ocr_spacing(" ".join(tok["text"] for tok in row).strip())
            row_low = row_plain.lower()
            if any(k in row_low for k in ["sales invoice", "bill to", "ship to", "sold to", "consignee", "buyer", "customer", "m/s", "invoice no", "bill no", "s.no", "sr. no", "particulars", "articles", "description", "address:", "work carried"]) or re.match(r"^to\s*:", row_low):
                break
            if re.match(r"^(?:specialist\s*in|furniture,?\s*pop)\b", row_low):
                specialty_lines.append(row_plain)
                continue
            left_parts: List[str] = []
            for tok in row:
                tok_norm = normalize_ocr_spacing(tok["text"])
                tok_low = tok_norm.lower()
                if tok_low in _doc_titles or _doc_title_re.match(tok_low):
                    continue
                if re.match(r"^(?:date|checked\s*by)\b", tok_low):
                    continue
                cleaned = _clean_party_meta_text(tok_norm, all_fields, "seller")
                # Skip top-right standalone invoice/phone numbers (e.g. '11473' or '9022418585') from letterhead address
                if cleaned and not re.match(r"^(?:ph|phone|tel|gstin|pan|email|№|no\.?)\b", cleaned, re.IGNORECASE) and not re.match(r"^\d{4,10}$", cleaned):
                    left_parts.append(cleaned)
            joined = normalize_ocr_spacing(" ".join(left_parts).strip(" ,-"))
            if joined and joined.lower() not in _doc_titles and not _doc_title_re.match(joined.lower()):
                letterhead_lines.append(joined)

        if specialty_lines:
            all_fields.setdefault("business_specialty", " ".join(specialty_lines))

        if letterhead_lines:
            # Drop leading 1-3 letter logo monograms (e.g. 'BA', 'SS') when a full company name follows
            if len(letterhead_lines) >= 2 and len(letterhead_lines[0].strip()) <= 3 and letterhead_lines[0].strip().isalpha():
                letterhead_lines = letterhead_lines[1:]
            # Prefer full company line over short person nickname when both appear at top (e.g. 'Samsuddin' then 'SAMSUDDIN SIDDIQUI')
            if len(letterhead_lines) >= 2 and len(letterhead_lines[0].split()) == 1 and letterhead_lines[0].lower() in letterhead_lines[1].lower():
                letterhead_lines = letterhead_lines[1:]
            if not core["seller_name"]:
                s_name = re.sub(r"^\s*[A-Z]{2,3}\s+(?=[A-Z]{4,})", "", letterhead_lines[0]).strip()
                core["seller_name"] = s_name
            if not core["seller_address"] and len(letterhead_lines) > 1:
                addr_cands = [ln for ln in letterhead_lines[1:4] if ln.lower() not in {"inew", "new"}]
                if addr_cands:
                    core["seller_address"] = ", ".join(addr_cands).strip(" ,")

        def extract_spatial_block(anchor_rx: re.Pattern, target_name_k: str, target_addr_k: str):
            role = "buyer" if "buyer" in target_name_k else "seller"
            for r_idx, row in enumerate(spatial_rows):
                for tok_idx, tok in enumerate(row):
                    m = anchor_rx.match(tok["text"].strip())
                    if not m:
                        continue
                    anchor_x = tok["x"]
                    on_left_col = tok["cx"] < page_mid
                    collected: List[str] = []
                    inline_rest = m.group(1).strip()
                    # Handle M/s. | Bvc Logistics Pvt Ltd in adjacent pipe token on the SAME row!
                    if not inline_rest and tok_idx + 1 < len(row):
                        nxt_tok = row[tok_idx + 1]
                        if (not on_left_col or nxt_tok["cx"] < page_mid * 1.15) and not _party_stop_re.search(nxt_tok["text"]):
                            inline_rest = nxt_tok["text"].strip()

                    if inline_rest and not re.match(r"^(?:invoice|bill\s*no|date|checked\s*by)\b", inline_rest, re.IGNORECASE):
                        cleaned_inline = _clean_form_tokens(_clean_party_meta_text(inline_rest, all_fields, role))
                        if cleaned_inline and len(cleaned_inline) > 1:
                            collected.append(cleaned_inline)

                    for sub_row in spatial_rows[r_idx + 1 : r_idx + 7]:
                        sub_col_toks: List[str] = []
                        stop_block = False
                        for st in sub_row:
                            same_side = (st["x"] < page_mid * 0.95) if on_left_col else (st["cx"] >= page_mid * 0.85)
                            if not same_side:
                                continue
                            st_txt = st["text"].strip()
                            if _party_stop_re.search(st_txt) or _buyer_anchor_re.match(st_txt) or _seller_anchor_re.match(st_txt):
                                stop_block = True
                                break
                            if re.match(r"^[A-Za-z\s]{2,20}\s*[:=]\s*.+$", st_txt) and not re.match(r"^(?:addr|address|ph|phone|gstin|date)\b", st_txt, re.IGNORECASE):
                                stop_block = True
                                break
                            sub_col_toks.append(st_txt)
                        if stop_block and not sub_col_toks:
                            break
                        row_txt = _clean_form_tokens(_clean_party_meta_text(" ".join(sub_col_toks), all_fields, role))
                        if row_txt and not _form_noise_re.fullmatch(row_txt) and len(row_txt) > 1:
                            collected.append(row_txt)
                        if stop_block:
                            break

                    if collected:
                        if not core[target_name_k]:
                            core[target_name_k] = collected[0]
                        if not core[target_addr_k] and len(collected) > 1:
                            core[target_addr_k] = ", ".join(collected[1:5]).strip(" ,")
                    return

        extract_spatial_block(_buyer_anchor_re, "buyer_name", "buyer_address")
        if not core["seller_name"]:
            extract_spatial_block(_seller_anchor_re, "seller_name", "seller_address")

    else:
        for idx, ln in enumerate(raw_lines):
            seg0 = ln.split("|")[0].strip()
            m_b = _buyer_anchor_re.match(seg0)
            if m_b and (not core["buyer_name"] or not core["buyer_address"]):
                collected: List[str] = []
                if m_b.group(1).strip():
                    c0 = _clean_form_tokens(_clean_party_meta_text(m_b.group(1).strip(), all_fields, "buyer"))
                    if c0 and len(c0) > 1:
                        collected.append(c0)
                for nxt in raw_lines[idx + 1 : idx + 5]:
                    nxt0 = nxt.split("|")[0].strip()
                    if not nxt0 or _party_stop_re.search(nxt0):
                        break
                    if re.match(r"^[A-Za-z][A-Za-z0-9\s]{1,22}\s*[:=]", nxt0):
                        break
                    c_nxt = _clean_form_tokens(_clean_party_meta_text(nxt0, all_fields, "buyer"))
                    if c_nxt and len(c_nxt) > 1:
                        collected.append(c_nxt)
                if collected:
                    if not core["buyer_name"]:
                        core["buyer_name"] = collected[0]
                    if not core["buyer_address"] and len(collected) > 1:
                        core["buyer_address"] = ", ".join(collected[1:4]).strip(" ,")
                break

        if not core["seller_name"]:
            top_lines: List[str] = []
            for ln in raw_lines[:6]:
                seg0 = ln.split("|")[0].strip()
                low0 = seg0.lower()
                if low0 in _doc_titles or _party_stop_re.search(low0) or _buyer_anchor_re.match(seg0):
                    break
                if re.match(r"^[A-Za-z][A-Za-z0-9\s._-]{1,25}\s*[:=]", seg0):
                    break
                c_top = _clean_party_meta_text(seg0, all_fields, "seller")
                if c_top and c_top.lower() not in _doc_titles:
                    top_lines.append(c_top)
            if top_lines:
                core["seller_name"] = top_lines[0]
                if not core["seller_address"] and len(top_lines) > 1:
                    core["seller_address"] = ", ".join(top_lines[1:4]).strip(" ,")

    # Invoice number fallback from top header rows (e.g. 'Bill No. | 287', 'Invoice No. | 004', 'LITE | 11473')
    if not core["invoice_number"]:
        for r_i, ln in enumerate(raw_lines[:10]):
            if re.search(r"\bdate\b", ln, re.IGNORECASE) and not re.search(r"\b(?:bill|invoice)\s*no\b", ln, re.IGNORECASE):
                continue
            m_bn = re.search(r"\b(?:bill|invoice)\s*no\.?\s*[:|\-\s]*([A-Z0-9-]{2,14})\b", ln, re.IGNORECASE)
            if m_bn:
                cand = m_bn.group(1).strip()
                if not re.search(r"\d{9,11}", cand):
                    core["invoice_number"] = cand
                    break
            elif re.search(r"\b(?:bill|invoice)\s*no\.?\s*$", ln, re.IGNORECASE) and r_i + 1 < len(raw_lines):
                m_nxt = re.search(r"(?:\|\s*|^)([A-Z0-9-]{2,10})\s*$", raw_lines[r_i + 1].strip())
                if m_nxt and not re.search(r"\d{9,11}", m_nxt.group(1)):
                    core["invoice_number"] = m_nxt.group(1).strip()
                    break
        if not core["invoice_number"]:
            for ln in raw_lines[:5]:
                m_top_num = re.search(r"\|\s*(\d{3,7})\s*$", ln)
                if m_top_num:
                    core["invoice_number"] = m_top_num.group(1)
                    break

    # Financial summary capture (Sub Total, GST/VAT/Tax, Grand Total / TOTAL AMOUNT DUE)
    sub_idx = -1
    tot_idx = -1
    strong_total_found = False
    for r_i, ln in enumerate(raw_lines):
        plain = normalize_ocr_spacing(re.sub(r"\s*\|\s*", " ", ln).strip())
        plain_sep = re.sub(r"([A-Za-z])(\d{3,})", r"\1 \2", plain)
        low = plain_sep.lower()
        nums = [parse_number(m.group(0)) for m in re.finditer(r"[₹$€£₱天]?\s*(?:[\d,]+[.:][\dcCoO]{1,2}|\d{3,7}(?:\s*[/=_]*[-–—]*\s*0{0,2})?)\b", plain_sep)]
        nums = [n for n in nums if n is not None and n > 0]
        if not nums:
            continue
        last_num = nums[-1]

        if re.search(r"\b(?:quantity|qty|units|gross\s*weight|net\s*weight|weight)\b", low):
            continue
        if re.search(r"\b(?:sub\s*-?\s*total|subtotal|amount\s*due|total\s*before\s*(?:gst|tax))\b", low) and "total amount" not in low:
            sub_idx = r_i
            if last_num >= 10000 and str(int(round(last_num))).endswith("7") and re.search(r"before\s*(?:gst|tax)", low):
                last_num = float(int(round(last_num)) // 10)
            core["subtotal"] = last_num
            all_fields["subtotal"] = str(last_num)
        elif re.search(r"\b(?:total\s*amount(?:\s*after\s*tax|\s*due)?|totalamount\s*due|declared\s*(?:total\s*)?value|grand\s*total|net\s*payable)\b", low):
            tot_idx = r_i
            if core["subtotal"] > 50000 and core.get("tax_amount", 0.0) > 0 and core["tax_amount"] < core["subtotal"] / 50.0:
                core["subtotal"] = round(core["subtotal"] / 100.0, 2)
                all_fields["subtotal"] = str(core["subtotal"])
            if core["subtotal"] > 0 and core.get("tax_amount", 0.0) > 0 and abs((core["subtotal"] + core["tax_amount"]) - (last_num / 100.0)) < 5.0:
                last_num = round(core["subtotal"] + core["tax_amount"], 2)
            elif last_num >= 10000 and core["subtotal"] > 0 and abs((last_num / 100.0) - core["subtotal"]) < core["subtotal"] * 0.5:
                last_num = round(last_num / 100.0, 2)
            core["total_amount"] = last_num
            strong_total_found = True
        elif re.search(r"\btotal\b", low) and "sales" not in low and "in words" not in low and "inword" not in low:
            tot_idx = r_i
            if not strong_total_found:
                core["total_amount"] = last_num
        elif not re.search(r"\bgstin\b|\bdiscount\b|\bvat\s*reg\b|\breg\s*no\b|\baccount\s*no\b|\bsort\s*code\b|\bregistered\b", low) and (
            re.search(r"\b(?:c|s|i|ut)?g[s5]t\b|\bv[a4]t(?:\s*\d{1,2}\s*%)?|\badd\s*:?\s*vat\b|\bsales\s*tax\b", low)
            or re.search(r"\(\s*%?\d+%\s*\)|\(\s*%\d+\s*\)", plain)
        ) and "inclusive" not in low and "vatable" not in low and "exempt" not in low and "zero" not in low:
            pct_m = re.search(r"@?\s*(\d{1,2})\s*%", plain_sep)
            if pct_m and core["subtotal"] > 0:
                expected_tax = core["subtotal"] * (float(pct_m.group(1)) / 100.0)
                if last_num > max(expected_tax * 8.0, core["subtotal"] * 0.5):
                    if int(round(last_num)) // 100 > 0 and abs((int(round(last_num)) // 100) - expected_tax) <= max(50.0, expected_tax * 0.5):
                        last_num = float(int(round(last_num)) // 100)
                    elif int(round(last_num)) // 10 > 0 and abs((int(round(last_num)) // 10) - expected_tax) <= max(50.0, expected_tax * 0.5):
                        last_num = float(int(round(last_num)) // 10)
            elif last_num >= 1000 and core["subtotal"] > 0 and (last_num / 100.0) < core["subtotal"] * 0.45:
                last_num = round(last_num / 100.0, 2)
            cur_tax_lbl = "cgst" if "cgst" in low else ("sgst" if "sgst" in low else "tax")
            prev_tax_lbl = all_fields.get("_last_tax_lbl", "")
            if cur_tax_lbl in {"cgst", "sgst"} and prev_tax_lbl in {"cgst", "sgst"} and prev_tax_lbl != cur_tax_lbl:
                core["tax_amount"] = round(core.get("tax_amount", 0.0) + last_num, 2)
            else:
                core["tax_amount"] = last_num
            all_fields["_last_tax_lbl"] = cur_tax_lbl
            all_fields["tax_gst"] = str(core["tax_amount"])
            if core["subtotal"] > 50000 and last_num < core["subtotal"] / 50.0:
                core["subtotal"] = round(core["subtotal"] / 100.0, 2)
                all_fields["subtotal"] = str(core["subtotal"])
                if core["total_amount"] > core["subtotal"] * 20:
                    core["total_amount"] = round(core["subtotal"] + last_num, 2)

    if core.get("tax_amount", 0.0) <= 0 and sub_idx >= 0 and tot_idx > sub_idx + 1 and core["subtotal"] > 0 and core["total_amount"] > core["subtotal"]:
        for between_ln in raw_lines[sub_idx + 1 : tot_idx]:
            nums = [parse_number(m.group(0)) for m in re.finditer(r"[\d,]+\.\d{2}\b", between_ln)]
            nums = [n for n in nums if n is not None and n > 0]
            if nums and abs((core["subtotal"] + nums[-1]) - core["total_amount"]) <= max(1.0, core["total_amount"] * 0.02):
                core["tax_amount"] = nums[-1]
                all_fields.setdefault("tax_gst", str(nums[-1]))
                break


async def qwen_extract_unstructured(spatial_text: str) -> Dict[str, Any]:
    """Uses crossborder-qwen to extract structured multi-product JSON cleanly from spatial OCR lines."""
    if not spatial_text or len(spatial_text.strip()) < 8:
        return {}

    snippet = spatial_text[:3400]
    prompt = (
        "You are an exact document parser. Read the OCR/document lines below (tokens on the same visual row are separated by ' | ') "
        "and return ONE strict JSON object containing ONLY facts literally written in the document.\n\n"
        "STRICT RULES:\n"
        "1. NEVER invent, guess, or fill in defaults. If a field (like seller_name, buyer_name, origin_country, destination_country, gross_weight_kg) is NOT explicitly written in the text, set it to null!\n"
        "2. Distinguish parties carefully:\n"
        "   - Store/Company letterhead at the top + its address = seller_name, seller_address (exclude Phone/Ph/GSTIN labels from the name).\n"
        "   - 'Bill To', 'Customer Name', 'Buyer', 'Ship To', 'Consignee' + lines directly under it in the same column = buyer_name, buyer_address (NEVER copy 'Invoice No' into buyer_name, and NEVER put Buyer into seller_name!).\n"
        "3. Detect exact currency code from symbols/words: ₹/Rs/Rupees/INR -> 'INR', £/GBP/UK -> 'GBP', €/EUR -> 'EUR', $/USD -> 'USD'. If no currency appears, set null.\n"
        "4. Fix minor OCR typos in numbers/labels if obvious from context (e.g. '天2,250.26' + 'Rupees' -> total_amount 2250.26, currency 'INR'; 'IriceNoFM-520' -> invoice_number 'FM-520').\n"
        "5. Extract ONLY actual purchased goods/items/parts into 'products' array as objects: "
        '[{"name": str, "quantity": str_or_null, "rate": str_or_null, "amount": number}].\n'
        "   - Strip leading serial numbers like '1.', '2.' from 'name', and keep item specs like '(A5)' intact.\n"
        "   - CRITICAL: NEVER include GST, CGST, SGST, IGST, VAT, Tax, Sub Total, Subtotal, Total, Grand Total, Discount, Shipping, Freight, Handling, or Labour inside 'products'! Put those ONLY in subtotal, tax_amount, total_amount, or extra_fields.\n\n"
        "JSON KEYS REQUIRED:\n"
        "invoice_number, invoice_date, seller_name, seller_address, buyer_name, buyer_address, "
        "currency, subtotal, tax_amount, total_amount, gross_weight_kg, origin_country, destination_country, "
        "products, extra_fields (object for remaining attributes like GSTIN, Phone, Amount in Words).\n\n"
        f"SPATIAL DOCUMENT LINES:\n{snippet}\n\n"
        "Return ONLY valid JSON:"
    )

    reply = await call_qwen_chat(
        [{"role": "user", "content": prompt}],
        timeout_sec=8.0,
        num_predict=450,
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
    spatial_rows: List[List[Dict[str, Any]]] = []
    ocr_confidences: List[float] = []
    engine_label = "Three-Pass Spatial RapidOCR + Qwen-2.5 Extractor"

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
        "tax_amount": 0.0,
        "total_amount": 0.0,
        "gross_weight": 0.0,
        "quantity": 0,
        "description": "",
        "hs_code": "",
        "origin_country": "",
        "destination_country": "",
    }
    products_list: List[Dict[str, Any]] = []

    def _pick_row_amount(row_dict: Dict[str, Any]) -> Optional[float]:
        for kw_group in (["total_amount", "totalamount", "line_total", "linetotal", "amount", "total"], ["price", "value"]):
            for k, v in row_dict.items():
                kl = k.lower().strip()
                if "unit" in kl and "total" not in kl and "amount" not in kl:
                    continue
                if any(t in kl for t in kw_group):
                    val = parse_number(v)
                    if val is not None:
                        return val
        return None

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
                        p_desc = next((v for k, v in row_dict.items() if any(t in k.lower() for t in ["desc", "item", "product", "goods", "commodity"])), "")
                        p_desc_clean = re.sub(r"^#?\d{1,2}[.)]\s+(?=[A-Za-z])", "", p_desc).strip()
                        p_amt = _pick_row_amount(row_dict)
                        p_qty = next((parse_number(v) for k, v in row_dict.items() if any(t in k.lower() for t in ["qty", "quantity", "units"])), None)
                        p_rate = next((v.strip() for k, v in row_dict.items() if any(t in k.lower() for t in ["unitprice", "unit_price", "rate"])), "")
                        p_curr = next((v.strip().upper() for k, v in row_dict.items() if "curr" in k.lower()), "")
                        if p_desc_clean and not is_non_product_line(p_desc_clean):
                            q_val = p_qty or 1
                            products_list.append({
                                "productIndex": len(products_list) + 1,
                                "description": p_desc_clean,
                                "quantity": q_val,
                                "quantityText": str(int(q_val)) if float(q_val).is_integer() else str(q_val),
                                "rate": p_rate,
                                "unitPrice": round((parse_number(p_rate) or ((p_amt or 0) / q_val)), 2),
                                "totalPrice": round(p_amt or 0, 2),
                                "currency": p_curr,
                            })
                if tabular_rows:
                    for k, v in tabular_rows[0].items():
                        if v:
                            all_fields[k] = v
                            map_kv_into_core(k, v, core)
                    if len(tabular_rows) > 1 and len(products_list) > 1:
                        sum_amt = round(sum(p["totalPrice"] for p in products_list), 2)
                        if sum_amt > core["total_amount"]:
                            core["total_amount"] = sum_amt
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
            _xlsx_hdr_kws = ("invoice", "seller", "buyer", "consignee", "exporter", "importer", "item", "desc", "product", "goods", "qty", "quantity", "amount", "total", "currency", "origin", "destination")
            header_hits = sum(1 for cell in (rows[0] if rows else []) if any(kw in cell.lower() for kw in _xlsx_hdr_kws))
            if len(rows) >= 2 and header_hits >= 3:
                headers = [h or f"col_{i+1}" for i, h in enumerate(rows[0])]
                for r in rows[1:51]:
                    row_dict = {headers[i]: r[i] for i in range(min(len(headers), len(r))) if r[i]}
                    if row_dict:
                        tabular_rows.append(row_dict)
                        p_desc = next((v for k, v in row_dict.items() if any(t in k.lower() for t in ["desc", "item", "product", "goods", "commodity"])), "")
                        p_desc_clean = re.sub(r"^#?\d{1,2}[.)]\s+(?=[A-Za-z])", "", p_desc).strip()
                        p_amt = _pick_row_amount(row_dict)
                        p_qty = next((parse_number(v) for k, v in row_dict.items() if any(t in k.lower() for t in ["qty", "quantity", "units"])), None)
                        p_rate = next((v.strip() for k, v in row_dict.items() if any(t in k.lower() for t in ["unitprice", "unit_price", "rate"])), "")
                        p_curr = next((v.strip().upper() for k, v in row_dict.items() if "curr" in k.lower()), "")
                        if p_desc_clean and not is_non_product_line(p_desc_clean) and (p_amt is not None and p_amt > 0):
                            q_val = p_qty or 1
                            products_list.append({
                                "productIndex": len(products_list) + 1,
                                "description": p_desc_clean,
                                "quantity": q_val,
                                "quantityText": str(int(q_val)) if float(q_val).is_integer() else str(q_val),
                                "rate": p_rate,
                                "unitPrice": round((parse_number(p_rate) or (p_amt / q_val)), 2),
                                "totalPrice": round(p_amt, 2),
                                "currency": p_curr,
                            })
                if tabular_rows:
                    for k, v in tabular_rows[0].items():
                        all_fields[k] = v
                        map_kv_into_core(k, v, core)
                    if len(tabular_rows) > 1 and len(products_list) > 1:
                        sum_amt = round(sum(p["totalPrice"] for p in products_list), 2)
                        if sum_amt > core["total_amount"]:
                            core["total_amount"] = sum_amt
            raw_lines = [" | ".join(c for c in r if c) for r in rows]
            engine_label = "OpenPyXL Excel + Qwen Schema-less Parser"

        elif ext == ".docx":
            doc_obj = docx.Document(io.BytesIO(raw_bytes))
            for p in doc_obj.paragraphs:
                for sub_ln in p.text.splitlines():
                    if sub_ln.strip():
                        raw_lines.append(sub_ln.strip())
            for tbl in doc_obj.tables:
                for r in tbl.rows:
                    cells = [c.text.strip() for c in r.cells if c.text.strip()]
                    if len(cells) == 2:
                        c0_low = cells[0].lower().rstrip(": ")
                        if "\n" in cells[1] and c0_low in {"bill to", "billed to", "ship to", "sold to", "buyer", "consignee", "seller", "exporter", "shipper"}:
                            raw_lines.append(f"{cells[0].rstrip(':')}:")
                            for sub_ln in cells[1].splitlines():
                                if sub_ln.strip():
                                    raw_lines.append(sub_ln.strip())
                        elif "\n" not in cells[0] and "\n" not in cells[1]:
                            raw_lines.append(f"{cells[0]}: {cells[1]}")
                        else:
                            raw_lines.append(" | ".join(re.sub(r"\s+", " ", c) for c in cells))
                    elif cells:
                        raw_lines.append(" | ".join(re.sub(r"\s+", " ", c) for c in cells))
            engine_label = "Word DOCX + Qwen-2.5 Extractor"

        elif ext == ".pdf":
            pdf = pymupdf.open(stream=raw_bytes, filetype="pdf")
            for page_idx in range(min(len(pdf), 5)):
                page = pdf[page_idx]
                words = page.get_text("words") or []
                if words:
                    pdf_rows: List[List[Dict[str, Any]]] = []
                    word_items = [
                        {
                            "x": float(wd[0]),
                            "y": float(wd[1]),
                            "cx": (float(wd[0]) + float(wd[2])) / 2.0,
                            "cy": (float(wd[1]) + float(wd[3])) / 2.0,
                            "bw": float(wd[2]) - float(wd[0]),
                            "bh": float(wd[3]) - float(wd[1]),
                            "text": str(wd[4]).strip(),
                            "conf": 0.99,
                        }
                        for wd in words if str(wd[4]).strip()
                    ]
                    word_items.sort(key=lambda d: d["cy"])
                    for wi in word_items:
                        if pdf_rows:
                            ref_y = sum(r["cy"] for r in pdf_rows[-1]) / len(pdf_rows[-1])
                            ref_h = max(r["bh"] for r in pdf_rows[-1])
                            if abs(wi["cy"] - ref_y) <= max(3.5, ref_h * 0.48):
                                pdf_rows[-1].append(wi)
                                continue
                        pdf_rows.append([wi])

                    for pr in pdf_rows:
                        pr.sort(key=lambda d: d["x"])
                        # Merge tokens close horizontally (< gap threshold) into logical table/field segments
                        merged_cells: List[Dict[str, Any]] = []
                        for tok in pr:
                            gap_tol = max(6.0, tok["bh"] * 0.85)
                            if merged_cells and (tok["x"] - (merged_cells[-1]["x"] + merged_cells[-1]["bw"])) <= gap_tol:
                                prev = merged_cells[-1]
                                prev["text"] = f"{prev['text']} {tok['text']}"
                                right_edge = tok["x"] + tok["bw"]
                                prev["bw"] = right_edge - prev["x"]
                                prev["cx"] = prev["x"] + prev["bw"] / 2.0
                            else:
                                merged_cells.append(dict(tok))
                        spatial_rows.append(merged_cells)
                        raw_lines.append(" | ".join(mc["text"] for mc in merged_cells))
                else:
                    txt = page.get_text("text") or ""
                    page_lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
                    if page_lines:
                        raw_lines.extend(page_lines)
                    elif ocr_engine is not None:
                        pix = page.get_pixmap(dpi=200)
                        img_rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
                        img_bgr = cv2.cvtColor(img_rgb[:, :, :3], cv2.COLOR_RGB2BGR)
                        s_lines, s_boxes, s_confs, s_rows = run_spatial_ocr_detailed(img_bgr)
                        raw_lines.extend(s_lines)
                        spatial_rows.extend(s_rows)
                        bounding_boxes.extend(s_boxes)
                        ocr_confidences.extend(s_confs)
            engine_label = "PyMuPDF + Spatial RapidOCR + Qwen-2.5"

        elif ext in {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}:
            arr = np.frombuffer(raw_bytes, np.uint8)
            img_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if img_bgr is not None:
                s_lines, s_boxes, s_confs, s_rows = run_spatial_ocr_detailed(img_bgr)
                raw_lines.extend(s_lines)
                spatial_rows.extend(s_rows)
                bounding_boxes.extend(s_boxes)
                ocr_confidences.extend(s_confs)
            engine_label = "Multi-Pass Spatial RapidOCR + Qwen-2.5"

        else:
            text = raw_bytes.decode("utf-8", errors="ignore")
            raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    except Exception as exc:
        print(f"[WARN] File parse error on {filename}: {exc}")

    full_raw_text = "\n".join(raw_lines)
    detected_curr = detect_currency_from_text(full_raw_text, core.get("currency"))
    if detected_curr:
        core["currency"] = detected_curr

    # Deterministic key:value pass ONLY on explicit ':' or '=' (never glue split-column Bill To: | Invoice No: SS-1027)
    _party_hdr_set = {"bill to", "billed to", "ship to", "sold to", "deliver to", "buyer", "consignee", "customer", "seller", "exporter", "shipper", "from", "to"}
    if raw_lines and ext not in {".csv", ".tsv"} and not (ext == ".xlsx" and tabular_rows):
        for ln in raw_lines:
            segments = [seg.strip() for seg in ln.split("|") if seg.strip()]
            idx_s = 0
            while idx_s < len(segments):
                seg = segments[idx_s]
                seg_key_clean = seg.rstrip(": ").lower()
                next_seg = segments[idx_s + 1] if idx_s + 1 < len(segments) else ""
                next_looks_kv = bool(re.match(r"^[A-Za-z][A-Za-z0-9\s().%/_-]{1,28}\s*[:=]", next_seg))
                if seg.endswith((".", ":")) and next_seg and not next_looks_kv and seg_key_clean not in _party_hdr_set and (seg.endswith(":") or "no" in seg_key_clean):
                    seg = f"{seg.rstrip('.')} {next_seg}" if seg.endswith(".") else f"{seg} {next_seg}"
                    idx_s += 2
                elif seg.lower() in {"total", "sub total", "subtotal", "gst (18%)", "gst (0%)", "gst", "cgst", "sgst", "igst", "vat", "tax"} and next_seg and not next_looks_kv:
                    seg = f"{seg}: {next_seg}"
                    idx_s += 2
                else:
                    idx_s += 1

                # Catch OCR merged invoice number like 'IriceNoFM-520' (NEVER extract from 'Date' segments!)
                if not re.search(r"\bdate\b", seg, re.IGNORECASE):
                    m_inv_ocr = re.search(r"(?:invoice|irvoice|irice|irvnice|nvmice)\s*n[ob0]*[:.\s]*([A-Z]{1,4}[-_]?\d+)", seg, re.IGNORECASE)
                    if m_inv_ocr:
                        core["invoice_number"] = m_inv_ocr.group(1).strip()
                        continue
                m_no = re.search(r"\b(?:bill|invoice)?\s*no\.?\s*[:=\s]*(\d{2,8})\b", seg, re.IGNORECASE)
                if m_no and not core["invoice_number"] and not re.match(r"^[6-9]\d{9}$", m_no.group(1).strip()):
                    core["invoice_number"] = m_no.group(1).strip()

                m = re.match(r"^\s*([A-Za-z][A-Za-z0-9\s().%/_-]{1,35}?)\s*[:=]\s*(.+?)\s*$", seg)
                if m:
                    k = m.group(1).strip()
                    v = m.group(2).strip()
                    low_k = k.lower()
                    if low_k in {"customer signature", "authorized signatory", "thank you", "parts", "work carried out", "amount in words", "specialist in"}:
                        continue
                    all_fields[k] = v
                    map_kv_into_core(k, v, core)

        # Layout-aware party letterhead + multi-line Bill To / Buyer + SubTotal / GST / Total pass
        extract_layout_parties_and_totals(raw_lines, spatial_rows, core, all_fields)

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
            elif any(stop in low_ln for stop in ["parts:", "s.no", "item ", "sub total", "subtotal", "thank you", "customer signature", "authorized signatory", "labour:"]):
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
    if raw_lines and ext not in {".csv", ".tsv"} and not (ext == ".xlsx" and tabular_rows):
        det_products = extract_products_deterministic(raw_lines, core["currency"])

    # Fast Qwen gating: ONLY invoke LLM when deterministic parser has genuine gaps (keeps extraction ~1.5-5s!)
    det_buyer_only_complete = bool(core["buyer_name"] and core["total_amount"] > 0 and (det_products or products_list) and core["invoice_number"])
    det_complete = bool((core["seller_name"] and core["total_amount"] > 0 and (det_products or products_list) and (core["buyer_name"] or core["invoice_number"])) or det_buyer_only_complete)
    if raw_lines and not det_complete and (
        ext in {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff", ".pdf", ".docx"}
        or (ext == ".xlsx" and not tabular_rows)
        or len(all_fields) < 3
    ):
        qwen_json = await qwen_extract_unstructured(full_raw_text)
        if qwen_json:
            q_curr = qwen_json.get("currency")
            best_curr = detect_currency_from_text(full_raw_text, str(q_curr) if q_curr else None, structured_hint=False)
            if best_curr:
                core["currency"] = best_curr

            raw_low = full_raw_text.lower()

            def is_grounded(val_str: str) -> bool:
                tokens = [t for t in re.split(r"[\s,.-]+", val_str.lower()) if len(t) >= 3]
                if not tokens:
                    return False
                return any(t in raw_low for t in tokens)

            det_had_buyer = bool(core["buyer_name"])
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
                    if ck in {"seller_name", "seller_address"} and det_had_buyer:
                        # Never let Qwen mirror deterministic Customer/Buyer into Seller
                        b_ref = (core["buyer_name"] + " " + core["buyer_address"]).lower()
                        if any(tok in b_ref for tok in re.split(r"\W+", val.lower()) if len(tok) >= 4):
                            continue
                    if not core[ck]:
                        core[ck] = val.strip()

            # Clean OCR prefix from invoice number and reject phone numbers falsely returned by Qwen
            if core["invoice_number"]:
                if re.search(r"\d{9,11}", core["invoice_number"]):
                    core["invoice_number"] = ""
                else:
                    m_clean_inv = re.search(r"([A-Z]{1,4}-\d{2,8})$", core["invoice_number"])
                    if m_clean_inv and len(core["invoice_number"]) > len(m_clean_inv.group(1)) + 3:
                        core["invoice_number"] = m_clean_inv.group(1)

            for strict_k in ("origin_country", "destination_country", "hs_code"):
                val = qwen_json.get(strict_k)
                if val and isinstance(val, str) and val.strip() and val.lower() not in {"null", "none", "n/a", "missing"}:
                    if is_grounded(val.strip()):
                        core[strict_k] = val.strip()

            for qnum, cnum in [("subtotal", "subtotal"), ("tax_amount", "tax_amount"), ("total_amount", "total_amount"), ("gross_weight_kg", "gross_weight")]:
                val = qwen_json.get(qnum)
                parsed_n = parse_number(val)
                if parsed_n is not None and parsed_n > 0 and not core[cnum]:
                    # Ground numeric totals against raw text so LLM never invents arbitrary numbers like 484.97
                    int_tok = str(int(round(parsed_n)))
                    if int_tok in full_raw_text or any(str(int(parsed_n)) in ln for ln in raw_lines):
                        core[cnum] = parsed_n

            # Multi-product merge: combine Qwen cleaned names with deterministic spatial amounts & quantities, strictly excluding GST/Total rows
            q_prods = qwen_json.get("products")
            if isinstance(q_prods, list) and not products_list:
                filtered_q = []
                for item in q_prods:
                    if not isinstance(item, dict):
                        continue
                    pname = re.sub(r"^#?\d{1,2}[.)]\s+(?=[A-Za-z])", "", str(item.get("name") or "").strip()).strip()
                    if not pname or pname.lower() in {"null", "none"} or is_non_product_line(pname):
                        continue
                    filtered_q.append((pname, item))

                for idx_p, (pname, item) in enumerate(filtered_q):
                    det_match = det_products[idx_p] if idx_p < len(det_products) else None
                    p_amt = parse_number(item.get("amount")) or 0.0
                    p_rate = str(item.get("rate") or "").strip()
                    p_qty_txt = str(item.get("quantity") or "").strip()

                    if p_amt <= 0 and det_match and det_match["totalPrice"] > 0:
                        p_amt = det_match["totalPrice"]
                    elif p_amt <= 0 and p_rate:
                        p_amt = parse_number(p_rate) or 0.0

                    if det_match:
                        if len(det_match["description"]) > len(pname) and det_match["description"].lower().startswith(pname.lower()):
                            pname = det_match["description"]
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

    # Deterministic spatial table preference when Qwen missed products or lost exact subtotal alignment
    if det_products:
        det_sum = round(sum(p["totalPrice"] for p in det_products), 2)
        q_sum = round(sum(p["totalPrice"] for p in products_list), 2) if products_list else 0.0
        sub_target = core["subtotal"] or core["total_amount"]
        if (
            not products_list
            or len(det_products) > len(products_list)
            or (sub_target > 0 and abs(det_sum - sub_target) < 1.0 and abs(q_sum - sub_target) > 1.0)
        ):
            products_list = det_products

    # Final universal guard: never allow GST / Sub Total / Total / fees in products_list
    products_list = [p for p in products_list if not is_non_product_line(p.get("description", ""))]
    for new_i, p in enumerate(products_list, start=1):
        p["productIndex"] = new_i
        if core["currency"] and not p.get("currency"):
            p["currency"] = core["currency"]

    # Smart Party Role Disambiguation (keep letterhead Seller intact when Customer/Bill To/To:/M/s. also exists!)
    if core["seller_name"] and (
        re.match(r"^(?:customer\s*name|buyer|bill\s*to|ship\s*to|sold\s*to|address|jobsheet|job\s*sheet|invoice|tax\s*invoice)\b", core["seller_name"], re.IGNORECASE)
    ):
        core["seller_name"] = ""
        if core["seller_address"] and re.search(r"\b(?:customer\s*name|address)\b", core["seller_address"], re.IGNORECASE):
            core["seller_address"] = ""
    has_customer_label = bool(re.search(r"\b(customer\s*name|buyer|consignee|bill\s*to|ship\s*to|sold\s*to|billed\s*to|m/?s\.{1,2})\b|(?:^|\n|\|)\s*to\s*:", full_raw_text, re.IGNORECASE))
    if has_customer_label:
        if core["seller_name"] and core["buyer_name"] and core["seller_name"].lower() == core["buyer_name"].lower():
            core["buyer_name"] = ""
        if core["seller_address"] and core["buyer_address"] and core["seller_address"].lower() == core["buyer_address"].lower():
            core["buyer_address"] = ""
        if core["buyer_name"] and (core["buyer_name"].lower().startswith("invoice") or len(core["buyer_name"].strip()) <= 2):
            core["buyer_name"] = ""
    else:
        if not core["seller_name"] and raw_lines:
            first_line = _clean_party_meta_text(raw_lines[0].split("|")[0].strip(), all_fields, "seller")
            if first_line and len(first_line.split()) <= 5 and first_line.lower() not in {"invoice", "commercial invoice", "job sheet", "receipt", "tax invoice"}:
                core["seller_name"] = first_line
        if not core["seller_address"] and core["buyer_address"]:
            core["seller_address"] = core["buyer_address"]
            core["buyer_address"] = ""
        if core["buyer_name"] and ("better choices" in core["buyer_name"].lower() or core["buyer_name"].lower() == core["seller_name"].lower()):
            core["buyer_name"] = ""
    # Block phone numbers or seller-echoed names from appearing as invoice_number or buyer_name
    if core["invoice_number"] and re.search(r"\d{9,11}", core["invoice_number"]):
        core["invoice_number"] = ""
    if core["seller_name"] and core["buyer_name"]:
        s_toks = {t for t in re.split(r"\W+", core["seller_name"].lower()) if len(t) >= 3}
        b_toks = {t for t in re.split(r"\W+", core["buyer_name"].lower()) if len(t) >= 3}
        if s_toks and b_toks and (s_toks == b_toks or len(s_toks & b_toks) >= max(1, min(len(s_toks), len(b_toks)))):
            core["buyer_name"] = ""
            if core["seller_address"] and core["buyer_address"] and core["buyer_address"].lower() in core["seller_address"].lower():
                core["buyer_address"] = ""

    # Clean leaked metadata tokens and restore proper word spacing across party & description fields
    for txt_k in ("seller_name", "seller_address", "buyer_name", "buyer_address", "description"):
        if core[txt_k]:
            core[txt_k] = normalize_ocr_spacing(core[txt_k])
    for addr_k in ("buyer_address", "seller_address"):
        if core[addr_k]:
            cleaned_addr = re.sub(r",?\s*\bDate\s*[:=]?\s*\d{1,4}[/-]\d{1,2}[/-]\d{1,4}\b", "", core[addr_k], flags=re.IGNORECASE)
            cleaned_addr = re.sub(r",?\s*\bJob\s*Ref\s*[:=]?\s*[^,\n]+", "", cleaned_addr, flags=re.IGNORECASE)
            cleaned_addr = re.sub(r"\s*,\s*,+", ", ", cleaned_addr)
            core[addr_k] = re.sub(r"\s{2,}", " ", cleaned_addr).strip(" ,")
            if re.match(r"^invoice\s*date\b", core[addr_k], re.IGNORECASE):
                core[addr_k] = ""

    # Repair handwritten Indian Rupee '/=' / '=0' / '=00' OCR digit-append (e.g. '219804' + '3234510' -> '21980' + '32345')
    prod_sum = round(sum(p["totalPrice"] for p in products_list), 2) if products_list else 0.0
    if core["currency"] == "INR" and core["total_amount"] >= 100000 and products_list:
        tot_int_str = str(int(round(core["total_amount"])))
        cand_tots = []
        if tot_int_str.endswith(("10", "40", "70", "00")) and len(tot_int_str) >= 7:
            cand_tots.append(float(int(tot_int_str) // 100))
        if tot_int_str.endswith(("0", "4", "1", "7")):
            cand_tots.append(float(int(tot_int_str) // 10))
        tax_est = core.get("tax_amount", 0.0)
        for cand_tot in cand_tots:
            if abs((prod_sum + tax_est) - core["total_amount"]) <= core["total_amount"] * 0.12:
                break
            adj_sum = 0.0
            changed_any = False
            adj_vals: List[float] = []
            for p in products_list:
                pv = p["totalPrice"]
                pv_str = str(int(round(pv)))
                if pv >= 50000 and pv > cand_tot and pv_str.endswith(("4", "1", "7", "0")):
                    nv = float(int(pv_str) // 10)
                    adj_vals.append(nv)
                    adj_sum += nv
                    changed_any = True
                else:
                    adj_vals.append(pv)
                    adj_sum += pv
            if changed_any and (
                abs((adj_sum + tax_est) - cand_tot) <= max(150.0, cand_tot * 0.025)
                or abs((adj_sum + tax_est * 2.0) - cand_tot) <= max(150.0, cand_tot * 0.025)
            ):
                for idx_a, p in enumerate(products_list):
                    if p["totalPrice"] != adj_vals[idx_a]:
                        p["totalPrice"] = round(adj_vals[idx_a], 2)
                        p["unitPrice"] = round(p["totalPrice"] / (p["quantity"] or 1.0), 2)
                core["total_amount"] = cand_tot
                prod_sum = round(sum(p["totalPrice"] for p in products_list), 2)
                break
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

    # Guard against clipped Total (e.g. 'Total | 226' when item sum is much higher like 2,500+)
    if products_list and core["total_amount"] > 0 and prod_sum > core["total_amount"] * 2.0 and core["tax_amount"] <= 0:
        core["total_amount"] = prod_sum

    # Synthesize single line-item entry if document had explicit Description + Total (like KV .txt files)
    if not products_list and core["description"] and not is_non_product_line(core["description"]) and core["total_amount"] > 0:
        q_val = core["quantity"] if core["quantity"] > 0 else 1
        amt_val = core["subtotal"] if core["subtotal"] > 0 else core["total_amount"]
        products_list.append({
            "productIndex": 1,
            "description": core["description"],
            "quantity": q_val,
            "quantityText": str(q_val),
            "rate": "",
            "unitPrice": round(amt_val / q_val, 2) if q_val > 0 else round(amt_val, 2),
            "totalPrice": round(amt_val, 2),
            "currency": core["currency"],
        })

    # Compute aggregate description, quantity, subtotal & grand total cleanly
    if products_list:
        if not core["description"]:
            core["description"] = ", ".join(p["description"] for p in products_list)
        if core["quantity"] <= 0:
            core["quantity"] = len(products_list)
        if core["subtotal"] <= 0:
            core["subtotal"] = prod_sum
        if core["total_amount"] <= 0:
            core["total_amount"] = round(core["subtotal"] + core.get("tax_amount", 0.0), 2)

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
    if core["subtotal"] > 0 and core["subtotal"] != core["total_amount"]:
        canonical_fields["subtotal"] = format_money(core["subtotal"], core["currency"])
    if core.get("tax_amount", 0.0) > 0:
        canonical_fields["tax_amount"] = format_money(core["tax_amount"], core["currency"])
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
    seen_norm.update({"date", "invoicedate", "invoiceno", "invoicenumber", "customername", "address", "irvoice", "nvmice", "total", "subtotal", "taxgst", "billto", "shipto"})
    for k, v in all_fields.items():
        kl = k.lower()
        k_norm = re.sub(r"[^a-z0-9]", "", kl)
        if not k_norm or k_norm in seen_norm:
            continue
        is_party_contact = any(t in kl for t in ["phone", "gstin", "email", "tin", "pan"])
        if not is_party_contact and any(skip in kl for skip in ["irvoice", "nvmice", "seller", "buyer", "customer", "address", "total_amount", "invoice_date", "invoice_number", "hs_code", "origin_country", "destination_country", "gst (", "cgst", "sgst", "igst"]) or k.startswith("_"):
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
            "taxAmount": round(core.get("tax_amount", 0.0), 2),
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
