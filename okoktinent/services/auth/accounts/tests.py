from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import override_settings
from rest_framework.test import APITestCase

from accounts.models import VerificationOtp
from accounts.services import _hash_otp

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PRIV_PEM = _KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
_PUB_PEM = _KEY.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


@override_settings(JWT_PRIVATE_KEY=_PRIV_PEM, JWT_PUBLIC_KEY=_PUB_PEM)
class AuthEndpointsTests(APITestCase):
    def test_register_otp_login_refresh_profile_lifecycle(self):
        # 1. Register -> 201
        r = self.client.post("/api/v1/auth/register", {
            "nom": "Mbarga",
            "telephone": "+237690000111",
            "motDePasse": "SecretOkok123!",
        }, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["statut_compte"], "NON_ACTIVE")

        # Duplicate phone -> 409
        r_dup = self.client.post("/api/v1/auth/register", {
            "nom": "Mbarga",
            "telephone": "+237690000111",
            "motDePasse": "SecretOkok123!",
        }, format="json")
        self.assertEqual(r_dup.status_code, 409)
        self.assertEqual(r_dup["Content-Type"], "application/problem+json")

        # Login before activation -> 403
        r_unact = self.client.post("/api/v1/auth/login", {
            "telephone": "+237690000111",
            "motDePasse": "SecretOkok123!",
        }, format="json")
        self.assertEqual(r_unact.status_code, 403)

        # Verify OTP (set known hash for deterministic test)
        otp = VerificationOtp.objects.first()
        otp.code_hache = _hash_otp("123456")
        otp.save()

        r_otp = self.client.post("/api/v1/auth/verify-otp", {
            "telephone": "+237690000111",
            "codeOtp": "123456",
        }, format="json")
        self.assertEqual(r_otp.status_code, 200)
        self.assertEqual(r_otp.data["statut_compte"], "ACTIF")

        # Login -> 200 JWT RS256
        r_login = self.client.post("/api/v1/auth/login", {
            "telephone": "+237690000111",
            "motDePasse": "SecretOkok123!",
        }, format="json")
        self.assertEqual(r_login.status_code, 200)
        access = r_login.data["accessToken"]
        refresh = r_login.data["refreshToken"]

        # GET /users/me -> 200
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        r_me = self.client.get("/api/v1/users/me")
        self.assertEqual(r_me.status_code, 200)

        # Refresh -> 200
        r_ref = self.client.post("/api/v1/auth/refresh", {"refreshToken": refresh}, format="json")
        self.assertEqual(r_ref.status_code, 200)

        # Logout -> 200
        r_out = self.client.post("/api/v1/auth/logout", {"refreshToken": refresh}, format="json")
        self.assertEqual(r_out.status_code, 200)

        # Staff endpoint requires ADMIN -> 403 for CLIENT
        r_staff_forbidden = self.client.get("/api/v1/users/staff")
        self.assertEqual(r_staff_forbidden.status_code, 403)
