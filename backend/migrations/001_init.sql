-- Paku Trace PostgreSQL 16 + PostGIS 3.4 Schema
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS producers (
    producer_code VARCHAR(64) PRIMARY KEY,
    producer_label VARCHAR(160) NOT NULL,
    cooperative_name VARCHAR(160) NOT NULL DEFAULT 'Cooperativa Piloto Cacao (SIMULATED_DEMO)',
    data_origin VARCHAR(32) NOT NULL DEFAULT 'SIMULATED_DEMO',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS collection_centers (
    center_id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    province VARCHAR(80) NOT NULL,
    crop VARCHAR(40) NOT NULL DEFAULT 'cocoa',
    max_yield_kg_per_ha DOUBLE PRECISION NOT NULL DEFAULT 850.0,
    data_origin VARCHAR(32) NOT NULL DEFAULT 'SIMULATED_DEMO'
);

CREATE TABLE IF NOT EXISTS official_reference_layers (
    layer_id SERIAL PRIMARY KEY,
    layer_source VARCHAR(64) NOT NULL,
    tier VARCHAR(32) NOT NULL,
    name VARCHAR(200) NOT NULL,
    legal_rule TEXT NOT NULL,
    data_origin VARCHAR(32) NOT NULL DEFAULT 'SIMULATED_DEMO',
    geom geometry(Geometry, 4326) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ref_layers_geom
    ON official_reference_layers USING GIST (geom);

CREATE TABLE IF NOT EXISTS farms (
    farm_id VARCHAR(64) PRIMARY KEY,
    producer_code VARCHAR(64) REFERENCES producers(producer_code) ON DELETE SET NULL,
    crop VARCHAR(40) NOT NULL DEFAULT 'cocoa',
    geom_type VARCHAR(32) NOT NULL,
    geom geometry(Geometry, 4326) NOT NULL,
    geoid VARCHAR(32) NOT NULL UNIQUE,
    client_sync_id VARCHAR(96) NOT NULL,
    declared_area_ha DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    computed_area_ha DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    requires_polygon BOOLEAN NOT NULL DEFAULT FALSE,
    gnss_accuracy_meters DOUBLE PRECISION,
    tenure_status VARCHAR(64) NOT NULL DEFAULT 'VERIFIED_TITLE',
    satellite_scenario VARCHAR(64) NOT NULL DEFAULT 'STABLE_AGROFOREST',
    state VARCHAR(64) NOT NULL DEFAULT 'PENDIENTE_EVIDENCIA_CAMPO',
    coa_tier1_hits JSONB NOT NULL DEFAULT '[]'::jsonb,
    coa_tier2_hits JSONB NOT NULL DEFAULT '[]'::jsonb,
    overlap_farm_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    data_origin VARCHAR(32) NOT NULL DEFAULT 'SIMULATED_DEMO',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_client_sync_geoid UNIQUE (client_sync_id, geoid)
);

CREATE INDEX IF NOT EXISTS idx_farms_geom
    ON farms USING GIST (geom);

CREATE TABLE IF NOT EXISTS satellite_audits (
    audit_id SERIAL PRIMARY KEY,
    farm_id VARCHAR(64) NOT NULL REFERENCES farms(farm_id) ON DELETE CASCADE,
    run_id VARCHAR(80) NOT NULL,
    inference_backend VARCHAR(32) NOT NULL,
    optical_baseline_class VARCHAR(64) NOT NULL,
    radar_optical_class VARCHAR(64) NOT NULL,
    forest_loss_risk_score DOUBLE PRECISION NOT NULL,
    optical_probs JSONB NOT NULL,
    radar_optical_probs JSONB NOT NULL,
    evidence_summary TEXT NOT NULL,
    data_origin VARCHAR(32) NOT NULL DEFAULT 'SIMULATED_DEMO',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS harvest_lots (
    lot_id VARCHAR(64) PRIMARY KEY,
    farm_id VARCHAR(64) NOT NULL REFERENCES farms(farm_id) ON DELETE CASCADE,
    center_id VARCHAR(64) REFERENCES collection_centers(center_id),
    weight_kg DOUBLE PRECISION NOT NULL,
    max_allowed_kg DOUBLE PRECISION NOT NULL,
    quota_passed BOOLEAN NOT NULL,
    qr_payload TEXT NOT NULL,
    data_origin VARCHAR(32) NOT NULL DEFAULT 'SIMULATED_DEMO',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS review_decisions (
    decision_id SERIAL PRIMARY KEY,
    farm_id VARCHAR(64) NOT NULL REFERENCES farms(farm_id) ON DELETE CASCADE,
    reviewer_role VARCHAR(64) NOT NULL DEFAULT 'COOPERATIVE_TECHNICIAN',
    previous_state VARCHAR(64) NOT NULL,
    new_state VARCHAR(64) NOT NULL,
    rationale TEXT NOT NULL,
    field_photo_ref TEXT,
    data_origin VARCHAR(32) NOT NULL DEFAULT 'SIMULATED_DEMO',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS guia_preregistrations (
    prereg_id SERIAL PRIMARY KEY,
    farm_id VARCHAR(64) NOT NULL REFERENCES farms(farm_id) ON DELETE CASCADE,
    bundle_geoid VARCHAR(32) NOT NULL,
    export_eligible BOOLEAN NOT NULL,
    referral_channel VARCHAR(120),
    payload JSONB NOT NULL,
    data_origin VARCHAR(32) NOT NULL DEFAULT 'SIMULATED_DEMO',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
