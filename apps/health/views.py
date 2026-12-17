import logging

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_safe

logger = logging.getLogger("lacrei.health")


@require_safe
def health(request):
    """Health check usado pelo HEALTHCHECK do Docker, pelo smoke test do CI e pelo load balancer."""
    return JsonResponse({"status": "ok", "version": settings.APP_VERSION})


def not_found(request, exception=None):
    return JsonResponse({"detail": "Recurso não encontrado."}, status=404)


def server_error(request):
    logger.error("Erro interno ao atender %s %s", request.method, request.path)
    return JsonResponse({"detail": "Erro interno do servidor."}, status=500)
