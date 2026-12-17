"""
API views and serializers for Part A: GitHub Deployment Discovery.
"""

from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.models import AuditLog
from apps.github_integration.models import (
    DeploymentDiscoveryStatus,
    GitHubDeploymentDiscovery,
    GitRepository,
)


class GitHubDeploymentDiscoverySerializer(serializers.ModelSerializer):
    repository_full_name = serializers.CharField(
        source="repository.full_name", read_only=True
    )
    repository_name = serializers.CharField(source="repository.name", read_only=True)
    repository_language = serializers.CharField(
        source="repository.primary_language", read_only=True
    )
    project_id = serializers.UUIDField(source="repository.project_id", read_only=True)
    project_name = serializers.SerializerMethodField()
    connected_account_label = serializers.SerializerMethodField()
    matched_deployment_name = serializers.SerializerMethodField()

    class Meta:
        model = GitHubDeploymentDiscovery
        fields = [
            "id",
            "repository",
            "repository_full_name",
            "repository_name",
            "repository_language",
            "project_id",
            "project_name",
            "provider",
            "evidence_key",
            "status",
            "discovered_project_name",
            "deployment_url",
            "repository_url",
            "provider_account_hint",
            "provider_account_email",
            "provider_account_name",
            "provider_team_id",
            "provider_team_name",
            "account_connection_status",
            "last_verified_at",
            "is_account_unknown",
            "is_account_connected",
            "connection_required",
            "connected_account",
            "connected_account_label",
            "matched_deployment",
            "matched_deployment_name",
            "deployment_state",
            "last_deployment_at",
            "is_url_live",
            "http_status_code",
            "commit_verified",
            "evidence_sources",
            "evidence_details",
            "reason",
            "user_review_status",
            "reviewed_at",
            "created_at",
            "updated_at",
        ]

    def get_project_name(self, obj):
        if obj.repository and obj.repository.project:
            return obj.repository.project.friendly_name
        return obj.repository.name if obj.repository else ""

    def get_connected_account_label(self, obj):
        if obj.connected_account:
            return obj.connected_account.account_email or obj.connected_account.account_name
        return ""

    def get_matched_deployment_name(self, obj):
        if obj.matched_deployment:
            return obj.matched_deployment.provider_project_name
        return ""


class GitHubDeploymentDiscoveryViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Lists GitHub deployment discovery evidence, summary metrics,
    unconnected account alerts, and supports Review Discovery confirm/reject actions.
    """

    serializer_class = GitHubDeploymentDiscoverySerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        user = self.request.user
        qs = (
            GitHubDeploymentDiscovery.objects.select_related(
                "repository",
                "repository__project",
                "connected_account",
                "matched_deployment",
            )
            .filter(
                Q(repository__project__owner=user)
                | Q(repository__project__owner__isnull=True)
            )
            .filter(
                Q(repository__project__isnull=True)
                | Q(repository__project__is_removed_from_inventory=False)
            )
        )

        status_param = self.request.query_params.get("status")
        provider_param = self.request.query_params.get("provider")
        connection_req = self.request.query_params.get("connection_required")
        project_id = self.request.query_params.get("project_id")
        repo_id = self.request.query_params.get("repository_id")

        if status_param:
            qs = qs.filter(status=status_param)
        if provider_param:
            qs = qs.filter(provider=provider_param)
        if connection_req == "true":
            qs = qs.filter(connection_required=True)
        if project_id:
            qs = qs.filter(repository__project_id=project_id)
        if repo_id:
            qs = qs.filter(repository_id=repo_id)

        return qs.order_by("-connection_required", "-updated_at")

    @action(detail=False, methods=["get"])
    def summary(self, request):
        """Return summary metrics for the Deployment Discovery Dashboard."""
        user = request.user
        repo_qs = GitRepository.objects.filter(
            Q(project__owner=user) | Q(project__owner__isnull=True),
            is_active=True,
        ).filter(
            Q(project__isnull=True) | Q(project__is_removed_from_inventory=False)
        )
        disc_qs = self.get_queryset()

        unconnected_qs = disc_qs.filter(connection_required=True)
        unconnected_providers = {}
        for row in unconnected_qs.order_by().values("provider").annotate(count=Count("id")):
            unconnected_providers[row["provider"]] = row["count"]

        status_counts = {
            row["deployment_discovery_status"]: row["count"]
            for row in repo_qs.order_by().values("deployment_discovery_status").annotate(count=Count("id"))
        }

        from apps.deployments.models import ProviderAccount

        connected_accts = ProviderAccount.objects.filter(user=user, is_active=True)

        return Response(
            {
                "repositories_analysed": repo_qs.filter(last_discovery_at__isnull=False).count(),
                "repositories_total": repo_qs.count(),
                "deployments_verified": status_counts.get(
                    DeploymentDiscoveryStatus.DEPLOYMENT_VERIFIED, 0
                ),
                "deployments_detected_unverified": status_counts.get(
                    DeploymentDiscoveryStatus.DEPLOYMENT_DETECTED_UNVERIFIED, 0
                ),
                "deployments_possibly_deployed": status_counts.get(
                    DeploymentDiscoveryStatus.POSSIBLY_DEPLOYED, 0
                ),
                "deployments_requiring_account_connection": status_counts.get(
                    DeploymentDiscoveryStatus.ACCOUNT_CONNECTION_REQUIRED, 0
                ),
                "deployments_failed": status_counts.get(
                    DeploymentDiscoveryStatus.DEPLOYMENT_FAILED, 0
                ),
                "deployments_needs_review": status_counts.get(
                    DeploymentDiscoveryStatus.NEEDS_REVIEW, 0
                ),
                "no_deployment_evidence": status_counts.get(
                    DeploymentDiscoveryStatus.NO_DEPLOYMENT_EVIDENCE, 0
                ),
                "unconnected_accounts_detected": unconnected_qs.count(),
                "unconnected_by_provider": unconnected_providers,
                "discovery_records_total": disc_qs.count(),
                "connected_accounts": [
                    {
                        "id": str(a.id),
                        "provider": a.provider,
                        "display_name": a.display_name,
                        "account_id": a.account_id,
                        "account_email": a.account_email or None,
                        "account_name": a.account_name or None,
                        "team_id": a.team_id or None,
                        "team_name": a.team_name or None,
                        "status": a.status,
                        "last_verified_at": a.last_verified_at,
                    }
                    for a in connected_accts
                ],
                "unconnected_highlights": GitHubDeploymentDiscoverySerializer(
                    unconnected_qs[:15], many=True
                ).data,
                "needs_review_items": GitHubDeploymentDiscoverySerializer(
                    disc_qs.filter(
                        status__in=[
                            DeploymentDiscoveryStatus.NEEDS_REVIEW,
                            DeploymentDiscoveryStatus.POSSIBLY_DEPLOYED,
                            DeploymentDiscoveryStatus.DEPLOYMENT_DETECTED_UNVERIFIED,
                        ],
                        user_review_status="pending",
                    )[:15],
                    many=True,
                ).data,
            }
        )

    @action(detail=False, methods=["post"])
    def reanalyse(self, request):
        """Re-run provider & account identity matching across all repositories."""
        from apps.sync.tasks import run_github_deployment_discovery_analysis, _broadcast_stats_update

        result = run_github_deployment_discovery_analysis()
        _broadcast_stats_update()
        return Response(result, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        """User confirms a discovered deployment clue via Review Discovery."""
        obj = self.get_object()
        obj.user_review_status = "confirmed"
        obj.reviewed_at = timezone.now()
        if obj.status == DeploymentDiscoveryStatus.NEEDS_REVIEW:
            if obj.connection_required:
                obj.status = DeploymentDiscoveryStatus.ACCOUNT_CONNECTION_REQUIRED
            elif obj.is_account_connected and obj.matched_deployment:
                obj.status = DeploymentDiscoveryStatus.DEPLOYMENT_VERIFIED
            else:
                obj.status = DeploymentDiscoveryStatus.DEPLOYMENT_DETECTED_UNVERIFIED
        obj.save(update_fields=["user_review_status", "reviewed_at", "status", "updated_at"])

        AuditLog.objects.create(
            user=request.user,
            event_type=AuditLog.EventType.DEPLOYMENT_DISCOVERED,
            description=f"Confirmed discovery {obj.repository.full_name} [{obj.provider}]",
            metadata={"discovery_id": obj.id, "status": obj.status},
        )
        return Response(GitHubDeploymentDiscoverySerializer(obj).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        """User dismisses a false-positive deployment clue via Review Discovery."""
        obj = self.get_object()
        obj.user_review_status = "rejected"
        obj.reviewed_at = timezone.now()
        obj.status = DeploymentDiscoveryStatus.NO_DEPLOYMENT_EVIDENCE
        obj.connection_required = False
        obj.save(
            update_fields=[
                "user_review_status",
                "reviewed_at",
                "status",
                "connection_required",
                "updated_at",
            ]
        )

        # Recompute repository best status from remaining non-rejected discoveries
        repo = obj.repository
        remaining = list(repo.deployment_discoveries.exclude(user_review_status="rejected"))
        from apps.github_integration.discovery import STATUS_PRIORITY

        best = DeploymentDiscoveryStatus.NO_DEPLOYMENT_EVIDENCE
        for item in remaining:
            if STATUS_PRIORITY.get(item.status, 0) > STATUS_PRIORITY.get(best, 0):
                best = item.status
        repo.deployment_discovery_status = best
        repo.save(update_fields=["deployment_discovery_status", "updated_at"])

        return Response(GitHubDeploymentDiscoverySerializer(obj).data)
