"""REST views covering all 11 Auth endpoints (1-to-1 with sequences/activities)."""
from __future__ import annotations

from okok_common.exceptions import NotFoundProblem
from okok_common.pagination import paginate_queryset_response
from okok_common.permissions import require_roles
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import CompteUtilisateur
from .serializers import (
    DeleteAccountSerializer,
    LoginSerializer,
    LogoutSerializer,
    ProfileOutSerializer,
    ProfilePatchSerializer,
    RefreshSerializer,
    RegisterSerializer,
    StaffCreateSerializer,
    StatutChangeSerializer,
    VerifyOtpSerializer,
)
from .services import AuthService


def _client_ip(request) -> str:
    return request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR", "")


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        ser = RegisterSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        user = AuthService.register_client(
            nom=d["nom"],
            prenom=d.get("prenom", ""),
            telephone=d["telephone"],
            email=d.get("email"),
            mot_de_passe=d["motDePasse"],
            langue=d.get("languePreferee", "fr"),
            ip=_client_ip(request),
        )
        return Response(ProfileOutSerializer(user).data, status=status.HTTP_201_CREATED)


class VerifyOtpView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        ser = VerifyOtpSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        user = AuthService.verify_otp(telephone=d["telephone"], code_otp=d["codeOtp"], ip=_client_ip(request))
        return Response(ProfileOutSerializer(user).data, status=status.HTTP_200_OK)


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        ser = LoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        data = AuthService.login(telephone=d["telephone"], mot_de_passe=d["motDePasse"], ip=_client_ip(request))
        return Response(data, status=status.HTTP_200_OK)


class RefreshView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        ser = RefreshSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = AuthService.refresh_session(refresh_token=ser.validated_data["refreshToken"])
        return Response(data, status=status.HTTP_200_OK)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        ser = LogoutSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        AuthService.logout(
            access_jti=request.user.jti,
            refresh_token=ser.validated_data.get("refreshToken"),
            user_id=request.user.id,
            ip=_client_ip(request),
        )
        return Response({"ok": True}, status=status.HTTP_200_OK)


class UsersMeView(APIView):
    permission_classes = [IsAuthenticated]

    def _get_user(self, user_id: str) -> CompteUtilisateur:
        user = CompteUtilisateur.objects.select_related("role").filter(id_utilisateur=user_id).first()
        if not user:
            raise NotFoundProblem("Compte introuvable.")
        return user

    def get(self, request):
        user = self._get_user(request.user.id)
        return Response(ProfileOutSerializer(user).data, status=status.HTTP_200_OK)

    def patch(self, request):
        user = self._get_user(request.user.id)
        ser = ProfilePatchSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        updated, otp_req = AuthService.update_profile(user=user, validated_data=dict(ser.validated_data), ip=_client_ip(request))
        if otp_req:
            return Response(
                {"statut": "EN_ATTENTE_OTP", "message": "Code OTP envoyé au nouveau numéro."},
                status=status.HTTP_202_ACCEPTED,
            )
        return Response(ProfileOutSerializer(updated).data, status=status.HTTP_200_OK)

    def delete(self, request):
        user = self._get_user(request.user.id)
        ser = DeleteAccountSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        AuthService.delete_own_account(
            user=user,
            mot_de_passe=ser.validated_data["motDePasse"],
            motif=ser.validated_data.get("motif", ""),
            access_jti=request.user.jti,
            has_active_orders=bool(request.data.get("hasActiveOrders", False)),
            ip=_client_ip(request),
        )
        return Response({"ok": True}, status=status.HTTP_200_OK)


class UsersStaffView(APIView):
    permission_classes = [require_roles("ADMIN")]

    def get(self, request):
        qs = CompteUtilisateur.objects.select_related("role").filter(role__code_role__in=["LIVREUR", "FOURNISSEUR"])
        role = request.query_params.get("role")
        if role:
            qs = qs.filter(role__code_role=role.upper())
        return paginate_queryset_response(qs, request, ProfileOutSerializer)

    def post(self, request):
        ser = StaffCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        user, temp_pwd = AuthService.create_staff(
            role_code=d["role"],
            nom=d["nom"],
            prenom=d.get("prenom", ""),
            telephone=d["telephone"],
            email=d.get("email"),
            ip=_client_ip(request),
        )
        payload = ProfileOutSerializer(user).data
        payload["smsEnvoye"] = True
        payload["expirationProvisoireHeures"] = 72
        return Response(payload, status=status.HTTP_201_CREATED)


class UserStatutView(APIView):
    permission_classes = [require_roles("ADMIN")]

    def post(self, request, id_utilisateur: str):
        ser = StatutChangeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = AuthService.change_account_status(
            id_utilisateur=id_utilisateur,
            action=ser.validated_data["action"],
            ip=_client_ip(request),
        )
        return Response(ProfileOutSerializer(user).data, status=status.HTTP_200_OK)
