from django.urls import path

from .views import EnvoisAdminView, NotificationListView, NotificationReadView, TemplateDetailView, TemplatesListView

urlpatterns = [
    path("notifications", NotificationListView.as_view(), name="notif-list"),
    path("notifications/<uuid:id_notification>/lire", NotificationReadView.as_view(), name="notif-read"),
    path("notifications/envois", EnvoisAdminView.as_view(), name="notif-envois"),
    path("notifications/templates", TemplatesListView.as_view(), name="notif-templates"),
    path("notifications/templates/<str:code>", TemplateDetailView.as_view(), name="notif-template"),
]
