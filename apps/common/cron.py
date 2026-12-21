"""Token-protected cron endpoint for free single-service deployments.

Render's free plan has no background workers or cron jobs, so an external
scheduler (cron-job.org, GitHub Actions schedule, UptimeRobot) pings this endpoint
every few minutes. It runs the same idempotent jobs Celery beat would schedule.

Security: the token comes from ``INTERNAL_CRON_TOKEN``, is compared in constant
time, is never logged, and the endpoint answers 404 (not 403) when the feature is
switched off so the route is invisible.
"""

from __future__ import annotations

import hmac

import structlog
from django.conf import settings
from django.core.management import call_command
from django.http import HttpRequest, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

logger = structlog.get_logger(__name__)


def _authorised(request: HttpRequest) -> bool:
    expected = getattr(settings, "INTERNAL_CRON_TOKEN", "")
    if not expected:
        return False
    supplied = request.headers.get("X-Cron-Token", "")
    return hmac.compare_digest(supplied, expected)


@csrf_exempt
@require_POST
def run_periodic(request: HttpRequest) -> JsonResponse:
    if not getattr(settings, "INTERNAL_CRON_TOKEN", ""):
        return JsonResponse({"error": {"code": "not_found"}}, status=404)
    if not _authorised(request):
        logger.warning("cron.rejected", reason="bad_token")
        return JsonResponse({"error": {"code": "forbidden"}}, status=403)

    from io import StringIO

    output = StringIO()
    call_command("run_periodic", stdout=output)
    result = output.getvalue()
    logger.info("cron.ran", output=result.strip())
    return JsonResponse({"ok": True, "output": result.strip().splitlines()})
