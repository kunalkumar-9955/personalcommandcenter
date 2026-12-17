"""
Views for the projects app.
"""

import logging
import json
import os
import re
from copy import deepcopy
from django.utils import timezone
from django.db.models import Q, Count, Max
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter

from .models import (
    Project,
    ProjectStatus,
    ProjectTag,
    ProjectKnowledge,
    ProjectDocumentationVersion,
)
from .serializers import (
    ProjectListSerializer,
    ProjectDetailSerializer,
    ProjectCreateUpdateSerializer,
    DashboardStatsSerializer,
    ProjectTagSerializer,
    ProjectKnowledgeSerializer,
    ProjectDocumentationVersionSerializer,
)
from apps.sync.tasks import sync_single_project, calculate_inventory_metrics, _is_celery_broker_available

logger = logging.getLogger(__name__)


NOT_DOCUMENTED = "Not documented"


def _default_profile(project):
    primary_repo = project.github_repositories.filter(is_active=True).first()
    primary_source = project.local_sources.filter(is_accessible=True).first()
    primary_deploy = project.deployments.filter(is_active=True).order_by("-deployed_at").first()
    deployment_url = primary_deploy.production_url if primary_deploy else None
    return {
        "overview": {
            "project_name": project.friendly_name,
            "project_description": primary_repo.description if primary_repo and primary_repo.description else NOT_DOCUMENTED,
            "project_category": project.technical_classification or NOT_DOCUMENTED,
            "project_type": project.project_type or NOT_DOCUMENTED,
            "project_status": project.status,
            "technologies": [],
            "development_stage": NOT_DOCUMENTED,
            "creation_date": project.created_at.isoformat() if project.created_at else None,
            "last_updated": project.updated_at.isoformat() if project.updated_at else None,
            "github_repository": primary_repo.html_url if primary_repo else NOT_DOCUMENTED,
            "deployment_provider": primary_deploy.provider if primary_deploy else NOT_DOCUMENTED,
            "live_url": deployment_url or NOT_DOCUMENTED,
        },
        "problem_solution": {
            "why_created": NOT_DOCUMENTED,
            "real_world_problem": NOT_DOCUMENTED,
            "affected_people": NOT_DOCUMENTED,
            "importance": NOT_DOCUMENTED,
            "existing_solution_limitations": NOT_DOCUMENTED,
            "consequence_if_unsolved": NOT_DOCUMENTED,
            "proposed_solution": NOT_DOCUMENTED,
            "how_it_solves_problem": NOT_DOCUMENTED,
            "how_system_works": NOT_DOCUMENTED,
            "usefulness": NOT_DOCUMENTED,
            "advantages": NOT_DOCUMENTED,
        },
        "features": {
            "implemented": [],
            "pending": [],
            "planned": [],
            "partially_implemented": [],
        },
        "architecture": {
            "frontend": NOT_DOCUMENTED,
            "backend": NOT_DOCUMENTED,
            "database": NOT_DOCUMENTED,
            "apis": [],
            "ai_ml_models": [],
            "libraries_frameworks": [],
            "authentication": NOT_DOCUMENTED,
            "third_party_integrations": [],
            "system_architecture": NOT_DOCUMENTED,
            "data_flow": NOT_DOCUMENTED,
        },
        "technologies": {
            "languages": [],
            "frameworks": [],
            "libraries": [],
            "tools": [],
            "databases": [],
        },
        "setup": {
            "setup_instructions": NOT_DOCUMENTED,
            "installation_commands": [],
            "environment_variable_names": [],
            "frontend_start_command": NOT_DOCUMENTED,
            "backend_start_command": NOT_DOCUMENTED,
            "database_setup": NOT_DOCUMENTED,
            "api_documentation": NOT_DOCUMENTED,
            "development_urls": [],
        },
        "development_history": {
            "creation_date": project.created_at.isoformat() if project.created_at else None,
            "milestones": [],
            "features_implemented": [],
            "architectural_decisions": [],
            "bugs_fixed": [],
            "important_changes": [],
            "current_progress": NOT_DOCUMENTED,
        },
        "current_status": {
            "working_features": [],
            "broken_features": [],
            "known_issues": [],
            "pending_tasks": [],
            "technical_debt": NOT_DOCUMENTED,
            "deployment_status": project.status,
            "last_successful_build": NOT_DOCUMENTED,
            "last_successful_test": NOT_DOCUMENTED,
            "last_successful_deployment": (
                primary_deploy.deployed_at.isoformat()
                if primary_deploy and primary_deploy.deployed_at
                else NOT_DOCUMENTED
            ),
            "verification": "Unverified - source and deployment records only",
        },
        "roadmap": {
            "next_steps": [],
            "planned_improvements": [],
            "missing_features": [],
            "potential_integrations": [],
            "long_term_goals": [],
        },
        "documentation": {
            "sources": [],
            "manual_notes": NOT_DOCUMENTED,
            "last_refresh": NOT_DOCUMENTED,
        },
    }


def _read_text_files(project, max_files=40, max_bytes=250000):
    files = []
    for source in project.local_sources.filter(is_accessible=True):
        root = source.local_path
        if not root or not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [
                d for d in dirnames
                if d.lower() not in {"node_modules", ".git", ".next", "dist", "build", "venv", "__pycache__", ".venv"}
            ]
            for filename in filenames:
                lower = filename.lower()
                if lower not in {
                    "readme.md", "readme.txt", "package.json", "requirements.txt",
                    "pyproject.toml", "docker-compose.yml", "docker-compose.yaml",
                    "openapi.json", "openapi.yaml", "swagger.json", ".env.example",
                } and not lower.endswith((".py", ".ts", ".tsx", ".js", ".jsx", ".json")):
                    continue
                path = os.path.join(dirpath, filename)
                try:
                    if os.path.getsize(path) > max_bytes:
                        continue
                    with open(path, "r", encoding="utf-8", errors="ignore") as handle:
                        files.append((os.path.relpath(path, root).replace("\\", "/"), handle.read(max_bytes)))
                except (OSError, IOError):
                    continue
                if len(files) >= max_files:
                    return files
    return files


def _extract_readme_profile(profile, text):
    if not text:
        return
    lines = [line.strip() for line in text.splitlines()]
    heading = next((line.lstrip("# ").strip() for line in lines if line.startswith("#")), None)
    description = next(
        (
            line for line in lines
            if line and not line.startswith("#") and not line.startswith("![") and len(line) > 20
        ),
        None,
    )
    if heading:
        profile["overview"]["project_name"] = heading
    if description:
        profile["overview"]["project_description"] = description[:1000]

    feature_section = False
    for line in lines:
        low = line.lower()
        if line.startswith("#") and "feature" in low:
            feature_section = True
            continue
        if line.startswith("#") and feature_section:
            break
        if feature_section and re.match(r"^[-*]\s+", line):
            name = re.sub(r"^[-*]\s+", "", line).strip()
            if name:
                profile["features"]["implemented"].append({"name": name[:120], "description": name, "status": "implemented", "source": "README"})


def _get_dot(profile, dotted):
    current = profile
    for key in dotted.split("."):
        if not isinstance(current, dict) or key not in current:
            return None
        current = current[key]
    return current


def _set_dot(profile, dotted, value):
    parts = dotted.split(".")
    current = profile
    for key in parts[:-1]:
        if not isinstance(current.get(key), dict):
            current[key] = {}
        current = current[key]
    current[parts[-1]] = deepcopy(value)


def _create_version(project, profile, manual_fields, source, user, summary):
    next_version = (project.documentation_versions.aggregate(Max("version")).get("version__max") or 0) + 1
    ProjectDocumentationVersion.objects.create(
        project=project,
        version=next_version,
        profile=deepcopy(profile),
        manual_fields=list(manual_fields),
        change_summary=summary[:255],
        source=source,
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )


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

    def retrieve(self, request, *args, **kwargs):
        response = super().retrieve(request, *args, **kwargs)
        project = self.get_object()
        knowledge, created = ProjectKnowledge.objects.get_or_create(project=project)
        if created or not knowledge.profile:
            profile = self._build_refreshed_profile(project)
            knowledge.profile = profile
            knowledge.verified_sources = profile["documentation"]["sources"]
            knowledge.save()
            if not project.documentation_versions.exists():
                _create_version(
                    project,
                    profile,
                    knowledge.manual_fields,
                    "initial_ai_analysis",
                    request.user,
                    "Generated initial evidence-based project knowledge profile",
                )
            response.data["knowledge"] = ProjectKnowledgeSerializer(knowledge).data
            response.data["documentation_versions"] = ProjectDocumentationVersionSerializer(
                project.documentation_versions.all()[:20],
                many=True,
            ).data
        return response

    def _build_refreshed_profile(self, project):
        knowledge = ProjectKnowledge.objects.filter(project=project).first()
        profile = _default_profile(project)
        existing_profile = None
        manual_fields = []
        if knowledge:
            existing = knowledge.profile or {}
            existing_profile = existing
            manual_fields = knowledge.manual_fields or []
            profile = existing
            # Start with a fresh technical baseline while retaining every manually entered section.
            fresh = _default_profile(project)
            for section in (
                "overview", "architecture", "technologies", "setup",
                "development_history", "current_status", "roadmap", "documentation",
            ):
                if section not in profile:
                    profile[section] = {}
                for key, value in fresh[section].items():
                    dotted = f"{section}.{key}"
                    if dotted not in knowledge.manual_fields:
                        profile[section][key] = deepcopy(value)
            if "problem_solution" not in profile:
                profile["problem_solution"] = fresh["problem_solution"]
            if "features" not in profile:
                profile["features"] = fresh["features"]

        repos = project.github_repositories.filter(is_active=True)
        primary_repo = repos.first()
        sources = list(project.local_sources.filter(is_accessible=True))
        files = _read_text_files(project)

        for relative, text in files:
            low = relative.lower()
            if low.endswith("readme.md") or low.endswith("readme.txt"):
                _extract_readme_profile(profile, text)
            if low.endswith("package.json"):
                try:
                    package = json.loads(text)
                    dependencies = dict(package.get("dependencies") or {})
                    dependencies.update(package.get("devDependencies") or {})
                    names = sorted(dependencies.keys())[:40]
                    profile["technologies"]["libraries"] = names
                    profile["architecture"]["libraries_frameworks"] = names
                    scripts = package.get("scripts") or {}
                    if scripts.get("dev"):
                        profile["setup"]["frontend_start_command"] = f"npm run dev"
                    if scripts.get("start"):
                        profile["setup"]["frontend_start_command"] = f"npm start"
                except json.JSONDecodeError:
                    pass
            if low.endswith("requirements.txt"):
                libs = []
                for line in text.splitlines():
                    line = line.strip()
                    if line and not line.startswith("#"):
                        libs.append(re.split(r"[<=>~;\\[]", line, maxsplit=1)[0].strip())
                profile["technologies"]["libraries"] = libs[:50]
            if low.endswith(".env.example"):
                names = []
                for line in text.splitlines():
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        names.append(line.split("=", 1)[0].strip())
                profile["setup"]["environment_variable_names"] = sorted(set(names))

        technologies = set(profile["overview"]["technologies"] or [])
        frameworks = set(profile["technologies"]["frameworks"] or [])
        languages = set(profile["technologies"]["languages"] or [])
        for source in sources:
            for framework in source.detected_frameworks or []:
                frameworks.add(framework)
                technologies.add(framework)
            for language in source.detected_languages or []:
                languages.add(language)
                technologies.add(language)
        if primary_repo and primary_repo.primary_language:
            languages.add(primary_repo.primary_language)
            technologies.add(primary_repo.primary_language)

        latest_task = (
            project.agent_tasks.exclude(status="cancelled").order_by("-updated_at").first()
            if hasattr(project, "agent_tasks")
            else None
        )
        if latest_task:
            arch = latest_task.project_architecture or {}
            framework = latest_task.framework or arch.get("framework")
            if framework:
                frameworks.add(framework)
                technologies.add(framework)
            for key in ("frontend", "backend", "database"):
                value = arch.get(f"{key}_service") or arch.get(f"{key}_technology")
                if value:
                    profile["architecture"][key] = value
            env_inventory = arch.get("env_inventory") or []
            env_names = []
            for item in env_inventory:
                if isinstance(item, dict) and item.get("name"):
                    env_names.append(item["name"])
                elif isinstance(item, str):
                    env_names.append(item)
            if env_names:
                profile["setup"]["environment_variable_names"] = sorted(set(env_names))

        profile["overview"]["technologies"] = sorted(technologies)
        profile["technologies"]["frameworks"] = sorted(frameworks)
        profile["technologies"]["languages"] = sorted(languages)
        profile["architecture"]["libraries_frameworks"] = sorted(
            set(profile["architecture"]["libraries_frameworks"] or [])
        )

        status_history = project.status_history.order_by("changed_at")
        milestones = []
        for history in status_history:
            milestones.append({
                "date": history.changed_at.isoformat(),
                "title": f"Status changed to {history.to_status}",
                "description": history.reason or "Verified project status change",
            })
        if milestones:
            profile["development_history"]["milestones"] = milestones
        if latest_task:
            profile["development_history"]["current_progress"] = (
                latest_task.status.replace("_", " ").title()
            )

        profile["documentation"]["sources"] = [
            "Django project record",
            "Local project files",
            "Mapped GitHub repository",
            "Deployment records",
            "Agent architecture analysis",
        ]
        profile["documentation"]["last_refresh"] = timezone.now().isoformat()
        if existing_profile:
            for dotted in manual_fields:
                manual_value = _get_dot(existing_profile, dotted)
                if manual_value is not None:
                    _set_dot(profile, dotted, manual_value)
        return profile

    @action(detail=True, methods=["post"])
    def refresh_knowledge(self, request, pk=None):
        project = self.get_object()
        knowledge, _ = ProjectKnowledge.objects.get_or_create(project=project)
        profile = self._build_refreshed_profile(project)
        knowledge.profile = profile
        knowledge.last_refreshed_at = timezone.now()
        knowledge.last_refreshed_by = request.user
        knowledge.verified_sources = profile["documentation"]["sources"]
        knowledge.save()
        _create_version(
            project,
            profile,
            knowledge.manual_fields,
            "ai_refresh",
            request.user,
            "Refreshed verified technical knowledge from available project sources",
        )
        return Response(ProjectKnowledgeSerializer(knowledge).data)

    @action(detail=True, methods=["patch"], url_path="documentation")
    def update_documentation(self, request, pk=None):
        project = self.get_object()
        payload = request.data
        knowledge, _ = ProjectKnowledge.objects.get_or_create(project=project)
        if not knowledge.profile:
            knowledge.profile = _default_profile(project)

        profile = deepcopy(knowledge.profile)
        manual_fields = set(knowledge.manual_fields or [])
        updates = payload.get("updates")
        if not isinstance(updates, dict):
            return Response({"detail": "updates must be an object of dotted paths to values."}, status=status.HTTP_400_BAD_REQUEST)

        for dotted, value in updates.items():
            if not re.match(r"^[A-Za-z_][A-Za-z0-9_.]*$", dotted):
                continue
            _set_dot(profile, dotted, value)
            manual_fields.add(dotted)

        knowledge.profile = profile
        knowledge.manual_fields = sorted(manual_fields)
        knowledge.save()
        _create_version(
            project,
            profile,
            knowledge.manual_fields,
            "manual",
            request.user,
            str(payload.get("change_summary") or "Manually updated project documentation"),
        )
        return Response(ProjectKnowledgeSerializer(knowledge).data)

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
