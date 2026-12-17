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

            # Trigger startup scan via Celery if broker is online; otherwise run direct unified scan
            from apps.sync.tasks import _is_celery_broker_available, run_local_scanner, run_local_discovery_sync
            if _is_celery_broker_available():
                run_local_scanner.delay()
                logger.info("Scanner: startup scan queued")
            else:
                self._run_sync_scan(watch_paths, settings, run_local_discovery_sync)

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

    def _run_sync_scan(self, root_dirs, settings, runner=None):
        """Fallback: run the unified local discovery scan directly (no Celery required)."""
        try:
            if runner is None:
                from apps.sync.tasks import run_local_discovery_sync
                runner = run_local_discovery_sync
            result = runner()
            logger.info("Scanner direct startup scan complete: %s", result)
        except Exception as e:
            logger.error(f"Scanner direct scan failed: {e}")
