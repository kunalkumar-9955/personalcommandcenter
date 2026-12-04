"""
AI-Powered GitHub Push & Automatic Deployment Agent models.
"""

import uuid
import hashlib
import json
from django.db import models
from django.contrib.auth.models import User
from apps.core.models import TimeStampedModel
from apps.projects.models import Project


class AgentTaskType(models.TextChoices):
    FULL_PIPELINE = "full_pipeline", "GitHub Push + Deploy"
    GITHUB_PUSH = "github_push", "GitHub Push Only"
    DEPLOY_ONLY = "deploy_only", "Deploy Only"
    ANALYSIS = "analysis", "Architecture Analysis"


class AgentTaskStatus(models.TextChoices):
    DRAFT = "draft", "Draft Plan"
    PENDING_APPROVAL = "pending_approval", "Waiting for Approval"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    EXECUTING = "executing", "Currently Executing"
    COMPLETED = "completed", "Completed & Verified"
    FAILED = "failed", "Failed"
    BLOCKED = "blocked", "Blocked (Security / Ambiguity)"
    CANCELLED = "cancelled", "Cancelled"


class AgentTask(TimeStampedModel):
    """
    Tracks an automated action plan for a project:
    Analysis -> Plan Preparation -> User Approval -> Safe Execution -> Live Verification.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="agent_tasks",
    )
    user = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="agent_tasks",
    )

    task_type = models.CharField(
        max_length=30,
        choices=AgentTaskType.choices,
        default=AgentTaskType.FULL_PIPELINE,
        db_index=True,
    )
    status = models.CharField(
        max_length=30,
        choices=AgentTaskStatus.choices,
        default=AgentTaskStatus.DRAFT,
        db_index=True,
    )

    # Structured Analysis & Plan Components
    project_architecture = models.JSONField(
        default=dict,
        blank=True,
        help_text="Detected tech stack, framework, commands, env var keys, web deployability",
    )
    git_plan = models.JSONField(
        default=dict,
        blank=True,
        help_text="Target repository name, visibility, branch, uncommitted status, secrets scan",
    )
    deployment_plan = models.JSONField(
        default=dict,
        blank=True,
        help_text="Target provider, account ID, service configuration, operations",
    )

    # Deterministic hash of the plan to ensure approval matches the executed actions
    plan_hash = models.CharField(max_length=64, blank=True)

    # Real-time execution logs: list of {"timestamp": ..., "step": ..., "level": ..., "message": ...}
    execution_logs = models.JSONField(default=list, blank=True)

    # 9-Point Phase 2 Deployment Checklist
    checklist = models.JSONField(
        default=dict,
        blank=True,
        help_text="9-point deployment checklist with real-time item statuses",
    )
    deployment_status = models.CharField(
        max_length=30,
        blank=True,
        default="",
        db_index=True,
        help_text="fully_deployed, partially_deployed, blocked, failed, needs_review",
    )

    # Final execution & verification results
    result_details = models.JSONField(
        default=dict,
        blank=True,
        help_text="Live URL, GitHub repo URL, HTTP verification status, etc.",
    )
    error_message = models.TextField(blank=True)
    rejection_reason = models.TextField(blank=True)

    # Permanent Cancellation & Exclusion
    is_excluded = models.BooleanField(
        default=False,
        db_index=True,
        help_text="Permanently excluded from AI automation until restored by user",
    )
    excluded_at = models.DateTimeField(null=True, blank=True)

    # Stage Timestamps
    approved_at = models.DateTimeField(null=True, blank=True)
    executed_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["task_type"]),
            models.Index(fields=["project", "status"]),
        ]

    def __str__(self):
        return f"AgentTask({self.project.friendly_name} [{self.task_type}] -> {self.status})"

    def calculate_plan_hash(self) -> str:
        """Generate a SHA-256 fingerprint of the current proposed plan."""
        canonical_data = {
            "project_id": str(self.project_id),
            "task_type": self.task_type,
            "architecture": self.project_architecture,
            "git_plan": self.git_plan,
            "deployment_plan": self.deployment_plan,
        }
        raw_json = json.dumps(canonical_data, sort_keys=True, default=str)
        return hashlib.sha256(raw_json.encode("utf-8")).hexdigest()

    def append_log(self, step: str, message: str, level: str = "info"):
        """Add an execution log entry."""
        from django.utils import timezone
        logs = list(self.execution_logs or [])
        logs.append({
            "timestamp": timezone.now().isoformat(),
            "step": step,
            "level": level,
            "message": message,
        })
        self.execution_logs = logs
        self.save(update_fields=["execution_logs", "updated_at"])

    def init_checklist(self):
        """Initialize the 9-point checklist with default statuses based on task plan."""
        arch = self.project_architecture or {}
        git = self.git_plan or {}
        deploy = self.deployment_plan or {}
        db = arch.get("database_details") or {}
        is_multi = arch.get("is_multi_service") or deploy.get("is_multi_service")
        has_fe = bool(arch.get("frontend_service") or arch.get("is_deployable_web"))
        has_be = bool(arch.get("backend_service") or arch.get("framework_category") == "backend")
        needs_db = bool(db.get("has_database", False) or arch.get("database_required", False))
        has_repo = self.project.github_repositories.filter(is_active=True).exists()
        has_dep = self.project.deployments.filter(is_active=True).exists()
        active_dep = self.project.deployments.filter(is_active=True).first()

        self.checklist = {
            "project_architecture": {
                "title": "Project architecture detected",
                "status": "passed" if arch else "pending",
                "message": f"{arch.get('framework', 'Generic')} ({arch.get('project_type', 'Application')})" if arch else "",
            },
            "github_repository": {
                "title": "GitHub repository created / mapped",
                "status": "passed" if (has_repo or git.get("is_synced_with_github")) else "pending",
                "message": git.get("target_repo_name", ""),
            },
            "code_pushed": {
                "title": "Code safely pushed",
                "status": "passed" if (has_repo or git.get("is_synced_with_github")) else "pending",
                "message": f"Branch: {git.get('current_branch', 'main')}",
            },
            "database_connected": {
                "title": "Database identified and connected",
                "status": "passed" if (has_dep and needs_db) else ("pending" if needs_db else "not_required"),
                "message": f"{db.get('technology', 'None')} ({db.get('connection_type', 'none')})" if needs_db else "No database required",
            },
            "env_vars_configured": {
                "title": "Environment variables configured",
                "status": "passed" if has_dep else ("not_required" if len(arch.get('env_inventory', [])) == 0 else "pending"),
                "message": f"{len(arch.get('env_inventory', []))} variable(s) detected",
            },
            "backend_deployed": {
                "title": "Backend deployed and verified",
                "status": "passed" if (has_dep and active_dep and active_dep.deployment_type == "backend") else ("pending" if has_be else "not_required"),
                "message": f"Provider: {deploy.get('backend_service', {}).get('provider', deploy.get('provider'))}" if has_be else "No separate backend",
            },
            "frontend_backend_connected": {
                "title": "Frontend connected to backend",
                "status": "passed" if (has_dep and has_fe and has_be) else ("pending" if (has_fe and has_be) else "not_required"),
                "message": "CORS & API base URL cross-binding" if (has_fe and has_be) else "Not applicable",
            },
            "frontend_deployed": {
                "title": "Frontend deployed and verified",
                "status": "passed" if (has_dep and active_dep and active_dep.deployment_type != "backend") else ("pending" if has_fe else "not_required"),
                "message": active_dep.production_url if (has_dep and active_dep and active_dep.deployment_type != "backend") else (f"Provider: {deploy.get('frontend_service', {}).get('provider', deploy.get('provider'))}" if has_fe else "No frontend service"),
            },
            "live_app_tested": {
                "title": "Live application tested",
                "status": "passed" if has_dep else "pending",
                "message": f"Live verified at {active_dep.production_url}" if (has_dep and active_dep) else "Awaiting live HTTP & API verification",
            },
        }
        self.deployment_status = self.recompute_checklist_status()

    def update_checklist_item(self, key: str, status: str, message: str = ""):
        """Update a specific checklist item and recompute final deployment status."""
        cl = dict(self.checklist or {})
        if key not in cl:
            cl[key] = {"title": key.replace("_", " ").title(), "status": status, "message": message}
        else:
            cl[key]["status"] = status
            if message:
                cl[key]["message"] = message
        self.checklist = cl
        self.deployment_status = self.recompute_checklist_status()
        self.save(update_fields=["checklist", "deployment_status", "updated_at"])

    def recompute_checklist_status(self) -> str:
        """Compute overall status from checklist."""
        if self.status == AgentTaskStatus.BLOCKED:
            return "blocked"
        if not self.checklist:
            return "needs_review"
        statuses = [item.get("status", "pending") for item in self.checklist.values()]
        if any(s == "blocked" for s in statuses):
            return "blocked"
        if any(s == "failed" for s in statuses):
            return "failed"
        if any(s == "waiting_approval" for s in statuses):
            return "needs_review"
        applicable = [s for s in statuses if s != "not_required"]
        if applicable and all(s == "passed" for s in applicable):
            return "fully_deployed"
        if any(s == "passed" for s in applicable):
            return "partially_deployed"
        return "needs_review"
