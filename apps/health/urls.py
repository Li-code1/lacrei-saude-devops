from django.urls import re_path

from apps.health.views import health

urlpatterns = [
    # Aceita /health e /health/
    re_path(r"^health/?$", health, name="health"),
]
