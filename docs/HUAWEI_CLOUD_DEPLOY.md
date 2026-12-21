# Huawei Cloud Minimal-Cost Deployment Guide (National & Regional Rounds)

> **Competition Budget Note:** Huawei ICT Competition vouchers are provided only in **Regional and Global** stages (NOT Preliminary or National stages). This recipe lets the team deploy Paku Trace cleanly on a minimal-cost single-node Huawei Cloud setup while remaining 100% compatible with full multi-service production scaling.

## 1. Minimum-Cost Single-Node Huawei Cloud Recipe (ECS + OBS + RDS)
1. **Huawei Cloud ECS (2 vCPU / 4 GB RAM, Ubuntu 22.04/24.04 LTS):**
   - Install Docker Engine + Docker Compose plugin.
   - Clone the repository and configure `.env` from `.env.example`.
   - Open inbound ports `80` / `443` (or `8080` for demo testing) via Security Group behind **ELB (Elastic Load Balance)** with TLS termination.
2. **Huawei Cloud RDS for PostgreSQL (PostgreSQL 16 + PostGIS extension):**
   - *Important:* Always select **RDS for PostgreSQL** (PostgreSQL 13–18 supports 90+ extensions including PostGIS). **Never** use MySQL for PostGIS spatial queries.
   - Enable `CREATE EXTENSION IF NOT EXISTS postgis;` and apply `backend/migrations/001_init.sql`.
   - Point `DATABASE_URL=postgresql://<user>:<pass>@<rds-private-ip>:5432/paku_trace`.
3. **Huawei Cloud OBS (Object Storage Service):**
   - Create a private bucket (e.g., `paku-trace-archive`) for dated Sentinel-1/2 GeoTIFFs, field photos, and 5-year EUDR compliance audit retention.
   - Set `STORAGE_BACKEND=obs`, `OBS_ENDPOINT`, `OBS_BUCKET`, `OBS_ACCESS_KEY`, `OBS_SECRET_KEY` in `.env` (never commit `.env`), and install `esdk-obs-python`.
4. **Huawei Cloud ModelArts Standard (Training & Real-Time Inference):**
   - Package `ml_satellite/customize_service.py`, `ml_satellite/config.json`, and `ml_satellite/weights/radar_optical_fusion.pt` + `optical_baseline.pt` inside a ModelArts custom PyTorch model directory.
   - Deploy as a ModelArts real-time endpoint and set `INFERENCE_BACKEND=modelarts`, `MODELARTS_ENDPOINT`, and `MODELARTS_TOKEN` in `.env`.
   - Record the real `Run ID`, region, and console screenshot for Regional/National evidence.
5. **Huawei Cloud ModelArts Studio (MaaS) for Grounded Agronomic RAG:**
   - Verify your active region's MaaS hostname and API key in the Huawei Cloud console (example placeholder: `https://api-<region>.modelarts-maas.com/v1`).
   - Set `LLM_PROVIDER=maas`, `MAAS_BASE_URL`, `MAAS_API_KEY`, and `MAAS_MODEL` (e.g., `DeepSeek-V3`) in `.env`.
6. **Observability (Cloud Eye & DCS for Redis):**
   - Point `REDIS_URL` to **DCS for Redis** for asynchronous satellite/webhook queues and monitor ECS/RDS metrics in **Cloud Eye**.

## 2. Reproducible Local Verification (Zero Cloud Cost)
```bash
cp .env.example .env
docker compose up --build -d
python backend/scripts/seed_db.py  # invoked automatically by backend container
```
Access:
- Technician Portal: `http://localhost:8080/portal/`
- Offline-First PWA: `http://localhost:8080/pwa/`
- Agronomic RAG Extension: `http://localhost:8080/rag/`
- API Health: `http://localhost:8080/health`
