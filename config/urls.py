from django.urls import include, path

handler404 = "apps.health.views.not_found"
handler500 = "apps.health.views.server_error"

urlpatterns = [path("", include("apps.health.urls"))]
