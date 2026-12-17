"""
Serializers for the projects app.
"""

from rest_framework import serializers
from .models import (
    Project,
    ProjectLocalSource,
    ProjectTag,
    ProjectStatusHistory,
    ProjectStatus,
    ProjectKnowledge,
    ProjectDocumentationVersion,
)


_TECH_ALIAS_MAP = {
    "nextjs": "Next.js",
    "next.js": "Next.js",
    "next": "Next.js",
    "react": "React",
    "reactjs": "React",
    "react native": "React Native",
    "react-native": "React Native",
    "vue": "Vue",
    "vuejs": "Vue",
    "nuxt": "Nuxt",
    "angular": "Angular",
    "svelte": "Svelte",
    "vite": "Vite",
    "django": "Django",
    "django rest framework": "Django",
    "drf": "Django",
    "fastapi": "FastAPI",
    "flask": "Flask",
    "express": "Express",
    "expressjs": "Express",
    "nestjs": "NestJS",
    "node": "Node.js",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "python": "Python",
    "typescript": "TypeScript",
    "javascript": "JavaScript",
    "java": "Java",
    "spring": "Spring Boot",
    "spring boot": "Spring Boot",
    "kotlin": "Kotlin",
    "android": "Android",
    "flutter": "Flutter",
    "dart": "Dart",
    "go": "Go",
    "golang": "Go",
    "rust": "Rust",
    "c++": "C++",
    "cpp": "C++",
    "c#": "C#",
    "csharp": "C#",
    "php": "PHP",
    "laravel": "Laravel",
    "ruby": "Ruby",
    "rails": "Rails",
    "html": "HTML/CSS",
    "css": "HTML/CSS",
    "tailwind": "Tailwind CSS",
    "tailwindcss": "Tailwind CSS",
    "docker": "Docker",
    "jupyter notebook": "Jupyter",
}


def normalize_tech_name(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    lower = cleaned.lower()
    if lower in ("unknown", "none", "other", "misc"):
        return None
    return _TECH_ALIAS_MAP.get(lower, cleaned)


def extract_project_technologies(project) -> list[str]:
    """
    Collect normalized deduplicated framework/language tags for a Project from
    prefetched local_sources, github_repositories, and agent_tasks without extra queries.
    """
    ordered: list[str] = []
    seen: set[str] = set()

    def _add(val: str | None) -> None:
        norm = normalize_tech_name(val)
        if norm and norm.lower() not in seen:
            seen.add(norm.lower())
            ordered.append(norm)

    for src in project.local_sources.all():
        for fw in (src.detected_frameworks or []):
            _add(fw)
    for task in project.agent_tasks.all():
        if getattr(task, "framework", None):
            _add(task.framework)
    for src in project.local_sources.all():
        for lang in (src.detected_languages or []):
            _add(lang)
    for repo in project.github_repositories.all():
        if repo.is_active and repo.primary_language:
            _add(repo.primary_language)

    return ordered[:6]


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


class ProjectKnowledgeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectKnowledge
        fields = [
            "profile",
            "manual_fields",
            "verified_sources",
            "last_refreshed_at",
            "created_at",
            "updated_at",
        ]


class ProjectDocumentationVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectDocumentationVersion
        fields = [
            "id",
            "version",
            "profile",
            "manual_fields",
            "change_summary",
            "source",
            "created_at",
        ]


def _resolve_project_identity_summary(obj) -> dict:
    """
    Compute the 8 dashboard provider & account identity fields for a Project without
    duplicating logic between ProjectListSerializer and ProjectDetailSerializer.
    """
    from apps.github_integration.discovery import STATUS_PRIORITY
    from apps.github_integration.models import GitHubDeploymentDiscovery

    deps = list(obj.deployments.filter(is_active=True).select_related("provider_account"))
    primary_dep = next((d for d in deps if d.status in ("ready", "active", "live")), None) or (
        deps[0] if deps else None
    )

    discoveries = [
        d
        for d in GitHubDeploymentDiscovery.objects.filter(repository__project=obj)
        .select_related("connected_account", "matched_deployment", "repository")
        .exclude(user_review_status="rejected")
    ]
    discoveries.sort(key=lambda d: STATUS_PRIORITY.get(d.status, 0), reverse=True)
    primary_disc = discoveries[0] if discoveries else None

    repo = obj.github_repositories.filter(is_active=True).first()
    disc_status = repo.deployment_discovery_status if repo else (
        "deployment_verified" if primary_dep else "no_deployment_evidence"
    )

    if primary_dep is not None:
        acct = primary_dep.provider_account
        email = (acct.account_email if acct else primary_dep.provider_account_email) or None
        name = (acct.account_name if acct else primary_dep.provider_account_name) or (
            acct.display_name if acct else None
        )
        team = (
            primary_dep.team_name
            or primary_dep.team_id
            or (acct.team_name if acct else "")
            or (acct.team_id if acct else "")
            or None
        )
        verified_ts = (
            (primary_disc.last_verified_at if primary_disc and primary_disc.last_verified_at else None)
            or (acct.last_verified_at if acct else None)
            or primary_dep.deployed_at
        )
        return {
            "deployment_platform": primary_dep.provider,
            "deployment_url": primary_dep.production_url or (primary_disc.deployment_url if primary_disc else None),
            "provider_account_email": email,
            "provider_account_name": name,
            "provider_team": team,
            "account_connection_status": "connected",
            "deployment_discovery_status": disc_status,
            "last_verified_at": verified_ts,
        }

    if primary_disc is not None:
        return {
            "deployment_platform": primary_disc.provider,
            "deployment_url": primary_disc.deployment_url or None,
            "provider_account_email": primary_disc.provider_account_email or None,
            "provider_account_name": (
                primary_disc.provider_account_name
                or ("UNKNOWN" if primary_disc.is_account_unknown else (primary_disc.provider_account_hint or None))
            ),
            "provider_team": primary_disc.provider_team_name or primary_disc.provider_team_id or None,
            "account_connection_status": primary_disc.account_connection_status or "unknown",
            "deployment_discovery_status": disc_status,
            "last_verified_at": primary_disc.last_verified_at,
        }

    return {
        "deployment_platform": None,
        "deployment_url": None,
        "provider_account_email": None,
        "provider_account_name": None,
        "provider_team": None,
        "account_connection_status": "not_applicable",
        "deployment_discovery_status": disc_status,
        "last_verified_at": None,
    }


class ProjectListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for list views."""

    tags = ProjectTagSerializer(many=True, read_only=True)
    github_repo_name = serializers.SerializerMethodField()
    github_repo_url = serializers.SerializerMethodField()
    deployment_platform = serializers.SerializerMethodField()
    deployment_url = serializers.SerializerMethodField()
    deployment_account = serializers.SerializerMethodField()
    provider_account_email = serializers.SerializerMethodField()
    provider_account_name = serializers.SerializerMethodField()
    provider_team = serializers.SerializerMethodField()
    account_connection_status = serializers.SerializerMethodField()
    last_verified_at = serializers.SerializerMethodField()
    local_path = serializers.SerializerMethodField()
    location_source = serializers.SerializerMethodField()
    last_push = serializers.SerializerMethodField()
    last_deployment = serializers.SerializerMethodField()
    is_excluded = serializers.SerializerMethodField()
    deployment_count = serializers.SerializerMethodField()
    deployment_discovery_status = serializers.SerializerMethodField()
    connection_required_count = serializers.SerializerMethodField()
    technologies = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id",
            "friendly_name",
            "status",
            "project_type",
            "technical_classification",
            "classification_confidence",
            "classification_reason",
            "classification_is_manual",
            "is_technical",
            "is_removed_from_inventory",
            "removed_at",
            "removal_reason",
            "is_automation_excluded",
            "automation_excluded_at",
            "deployment_discovery_status",
            "connection_required_count",
            "tags",
            "github_repo_name",
            "github_repo_url",
            "deployment_platform",
            "deployment_url",
            "deployment_account",
            "provider_account_email",
            "provider_account_name",
            "provider_team",
            "account_connection_status",
            "deployment_discovery_status",
            "last_verified_at",
            "local_path",
            "location_source",
            "last_push",
            "last_deployment",
            "last_synced_at",
            "is_archived",
            "is_excluded",
            "deployment_count",
            "technologies",
        ]

    def get_technologies(self, obj):
        return extract_project_technologies(obj)

    def get_github_repo_name(self, obj):
        repo = obj.github_repositories.filter(is_active=True).first()
        return repo.name if repo else None

    def get_github_repo_url(self, obj):
        repo = obj.github_repositories.filter(is_active=True).first()
        return repo.html_url if repo else None

    def _identity(self, obj):
        cached = getattr(obj, "_cached_identity_summary", None)
        if cached is None:
            cached = _resolve_project_identity_summary(obj)
            obj._cached_identity_summary = cached
        return cached

    def get_deployment_platform(self, obj):
        return self._identity(obj)["deployment_platform"]

    def get_deployment_url(self, obj):
        return self._identity(obj)["deployment_url"]

    def get_deployment_account(self, obj):
        return self._identity(obj)["provider_account_email"]

    def get_provider_account_email(self, obj):
        return self._identity(obj)["provider_account_email"]

    def get_provider_account_name(self, obj):
        return self._identity(obj)["provider_account_name"]

    def get_provider_team(self, obj):
        return self._identity(obj)["provider_team"]

    def get_account_connection_status(self, obj):
        return self._identity(obj)["account_connection_status"]

    def get_last_verified_at(self, obj):
        return self._identity(obj)["last_verified_at"]

    def get_is_excluded(self, obj):
        return (
            obj.is_automation_excluded
            or obj.agent_tasks.filter(is_excluded=True).exists()
            or obj.agent_tasks.filter(status="cancelled").exists()
        )

    def get_deployment_count(self, obj):
        return obj.deployments.filter(is_active=True).count()

    def get_deployment_discovery_status(self, obj):
        return self._identity(obj)["deployment_discovery_status"]

    def get_connection_required_count(self, obj):
        from apps.github_integration.models import GitHubDeploymentDiscovery

        return GitHubDeploymentDiscovery.objects.filter(
            repository__project=obj, connection_required=True
        ).count()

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

    github_discoveries = serializers.SerializerMethodField()
    deployment_discovery_status = serializers.SerializerMethodField()
    deployment_platform = serializers.SerializerMethodField()
    deployment_url = serializers.SerializerMethodField()
    provider_account_email = serializers.SerializerMethodField()
    provider_account_name = serializers.SerializerMethodField()
    provider_team = serializers.SerializerMethodField()
    account_connection_status = serializers.SerializerMethodField()
    last_verified_at = serializers.SerializerMethodField()

    tags = ProjectTagSerializer(many=True, read_only=True)
    local_sources = ProjectLocalSourceSerializer(many=True, read_only=True)
    status_history = ProjectStatusHistorySerializer(many=True, read_only=True)

    # GitHub
    github_repositories = serializers.SerializerMethodField()
    # Deployments
    deployments = serializers.SerializerMethodField()
    # Repository mappings
    repository_mappings = serializers.SerializerMethodField()
    knowledge = serializers.SerializerMethodField()
    documentation_versions = serializers.SerializerMethodField()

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
            "technical_classification",
            "classification_confidence",
            "classification_reason",
            "classification_is_manual",
            "is_technical",
            "is_removed_from_inventory",
            "removed_at",
            "removal_reason",
            "is_automation_excluded",
            "automation_excluded_at",
            "deployment_platform",
            "deployment_url",
            "provider_account_email",
            "provider_account_name",
            "provider_team",
            "account_connection_status",
            "deployment_discovery_status",
            "last_verified_at",
            "github_discoveries",
            "last_synced_at",
            "last_successful_sync_at",
            "sync_error",
            "created_at",
            "updated_at",
            "knowledge",
            "documentation_versions",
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

    def _identity(self, obj):
        cached = getattr(obj, "_cached_identity_summary", None)
        if cached is None:
            cached = _resolve_project_identity_summary(obj)
            obj._cached_identity_summary = cached
        return cached

    def get_deployment_platform(self, obj):
        return self._identity(obj)["deployment_platform"]

    def get_deployment_url(self, obj):
        return self._identity(obj)["deployment_url"]

    def get_provider_account_email(self, obj):
        return self._identity(obj)["provider_account_email"]

    def get_provider_account_name(self, obj):
        return self._identity(obj)["provider_account_name"]

    def get_provider_team(self, obj):
        return self._identity(obj)["provider_team"]

    def get_account_connection_status(self, obj):
        return self._identity(obj)["account_connection_status"]

    def get_last_verified_at(self, obj):
        return self._identity(obj)["last_verified_at"]

    def get_deployment_discovery_status(self, obj):
        return self._identity(obj)["deployment_discovery_status"]

    def get_github_discoveries(self, obj):
        from apps.github_integration.models import GitHubDeploymentDiscovery
        from apps.github_integration.discovery_views import (
            GitHubDeploymentDiscoverySerializer,
        )

        discoveries = GitHubDeploymentDiscovery.objects.filter(
            repository__project=obj
        ).select_related("repository", "connected_account", "matched_deployment")
        return GitHubDeploymentDiscoverySerializer(discoveries, many=True).data

    def get_knowledge(self, obj):
        knowledge = getattr(obj, "knowledge", None)
        if knowledge is None:
            return None
        return ProjectKnowledgeSerializer(knowledge).data

    def get_documentation_versions(self, obj):
        versions = obj.documentation_versions.all()[:20]
        return ProjectDocumentationVersionSerializer(versions, many=True).data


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
    deployed_only = serializers.IntegerField(default=0)
    needs_review = serializers.IntegerField()
    local_not_found = serializers.IntegerField(default=0)
    partially_deployed = serializers.IntegerField(default=0)
    fully_deployed = serializers.IntegerField(default=0)
    archived = serializers.IntegerField()
    cancelled_excluded = serializers.IntegerField(default=0)
    local_projects = serializers.IntegerField(default=0)
    missing_local_projects = serializers.IntegerField(default=0)
    desktop_projects = serializers.IntegerField()
    e_drive_projects = serializers.IntegerField()
    github_repositories = serializers.IntegerField(default=0)
    github_archived_repositories = serializers.IntegerField(default=0)
    vercel_projects = serializers.IntegerField(default=0)
    vercel_deployments = serializers.IntegerField()
    vercel_deployment_records = serializers.IntegerField(default=0)
    render_services = serializers.IntegerField(default=0)
    render_deployments = serializers.IntegerField()
    render_deployment_records = serializers.IntegerField(default=0)
    netlify_sites = serializers.IntegerField(default=0)
    netlify_deployments = serializers.IntegerField()
    netlify_deployment_records = serializers.IntegerField(default=0)
    other_provider_resources = serializers.IntegerField(default=0)
    fully_deployed_projects = serializers.IntegerField(default=0)
    partially_deployed_projects = serializers.IntegerField(default=0)
    not_deployed_projects = serializers.IntegerField(default=0)
    # Part B metrics
    technical_projects = serializers.IntegerField(default=0)
    non_technical_projects = serializers.IntegerField(default=0)
    college_assignments = serializers.IntegerField(default=0)
    needs_classification_review = serializers.IntegerField(default=0)
    removed_projects = serializers.IntegerField(default=0)
    # Part A GitHub Deployment Discovery metrics
    github_repos_analysed = serializers.IntegerField(default=0)
    github_deployments_verified = serializers.IntegerField(default=0)
    github_deployments_unverified = serializers.IntegerField(default=0)
    github_possibly_deployed = serializers.IntegerField(default=0)
    github_account_connection_required = serializers.IntegerField(default=0)
    github_deployments_failed = serializers.IntegerField(default=0)
    github_discovery_needs_review = serializers.IntegerField(default=0)
    unconnected_accounts_detected = serializers.IntegerField(default=0)
    failed_deployments = serializers.IntegerField(default=0)
    technology_distribution = serializers.ListField(
        child=serializers.DictField(), default=list, required=False
    )
