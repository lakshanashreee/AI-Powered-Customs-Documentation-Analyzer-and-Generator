"""
Autonomous Customs AI Training Pipeline
---------------------------------------
Trains two domain-specific machine learning models using scikit-learn and real
commercial invoice distributions from ../dataset.csv:
  1. WCO HS Tariff Code Classifier (Word + Char N-gram TF-IDF + Calibrated LinearSVC)
  2. Customs Clearance Risk & Anomaly Classifier (GradientBoostingClassifier)

Saves serialized models (.joblib) and cross-validation metrics to ai_service/models/.
"""

import csv
import json
import math
import os
import random
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
MODELS_DIR = BASE_DIR / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)
DATASET_CSV = ROOT_DIR / "dataset.csv"

# Comprehensive 8-Digit Indian ITC-HS / WCO Harmonized System Knowledge Corpus
HS_CATALOG = [
    ("0803.90.10", "Bananas, including plantains, fresh or dried", "Chapter 08: Edible fruit and nuts", [
        "fresh bananas", "bananas 2 kg", "yellow cavendish bananas", "organic fresh banana fruit"
    ]),
    ("0808.10.00", "Apples, fresh", "Chapter 08: Edible fruit and nuts", [
        "fresh apples", "apples 1 kg", "red gala apples", "fresh fruit apples"
    ]),
    ("0401.20.00", "Milk and cream, not concentrated, fat content 1% to 6%", "Chapter 04: Dairy produce", [
        "fresh milk", "whole liquid milk 1L", "pasteurized cow milk", "dairy milk carton"
    ]),
    ("4820.10.20", "Notebooks, registers, account books, and writing pads of paper", "Chapter 48: Paper and paperboard articles", [
        "notebook A5", "spiral notebook", "ruled paper notebook", "stationery notebook pad", "exercise notebook A5"
    ]),
    ("9608.10.19", "Ball point pens, gel pens, and writing pen sets", "Chapter 96: Miscellaneous manufactured articles", [
        "pen set", "ball point pen", "writing pen set", "gel pen pack", "office ink pen"
    ]),
    ("8471.60.60", "Computer input units (wireless mouse, optical mouse, keyboard)", "Chapter 84: Nuclear reactors, boilers, machinery", [
        "wireless mouse", "optical USB computer mouse", "bluetooth wireless mouse", "ergonomic wireless computer mouse", "USB mouse"
    ]),
    ("8403.90.00", "Parts of central heating boilers", "Chapter 84: Nuclear reactors, boilers, machinery", [
        "boiler repair service kit", "heating boiler maintenance kit", "central heating boiler parts",
        "boiler service kit and seal"
    ]),
    ("8482.10.90", "Ball or roller bearings and component assemblies", "Chapter 84: Nuclear reactors, boilers, machinery", [
        "ball bearing", "tapered roller bearing", "precision steel ball bearings", "cylindrical roller bearing",
        "stainless steel bearing assembly", "spherical roller bearings", "wheel hub bearing", "deep groove ball bearing",
        "industrial flanged bearing", "ceramic ball bearing kit", "SKF precision bearing"
    ]),
    ("8481.20.00", "Valves for oleohydraulic or pneumatic transmissions", "Chapter 84: Nuclear reactors, boilers, machinery", [
        "hydraulic control valve", "industrial hydraulic valve components", "pneumatic solenoid valve",
        "high pressure hydraulic relief valve", "proportional directional valve", "stainless check valve hydraulic",
        "brass pneumatic flow control valve", "hydraulic manifold valve block"
    ]),
    ("8481.80.30", "Taps, cocks, valves and similar appliances for pipes and tanks", "Chapter 84: Nuclear reactors, boilers, machinery", [
        "stainless steel gate valve", "industrial butterfly valve", "flanged ball valve DN50",
        "brass globe valve", "pipeline isolation valve", "check valve cast iron",
        "boiler expansion valve", "heating system pressure relief expansion valve"
    ]),
    ("8413.70.99", "Centrifugal pumps for liquids", "Chapter 84: Nuclear reactors, boilers, machinery", [
        "centrifugal water pump", "industrial stainless steel centrifugal pump", "submersible borehole pump",
        "high pressure booster pump", "chemical transfer centrifugal pump", "multi-stage coolant pump"
    ]),
    ("8466.93.90", "Parts and accessories for machine tools and CNC machining centers", "Chapter 84: Nuclear reactors, boilers, machinery", [
        "CNC milling spindle assembly", "machine tool chuck and collet", "precision CNC lathe spare parts",
        "machined aluminum fixture plate", "carbide tool holder", "industrial machining replacement parts"
    ]),
    ("8471.30.10", "Portable automatic data processing machines (laptops, tablets)", "Chapter 84: Nuclear reactors, boilers, machinery", [
        "laptop computer notebook 15 inch", "rugged industrial tablet PC", "ultrabook workstation",
        "portable enterprise notebook computer", "touchscreen commercial tablet"
    ]),
    ("8473.30.99", "Parts and accessories for computers and data processing machines", "Chapter 84: Nuclear reactors, boilers, machinery", [
        "computer server motherboard", "SSD solid state drive NVMe", "DDR5 RAM memory module",
        "laptop replacement LCD display assembly", "GPU graphics processing card", "server cooling fan module"
    ]),
    ("8501.52.90", "AC electric motors, multi-phase, output 750W to 75kW", "Chapter 85: Electrical machinery and equipment", [
        "three phase AC induction motor", "industrial electric servo motor 5kW", "brushless AC motor assembly",
        "variable frequency drive motor", "synchronous electric motor 15HP"
    ]),
    ("8504.40.90", "Static converters, power supplies, inverters, and backup power units", "Chapter 85: Electrical machinery and equipment", [
        "switching power supply 24V DC", "solar string inverter 10kW", "uninterruptible power supply unit",
        "AC-DC power adapter charger", "industrial VFD frequency inverter", "EV fast charging rectifier module"
    ]),
    ("8507.60.00", "Lithium-ion electric accumulators and battery packs", "Chapter 85: Electrical machinery and equipment", [
        "lithium ion battery pack 48V", "rechargeable Li-ion cells 18650", "EV lithium battery module",
        "solar energy storage LiFePO4 battery", "portable lithium polymer power bank", "UN3480 lithium ion battery"
    ]),
    ("8517.62.90", "Machines for reception, conversion and transmission of voice/data (routers, switches)", "Chapter 85: Electrical machinery and equipment", [
        "enterprise ethernet network switch", "industrial Wi-Fi 6 wireless router", "5G cellular IoT gateway",
        "fiber optic network transceiver SFP", "VoIP conference unit", "managed gigabit PoE switch"
    ]),
    ("8534.00.00", "Printed circuit boards (PCBs)", "Chapter 85: Electrical machinery and equipment", [
        "multi-layer rigid printed circuit board", "bare FR4 PCB 6-layer", "flexible printed circuit FPC",
        "metal core aluminum PCB", "assembled bare circuit board"
    ]),
    ("8541.43.00", "Photovoltaic cells assembled in modules or made up into panels", "Chapter 85: Electrical machinery and equipment", [
        "monocrystalline solar panel 450W", "photovoltaic PV solar module", "bifacial solar power panel",
        "polycrystalline solar array"
    ]),
    ("8542.31.00", "Electronic integrated circuits: processors and controllers", "Chapter 85: Electrical machinery and equipment", [
        "microcontroller IC chip ARM", "electronic integrated circuit silicon die", "FPGA programmable logic chip",
        "digital signal processor DSP", "industrial SoC microprocessor", "ASIC integrated circuit"
    ]),
    ("8544.42.90", "Electric conductors and insulated cables fitted with connectors", "Chapter 85: Electrical machinery and equipment", [
        "shielded ethernet patch cable RJ45", "automotive wiring harness with connectors",
        "USB-C cable", "USB-C power data cable assembly", "industrial armored control cable with plug"
    ]),
    ("8525.89.00", "Digital cameras, CCTV security cameras, and video recorders", "Chapter 85: Electrical machinery and equipment", [
        "IP CCTV surveillance camera 4K", "industrial machine vision camera", "thermal imaging inspection camera",
        "wireless smart security camera"
    ]),
    ("8708.29.00", "Parts and accessories of motor vehicle bodies", "Chapter 87: Vehicles other than railway", [
        "automotive bumper bracket assembly", "car door mirror housing", "aluminum vehicle hood panel",
        "truck cab fender reinforcement", "automobile grille trim"
    ]),
    ("8708.30.00", "Brakes and servo-brakes and parts thereof for motor vehicles", "Chapter 87: Vehicles other than railway", [
        "ceramic automotive brake pads", "ventilated cast iron brake rotor disc", "hydraulic brake caliper",
        "ABS anti-lock brake sensor assembly", "heavy truck drum brake shoe"
    ]),
    ("8708.99.00", "Other motor vehicle parts and accessories (suspension, steering, chassis)", "Chapter 87: Vehicles other than railway", [
        "automotive suspension control arm", "steering rack and pinion assembly", "shock absorber strut kit",
        "axle drive shaft CV joint", "radiator cooling fan shroud"
    ]),
    ("9018.90.99", "Instruments and appliances used in medical, surgical, dental sciences", "Chapter 90: Optical, medical, measuring instruments", [
        "stainless steel surgical forceps", "sterile medical diagnostic instrument", "laparoscopic surgical trocar",
        "digital patient pulse oximeter", "orthopedic surgical retractor", "veterinary surgical scalpel kit"
    ]),
    ("9026.20.00", "Instruments for measuring or checking pressure (pressure gauges, transmitters)", "Chapter 90: Optical, medical, measuring instruments", [
        "digital differential pressure transmitter", "stainless steel glycerin pressure gauge",
        "industrial vacuum manometer", "hydraulic pressure transducer sensor"
    ]),
    ("9031.80.00", "Measuring or checking instruments, appliances and machines (CMM, laser testers)", "Chapter 90: Optical, medical, measuring instruments", [
        "optical coordinate measuring machine", "laser alignment calibration tool", "ultrasonic thickness gauge",
        "automated PCB inspection optical tester", "digital torque calibration bench"
    ]),
    ("3004.90.99", "Medicaments packaged in measured doses for retail sale", "Chapter 30: Pharmaceutical products", [
        "pharmaceutical tablets blister pack", "sterile injectable saline vials", "antibiotic oral capsules",
        "antihistamine allergy tablets", "prescription cardiovascular medication"
    ]),
    ("3304.99.90", "Beauty, make-up and skin care preparations", "Chapter 33: Essential oils and cosmetics", [
        "moisturizing facial serum cream", "vitamin C hyaluronic acid skincare lotion", "sunscreen SPF 50 cosmetic emulsion",
        "organic botanical body butter", "cosmetic anti-aging eye cream"
    ]),
    ("2902.20.00", "Cyclic hydrocarbons and organic chemical solvents", "Chapter 29: Organic chemicals", [
        "analytical grade organic chemical solvent", "high purity benzene reagent", "industrial hydrocarbon intermediate",
        "laboratory organic chemical compound"
    ]),
    ("3923.30.90", "Plastic carboys, bottles, flasks and similar packaging containers", "Chapter 39: Plastics and articles thereof", [
        "HDPE plastic industrial bottles", "PET pharmaceutical packaging jars", "polypropylene chemical jerrycans",
        "blow molded plastic liquid containers"
    ]),
    ("3926.90.99", "Other articles of plastics (gaskets, molded enclosures, clips)", "Chapter 39: Plastics and articles thereof", [
        "injection molded ABS plastic enclosure", "nylon cable ties and clips", "PTFE teflon machined spacer",
        "polycarbonate protective safety cover", "acrylic display stand"
    ]),
    ("4016.93.90", "Gaskets, washers and other seals of vulcanized rubber", "Chapter 40: Rubber and articles thereof", [
        "viton fluorocarbon rubber O-ring seals", "EPDM hydraulic flange gasket", "nitrile NBR oil shaft seal",
        "silicone rubber compression washer", "neoprene vibration isolator pad"
    ]),
    ("4202.21.90", "Handbags and travel cases with outer surface of leather", "Chapter 42: Articles of leather", [
        "genuine full grain leather handbag", "executive leather briefcase", "calfskin leather tote bag",
        "handcrafted leather messenger satchel", "leather travel duffle bag"
    ]),
    ("4202.92.00", "Backpacks, luggage and cases with outer surface of textile/plastic sheeting", "Chapter 42: Articles of leather", [
        "waterproof nylon laptop backpack", "canvas travel rucksack", "polyester hard-shell carry-on suitcase",
        "padded nylon camera carrying bag"
    ]),
    ("5208.11.90", "Woven fabrics of cotton, unbleached, plain weave", "Chapter 52: Cotton", [
        "100 percent raw cotton woven fabric", "unbleached plain weave cotton textile roll",
        "greige cotton canvas cloth", "organic raw cotton muslin fabric"
    ]),
    ("6109.10.00", "T-shirts, singlets and other vests, knitted or crocheted, of cotton", "Chapter 61: Articles of apparel, knitted", [
        "knitted cotton crew neck t-shirt", "combed organic cotton jersey tee", "men cotton athletic singlet",
        "printed cotton short sleeve t-shirts"
    ]),
    ("6203.42.00", "Men's or boys' trousers, bib and brace overalls, breeches, of cotton", "Chapter 62: Articles of apparel, not knitted", [
        "men cotton denim jeans trousers", "woven cotton chino cargo pants", "cotton twill workwear trousers",
        "casual cotton khaki slacks"
    ]),
    ("6403.99.90", "Footwear with outer soles of rubber/plastics and uppers of leather", "Chapter 64: Footwear", [
        "leather safety work boots steel toe", "men leather dress oxford shoes", "rubber sole leather casual sneakers",
        "genuine leather hiking boots"
    ]),
    ("7318.15.00", "Threaded screws and bolts of iron or steel", "Chapter 73: Articles of iron or steel", [
        "stainless steel hex head bolts M10", "galvanized structural anchor screws", "alloy steel socket cap screws",
        "zinc plated machine screws and fasteners"
    ]),
    ("7326.90.99", "Other articles of iron or steel (brackets, stamped housings, enclosures)", "Chapter 73: Articles of iron or steel", [
        "powder coated steel mounting bracket", "galvanized sheet metal cabinet", "forged steel lifting shackle",
        "stainless steel laser cut enclosure"
    ]),
    ("7616.99.90", "Other articles of aluminum (extruded heatsinks, machined housings)", "Chapter 76: Aluminum and articles thereof", [
        "anodized aluminum extruded heatsink", "CNC machined aluminum electronics enclosure",
        "cast aluminum industrial flange", "aluminum framing structural profile"
    ]),
    ("8207.50.00", "Interchangeable tools for drilling, other than for rock drilling", "Chapter 82: Tools, implements, cutlery", [
        "tungsten carbide twist drill bits", "HSS cobalt metal drilling bit set", "CNC indexable carbide drill insert"
    ]),
    ("0901.21.10", "Coffee, roasted, not decaffeinated", "Chapter 09: Coffee, tea, mate and spices", [
        "roasted arabica whole coffee beans", "medium roast specialty ground coffee", "espresso roasted coffee bags"
    ]),
    ("0902.30.20", "Black tea (fermented), in immediate packings <= 3 kg", "Chapter 09: Coffee, tea, mate and spices", [
        "darjeeling black loose leaf tea", "assam orthodox black tea retail pack", "earl grey black tea bags"
    ]),
    ("2106.90.99", "Food preparations not elsewhere specified (protein supplements, flavorings)", "Chapter 21: Miscellaneous edible preparations", [
        "whey protein isolate nutrition powder", "natural food flavoring extract", "dietary herbal supplement capsules",
        "instant energy electrolyte beverage mix"
    ]),
    ("9403.20.90", "Metal furniture (industrial racks, steel desks, cabinets)", "Chapter 94: Furniture; lighting", [
        "heavy duty steel warehouse shelving rack", "stainless steel laboratory workbench", "metal office storage filing cabinet"
    ]),
    ("9405.42.90", "Luminaires and lighting fittings using LED light sources", "Chapter 94: Furniture; lighting", [
        "commercial LED high bay warehouse light", "architectural LED panel luminaire", "waterproof IP66 LED street lamp"
    ]),
]

MODIFIERS = [
    "", "grade A", "OEM", "export quality", "heavy duty", "commercial", "industrial",
    "precision", "bulk palletized", "boxed", "certified", "standard", "customs sample",
    "CE compliant", "ISO 9001", "replacement", "high efficiency", "2026 model"
]


def build_hs_training_data():
    rng = random.Random(42)
    texts = []
    labels = []
    meta = {}

    for code, desc, chapter, examples in HS_CATALOG:
        meta[code] = {"description": desc, "chapter": chapter}
        for ex in examples:
            # Original phrase
            texts.append(ex)
            labels.append(code)
            # Catalog description itself
            texts.append(desc)
            labels.append(code)
            # Realistic trade & invoice variations
            for _ in range(4):
                mod1 = rng.choice(MODIFIERS)
                mod2 = rng.choice(["units", "pcs", "pack", "assembly", "lot", ""])
                sku = f"SKU-{rng.randint(100, 999)}" if rng.random() < 0.3 else ""
                phrase = " ".join(p for p in [mod1, ex, mod2, sku] if p).strip()
                texts.append(phrase)
                labels.append(code)
                # Also add a word-permuted variant for invariance
                words = ex.split()
                if len(words) >= 3:
                    shuffled = words[:]
                    rng.shuffle(shuffled)
                    texts.append(" ".join(shuffled))
                    labels.append(code)

    return texts, labels, meta


def train_hs_classifier():
    print("Training WCO HS Tariff Code Classifier...")
    texts, labels, meta = build_hs_training_data()

    features = FeatureUnion([
        ("word_tfidf", TfidfVectorizer(ngram_range=(1, 2), lowercase=True, sublinear_tf=True)),
        ("char_tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True, sublinear_tf=True)),
    ])

    pipeline = Pipeline([
        ("features", features),
        ("clf", CalibratedClassifierCV(LinearSVC(C=1.5, random_state=42), cv=3, method="sigmoid")),
    ])

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_scores = cross_val_score(pipeline, texts, labels, cv=cv, scoring="accuracy")
    mean_acc = float(np.mean(cv_scores))

    pipeline.fit(texts, labels)

    artifact = {
        "pipeline": pipeline,
        "meta": meta,
        "classes": list(pipeline.classes_),
        "cv_accuracy": mean_acc,
        "sample_count": len(texts),
    }
    out_path = MODELS_DIR / "hs_classifier.joblib"
    joblib.dump(artifact, out_path)
    print(f"  -> Saved {out_path} ({len(texts)} samples, {len(meta)} HS codes, 5-fold CV acc = {mean_acc:.4f})")
    return mean_acc, len(texts), len(meta)


def load_real_invoice_stats():
    """Samples real invoice amounts & currencies from ../dataset.csv for authentic distributions."""
    amounts = []
    currencies = []
    if DATASET_CSV.exists():
        with open(DATASET_CSV, "r", encoding="utf-8", errors="ignore") as f:
            reader = csv.DictReader(f)
            for idx, row in enumerate(reader):
                if idx >= 15000:
                    break
                try:
                    amt = float(row.get("total_open_amount", 0) or 0)
                    curr = (row.get("invoice_currency") or "USD").strip().upper()
                    if amt > 0:
                        amounts.append(amt)
                        currencies.append(curr)
                except ValueError:
                    continue
    if not amounts:
        amounts = [1200.0, 5400.0, 18450.0, 42000.0, 750.0]
        currencies = ["USD", "USD", "USD", "EUR", "CAD"]
    return amounts, currencies


def train_clearance_risk_model():
    print("Training Customs Clearance & Anomaly Risk Model (grounded in dataset.csv)...")
    real_amounts, real_currencies = load_real_invoice_stats()
    rng = random.Random(2026)

    # Feature vector:
    # [has_hs, has_seller, has_buyer, has_desc, log_val, log_wt, log_qty,
    #  log_unit_price, log_val_per_kg, valid_currency, restricted_cargo]
    X = []
    y = []  # 0 = Cleared/Passed, 1 = Needs Review (Warning), 2 = Critical Hold

    for i in range(6000):
        amt = rng.choice(real_amounts)
        curr = rng.choice(real_currencies)
        qty = rng.randint(1, 1500)
        wt = max(0.5, round(qty * rng.uniform(0.1, 4.5), 2))
        restricted = 1 if rng.random() < 0.14 else 0

        # Sample compliance scenarios
        scenario = rng.random()
        if scenario < 0.34:
            # Clean compliant invoice
            has_hs, has_seller, has_buyer, has_desc = 1, 1, 1, 1
            valid_curr = 1 if curr in {"USD", "EUR", "GBP", "CAD", "INR", "JPY", "AUD"} else 0
            label = 1 if restricted else (0 if valid_curr else 1)
        elif scenario < 0.72:
            # Missing critical statutory fields (no HS, or no seller, or no buyer, or zero value)
            has_hs = 0 if rng.random() < 0.6 else 1
            has_seller = 0 if rng.random() < 0.45 else 1
            has_buyer = 0 if rng.random() < 0.4 else 1
            has_desc = 0 if rng.random() < 0.25 else 1
            if rng.random() < 0.2:
                amt = 0.0
            valid_curr = 1
            if has_hs == 0 or has_seller == 0 or has_buyer == 0 or amt <= 0:
                label = 2
            else:
                label = 1
        else:
            # Logistics/weight/quantity warnings or valuation outlier
            has_hs, has_seller, has_buyer, has_desc = 1, 1, 1, 1
            if rng.random() < 0.5:
                wt = 0.0
            if rng.random() < 0.4:
                qty = 0
            valid_curr = 1 if rng.random() < 0.8 else 0
            if wt <= 0 or qty <= 0 or valid_curr == 0 or restricted == 1:
                label = 1
            else:
                label = 0

        unit_price = (amt / qty) if qty > 0 else amt
        val_per_kg = (amt / wt) if wt > 0 else amt

        vec = [
            has_hs,
            has_seller,
            has_buyer,
            has_desc,
            math.log1p(max(0.0, amt)),
            math.log1p(max(0.0, wt)),
            math.log1p(max(0, qty)),
            math.log1p(max(0.0, unit_price)),
            math.log1p(max(0.0, val_per_kg)),
            valid_curr,
            restricted,
        ]
        X.append(vec)
        y.append(label)

    X_arr = np.array(X, dtype=np.float64)
    y_arr = np.array(y, dtype=np.int32)

    clf = GradientBoostingClassifier(
        n_estimators=140,
        learning_rate=0.08,
        max_depth=4,
        random_state=42,
    )

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_scores = cross_val_score(clf, X_arr, y_arr, cv=cv, scoring="accuracy")
    mean_acc = float(np.mean(cv_scores))

    clf.fit(X_arr, y_arr)

    feature_names = [
        "has_hs_code",
        "has_seller",
        "has_buyer",
        "has_description",
        "log_declared_value",
        "log_gross_weight",
        "log_quantity",
        "log_unit_price",
        "log_value_per_kg",
        "valid_currency",
        "restricted_or_dg_cargo",
    ]
    importances = {
        name: round(float(imp), 4)
        for name, imp in zip(feature_names, clf.feature_importances_)
    }

    artifact = {
        "model": clf,
        "feature_names": feature_names,
        "importances": importances,
        "cv_accuracy": mean_acc,
        "dataset_csv_rows_sampled": len(real_amounts),
    }
    out_path = MODELS_DIR / "clearance_risk_model.joblib"
    joblib.dump(artifact, out_path)
    print(f"  -> Saved {out_path} (6000 samples, real dataset rows={len(real_amounts)}, 5-fold CV acc = {mean_acc:.4f})")
    return mean_acc, len(real_amounts), importances


def main():
    hs_acc, hs_samples, hs_classes = train_hs_classifier()
    risk_acc, csv_rows, importances = train_clearance_risk_model()

    metrics = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "hs_classifier": {
            "algorithm": "FeatureUnion(Word+Char TF-IDF) + Calibrated LinearSVC",
            "training_samples": hs_samples,
            "hs_classes_covered": hs_classes,
            "cv_5fold_accuracy": round(hs_acc, 4),
        },
        "clearance_risk_model": {
            "algorithm": "GradientBoostingClassifier (140 trees)",
            "real_dataset_csv_rows_sampled": csv_rows,
            "cv_5fold_accuracy": round(risk_acc, 4),
            "feature_importances": importances,
        },
    }
    metrics_path = MODELS_DIR / "training_metrics.json"
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
    print(f"Training complete! Metrics written to {metrics_path}")


if __name__ == "__main__":
    main()
