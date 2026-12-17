"""
Authentication views using JWT.
"""

import logging
from django.contrib.auth.models import User
from django.contrib.auth import authenticate
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.core.models import AuditLog

logger = logging.getLogger(__name__)


def get_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
    }


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        username = request.data.get("username")
        password = request.data.get("password")

        if not username or not password:
            return Response(
                {"error": "Username and password required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = authenticate(username=username, password=password)

        if not user:
            return Response(
                {"error": "Invalid credentials"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.is_active:
            return Response(
                {"error": "Account disabled"},
                status=status.HTTP_403_FORBIDDEN,
            )

        tokens = get_tokens_for_user(user)

        AuditLog.objects.create(
            user=user,
            event_type="user_login",
            description=f"User {user.username} logged in",
            ip_address=getattr(request, "real_ip", None),
        )

        return Response(
            {
                **tokens,
                "user": {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "is_staff": user.is_staff,
                },
            }
        )


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            refresh_token = request.data.get("refresh")
            if refresh_token:
                token = RefreshToken(refresh_token)
                token.blacklist()
        except Exception:
            pass

        AuditLog.objects.create(
            user=request.user,
            event_type="user_logout",
            description=f"User {request.user.username} logged out",
        )
        return Response({"message": "Logged out"})


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        github_connected = False
        github_username = None

        try:
            integration = user.github_integration
            github_connected = integration.is_active
            github_username = integration.github_username
        except Exception:
            pass

        return Response(
            {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "is_staff": user.is_staff,
                "github_connected": github_connected,
                "github_username": github_username,
            }
        )


class RegisterView(APIView):
    """
    Self-registration — for the personal tool's initial setup only.
    In production, this should be disabled after creating the admin account.
    """

    permission_classes = [AllowAny]

    def get(self, request):
        has_user = User.objects.exists()
        return Response(
            {
                "has_user": has_user,
                "registration_open": not has_user,
            }
        )

    def post(self, request):
        # Only allow registration if no users exist yet (first-time setup)
        if User.objects.exists():
            return Response(
                {"error": "Registration is disabled. Contact the administrator."},
                status=status.HTTP_403_FORBIDDEN,
            )

        username = request.data.get("username")
        password = request.data.get("password")
        email = request.data.get("email", "")

        if not username or not password:
            return Response(
                {"error": "Username and password required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(password) < 8:
            return Response(
                {"error": "Password must be at least 8 characters"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = User.objects.create_superuser(username=username, password=password, email=email)
        tokens = get_tokens_for_user(user)

        return Response(
            {**tokens, "user": {"username": user.username, "email": user.email}},
            status=status.HTTP_201_CREATED,
        )
