# Paku Trace — Offline Plot Mapping, Radar-Optical Satellite Review & AI Agronomic Support

**11th Huawei ICT Competition 2026–2027 · Latin America · Innovation Competition (*Creating Innovative AI Applications Powered by Huawei Cloud*)**
**Institution:** Pontificia Universidad Católica del Ecuador (PUCE)
**Instructor:** Nelson Esteban Salgado Reyes
**Registered Team (3 Students):** Paúl Alexander Rosero Carrión (Team Leader), Gabriel Alejandro Aguinaga Troya, Joselyn Lissette Cadena Chavez
*(Internal research contribution acknowledgement: Alejandro Sebastian Flores Lugmana)*

> **Legal Disclaimer:** Technical decision-support and pre-validation aid. Alerts open human review; Paku Trace does **NOT** issue official export certificates, government permits, or EU TRACES NT Due Diligence Statements.

---

## 1. Problem Context & Value Proposition
- **EUDR Compliance Deadline:** Under Regulation (EU) 2023/1115 (cut-off date **2020-12-31**), cocoa and coffee entering the EU require deforestation-free proof, national legality (Art. 9(1)(h)), and WGS84 geolocation (`>= 6` decimal places; polygon mandatory `> 4 ha` under Art. 2(28)). General application starts **2026-12-30** (large/medium operators + micro/small already under EUTR), **2027-06-30** (remaining micro/small), and **2027-12-30** (new Annex I items such as soluble coffee). Ecuador is classified as **Standard Risk** (Reg. (EU) 2025/1093, `>= 3%` annual operator checks).
- **Ecuadorian Smallholder Reality:** Cocoa sustains ~397,000 producers (~70% smallholders, >150,000 families) with USD 1,298.63M in 2024 EU bean exports (38.7% of total bean export value). Coffee expansion targets 40% Sierra / 40% Amazonia / 19% Costa / 1% Galapagos (36% EU destination; 41% historic lack of legal land title per BCE Apuntes Económicos N.º 40). Rural digital barriers are severe (20.5% rural computer use, INEC 2020; 5/10 rural internet access, INEC 2024).
- **Initial Pilot Scope:** Focused first on a smallholder **cocoa** cooperative in Ecuador, with coffee as Phase 2 expansion.
- **Why Optical-Only & Manual Tools Fail:** Existing free tools (e.g., TerraTrac v6.0, Jan 2025) offer offline Android CRUD forms and external FAO Whisp validation without integrated AI, requiring manual GeoJSON merging via Excel/QGIS/Python and producing false deforestation alerts when cocoa shade trees are pruned under tropical clouds.

---

## 2. Target Four-Layer Huawei Cloud Architecture

> **Deployment status (National stage, 29 Dec 2026):** the diagram below is the TARGET pilot architecture. What is actually deployed and verified on Huawei Cloud is Docker Compose (Nginx, FastAPI, PostGIS 16, Redis) on one ECS instance in AP-Singapore, plus an OBS bucket used as a project file store. ELB, DCS, Cloud Eye dashboards, RDS, ModelArts and ModelArts Studio (MaaS) are planned and NOT used. The live run uses `storage_backend=local`, `inference_backend=local` and `llm_provider=mock`. See `cloud_evidence/` in the submission.

```
[Layer 1: Edge]      Offline-First PWA (IndexedDB + Cached Tiles + GNSS)  |  Technician Review Portal
                                      | HTTPS (TLS)
[Layer 2: Compute]   Huawei Cloud ELB -> ECS (FastAPI + Shapely + Async)  |  DCS for Redis + Cloud Eye
                                      |
[Layer 3: Data]      Huawei Cloud OBS (S1/S2 GeoTIFFs + 5-yr Vault)       |  RDS for PostgreSQL (PostGIS)
                                      |
[Layer 4: AI/MLOps]  ModelArts Standard (S1 SAR + S2 Fusion)             |  ModelArts Studio (MaaS RAG)
```

- **Environment-Driven Adapters:** Runs 100% locally via `docker compose up --build` and switches to Huawei Cloud via environment variables (`STORAGE_BACKEND=local|obs`, `INFERENCE_BACKEND=local|modelarts`, `LLM_PROVIDER=mock|ollama|maas`).
- **Low-Cost National Deployment Recipe:** See [docs/HUAWEI_CLOUD_DEPLOY.md](docs/HUAWEI_CLOUD_DEPLOY.md) for a minimal single-node ECS + OBS + RDS for PostgreSQL deployment guide (since competition vouchers are provided only in Regional/Global rounds).

---

## 3. Quickstart & Reproduction

### Option A: Full Docker Compose Stack (PostGIS 16 + Redis 7 + FastAPI + Nginx)
```bash
cp .env.example .env
docker compose up --build -d
```
Open:
- **Technician Review Portal:** http://localhost:8080/portal/
- **Offline-First Field PWA:** http://localhost:8080/pwa/
- **Grounded Agronomic RAG Extension:** http://localhost:8080/rag/
- **Health Endpoint:** http://localhost:8080/health

### Option B: Local Python 3.13 Verification
```bash
python -m venv .venv
.venv\Scripts\activate  # or source .venv/bin/activate
pip install -r backend/requirements.txt -r ml_satellite/requirements.txt
python rag_extension/ingestar.py --solo-texto
python ml_satellite/train.py
python ml_satellite/customize_service.py
pytest backend/tests/test_pipeline.py -v
```

---

## 4. Real Executed Benchmark (`SIMULATED_DEMO`)

> **Transparency Notice (`SIMULATED_DEMO`):** All metrics below come directly from executing `python ml_satellite/train.py` on a strictly **farm-separated** (`45` training farms / `18` held-out test farms, `0` farm overlap) synthetic Sentinel-1 SAR + Sentinel-2 dataset (`ml_satellite/training_logs/metrics.json`). They verify pipeline behavior and **must not** be interpreted as real Ecuadorian field-farm accuracy.

| Model (`SIMULATED_DEMO`) | Accuracy | Macro F1 | Forest-Loss F1 | Shaded-Cocoa Pruning False-Alert Rate | Confusion Matrix (`[Stable, Pruning, Loss]`) |
|---|---:|---:|---:|---:|---|
| **OpticalOnlyBaseline** (Sentinel-2 only) | `0.7199` | `0.7178` | `0.6007` | `0.4236` (`61 / 144`) | `[[144, 0, 0], [4, 79, 61], [0, 56, 88]]` |
| **RadarOpticalFusionNet** (Sentinel-1 SAR + Sentinel-2) | `0.9722` | `0.9722` | `0.9756` | `0.0208` (`3 / 144`) | `[[143, 1, 0], [4, 137, 3], [0, 4, 140]]` |

- **Automated Verification (`pytest backend/tests/test_pipeline.py -v`):** **8 / 8 tests passed** (saved in [docs/test_execution_log.txt](docs/test_execution_log.txt)), covering 6-decimal WGS84 enforcement, self-intersecting polygon rejection, Point `> 3.5 ha` Polygon enforcement, idempotent sync across new client UUIDs, overlap alerts, two-tier 5-layer COA checks (`SNAP_MAATE` hard block vs `BVP_MAATE` human review), Art. 9(1)(h) export exclusion + MAG/SIGTIERRAS referral, ModelArts `customize_service.py` smoke test, bilingual EN/ES RAG price-forecast guardrail, and `< 25 MB` HTTP 413 GeoJSON export guard.

---

## 5. Synthetic Demo Dataset (`SYN-FARM-001`..`005` — `SIMULATED_DEMO`)

| Farm ID | Geometry | Effective Area | COA / Satellite Scenario | Deterministic State |
|---|---|---:|---|---|
| `SYN-FARM-001` | Point | 2.8 ha | Clean S1/S2, `VERIFIED_TITLE` | `ELEGIBLE_EXPORTACION` |
| `SYN-FARM-002` | Polygon | ~4.2 ha | Shade-tree pruning (`REVIEW_PRUNING`) | `PENDIENTE_EVIDENCIA_CAMPO` |
| `SYN-FARM-003` | Polygon | ~3.8 ha | Clean S1/S2, `MAG_IN_PROCESS` | `APTA_AMBIENTAL_PENDIENTE_LEGALIDAD` |
| `SYN-FARM-004` | Polygon | ~5.1 ha | Intersects `BVP_MAATE` (Tier-2) | `REVISION_JURIDICO_AMBIENTAL` |
| `SYN-FARM-005` | Polygon | ~4.6 ha | Intersects `SNAP_MAATE` (Tier-1) + loss | `NO_ELEGIBLE_COA` |

---

## 6. Repository Structure & License
- `backend/`: FastAPI core, PostgreSQL/PostGIS migrations (`001_init.sql`), adapters (`obs`, `modelarts`), and `pytest` suite.
- `ml_satellite/`: Sentinel-1/2 feature pipeline, PyTorch training/evaluation, `customize_service.py`, `.pt` weights, and `training_logs/`.
- `rag_extension/`: Refactored grounded RAG module (`LLM_PROVIDER=mock|ollama|maas`), bilingual price-forecasting guardrail, and `sample_corpus/`.
- `frontend_pwa/` & `frontend_portal/`: Offline-First IndexedDB PWA and Cooperative Technician Review Portal.
- `docs/` & `demo/`: Architecture, Design Document (MD/PDF), 12-slide PPTX deck, 3-minute MP4 demo recorder, and ZIP packager.

Licensed under the [Apache License 2.0](LICENSE).
