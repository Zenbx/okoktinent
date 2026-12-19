from django.urls import path

from .views import NotificationListView, NotificationReadView, TemplateDetailView

urlpatterns = [
    path("notifications", NotificationListView.as_view(), name="notif-list"),
    path("notifications/<uuid:id_notification>/lire", NotificationReadView.as_view(), name="notif-read"),
    path("notifications/templates/<str:code>", TemplateDetailView.as_view(), name="notif-template"),
]
