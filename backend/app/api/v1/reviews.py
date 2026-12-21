"""Human-in-the-loop technician review & immutable audit trail endpoints."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import repo

router = APIRouter(prefix="/api/v1/reviews", tags=["Technician Review"])


class ReviewDecisionRequest(BaseModel):
    action: str = Field(..., description="APPROVE_AGROFORESTRY | CONFIRM_MANAGEMENT_PLAN | REQUEST_FIELD_PHOTO | CONFIRM_DEFORESTATION | REJECT_COA")
    rationale: str = Field(..., min_length=8)
    reviewer_role: str = "COOPERATIVE_TECHNICIAN"
    field_photo_ref: Optional[str] = None


@router.post("/{farm_id}")
def submit_review(farm_id: str, payload: ReviewDecisionRequest) -> Dict[str, Any]:
    try:
        return repo.record_review(
            farm_id=farm_id,
            action=payload.action,
            rationale=payload.rationale,
            reviewer_role=payload.reviewer_role,
            field_photo_ref=payload.field_photo_ref,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Plot '{farm_id}' not found.")
