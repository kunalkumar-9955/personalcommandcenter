"""
Deployment models for Project Command Center.

Multi-account architecture:
  - GitHub: exactly ONE account (enforced at model level)
  - Vercel: N accounts
  - Render: N accounts
  - Netlify: N accounts (extensible)

Each Deployment is linked to the specific ProviderAccount that owns it,
so authentication failures on one account never affect projects from others.
"""

import uuid
from django.db import models
from django.contrib.auth.models import User
from apps.core.models import TimeStampedModel
from apps.projects.models import Project


class DeploymentProvider(models.TextChoices):
    VERCEL = "vercel", "Vercel"
    NETLIFY = "netlify", "Netlify"
    RENDER = "render", "Render"
    CLOUDFLARE = "cloudflare", "Cloudflare"
    OTHER = "other", "Other"


# Providers that enforce a single-account limit
SINGLE_ACCOUNT_PROVIDERS = set()  # GitHub is handled in GitHubUserIntegration


class ProviderAccount(TimeStampedModel):
    """
    Represents one authenticated account on a deployment provider.

    Vercel / Render / Netlify each support multiple rows (N accounts).
    Credentials are encrypted at rest — the plaintext token is never
    returned to the frontend.
    """

    class AccountStatus(models.TextChoices):
        ACTIVE = "active", "Active"
        AUTH_FAILED = "auth_failed", "Authentication Failed"
        PENDING = "pending", "Pending Verification"
        DISABLED = "disabled", "Disabled"

    class SyncStatus(models.TextChoices):
        NEVER = "never", "Never Synced"
        SYNCING = "syncing", "Syncing"
        SUCCESS = "success", "Synced"
        PARTIAL = "partial", "Partial"
        FAILED = "failed", "Sync Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="provider_accounts"
    )
    provider = models.CharField(
        max_length=20, choices=DeploymentProvider.choices, db_index=True
    )

    # Human-readable label the user can set (e.g. "Personal", "Team A")
    account_label = models.CharField(max_length=100, blank=True)

    # Identity fields returned by the provider API (never editable by user)
    account_id = models.CharField(
        max_length=255, blank=True,
        help_text="Provider-specific stable account/user ID",
    )
    account_email = models.EmailField(blank=True)
    account_name = models.CharField(max_length=255, blank=True)
    team_id = models.CharField(
        max_length=255, blank=True,
        help_text="Vercel team ID / Render workspace ID, if applicable",
    )
    team_name = models.CharField(max_length=255, blank=True)

    # Encrypted credentials — never exposed to frontend
    _api_token = models.TextField(db_column="api_token")

    status = models.CharField(
        max_length=20,
        choices=AccountStatus.choices,
        default=AccountStatus.PENDING,
    )
    sync_status = models.CharField(
        max_length=20,
        choices=SyncStatus.choices,
        default=SyncStatus.NEVER,
    )
    last_verified_at = models.DateTimeField(null=True, blank=True)
    last_sync_at = models.DateTimeField(null=True, blank=True)
    last_successful_sync_at = models.DateTimeField(null=True, blank=True)
    last_sync_projects_count = models.IntegerField(default=0)
    last_sync_deployments_count = models.IntegerField(default=0)
    last_sync_summary = models.JSONField(default=dict, blank=True)
    last_sync_error = models.TextField(blank=True)
    last_error = models.TextField(blank=True)
    retry_count = models.IntegerField(default=0)

    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["provider", "account_email"]
        indexes = [
            models.Index(fields=["provider", "is_active"]),
            models.Index(fields=["user", "provider"]),
        ]
        verbose_name = "Provider Account"
        verbose_name_plural = "Provider Accounts"

    # ── Credential helpers ────────────────────────────────────────────────

    def set_api_token(self, token: str) -> None:
        from apps.core.utils import encrypt_credential
        self._api_token = encrypt_credential(token)

    def get_api_token(self) -> str:
        from apps.core.utils import decrypt_credential
        return decrypt_credential(self._api_token)

    api_token = property(get_api_token, set_api_token)

    # ── Display helpers ───────────────────────────────────────────────────

    @property
    def display_name(self) -> str:
        if self.account_label:
            return self.account_label
        if self.account_email:
            return self.account_email
        if self.account_name:
            return self.account_name
        return f"{self.provider} account"

    @property
    def is_healthy(self) -> bool:
        return self.status == self.AccountStatus.ACTIVE and self.is_active

    def __str__(self):
        return f"{self.provider} / {self.display_name}"


# ── Legacy alias ─────────────────────────────────────────────────────────
# ProviderCredential is kept as a thin proxy to ProviderAccount so
# that any code that still imports it keeps working during migration.

class ProviderCredential(TimeStampedModel):
    """
    DEPRECATED — use ProviderAccount instead.
    Kept for backward compatibility during migration.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="provider_credentials")
    provider = models.CharField(max_length=20, choices=DeploymentProvider.choices)
    _api_token = models.TextField(db_column="legacy_api_token")
    is_active = models.BooleanField(default=True)
    last_verified_at = models.DateTimeField(null=True, blank=True)
    last_sync_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)

    class Meta:
        unique_together = [["user", "provider"]]
        verbose_name = "Provider Credential (Legacy)"

    def set_api_token(self, token: str) -> None:
        from apps.core.utils import encrypt_credential
        self._api_token = encrypt_credential(token)

    def get_api_token(self) -> str:
        from apps.core.utils import decrypt_credential
        return decrypt_credential(self._api_token)

    api_token = property(get_api_token, set_api_token)

    def __str__(self):
        return f"{self.provider} credential (legacy) for {self.user.username}"


class Deployment(TimeStampedModel):
    """
    Represents a real deployment of a project on a specific provider account.

    Linked to the exact ProviderAccount that owns it — so if Account 2 fails,
    deployments from Account 1 and Account 3 remain unaffected.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="deployments",
    )

    # The specific provider account this deployment belongs to
    provider_account = models.ForeignKey(
        ProviderAccount,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deployments",
        help_text="Which provider account owns this deployment",
    )

    provider = models.CharField(
        max_length=20, choices=DeploymentProvider.choices, db_index=True
    )
    provider_project_id = models.CharField(
        max_length=255, help_text="Provider's internal project/site ID"
    )
    provider_project_name = models.CharField(
        max_length=255, help_text="Provider's project/site name"
    )
    provider_deployment_id = models.CharField(max_length=255, blank=True)

    # The account email / name for quick display without a JOIN
    provider_account_email = models.EmailField(blank=True)
    provider_account_name = models.CharField(max_length=255, blank=True)

    # Production URL
    production_url = models.URLField(max_length=512, blank=True)
    production_domain = models.CharField(max_length=255, blank=True)

    # Status from provider
    status = models.CharField(
        max_length=30,
        default="unknown",
        help_text="ready, active, live, building, failed, etc.",
    )

    # GitHub connection reported by provider
    github_repo_owner = models.CharField(max_length=255, blank=True)
    github_repo_name = models.CharField(max_length=255, blank=True)
    github_repo_url = models.URLField(max_length=512, blank=True)

    # Timing
    deployed_at = models.DateTimeField(null=True, blank=True)
    commit_sha = models.CharField(max_length=40, blank=True)
    commit_message = models.CharField(max_length=512, blank=True)

    is_active = models.BooleanField(default=True)
    is_primary = models.BooleanField(
        default=False,
        help_text="Designate as the primary deployment when a project has multiple",
    )
    deployment_type = models.CharField(
        max_length=20,
        default="frontend",
        help_text="frontend or backend",
    )
    resource_type = models.CharField(
        max_length=50,
        blank=True,
        default="",
        help_text="Provider resource type: project, web_service, static_site, site, etc.",
    )
    team_id = models.CharField(max_length=255, blank=True)
    team_name = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-deployed_at"]
        # Uniqueness is per provider-account + provider project ID
        unique_together = [["provider", "provider_project_id"]]
        indexes = [
            models.Index(fields=["provider"]),
            models.Index(fields=["status"]),
            models.Index(fields=["is_active"]),
            models.Index(fields=["provider_account"]),
        ]

    def __str__(self):
        acct = self.provider_account_email or "?"
        return f"{self.provider}[{acct}]:{self.provider_project_name}"


class ProjectDeploymentMapping(TimeStampedModel):
    """
    Tracks the mapping between a project and a deployment with confidence score.
    """

    class MatchMethod(models.TextChoices):
        GITHUB_REPO_LINK = "github_repo_link", "GitHub Repository Link"
        DOMAIN_MATCH = "domain_match", "Domain Match"
        NAME_SIMILARITY = "name_similarity", "Name Similarity"
        MANUAL = "manual", "Manually Confirmed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="deployment_mappings",
    )
    deployment = models.ForeignKey(
        Deployment,
        on_delete=models.CASCADE,
        related_name="project_mappings",
    )
    match_method = models.CharField(max_length=30, choices=MatchMethod.choices)
    confidence = models.FloatField(default=0.0)
    match_reason = models.CharField(max_length=512, blank=True)
    is_confirmed = models.BooleanField(default=False)
    is_rejected = models.BooleanField(default=False)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = [["project", "deployment"]]
        ordering = ["-confidence"]

    def __str__(self):
        return f"{self.project.friendly_name} -> {self.deployment.provider_project_name} ({self.confidence:.0%})"


class DeploymentRecord(TimeStampedModel):
    """
    Individual deployment run/release belonging to a provider project/service/site.
    Stored separately from Deployment (which tracks the provider project/service)
    and Project (which tracks the unified logical application).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    deployment = models.ForeignKey(
        Deployment,
        on_delete=models.CASCADE,
        related_name="deployment_records",
    )
    provider_account = models.ForeignKey(
        ProviderAccount,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deployment_records",
    )
    provider = models.CharField(
        max_length=20, choices=DeploymentProvider.choices, db_index=True
    )
    external_deployment_id = models.CharField(max_length=255)
    external_project_id = models.CharField(max_length=255, db_index=True)
    target = models.CharField(max_length=50, blank=True)
    status = models.CharField(max_length=30, default="unknown")
    deployment_url = models.URLField(max_length=512, blank=True)
    commit_sha = models.CharField(max_length=40, blank=True)
    commit_message = models.CharField(max_length=512, blank=True)
    deployed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-deployed_at", "-created_at"]
        unique_together = [["provider", "external_deployment_id"]]
        indexes = [
            models.Index(fields=["provider", "external_project_id"]),
            models.Index(fields=["provider_account"]),
        ]

    def __str__(self):
        return f"{self.provider}:{self.external_deployment_id} ({self.status})"


class SourceDiscoveryStatus(TimeStampedModel):
    """
    Independent discovery & sync telemetry per source (local, github, or provider account).
    Keeps Account Health separate from Sync Status and preserves exact discovery counts/errors.
    """

    class SyncState(models.TextChoices):
        CONNECTED = "connected", "Connected"
        HEALTHY = "healthy", "Healthy"
        SYNCING = "syncing", "Syncing"
        SYNCED = "synced", "Synced"
        FAILED = "failed", "Failed"
        PERMISSION_REQUIRED = "permission_required", "Permission Required"
        NOT_CONFIGURED = "not_configured", "Not Configured"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_key = models.CharField(max_length=120, unique=True)
    source_type = models.CharField(max_length=30, db_index=True)
    display_name = models.CharField(max_length=255)
    provider_account = models.ForeignKey(
        ProviderAccount,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="discovery_statuses",
    )

    is_connected = models.BooleanField(default=False)
    is_healthy = models.BooleanField(default=False)
    sync_state = models.CharField(
        max_length=30,
        choices=SyncState.choices,
        default=SyncState.NOT_CONFIGURED,
    )

    records_discovered = models.IntegerField(default=0)
    records_added = models.IntegerField(default=0)
    records_updated = models.IntegerField(default=0)
    records_skipped = models.IntegerField(default=0)
    mapping_conflicts = models.IntegerField(default=0)

    error_message = models.TextField(blank=True)
    last_sync_at = models.DateTimeField(null=True, blank=True)
    last_successful_sync_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["source_type", "display_name"]

    def __str__(self):
        return f"{self.source_key} [{self.sync_state}]"
