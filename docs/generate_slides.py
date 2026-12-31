"""Generates the 12-slide National Stage deck (`docs/Paku_Trace_National_Slides.pptx`)
using REAL executed metrics from `ml_satellite/training_logs/metrics.json` and PNG charts.
"""

from __future__ import annotations

import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
LOGS_DIR = ROOT / "ml_satellite" / "training_logs"
DOCS_DIR = ROOT / "docs"

GREEN = RGBColor(20, 83, 45)
LIGHT_GREEN = RGBColor(236, 253, 245)
AMBER = RGBColor(180, 83, 9)
DARK = RGBColor(24, 33, 27)
MUTED = RGBColor(90, 105, 95)
WHITE = RGBColor(255, 255, 255)


def add_header(slide, title: str, subtitle: str = "") -> None:
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(1.05))
    bar.fill.solid()
    bar.fill.fore_color.rgb = GREEN
    bar.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(0.55), Inches(0.15), Inches(12.2), Inches(0.55))
    p = tb.text_frame.paragraphs[0]
    p.text = title
    p.font.size = Pt(24)
    p.font.bold = True
    p.font.color.rgb = WHITE

    if subtitle:
        tb2 = slide.shapes.add_textbox(Inches(0.55), Inches(0.68), Inches(12.2), Inches(0.32))
        p2 = tb2.text_frame.paragraphs[0]
        p2.text = subtitle
        p2.font.size = Pt(12)
        p2.font.color.rgb = RGBColor(209, 250, 229)


def add_footer(slide, text: str) -> None:
    tb = slide.shapes.add_textbox(Inches(0.5), Inches(7.08), Inches(12.3), Inches(0.35))
    p = tb.text_frame.paragraphs[0]
    p.text = text
    p.font.size = Pt(9.5)
    p.font.italic = True
    p.font.color.rgb = MUTED


def add_bullets(slide, x, y, w, h, items: list[str], font_size: int = 16) -> None:
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for idx, item in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.text = f"• {item}"
        p.font.size = Pt(font_size)
        p.font.color.rgb = DARK
        p.space_after = Pt(10)


def main() -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    metrics_path = LOGS_DIR / "metrics.json"
    if not metrics_path.exists():
        raise FileNotFoundError("Run ml_satellite/train.py before generating slides.")
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    opt = metrics["optical_only_baseline"]
    fus = metrics["radar_optical_fusion"]
    split = metrics["split_summary"]

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # Slide 1: Title
    s1 = prs.slides.add_slide(blank)
    bg = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = GREEN
    bg.line.fill.background()
    t = s1.shapes.add_textbox(Inches(0.9), Inches(1.5), Inches(11.5), Inches(2.2))
    tf = t.text_frame
    tf.word_wrap = True
    p0 = tf.paragraphs[0]
    p0.text = "Paku Trace"
    p0.font.size = Pt(48)
    p0.font.bold = True
    p0.font.color.rgb = WHITE
    p1 = tf.add_paragraph()
    p1.text = "Offline Plot Mapping, Radar-Optical Satellite Review and AI Agronomic Support for Ecuadorian Cocoa and Coffee"
    p1.font.size = Pt(22)
    p1.font.color.rgb = RGBColor(209, 250, 229)

    meta = s1.shapes.add_textbox(Inches(0.9), Inches(4.5), Inches(11.5), Inches(2.2))
    mtf = meta.text_frame
    mtf.word_wrap = True
    for line in [
        "11th Huawei ICT Competition 2026–2027 · Latin America Innovation Competition",
        "University: Pontificia Universidad Católica del Ecuador (PUCE)",
        "Instructor: Nelson Esteban Salgado Reyes",
        "Registered Team: Paúl Alexander Rosero Carrión (Leader), Gabriel Alejandro Aguinaga Troya, Joselyn Lissette Cadena Chavez",
        "Technical decision-support and pre-validation aid; does NOT issue official export certificates or TRACES NT DDS.",
    ]:
        pm = mtf.add_paragraph()
        pm.text = line
        pm.font.size = Pt(14)
        pm.font.color.rgb = WHITE

    # Slide 2: Market & Regulatory Bottleneck
    s2 = prs.slides.add_slide(blank)
    add_header(s2, "1. Regulatory & Market Urgency (EUDR + Ecuador Cocoa)", "Application Value (40% National Rubric)")
    add_bullets(s2, 0.7, 1.35, 11.9, 5.4, [
        "EU Deforestation Regulation (Reg. (EU) 2023/1115) mandates deforestation-free plots after cut-off 2020-12-31.",
        "Application dates: 2026-12-30 (large/medium + EUTR micro/small), 2027-06-30 (remaining micro/small), 2027-12-30 (new Annex I e.g. soluble coffee).",
        "Ecuador is classified Standard Risk (Reg. (EU) 2025/1093): >=3% annual operator checks, zero simplified exemption.",
        "2024 cocoa bean exports to EU: USD 1,298.63M (38.7% of USD 3,352.6M total bean exports); ~397,000 producers (~70% smallholders).",
        "Last-mile registration gap (distinct populations): 14,433 registered cocoa operators in Agrocalidad (Feb 2022) vs. >100,000 GUIA target.",
    ], font_size=18)
    add_footer(s2, "Sources: European Commission, BCE, MAG-SIPA, Agrocalidad, ANECACAO / Zero Deforestation Hub (2024–2026).")

    # Slide 3: Field Reality
    s3 = prs.slides.add_slide(blank)
    add_header(s3, "2. Rural Connectivity, Land Tenure & Disease Losses", "Why Offline-First + Grounded Agronomy Matter")
    add_bullets(s3, 0.7, 1.35, 11.9, 5.4, [
        "Rural digital divide: only 20.5% rural computer usage (INEC 2020) and 5/10 rural internet access vs. 7/10 urban (INEC 2024).",
        "Coffee expansion readiness: 40% Sierra / 40% Amazonia / 19% Costa / 1% Galapagos; 36% EU destination; 41% historic tenure gap (BCE Apuntes N.40).",
        "Optical-only maps trigger false deforestation alerts during routine shade-tree pruning and under tropical cloud cover.",
        "Agronomic losses: moniliasis & witches' broom cause up to 80% yield loss in cocoa while MAG-SIPA & 44 INIAP PCC trials remain in static PDFs.",
    ], font_size=18)
    add_footer(s3, "First pilot starts with a smallholder cocoa cooperative in Ecuador; coffee follows in Phase 2.")

    # Slide 4: Competitive Comparison Table
    s4 = prs.slides.add_slide(blank)
    add_header(s4, "3. Competitive Gap vs. TerraTrac v6.0 (Jan 2025)", "Replacing Manual Desktop GIS with Automated Huawei Cloud Pre-Validation")
    rows_data = [
        ["Capability", "TerraTrac v6.0 (Jan 2025)", "Paku Trace (Huawei Cloud MVP)"],
        ["Offline Mobile Capture", "Android CRUD forms only", "Offline-First PWA (IndexedDB + Cached Tiles + GNSS Margin)"],
        ["GeoJSON Merging", "Manual via Excel, QGIS, or Python scripts", "Automated server-side PostGIS + 1-click <25 MB bundle"],
        ["Area & Precision Guard", "Manual override risks & GNSS drift", "Server-side geodesic ST_Area + >=6 decimals + (client_sync_id, geoid)"],
        ["Satellite AI & Shade Pruning", "0% integrated AI (external FAO Whisp)", "Sentinel-1 SAR + Sentinel-2 fusion on ModelArts Standard"],
        ["National COA Screening", "Not built-in", "2-tier ST_Intersects across all 5 MAATE/COA layers + 5 states"],
        ["Agronomic Extension", "None", "Grounded MAG-SIPA / INIAP RAG (MaaS/Ollama) + price-forecast block"],
    ]
    tbl = s4.shapes.add_table(len(rows_data), 3, Inches(0.6), Inches(1.3), Inches(12.1), Inches(5.3)).table
    for r_i, row in enumerate(rows_data):
        for c_i, val in enumerate(row):
            cell = tbl.cell(r_i, c_i)
            cell.text = val
            p = cell.text_frame.paragraphs[0]
            p.font.size = Pt(13)
            if r_i == 0:
                cell.fill.solid()
                cell.fill.fore_color.rgb = GREEN
                p.font.bold = True
                p.font.color.rgb = WHITE

    # Slide 5: Architecture
    s5 = prs.slides.add_slide(blank)
    add_header(s5, "4. Four-Layer Huawei Cloud VPC Architecture", "Local Docker Parity + Clean Cloud Adapters")
    add_bullets(s5, 0.7, 1.35, 11.9, 5.5, [
        "Layer 1 (Edge): Offline-First PWA (IndexedDB, Service Worker, Leaflet) + Cooperative Technician Review Portal.",
        "Layer 2 (Orchestration): Huawei Cloud ELB -> ECS (FastAPI + Shapely RFC 7946 Validator) + DCS for Redis + Cloud Eye.",
        "Layer 3 (Data & Spatial): Huawei Cloud OBS (Sentinel-1/2 GeoTIFFs & 5-yr audit archive) + RDS for PostgreSQL with native PostGIS.",
        "Layer 4 (AI & MLOps): ModelArts Standard (customize_service.py S1+S2 inference) + ModelArts Studio MaaS (OpenAI-compatible RAG).",
        "National Cost Strategy: Minimal single-node ECS + Docker / OBS / RDS recipe (no competition vouchers in Preliminary/National rounds).",
    ], font_size=17)
    add_footer(s5, "Environment flags: STORAGE_BACKEND=local|obs, INFERENCE_BACKEND=local|modelarts, LLM_PROVIDER=mock|ollama|maas.")

    # Slide 6: Offline PWA & PostGIS
    s6 = prs.slides.add_slide(blank)
    add_header(s6, "5. Offline-First PWA & PostGIS Topology Guardrails", "Zero Duplicate Syncs & Strict RFC 7946 Enforcement")
    add_bullets(s6, 0.7, 1.35, 11.9, 5.5, [
        "Single Hectare Rule: Polygon legally required >4 ha (EUDR Art. 2(28)); Paku Trace triggers Polygon capture >3.5 ha as GNSS margin.",
        "Point plots (<=3.5 ha) keep ST_Area = 0.0 and validate declared_area_ha <= 3.5 ha; Polygons compute geodesic ST_Area(geom::geography)/10000.0.",
        "WGS84 (EPSG:4326) [Lon, Lat] order with >=6 decimal places; rejects self-intersecting, collinear, unclosed, or holed polygons (HTTP 422).",
        "Idempotent deduplication via (client_sync_id, geoid), geoid UNIQUE, and PostGIS ST_Equals / ST_Overlaps overlap alerts.",
    ], font_size=18)

    # Slide 7: Algorithmic Innovation
    s7 = prs.slides.add_slide(blank)
    add_header(s7, "6. Innovation: Radar-Optical Shade Disambiguation", "Sentinel-1 SAR + Sentinel-2 L2A Fusion on ModelArts Standard")
    add_bullets(s7, 0.7, 1.35, 11.9, 5.5, [
        "Optical indices alone (NDVI, EVI, NDWI masked with s2cloudless at 20%) drop sharply during lawful cocoa shade-tree pruning.",
        "Sentinel-1 GRD SAR penetrates tropical clouds and captures volumetric canopy structure via VV, VH, VH/VV ratio, and GLCM texture.",
        "OpticalOnlyBaseline (6 features) vs. RadarOpticalFusionNet (6 optical + 8 SAR features) trained on identical farm-disjoint splits.",
        "Hero Case SYN-FARM-002 (4.2 ha): Optical flags FOREST_LOSS falsely; Fusion classifies REVIEW_PRUNING -> human photo verification.",
    ], font_size=18)

    # Slide 8: Real Executed Benchmark
    s8 = prs.slides.add_slide(blank)
    add_header(s8, "7. Executed ML Benchmark (SIMULATED_DEMO)", "Real Output from ml_satellite/train.py (Zero Pixel Leakage)")
    bar_img = LOGS_DIR / "shade_alert_comparison.png"
    cm_img = LOGS_DIR / "confusion_matrices.png"
    if bar_img.exists():
        s8.shapes.add_picture(str(bar_img), Inches(0.45), Inches(1.25), width=Inches(6.0))
    if cm_img.exists():
        s8.shapes.add_picture(str(cm_img), Inches(6.55), Inches(1.45), width=Inches(6.3))
    summary = s8.shapes.add_textbox(Inches(0.55), Inches(5.75), Inches(12.2), Inches(1.2))
    stf = summary.text_frame
    stf.word_wrap = True
    sp = stf.paragraphs[0]
    sp.text = (
        f"Split: {split['train_farms']} train farms ({split['train_samples']} samples) vs. {split['test_farms']} held-out test farms "
        f"({split['test_samples']} samples), farm_overlap={split['farm_overlap_count']}. | "
        f"Optical-Only Macro F1={opt['macro_f1']:.4f}, Shade False-Alert Rate={opt['shaded_cocoa_false_alert_rate']:.4f} | "
        f"Radar-Optical Macro F1={fus['macro_f1']:.4f}, Forest-Loss F1={fus['forest_loss_f1']:.4f}, "
        f"Shade False-Alert Rate={fus['shaded_cocoa_false_alert_rate']:.4f}."
    )
    sp.font.size = Pt(13.5)
    sp.font.bold = True
    add_footer(s8, "SIMULATED_DEMO: Pipeline verification benchmark on synthetic farm-separated data — NOT claimed as real Ecuador field accuracy.")

    # Slide 9: 5-State Engine & COA
    s9 = prs.slides.add_slide(blank)
    add_header(s9, "8. Two-Tier COA Screening & 5 Deterministic States", "EUDR Art. 9(1)(h) Dual-Track Governance")
    add_bullets(s9, 0.7, 1.35, 11.9, 5.5, [
        "1. ELEGIBLE_EXPORTACION (SYN-FARM-001): Clean S1/S2, free of COA conflict, verified title -> eligible for TRACES NT bundle.",
        "2. PENDIENTE_EVIDENCIA_CAMPO (SYN-FARM-002): Shade-pruning review -> technician documents rationale & photo in immutable audit trail.",
        "3. APTA_AMBIENTAL_PENDIENTE_LEGALIDAD (SYN-FARM-003): Clean satellite but MAG_IN_PROCESS -> blocked from EU export; MAG/SIGTIERRAS referral.",
        "4. REVISION_JURIDICO_AMBIENTAL (SYN-FARM-004): Hits Tier-2 COA (BVP_MAATE, PFE_MAATE, SOCIO_BOSQUE, TERRITORIOS_INDIGENAS).",
        "5. NO_ELEGIBLE_EUDR / NO_ELEGIBLE_COA (SYN-FARM-005): Hits Tier-1 SNAP_MAATE or post-2020 forest clearing -> hard inappealable block.",
    ], font_size=17)

    # Slide 10: AI Extension & QR
    s10 = prs.slides.add_slide(blank)
    add_header(s10, "9. Grounded Agronomic RAG & Anti-Commingling QR", "Migrated rag_extension/ + MAG Biological Yield Check")
    add_bullets(s10, 0.7, 1.35, 11.9, 5.5, [
        "Refactored original Ollama prototype into rag_extension/ supporting Huawei Cloud MaaS, Ollama, and deterministic offline mock.",
        "Grounds responses with verifiable source metadata (doc_title, year, section/page) across EUDR rules, INIAP PCC trials & MAG-SIPA.",
        "Bilingual EN/ES Anti-Speculation Guardrail: blocks future price forecasting and returns read-only historical MAG-SIPA reference notice.",
        "QR Pre-Validation Passport verifies harvest lot weight against MAG biological yield ceiling (e.g., 850 kg/ha) to prevent commingling.",
    ], font_size=18)

    # Slide 11: Verification & Legal Scope
    s11 = prs.slides.add_slide(blank)
    add_header(s11, "10. Automated Verification, LOPDP & Legal Disclaimer", "Reproducible Open-Source Engineering")
    add_bullets(s11, 0.7, 1.35, 11.9, 5.5, [
        "Automated pytest suite verifies precision (<6 dec 422), topology, >3.5 ha Point rejection, idempotency, COA tiers, RAG guardrail, and 413 export guard.",
        "Zero PII or real farm coordinates in public repo (Ecuador LOPDP); all demo farms SYN-FARM-001..005 tagged SIMULATED_DEMO.",
        "Legal Disclaimer: Technical decision-support and pre-validation aid. Alerts open human review; Paku Trace does NOT issue official export certificates, government permits, or EU TRACES NT Due Diligence Statements.",
    ], font_size=18)

    # Slide 12: Roadmap
    s12 = prs.slides.add_slide(blank)
    add_header(s12, "11. Cooperative Pilot Roadmap & Next Steps", "From National Submission to Regional & Field Validation")
    add_bullets(s12, 0.7, 1.35, 11.9, 5.5, [
        "Phase 1 (Current MVP): End-to-end Docker/PostGIS + ModelArts package + Offline PWA + Technician Portal + Grounded RAG.",
        "Phase 2 (Pre-Regional): Real Huawei Cloud ECS/OBS/RDS/ModelArts deployment Run IDs + cocoa cooperative field validation with LOPDP consent.",
        "Phase 3 (Scale): Coffee cooperative expansion, WhatsApp rural-Spanish voice notes (Whisper ASR + TTS), and separate GUIA / TRACES NT import tests.",
        "Team PUCE: Nelson Esteban Salgado Reyes (Instructor) · Paúl Rosero, Gabriel Aguinaga, Joselyn Cadena.",
    ], font_size=18)

    out_path = DOCS_DIR / "Paku_Trace_National_Slides.pptx"
    prs.save(str(out_path))
    print(f"Generated 12-slide deck -> {out_path}")


if __name__ == "__main__":
    main()
