from django.urls import path

from .views import (
    ChangePasswordView,
    LoginView,
    LogoutView,
    RefreshView,
    RegisterView,
    ResendOtpView,
    StaffDetailView,
    UsersMeView,
    UsersStaffView,
    UserStatutView,
    VerifyOtpView,
)

urlpatterns = [
    path("auth/register", RegisterView.as_view(), name="auth-register"),
    path("auth/resend-otp", ResendOtpView.as_view(), name="auth-resend-otp"),
    path("auth/verify-otp", VerifyOtpView.as_view(), name="auth-verify-otp"),
    path("auth/login", LoginView.as_view(), name="auth-login"),
    path("auth/change-password", ChangePasswordView.as_view(), name="auth-change-password"),
    path("auth/refresh", RefreshView.as_view(), name="auth-refresh"),
    path("auth/logout", LogoutView.as_view(), name="auth-logout"),
    path("users/me", UsersMeView.as_view(), name="users-me"),
    path("users/staff", UsersStaffView.as_view(), name="users-staff"),
    path("users/staff/<uuid:id_utilisateur>", StaffDetailView.as_view(), name="users-staff-detail"),
    path("users/<uuid:id_utilisateur>/statut", UserStatutView.as_view(), name="users-statut"),
]
