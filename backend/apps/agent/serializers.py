"""
Serializers for AI Agent views.
"""

from rest_framework import serializers
from apps.projects.models import Project
from .models import AgentTask, AgentTaskType, AgentTaskStatus


class AgentTaskSerializer(serializers.ModelSerializer):
    """Full detail serializer for an agent task."""

    project_name = serializers.CharField(source="project.friendly_name", read_only=True)
    local_path = serializers.SerializerMethodField()
    has_secrets = serializers.SerializerMethodField()
    live_url = serializers.SerializerMethodField()

    class Meta:
        model = AgentTask
        fields = [
            "id",
            "project_id",
            "project_name",
            "local_path",
            "task_type",
            "status",
            "project_architecture",
            "git_plan",
            "deployment_plan",
            "plan_hash",
            "execution_logs",
            "result_details",
            "error_message",
            "rejection_reason",
            "has_secrets",
            "live_url",
            "checklist",
            "deployment_status",
            "is_excluded",
            "excluded_at",
            "approved_at",
            "executed_at",
            "completed_at",
            "created_at",
            "updated_at",
        ]

    def get_local_path(self, obj) -> str:
        source = obj.project.local_sources.filter(is_accessible=True).first()
        return source.local_path if source else ""

    def get_has_secrets(self, obj) -> bool:
        secrets = obj.git_plan.get("secrets_detected", []) if obj.git_plan else []
        return len(secrets) > 0

    def get_live_url(self, obj) -> str:
        results = obj.result_details or {}
        if results.get("live_url"):
            return results["live_url"]
        dep = obj.project.deployments.filter(is_active=True).first()
        return dep.production_url if dep else ""

    def get_github_repo_url(self, obj) -> str:
        results = obj.result_details or {}
        if results.get("github_repo_url"):
            return results["github_repo_url"]
        repo = obj.project.github_repositories.filter(is_active=True).first()
        return repo.html_url if repo else ""


class AgentTaskListSerializer(serializers.ModelSerializer):
    """Compact serializer for dashboard task table."""

    project_name = serializers.CharField(source="project.friendly_name", read_only=True)
    local_path = serializers.SerializerMethodField()
    framework = serializers.SerializerMethodField()
    is_deployable_web = serializers.SerializerMethodField()
    target_repo = serializers.SerializerMethodField()
    target_provider = serializers.SerializerMethodField()
    live_url = serializers.SerializerMethodField()
    github_repo_url = serializers.SerializerMethodField()
    has_critical_secrets = serializers.SerializerMethodField()

    class Meta:
        model = AgentTask
        fields = [
            "id",
            "project_id",
            "project_name",
            "local_path",
            "task_type",
            "status",
            "framework",
            "is_deployable_web",
            "target_repo",
            "github_repo_url",
            "target_provider",
            "live_url",
            "has_critical_secrets",
            "checklist",
            "deployment_status",
            "is_excluded",
            "updated_at",
        ]

    def get_local_path(self, obj) -> str:
        source = obj.project.local_sources.filter(is_accessible=True).first()
        return source.local_path if source else ""

    def get_framework(self, obj) -> str:
        return obj.project_architecture.get("framework", "unknown") if obj.project_architecture else "unknown"

    def get_is_deployable_web(self, obj) -> bool:
        return obj.project_architecture.get("is_deployable_web", False) if obj.project_architecture else False

    def get_target_repo(self, obj) -> str:
        return obj.git_plan.get("target_repo_name", "") if obj.git_plan else ""

    def get_target_provider(self, obj) -> str:
        return obj.deployment_plan.get("provider", "none") if obj.deployment_plan else "none"

    def get_live_url(self, obj) -> str:
        results = obj.result_details or {}
        if results.get("live_url"):
            return results["live_url"]
        dep = obj.project.deployments.filter(is_active=True).first()
        return dep.production_url if dep else ""

    def get_github_repo_url(self, obj) -> str:
        results = obj.result_details or {}
        if results.get("github_repo_url"):
            return results["github_repo_url"]
        repo = obj.project.github_repositories.filter(is_active=True).first()
        return repo.html_url if repo else ""

    def get_has_critical_secrets(self, obj) -> bool:
        secrets = obj.git_plan.get("secrets_detected", []) if obj.git_plan else []
        return any(s.get("severity") == "critical" for s in secrets)
