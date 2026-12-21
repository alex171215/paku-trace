"""Paku Trace Unified FastAPI Entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1 import audits, exports, plots, pwa_sync, rag, reviews
from app.config import settings
from app.db import repo

ROOT_DIR = Path(__file__).resolve().parents[2]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        if not repo.list_farms():
            repo.seed_demo_data()
    except Exception as exc:
        print(f"[startup] Warning seeding demo data: {exc}")
    yield


app = FastAPI(
    title="Paku Trace API",
    version="1.0.0",
    description="Offline Plot Mapping, Radar-Optical Satellite Review & Grounded AI Agronomic Support (SIMULATED_DEMO)",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(pwa_sync.router)
app.include_router(plots.router)
app.include_router(audits.router)
app.include_router(reviews.router)
app.include_router(exports.router)
app.include_router(rag.router)


@app.get("/health")
def health() -> Dict[str, Any]:
    farms = repo.list_farms()
    layers = repo.list_coa_layers()
    return {
        "status": "ok",
        "data_origin": settings.data_origin,
        "storage_backend": settings.storage_backend,
        "inference_backend": settings.inference_backend,
        "llm_provider": settings.llm_provider,
        "postgis_enabled": repo.use_postgres,
        "farms_count": len(farms),
        "coa_layers_count": len(layers),
    }


@app.get("/")
def root():
    return RedirectResponse(url="/portal/")


for mount_path, folder in [
    ("/portal", ROOT_DIR / "frontend_portal"),
    ("/pwa", ROOT_DIR / "frontend_pwa"),
    ("/rag", ROOT_DIR / "rag_extension" / "web"),
]:
    if folder.exists():
        app.mount(mount_path, StaticFiles(directory=str(folder), html=True), name=mount_path.strip("/"))
