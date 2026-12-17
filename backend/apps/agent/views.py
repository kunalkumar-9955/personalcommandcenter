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
from .repair import AgentAutonomousRepairer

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

        base_projects = Project.objects.filter(is_archived=False, is_removed_from_inventory=False)

        total_projects = base_projects.count()
        missing_github = base_projects.filter(status=ProjectStatus.LOCAL_ONLY).count()
        missing_deployment = base_projects.filter(status=ProjectStatus.GITHUB_ONLY).count()

        waiting_approval = AgentTask.objects.filter(
            status=AgentTaskStatus.PENDING_APPROVAL,
            project__is_removed_from_inventory=False,
        ).count()
        currently_executing = AgentTask.objects.filter(
            status=AgentTaskStatus.EXECUTING,
            project__is_removed_from_inventory=False,
        ).count()
        completed = AgentTask.objects.filter(
            status=AgentTaskStatus.COMPLETED,
            project__is_removed_from_inventory=False,
        ).count()
        failed = AgentTask.objects.filter(
            status=AgentTaskStatus.FAILED,
            project__is_removed_from_inventory=False,
        ).count()
        blocked = AgentTask.objects.filter(
            status=AgentTaskStatus.BLOCKED,
            project__is_removed_from_inventory=False,
        ).count()
        repair_tasks = AgentTask.objects.filter(project__is_removed_from_inventory=False)
        fixable_errors = sum(
            len([
                error
                for error in ((task.result_details or {}).get("errors") or [])
                if error.get("fixable")
            ])
            for task in repair_tasks
        )
        approval_errors = sum(
            len([
                error
                for error in ((task.result_details or {}).get("errors") or [])
                if error.get("approval_required")
            ])
            for task in repair_tasks
        )
        repaired_projects = sum(
            1
            for task in repair_tasks
            if sum(
                1
                for error in ((task.result_details or {}).get("errors") or [])
                if error.get("status") == "fixed"
            ) > 0
        )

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
            "fixable_errors": fixable_errors,
            "approval_errors": approval_errors,
            "repaired_projects": repaired_projects,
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
        qs = super().get_queryset().filter(project__is_removed_from_inventory=False)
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

    @action(detail=True, methods=["post"], url_path="fix")
    def fix_project(self, request, pk=None):
        """Analyze and apply only safe, reversible fixes for one project."""
        task = self.get_object()
        if task.project.is_automation_excluded or task.project.is_removed_from_inventory:
            return Response(
                {"error": "This project is excluded from AI automation."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if task.status == AgentTaskStatus.EXECUTING:
            return Response({"error": "A repair is already executing."}, status=status.HTTP_400_BAD_REQUEST)

        task.status = AgentTaskStatus.EXECUTING
        task.executed_at = timezone.now()
        task.append_log("repair", "Starting autonomous error analysis and safe repair.", "info")
        task.save(update_fields=["status", "executed_at", "updated_at"])

        def _worker():
            repairer = AgentAutonomousRepairer(task)
            analysis = repairer.analyze_project_errors()
            if analysis.get("ok"):
                repairer.fix_detected_errors()
            current = AgentTask.objects.get(id=task.id)
            current.refresh_from_db()
            result = dict(current.result_details or {})
            errors = list(result.get("errors") or [])
            fixed = sum(1 for error in errors if error.get("status") == "fixed")
            verification = result.get("verification") or {}
            if verification and verification.get("ok") is False:
                current.status = AgentTaskStatus.FAILED
                current.error_message = "Repair verification failed. The repair checkpoint is available for rollback."
            elif fixed:
                current.status = AgentTaskStatus.COMPLETED
                current.error_message = ""
            elif any(error.get("approval_required") or not error.get("fixable") for error in errors):
                current.status = AgentTaskStatus.BLOCKED
                current.error_message = "One or more errors require manual intervention or approval."
            else:
                current.status = AgentTaskStatus.COMPLETED
            current.completed_at = timezone.now()
            current.save(update_fields=["status", "error_message", "completed_at", "updated_at"])

        thread = threading.Thread(
            target=_worker,
            daemon=True,
            name=f"agent-repair-{str(task.id)[:8]}",
        )
        thread.start()
        return Response(
            {"message": "Project repair started in the background.", "task": AgentTaskSerializer(task).data},
            status=status.HTTP_202_ACCEPTED,
        )

    @action(detail=False, methods=["post"], url_path="fix-all")
    def fix_all(self, request):
        """Analyze and repair all eligible projects while isolating project failures."""
        project_ids = list(
            Project.objects.filter(
                is_archived=False,
                is_removed_from_inventory=False,
                is_automation_excluded=False,
                is_technical=True,
            ).values_list("id", flat=True)
        )

        def _worker():
            for project_id in project_ids:
                try:
                    project = Project.objects.get(id=project_id)
                    analyzer = ProjectAnalyzer(project, request.user)
                    task = analyzer.run_full_analysis()
                    task.status = AgentTaskStatus.EXECUTING
                    task.save(update_fields=["status", "updated_at"])
                    repairer = AgentAutonomousRepairer(task)
                    repairer.analyze_project_errors()
                    repairer.fix_detected_errors()
                    task.refresh_from_db()
                    errors = list((task.result_details or {}).get("errors") or [])
                    verification = (task.result_details or {}).get("verification") or {}
                    if verification and verification.get("ok") is False:
                        task.status = AgentTaskStatus.FAILED
                        task.error_message = "Repair verification failed."
                    elif any(error.get("approval_required") or not error.get("fixable") for error in errors):
                        task.status = AgentTaskStatus.BLOCKED
                    else:
                        task.status = AgentTaskStatus.COMPLETED
                    task.completed_at = timezone.now()
                    task.save(update_fields=["status", "error_message", "completed_at", "updated_at"])
                except Exception as exc:
                    logger.exception("Fix-all failed for project %s", project_id)
                    task = AgentTask.objects.filter(project_id=project_id).order_by("-updated_at").first()
                    if task:
                        task.status = AgentTaskStatus.FAILED
                        task.error_message = str(exc)
                        task.save(update_fields=["status", "error_message", "updated_at"])

        threading.Thread(target=_worker, daemon=True, name="agent-repair-all").start()
        return Response(
            {"message": f"Safe repair started for {len(project_ids)} eligible project(s).", "project_count": len(project_ids)},
            status=status.HTTP_202_ACCEPTED,
        )

    @action(detail=True, methods=["post"], url_path="rollback")
    def rollback_project(self, request, pk=None):
        """Rollback only AI-generated file changes from the latest repair checkpoint."""
        task = self.get_object()
        repairer = AgentAutonomousRepairer(task)
        rollback = repairer.rollback_checkpoint()
        if not rollback["ok"]:
            return Response({"error": rollback["error"]}, status=status.HTTP_400_BAD_REQUEST)
        task.status = AgentTaskStatus.PENDING_APPROVAL
        task.error_message = "Repair rolled back. Re-analysis is recommended."
        task.save(update_fields=["status", "error_message", "updated_at"])
        return Response(
            {"message": "AI-generated repair changes rolled back.", "rollback": rollback, "task": AgentTaskSerializer(task).data},
            status=status.HTTP_200_OK,
        )

    @action(detail=False, methods=["get"], url_path="cloudflare-compatibility")
    def cloudflare_compatibility(self, request):
        projects = Project.objects.filter(
            is_archived=False,
            is_removed_from_inventory=False,
            is_automation_excluded=False,
            is_technical=True,
        ).order_by("friendly_name")
        results = []
        counts = {
            "total": 0,
            "compatible": 0,
            "changes": 0,
            "not_compatible": 0,
            "paid_required": 0,
            "needs_configuration": 0,
            "successful": 0,
            "failed": 0,
        }
        for project in projects:
            task = AgentTask.objects.filter(project=project).order_by("-updated_at").first()
            compatibility = (
                (task.deployment_plan or {}).get("cloudflare_compatibility")
                if task
                else None
            )
            if not compatibility:
                analyzer = ProjectAnalyzer(project, request.user)
                try:
                    task = analyzer.run_full_analysis()
                    compatibility = (task.deployment_plan or {}).get("cloudflare_compatibility") or {}
                except Exception as exc:
                    compatibility = {
                        "status": "NEEDS CONFIGURATION",
                        "reason": str(exc),
                        "missing_configuration": ["Project analysis could not complete"],
                    }
            status_name = compatibility.get("status", "NEEDS CONFIGURATION")
            counts["total"] += 1
            if status_name == "CLOUDFLARE FREE COMPATIBLE":
                counts["compatible"] += 1
            elif status_name == "COMPATIBLE WITH CHANGES":
                counts["changes"] += 1
            elif status_name == "NOT COMPATIBLE WITH CLOUDFLARE FREE":
                counts["not_compatible"] += 1
            elif status_name == "PAID SERVICE REQUIRED":
                counts["paid_required"] += 1
            else:
                counts["needs_configuration"] += 1
            if task and task.status == AgentTaskStatus.COMPLETED:
                counts["successful"] += 1
            if task and task.status in [AgentTaskStatus.FAILED, AgentTaskStatus.BLOCKED]:
                counts["failed"] += 1
            results.append({
                "project_id": str(project.id),
                "project_name": project.friendly_name,
                "frontend": compatibility.get("frontend", "Not documented"),
                "backend": compatibility.get("backend", "Not documented"),
                "database": compatibility.get("database", "Not documented"),
                "status": status_name,
                "estimated_resources": compatibility.get("estimated_resources", "Unknown"),
                "deployment_provider": project.deployments.filter(is_active=True).values_list("provider", flat=True).first(),
                "reason": compatibility.get("reason", "Not documented"),
                "required_changes": compatibility.get("required_changes", []),
                "alternative_provider": compatibility.get("alternative_provider"),
                "alternative_tier": compatibility.get("alternative_tier", "Unknown"),
            })
        return Response({"counts": counts, "projects": results})

    @action(detail=False, methods=["post"], url_path="deploy-eligible")
    def deploy_eligible(self, request):
        report = []
        projects = Project.objects.filter(
            is_archived=False,
            is_removed_from_inventory=False,
            is_automation_excluded=False,
            is_technical=True,
        )
        for project in projects:
            analyzer = ProjectAnalyzer(project, request.user)
            try:
                task = analyzer.run_full_analysis()
            except Exception as exc:
                report.append({
                    "project": project.friendly_name,
                    "status": "SKIPPED",
                    "reason": str(exc),
                })
                continue
            compatibility = (task.deployment_plan or {}).get("cloudflare_compatibility") or {}
            status_name = compatibility.get("status")
            if status_name != "CLOUDFLARE FREE COMPATIBLE":
                report.append({
                    "project": project.friendly_name,
                    "status": "SKIPPED",
                    "reason": compatibility.get("reason", status_name or "No compatibility result"),
                    "alternative_provider": compatibility.get("alternative_provider"),
                })
                continue
            report.append({
                "project": project.friendly_name,
                "status": "BLOCKED",
                "reason": "Cloudflare provider execution is not available in this application build. No provider fallback or paid resource was used.",
                "alternative_provider": "Configure a verified Cloudflare provider implementation and account.",
            })
        return Response({
            "default_provider": "cloudflare",
            "deployment_policy": "free_only",
            "report": report,
        })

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

        project = task.project
        if not project.is_automation_excluded:
            project.is_automation_excluded = True
            project.automation_excluded_at = timezone.now()
            project.save(update_fields=["is_automation_excluded", "automation_excluded_at", "updated_at"])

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

        project = task.project
        if project.is_automation_excluded:
            project.is_automation_excluded = False
            project.automation_excluded_at = None
            project.save(update_fields=["is_automation_excluded", "automation_excluded_at", "updated_at"])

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
        arch = dict(task.project_architecture or {})
        inventory = list(arch.get("env_inventory") or [])
        for item in inventory:
            k = item.get("key")
            if k in env_vars:
                item["has_local_value"] = True
                val = str(env_vars[k])
                item["masked_value"] = f"{val[:2]}...{val[-2:]}" if len(val) > 4 else "***"
        arch["env_inventory"] = inventory

        task.project_architecture = arch
        task.deployment_plan = deployment_plan
        task.save(update_fields=["project_architecture", "deployment_plan", "updated_at"])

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

        if project.is_automation_excluded or project.is_removed_from_inventory:
            return Response(
                {"error": "This project is excluded or removed and cannot be deployed."},
                status=status.HTTP_400_BAD_REQUEST,
            )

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
            if existing_task.is_excluded or existing_task.status == AgentTaskStatus.CANCELLED:
                return Response(
                    {"error": "This project was cancelled or excluded and cannot be deployed."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            # Explicit user action clears previous completed/rejected state so fresh analysis runs
            if existing_task.status in [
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

        if effective_mode in [AgentTaskType.DEPLOY_ONLY, AgentTaskType.FULL_PIPELINE]:
            compatibility = (task.deployment_plan or {}).get("cloudflare_compatibility") or {}
            compatibility_status = compatibility.get("status")
            if compatibility_status and compatibility_status != "CLOUDFLARE FREE COMPATIBLE":
                return Response(
                    {
                        "error": "CLOUDFLARE FREE DEPLOYMENT NOT SUPPORTED",
                        "compatibility": compatibility,
                        "blocked": True,
                        "task": AgentTaskSerializer(task).data,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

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
            from .analyzer import _select_preferred_provider_account

            arch = task.project_architecture or {}
            deploy_plan = dict(task.deployment_plan or {})
            if effective_mode == AgentTaskType.DEPLOY_ONLY:
                if not arch.get("is_deployable_web"):
                    return Response(
                        {"error": arch.get("deployability_reason") or "Project is not detected as a deployable web app."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if deploy_plan.get("provider", "none") == "none":
                    preferred_vc = _select_preferred_provider_account("vercel")
                    if preferred_vc:
                        deploy_plan["provider"] = "vercel"
                        deploy_plan["provider_account_id"] = str(preferred_vc.id)
                        deploy_plan["provider_account_label"] = preferred_vc.display_name
                        task.deployment_plan = deploy_plan
                        task.save(update_fields=["deployment_plan", "updated_at"])
                    else:
                        return Response(
                            {"error": "No active Vercel, Render, or Netlify account connected. Please connect one in Settings."},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                elif deploy_plan.get("provider") == "vercel":
                    # Ensure kunalkr42011@gmail.com Vercel account is selected when deploying
                    preferred_vc = _select_preferred_provider_account("vercel")
                    if preferred_vc:
                        deploy_plan["provider_account_id"] = str(preferred_vc.id)
                        deploy_plan["provider_account_label"] = preferred_vc.display_name
                        task.deployment_plan = deploy_plan
                        task.save(update_fields=["deployment_plan", "updated_at"])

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
