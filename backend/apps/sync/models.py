"""
Sync job and event tracking models.
"""

import uuid
from django.db import models
from apps.core.models import TimeStampedModel


class SyncJobType(models.TextChoices):
    GITHUB = "github", "GitHub Sync"
    VERCEL = "vercel", "Vercel Sync"
    NETLIFY = "netlify", "Netlify Sync"
    RENDER = "render", "Render Sync"
    OTHER = "other", "Other Provider Sync"
    LOCAL_SCAN = "local_scan", "Local Scan"
    FULL_RECONCILIATION = "full_reconciliation", "Full Reconciliation"
    GLOBAL_DISCOVERY = "global_discovery", "Global Discovery & Analysis"
    SINGLE_PROJECT = "single_project", "Single Project Sync"


class SyncJobStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    RUNNING = "running", "Running"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"
    PARTIAL = "partial", "Partial (Some Errors)"


class SyncJob(TimeStampedModel):
    """Track every sync operation with full metadata."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job_type = models.CharField(max_length=30, choices=SyncJobType.choices, db_index=True)
    status = models.CharField(
        max_length=20,
        choices=SyncJobStatus.choices,
        default=SyncJobStatus.PENDING,
    )
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(blank=True)
    retry_count = models.IntegerField(default=0)
    celery_task_id = models.CharField(max_length=255, blank=True)

    # Results
    items_checked = models.IntegerField(default=0)
    items_created = models.IntegerField(default=0)
    items_updated = models.IntegerField(default=0)
    items_failed = models.IntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["job_type", "status"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return f"{self.job_type} [{self.status}] at {self.created_at}"

    def duration_seconds(self):
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None


class SyncEvent(TimeStampedModel):
    """Individual events recorded during sync operations."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.ForeignKey(
        SyncJob,
        on_delete=models.CASCADE,
        related_name="events",
        null=True,
        blank=True,
    )

    class EventType(models.TextChoices):
        PROJECT_DISCOVERED = "project_discovered", "Project Discovered"
        PROJECT_UPDATED = "project_updated", "Project Updated"
        REPO_DISCOVERED = "repo_discovered", "Repository Discovered"
        DEPLOYMENT_DISCOVERED = "deployment_discovered", "Deployment Discovered"
        DEPLOYMENT_UPDATED = "deployment_updated", "Deployment Updated"
        STATUS_CHANGED = "status_changed", "Project Status Changed"
        MATCH_FOUND = "match_found", "Project Matched to Repository"
        MATCH_QUEUED = "match_queued", "Match Queued for Review"
        ERROR = "error", "Error"
        INFO = "info", "Info"

    event_type = models.CharField(max_length=30, choices=EventType.choices)
    message = models.TextField()
    project_id = models.UUIDField(null=True, blank=True)
    project_name = models.CharField(max_length=255, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["event_type"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return f"{self.event_type}: {self.message[:80]}"


class WebhookEvent(TimeStampedModel):
    """Record of every received webhook event."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    provider = models.CharField(max_length=20)
    event_type = models.CharField(max_length=100)
    payload = models.JSONField(default=dict)
    signature_valid = models.BooleanField(default=False)
    processed = models.BooleanField(default=False)
    processing_error = models.TextField(blank=True)
    raw_headers = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["provider", "processed"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return f"{self.provider}/{self.event_type} at {self.created_at}"
