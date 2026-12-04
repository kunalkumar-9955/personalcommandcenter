"""
Filesystem watcher for Windows — detects new/removed/renamed project directories.

Uses the 'watchdog' library which works on Windows without WSL or Docker.
Complements periodic Celery scans — triggers targeted re-scans on changes.

Watcher runs as a background thread inside the Django process.
It does NOT run directly during request handling.
"""

import logging
import threading
import time
from pathlib import Path
from typing import List, Set

logger = logging.getLogger(__name__)

_watcher_thread: threading.Thread = None
_stop_event: threading.Event = threading.Event()


def _get_watchdog_observer():
    """Import watchdog lazily so missing install doesn't crash Django startup."""
    try:
        from watchdog.observers import Observer
        from watchdog.events import FileSystemEventHandler, DirCreatedEvent, DirDeletedEvent, DirMovedEvent
        return Observer, FileSystemEventHandler, DirCreatedEvent, DirDeletedEvent, DirMovedEvent
    except ImportError:
        logger.warning(
            "watchdog is not installed. Filesystem watching disabled. "
            "Install with: pip install watchdog"
        )
        return None, None, None, None, None


def _make_event_handler(debounce_seconds: float = 10.0):
    """
    Build a watchdog event handler that triggers a re-scan on directory events.
    Debounces rapid bursts of events.
    """
    _, FileSystemEventHandler, DirCreatedEvent, DirDeletedEvent, DirMovedEvent = _get_watchdog_observer()
    if FileSystemEventHandler is None:
        return None

    class ProjectDirectoryHandler(FileSystemEventHandler):
        def __init__(self):
            super().__init__()
            self._pending = False
            self._lock = threading.Lock()

        def _schedule_scan(self, path: str):
            """Debounce: wait a few seconds then trigger a scan."""
            with self._lock:
                if self._pending:
                    return
                self._pending = True

            def _run():
                time.sleep(debounce_seconds)
                with self._lock:
                    self._pending = False
                logger.info(f"Watchdog: triggering scan after filesystem event near {path}")
                try:
                    from apps.sync.tasks import run_local_scanner
                    run_local_scanner.delay()
                except Exception as e:
                    logger.error(f"Watchdog: failed to trigger scan: {e}")

            threading.Thread(target=_run, daemon=True).start()

        def on_created(self, event):
            if isinstance(event, DirCreatedEvent):
                self._schedule_scan(event.src_path)

        def on_deleted(self, event):
            if isinstance(event, DirDeletedEvent):
                self._schedule_scan(event.src_path)

        def on_moved(self, event):
            if isinstance(event, DirMovedEvent):
                self._schedule_scan(event.src_path)

    return ProjectDirectoryHandler()


def start_filesystem_watcher(watch_paths: List[str]) -> bool:
    """
    Start watching the given paths for directory-level changes.
    Returns True if watcher started successfully, False if watchdog unavailable.
    """
    global _watcher_thread, _stop_event

    Observer, *_ = _get_watchdog_observer()
    if Observer is None:
        return False

    handler = _make_event_handler()
    if handler is None:
        return False

    observer = Observer()

    valid_paths = []
    for path in watch_paths:
        p = Path(path)
        if p.exists() and p.is_dir():
            observer.schedule(handler, str(p), recursive=False)
            valid_paths.append(path)
            logger.info(f"Watchdog: watching {path}")
        else:
            logger.warning(f"Watchdog: path does not exist, skipping: {path}")

    if not valid_paths:
        logger.warning("Watchdog: no valid paths to watch")
        return False

    _stop_event.clear()

    def _run():
        observer.start()
        try:
            while not _stop_event.is_set():
                time.sleep(1)
        finally:
            observer.stop()
            observer.join()
        logger.info("Watchdog: stopped")

    _watcher_thread = threading.Thread(target=_run, daemon=True, name="pcc-fs-watcher")
    _watcher_thread.start()
    logger.info(f"Watchdog: filesystem watcher started for {len(valid_paths)} path(s)")
    return True


def stop_filesystem_watcher():
    """Stop the filesystem watcher thread."""
    global _stop_event
    _stop_event.set()
    logger.info("Watchdog: stop signal sent")


def is_watcher_running() -> bool:
    global _watcher_thread
    return _watcher_thread is not None and _watcher_thread.is_alive()
