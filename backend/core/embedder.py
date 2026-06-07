# core/embedder.py
import httpx
import logging
import time
from documents.models import Transaction

logger = logging.getLogger(__name__)

OLLAMA_EMBED_URL = "http://localhost:11434/api/embeddings"
EMBED_MODEL = "nomic-embed-text"
BATCH_SIZE = 50
RETRY_WAITS = [30, 60, 90]


def prewarm_ollama():
    try:
        httpx.post(OLLAMA_EMBED_URL, json={
            "model": EMBED_MODEL,
            "prompt": "warmup"
        }, timeout=60)
        logger.info("Embedder pre-warmed.")
        print("Embedder pre-warmed.")
    except Exception as e:
        logger.warning(f"Pre-warm failed (non-fatal): {e}")


def get_embedding(text: str) -> list[float]:
    for attempt, wait in enumerate(RETRY_WAITS, 1):
        try:
            response = httpx.post(OLLAMA_EMBED_URL, json={
                "model": EMBED_MODEL,
                "prompt": text
            }, timeout=60)
            response.raise_for_status()
            embedding = response.json()["embedding"]

            if len(embedding) != 768:
                raise ValueError(
                    f"Expected 768 dimensions, got {len(embedding)}. Wrong model?"
                )
            return embedding

        except Exception as e:
            logger.warning(f"Attempt {attempt} failed: {e}. Retrying in {wait}s...")
            time.sleep(wait)

    raise RuntimeError(f"Embedding failed after all retries for: {text[:80]}")


def build_embed_text(tx: dict) -> str:
    """
    Only embed description + type.
    Amount and date are not semantic — they pollute similarity search.
    """
    return f"{tx['description']} {tx['type']}"


def run_embedder(source_file: str = None):
    """
    Embeds all transactions where embedding is null.
    Optionally filter by source_file for post-upload runs.
    """
    prewarm_ollama()

    qs = Transaction.objects.filter(embedding__isnull=True)
    if source_file:
        qs = qs.filter(source_file=source_file)

    transactions = list(qs.values("id", "description", "type"))
    total = len(transactions)

    if not total:
        print("No transactions without embeddings found.")
        return 0

    print(f"Embedding {total} transactions...")

    for batch_start in range(0, total, BATCH_SIZE):
        batch = transactions[batch_start: batch_start + BATCH_SIZE]
        to_update = []

        for tx in batch:
            text = build_embed_text(tx)
            embedding = get_embedding(text)
            to_update.append(Transaction(id=tx["id"], embedding=embedding))

        Transaction.objects.bulk_update(to_update, ["embedding"])
        print(f"Batch {batch_start // BATCH_SIZE + 1} done — {len(batch)} transactions embedded.")

    print(f"Embedding complete. {total} transactions embedded.")
    return total