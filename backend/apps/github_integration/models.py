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

    # Part A: Automatic GitHub deployment discovery summary
    deployment_discovery_status = models.CharField(
        max_length=40,
        choices=[
            ("deployment_verified", "Deployment Verified"),
            ("deployment_detected_unverified", "Deployment Detected But Not Verified"),
            ("possibly_deployed", "Possibly Deployed"),
            ("account_connection_required", "Account Connection Required"),
            ("no_deployment_evidence", "No Deployment Evidence"),
            ("deployment_failed", "Deployment Failed"),
            ("needs_review", "Needs Review"),
        ],
        default="no_deployment_evidence",
        db_index=True,
    )
    last_discovery_at = models.DateTimeField(null=True, blank=True)
    detected_workflows = models.JSONField(default=list, blank=True)
    detected_config_files = models.JSONField(default=list, blank=True)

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


class DeploymentDiscoveryStatus(models.TextChoices):
    DEPLOYMENT_VERIFIED = "deployment_verified", "Deployment Verified"
    DEPLOYMENT_DETECTED_UNVERIFIED = (
        "deployment_detected_unverified",
        "Deployment Detected But Not Verified",
    )
    POSSIBLY_DEPLOYED = "possibly_deployed", "Possibly Deployed"
    ACCOUNT_CONNECTION_REQUIRED = (
        "account_connection_required",
        "Account Connection Required",
    )
    NO_DEPLOYMENT_EVIDENCE = "no_deployment_evidence", "No Deployment Evidence"
    DEPLOYMENT_FAILED = "deployment_failed", "Deployment Failed"
    NEEDS_REVIEW = "needs_review", "Needs Review"


class GitHubDeploymentDiscovery(models.Model):
    """
    Stores automatic deployment discovery evidence analysed from a GitHub repository,
    linking GitHub evidence to provider projects/deployments and connected accounts.
    """

    repository = models.ForeignKey(
        GitRepository,
        on_delete=models.CASCADE,
        related_name="deployment_discoveries",
    )
    provider = models.CharField(max_length=50, db_index=True)
    evidence_key = models.CharField(max_length=255)
    status = models.CharField(
        max_length=40,
        choices=DeploymentDiscoveryStatus.choices,
        default=DeploymentDiscoveryStatus.NEEDS_REVIEW,
        db_index=True,
    )
    discovered_project_name = models.CharField(max_length=255, blank=True)
    deployment_url = models.URLField(max_length=512, blank=True)
    repository_url = models.URLField(max_length=512, blank=True)
    provider_account_hint = models.CharField(max_length=255, blank=True)
    provider_account_email = models.EmailField(blank=True)
    provider_account_name = models.CharField(max_length=255, blank=True)
    provider_team_id = models.CharField(max_length=255, blank=True)
    provider_team_name = models.CharField(max_length=255, blank=True)
    account_connection_status = models.CharField(
        max_length=32,
        choices=[
            ("connected", "Connected"),
            ("connection_required", "Account Connection Required"),
            ("unknown", "Unknown"),
            ("not_applicable", "Not Applicable"),
        ],
        default="not_applicable",
        db_index=True,
    )
    last_verified_at = models.DateTimeField(null=True, blank=True)
    is_account_unknown = models.BooleanField(default=False)
    is_account_connected = models.BooleanField(default=False)
    connection_required = models.BooleanField(default=False, db_index=True)

    connected_account = models.ForeignKey(
        "deployments.ProviderAccount",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="github_discoveries",
    )
    matched_deployment = models.ForeignKey(
        "deployments.Deployment",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="github_discoveries",
    )

    deployment_state = models.CharField(max_length=64, blank=True)
    last_deployment_at = models.DateTimeField(null=True, blank=True)
    is_url_live = models.BooleanField(null=True, blank=True)
    http_status_code = models.IntegerField(null=True, blank=True)
    commit_verified = models.BooleanField(default=False)

    evidence_sources = models.JSONField(default=list, blank=True)
    evidence_details = models.JSONField(default=dict, blank=True)
    reason = models.TextField(blank=True)

    user_review_status = models.CharField(max_length=20, default="pending")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [["repository", "provider", "evidence_key"]]
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["status", "provider"]),
            models.Index(fields=["connection_required"]),
        ]
        verbose_name = "GitHub Deployment Discovery"
        verbose_name_plural = "GitHub Deployment Discoveries"

    def __str__(self):
        return f"{self.repository.full_name} [{self.provider}] -> {self.status}"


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
