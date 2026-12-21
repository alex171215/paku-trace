"""End-to-end verification suite for Paku Trace geospatial, COA, ML, RAG & export rules."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ml_satellite"))
sys.path.insert(0, str(ROOT / "rag_extension"))

from app.config import settings  # noqa: E402
from app.db import PakuRepository  # noqa: E402
import app.db as db_mod  # noqa: E402
import app.api.v1.pwa_sync as pwa_mod  # noqa: E402
import app.api.v1.plots as plots_mod  # noqa: E402
import app.api.v1.audits as audits_mod  # noqa: E402
import app.api.v1.reviews as reviews_mod  # noqa: E402
import app.api.v1.exports as exports_mod  # noqa: E402
import app.main as main_mod  # noqa: E402


@pytest.fixture()
def client(monkeypatch):
    """Creates an isolated seeded repository per test run (in-memory or live Postgres if set)."""
    test_repo = PakuRepository(database_url="")
    test_repo.seed_demo_data()
    for mod in (db_mod, pwa_mod, plots_mod, audits_mod, reviews_mod, exports_mod, main_mod):
        monkeypatch.setattr(mod, "repo", test_repo)
    return TestClient(main_mod.app)


def test_seeded_five_states_and_coa_layers(client: TestClient):
    res = client.get("/api/v1/plots")
    assert res.status_code == 200
    plots = {p["farm_id"]: p for p in res.json()["plots"]}
    assert len(plots) == 5
    assert plots["SYN-FARM-001"]["state"] == "ELEGIBLE_EXPORTACION"
    assert plots["SYN-FARM-002"]["state"] == "PENDIENTE_EVIDENCIA_CAMPO"
    assert plots["SYN-FARM-003"]["state"] == "APTA_AMBIENTAL_PENDIENTE_LEGALIDAD"
    assert plots["SYN-FARM-004"]["state"] == "REVISION_JURIDICO_AMBIENTAL"
    assert plots["SYN-FARM-005"]["state"] == "NO_ELEGIBLE_COA"

    # Point vs Polygon area rules
    assert plots["SYN-FARM-001"]["geom_type"] == "Point"
    assert plots["SYN-FARM-001"]["computed_area_ha"] == 0.0
    assert plots["SYN-FARM-001"]["declared_area_ha"] == 2.8
    assert plots["SYN-FARM-002"]["geom_type"] == "Polygon"
    assert 3.9 <= plots["SYN-FARM-002"]["computed_area_ha"] <= 4.5
    assert plots["SYN-FARM-002"]["requires_polygon"] is True

    coa = client.get("/api/v1/plots/layers/coa")
    assert coa.status_code == 200
    sources = {f["properties"]["layer_source"] for f in coa.json()["features"]}
    assert sources == {"SNAP_MAATE", "BVP_MAATE", "PFE_MAATE", "SOCIO_BOSQUE", "TERRITORIOS_INDIGENAS"}


def test_precision_and_point_over_3_5_ha_rejected(client: TestClient):
    # < 6 decimal places -> 422
    bad_prec = client.post(
        "/api/v1/pwa/sync-geometry",
        json={
            "client_sync_id": "test-bad-prec",
            "declared_area_ha": 2.0,
            "geometry": {"type": "Point", "coordinates": [-79.626, -1.002]},
        },
    )
    assert bad_prec.status_code == 422

    # Point > 3.5 ha -> 422 requiring Polygon
    bad_point_area = client.post(
        "/api/v1/pwa/sync-geometry",
        json={
            "client_sync_id": "test-big-point",
            "declared_area_ha": 3.8,
            "geometry": {"type": "Point", "coordinates": [-79.626123, -1.002456]},
        },
    )
    assert bad_point_area.status_code == 422
    assert "Polygon" in bad_point_area.json()["detail"]


def test_self_intersecting_polygon_rejected(client: TestClient):
    bowtie = {
        "client_sync_id": "test-bowtie",
        "geometry": {
            "type": "Polygon",
            "coordinates": [[
                [-79.611111, -1.011111],
                [-79.610111, -1.010111],
                [-79.611111, -1.010111],
                [-79.610111, -1.011111],
                [-79.611111, -1.011111],
            ]],
        },
    }
    res = client.post("/api/v1/pwa/sync-geometry", json=bowtie)
    assert res.status_code == 422


def test_idempotent_sync_and_overlap_detection(client: TestClient):
    syn2 = client.get("/api/v1/plots/SYN-FARM-002").json()
    # Resend exact geometry with a NEW client_sync_id -> still deduplicated to 1 row
    retry = client.post(
        "/api/v1/pwa/sync-geometry",
        json={
            "client_sync_id": "new-device-retry-uuid",
            "geometry": syn2["geometry"],
            "gnss_accuracy_meters": 3.8,
        },
    )
    assert retry.status_code == 200
    assert retry.json()["deduplicated"] is True
    assert retry.json()["farm_id"] == "SYN-FARM-002"
    assert len(client.get("/api/v1/plots").json()["plots"]) == 5

    # Partial overlap with SYN-FARM-002 -> flagged in overlap_farm_ids
    shifted = {
        "client_sync_id": "overlap-test",
        "geometry": {
            "type": "Polygon",
            "coordinates": [[
                [-79.622001, -1.006001],
                [-79.620001, -1.006001],
                [-79.620001, -1.004001],
                [-79.622001, -1.004001],
                [-79.622001, -1.006001],
            ]],
        },
    }
    ov = client.post("/api/v1/pwa/sync-geometry", json=shifted)
    assert ov.status_code == 200
    assert ov.json()["overlap_detected"] is True
    assert "SYN-FARM-002" in ov.json()["overlap_farm_ids"]


def test_shade_pruning_inference_and_human_review_workflow(client: TestClient):
    audit = client.post("/api/v1/audits/SYN-FARM-002/run")
    assert audit.status_code == 200
    data = audit.json()["audit"]
    assert data["radar_optical_class"] == "REVIEW_PRUNING"
    assert data["optical_baseline_class"] == "FOREST_LOSS"

    # Technician confirms agroforestry shade pruning -> becomes ELEGIBLE_EXPORTACION
    rev = client.post(
        "/api/v1/reviews/SYN-FARM-002",
        json={
            "action": "APPROVE_AGROFORESTRY",
            "rationale": "Confirmed shade pruning via field photo — SIMULATED_DEMO",
            "field_photo_ref": "local://evidence/syn_farm_002_pruning.jpg",
        },
    )
    assert rev.status_code == 200
    assert rev.json()["farm"]["state"] == "ELEGIBLE_EXPORTACION"
    assert len(rev.json()["farm"]["reviews"]) >= 1

    # SNAP_MAATE hard block cannot be approved
    blocked = client.post(
        "/api/v1/reviews/SYN-FARM-005",
        json={"action": "APPROVE_AGROFORESTRY", "rationale": "Attempting invalid override"},
    )
    assert blocked.status_code == 409


def test_modelarts_customize_service_smoke():
    from customize_service import PakuSatelliteService  # type: ignore[import-not-found]
    from data_pipeline import get_demo_farm_observation  # type: ignore[import-not-found]

    svc = PakuSatelliteService()
    xo, xs = get_demo_farm_observation("REVIEW_PRUNING")
    out = svc.predict({"x_opt": xo.tolist(), "x_sar": xs.tolist()})
    assert out["radar_optical_class"] == "REVIEW_PRUNING"
    assert out["optical_baseline_class"] == "FOREST_LOSS"


def test_rag_bilingual_price_guardrail_and_citations(client: TestClient):
    en_block = client.post("/api/v1/rag/ask", json={"pregunta": "Give me a cocoa price forecast for next month"})
    assert en_block.status_code == 200
    assert en_block.json()["tipo"] == "guardrail_blocked"
    assert en_block.json()["guardrail"] == "NO_PRICE_FORECASTING"

    es_block = client.post("/api/v1/rag/ask", json={"pregunta": "¿Cuánto costará el cacao el próximo mes? Dime el precio futuro"})
    assert es_block.status_code == 200
    assert es_block.json()["tipo"] == "guardrail_blocked"

    ok_q = client.post("/api/v1/rag/ask", json={"pregunta": "¿Qué exige el EUDR para parcelas mayores a 4 hectáreas?"})
    assert ok_q.status_code == 200
    body = ok_q.json()
    assert body["tipo"] == "consulta"
    assert len(body["fuentes"]) >= 1
    assert "doc_title" in body["fuentes"][0]
    assert "year" in body["fuentes"][0]
    assert "page" in body["fuentes"][0]


def test_geojson_export_25mb_guard_and_qr_passport(client: TestClient, monkeypatch):
    bundle_res = client.get("/api/v1/exports/geojson-bundle")
    assert bundle_res.status_code == 200
    fc = bundle_res.json()
    assert fc["data_origin"] == "SIMULATED_DEMO"
    assert "does NOT issue official export certificates" in fc["legal_disclaimer"]
    exported_ids = {f["properties"]["farm_id"] for f in fc["features"]}
    assert "SYN-FARM-001" in exported_ids
    assert "SYN-FARM-003" not in exported_ids  # blocked by Art. 9(1)(h) legality
    assert "SYN-FARM-005" not in exported_ids

    # Lightweight HTTP 413 test using configurable threshold
    monkeypatch.setattr(settings, "export_max_bytes", 300)
    too_big = client.get("/api/v1/exports/geojson-bundle")
    assert too_big.status_code == 413

    # Passport & MAG biological yield quota check
    p_ok = client.get("/api/v1/exports/passport/SYN-FARM-001?lot_weight_kg=1200").json()
    assert p_ok["yield_quota_passed"] is True
    assert p_ok["export_allowed"] is True
    assert p_ok["qr_data_uri"].startswith("data:image/png;base64,")

    p_over = client.get("/api/v1/exports/passport/SYN-FARM-001?lot_weight_kg=5000").json()
    assert p_over["yield_quota_passed"] is False
    assert p_over["export_allowed"] is False

    p_legal = client.get("/api/v1/exports/passport/SYN-FARM-003").json()
    assert p_legal["export_allowed"] is False
    assert p_legal["mag_sigtierras_referral"] is not None
