"""
Background execution manager for AI Agent tasks.

Provides:
- Concurrency locks to prevent duplicate simultaneous executions.
- Background worker execution compatible with both Celery and direct threading.
- Analysis batch runner for all discovered projects.
"""

import logging
import threading
from typing import Optional, Dict

from django.contrib.auth.models import User
from apps.projects.models import Project
from .models import AgentTask, AgentTaskStatus
from .analyzer import ProjectAnalyzer
from .executor import AgentExecutor

logger = logging.getLogger(__name__)

# In-memory execution locks keyed by project UUID
_PROJECT_LOCKS: Dict[str, threading.Lock] = {}
_GLOBAL_LOCK = threading.Lock()


def _get_project_lock(project_id: str) -> threading.Lock:
    """Retrieve or create a thread lock for a project."""
    with _GLOBAL_LOCK:
        if project_id not in _PROJECT_LOCKS:
            _PROJECT_LOCKS[project_id] = threading.Lock()
        return _PROJECT_LOCKS[project_id]


def execute_agent_task_async(task_id: str):
    """
    Launch execution of an approved AgentTask in a background thread.
    Prevents duplicate executions on the same project using lock.
    """
    def _worker():
        try:
            task = AgentTask.objects.get(id=task_id)
        except AgentTask.DoesNotExist:
            logger.error(f"Agent task {task_id} not found.")
            return

        project_id_str = str(task.project_id)
        lock = _get_project_lock(project_id_str)

        if not lock.acquire(blocking=False):
            task.append_log("queue", "Execution deferred: another task is currently operating on this project.", "warning")
            return

        try:
            executor = AgentExecutor(task)
            executor.execute()
        finally:
            lock.release()

    t = threading.Thread(target=_worker, daemon=True, name=f"agent-exec-{task_id[:8]}")
    t.start()


def analyze_single_project_async(project_id: str, user_id: Optional[int] = None) -> Optional[AgentTask]:
    """Run architecture and readiness analysis for a single project."""
    try:
        project = Project.objects.get(id=project_id)
        user = User.objects.filter(id=user_id).first() if user_id else None
        analyzer = ProjectAnalyzer(project, user)
        return analyzer.run_full_analysis()
    except Exception as e:
        logger.exception(f"Failed to analyze project {project_id}: {e}")
        return None


def analyze_all_projects_async(user_id: Optional[int] = None):
    """
    Analyze all accessible projects in background and populate AgentTasks.
    """
    def _worker():
        user = User.objects.filter(id=user_id).first() if user_id else None
        # Exclude permanently cancelled/excluded projects from batch analysis
        projects = Project.objects.filter(is_archived=False).exclude(agent_tasks__is_excluded=True)
        total = projects.count()
        logger.info(f"Agent: beginning batch analysis for {total} projects...")

        for idx, project in enumerate(projects, 1):
            try:
                analyzer = ProjectAnalyzer(project, user)
                analyzer.run_full_analysis()
            except Exception as e:
                logger.warning(f"Agent: error analyzing project '{project.friendly_name}': {e}")

        logger.info(f"Agent: completed batch analysis of {total} projects.")

    t = threading.Thread(target=_worker, daemon=True, name="agent-batch-analyzer")
    t.start()


def recover_stale_executing_tasks() -> int:
    """
    Recovers any tasks that were left in EXECUTING state due to server restart or process crash.
    """
    stale_tasks = AgentTask.objects.filter(status=AgentTaskStatus.EXECUTING)
    count = 0
    for task in stale_tasks:
        task.status = AgentTaskStatus.FAILED
        task.error_message = "Execution was interrupted by process restart. Safe to retry."
        task.append_log("recovery", "Process was interrupted; marked as failed for safe retry.", "warning")
        task.save(update_fields=["status", "error_message", "execution_logs", "updated_at"])
        count += 1
    if count:
        logger.info(f"Agent: recovered {count} interrupted task(s).")
    return count

