# Paku Trace — System Architecture

## 1. Four-Layer Huawei Cloud VPC Architecture

```
+---------------------------------------------------------------------------------+
| LAYER 1: EDGE & FIELD CLIENTS                                                   |
| [Offline-First PWA (GNSS + IndexedDB + Cached Tiles)]   [Technician Review UI]  |
| [Planned Ext: WhatsApp Business API (Voice Notes)]      (GeoJSON <25 MB Export) |
+--------------------------|------------------------------------|-----------------+
                           | HTTPS (TLS)                        | HTTPS (TLS)
                           v                                    v
+---------------------------------------------------------------------------------+
| HUAWEI CLOUD VPC (Production / Pilot Deployment)                                |
|  [Huawei Cloud ELB] -> HTTPS Routing & TLS Termination                          |
|         |                                                                       |
|         v                                                                       |
|  [Huawei Cloud ECS] -> FastAPI Core + Shapely RFC 7946 Validator + Async Worker |
|         |           -> Planned Ext: MCP Servers (MAG-SIPA / INIAP / Zoning)     |
|         +----> [Huawei Cloud DCS for Redis] (Session Cache & Task Queue)        |
|         +----> [Huawei Cloud Cloud Eye] (Latency & Worker Observability)        |
|         |                                                                       |
|         +---------------------------+-------------------------------------------+
|         v                           v                                           |
|  [Huawei Cloud OBS]          [Huawei Cloud RDS for PostgreSQL + PostGIS]        |
|  - Sentinel-1/2 GeoTIFFs     - WGS84 geometries (6-dec, GeoID overlap check)    |
|  - Before/after composites   - 5 COA/MAATE layers (SNAP, BVP, PFE, SB, Indig.)  |
|  - 5-yr segregated archive   - 5-state audit trail + SIMULATED_DEMO dataset     |
|         |                                                                       |
|         v                                                                       |
|  [Huawei Cloud ModelArts Standard] (Training, Notebooks & Inference)            |
|  - Multimodal Sentinel-1 SAR + Sentinel-2 Classifier vs. Optical Baseline       |
|  - Planned Ext: Whisper ASR + separate TTS endpoints (Rural Spanish)            |
|  [Huawei Cloud ModelArts Studio (MaaS)] (Planned Ext: DeepSeek/GLM RAG + MCP)   |
+---------------------------------------------------------------------------------+
```

## 2. Environment-Driven Cloud & Local Adapters

| Concern | Local Default (`docker compose up`) | Huawei Cloud Production Target | Env Variable |
|---|---|---|---|
| Spatial Database | `postgis/postgis:16-3.4` | **RDS for PostgreSQL (with PostGIS)** | `DATABASE_URL` |
| Cache & Queue | `redis:7-alpine` | **DCS for Redis** | `REDIS_URL` |
| Imagery & Archive | Local filesystem (`./local_storage`) | **Object Storage Service (OBS)** (`esdk-obs-python`) | `STORAGE_BACKEND=local\|obs` |
| Satellite Inference | Local PyTorch weights (`customize_service.py`) | **ModelArts Standard** real-time endpoint | `INFERENCE_BACKEND=local\|modelarts` |
| Agronomic RAG LLM | Deterministic offline grounded mock / Ollama | **ModelArts Studio (MaaS)** OpenAI-compatible API | `LLM_PROVIDER=mock\|ollama\|maas` |

## 3. Data Flow & Dual-Track Deterministic State Machine (Art. 9(1)(h))

1. **Offline Capture (`frontend_pwa/`):** Saves coordinates in `EPSG:4326` `[Lon, Lat]` with `>= 6` decimal places and device `gnss_accuracy_meters` in `IndexedDB`. Plots `> 3.5 ha` trigger closed Polygon capture (precautionary margin below EUDR Art. 2(28) `> 4 ha`).
2. **Idempotent Sync (`POST /api/v1/pwa/sync-geometry`):** Enforces RFC 7946 topology (`ST_IsValid`, `ST_IsSimple`, closed ring, no interior holes) and deduplicates retries via `(client_sync_id, geoid)` + `geoid` + `ST_Equals`. Geodesic area is computed strictly server-side for polygons via `ST_Area(geom::geography)/10000.0` (Point `ST_Area` is `0.0` and `declared_area_ha` is capped at `<= 3.5 ha`).
3. **Two-Tier COA Screening (`coa_checker.py`):**
   - Tier 1 (`SNAP_MAATE`) -> hard block `NO_ELEGIBLE_COA`.
   - Tier 2 (`BVP_MAATE`, `PFE_MAATE`, `SOCIO_BOSQUE`, `TERRITORIOS_INDIGENAS`) -> `REVISION_JURIDICO_AMBIENTAL`.
4. **Radar-Optical Satellite Review (`ml_satellite/`):** Fuses Sentinel-2 L2A indices (`NDVI`, `EVI`, `NDWI`, `s2cloudless` 20% mask) with Sentinel-1 SAR (`VV`, `VH`, `VH/VV`, GLCM texture) to distinguish temporary shade-tree pruning (`PENDIENTE_EVIDENCIA_CAMPO`) from post-2020 forest clearing (`NO_ELEGIBLE_EUDR`).
5. **Human Review & Export:** Cooperative technician records justification in immutable `review_decisions`. Export generates `< 25 MB` RFC 7946 GeoJSON (HTTP 413 if exceeded) containing only `ELEGIBLE_EXPORTACION` plots, while `APTA_AMBIENTAL_PENDIENTE_LEGALIDAD` plots remain blocked from TRACES NT export and receive MAG/SIGTIERRAS titling referrals.

## 4. Security & Ecuador LOPDP Compliance
- Zero real farmer PII, personal emails, phone numbers, national IDs, real farm coordinates, or OBS AK/SK credentials are committed to the public repository.
- All demonstration plots (`SYN-FARM-001`..`005`) and sample datasets carry `"data_origin": "SIMULATED_DEMO"`.
- Legal disclaimer is embedded in UI footers, exported GeoJSON bundles, QR Pre-Validation Passports, README, and slides.
