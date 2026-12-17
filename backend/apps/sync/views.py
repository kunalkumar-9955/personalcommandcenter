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
    run_global_discovery_and_analysis,
    _is_celery_broker_available,
)


def _serialize_source_discovery_list() -> list:
    """Build normalized per-source status list covering Local, GitHub, and Deployment Providers."""
    from apps.deployments.models import ProviderAccount, SourceDiscoveryStatus
    from apps.github_integration.models import GitHubUserIntegration

    statuses = {s.source_key: s for s in SourceDiscoveryStatus.objects.select_related("provider_account").all()}
    result = []

    # Local
    local_st = statuses.get("local")
    result.append(
        {
            "source_key": "local",
            "source_type": "local",
            "display_name": "Local Filesystem",
            "is_connected": local_st.is_connected if local_st else True,
            "is_healthy": local_st.is_healthy if local_st else True,
            "sync_state": local_st.sync_state if local_st else "connected",
            "records_discovered": local_st.records_discovered if local_st else 0,
            "records_added": local_st.records_added if local_st else 0,
            "records_updated": local_st.records_updated if local_st else 0,
            "records_skipped": local_st.records_skipped if local_st else 0,
            "mapping_conflicts": local_st.mapping_conflicts if local_st else 0,
            "error_message": local_st.error_message if local_st else "",
            "last_sync_at": local_st.last_sync_at if local_st else None,
            "last_successful_sync_at": local_st.last_successful_sync_at if local_st else None,
            "metadata": local_st.metadata if local_st else {},
        }
    )

    # GitHub
    gh_integration = GitHubUserIntegration.objects.filter(is_active=True).first()
    gh_st = statuses.get("github")
    if gh_integration:
        gh_state = gh_st.sync_state if gh_st else ("healthy" if gh_integration.token_valid else "failed")
        result.append(
            {
                "source_key": "github",
                "source_type": "github",
                "display_name": f"GitHub (@{gh_integration.github_username})",
                "is_connected": True,
                "is_healthy": gh_integration.token_valid and (gh_st.is_healthy if gh_st else True),
                "sync_state": gh_state,
                "records_discovered": gh_st.records_discovered if gh_st else 0,
                "records_added": gh_st.records_added if gh_st else 0,
                "records_updated": gh_st.records_updated if gh_st else 0,
                "records_skipped": gh_st.records_skipped if gh_st else 0,
                "mapping_conflicts": gh_st.mapping_conflicts if gh_st else 0,
                "error_message": gh_st.error_message if gh_st else "",
                "last_sync_at": gh_st.last_sync_at if gh_st else None,
                "last_successful_sync_at": gh_st.last_successful_sync_at if gh_st else None,
                "metadata": gh_st.metadata if gh_st else {},
            }
        )
    else:
        result.append(
            {
                "source_key": "github",
                "source_type": "github",
                "display_name": "GitHub",
                "is_connected": False,
                "is_healthy": False,
                "sync_state": "not_configured",
                "records_discovered": 0,
                "records_added": 0,
                "records_updated": 0,
                "records_skipped": 0,
                "mapping_conflicts": 0,
                "error_message": "",
                "last_sync_at": None,
                "last_successful_sync_at": None,
                "metadata": {},
            }
        )

    # Provider accounts (Vercel, Render, Netlify, Other)
    for provider_key in ("vercel", "render", "netlify", "other"):
        accounts = ProviderAccount.objects.filter(provider=provider_key, is_active=True)
        if not accounts.exists():
            if provider_key != "other":
                result.append(
                    {
                        "source_key": provider_key,
                        "source_type": provider_key,
                        "display_name": provider_key.title(),
                        "is_connected": False,
                        "is_healthy": False,
                        "sync_state": "not_configured",
                        "records_discovered": 0,
                        "records_added": 0,
                        "records_updated": 0,
                        "records_skipped": 0,
                        "mapping_conflicts": 0,
                        "error_message": "",
                        "last_sync_at": None,
                        "last_successful_sync_at": None,
                        "metadata": {},
                    }
                )
            continue

        for account in accounts:
            st = statuses.get(f"provider:{account.id}")
            summary = account.last_sync_summary or {}
            sync_state = (
                st.sync_state
                if st
                else (
                    "synced"
                    if account.sync_status == "success"
                    else ("failed" if account.sync_status == "failed" else ("healthy" if account.is_healthy else "failed"))
                )
            )
            result.append(
                {
                    "source_key": f"provider:{account.id}",
                    "source_type": provider_key,
                    "provider_account_id": str(account.id),
                    "display_name": f"{provider_key.title()} ({account.display_name})",
                    "account_email": account.account_email,
                    "is_connected": True,
                    "is_healthy": account.is_healthy,
                    "sync_state": sync_state,
                    "records_discovered": st.records_discovered if st else summary.get("projects_discovered", account.last_sync_projects_count),
                    "records_added": st.records_added if st else summary.get("new_records", 0),
                    "records_updated": st.records_updated if st else summary.get("updated_records", 0),
                    "records_skipped": st.records_skipped if st else summary.get("skipped_records", 0),
                    "mapping_conflicts": st.mapping_conflicts if st else 0,
                    "error_message": (st.error_message if st else "") or account.last_sync_error or account.last_error,
                    "last_sync_at": (st.last_sync_at if st else None) or account.last_sync_at,
                    "last_successful_sync_at": (st.last_successful_sync_at if st else None) or account.last_successful_sync_at,
                    "metadata": (st.metadata if st else {}) or {
                        "projects_discovered": account.last_sync_projects_count,
                        "deployments_discovered": account.last_sync_deployments_count,
                    },
                }
            )

    return result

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
        gh_integration = GitHubUserIntegration.objects.filter(is_active=True).first()
        github_connected = gh_integration is not None
        github_status = "connected" if (gh_integration and gh_integration.token_valid) else ("expired" if gh_integration else "not_configured")
        github_username = gh_integration.github_username if gh_integration else None

        data = {
            "last_github_sync": last_completed(SyncJobType.GITHUB),
            "last_vercel_sync": last_completed(SyncJobType.VERCEL),
            "last_netlify_sync": last_completed(SyncJobType.NETLIFY),
            "last_render_sync": last_completed(SyncJobType.RENDER),
            "last_local_scan": last_completed(SyncJobType.LOCAL_SCAN),
            "is_syncing": is_syncing,
            "github_connected": github_connected,
            "github_status": github_status,
            "github_username": github_username,
            "provider_health": provider_health,
            "sources": _serialize_source_discovery_list(),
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

        # Direct synchronous multi-source discovery (no Redis/Celery required)
        try:
            outcome = run_global_discovery_and_analysis(user_id=request.user.id, run_agent_analysis=False)
            return Response(
                {
                    "message": (
                        f"Full sync complete: {outcome['metrics']['total']} unique projects tracked"
                    ),
                    "task_id": None,
                    "mode": "direct",
                    **outcome,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            logger.error(f"Direct sync failed: {e}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class GlobalAnalyseAllView(APIView):
    """
    Unified Global Analyse All Projects endpoint:
    Runs independent discovery across Local, GitHub, Vercel, Render, Netlify, and Other
    providers, deduplicates and reconciles mappings, preserves cancelled exclusions,
    and returns per-source discovery telemetry and updated inventory counts.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        run_agent = bool(request.data.get("run_agent_analysis", True))
        try:
            outcome = run_global_discovery_and_analysis(
                user_id=request.user.id,
                run_agent_analysis=run_agent,
            )
            return Response(
                {
                    "message": (
                        f"Global analysis complete: {outcome['metrics']['total']} unique projects discovered"
                    ),
                    "sources_status": _serialize_source_discovery_list(),
                    **outcome,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as exc:
            logger.exception("Global Analyse All failed: %s", exc)
            return Response({"error": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class SourceDiscoveryStatusView(APIView):
    """Return independent discovery health and sync telemetry for every source."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"sources": _serialize_source_discovery_list()})


class SyncGitHubView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from apps.sync.tasks import run_github_discovery_sync
        if _is_celery_broker_available():
            task = sync_github_repositories.delay()
            return Response({"message": "GitHub sync started", "task_id": task.id, "mode": "async"})
        result = run_github_discovery_sync()
        http_status = status.HTTP_200_OK if result.get("ok") else status.HTTP_502_BAD_GATEWAY
        return Response(result, status=http_status)


class SyncDeploymentsView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if _is_celery_broker_available():
            task = sync_all_deployment_providers.delay()
            return Response({"message": "Deployment sync started", "task_id": task.id, "mode": "async"})
        sync_all_deployment_providers()
        return Response({"message": "Deployment sync completed", "mode": "direct"})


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
