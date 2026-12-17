"""
Core system health, settings, and audit log views.
"""

from django.db import connection
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AuditLog, SystemSettings


class SystemHealthView(APIView):
    """Lightweight health probe used by the local launcher and monitoring."""

    permission_classes = [AllowAny]

    def get(self, request):
        db_ok = True
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception:
            db_ok = False

        http_status = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(
            {
                "status": "healthy" if db_ok else "degraded",
                "database": "connected" if db_ok else "disconnected",
            },
            status=http_status,
        )


class SystemSettingsView(APIView):
    """Read or update global SystemSettings."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        s = SystemSettings.get_settings()
        return Response(
            {
                "sync_github_interval": s.sync_github_interval,
                "sync_deployment_interval": s.sync_deployment_interval,
                "sync_full_interval": s.sync_full_interval,
                "scanner_interval_seconds": s.scanner_interval_seconds,
                "scanner_max_depth": s.scanner_max_depth,
                "theme": s.theme,
                "notifications_enabled": s.notifications_enabled,
                "auto_sync_enabled": s.auto_sync_enabled,
                "default_deployment_provider": s.default_deployment_provider,
                "deployment_policy": s.deployment_policy,
                "auto_paid_upgrade_enabled": s.auto_paid_upgrade_enabled,
                "auto_paid_resource_creation_enabled": s.auto_paid_resource_creation_enabled,
            }
        )

    def patch(self, request):
        s = SystemSettings.get_settings()
        if request.data.get("auto_paid_upgrade_enabled") is True:
            return Response(
                {"detail": "Paid upgrades are permanently disabled by deployment policy."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if request.data.get("auto_paid_resource_creation_enabled") is True:
            return Response(
                {"detail": "Automatic paid resource creation is permanently disabled."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        for field in (
            "sync_github_interval",
            "sync_deployment_interval",
            "sync_full_interval",
            "scanner_interval_seconds",
            "scanner_max_depth",
            "theme",
            "notifications_enabled",
            "auto_sync_enabled",
            "default_deployment_provider",
            "deployment_policy",
            "auto_paid_upgrade_enabled",
            "auto_paid_resource_creation_enabled",
        ):
            if field in request.data:
                setattr(s, field, request.data[field])
        s.save()
        return self.get(request)


class AuditLogListView(APIView):
    """List recent system audit events."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        logs = AuditLog.objects.select_related("user").order_by("-created_at")[:50]
        return Response(
            [
                {
                    "id": str(log.id),
                    "user": log.user.username if log.user else None,
                    "event_type": log.event_type,
                    "description": log.description,
                    "metadata": log.metadata,
                    "created_at": log.created_at,
                }
                for log in logs
            ]
        )
