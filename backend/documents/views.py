# documents/views.py
import json
import uuid
import os
import redis
import time
from django.conf import settings
from django.http import StreamingHttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from documents.tasks import process_pdf_task
from core.query_router import route_query


r = redis.from_url(settings.REDIS_URL)


@csrf_exempt
@require_http_methods(["POST"])
def upload_pdf(request):
    if "file" not in request.FILES:
        return JsonResponse({"error": "No file provided"}, status=400)

    pdf_file = request.FILES["file"]

    if not pdf_file.name.endswith(".pdf"):
        return JsonResponse({"error": "File must be a PDF"}, status=400)

    # Save PDF temporarily for Celery task to read
    job_id = str(uuid.uuid4())
    upload_dir = os.path.join(settings.BASE_DIR, "uploads")
    os.makedirs(upload_dir, exist_ok=True)
    pdf_path = os.path.join(upload_dir, f"{job_id}_{pdf_file.name}")

    with open(pdf_path, "wb") as f:
        for chunk in pdf_file.chunks():
            f.write(chunk)

    # Kick off Celery task
    process_pdf_task.delay(
        pdf_path=pdf_path,
        source_file=pdf_file.name,
        job_id=job_id
    )

    return JsonResponse({
        "job_id": job_id,
        "message": "Processing started"
    }, status=202)


def progress_stream(request, job_id: str):
    """SSE endpoint — streams progress updates to frontend."""

    def event_stream():
        last_status = None
        timeout = 600  # 10 min max — LLM step is slow
        start = time.time()

        while time.time() - start < timeout:
            raw = r.get(f"job:{job_id}:progress")

            if raw:
                data = json.loads(raw)
                status = data.get("status")

                # Only send if something changed
                if data != last_status:
                    yield f"data: {json.dumps(data)}\n\n"
                    last_status = data

                # Stop streaming once terminal state reached
                if status in ("complete", "error"):
                    break

            time.sleep(1)  # Poll Redis every second

    response = StreamingHttpResponse(
        event_stream(),
        content_type="text/event-stream"
    )
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response

