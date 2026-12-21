"""Deterministic 5-state dual-track engine (EUDR Art. 9(1)(h) + Ecuador COA)."""

from __future__ import annotations

from typing import List
from fastapi import HTTPException

VALID_STATES = {
    "ELEGIBLE_EXPORTACION",
    "APTA_AMBIENTAL_PENDIENTE_LEGALIDAD",
    "REVISION_JURIDICO_AMBIENTAL",
    "PENDIENTE_EVIDENCIA_CAMPO",
    "NO_ELEGIBLE_EUDR",
    "NO_ELEGIBLE_COA",
}

LEGAL_TENURE_VALID = {"VERIFIED_TITLE", "COMMUNAL_CERT"}
LEGAL_TENURE_PENDING = {"MAG_IN_PROCESS", "PENDING_DOCS"}


def compute_initial_state(
    coa_tier1_hits: List[str],
    coa_tier2_hits: List[str],
    radar_optical_class: str,
    tenure_status: str,
) -> str:
    """Computes deterministic dual-track parcel state without overwriting human review invariants."""
    if coa_tier1_hits:
        return "NO_ELEGIBLE_COA"
    if radar_optical_class == "FOREST_LOSS":
        return "NO_ELEGIBLE_EUDR"
    if coa_tier2_hits:
        return "REVISION_JURIDICO_AMBIENTAL"
    if radar_optical_class == "REVIEW_PRUNING":
        return "PENDIENTE_EVIDENCIA_CAMPO"
    if tenure_status in LEGAL_TENURE_PENDING:
        return "APTA_AMBIENTAL_PENDIENTE_LEGALIDAD"
    if tenure_status in LEGAL_TENURE_VALID:
        return "ELEGIBLE_EXPORTACION"
    return "APTA_AMBIENTAL_PENDIENTE_LEGALIDAD"


def resolve_human_review(
    current_state: str,
    action: str,
    tenure_status: str,
    rationale: str,
) -> str:
    """Applies technician human-in-the-loop resolution with immutable audit safeguards."""
    if not rationale or len(rationale.strip()) < 8:
        raise HTTPException(status_code=422, detail="Human review requires a descriptive rationale (>= 8 chars).")

    if current_state in ("NO_ELEGIBLE_COA", "NO_ELEGIBLE_EUDR"):
        if action == "APPROVE_AGROFORESTRY":
            raise HTTPException(
                status_code=409,
                detail=f"State {current_state} is a strict hard block and cannot be approved for EU export.",
            )
        return current_state

    act = action.strip().upper()
    if act in ("APPROVE_AGROFORESTRY", "CONFIRM_MANAGEMENT_PLAN", "APPROVE_COMPLIANT"):
        if tenure_status in LEGAL_TENURE_PENDING:
            return "APTA_AMBIENTAL_PENDIENTE_LEGALIDAD"
        return "ELEGIBLE_EXPORTACION"
    if act in ("REQUEST_FIELD_PHOTO", "KEEP_REVIEW"):
        return "PENDIENTE_EVIDENCIA_CAMPO"
    if act in ("CONFIRM_DEFORESTATION", "REJECT_EUDR"):
        return "NO_ELEGIBLE_EUDR"
    if act in ("REJECT_COA",):
        return "NO_ELEGIBLE_COA"

    raise HTTPException(status_code=422, detail=f"Unsupported review action '{action}'.")
