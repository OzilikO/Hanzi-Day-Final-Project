from django.conf import settings
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def service_info(request):
    """GET / : used by the app and by the deployment to check the server."""
    return JsonResponse({"service": "hanziday-cloud", "version": settings.APP_VERSION})


urlpatterns = [
    path("", service_info),
    path("admin/", admin.site.urls),
    path("api/", include("accounts.urls")),
    path("api/", include("learning.urls")),
    path("api/", include("helpbot.urls")),
]
