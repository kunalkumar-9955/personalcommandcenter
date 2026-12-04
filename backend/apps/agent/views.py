"""
REST API views for AI Deployment Agent.
"""

import logging
import threading
from django.utils import timezone
from django.db.models import Q
from rest_framework import viewsets, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import action

from apps.projects.models import Project, ProjectStatus
from apps.github_integration.models import GitHubUserIntegration
from .models import AgentTask, AgentTaskStatus, AgentTaskType
from .serializers import AgentTaskSerializer, AgentTaskListSerializer
from .tasks import analyze_single_project_async, analyze_all_projects_async, execute_agent_task_async
from .analyzer import ProjectAnalyzer

logger = logging.getLogger(__name__)


class AgentOverviewView(APIView):
    """
    Returns summary statistics for the AI Agent dashboard.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Recover stale executing tasks whose threads died on restart
        active_thread_names = {t.name for t in threading.enumerate()}
        for et in AgentTask.objects.filter(status=AgentTaskStatus.EXECUTING):
            expected_thread = f"agent-exec-{str(et.id)[:8]}"
            if expected_thread not in active_thread_names:
                et.status = AgentTaskStatus.FAILED
                et.error_message = "Execution was interrupted by server restart. Click 'Retry' to re-run safely."
                et.append_log("recovery", "Process was interrupted by server restart; marked for safe retry.", "warning")
                et.save(update_fields=["status", "error_message", "execution_logs", "updated_at"])

        base_projects = Project.objects.filter(is_archived=False)

        total_projects = base_projects.count()
        missing_github = base_projects.filter(status=ProjectStatus.LOCAL_ONLY).count()
        missing_deployment = base_projects.filter(status=ProjectStatus.GITHUB_ONLY).count()

        waiting_approval = AgentTask.objects.filter(status=AgentTaskStatus.PENDING_APPROVAL).count()
        currently_executing = AgentTask.objects.filter(status=AgentTaskStatus.EXECUTING).count()
        completed = AgentTask.objects.filter(status=AgentTaskStatus.COMPLETED).count()
        failed = AgentTask.objects.filter(status=AgentTaskStatus.FAILED).count()
        blocked = AgentTask.objects.filter(status=AgentTaskStatus.BLOCKED).count()

        ready_for_push = AgentTask.objects.filter(
            Q(status=AgentTaskStatus.PENDING_APPROVAL) | Q(status=AgentTaskStatus.DRAFT),
            git_plan__operations__contains=["push_main"],
        ).exclude(status=AgentTaskStatus.BLOCKED).count()

        ready_for_deploy = AgentTask.objects.filter(
            Q(status=AgentTaskStatus.PENDING_APPROVAL) | Q(status=AgentTaskStatus.DRAFT),
            deployment_plan__operations__contains=["trigger_deployment"],
        ).exclude(status=AgentTaskStatus.BLOCKED).count()

        return Response({
            "total_projects": total_projects,
            "missing_github": missing_github,
            "missing_deployment": missing_deployment,
            "ready_for_push": ready_for_push,
            "ready_for_deploy": ready_for_deploy,
            "waiting_approval": waiting_approval,
            "currently_executing": currently_executing,
            "completed": completed,
            "failed": failed,
            "blocked": blocked,
        })


class AgentTaskViewSet(viewsets.ModelViewSet):
    """
    Manages AI Agent analysis plans, approval reviews, and execution lifecycle.
    """

    permission_classes = [IsAuthenticated]
    queryset = AgentTask.objects.select_related("project").order_by("-updated_at")
    pagination_class = None  # Return plain arrays — frontend handles all filtering

    def get_serializer_class(self):
        if self.action == "list":
            return AgentTaskListSerializer
        return AgentTaskSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        status_param = self.request.query_params.get("status")
        task_type = self.request.query_params.get("task_type")
        search = self.request.query_params.get("search")
        include_excluded = self.request.query_params.get("include_excluded") == "true"

        if status_param in ["cancelled", "excluded"]:
            qs = qs.filter(Q(status=AgentTaskStatus.CANCELLED) | Q(is_excluded=True))
        else:
            if not include_excluded:
                qs = qs.filter(is_excluded=False).exclude(status=AgentTaskStatus.CANCELLED)
            if status_param and status_param != "all":
                qs = qs.filter(status=status_param)
        if task_type and task_type != "all":
            qs = qs.filter(task_type=task_type)
        if search:
            qs = qs.filter(
                Q(project__friendly_name__icontains=search)
                | Q(git_plan__target_repo_name__icontains=search)
                | Q(deployment_plan__provider__icontains=search)
            )
        return qs

    @action(detail=False, methods=["post"], url_path="analyze")
    def analyze(self, request):
        """Trigger analysis for a single project or all projects."""
        project_id = request.data.get("project_id")
        analyze_all = request.data.get("all", False)

        if analyze_all:
            analyze_all_projects_async(request.user.id)
            return Response(
                {"message": "Analysis started in background for all projects.", "mode": "batch"},
                status=status.HTTP_202_ACCEPTED,
            )

        if not project_id:
            return Response(
                {"error": "Either 'project_id' or 'all: true' is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            project = Project.objects.get(id=project_id)
        except Project.DoesNotExist:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)

        analyzer = ProjectAnalyzer(project, request.user)
        task = analyzer.run_full_analysis()
        serializer = AgentTaskSerializer(task)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request, pk=None):
        """Approve proposed plan and trigger asynchronous execution."""
        task = self.get_object()

        # Check for critical security blockers
        secrets = task.git_plan.get("secrets_detected", []) if task.git_plan else []
        critical_secrets = [s for s in secrets if s.get("severity") == "critical"]
        if critical_secrets:
            return Response(
                {
                    "error": "Cannot approve task with critical security issues detected. Please fix sensitive files before proceeding.",
                    "secrets": critical_secrets,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if task.status == AgentTaskStatus.EXECUTING:
            return Response(
                {"error": "Task is already executing."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        task.status = AgentTaskStatus.APPROVED
        task.approved_at = timezone.now()
        task.user = request.user
        task.save(update_fields=["status", "approved_at", "user", "updated_at"])

        # Trigger execution in background
        execute_agent_task_async(str(task.id))

        serializer = AgentTaskSerializer(task)
        return Response(
            {"message": "Plan approved. Automated execution has been queued.", "task": serializer.data},
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request, pk=None):
        """Reject proposed plan with an optional reason."""
        task = self.get_object()
        reason = request.data.get("reason", "Rejected by user")

        task.status = AgentTaskStatus.REJECTED
        task.rejection_reason = reason
        task.save(update_fields=["status", "rejection_reason", "updated_at"])

        serializer = AgentTaskSerializer(task)
        return Response(
            {"message": "Plan rejected.", "task": serializer.data},
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="retry")
    def retry(self, request, pk=None):
        """Re-analyze and retry execution for a failed or rejected task."""
        task = self.get_object()
        analyzer = ProjectAnalyzer(task.project, request.user)
        refreshed_task = analyzer.run_full_analysis()

        # If not blocked, trigger execution immediately
        secrets = refreshed_task.git_plan.get("secrets_detected", []) if refreshed_task.git_plan else []
        critical_secrets = [s for s in secrets if s.get("severity") == "critical"]

        if not critical_secrets and refreshed_task.status != AgentTaskStatus.COMPLETED:
            refreshed_task.status = AgentTaskStatus.APPROVED
            refreshed_task.approved_at = timezone.now()
            refreshed_task.save(update_fields=["status", "approved_at", "updated_at"])
            execute_agent_task_async(str(refreshed_task.id))

        serializer = AgentTaskSerializer(refreshed_task)
        return Response(
            {"message": "Task re-analyzed and queued for execution.", "task": serializer.data},
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        """Cancel an executing or pending task and permanently exclude it from agent automation."""
        task = self.get_object()
        task.status = AgentTaskStatus.CANCELLED
        task.is_excluded = True
        task.excluded_at = timezone.now()
        task.append_log("cancel", "Project was cancelled and permanently excluded from automation by user.", "warning")
        task.save(update_fields=["status", "is_excluded", "excluded_at", "execution_logs", "updated_at"])

        serializer = AgentTaskSerializer(task)
        return Response(
            {"message": "Task cancelled and permanently excluded from automation queue.", "task": serializer.data},
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="restore")
    def restore(self, request, pk=None):
        """Restore a previously cancelled or excluded project back into the active AI Agent queue."""
        task = self.get_object()
        task.is_excluded = False
        task.excluded_at = None
        task.status = AgentTaskStatus.PENDING_APPROVAL
        task.append_log("restore", "Project was restored to active automation queue by user.", "info")
        task.save(update_fields=["is_excluded", "excluded_at", "status", "execution_logs", "updated_at"])

        # Re-run fresh analysis
        analyzer = ProjectAnalyzer(task.project, request.user)
        refreshed_task = analyzer.run_full_analysis()
        refreshed_task.is_excluded = False
        refreshed_task.save(update_fields=["is_excluded", "updated_at"])

        serializer = AgentTaskSerializer(refreshed_task)
        return Response(
            {"message": "Project restored and re-analyzed for active automation.", "task": serializer.data},
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="set-env-vars")
    def set_env_vars(self, request, pk=None):
        """
        Securely supply or update environment variables for an agent task before execution.
        Saves values into task.deployment_plan['custom_env_vars'] without exposing secrets in logs.
        """
        task = self.get_object()
        env_vars = request.data.get("env_vars", {})
        if not isinstance(env_vars, dict):
            return Response({"error": "env_vars must be a key-value dictionary."}, status=status.HTTP_400_BAD_REQUEST)

        deployment_plan = dict(task.deployment_plan or {})
        custom_env = dict(deployment_plan.get("custom_env_vars") or {})
        custom_env.update(env_vars)
        deployment_plan["custom_env_vars"] = custom_env

        # Also update env_inventory in architecture to mark them as provided with masked preview
        arch = dict(task.architecture or {})
        inventory = list(arch.get("env_inventory") or [])
        for item in inventory:
            k = item.get("key")
            if k in env_vars:
                item["has_local_value"] = True
                val = str(env_vars[k])
                item["masked_value"] = f"{val[:2]}...{val[-2:]}" if len(val) > 4 else "***"
        arch["env_inventory"] = inventory

        task.architecture = arch
        task.deployment_plan = deployment_plan
        task.save(update_fields=["architecture", "deployment_plan", "updated_at"])

        serializer = AgentTaskSerializer(task)
        return Response(
            {"message": f"Updated {len(env_vars)} environment variable(s) successfully.", "task": serializer.data},
            status=status.HTTP_200_OK,
        )

    @action(detail=False, methods=["get"], url_path="by-project")
    def by_project(self, request):
        """Return the latest AI Agent task for a specific project, if any."""
        project_id = request.query_params.get("project_id")
        if not project_id:
            return Response({"error": "project_id query parameter is required."}, status=status.HTTP_400_BAD_REQUEST)

        task = AgentTask.objects.filter(project_id=project_id).select_related("project").first()
        if not task:
            return Response({"task": None}, status=status.HTTP_200_OK)

        return Response({"task": AgentTaskSerializer(task).data}, status=status.HTTP_200_OK)

    @action(detail=False, methods=["post"], url_path="one-click")
    def one_click(self, request):
        """
        One-click analyze, security-check, approve, and execute push/deploy for a single project.
        Accepts: {"project_id": "<uuid>", "mode": "full_pipeline" | "github_push" | "deploy_only"}
        """
        project_id = request.data.get("project_id")
        mode = request.data.get("mode", AgentTaskType.FULL_PIPELINE)

        if not project_id:
            return Response({"error": "project_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        if mode not in [AgentTaskType.FULL_PIPELINE, AgentTaskType.GITHUB_PUSH, AgentTaskType.DEPLOY_ONLY]:
            return Response({"error": f"Invalid mode: {mode}"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            project = Project.objects.get(id=project_id)
        except Project.DoesNotExist:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)

        existing_task = AgentTask.objects.filter(project=project).first()
        if existing_task:
            if existing_task.status == AgentTaskStatus.EXECUTING:
                return Response(
                    {
                        "message": "Automation is already executing for this project.",
                        "task": AgentTaskSerializer(existing_task).data,
                    },
                    status=status.HTTP_200_OK,
                )
            # Explicit user action clears previous exclusion/completion so fresh analysis runs
            if existing_task.is_excluded or existing_task.status in [
                AgentTaskStatus.CANCELLED,
                AgentTaskStatus.COMPLETED,
                AgentTaskStatus.REJECTED,
            ]:
                existing_task.is_excluded = False
                existing_task.excluded_at = None
                existing_task.status = AgentTaskStatus.PENDING_APPROVAL
                existing_task.save(update_fields=["is_excluded", "excluded_at", "status", "updated_at"])

        analyzer = ProjectAnalyzer(project, request.user)
        task = analyzer.run_full_analysis()

        has_github = bool(
            project.github_repositories.filter(is_active=True).exists()
            or (task.git_plan or {}).get("is_synced_with_github")
        )
        effective_mode = mode
        if mode == AgentTaskType.DEPLOY_ONLY and not has_github:
            effective_mode = AgentTaskType.FULL_PIPELINE

        # Security check before any push
        secrets = (task.git_plan or {}).get("secrets_detected", [])
        critical_secrets = [s for s in secrets if s.get("severity") == "critical"]
        if critical_secrets and effective_mode in [AgentTaskType.GITHUB_PUSH, AgentTaskType.FULL_PIPELINE]:
            return Response(
                {
                    "error": f"Security guard blocked push: {critical_secrets[0].get('message')} in '{critical_secrets[0].get('file')}'.",
                    "blocked": True,
                    "secrets": critical_secrets,
                    "task": AgentTaskSerializer(task).data,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if effective_mode in [AgentTaskType.GITHUB_PUSH, AgentTaskType.FULL_PIPELINE]:
            if not GitHubUserIntegration.objects.filter(is_active=True).exists():
                return Response(
                    {"error": "No active GitHub connection found. Please connect GitHub in Settings."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        if effective_mode in [AgentTaskType.DEPLOY_ONLY, AgentTaskType.FULL_PIPELINE]:
            arch = task.project_architecture or {}
            deploy_plan = task.deployment_plan or {}
            if effective_mode == AgentTaskType.DEPLOY_ONLY:
                if not arch.get("is_deployable_web"):
                    return Response(
                        {"error": arch.get("deployability_reason") or "Project is not detected as a deployable web app."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if deploy_plan.get("provider", "none") == "none":
                    return Response(
                        {"error": "No active Vercel, Render, or Netlify account connected. Please connect one in Settings."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

        task.task_type = effective_mode
        task.error_message = ""
        task.status = AgentTaskStatus.APPROVED
        task.approved_at = timezone.now()
        task.user = request.user
        task.save(update_fields=["task_type", "error_message", "status", "approved_at", "user", "updated_at"])

        execute_agent_task_async(str(task.id))

        action_label = (
            "Push to GitHub"
            if effective_mode == AgentTaskType.GITHUB_PUSH
            else "Deployment"
            if effective_mode == AgentTaskType.DEPLOY_ONLY
            else "Push & Deploy"
        )
        return Response(
            {
                "message": f"{action_label} started for '{project.friendly_name}'.",
                "task": AgentTaskSerializer(task).data,
            },
            status=status.HTTP_200_OK,
        )
