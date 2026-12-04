"""
Core project models for Project Command Center.

Every project belongs to exactly one primary status:
  LOCAL_ONLY        - exists locally, no GitHub repo detected
  GITHUB_ONLY       - has GitHub repo, no deployment detected
  GITHUB_DEPLOYED   - has GitHub repo AND deployment detected
  NEEDS_REVIEW      - system cannot confidently determine state
  ARCHIVED          - manually archived by user
"""

import uuid
from django.db import models
from django.contrib.auth.models import User
from apps.core.models import TimeStampedModel


class ProjectStatus(models.TextChoices):
    LOCAL_ONLY = "local_only", "LOCAL ONLY"
    GITHUB_ONLY = "github_only", "GITHUB ONLY"
    GITHUB_DEPLOYED = "github_deployed", "GITHUB + DEPLOYED"
    NEEDS_REVIEW = "needs_review", "NEEDS REVIEW"
    ARCHIVED = "archived", "ARCHIVED"


class ProjectType(models.TextChoices):
    WEB = "web", "Web Application"
    API = "api", "API / Backend"
    MOBILE = "mobile", "Mobile App"
    ML = "ml", "Machine Learning"
    CLI = "cli", "CLI Tool"
    LIBRARY = "library", "Library / Package"
    OTHER = "other", "Other"


class Project(TimeStampedModel):
    """
    Central project record. One row per discovered project.
    Aggregates data from local filesystem, GitHub, and deployment providers.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    # User-facing name (never overwritten by external provider)
    friendly_name = models.CharField(max_length=255)

    status = models.CharField(
        max_length=20,
        choices=ProjectStatus.choices,
        default=ProjectStatus.LOCAL_ONLY,
        db_index=True,
    )

    project_type = models.CharField(
        max_length=20,
        choices=ProjectType.choices,
        default=ProjectType.OTHER,
        blank=True,
    )

    # Optional tags
    tags = models.ManyToManyField("ProjectTag", blank=True)

    # Metadata
    notes = models.TextField(blank=True)
    is_archived = models.BooleanField(default=False, db_index=True)
    archived_at = models.DateTimeField(null=True, blank=True)

    # Sync tracking
    last_synced_at = models.DateTimeField(null=True, blank=True)
    last_successful_sync_at = models.DateTimeField(null=True, blank=True)
    sync_error = models.TextField(blank=True)

    owner = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="projects",
    )

    class Meta:
        ordering = ["friendly_name"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["is_archived"]),
            models.Index(fields=["last_synced_at"]),
        ]

    def __str__(self):
        return self.friendly_name

    def recompute_status(self):
        """
        Recompute the project status based on current local/github/deployment data.
        This is the single source of truth for status classification.
        Called whenever related data changes.
        """
        from apps.github_integration.models import GitRepository
        from apps.deployments.models import Deployment

        has_github = self.github_repositories.filter(is_active=True).exists()
        has_deployment = self.deployments.filter(
            is_active=True,
            status__in=["ready", "active", "live"],
        ).exists()

        if self.is_archived:
            new_status = ProjectStatus.ARCHIVED
        elif has_github and has_deployment:
            new_status = ProjectStatus.GITHUB_DEPLOYED
        elif has_github and not has_deployment:
            new_status = ProjectStatus.GITHUB_ONLY
        elif not has_github:
            # Check if there's an unconfirmed match pending review
            pending_mapping = self.repository_mappings.filter(
                is_confirmed=False,
                is_rejected=False,
                confidence__gte=0.3,
            ).exists()
            if pending_mapping:
                new_status = ProjectStatus.NEEDS_REVIEW
            else:
                new_status = ProjectStatus.LOCAL_ONLY
        else:
            new_status = ProjectStatus.LOCAL_ONLY

        if new_status != self.status:
            old_status = self.status
            self.status = new_status
            self.save(update_fields=["status", "updated_at"])
            self._record_status_change(old_status, new_status)

        return new_status

    def _record_status_change(self, old_status, new_status):
        ProjectStatusHistory.objects.create(
            project=self,
            from_status=old_status,
            to_status=new_status,
        )


class ProjectLocalSource(TimeStampedModel):
    """
    Represents a local directory that belongs to a project.
    A project may have one or more local directories (monorepo, moved location, etc.)
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="local_sources",
    )

    local_path = models.CharField(max_length=1024, unique=True)
    folder_name = models.CharField(max_length=255)
    location_source = models.CharField(
        max_length=20,
        default="other",
        help_text="'desktop', 'e_drive', or 'other'",
        db_index=True,
    )
    has_git = models.BooleanField(default=False)
    git_remote_url = models.CharField(max_length=512, blank=True)
    git_remote_name = models.CharField(max_length=100, default="origin")
    git_branch = models.CharField(max_length=255, blank=True)
    git_head_commit = models.CharField(max_length=40, blank=True)
    is_github_remote = models.BooleanField(default=False)
    github_owner = models.CharField(max_length=255, blank=True)
    github_repo_name = models.CharField(max_length=255, blank=True)

    detected_frameworks = models.JSONField(default=list, blank=True)
    detected_languages = models.JSONField(default=list, blank=True)
    has_package_json = models.BooleanField(default=False)
    has_pyproject_toml = models.BooleanField(default=False)
    has_requirements_txt = models.BooleanField(default=False)
    has_manage_py = models.BooleanField(default=False)
    has_cargo_toml = models.BooleanField(default=False)
    has_pom_xml = models.BooleanField(default=False)
    has_build_gradle = models.BooleanField(default=False)
    has_composer_json = models.BooleanField(default=False)

    is_accessible = models.BooleanField(default=True, help_text="Path still exists on disk")
    last_scanned_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["local_path"]

    def __str__(self):
        return self.local_path


class ProjectTag(TimeStampedModel):
    """Tags for organizing projects."""

    name = models.CharField(max_length=50, unique=True)
    color = models.CharField(max_length=7, default="#6366f1")  # hex color

    def __str__(self):
        return self.name


class ProjectStatusHistory(models.Model):
    """Track every status change for a project."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="status_history",
    )
    from_status = models.CharField(max_length=20, choices=ProjectStatus.choices)
    to_status = models.CharField(max_length=20, choices=ProjectStatus.choices)
    changed_at = models.DateTimeField(auto_now_add=True)
    reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-changed_at"]

    def __str__(self):
        return f"{self.project.friendly_name}: {self.from_status} → {self.to_status}"
