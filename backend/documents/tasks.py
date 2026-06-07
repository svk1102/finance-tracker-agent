# documents/tasks.py
import json
import uuid
import redis
from celery import shared_task
from django.conf import settings
from core.pdf_parser import extract_tables_to_memory
from core.tables_filter import filter_tables_in_memory
from core.llm_normalizer import normalize_tables_in_memory
from core.db_loader import load_transactions
from core.embedder import run_embedder

r = redis.from_url(settings.REDIS_URL)

STEPS = [
    (1, "Extracting tables from PDF"),
    (2, "Filtering non-transaction tables"),
    (3, "Normalizing via LLM"),
    (4, "Loading to Postgres"),
    (5, "Generating embeddings"),
]

def set_progress(job_id: str, step: int, label: str, percentage: int,
                 status: str = "processing", extra: dict = None):
    payload = {
        "job_id": job_id,
        "step": step,
        "total_steps": len(STEPS),
        "label": label,
        "percentage": percentage,
        "status": status,
    }
    if extra:
        payload.update(extra)
    # Store in Redis — expire after 1 hour
    r.setex(f"job:{job_id}:progress", 3600, json.dumps(payload))


@shared_task(bind=True)
def process_pdf_task(self, pdf_path: str, source_file: str, job_id: str):
    try:
        # Step 1 — Extract
        set_progress(job_id, 1, "Extracting tables from PDF", 10)
        raw_tables = extract_tables_to_memory(pdf_path)

        if not raw_tables:
            set_progress(job_id, 1, "No tables found in PDF", 10, status="error")
            return

        # Step 2 — Filter
        set_progress(job_id, 2, "Filtering non-transaction tables", 30)
        filtered = filter_tables_in_memory(raw_tables)

        if not filtered:
            set_progress(job_id, 2, "No transaction tables found", 30, status="error")
            return

        # Step 3 — Normalize
        set_progress(job_id, 3, "Normalizing via LLM (this takes a while...)", 50)
        transactions = normalize_tables_in_memory(filtered)

        if not transactions:
            set_progress(job_id, 3, "LLM returned no transactions", 50, status="error")
            return

        # Step 4 — Load to DB
        set_progress(job_id, 4, "Loading to Postgres", 75)
        inserted = load_transactions(transactions, source_file)

        # Step 5 — Embed
        set_progress(job_id, 5, "Generating embeddings", 90)
        embedded = run_embedder(source_file=source_file)

        # Done
        set_progress(job_id, 5, "Complete", 100, status="complete", extra={
            "transactions_loaded": inserted,
            "transactions_embedded": embedded,
        })

    except Exception as e:
        set_progress(job_id, 0, f"Error: {str(e)}", 0, status="error")
        raise