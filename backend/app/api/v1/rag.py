"""FastAPI router wrapping refactored rag_extension/ (MAG-SIPA/INIAP/EUDR grounded RAG)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

RAG_DIR = Path(__file__).resolve().parents[4] / "rag_extension"
if str(RAG_DIR) not in sys.path:
    sys.path.insert(0, str(RAG_DIR))

from asistente import Asistente  # type: ignore[import-not-found]  # noqa: E402
from llm_client import active_model_name, get_provider  # type: ignore[import-not-found]  # noqa: E402

router = APIRouter(prefix="/api/v1/rag", tags=["Agronomic & EUDR RAG Extension"])

_asistente: Optional[Asistente] = None


def get_asistente() -> Asistente:
    global _asistente
    if _asistente is None:
        _asistente = Asistente(auto_build=True)
    return _asistente


class ChatMessage(BaseModel):
    rol: str
    texto: str


class AskRequest(BaseModel):
    pregunta: str
    historial: List[ChatMessage] = []
    language: Optional[str] = None


@router.get("/health")
def rag_health() -> Dict[str, Any]:
    a = get_asistente()
    return {
        "status": "ok",
        "llm_provider": get_provider(),
        "model": active_model_name(),
        "indexed_chunks": len(a.fragmentos),
    }


@router.post("/ask")
def ask_rag(req: AskRequest) -> Dict[str, Any]:
    q = req.pregunta.strip()
    if not q:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    if len(q) > 1000:
        raise HTTPException(status_code=400, detail="Question exceeds 1000 characters.")
    a = get_asistente()
    hist = [m.model_dump() for m in req.historial][-6:]
    return a.responder(q, hist, lang=req.language)
