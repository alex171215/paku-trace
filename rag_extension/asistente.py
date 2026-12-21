"""Step 2 of RAG: bilingual intent classification, price-forecasting guardrail,
hybrid search (TF-IDF + optional Ollama cosine), and grounded synthesis with citations.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from fuentes import ETIQUETA_CORTA, ETIQUETA_TIPO, FUENTES
from ingestar import INDICE, build_index
from llm_client import active_model_name, conversar, embeber, get_provider

EMPUJE = {"norma": 0.04, "guia": 0.02, "practica": 0.01, "contexto": -0.01}
K_FINAL = 5
MAX_POR_DOC = 3

LEGAL_DISCLAIMER = {
    "es": "Herramienta técnica de apoyo y pre-validación. Las alertas abren revisión humana; Paku Trace NO emite certificados oficiales de exportación, permisos gubernamentales ni Declaraciones de Debida Diligencia TRACES NT.",
    "en": "Technical decision-support and pre-validation aid. Alerts open human review; Paku Trace does NOT issue official export certificates, government permits, or EU TRACES NT Due Diligence Statements.",
}

PRICE_FORECAST_PATTERNS = [
    r"\bprice\s*forecast",
    r"\bforecast\b.*\bprice",
    r"\bpredict\b.*\bprice",
    r"\bnext\s*(month|week|year)\s*(cocoa|coffee|)?\s*price",
    r"\bfuture\s*price",
    r"\bwhat\s+will\s+(cocoa|coffee|the\s+price)\s+cost",
    r"\bprecio\s*futuro",
    r"\bpredecir\s*(el\s*)?precio",
    r"\bpron[oó]stic[oa].*\bprecio",
    r"\bcu[aá]nto\s*(va\s+a\s+costar|costar[aá]|valdr[aá])\b",
    r"\bproyecci[oó]n\s+de\s+precios?",
    r"\bsubir[aá]\s+el\s+precio",
    r"\bbajar[aá]\s+el\s+precio",
]

PRICE_REFUSAL_MESSAGE = {
    "es": (
        "⛔ **Solicitud bloqueada por política anti-especulación:** Paku Trace **no realiza predicciones ni pronósticos de precios futuros** para cacao o café.\n\n"
        "Solo ofrecemos acceso de **solo lectura al último precio referencial histórico oficial publicado por MAG-SIPA Ecuador**. "
        "Consulta directamente los boletines situacionales históricos del MAG-SIPA para valores oficiales de referencia al productor."
    ),
    "en": (
        "⛔ **Blocked by Anti-Speculation Policy:** Paku Trace **does NOT forecast or predict future market prices** for cocoa or coffee.\n\n"
        "We provide **read-only historical MAG-SIPA producer reference notices** only. Please consult official published MAG-SIPA situational bulletins for historical reference prices."
    ),
}

PRESENTACION = {
    "es": (
        "Hola. Soy la extensión RAG agronómica y normativa de **Paku Trace**.\n\n"
        "Puedo ayudarte con consultas fundamentadas sobre:\n"
        "- **EUDR (Reglamento UE 2023/1115):** fecha de corte 31/12/2020, regla >4 ha (>3,5 ha en plataforma), riesgo estándar de Ecuador y Art. 9(1)(h).\n"
        "- **Capas ambientales del Ecuador (COA / MAATE):** SNAP, BVP, PFE, Socio Bosque y Territorios Indígenas.\n"
        "- **Manejo agronómico (INIAP / MAG-SIPA):** poda de sombra, moniliasis, escoba de bruja y broca (sin predicción de precios)."
    ),
    "en": (
        "Hello. I am the **Paku Trace** grounded agronomic and EUDR regulatory RAG extension.\n\n"
        "I can answer questions backed by citations on:\n"
        "- **EUDR (Reg. EU 2023/1115):** 2020-12-31 cut-off date, >4 ha polygon rule (>3.5 ha safety margin), Ecuador Standard Risk, and Art. 9(1)(h).\n"
        "- **Ecuador COA/MAATE layers:** SNAP, BVP, PFE, Socio Bosque, and Indigenous Territories.\n"
        "- **Agronomic guidance (INIAP / MAG-SIPA):** shade pruning, moniliasis, witches' broom, and coffee berry borer (no price forecasting)."
    ),
}

FUERA_DE_TEMA = {
    "es": "⚠️ Esa consulta está fuera del alcance agronómico/EUDR de Paku Trace. Prueba preguntando sobre la regla de 4 ha, poda de sombra contra moniliasis o las capas COA.",
    "en": "⚠️ That question is outside Paku Trace's EUDR and agronomic scope. Try asking about the 4 ha polygon rule, shade pruning for moniliasis, or Ecuador COA layers.",
}

ETIQUETA = re.compile(r"\s*\[(F\d+(?:\s*,\s*F\d+)*)\]")


def detect_language(text: str, explicit_lang: Optional[str] = None) -> str:
    if explicit_lang in ("es", "en"):
        return explicit_lang
    lower = text.lower()
    es_markers = ["qué", "que ", "cuál", "cual", "cómo", "como", "cuánto", "precio", "cacao", "poda", "finca", "hola", "á", "é", "í", "ó", "ú", "ñ"]
    en_markers = ["what", "how", "when", "why", "forecast", "price", "polygon", "hectare", "shade", "hello", "prune"]
    es_score = sum(1 for m in es_markers if m in lower)
    en_score = sum(1 for m in en_markers if m in lower)
    return "en" if en_score > es_score else "es"


def is_price_forecast_query(text: str) -> bool:
    lower = text.lower()
    return any(re.search(p, lower) for p in PRICE_FORECAST_PATTERNS)


def _seccion_legible(f: Dict[str, Any]) -> str:
    s = f.get("seccion", "")
    if not s:
        return f"pág. {f.get('pagina', 'N/A')}"
    if s.startswith("Considerandos"):
        return "considerandos"
    if s.startswith("Art"):
        return s[0].lower() + s[1:]
    if s.upper().startswith("ANEXO"):
        return "anexo " + s.split()[-1]
    return s


class Asistente:
    def __init__(self, auto_build: bool = True):
        frag_path = INDICE / "fragmentos.json"
        if not frag_path.exists() and auto_build:
            build_index(solo_texto=True)

        if frag_path.exists():
            self.fragmentos: List[Dict[str, Any]] = json.loads(frag_path.read_text(encoding="utf-8"))
        else:
            self.fragmentos = []

        vec_path = INDICE / "vectores.npy"
        if vec_path.exists() and len(self.fragmentos) > 0:
            vecs = np.load(vec_path)
            self.vectores: Optional[np.ndarray] = vecs if len(vecs) == len(self.fragmentos) else None
        else:
            self.vectores = None

        self.empuje = np.array([EMPUJE.get(f["tipo"], 0.0) for f in self.fragmentos], dtype=np.float32)

        if self.fragmentos:
            corpus_texts = [f"{f.get('corto', '')} {f.get('seccion', '')} {f['texto']}" for f in self.fragmentos]
            self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), lowercase=True)
            self.tfidf_matrix = self.vectorizer.fit_transform(corpus_texts)
        else:
            self.vectorizer = None
            self.tfidf_matrix = None

    def clasificar(self, pregunta: str, historial: List[Dict[str, str]], lang: str) -> tuple[str, str]:
        if is_price_forecast_query(pregunta):
            return "price_forecast_blocked", pregunta

        lower = pregunta.strip().lower()
        if re.fullmatch(r"(hola|hello|hi|buenos d[ií]as|buenas tardes|gracias|thanks|qu[eé] puedes hacer\??|what can you do\??)", lower):
            return "presentacion", ""

        domain_keywords = [
            "eudr", "deforest", "cacao", "cocoa", "café", "coffee", "hect", "ha", "polígono", "polygon",
            "wgs84", "geojson", "coa", "maate", "snap", "bvp", "pfe", "socio bosque", "indígena", "indigenous",
            "moniliasis", "escoba", "witches", "broca", "borer", "poda", "prun", "sombra", "shade",
            "mag", "sipa", "iniap", "agrocalidad", "guia", "traces", "ecuador", "riesgo", "risk", "sar", "sentinel",
            "título", "tenencia", "tenure", "sigtierras", "precio", "price", "lote", "lot", "finca", "farm", "plot",
        ]
        if get_provider() == "mock":
            if any(k in lower for k in domain_keywords):
                return "consulta", pregunta
            return "fuera_de_tema", ""

        # Remote LLM classification for Ollama or MaaS
        previo = "\n".join(f"{m['rol']}: {m['texto'][:300]}" for m in historial[-4:])
        contenido = (f"Conversación previa:\n{previo}\n\n" if previo else "") + f"Último mensaje: {pregunta}"
        sys_prompt = (
            'Classify the user message into JSON {"categoria": "presentacion|consulta|fuera_de_tema", "busqueda": "formal query"}. '
            "Use consulta for EUDR, Ecuador COA, cocoa/coffee agronomy, MAG-SIPA, INIAP, or geolocation."
        )
        try:
            crudo = conversar(
                [{"role": "system", "content": sys_prompt}, {"role": "user", "content": contenido}],
                temperatura=0,
                formato="json",
            )
            datos = json.loads(crudo)
            cat = datos.get("categoria", "consulta")
            busq = (datos.get("busqueda") or "").strip() or pregunta
            if cat not in ("presentacion", "consulta", "fuera_de_tema"):
                cat = "consulta"
            return cat, busq
        except Exception:
            return ("consulta", pregunta) if any(k in lower for k in domain_keywords) else ("fuera_de_tema", "")

    def buscar(self, consulta: str) -> List[Dict[str, Any]]:
        if not self.fragmentos:
            return []

        scores = np.zeros(len(self.fragmentos), dtype=np.float32)
        if self.vectores is not None and get_provider() == "ollama":
            try:
                emb = embeber([consulta])
                if emb:
                    q = np.array(emb[0], dtype=np.float32)
                    q /= np.linalg.norm(q) + 1e-9
                    scores = (self.vectores @ q) + self.empuje
            except Exception:
                scores = np.zeros(len(self.fragmentos), dtype=np.float32)

        if np.all(scores == 0) and self.vectorizer is not None and self.tfidf_matrix is not None:
            q_vec = self.vectorizer.transform([consulta])
            lex_scores = cosine_similarity(self.tfidf_matrix, q_vec).ravel().astype(np.float32)
            scores = lex_scores + self.empuje

        elegidos, por_doc = [], {}
        for i in np.argsort(-scores):
            f = self.fragmentos[int(i)]
            if por_doc.get(f["archivo"], 0) >= MAX_POR_DOC:
                continue
            por_doc[f["archivo"]] = por_doc.get(f["archivo"], 0) + 1
            elegidos.append(f)
            if len(elegidos) == K_FINAL:
                break
        return elegidos

    def _build_citation(self, f: Dict[str, Any]) -> Dict[str, Any]:
        ficha = FUENTES.get(f["archivo"], {})
        return {
            "doc_title": f.get("doc_title") or ficha.get("titulo", f["archivo"]),
            "documento": ficha.get("cita", f["archivo"]),
            "year": str(f.get("year") or ficha.get("year", "unverified")),
            "page": str(f.get("pagina", "N/A")),
            "ubicacion": _seccion_legible(f),
            "tipo": ETIQUETA_CORTA.get(f["tipo"], f["tipo"]),
            "vinculante": f["tipo"] == "norma",
            "version": f.get("version", ficha.get("version", "")),
        }

    def responder(
        self,
        pregunta: str,
        historial: Optional[List[Dict[str, str]]] = None,
        lang: Optional[str] = None,
    ) -> Dict[str, Any]:
        historial = historial or []
        detected_lang = detect_language(pregunta, lang)
        categoria, busqueda = self.clasificar(pregunta, historial, detected_lang)
        model_id = active_model_name()
        disclaimer = LEGAL_DISCLAIMER[detected_lang]

        if categoria == "price_forecast_blocked":
            mag_ficha = FUENTES["mag_sipa_historical_reference.md"]
            return {
                "tipo": "guardrail_blocked",
                "guardrail": "NO_PRICE_FORECASTING",
                "language": detected_lang,
                "respuesta": PRICE_REFUSAL_MESSAGE[detected_lang],
                "fuentes": [
                    {
                        "doc_title": mag_ficha["titulo"],
                        "documento": mag_ficha["cita"],
                        "year": mag_ficha["year"],
                        "page": "N/A (read-only policy notice)",
                        "ubicacion": "Historical Reference Notice",
                        "tipo": ETIQUETA_CORTA["guia"],
                        "vinculante": False,
                        "version": mag_ficha["version"],
                    }
                ],
                "modelo": model_id,
                "legal_disclaimer": disclaimer,
            }

        if categoria == "presentacion":
            return {
                "tipo": "presentacion",
                "language": detected_lang,
                "respuesta": PRESENTACION[detected_lang],
                "fuentes": [],
                "modelo": model_id,
                "legal_disclaimer": disclaimer,
            }

        if categoria == "fuera_de_tema":
            return {
                "tipo": "fuera_de_tema",
                "language": detected_lang,
                "respuesta": FUERA_DE_TEMA[detected_lang],
                "fuentes": [],
                "modelo": model_id,
                "legal_disclaimer": disclaimer,
            }

        elegidos = self.buscar(busqueda)
        if not elegidos:
            empty_msg = (
                "No grounded chunks matched your query in the indexed corpus."
                if detected_lang == "en"
                else "No encontré fragmentos relevantes en el corpus indexado."
            )
            return {
                "tipo": "consulta",
                "language": detected_lang,
                "respuesta": empty_msg,
                "fuentes": [],
                "busqueda": busqueda,
                "modelo": model_id,
                "legal_disclaimer": disclaimer,
            }

        provider = get_provider()
        if provider in ("maas", "ollama"):
            bloques = []
            for n, f in enumerate(elegidos, start=1):
                ficha = FUENTES.get(f["archivo"], {})
                bloques.append(
                    f"[F{n}] doc_title: {f.get('doc_title', ficha.get('titulo', f['archivo']))} | "
                    f"year: {f.get('year', 'N/A')} | page: {f.get('pagina', 'N/A')} | "
                    f"section: {_seccion_legible(f)} | tipo: {ETIQUETA_TIPO.get(f['tipo'], f['tipo'])}\n{f['texto']}"
                )
            lang_instruction = "Respond in clear English." if detected_lang == "en" else "Responde en español claro."
            sys_prompt = (
                f"You are the Paku Trace grounded agronomic and EUDR RAG advisor. {lang_instruction} "
                "Use ONLY the provided FRAGMENTS. Cite [F#] inline at the end of claims. "
                "NEVER predict future market prices; only cite historical MAG-SIPA reference notices. "
                "Never fabricate page numbers or publication years."
            )
            previo = "\n".join(f"{m['rol']}: {m['texto'][:400]}" for m in historial[-4:])
            user_prompt = (
                (f"CONVERSATION HISTORY:\n{previo}\n\n" if previo else "")
                + "FRAGMENTS:\n\n"
                + "\n\n---\n\n".join(bloques)
                + f"\n\nUSER QUESTION: {pregunta}"
            )
            texto = conversar([{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_prompt}])
            usados = []
            for grupo in ETIQUETA.findall(texto):
                for etiqueta in re.split(r"\s*,\s*", grupo):
                    idx = int(etiqueta[1:])
                    if 1 <= idx <= len(elegidos) and idx not in usados:
                        usados.append(idx)
            texto = ETIQUETA.sub("", texto).strip()
            selected = [elegidos[idx - 1] for idx in usados] if usados else elegidos[:2]
        else:
            # Deterministic offline mock grounded synthesis directly quoting top retrieved chunks
            top_chunks = elegidos[:2]
            snippets = []
            for ch in top_chunks:
                clean_body = re.sub(r"^#+\s*.*$", "", ch["texto"], flags=re.MULTILINE).strip()
                snippets.append(f"**[{ch['corto']} — {_seccion_legible(ch)}]** {clean_body}")
            header = (
                "Grounded technical summary from Paku Trace indexed sources:"
                if detected_lang == "en"
                else "Resumen técnico fundamentado en las fuentes indexadas de Paku Trace:"
            )
            texto = header + "\n\n" + "\n\n".join(snippets)
            selected = top_chunks

        fuentes, vistos = [], set()
        for f in selected:
            cit = self._build_citation(f)
            clave = (cit["doc_title"], cit["ubicacion"], cit["page"])
            if clave not in vistos:
                vistos.add(clave)
                fuentes.append(cit)

        return {
            "tipo": "consulta",
            "language": detected_lang,
            "respuesta": texto,
            "fuentes": fuentes,
            "busqueda": busqueda,
            "modelo": model_id,
            "legal_disclaimer": disclaimer,
        }
