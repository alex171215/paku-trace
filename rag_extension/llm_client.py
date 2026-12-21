"""Unified LLM and Embedding Client Adapter for Paku Trace RAG Extension.

Supports:
  - LLM_PROVIDER=mock   : Deterministic offline fallback (no network/GPU needed).
  - LLM_PROVIDER=ollama : Local Ollama compatibility (preserves pruebaRag-main).
  - LLM_PROVIDER=maas   : Huawei Cloud ModelArts Studio (MaaS) OpenAI-compatible API.
"""

from __future__ import annotations

import os
from typing import Dict, List, Optional

import requests


def get_provider() -> str:
    return os.environ.get("LLM_PROVIDER", "mock").strip().lower()


OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODELO_EMBED = os.environ.get("MODELO_EMBED", "bge-m3")
MODELO_CHAT = os.environ.get("MODELO_CHAT", "qwen2.5:7b")
CONTEXTO = int(os.environ.get("CONTEXTO", "6144"))
MANTENER = os.environ.get("MANTENER", "30m")

MAAS_BASE_URL = os.environ.get("MAAS_BASE_URL", "https://api-<region>.modelarts-maas.com/v1").rstrip("/")
MAAS_API_KEY = os.environ.get("MAAS_API_KEY", "")
MAAS_MODEL = os.environ.get("MAAS_MODEL", "DeepSeek-V3")


def active_model_name() -> str:
    provider = get_provider()
    if provider == "maas":
        return f"maas:{os.environ.get('MAAS_MODEL', MAAS_MODEL)}"
    if provider == "ollama":
        return f"ollama:{os.environ.get('MODELO_CHAT', MODELO_CHAT)}"
    return "mock:deterministic-grounded-rag"


def embeber(textos: List[str]) -> Optional[List[List[float]]]:
    """Computes dense embeddings when using Ollama; returns None in mock/maas lexical mode."""
    if get_provider() != "ollama":
        return None
    ollama_url = os.environ.get("OLLAMA_URL", OLLAMA_URL)
    model_embed = os.environ.get("MODELO_EMBED", MODELO_EMBED)
    r = requests.post(
        f"{ollama_url}/api/embed",
        json={"model": model_embed, "input": textos, "keep_alive": MANTENER},
        timeout=600,
    )
    r.raise_for_status()
    return r.json()["embeddings"]


def conversar(
    mensajes: List[Dict[str, str]],
    temperatura: float = 0.1,
    formato: Optional[str] = None,
) -> str:
    """Dispatches chat completion to MaaS, Ollama, or deterministic mock."""
    provider = get_provider()

    if provider == "maas":
        base_url = os.environ.get("MAAS_BASE_URL", MAAS_BASE_URL).rstrip("/")
        api_key = os.environ.get("MAAS_API_KEY", MAAS_API_KEY)
        model = os.environ.get("MAAS_MODEL", MAAS_MODEL)
        if not api_key or "REPLACE_WITH" in api_key or "<region>" in base_url:
            raise RuntimeError(
                "MAAS_BASE_URL and MAAS_API_KEY must be configured with your verified Huawei Cloud region and key."
            )
        payload: Dict[str, object] = {
            "model": model,
            "messages": mensajes,
            "temperature": temperatura,
        }
        if formato == "json":
            payload["response_format"] = {"type": "json_object"}
        r = requests.post(
            f"{base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=120,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]

    if provider == "ollama":
        ollama_url = os.environ.get("OLLAMA_URL", OLLAMA_URL)
        model_chat = os.environ.get("MODELO_CHAT", MODELO_CHAT)
        cuerpo: Dict[str, object] = {
            "model": model_chat,
            "messages": mensajes,
            "stream": False,
            "keep_alive": MANTENER,
            "options": {"temperature": temperatura, "num_ctx": CONTEXTO},
        }
        if formato:
            cuerpo["format"] = formato
        r = requests.post(f"{ollama_url}/api/chat", json=cuerpo, timeout=600)
        r.raise_for_status()
        return r.json()["message"]["content"]

    # Deterministic mock is handled at retrieval-synthesis layer in asistente.py
    return ""
