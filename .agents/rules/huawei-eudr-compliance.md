---
trigger: model_decision
description: "Apply whenever creating or editing geospatial validation, PostGIS SQL migrations, COA environmental checks, EUDR GeoJSON exports, or ModelArts Sentinel-1/2 inference packaging."
---
# Huawei Cloud, PostGIS & EUDR Compliance Guardrails
1. Always store geometries in `EPSG:4326` with `[Lon, Lat]` order and enforce >= 6 decimal precision before accepting payloads.
2. Compute parcel area with `ST_Area(geom::geography) / 10000.0` in PostGIS; never let client requests overwrite computed area.
3. Deduplicate offline retries using an idempotent key `(client_sync_id, geoid)` where `geoid` is a canonical SHA-256 prefix of the rounded WGS84 geometry, plus `ST_Equals` / `ST_Overlaps` checks.
4. ModelArts Standard custom inference package must place `customize_service.py` as the fixed inference entry script inside the model package directory alongside `config.json` and model weights.
5. Check GeoJSON export size explicitly (`len(bytes) < 25 * 1024 * 1024`); return HTTP 413 with splitting guidance if >= 25 MB.
6. Whenever writing agronomic RAG prompts or API endpoints, enforce mandatory source citations (`doc_title`, `year`, `page`) and reject future price-forecasting queries (return read-only historical MAG-SIPA reference notice instead).
