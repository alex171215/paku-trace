# AGENTS.md — Paku Trace (Huawei ICT Competition 2026–2027 · LATAM Innovation)
## 1. Project Identity (Public-Safe Metadata)
- Project / Team Name: **Paku Trace**
- Official Entry Title: *Paku Trace — Offline Plot Mapping, Radar-Optical Satellite Review and AI Agronomic Support for Ecuadorian Cocoa and Coffee*
- University: Pontificia Universidad Católica del Ecuador (PUCE)
- Track: 11th Huawei ICT Competition 2026–2027 — Innovation Competition (LATAM · Creating Innovative AI Applications Powered by Huawei Cloud)
- Instructor: Nelson Esteban Salgado Reyes
- Registered Students (3): Paúl Alexander Rosero Carrión (Team Leader), Gabriel Alejandro Aguinaga Troya, Joselyn Lissette Cadena Chavez
- Internal acknowledgement (4th research contributor, not registered due to 3-student rule): Alejandro Sebastian Flores Lugmana
- Initial Pilot Scope: Smallholder **cocoa** cooperative in Ecuador (coffee expansion comes next).
## 2. Non-Negotiable Integrity, Legal & LOPDP Privacy Rules
1. **NO fabricated metrics, runs, or fake logs.** Every metric placed in `README.md`, `docs/`, slides, or `evaluation_report.json` MUST come from real script execution and be saved in `training_logs/` or `docs/test_execution_log.txt`.
2. **Tag all synthetic data explicitly** as `SIMULATED_DEMO` (JSON property `"data_origin": "SIMULATED_DEMO"`, slide footnote, video badge, README table). Never present synthetic benchmark outputs as real field-farm results.
3. **Zero PII or secrets in public repo (Ecuador LOPDP):** NEVER commit phone numbers, personal emails (e.g., from `_local_context/`), national IDs, real farmer names, real farm coordinates, API keys, OBS AK/SK keys, or session cookies. Use `.env.example` and synthetic IDs (`SYN-FARM-001`..`005`).
4. **Never commit `_local_context/`** or private PDFs containing account screenshots.
5. **Legal disclaimer everywhere (UI, exported GeoJSON metadata, Passport PDF/HTML, README, slides):**
"Technical decision-support and pre-validation aid. Alerts open human review; Paku Trace does NOT issue official export certificates, government permits, or EU TRACES NT Due Diligence Statements."
6. **Hard scope exclusions (DO NOT BUILD):** No open B2B Marketplace / payment / automated KYB portal, no price forecasting (historical MAG-SIPA reference price only), no proprietary IoT hardware, no official legal certificate generation.
## 3. Huawei Cloud Architecture Invariants
- Mandatory competition rule: the entry must use **at least one Huawei Cloud service** (`ECS`, `OBS`, `RDS for PostgreSQL`, `DCS for Redis`, `ModelArts Standard`, `ModelArts Studio MaaS`, `ELB`, `Cloud Eye`). Note: competition vouchers are NOT provided in the Preliminary or National rounds (Regional/Global only), so deployment guides MUST provide a minimal-cost single-node Huawei Cloud ECS + Docker / OBS / RDS recipe.
- Use **RDS for PostgreSQL** (PostgreSQL 13–18 supports 90+ extensions including PostGIS — NEVER reference MySQL for PostGIS!).
- Use clean environment-driven adapters so the repo runs 100% locally via `docker compose up --build` AND switches cleanly to Huawei Cloud:
- `STORAGE_BACKEND=local|obs` (`esdk-obs-python`)
- `INFERENCE_BACKEND=local|modelarts` (ModelArts Standard `customize_service.py` package contract)
- `LLM_PROVIDER=mock|ollama|maas` (ModelArts Studio MaaS OpenAI-compatible `POST {MAAS_BASE_URL}/chat/completions`, `Authorization: Bearer {MAAS_API_KEY}`, default placeholder `https://api-<region>.modelarts-maas.com/v1` — document that region-scoped keys/hostnames must be verified in the Huawei Cloud console).
- **Preserve and refactor existing `RAG/pruebaRag-main/pruebaRag-main/`** into `rag_extension/` (removing the duplicate `.zip` and double nesting ONLY after inspecting every file and backing up). Keep Ollama compatibility as fallback while adding the Huawei Cloud MaaS adapter and strict anti-price-speculation guardrail.
## 4. Domain & Regulatory Invariants (EUDR + Ecuador COA)
- EUDR cut-off date: **2020-12-31**.
- Application dates: **2026-12-30** (large/medium operators + micro/small already under EUTR), **2027-06-30** (remaining micro/small operators), **2027-12-30** (newly added Annex I items such as soluble coffee). Ecuador = **Standard Risk**.
- Parcel geometry rules: RFC 7946 GeoJSON, WGS84 (`EPSG:4326`), `[Lon, Lat]` order, **>= 6 decimal places**, non-collinear closed ring (>= 4 coordinates), valid/simple (`ST_IsValid`, `ST_IsSimple`), no interior holes, geodesic area via PostGIS `ST_Area(geom::geography)/10000.0` (never user-overridable!), **consolidated bundle < 25 MB**.
- **Single hectare rule:** Polygon legally mandatory **> 4 ha** (Art. 2(28) EUDR); platform triggers polygon capture **> 3.5 ha** as GNSS safety margin. Device GNSS accuracy is stored separately.
- **Five Ecuadorian COA/MAATE layers (two-tier check):**
- Tier 1 (strict / intangible -> hard block): `SNAP_MAATE`
- Tier 2 (regulated -> human documentary review): `BVP_MAATE`, `PFE_MAATE`, `SOCIO_BOSQUE`, `TERRITORIOS_INDIGENAS`
- **Five deterministic dual-track states (Art. 9(1)(h)):**
1. `ELEGIBLE_EXPORTACION`
2. `APTA_AMBIENTAL_PENDIENTE_LEGALIDAD` (blocked for EU export; keeps agronomic RAG + MAG/SIGTIERRAS titling referral)
3. `REVISION_JURIDICO_AMBIENTAL`
4. `PENDIENTE_EVIDENCIA_CAMPO`
5. `NO_ELEGIBLE_EUDR` / `NO_ELEGIBLE_COA`
## 5. Verification & Code Quality Rules
- Every milestone MUST be verified by running real commands (`pytest`, `python ml_satellite/train.py`, `docker compose config` / `up`, Playwright browser check).
- Never claim a UI or API works without running it and capturing real logs/screenshots.
- Separate training and test farms strictly at the farm level (zero pixel leakage across the same farm).
- Never commit generated temporary artifacts like `node_modules/`, `__pycache__/`, `.venv/`, or huge raw imagery.
- Keep `README.md` clear and reproducible in English (official competition language for Regional/Global verification — mismatch leads to disqualification!).
