"""
Sync views — status, history, and manual trigger.
"""

import logging
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, viewsets
from rest_framework.permissions import IsAuthenticated

from .models import SyncJob, SyncEvent, SyncJobType, SyncJobStatus
from .serializers import SyncJobSerializer, SyncEventSerializer, SyncStatusSerializer
from .tasks import (
    run_local_scanner,
    sync_github_repositories,
    sync_all_deployment_providers,
    full_reconciliation,
)

logger = logging.getLogger(__name__)


class SyncStatusView(APIView):
    """Return the last sync time for each provider plus ProviderAccount health."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        def last_completed(job_type):
            job = (
                SyncJob.objects.filter(
                    job_type=job_type,
                    status=SyncJobStatus.COMPLETED,
                )
                .order_by("-completed_at")
                .first()
            )
            return job.completed_at if job else None

        is_syncing = SyncJob.objects.filter(status=SyncJobStatus.RUNNING).exists()

        # Provider account health summary
        from apps.deployments.models import ProviderAccount
        provider_health = {}
        for provider in ["vercel", "netlify", "render"]:
            accounts = ProviderAccount.objects.filter(is_active=True, provider=provider)
            total = accounts.count()
            failed = accounts.filter(status="auth_failed").count()
            provider_health[provider] = {
                "total": total,
                "failed": failed,
                "healthy": total - failed,
            }

        # GitHub health
        from apps.github_integration.models import GitHubUserIntegration
        github_connected = GitHubUserIntegration.objects.filter(is_active=True).exists()

        data = {
            "last_github_sync": last_completed(SyncJobType.GITHUB),
            "last_vercel_sync": last_completed(SyncJobType.VERCEL),
            "last_netlify_sync": last_completed(SyncJobType.NETLIFY),
            "last_render_sync": last_completed(SyncJobType.RENDER),
            "last_local_scan": last_completed(SyncJobType.LOCAL_SCAN),
            "is_syncing": is_syncing,
            "github_connected": github_connected,
            "provider_health": provider_health,
        }

        serializer = SyncStatusSerializer(data)
        return Response(serializer.data)


class SyncAllView(APIView):
    """Trigger a manual full sync — Celery or direct synchronous fallback."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        # Check Celery availability first (avoid hanging on broker connect)
        celery_available = False
        try:
            from config.celery import app as celery_app
            celery_app.connection().ensure_connection(max_retries=1, timeout=1)
            celery_available = True
        except Exception:
            pass

        if celery_available:
            try:
                task = full_reconciliation.delay()
                return Response(
                    {"message": "Full sync started", "task_id": str(task.id), "mode": "async"},
                    status=status.HTTP_202_ACCEPTED,
                )
            except Exception:
                pass

        # Direct synchronous scan (no Redis/Celery required)
        try:
            from apps.scanner.views import _direct_local_scan
            _direct_local_scan()
            return Response(
                {"message": "Full sync complete (direct mode)", "task_id": None, "mode": "direct"},
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            logger.error(f"Direct sync failed: {e}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class SyncGitHubView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        task = sync_github_repositories.delay()
        return Response({"message": "GitHub sync started", "task_id": task.id})


class SyncDeploymentsView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        task = sync_all_deployment_providers.delay()
        return Response({"message": "Deployment sync started", "task_id": task.id})


class SyncHistoryViewSet(viewsets.ReadOnlyModelViewSet):
    """Sync activity history."""

    permission_classes = [IsAuthenticated]
    serializer_class = SyncJobSerializer

    def get_queryset(self):
        return SyncJob.objects.prefetch_related("events").order_by("-created_at")[:100]


class SyncEventListView(APIView):
    """Recent sync events for the activity feed."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        limit = min(int(request.query_params.get("limit", 50)), 200)
        events = SyncEvent.objects.order_by("-created_at")[:limit]
        serializer = SyncEventSerializer(events, many=True)
        return Response(serializer.data)
