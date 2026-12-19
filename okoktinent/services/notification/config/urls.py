from django.urls import include, path
from okok_common.settings_helper import health_live, health_ready

urlpatterns = [
    path("health/live", health_live),
    path("health/ready", health_ready),
    path("api/v1/", include("notifications.urls")),
]
