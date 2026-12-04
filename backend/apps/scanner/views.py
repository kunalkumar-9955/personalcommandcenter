"""
Scanner views.
Supports per-location scan triggering, location management, and scan status.
"""

import logging
from pathlib import Path

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated

from apps.core.models import SystemSettings
from apps.sync.tasks import run_local_scanner
from apps.scanner.watcher import is_watcher_running

logger = logging.getLogger(__name__)

class ScannerConfigView(APIView):
    """Get and update scanner configuration including scan locations."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        settings = SystemSettings.get_settings()
        return Response(
            {
                "locations": settings.scanner_locations,
                "root_directories": settings.scanner_root_directories,  # backward compat
                "ignored_directories": settings.scanner_ignored_directories,
                "max_depth": settings.scanner_max_depth,
                "scan_interval_seconds": settings.scanner_interval_seconds,
                "watcher_running": is_watcher_running(),
            }
        )

    def put(self, request):
        settings = SystemSettings.get_settings()
        data = request.data
        changed = False

        if "locations" in data:
            settings.scanner_locations = data["locations"]
            # Keep root_directories in sync for backward compat
            settings.scanner_root_directories = [
                loc["path"] for loc in data["locations"] if loc.get("enabled", True)
            ]
            changed = True

        if "root_directories" in data:
            settings.scanner_root_directories = data["root_directories"]
            changed = True

        if "ignored_directories" in data:
            settings.scanner_ignored_directories = data["ignored_directories"]
            changed = True

        if "max_depth" in data:
            settings.scanner_max_depth = int(data["max_depth"])
            changed = True

        if "scan_interval_seconds" in data:
            settings.scanner_interval_seconds = int(data["scan_interval_seconds"])
            changed = True

        if changed:
            settings.save()

        return Response(
            {
                "locations": settings.scanner_locations,
                "root_directories": settings.scanner_root_directories,
                "ignored_directories": settings.scanner_ignored_directories,
                "max_depth": settings.scanner_max_depth,
                "scan_interval_seconds": settings.scanner_interval_seconds,
            }
        )


class ScanTriggerView(APIView):
    """
    Trigger a local scan — all locations or a specific one.
    Tries Celery first; falls back to a synchronous in-process scan
    when Celery/Redis is not available.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        location = request.data.get("location")

        if location:
            from pathlib import Path as _Path
            p = _Path(location)
            if not p.exists():
                return Response(
                    {"error": f"Path does not exist: {location}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        # Try Celery first — but only if broker is reachable
        celery_available = False
        try:
            from config.celery import app as celery_app
            celery_app.connection().ensure_connection(max_retries=1, timeout=1)
            celery_available = True
        except Exception:
            pass

        if celery_available:
            try:
                from apps.sync.tasks import run_local_scanner
                task = run_local_scanner.delay(location=location)
                return Response(
                    {
                        "message": f"Scan started{f' for: {location}' if location else ''}",
                        "task_id": str(task.id),
                        "mode": "async",
                    },
                    status=status.HTTP_202_ACCEPTED,
                )
            except Exception:
                pass

        # Celery unavailable — run synchronously (blocking, returns when done)
        # Celery unavailable — run synchronously (blocking, returns when done)
        try:
            _direct_local_scan(location)
            return Response(
                {
                    "message": f"Scan complete{f' for: {location}' if location else ''}",
                    "task_id": None,
                    "mode": "direct",
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            logger.error(f"Direct scan failed: {e}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


def _direct_local_scan(location=None):
    """
    Run the local scanner synchronously (no Celery required).
    Used when Redis/Celery is not available.
    """
    from apps.core.models import SystemSettings
    from apps.projects.models import Project, ProjectLocalSource
    from apps.scanner.scanner import LocalProjectScanner, DEFAULT_IGNORED_DIRS, classify_location_source
    from apps.github_integration.matching import match_project_to_repositories, auto_apply_mappings
    from apps.github_integration.models import GitRepository
    from django.utils import timezone

    sys_settings = SystemSettings.get_settings()
    ignored = set(sys_settings.scanner_ignored_directories) | DEFAULT_IGNORED_DIRS

    if location:
        root_dirs = [location]
    else:
        locs = sys_settings.scanner_locations or []
        root_dirs = [l["path"] for l in locs if l.get("enabled", True)] or sys_settings.scanner_root_directories

    if not root_dirs:
        return

    scanner = LocalProjectScanner(root_dirs, ignored, sys_settings.scanner_max_depth)
    scanned_projects = scanner.scan_all()
    all_repositories = list(GitRepository.objects.filter(is_active=True))

    from django.db import transaction
    for scanned in scanned_projects:
        with transaction.atomic():
            # First find or create the Project, then link the source
            existing_project = None
            if scanned.is_github_remote and scanned.github_owner and scanned.github_repo_name:
                existing_source = ProjectLocalSource.objects.filter(
                    github_owner__iexact=scanned.github_owner,
                    github_repo_name__iexact=scanned.github_repo_name,
                ).exclude(local_path=scanned.local_path).select_related("project").first()
                if existing_source and existing_source.project:
                    existing_project = existing_source.project

            if not existing_project:
                # Check if a source already exists for this path
                try:
                    source = ProjectLocalSource.objects.get(local_path=scanned.local_path)
                    existing_project = source.project
                except ProjectLocalSource.DoesNotExist:
                    pass

            if not existing_project:
                friendly = scanned.folder_name.replace("-", " ").replace("_", " ").title()
                existing_project = Project.objects.create(friendly_name=friendly)

            source_defaults = {
                "project": existing_project,
                "folder_name": scanned.folder_name,
                "location_source": scanned.location_source,
                "has_git": scanned.has_git,
                "git_remote_url": scanned.git_remote_url,
                "git_branch": scanned.git_branch,
                "git_head_commit": scanned.git_head_commit,
                "is_github_remote": scanned.is_github_remote,
                "github_owner": scanned.github_owner,
                "github_repo_name": scanned.github_repo_name,
                "detected_frameworks": scanned.detected_frameworks,
                "detected_languages": scanned.detected_languages,
                "has_package_json": scanned.has_package_json,
                "has_pyproject_toml": scanned.has_pyproject_toml,
                "has_requirements_txt": scanned.has_requirements_txt,
                "has_manage_py": scanned.has_manage_py,
                "has_cargo_toml": scanned.has_cargo_toml,
                "has_pom_xml": scanned.has_pom_xml,
                "has_build_gradle": scanned.has_build_gradle,
                "has_composer_json": scanned.has_composer_json,
                "is_accessible": True,
                "last_scanned_at": timezone.now(),
            }

            source, _ = ProjectLocalSource.objects.update_or_create(
                local_path=scanned.local_path,
                defaults=source_defaults,
            )

            if scanned.has_git and scanned.is_github_remote and all_repositories:
                candidates = match_project_to_repositories(existing_project, all_repositories)
                if candidates:
                    auto_apply_mappings(existing_project, candidates)
            existing_project.recompute_status()

    logger.info(f"Direct scan complete: {len(scanned_projects)} projects found")


class DefaultLocationsView(APIView):
    """Return the system-detected default scan locations for this Windows machine."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from apps.scanner.scanner import get_default_scan_locations
        from pathlib import Path as _Path

        defaults = get_default_scan_locations()
        result = []
        for path in defaults:
            p = _Path(path)
            exists = p.exists()
            label = "Desktop" if "desktop" in path.lower() else "E Drive"
            result.append({
                "path": path,
                "label": label,
                "exists": exists,
                "is_default": True,
                "enabled": True,
            })

        return Response({"default_locations": result})
