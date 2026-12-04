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
from apps.sync.tasks import sync_single_project

logger = logging.getLogger(__name__)


class ProjectViewSet(viewsets.ModelViewSet):
    """
    CRUD + sync operations for projects.
    """

    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["status", "is_archived", "project_type"]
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
            )
        )

        # Filter by is_archived unless explicitly requested
        archived = self.request.query_params.get("archived")
        if archived == "true":
            qs = qs.filter(is_archived=True)
        elif archived == "false":
            qs = qs.filter(is_archived=False)
        else:
            # Default: exclude archived unless status=archived
            status_param = self.request.query_params.get("status")
            if status_param != "archived":
                qs = qs.filter(is_archived=False)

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
        Return dashboard statistics — all values calculated dynamically.
        """
        from apps.deployments.models import Deployment, DeploymentProvider
        from apps.projects.models import ProjectLocalSource

        base_qs = Project.objects.filter(is_archived=False)
        all_qs = Project.objects.all()

        desktop_ids = set(
            ProjectLocalSource.objects.filter(location_source="desktop", is_accessible=True)
            .values_list("project_id", flat=True)
        )
        e_drive_ids = set(
            ProjectLocalSource.objects.filter(location_source="e_drive", is_accessible=True)
            .values_list("project_id", flat=True)
        )

        data = {
            "total": base_qs.count(),
            "local_only": base_qs.filter(status=ProjectStatus.LOCAL_ONLY).count(),
            "github_only": base_qs.filter(status=ProjectStatus.GITHUB_ONLY).count(),
            "github_deployed": base_qs.filter(status=ProjectStatus.GITHUB_DEPLOYED).count(),
            "needs_review": base_qs.filter(status=ProjectStatus.NEEDS_REVIEW).count(),
            "archived": all_qs.filter(is_archived=True).count(),
            "desktop_projects": base_qs.filter(id__in=desktop_ids).count(),
            "e_drive_projects": base_qs.filter(id__in=e_drive_ids).count(),
            "vercel_deployments": Deployment.objects.filter(
                provider="vercel", is_active=True, status__in=["ready", "active", "live"]
            ).count(),
            "netlify_deployments": Deployment.objects.filter(
                provider="netlify", is_active=True, status__in=["ready", "active", "live"]
            ).count(),
            "render_deployments": Deployment.objects.filter(
                provider="render", is_active=True, status__in=["ready", "active", "live"]
            ).count(),
        }

        serializer = DashboardStatsSerializer(data)
        return Response(serializer.data)

    @action(detail=True, methods=["post"])
    def sync(self, request, pk=None):
        """Trigger a manual sync for a single project."""
        project = self.get_object()
        task = sync_single_project.delay(str(project.id))
        return Response(
            {"message": "Sync started", "task_id": task.id},
            status=status.HTTP_202_ACCEPTED,
        )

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
        base_qs = Project.objects.filter(is_archived=False)
        return Response(
            {
                "local_only": base_qs.filter(status=ProjectStatus.LOCAL_ONLY).count(),
                "github_only": base_qs.filter(status=ProjectStatus.GITHUB_ONLY).count(),
                "needs_review": base_qs.filter(status=ProjectStatus.NEEDS_REVIEW).count(),
            }
        )


class ProjectTagViewSet(viewsets.ModelViewSet):
    queryset = ProjectTag.objects.all()
    serializer_class = ProjectTagSerializer
    permission_classes = [IsAuthenticated]
