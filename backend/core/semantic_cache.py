import logging
import requests
from django.conf import settings
from django.utils import timezone
from pgvector.django import CosineDistance
import re


logger = logging.getLogger(__name__)

SIMILARITY_THRESHOLD = settings.SEMANTIC_CACHE_THRESHOLD
OLLAMA_BASE_URL = settings.OLLAMA_BASE_URL
EMBEDDING_MODEL = settings.EMBEDDING_MODEL


def _embed_question(question: str) -> list[float]:
    response = requests.post(
        f"{OLLAMA_BASE_URL}/api/embeddings",
        json={"model": EMBEDDING_MODEL, "prompt": question},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()["embedding"]


def _extract_entities(question: str) -> str:
    """
    Extract merchant names, months, and amount thresholds from a question.
    These are appended to the embedding lookup to prevent false cache hits
    between structurally similar but entity-different questions.
    
    e.g. "how much did I spend on Uber" → "uber"
         "show me Zomato transactions in January" → "zomato january"
    """
    question_lower = question.lower()
    
    # Known merchants — extend this list as needed
    merchants = [
        "swiggy", "zomato", "uber", "ola", "amazon", "flipkart",
        "netflix", "spotify", "hotstar", "zepto", "blinkit", "irctc",
    ]
    
    # Known month names
    months = [
        "january", "february", "march", "april", "may", "june",
        "july", "august", "september", "october", "november", "december",
        "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "oct", "nov", "dec",
    ]
    
    found = []
    for merchant in merchants:
        if merchant in question_lower:
            found.append(merchant)
    for month in months:
        if month in question_lower:
            found.append(month)
    
    # Extract amounts like ₹5000 or 5000
    amounts = re.findall(r"[₹rs.]?\s*(\d[\d,]+)", question_lower)
    found.extend(amounts)
    
    return " ".join(sorted(found))  # sorted so order doesn't matter


class SemanticCache:

    def get(self, question: str) -> dict | None:
        from chat.models import QueryCache

        try:
            embedding = _embed_question(question)
        except Exception as e:
            logger.warning("SemanticCache.get: embedding failed — %s", e)
            return None

        entities = _extract_entities(question)

        try:
            # Filter by entity match first, then similarity
            # This prevents "Uber" questions matching "Zomato" questions
            queryset = QueryCache.objects.annotate(
                distance=CosineDistance("question_embedding", embedding)
            ).filter(
                distance__lte=(1 - SIMILARITY_THRESHOLD)
            )
            
            # If we identified entities, require them to match
            if entities:
                queryset = queryset.filter(entities__icontains=entities.split()[0])
                # Check all entities match
                for entity in entities.split()[1:]:
                    queryset = queryset.filter(entities__icontains=entity)
            
            hit = queryset.order_by("distance").first()

        except Exception as e:
            logger.warning("SemanticCache.get: DB query failed — %s", e)
            return None

        if hit is None:
            return None

        hit.hit_count += 1
        hit.last_hit_at = timezone.now()
        hit.save(update_fields=["hit_count", "last_hit_at"])

        logger.info(
            "Cache HIT — question='%s' matched='%s' entities='%s'",
            question[:60], hit.question[:60], entities
        )
        return hit.response

    def set(self, question: str, response: dict) -> None:
        from chat.models import QueryCache

        try:
            embedding = _embed_question(question)
        except Exception as e:
            logger.warning("SemanticCache.set: embedding failed — %s", e)
            return

        entities = _extract_entities(question)

        try:
            QueryCache.objects.create(
                question=question,
                question_embedding=embedding,
                response=response,
                entities=entities,
            )
            logger.info("Cache SET — question='%s' entities='%s'", question[:60], entities)
        except Exception as e:
            logger.warning("SemanticCache.set: DB write failed — %s", e)

    def invalidate_all(self) -> None:
        from chat.models import QueryCache
        count, _ = QueryCache.objects.all().delete()
        logger.info("Cache INVALIDATED — %d entries cleared", count)


semantic_cache = SemanticCache()