"""
Views for the projects app.
"""

import logging
from django.utils import timezone
from django.db.models import Q, Count
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter

from .models import Project, ProjectStatus, ProjectTag
from .serializers import (
    ProjectListSerializer,
    ProjectDetailSerializer,
    ProjectCreateUpdateSerializer,
    DashboardStatsSerializer,
    ProjectTagSerializer,
)
from apps.sync.tasks import sync_single_project, calculate_inventory_metrics, _is_celery_broker_available

logger = logging.getLogger(__name__)


from .inventory_actions import ProjectInventoryMixin


class ProjectViewSet(ProjectInventoryMixin, viewsets.ModelViewSet):
    """
    CRUD + sync operations for projects.
    """

    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["is_archived", "project_type"]
    search_fields = [
        "friendly_name",
        "local_sources__local_path",
        "github_repositories__name",
        "github_repositories__owner",
        "deployments__production_url",
        "deployments__provider",
    ]
    ordering_fields = ["friendly_name", "created_at", "updated_at", "last_synced_at"]
    ordering = ["friendly_name"]

    def get_queryset(self):
        qs = (
            Project.objects.select_related()
            .prefetch_related(
                "local_sources",
                "github_repositories",
                "deployments",
                "tags",
                "repository_mappings",
                "agent_tasks",
            )
        )

        # Filter by inventory removal status (excluded from main views unless removed=true)
        removed_param = self.request.query_params.get("removed")
        if removed_param == "true":
            qs = qs.filter(is_removed_from_inventory=True)
        elif removed_param != "all":
            qs = qs.filter(is_removed_from_inventory=False)

        # Filter by is_archived unless explicitly requested
        archived = self.request.query_params.get("archived")
        status_param = self.request.query_params.get("status")
        excluded_param = self.request.query_params.get("excluded")
        technical_param = self.request.query_params.get("technical")
        classification_param = self.request.query_params.get("classification")

        if removed_param != "true":
            if archived == "true":
                qs = qs.filter(is_archived=True)
            elif archived == "false":
                qs = qs.filter(is_archived=False)
            elif status_param != "archived":
                qs = qs.filter(is_archived=False)

        if technical_param == "true":
            qs = qs.filter(is_technical=True)
        elif technical_param == "false":
            qs = qs.filter(is_technical=False)

        if classification_param:
            qs = qs.filter(technical_classification=classification_param)

        if excluded_param == "true" or status_param in ("excluded", "cancelled"):
            qs = qs.filter(
                Q(is_automation_excluded=True)
                | Q(agent_tasks__is_excluded=True)
                | Q(agent_tasks__status="cancelled")
            ).distinct()
        elif status_param == "deployed":
            qs = qs.filter(
                status__in=[
                    ProjectStatus.GITHUB_DEPLOYED,
                    ProjectStatus.FULLY_DEPLOYED,
                    ProjectStatus.DEPLOYED_ONLY,
                    ProjectStatus.PARTIALLY_DEPLOYED,
                ]
            )
        elif status_param == "not_deployed":
            qs = qs.filter(
                status__in=[
                    ProjectStatus.LOCAL_ONLY,
                    ProjectStatus.GITHUB_ONLY,
                    ProjectStatus.LOCAL_NOT_FOUND,
                ]
            )
        elif status_param == "github_deployed":
            qs = qs.filter(status__in=[ProjectStatus.GITHUB_DEPLOYED, ProjectStatus.FULLY_DEPLOYED])
        elif status_param and status_param != "archived":
            qs = qs.filter(status=status_param)

        source_filter = self.request.query_params.get("source")
        if source_filter == "local":
            qs = qs.filter(local_sources__isnull=False).distinct()
        elif source_filter == "github":
            qs = qs.filter(github_repositories__is_active=True).distinct()
        elif source_filter in ("vercel", "render", "netlify", "other"):
            qs = qs.filter(deployments__provider=source_filter, deployments__is_active=True).distinct()

        return qs

    def get_serializer_class(self):
        if self.action == "list":
            return ProjectListSerializer
        elif self.action in ["create", "update", "partial_update"]:
            return ProjectCreateUpdateSerializer
        return ProjectDetailSerializer

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    @action(detail=False, methods=["get"])
    def stats(self, request):
        """
        Return unified deduplicated dashboard statistics calculated dynamically.
        """
        serializer = DashboardStatsSerializer(calculate_inventory_metrics())
        return Response(serializer.data)

    @action(detail=True, methods=["post"])
    def sync(self, request, pk=None):
        """Trigger a manual sync for a single project."""
        project = self.get_object()
        if _is_celery_broker_available():
            task = sync_single_project.delay(str(project.id))
            return Response(
                {"message": "Sync started", "task_id": task.id},
                status=status.HTTP_202_ACCEPTED,
            )
        sync_single_project(str(project.id))
        return Response({"message": "Project synced", "mode": "direct"}, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):
        """Archive a project."""
        project = self.get_object()
        project.is_archived = True
        project.archived_at = timezone.now()
        project.status = ProjectStatus.ARCHIVED
        project.save()
        return Response({"status": "archived"})

    @action(detail=True, methods=["post"])
    def restore(self, request, pk=None):
        """Restore an archived project."""
        project = self.get_object()
        project.is_archived = False
        project.archived_at = None
        project.save()
        project.recompute_status()
        return Response({"status": "restored"})

    @action(detail=False, methods=["get"])
    def attention(self, request):
        """
        Return attention panel data showing projects that need action.
        """
        base_qs = Project.objects.filter(is_archived=False, is_removed_from_inventory=False)
        return Response(
            {
                "local_only": base_qs.filter(status=ProjectStatus.LOCAL_ONLY).count(),
                "github_only": base_qs.filter(status=ProjectStatus.GITHUB_ONLY).count(),
                "needs_review": base_qs.filter(status=ProjectStatus.NEEDS_REVIEW).count(),
                "local_not_found": base_qs.filter(status=ProjectStatus.LOCAL_NOT_FOUND).count(),
                "partially_deployed": base_qs.filter(status=ProjectStatus.PARTIALLY_DEPLOYED).count(),
            }
        )


class ProjectTagViewSet(viewsets.ModelViewSet):
    queryset = ProjectTag.objects.all()
    serializer_class = ProjectTagSerializer
    permission_classes = [IsAuthenticated]
