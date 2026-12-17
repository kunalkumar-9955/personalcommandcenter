"""
Part B: Inventory Management, Technical Classification Override,
and AI Automation Exclusion endpoints mixed into ProjectViewSet.
"""

from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.agent.models import AgentTask, AgentTaskStatus
from apps.core.models import AuditLog
from apps.projects.classifier import classify_project
from apps.projects.models import NON_TECHNICAL_CLASSIFICATIONS, TechnicalClassification
from apps.projects.serializers import ProjectDetailSerializer


class ProjectInventoryMixin:
    """Custom actions for project classification, inventory removal/restore, and AI exclusion."""

    @action(detail=True, methods=["post"], url_path="classify")
    def classify(self, request, pk=None):
        """Manually override or re-run automatic technical classification."""
        project = self.get_object()
        if request.data.get("auto") is True:
            result = classify_project(project, force=True)
            project.classification_is_manual = False
            project.save(update_fields=["classification_is_manual", "updated_at"])
            AuditLog.objects.create(
                user=request.user,
                event_type=AuditLog.EventType.PROJECT_CLASSIFIED,
                description=f"Auto-reclassified project '{project.friendly_name}' as {result['classification']}",
                metadata=result,
            )
            return Response(ProjectDetailSerializer(project).data, status=status.HTTP_200_OK)

        chosen = (request.data.get("technical_classification") or "").strip()
        valid_values = {c.value for c in TechnicalClassification}
        if chosen not in valid_values:
            return Response(
                {
                    "error": f"Invalid classification '{chosen}'.",
                    "valid_choices": sorted(valid_values),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        reason = (
            request.data.get("reason")
            or f"Manually classified as {TechnicalClassification(chosen).label} by user."
        )
        is_technical = (
            chosen not in NON_TECHNICAL_CLASSIFICATIONS
            and chosen != TechnicalClassification.NEEDS_REVIEW
        )
        project.technical_classification = chosen
        project.is_technical = is_technical
        project.classification_is_manual = True
        project.classification_confidence = 1.0
        project.classification_reason = reason
        project.save(
            update_fields=[
                "technical_classification",
                "is_technical",
                "classification_is_manual",
                "classification_confidence",
                "classification_reason",
                "updated_at",
            ]
        )

        AuditLog.objects.create(
            user=request.user,
            event_type=AuditLog.EventType.PROJECT_CLASSIFIED,
            description=f"Manually classified '{project.friendly_name}' as {chosen}",
            metadata={
                "project_id": str(project.id),
                "classification": chosen,
                "is_technical": is_technical,
            },
        )
        return Response(ProjectDetailSerializer(project).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="remove-from-inventory")
    def remove_from_inventory(self, request, pk=None):
        """
        Safely remove a project from the active Command Center inventory.
        Never deletes local folders, GitHub repositories, Vercel deployments, or provider accounts.
        """
        project = self.get_object()
        reason = (request.data.get("reason") or "").strip()
        now = timezone.now()

        project.is_removed_from_inventory = True
        project.removed_at = now
        project.removal_reason = reason
        project.save(
            update_fields=[
                "is_removed_from_inventory",
                "removed_at",
                "removal_reason",
                "updated_at",
            ]
        )

        AuditLog.objects.create(
            user=request.user,
            event_type=AuditLog.EventType.PROJECT_REMOVED_FROM_INVENTORY,
            description=f"Removed '{project.friendly_name}' from Project Command Center inventory",
            metadata={"project_id": str(project.id), "reason": reason},
        )
        from apps.sync.tasks import _broadcast_stats_update
        _broadcast_stats_update()
        return Response(
            {
                "message": (
                    f"'{project.friendly_name}' has been removed from Project Command Center inventory. "
                    "Local folders, GitHub repositories, Vercel deployments, and provider accounts were not touched."
                ),
                "project": ProjectDetailSerializer(project).data,
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="restore-to-inventory")
    def restore_to_inventory(self, request, pk=None):
        """
        Restore a removed project back to the active inventory without auto-deploying.
        """
        project = ProjectDetailSerializer.Meta.model.objects.filter(
            Q(owner=request.user) | Q(owner__isnull=True),
            pk=pk,
        ).first()
        if not project:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)

        project.is_removed_from_inventory = False
        project.removed_at = None
        project.removal_reason = ""
        project.save(
            update_fields=[
                "is_removed_from_inventory",
                "removed_at",
                "removal_reason",
                "updated_at",
            ]
        )
        project.recompute_status()

        AuditLog.objects.create(
            user=request.user,
            event_type=AuditLog.EventType.PROJECT_RESTORED_TO_INVENTORY,
            description=f"Restored '{project.friendly_name}' to Project Command Center inventory",
            metadata={"project_id": str(project.id)},
        )
        from apps.sync.tasks import _broadcast_stats_update
        _broadcast_stats_update()
        return Response(
            {
                "message": f"'{project.friendly_name}' restored to active inventory.",
                "project": ProjectDetailSerializer(project).data,
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="exclude-automation")
    def exclude_automation(self, request, pk=None):
        """
        Exclude a project from AI Deployment Automation while keeping it visible in Inventory.
        """
        project = self.get_object()
        now = timezone.now()
        project.is_automation_excluded = True
        project.automation_excluded_at = now
        project.save(
            update_fields=["is_automation_excluded", "automation_excluded_at", "updated_at"]
        )

        # Sync existing agent tasks on this project
        AgentTask.objects.filter(project=project).exclude(
            status=AgentTaskStatus.COMPLETED
        ).update(
            is_excluded=True,
            excluded_at=now,
            status=AgentTaskStatus.CANCELLED,
        )

        AuditLog.objects.create(
            user=request.user,
            event_type=AuditLog.EventType.AUTOMATION_EXCLUDED,
            description=f"Excluded '{project.friendly_name}' from AI automation",
            metadata={"project_id": str(project.id)},
        )
        return Response(ProjectDetailSerializer(project).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="include-automation")
    def include_automation(self, request, pk=None):
        """
        Re-include a project in AI Deployment Automation (does NOT auto-deploy).
        """
        project = self.get_object()
        project.is_automation_excluded = False
        project.automation_excluded_at = None
        project.save(
            update_fields=["is_automation_excluded", "automation_excluded_at", "updated_at"]
        )

        for task in AgentTask.objects.filter(project=project, is_excluded=True):
            task.is_excluded = False
            task.excluded_at = None
            if task.status == AgentTaskStatus.CANCELLED:
                task.status = AgentTaskStatus.PENDING_APPROVAL
            task.save(update_fields=["is_excluded", "excluded_at", "status", "updated_at"])

        AuditLog.objects.create(
            user=request.user,
            event_type=AuditLog.EventType.AUTOMATION_INCLUDED,
            description=f"Re-included '{project.friendly_name}' in AI automation",
            metadata={"project_id": str(project.id)},
        )
        return Response(ProjectDetailSerializer(project).data, status=status.HTTP_200_OK)
