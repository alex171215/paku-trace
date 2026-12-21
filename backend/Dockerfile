FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgeos-dev \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt \
    && pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

COPY backend /app/backend
COPY ml_satellite /app/ml_satellite
COPY rag_extension /app/rag_extension

ENV PYTHONPATH=/app/backend:/app/ml_satellite:/app/rag_extension
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["sh", "-c", "python /app/backend/scripts/seed_db.py && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
