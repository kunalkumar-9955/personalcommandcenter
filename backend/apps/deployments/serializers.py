from rest_framework import serializers
from .models import Deployment, ProviderAccount, ProviderCredential, DeploymentProvider


class ProviderAccountSerializer(serializers.ModelSerializer):
    """Read serializer — never exposes the token."""

    display_name = serializers.ReadOnlyField()
    is_healthy = serializers.ReadOnlyField()
    deployment_count = serializers.SerializerMethodField()
    frontend_deployment_count = serializers.SerializerMethodField()
    backend_deployment_count = serializers.SerializerMethodField()

    class Meta:
        model = ProviderAccount
        fields = [
            "id",
            "provider",
            "account_label",
            "account_id",
            "account_email",
            "account_name",
            "team_id",
            "team_name",
            "status",
            "sync_status",
            "is_active",
            "is_healthy",
            "display_name",
            "last_verified_at",
            "last_sync_at",
            "last_successful_sync_at",
            "last_sync_projects_count",
            "last_sync_deployments_count",
            "last_sync_summary",
            "last_sync_error",
            "last_error",
            "retry_count",
            "deployment_count",
            "frontend_deployment_count",
            "backend_deployment_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "account_id", "account_email", "account_name",
            "team_id", "team_name", "status", "sync_status",
            "last_verified_at", "last_sync_at", "last_successful_sync_at",
            "last_sync_projects_count", "last_sync_deployments_count",
            "last_sync_summary", "last_sync_error",
            "last_error", "retry_count",
        ]

    def get_deployment_count(self, obj):
        return obj.deployments.filter(is_active=True).count()

    def get_frontend_deployment_count(self, obj):
        return obj.deployments.filter(is_active=True, deployment_type="frontend").count()

    def get_backend_deployment_count(self, obj):
        return obj.deployments.filter(is_active=True, deployment_type="backend").count()


class ProviderAccountCreateSerializer(serializers.Serializer):
    """Write serializer for adding a new provider account."""

    provider = serializers.ChoiceField(choices=DeploymentProvider.choices)
    api_token = serializers.CharField(write_only=True, min_length=10)
    account_label = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_api_token(self, value):
        cleaned = value.strip()
        if cleaned.lower().startswith("bearer "):
            cleaned = cleaned[7:].strip()
        if not cleaned:
            raise serializers.ValidationError("API token cannot be empty.")
        if len(cleaned) < 10:
            raise serializers.ValidationError("API token looks too short.")
        return cleaned


class ProviderAccountUpdateSerializer(serializers.ModelSerializer):
    """Allow updating the human-readable label only."""

    class Meta:
        model = ProviderAccount
        fields = ["account_label"]


class DeploymentSerializer(serializers.ModelSerializer):
    provider_account_display = serializers.SerializerMethodField()

    class Meta:
        model = Deployment
        fields = [
            "id",
            "provider",
            "provider_account",
            "provider_account_email",
            "provider_account_name",
            "provider_account_display",
            "provider_project_id",
            "provider_project_name",
            "provider_deployment_id",
            "deployment_type",
            "production_url",
            "production_domain",
            "status",
            "github_repo_owner",
            "github_repo_name",
            "github_repo_url",
            "deployed_at",
            "commit_sha",
            "commit_message",
            "is_active",
            "is_primary",
            "created_at",
            "updated_at",
        ]

    def get_provider_account_display(self, obj):
        if obj.provider_account:
            return {
                "id": str(obj.provider_account.id),
                "email": obj.provider_account.account_email,
                "name": obj.provider_account.account_name,
                "label": obj.provider_account.account_label,
                "display_name": obj.provider_account.display_name,
                "team_name": obj.provider_account.team_name,
            }
        return None


# ── Legacy ────────────────────────────────────────────────────────────────
class ProviderCredentialSerializer(serializers.ModelSerializer):
    """Legacy serializer — kept for backward compat."""

    class Meta:
        model = ProviderCredential
        fields = [
            "id", "provider", "is_active",
            "last_verified_at", "last_sync_at", "last_error", "created_at",
        ]
        read_only_fields = ["last_verified_at", "last_sync_at", "last_error"]


class ProviderCredentialWriteSerializer(serializers.Serializer):
    provider = serializers.ChoiceField(choices=DeploymentProvider.choices)
    api_token = serializers.CharField(write_only=True, min_length=10)

    def validate_api_token(self, value):
        if not value.strip():
            raise serializers.ValidationError("API token cannot be empty")
        return value.strip()


class ProviderSummarySerializer(serializers.Serializer):
    """Aggregated summary of all provider accounts for the dashboard."""

    provider = serializers.CharField()
    account_count = serializers.IntegerField()
    active_accounts = serializers.IntegerField()
    failed_accounts = serializers.IntegerField()
    project_count = serializers.IntegerField()
