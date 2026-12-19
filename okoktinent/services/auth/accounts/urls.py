from django.urls import path

from .views import (
    LoginView,
    LogoutView,
    RefreshView,
    RegisterView,
    UsersMeView,
    UsersStaffView,
    UserStatutView,
    VerifyOtpView,
)

urlpatterns = [
    path("auth/register", RegisterView.as_view(), name="auth-register"),
    path("auth/verify-otp", VerifyOtpView.as_view(), name="auth-verify-otp"),
    path("auth/login", LoginView.as_view(), name="auth-login"),
    path("auth/refresh", RefreshView.as_view(), name="auth-refresh"),
    path("auth/logout", LogoutView.as_view(), name="auth-logout"),
    path("users/me", UsersMeView.as_view(), name="users-me"),
    path("users/staff", UsersStaffView.as_view(), name="users-staff"),
    path("users/<uuid:id_utilisateur>/statut", UserStatutView.as_view(), name="users-statut"),
]
