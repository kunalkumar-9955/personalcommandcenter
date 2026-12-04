import logging
from django.apps import AppConfig

logger = logging.getLogger(__name__)


class ScannerConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.scanner"
    verbose_name = "Local Scanner"

    def ready(self):
        """
        Called once when Django starts.
        Triggers a startup scan and starts the filesystem watcher.
        Only runs in the main process (not in Celery workers or management commands
        that don't need it).
        """
        import os
        import sys

        # Skip during migrations, tests, and management commands that aren't runserver/daphne
        _skip_cmds = {"migrate", "makemigrations", "collectstatic", "shell", "createsuperuser", "test"}
        if len(sys.argv) > 1 and sys.argv[1] in _skip_cmds:
            return

        # Only run in the web process, not in Celery workers
        if os.environ.get("PCC_SKIP_STARTUP_SCAN") == "1":
            return

        # Defer startup to avoid blocking the process boot
        import threading

        def _deferred_startup():
            import time
            time.sleep(3)  # Let Django fully initialize first
            self._run_startup()

        t = threading.Thread(target=_deferred_startup, daemon=True, name="pcc-startup")
        t.start()

    def _run_startup(self):
        """Trigger initial scan and start filesystem watcher."""
        try:
            from apps.core.models import SystemSettings

            settings = SystemSettings.get_settings()

            # Get enabled scan locations
            locs = settings.scanner_locations or []
            watch_paths = [loc["path"] for loc in locs if loc.get("enabled", True)]

            if not watch_paths:
                logger.info("Scanner: no locations configured yet — skipping startup scan")
                return

            logger.info(f"Scanner startup: scanning {len(watch_paths)} location(s)")

            # Trigger startup scan via Celery if available
            try:
                from apps.sync.tasks import run_local_scanner
                run_local_scanner.delay()
                logger.info("Scanner: startup scan queued")
            except Exception as e:
                logger.warning(f"Scanner: could not queue startup scan (Celery unavailable?): {e}")
                # Fall back to direct synchronous scan
                self._run_sync_scan(watch_paths, settings)

            # Start filesystem watcher
            try:
                from apps.scanner.watcher import start_filesystem_watcher
                started = start_filesystem_watcher(watch_paths)
                if not started:
                    logger.info("Scanner: filesystem watcher not started (watchdog not installed)")
            except Exception as e:
                logger.warning(f"Scanner: filesystem watcher failed to start: {e}")

        except Exception as e:
            logger.error(f"Scanner startup failed: {e}")

    def _run_sync_scan(self, root_dirs, settings):
        """Fallback: run the scan directly (no Celery required)."""
        try:
            from apps.scanner.scanner import LocalProjectScanner, DEFAULT_IGNORED_DIRS
            from apps.projects.models import Project, ProjectLocalSource
            from django.utils import timezone

            ignored = set(settings.scanner_ignored_directories) | DEFAULT_IGNORED_DIRS
            scanner = LocalProjectScanner(root_dirs, ignored, settings.scanner_max_depth)
            scanned_projects = scanner.scan_all()

            for scanned in scanned_projects:
                source, created = ProjectLocalSource.objects.update_or_create(
                    local_path=scanned.local_path,
                    defaults={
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
                    },
                )
                if created:
                    friendly = (
                        scanned.folder_name
                        .replace("-", " ").replace("_", " ").title()
                    )
                    project = Project.objects.create(friendly_name=friendly)
                    source.project = project
                    source.save(update_fields=["project"])
                elif source.project:
                    source.project.recompute_status()

            logger.info(f"Scanner direct startup scan: {len(scanned_projects)} projects")
        except Exception as e:
            logger.error(f"Scanner direct scan failed: {e}")
