"""
GitHub integration models.
"""

import uuid
from django.db import models
from django.contrib.auth.models import User
from apps.core.models import TimeStampedModel
from apps.projects.models import Project


class GitRepository(TimeStampedModel):
    """
    Represents a GitHub repository discovered via GitHub API.
    This is the source of truth for GitHub existence.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    # GitHub internal IDs
    github_id = models.BigIntegerField(unique=True, help_text="GitHub numeric repository ID")
    owner = models.CharField(max_length=255, db_index=True)
    name = models.CharField(max_length=255, db_index=True)
    full_name = models.CharField(max_length=512, unique=True)
    html_url = models.URLField(max_length=512)
    clone_url = models.URLField(max_length=512)
    ssh_url = models.CharField(max_length=512)
    api_url = models.URLField(max_length=512)

    description = models.TextField(blank=True)
    is_private = models.BooleanField(default=False)
    is_fork = models.BooleanField(default=False)
    is_archived = models.BooleanField(default=False)
    default_branch = models.CharField(max_length=255, default="main")

    # Timestamps from GitHub API
    github_created_at = models.DateTimeField(null=True, blank=True)
    github_updated_at = models.DateTimeField(null=True, blank=True)
    pushed_at = models.DateTimeField(null=True, blank=True)

    # Language / topics
    primary_language = models.CharField(max_length=100, blank=True)
    topics = models.JSONField(default=list, blank=True)

    # Star/fork counts
    stargazers_count = models.IntegerField(default=0)
    forks_count = models.IntegerField(default=0)
    has_pages = models.BooleanField(default=False)
    homepage = models.URLField(max_length=512, blank=True)

    is_active = models.BooleanField(default=True)

    # Linked project (set when matched)
    project = models.ForeignKey(
        Project,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="github_repositories",
    )

    class Meta:
        ordering = ["-pushed_at"]
        indexes = [
            models.Index(fields=["owner", "name"]),
            models.Index(fields=["full_name"]),
        ]
        verbose_name = "Git Repository"
        verbose_name_plural = "Git Repositories"

    def __str__(self):
        return self.full_name

    @property
    def github_url(self):
        return self.html_url


class ProjectRepositoryMapping(TimeStampedModel):
    """
    Tracks the mapping between a local project and a GitHub repository.
    Includes confidence score and confirmation state for the NEEDS_REVIEW workflow.
    """

    class MatchMethod(models.TextChoices):
        GIT_REMOTE_URL = "git_remote_url", "Exact Git Remote URL"
        OWNER_AND_NAME = "owner_and_name", "Owner + Repository Name"
        GIT_REMOTE_ORIGIN = "git_remote_origin", "Git Remote Origin"
        METADATA_MATCH = "metadata_match", "Strong Metadata Match"
        NAME_SIMILARITY = "name_similarity", "Name Similarity (Fallback)"
        MANUAL = "manual", "Manually Confirmed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="repository_mappings",
    )
    repository = models.ForeignKey(
        GitRepository,
        on_delete=models.CASCADE,
        related_name="project_mappings",
    )

    match_method = models.CharField(max_length=30, choices=MatchMethod.choices)
    confidence = models.FloatField(
        default=0.0,
        help_text="0.0 = no confidence, 1.0 = exact match",
    )
    match_reason = models.CharField(max_length=512, blank=True)

    is_confirmed = models.BooleanField(default=False)
    is_rejected = models.BooleanField(default=False)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = [["project", "repository"]]
        ordering = ["-confidence"]

    def __str__(self):
        return f"{self.project.friendly_name} → {self.repository.full_name} ({self.confidence:.0%})"


class GitHubUserIntegration(TimeStampedModel):
    """
    Stores GitHub OAuth integration for a user.
    Access token is encrypted at rest.
    """

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="github_integration",
    )
    github_user_id = models.BigIntegerField(unique=True)
    github_username = models.CharField(max_length=255)
    github_display_name = models.CharField(max_length=255, blank=True)
    github_email = models.EmailField(blank=True)
    github_avatar_url = models.URLField(blank=True)

    # Encrypted token
    _access_token = models.TextField(db_column="access_token")
    token_scopes = models.CharField(max_length=512, blank=True)

    is_active = models.BooleanField(default=True)
    token_valid = models.BooleanField(default=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    last_validated_at = models.DateTimeField(null=True, blank=True)
    token_expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "GitHub Integration"

    def set_access_token(self, token: str):
        from apps.core.utils import encrypt_credential
        self._access_token = encrypt_credential(token)

    def get_access_token(self) -> str:
        from apps.core.utils import decrypt_credential
        return decrypt_credential(self._access_token)

    access_token = property(get_access_token, set_access_token)

    def __str__(self):
        return f"GitHub: {self.github_username} ({self.user.username})"
