"""
Core models shared across the Project Command Center application.
"""

import uuid
from django.db import models
from django.contrib.auth.models import User


class TimeStampedModel(models.Model):
    """Abstract base model providing created_at and updated_at timestamps."""

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AuditLog(TimeStampedModel):
    """
    Audit log for tracking important system events.
    Never stores secret tokens or sensitive credential values.
    """

    class EventType(models.TextChoices):
        PROJECT_CREATED = "project_created", "Project Created"
        PROJECT_MATCHED = "project_matched", "Project Matched"
        PROJECT_UNMAPPED = "project_unmapped", "Project Unmapped"
        PROJECT_ARCHIVED = "project_archived", "Project Archived"
        PROJECT_RESTORED = "project_restored", "Project Restored"
        PROJECT_REMOVED_FROM_INVENTORY = (
            "project_removed_from_inventory",
            "Project Removed From Inventory",
        )
        PROJECT_RESTORED_TO_INVENTORY = (
            "project_restored_to_inventory",
            "Project Restored To Inventory",
        )
        PROJECT_CLASSIFIED = "project_classified", "Project Classified"
        AUTOMATION_EXCLUDED = "automation_excluded", "Automation Excluded"
        AUTOMATION_INCLUDED = "automation_included", "Automation Included"
        REPOSITORY_DISCOVERED = "repository_discovered", "Repository Discovered"
        DEPLOYMENT_DISCOVERED = "deployment_discovered", "Deployment Discovered"
        PROVIDER_CONNECTED = "provider_connected", "Provider Connected"
        PROVIDER_DISCONNECTED = "provider_disconnected", "Provider Disconnected"
        SYNC_STARTED = "sync_started", "Sync Started"
        SYNC_COMPLETED = "sync_completed", "Sync Completed"
        SYNC_FAILED = "sync_failed", "Sync Failed"
        WEBHOOK_RECEIVED = "webhook_received", "Webhook Received"
        USER_LOGIN = "user_login", "User Login"
        USER_LOGOUT = "user_logout", "User Logout"
        SETTING_CHANGED = "setting_changed", "Setting Changed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    event_type = models.CharField(max_length=50, choices=EventType.choices)
    description = models.TextField()
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["event_type"]),
            models.Index(fields=["created_at"]),
            models.Index(fields=["user"]),
        ]

    def __str__(self):
        return f"{self.event_type} at {self.created_at}"


class SystemSettings(TimeStampedModel):
    """
    Global system settings stored in database.
    Singleton pattern — only one row should exist.
    """

    sync_github_interval = models.IntegerField(
        default=300,
        help_text="GitHub sync interval in seconds",
    )
    sync_deployment_interval = models.IntegerField(
        default=300,
        help_text="Deployment sync interval in seconds",
    )
    sync_full_interval = models.IntegerField(
        default=7200,
        help_text="Full reconciliation interval in seconds",
    )
    scanner_root_directories = models.JSONField(
        default=list,
        help_text="List of root directories to scan for local projects",
    )
    scanner_locations = models.JSONField(
        default=list,
        help_text=(
            "List of scan location objects: "
            "[{path, label, enabled, is_default}]"
        ),
    )
    scanner_ignored_directories = models.JSONField(
        default=list,
        help_text="List of directory names to ignore during scanning",
    )
    scanner_max_depth = models.IntegerField(
        default=6,
        help_text="Maximum directory depth for project scanning",
    )
    scanner_interval_seconds = models.IntegerField(
        default=300,
        help_text="Automatic local scan interval in seconds (default 5 min)",
    )
    theme = models.CharField(
        max_length=20,
        default="dark",
        choices=[("dark", "Dark"), ("light", "Light"), ("system", "System")],
    )
    notifications_enabled = models.BooleanField(default=True)
    auto_sync_enabled = models.BooleanField(default=True)
    default_deployment_provider = models.CharField(
        max_length=20,
        default="cloudflare",
        choices=[
            ("cloudflare", "Cloudflare"),
            ("vercel", "Vercel"),
            ("netlify", "Netlify"),
            ("render", "Render"),
        ],
    )
    deployment_policy = models.CharField(
        max_length=20,
        default="free_only",
        choices=[("free_only", "Free Only"), ("approval_required", "Approval Required")],
    )
    auto_paid_upgrade_enabled = models.BooleanField(default=False)
    auto_paid_resource_creation_enabled = models.BooleanField(default=False)

    class Meta:
        verbose_name = "System Settings"
        verbose_name_plural = "System Settings"

    def save(self, *args, **kwargs):
        self.pk = 1  # Enforce singleton
        super().save(*args, **kwargs)

    @classmethod
    def get_settings(cls):
        obj, created = cls.objects.get_or_create(pk=1)
        if created or not obj.scanner_locations:
            obj._seed_default_locations()
        return obj

    def _seed_default_locations(self):
        """Populate default scan locations on first use (Desktop + E:\\)."""
        from apps.scanner.scanner import get_default_scan_locations
        defaults = get_default_scan_locations()
        label_map = {}
        for path in defaults:
            from pathlib import Path
            p = Path(path)
            if p.drive.upper() == "E:":
                label_map[path] = "E Drive"
            else:
                label_map[path] = "Desktop"

        self.scanner_locations = [
            {
                "path": path,
                "label": label_map.get(path, path),
                "enabled": True,
                "is_default": True,
            }
            for path in defaults
        ]
        # Keep backward-compat root_directories in sync
        self.scanner_root_directories = [
            loc["path"] for loc in self.scanner_locations if loc.get("enabled", True)
        ]
        self.save()

    def __str__(self):
        return "System Settings"
