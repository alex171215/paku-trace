"""Step 1 of RAG: ingests PDFs (or sample_corpus Markdown/TXT) and builds hybrid retrieval index.

Usage:
    python ingestar.py              # builds chunks + TF-IDF index (+ Ollama vectors if LLM_PROVIDER=ollama)
    python ingestar.py --solo-texto # builds chunks + TF-IDF lexical index only (no Ollama required)
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from pypdf import PdfReader

from fuentes import FUENTES
from llm_client import embeber, get_provider

RAIZ = Path(__file__).parent
DOCS = RAIZ / "documentos"
SAMPLE_CORPUS = RAIZ / "sample_corpus"
INDICE = RAIZ / "indice"

TAM_MAX = 1400
SOLAPE = 200

RUIDO = [
    re.compile(r"^\s*02023R1115\s+—\s+ES\s+—.*$"),
    re.compile(r"^\s*ELI:\s*http\S*\s*\d+/\d+\s*$"),
    re.compile(r"^\s*DO\s+L\s+de\s+\d.*$"),
    re.compile(r"^\s*\d{1,3}\s*$"),
    re.compile(r"^\s*\d{1,3}\s*/\s*\d{1,3}\s*$"),
]
ARTICULO = re.compile(
    r"^\s*(?:►\w+\s*)*(Art[íi]culo\s+\d+(?:\s*(?:bis|ter|quater))?|ANEXO\s+[IVX]+)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
MD_HEADING = re.compile(r"^##\s+(.+)$", re.MULTILINE)


def limpiar(texto: str) -> str:
    lineas = []
    for linea in texto.splitlines():
        if any(p.match(linea) for p in RUIDO):
            continue
        linea = re.sub(r"[◄►]\s*[A-Z]\d*", "", linea).rstrip()
        lineas.append(linea)
    texto = "\n".join(lineas)
    texto = re.sub(r"\u00ad\s*\n?\s*", "", texto)
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


def leer_pdf(ruta: Path) -> Tuple[str, List[Tuple[int, int]]]:
    lector = PdfReader(str(ruta))
    partes, mapa, pos = [], [], 0
    for i, pagina in enumerate(lector.pages, start=1):
        t = limpiar(pagina.extract_text() or "")
        mapa.append((pos, i))
        partes.append(t)
        pos += len(t) + 2
    return "\n\n".join(partes), mapa


def pagina_de(offset: int, mapa: List[Tuple[int, int]]) -> str:
    pag = 1
    for inicio, n in mapa:
        if inicio <= offset:
            pag = n
        else:
            break
    return str(pag)


def trocear(texto: str, base: int) -> List[Tuple[int, str]]:
    trozos, i = [], 0
    while i < len(texto):
        fin = min(i + TAM_MAX, len(texto))
        if fin < len(texto):
            corte = texto.rfind("\n", i + TAM_MAX // 2, fin)
            if corte == -1:
                corte = texto.rfind(". ", i + TAM_MAX // 2, fin)
            if corte != -1:
                fin = corte + 1
        trozo = texto[i:fin].strip()
        if trozo:
            trozos.append((base + i, trozo))
        if fin >= len(texto):
            break
        i = max(fin - SOLAPE, i + 1)
    return trozos


def fragmentar_pdf(nombre: str, ficha: Dict, texto: str, mapa: List[Tuple[int, int]]) -> List[Dict]:
    bloques = []
    if ficha["tipo"] == "norma":
        cortes = list(ARTICULO.finditer(texto))
        if cortes:
            bloques.append((0, "Considerandos y encabezado", texto[: cortes[0].start()]))
            for j, m in enumerate(cortes):
                fin = cortes[j + 1].start() if j + 1 < len(cortes) else len(texto)
                seccion = re.sub(r"\s+", " ", m.group(1))
                seccion = seccion.upper() if seccion.upper().startswith("ANEXO") else seccion.capitalize()
                bloques.append((m.start(), seccion, texto[m.start() : fin]))
    if not bloques:
        bloques.append((0, "", texto))

    fragmentos = []
    for offset, seccion, bloque in bloques:
        for off, trozo in trocear(bloque, offset):
            if len(trozo) < 80:
                continue
            fragmentos.append(
                {
                    "archivo": nombre,
                    "doc_title": ficha["titulo"],
                    "corto": ficha["corto"],
                    "tipo": ficha["tipo"],
                    "prioridad": ficha["prioridad"],
                    "year": ficha.get("year", ficha.get("version", "unverified")),
                    "version": ficha["version"],
                    "idioma": ficha["idioma"],
                    "seccion": seccion,
                    "pagina": pagina_de(off, mapa),
                    "texto": trozo,
                }
            )
    return fragmentos


def fragmentar_texto(nombre: str, ficha: Dict, texto: str) -> List[Dict]:
    """Splits Markdown/text sample_corpus files by ## section headings without inventing pages."""
    matches = list(MD_HEADING.finditer(texto))
    bloques = []
    if matches:
        for j, m in enumerate(matches):
            start = m.start()
            end = matches[j + 1].start() if j + 1 < len(matches) else len(texto)
            bloques.append((m.group(1).strip(), texto[start:end].strip()))
    else:
        bloques.append(("General", texto.strip()))

    fragmentos = []
    for seccion, bloque in bloques:
        for _, trozo in trocear(bloque, 0):
            if len(trozo) < 40:
                continue
            fragmentos.append(
                {
                    "archivo": nombre,
                    "doc_title": ficha["titulo"],
                    "corto": ficha["corto"],
                    "tipo": ficha["tipo"],
                    "prioridad": ficha["prioridad"],
                    "year": ficha.get("year", ficha.get("version", "unverified")),
                    "version": ficha["version"],
                    "idioma": ficha["idioma"],
                    "seccion": seccion,
                    "pagina": "N/A (excerpt)",
                    "texto": trozo,
                }
            )
    return fragmentos


def build_index(solo_texto: bool = True) -> int:
    INDICE.mkdir(parents=True, exist_ok=True)
    todos: List[Dict] = []

    if DOCS.exists():
        for ruta in sorted(DOCS.glob("*.pdf")):
            ficha = FUENTES.get(ruta.name)
            if not ficha:
                continue
            texto, mapa = leer_pdf(ruta)
            todos.extend(fragmentar_pdf(ruta.name, ficha, texto, mapa))

    if SAMPLE_CORPUS.exists():
        for ruta in sorted(SAMPLE_CORPUS.glob("*.md")) + sorted(SAMPLE_CORPUS.glob("*.txt")):
            ficha = FUENTES.get(ruta.name)
            if not ficha:
                continue
            texto = ruta.read_text(encoding="utf-8")
            todos.extend(fragmentar_texto(ruta.name, ficha, texto))

    for i, f in enumerate(todos):
        f["id"] = i

    (INDICE / "fragmentos.json").write_text(
        json.dumps(todos, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )

    if not solo_texto and get_provider() == "ollama" and todos:
        vectores = []
        lote = 16
        for i in range(0, len(todos), lote):
            textos = [f"{f['corto']} {f['seccion']}\n{f['texto']}" for f in todos[i : i + lote]]
            emb = embeber(textos)
            if emb:
                vectores.extend(emb)
        if len(vectores) == len(todos):
            v = np.array(vectores, dtype=np.float32)
            v /= np.linalg.norm(v, axis=1, keepdims=True) + 1e-9
            np.save(INDICE / "vectores.npy", v)

    return len(todos)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo-texto", action="store_true", help="skip dense embeddings")
    args = ap.parse_args()
    total = build_index(solo_texto=args.solo_texto)
    print(f"Indexed {total} chunks -> {INDICE / 'fragmentos.json'}")


if __name__ == "__main__":
    main()
