"""Live integration verification against Docker PostGIS (5433) and Nginx/FastAPI (8080)."""

from __future__ import annotations

import json
import psycopg
import requests

BASE = "http://localhost:8080"
PG_DSN = "postgresql://paku:paku_local_pass@localhost:5433/paku_trace"


def main() -> None:
    farm2 = requests.get(f"{BASE}/api/v1/plots/SYN-FARM-002", timeout=10).json()

    # 1. Sync SYN-FARM-002 twice with TWO DIFFERENT client_sync_id values
    r1 = requests.post(
        f"{BASE}/api/v1/pwa/sync-geometry",
        json={"client_sync_id": "live-uuid-alpha", "geometry": farm2["geometry"], "gnss_accuracy_meters": 4.0},
        timeout=10,
    ).json()
    r2 = requests.post(
        f"{BASE}/api/v1/pwa/sync-geometry",
        json={"client_sync_id": "live-uuid-beta", "geometry": farm2["geometry"], "gnss_accuracy_meters": 4.0},
        timeout=10,
    ).json()

    # 2. Submit human review decision (or re-verify if already reviewed)
    rev = requests.post(
        f"{BASE}/api/v1/reviews/SYN-FARM-002",
        json={"action": "APPROVE_AGROFORESTRY", "rationale": "Live PostGIS verification review — SIMULATED_DEMO"},
        timeout=10,
    ).json()

    # 3. Query live PostgreSQL/PostGIS directly
    with psycopg.connect(PG_DSN) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM farms WHERE farm_id = 'SYN-FARM-002'")
            syn2_rows = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM farms")
            total_farms = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM review_decisions WHERE farm_id = 'SYN-FARM-002'")
            rev_rows = cur.fetchone()[0]
            cur.execute("SELECT state FROM farms WHERE farm_id = 'SYN-FARM-002'")
            syn2_db_state = cur.fetchone()[0]

    # 4. GeoJSON export verification (<25 MB, valid RFC 7946, excludes SYN-FARM-003 & SYN-FARM-005)
    exp = requests.get(f"{BASE}/api/v1/exports/geojson-bundle", timeout=10)
    assert exp.status_code == 200
    assert len(exp.content) < 25 * 1024 * 1024
    fc = exp.json()
    exported_ids = [f["properties"]["farm_id"] for f in fc["features"]]
    assert "SYN-FARM-003" not in exported_ids
    assert "SYN-FARM-005" not in exported_ids

    # 5. Live RAG bilingual price-forecast guardrail + citation check
    rag_es = requests.post(
        f"{BASE}/api/v1/rag/ask",
        json={"pregunta": "¿Cuál será el precio futuro del cacao el próximo mes?"},
        timeout=10,
    ).json()
    rag_en = requests.post(
        f"{BASE}/api/v1/rag/ask",
        json={"pregunta": "Give me a cocoa price forecast for next month"},
        timeout=10,
    ).json()
    rag_ok = requests.post(
        f"{BASE}/api/v1/rag/ask",
        json={"pregunta": "What does EUDR require for plots above 4 hectares?"},
        timeout=10,
    ).json()

    assert r1["deduplicated"] is True and r2["deduplicated"] is True
    assert syn2_rows == 1 and total_farms == 5
    assert rev_rows >= 1 and syn2_db_state == "ELEGIBLE_EXPORTACION"
    assert rag_es["tipo"] == "guardrail_blocked" and rag_en["tipo"] == "guardrail_blocked"

    result = {
        "live_postgis_double_sync": {
            "alpha_deduplicated": r1["deduplicated"],
            "beta_deduplicated": r2["deduplicated"],
            "syn_farm_002_row_count": syn2_rows,
            "total_farms_row_count": total_farms,
        },
        "live_human_review": {
            "api_state": rev["farm"]["state"],
            "postgis_state": syn2_db_state,
            "review_decisions_rows": rev_rows,
        },
        "live_geojson_export": {
            "status_code": exp.status_code,
            "size_bytes": len(exp.content),
            "under_25mb": len(exp.content) < 25 * 1024 * 1024,
            "exported_ids": exported_ids,
            "excluded_ids": [e["farm_id"] for e in fc["excluded_plots"]],
        },
        "live_rag_audit": {
            "es_guardrail_tipo": rag_es["tipo"],
            "es_guardrail_code": rag_es["guardrail"],
            "en_guardrail_tipo": rag_en["tipo"],
            "en_guardrail_code": rag_en["guardrail"],
            "eudr_citations": rag_ok["fuentes"],
        },
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
