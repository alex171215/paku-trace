# Paku Trace — Agronomic & EUDR RAG Extension (`rag_extension/`)

This module refactors and extends the team's original local Ollama prototype (`RAG/pruebaRag-main/pruebaRag-main/`) into a production-ready, environment-driven RAG service integrated with FastAPI (`/api/v1/rag/*`).

## Key Upgrades from the Original Prototype
1. **Unified LLM Provider Adapter (`llm_client.py`):**
   - `LLM_PROVIDER=maas`: Huawei Cloud ModelArts Studio (MaaS) OpenAI-compatible `POST {MAAS_BASE_URL}/chat/completions` (`Authorization: Bearer {MAAS_API_KEY}`). Verify your exact region hostname and key in the Huawei Cloud console (default placeholder: `https://api-<region>.modelarts-maas.com/v1`).
   - `LLM_PROVIDER=ollama`: Preserves full backward compatibility with local Ollama (`OLLAMA_URL`, `MODELO_EMBED=bge-m3`, `MODELO_CHAT=qwen2.5:7b`).
   - `LLM_PROVIDER=mock`: Deterministic offline grounded synthesis using TF-IDF/BM25 retrieval over `sample_corpus/` for reproducible CI, unit tests, and offline demos without GPU/API keys.
2. **Bilingual Anti-Price-Speculation Guardrail (`asistente.py`):**
   - Explicitly refuses speculative price-forecasting queries in both English and Spanish (e.g., *"price forecast"*, *"next month price"*, *"precio futuro"*, *"predecir precio"*, *"cuánto costará"*) and returns a read-only historical MAG-SIPA reference notice instead.
3. **Resilient Hybrid Retrieval & Reproducible Sample Corpus (`ingestar.py` + `sample_corpus/`):**
   - Preserves EUR-Lex noise cleaning and article-level chunking from `pruebaRag-main`, while supporting Markdown/text excerpts in `sample_corpus/` and TF-IDF lexical retrieval so the assistant starts cleanly even before external PDFs are ingested.
4. **Mandatory Grounded Citations & Legal Disclaimer:**
   - Every response cites only verified source metadata (`doc_title`, `year`, `section_or_page`) actually present in the indexed corpus, never fabricating page numbers or publication years.

> **Legal Notice:** Technical decision-support and pre-validation aid. Alerts open human review; Paku Trace does NOT issue official export certificates, government permits, or EU TRACES NT Due Diligence Statements.
