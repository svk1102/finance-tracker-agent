# core/query_router.py
import json
import httpx
import logging
from pgvector.django import CosineDistance
from documents.models import Transaction
from core.embedder import get_embedding
from django.db.models import Q
import re



logger = logging.getLogger(__name__)

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "qwen2.5:7b-instruct"
MAX_RESULTS = 10

# ── Classification ────────────────────────────────────────────────────────────

CLASSIFY_PROMPT = """You are a query classifier for a personal finance assistant.

Classify the user's question into exactly one of these types:
- semantic: searching for specific merchants or descriptions, no calculation needed
- analytical: calculations over ALL transactions with no specific merchant (totals, counts, averages by date or type)
- hybrid: calculation involving a SPECIFIC merchant or description

Critical rule: if the question mentions a specific merchant/company AND asks for a total/amount/count, always use hybrid.

Examples:
- "show me Zomato transactions" → semantic
- "show me payments to Udipi restaurant" → semantic
- "total spent in January" → analytical
- "how many credits last month" → analytical
- "total debits in March" → analytical
- "how much did I spend on Uber" → hybrid
- "how much did I spend at Zomato" → hybrid
- "how much did I spend on Swiggy last month" → hybrid
- "total UPI payments to food places" → hybrid
- "what did Netflix charge me" → hybrid

User question: {question}

Reply with ONLY one word: semantic, analytical, or hybrid. No explanation."""


CALCULATION_WORDS = {"how much", "total", "sum", "spent", "spend", "amount", "cost"}
QUESTION_WORDS    = {"show", "list", "find", "get", "display", "what are"}

def _rule_based_classify(question: str) -> str | None:
    """
    Deterministic classification for unambiguous patterns.
    Returns classification string or None if no rule matches
    — falling through to LLM.
    """
    q = question.lower()

    has_merchant = extract_merchant(question) is not None
    has_calculation = any(word in q for word in CALCULATION_WORDS)
    has_listing     = any(word in q for word in QUESTION_WORDS)

    # Merchant + calculation → always hybrid
    if has_merchant and has_calculation:
        return "hybrid"

    # Merchant + listing, no calculation → semantic
    if has_merchant and has_listing and not has_calculation:
        return "semantic"

    # No merchant, has calculation → analytical
    if not has_merchant and has_calculation:
        return "analytical"

    return None  # unclear — let LLM decide


def classify_question(question: str) -> str:
    # Try deterministic rules first
    rule_result = _rule_based_classify(question)
    if rule_result is not None:
        logger.info(f"Rule-based classification: {rule_result}")
        return rule_result

    # Fall back to LLM only for ambiguous cases
    try:
        response = httpx.post(OLLAMA_URL, json={
            "model": MODEL,
            "prompt": CLASSIFY_PROMPT.format(question=question),
            "stream": False
        }, timeout=60)
        response.raise_for_status()
        result = response.json()["response"].strip().lower()

        if result not in ("semantic", "analytical", "hybrid"):
            logger.warning(f"Unexpected classification '{result}', defaulting to semantic")
            return "semantic"
        return result

    except Exception as e:
        logger.error(f"Classification failed: {e}, defaulting to semantic")
        return "semantic"

# ── Query Execution ───────────────────────────────────────────────────────────

SIMILARITY_THRESHOLD = 0.3  # Lower = more strict. Tune this value.

MERCHANT_EXTRACT_PROMPT = """Extract the merchant or company name from this finance question.
Return ONLY the merchant name, nothing else. No explanation.
If no specific merchant is mentioned, return NONE.

Examples:
"show me Myntra transactions" → Myntra
"all payments to Zomato" → Zomato
"how much did I spend at Udipi ShreeKrishna" → Udipi ShreeKrishna
"total spent in January" → NONE

Question: {question}
Merchant name:"""


def extract_merchant(question: str) -> str | None:
    """Extract merchant name from question for text search."""
    try:
        response = httpx.post(OLLAMA_URL, json={
            "model": MODEL,
            "prompt": MERCHANT_EXTRACT_PROMPT.format(question=question),
            "stream": False
        }, timeout=60)
        result = response.json()["response"].strip()
        return None if result.upper() == "NONE" else result
    except Exception as e:
        logger.error(f"Merchant extraction failed: {e}")
        return None


def run_semantic(question: str) -> list[dict]:
    embedding = get_embedding(question)

    # Try merchant text match first
    merchant = extract_merchant(question)
    if merchant:
        text_results = list(
            Transaction.objects
            .filter(description__icontains=merchant)
            .order_by("-date")
            .values("id", "date", "description", "amount", "type", "source_file")
        )
        if text_results:
            return text_results  # Return ALL matches, not capped at 10

    # Fall back to vector similarity with threshold
    vector_results = (
        Transaction.objects
        .annotate(distance=CosineDistance("embedding", embedding))
        .filter(distance__lt=SIMILARITY_THRESHOLD)
        .order_by("distance")[:MAX_RESULTS]
        .values("id", "date", "description", "amount", "type", "source_file", "distance")
    )

    return list(vector_results)



def run_analytical(question: str) -> tuple[list[dict], dict]:
    filters = extract_filters(question)
    merchant = extract_merchant(question)

    qs = Transaction.objects.all()

    if merchant:
        qs = qs.filter(description__icontains=merchant)

    # Only filter by year if explicitly mentioned in the question
    if filters.get("month") and filters.get("year"):
        qs = qs.filter(date__month=filters["month"], date__year=filters["year"])
    elif filters.get("month"):
        # No year specified — search that month across ALL years in DB
        qs = qs.filter(date__month=filters["month"])
    elif filters.get("year"):
        qs = qs.filter(date__year=filters["year"])

    if filters.get("type"):
        qs = qs.filter(type=filters["type"])

    from django.db.models import Sum, Count
    agg = qs.aggregate(total=Sum("amount"), count=Count("id"))

    transactions = list(
        qs.order_by("-date")[:MAX_RESULTS]
        .values("id", "date", "description", "amount", "type", "source_file")
    )

    meta = {
        "total_results": agg["count"] or 0,
        "total_amount": float(agg["total"] or 0),
    }

    return transactions, meta

def run_hybrid(question: str) -> tuple[list[dict], dict]:
    """
    Semantic search finds relevant transactions,
    then SQL aggregates over those results.
    """
    transactions = run_semantic(question)

    if not transactions:
        return [], {"total_results": 0, "total_amount": 0.0}

    ids = [t["id"] for t in transactions]

    from django.db.models import Sum, Count
    agg = Transaction.objects.filter(id__in=ids).aggregate(
        total=Sum("amount"),
        count=Count("id")
    )

    meta = {
        "total_results": agg["count"] or 0,
        "total_amount": float(agg["total"] or 0),
    }

    return transactions, meta


# ── Filter Extraction ─────────────────────────────────────────────────────────

FILTER_PROMPT = """Extract date and transaction type filters from this finance question.

Return ONLY a JSON object with these optional fields:
- month: integer 1-12 (only if a specific month is mentioned)
- year: integer (only if a specific year is mentioned)
- type: "debit" or "credit" (only if question implies one direction)

If a field cannot be determined, omit it entirely.
Do not include any explanation or markdown.

Examples:
"total spent in January" → {{"month": 1, "type": "debit"}}
"all credits last month" → {{"month": 4, "type": "credit"}}
"how much did I spend" → {{"type": "debit"}}
"all transactions in 2025" → {{"year": 2025}}

Question: {question}

JSON:"""


def extract_filters(question: str) -> dict:
    """Extract date/type filters from question using LLM."""
    try:
        response = httpx.post(OLLAMA_URL, json={
            "model": MODEL,
            "prompt": FILTER_PROMPT.format(question=question),
            "stream": False
        }, timeout=60)
        response.raise_for_status()
        raw = response.json()["response"].strip()
        raw = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        return json.loads(raw)
    except Exception as e:
        logger.error(f"Filter extraction failed: {e}")
        return {}


# ── Reasoning Generation ──────────────────────────────────────────────────────

REASONING_PROMPT = """You are a personal finance assistant. Answer based ONLY on the transactions provided below.

User question: "{question}"

Transactions found ({count} total):
{transactions}

Total amount: ₹{total_amount}

Rules:
- Only reference transactions listed above
- Never invent or assume transactions not in the list
- If the list is empty, say no transactions were found
- Use ₹ for currency
- Keep answer to 2-3 sentences
- Do not use markdown

Answer:"""


def generate_reasoning(question: str, transactions: list[dict], meta: dict) -> str:
    if not transactions:
        return "I couldn't find any transactions matching your question."

    tx_summary = "\n".join(
        f"- {t['date']} | {t['description'][:60]} | ₹{t['amount']} | {t['type']}"
        for t in transactions
    )

    prompt = REASONING_PROMPT.format(
        question=question,
        count=meta.get("total_results", len(transactions)),
        transactions=tx_summary,
        total_amount=meta.get("total_amount", 0)
    )

    try:
        response = httpx.post(OLLAMA_URL, json={
            "model": MODEL,
            "prompt": prompt,
            "stream": False
        }, timeout=120)
        response.raise_for_status()
        return response.json()["response"].strip()
    except Exception as e:
        logger.error(f"Reasoning failed: {e}")
        return f"Found {meta.get('total_results', 0)} transactions totalling ₹{meta.get('total_amount', 0)}."


# ── Main Entry Point ──────────────────────────────────────────────────────────

def route_query(question: str) -> dict:
    """
    Main entry point for chat endpoint.
    Classifies question, runs appropriate query, generates reasoning.
    Returns structured response.
    """
    query_type = classify_question(question)
    logger.info(f"Question classified as: {query_type}")

    if query_type == "semantic":
        transactions = run_semantic(question)
        meta = {
            "total_results": len(transactions),
            "total_amount": float(sum(t["amount"] for t in transactions)),
        }
    elif query_type == "analytical":
        transactions, meta = run_analytical(question)

    else:  # hybrid
        transactions, meta = run_hybrid(question)

    # Serialize dates for JSON
    for t in transactions:
        if hasattr(t.get("date"), "isoformat"):
            t["date"] = t["date"].isoformat()
        # Remove vector distance from response — internal detail
        t.pop("distance", None)
        # Convert Decimal to float for JSON serialization
        if hasattr(t.get("amount"), "__float__"):
            t["amount"] = float(t["amount"])

    reasoning = generate_reasoning(question, transactions, meta)

    return {
        "answer": {
            "reasoning": reasoning,
            "query_type": query_type,
        },
        "transactions": transactions,
        "meta": meta,
    }