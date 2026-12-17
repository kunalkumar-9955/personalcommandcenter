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
    """Run the unified local discovery scan synchronously (no Celery required)."""
    from apps.sync.tasks import run_local_discovery_sync
    result = run_local_discovery_sync(location=location)
    if not result.get("ok"):
        raise RuntimeError(result.get("error") or "Local scan failed")
    return result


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
