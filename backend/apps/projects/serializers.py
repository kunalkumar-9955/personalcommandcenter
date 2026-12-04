"""
Serializers for the projects app.
"""

from rest_framework import serializers
from .models import Project, ProjectLocalSource, ProjectTag, ProjectStatusHistory, ProjectStatus


class ProjectTagSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectTag
        fields = ["id", "name", "color"]


class ProjectLocalSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectLocalSource
        fields = [
            "id",
            "local_path",
            "folder_name",
            "has_git",
            "git_remote_url",
            "git_remote_name",
            "git_branch",
            "git_head_commit",
            "detected_frameworks",
            "detected_languages",
            "is_accessible",
            "last_scanned_at",
            "created_at",
            "updated_at",
        ]


class ProjectStatusHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectStatusHistory
        fields = ["id", "from_status", "to_status", "changed_at", "reason"]


class ProjectListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for list views."""

    tags = ProjectTagSerializer(many=True, read_only=True)
    github_repo_name = serializers.SerializerMethodField()
    github_repo_url = serializers.SerializerMethodField()
    deployment_platform = serializers.SerializerMethodField()
    deployment_url = serializers.SerializerMethodField()
    deployment_account = serializers.SerializerMethodField()
    local_path = serializers.SerializerMethodField()
    location_source = serializers.SerializerMethodField()
    last_push = serializers.SerializerMethodField()
    last_deployment = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id",
            "friendly_name",
            "status",
            "project_type",
            "tags",
            "github_repo_name",
            "github_repo_url",
            "deployment_platform",
            "deployment_url",
            "deployment_account",
            "local_path",
            "location_source",
            "last_push",
            "last_deployment",
            "last_synced_at",
            "is_archived",
        ]

    def get_github_repo_name(self, obj):
        repo = obj.github_repositories.filter(is_active=True).first()
        return repo.name if repo else None

    def get_github_repo_url(self, obj):
        repo = obj.github_repositories.filter(is_active=True).first()
        return repo.html_url if repo else None

    def get_deployment_platform(self, obj):
        dep = obj.deployments.filter(is_active=True, status__in=["ready", "active", "live"]).first()
        return dep.provider if dep else None

    def get_deployment_url(self, obj):
        dep = obj.deployments.filter(is_active=True, status__in=["ready", "active", "live"]).first()
        return dep.production_url if dep else None

    def get_deployment_account(self, obj):
        dep = obj.deployments.filter(is_active=True, status__in=["ready", "active", "live"]).first()
        if dep and dep.provider_account_email:
            return dep.provider_account_email
        return None

    def get_local_path(self, obj):
        source = obj.local_sources.first()
        return source.local_path if source else None

    def get_location_source(self, obj):
        source = obj.local_sources.filter(is_accessible=True).first() or obj.local_sources.first()
        return source.location_source if source else "other"

    def get_last_push(self, obj):
        repo = obj.github_repositories.filter(is_active=True).first()
        return repo.pushed_at if repo else None

    def get_last_deployment(self, obj):
        dep = obj.deployments.filter(is_active=True).order_by("-deployed_at").first()
        return dep.deployed_at if dep else None


class ProjectDetailSerializer(serializers.ModelSerializer):
    """Full serializer for project detail view."""

    tags = ProjectTagSerializer(many=True, read_only=True)
    local_sources = ProjectLocalSourceSerializer(many=True, read_only=True)
    status_history = ProjectStatusHistorySerializer(many=True, read_only=True)

    # GitHub
    github_repositories = serializers.SerializerMethodField()
    # Deployments
    deployments = serializers.SerializerMethodField()
    # Repository mappings
    repository_mappings = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id",
            "friendly_name",
            "status",
            "project_type",
            "notes",
            "tags",
            "local_sources",
            "github_repositories",
            "deployments",
            "repository_mappings",
            "status_history",
            "is_archived",
            "archived_at",
            "last_synced_at",
            "last_successful_sync_at",
            "sync_error",
            "created_at",
            "updated_at",
        ]

    def get_github_repositories(self, obj):
        from apps.github_integration.serializers import GitRepositorySerializer
        repos = obj.github_repositories.filter(is_active=True)
        return GitRepositorySerializer(repos, many=True).data

    def get_deployments(self, obj):
        from apps.deployments.serializers import DeploymentSerializer
        deployments = obj.deployments.filter(is_active=True).order_by("-deployed_at")
        return DeploymentSerializer(deployments, many=True).data

    def get_repository_mappings(self, obj):
        from apps.github_integration.serializers import ProjectRepositoryMappingSerializer
        mappings = obj.repository_mappings.filter(is_rejected=False)
        return ProjectRepositoryMappingSerializer(mappings, many=True).data


class ProjectCreateUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = [
            "friendly_name",
            "project_type",
            "notes",
            "is_archived",
        ]

    def update(self, instance, validated_data):
        import django.utils.timezone as tz
        if "is_archived" in validated_data:
            if validated_data["is_archived"] and not instance.is_archived:
                validated_data["archived_at"] = tz.now()
            elif not validated_data["is_archived"] and instance.is_archived:
                validated_data["archived_at"] = None
        return super().update(instance, validated_data)


class DashboardStatsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    local_only = serializers.IntegerField()
    github_only = serializers.IntegerField()
    github_deployed = serializers.IntegerField()
    needs_review = serializers.IntegerField()
    archived = serializers.IntegerField()
    desktop_projects = serializers.IntegerField()
    e_drive_projects = serializers.IntegerField()
    vercel_deployments = serializers.IntegerField()
    netlify_deployments = serializers.IntegerField()
    render_deployments = serializers.IntegerField()
