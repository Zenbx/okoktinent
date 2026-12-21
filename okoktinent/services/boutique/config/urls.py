from django.conf import settings
from django.urls import include, path, re_path
from django.views.static import serve
from okok_common.settings_helper import health_live, health_ready

from shop.urls import internal_urlpatterns

urlpatterns = [
    path("health/live", health_live),
    path("health/ready", health_ready),
    path("api/v1/", include("shop.urls")),
    path("internal/", include(internal_urlpatterns)),
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]
