import json
import logging
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from core.query_router import route_query
from core.semantic_cache import semantic_cache

logger = logging.getLogger(__name__)

@csrf_exempt
@require_http_methods(["POST"])
def chat(request):
    try:
        body = json.loads(request.body)
        question = body.get("question", "").strip()
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    if not question:
        return JsonResponse({"error": "No question provided"}, status=400)

    # ── Cache lookup ──────────────────────────────────────
    cached = semantic_cache.get(question)
    if cached is not None:
        logger.info("Returning cached response for: %s", question[:60])
        return JsonResponse({**cached, "cache_hit": True})
    # ─────────────────────────────────────────────────────

    result = route_query(question)

    # ── Cache store ───────────────────────────────────────
    semantic_cache.set(question, result)
    # ─────────────────────────────────────────────────────

    return JsonResponse({**result, "cache_hit": False})