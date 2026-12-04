"""
Deployment views — multi-account provider management.
"""

import importlib
import logging
from django.utils import timezone
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from .models import Deployment, ProviderAccount, DeploymentProvider
from .serializers import (
    DeploymentSerializer,
    ProviderAccountSerializer,
    ProviderAccountCreateSerializer,
    ProviderAccountUpdateSerializer,
    ProviderSummarySerializer,
)
from apps.sync.tasks import sync_provider_account

logger = logging.getLogger(__name__)

PROVIDER_CLASS_MAP = {
    "vercel": "apps.deployments.providers.vercel.VercelProvider",
    "netlify": "apps.deployments.providers.netlify.NetlifyProvider",
    "render": "apps.deployments.providers.render.RenderProvider",
}


def _load_provider_class(provider_name: str):
    path = PROVIDER_CLASS_MAP.get(provider_name)
    if not path:
        return None
    module_path, class_name = path.rsplit(".", 1)
    module = importlib.import_module(module_path)
    return getattr(module, class_name)


def _fetch_account_identity(provider_name: str, token: str) -> dict:
    """
    Call the provider API to retrieve the identity of this token.
    Returns a dict with account_id, account_email, account_name, team_id, team_name.
    """
    identity = {
        "account_id": "",
        "account_email": "",
        "account_name": "",
        "team_id": "",
        "team_name": "",
    }

    try:
        if provider_name == "vercel":
            import requests
            r = requests.get(
                "https://api.vercel.com/v2/user",
                headers={"Authorization": f"Bearer {token}"},
                timeout=15,
            )
            if r.ok:
                data = r.json().get("user", {})
                identity["account_id"] = data.get("uid", data.get("id", ""))
                identity["account_email"] = data.get("email", "")
                identity["account_name"] = data.get("name", data.get("username", ""))

        elif provider_name == "netlify":
            import requests
            r = requests.get(
                "https://api.netlify.com/api/v1/user",
                headers={"Authorization": f"Bearer {token}"},
                timeout=15,
            )
            if r.ok:
                data = r.json()
                identity["account_id"] = data.get("id", "")
                identity["account_email"] = data.get("email", "")
                identity["account_name"] = data.get("full_name", "")

        elif provider_name == "render":
            import requests
            r = requests.get(
                "https://api.render.com/v1/owners",
                headers={"Authorization": f"Bearer {token}"},
                timeout=15,
            )
            if r.ok:
                data = r.json()
                # Render returns a list of owners
                if isinstance(data, list) and data:
                    owner = data[0].get("owner", data[0])
                    identity["account_id"] = owner.get("id", "")
                    identity["account_email"] = owner.get("email", "")
                    identity["account_name"] = owner.get("name", "")

    except Exception as e:
        logger.warning(f"Could not fetch account identity for {provider_name}: {e}")

    return identity


class ProviderAccountViewSet(viewsets.ModelViewSet):
    """
    Manage provider accounts (multi-account: Vercel, Render, Netlify).

    POST   /api/deployments/accounts/          — add new account
    GET    /api/deployments/accounts/          — list all accounts
    GET    /api/deployments/accounts/:id/      — account detail
    PATCH  /api/deployments/accounts/:id/      — update label
    DELETE /api/deployments/accounts/:id/      — disconnect account
    POST   /api/deployments/accounts/:id/verify/ — test token
    POST   /api/deployments/accounts/:id/sync/   — trigger sync
    GET    /api/deployments/accounts/summary/    — provider summary
    """

    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = ProviderAccount.objects.filter(user=self.request.user, is_active=True)
        provider = self.request.query_params.get("provider")
        if provider:
            qs = qs.filter(provider=provider)
        return qs

    def get_serializer_class(self):
        if self.action == "create":
            return ProviderAccountCreateSerializer
        if self.action in ["update", "partial_update"]:
            return ProviderAccountUpdateSerializer
        return ProviderAccountSerializer

    def create(self, request, *args, **kwargs):
        """
        Add a new provider account.
        Validates credentials before saving — never stores an invalid token.
        Retrieves account identity from the provider API.
        """
        serializer = ProviderAccountCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        provider = serializer.validated_data["provider"]
        token = serializer.validated_data["api_token"]
        label = serializer.validated_data.get("account_label", "")

        # 1. Validate the token against the provider API
        ProviderClass = _load_provider_class(provider)
        if not ProviderClass:
            return Response(
                {"error": f"Unknown provider: {provider}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        provider_client = ProviderClass(token)
        try:
            is_valid = provider_client.authenticate()
        except Exception as e:
            return Response(
                {"error": f"Provider API error: {e}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not is_valid:
            return Response(
                {"error": "Invalid API token — authentication failed. Token not saved."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 2. Fetch account identity
        identity = _fetch_account_identity(provider, token)

        # 3. Check for duplicate account by provider-account-id
        if identity["account_id"]:
            existing = ProviderAccount.objects.filter(
                user=request.user,
                provider=provider,
                account_id=identity["account_id"],
            ).first()
            if existing:
                # Re-activate if it was soft-deleted
                existing.is_active = True
                existing.status = ProviderAccount.AccountStatus.ACTIVE
                existing.set_api_token(token)
                existing.account_email = identity["account_email"]
                existing.account_name = identity["account_name"]
                if label:
                    existing.account_label = label
                existing.last_verified_at = timezone.now()
                existing.last_error = ""
                existing.save()
                sync_provider_account.delay(str(existing.id))
                return Response(
                    ProviderAccountSerializer(existing).data,
                    status=status.HTTP_200_OK,
                )

        # 4. Create the account record
        account = ProviderAccount.objects.create(
            user=request.user,
            provider=provider,
            account_label=label,
            account_id=identity["account_id"],
            account_email=identity["account_email"],
            account_name=identity["account_name"],
            team_id=identity.get("team_id", ""),
            team_name=identity.get("team_name", ""),
            status=ProviderAccount.AccountStatus.ACTIVE,
            last_verified_at=timezone.now(),
        )
        account.set_api_token(token)
        account.save()

        # 5. Trigger initial sync for this account
        sync_provider_account.delay(str(account.id))

        return Response(
            ProviderAccountSerializer(account).data,
            status=status.HTTP_201_CREATED,
        )

    def destroy(self, request, *args, **kwargs):
        """Soft-disconnect: mark inactive, keep history."""
        account = self.get_object()
        account.is_active = False
        account.save()
        return Response({"message": f"{account.display_name} disconnected"})

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        """Test that the stored token is still valid."""
        account = self.get_object()
        token = account.get_api_token()
        if not token:
            return Response({"valid": False, "error": "No token stored"})

        ProviderClass = _load_provider_class(account.provider)
        if not ProviderClass:
            return Response({"valid": False, "error": "Unknown provider"})

        try:
            provider_client = ProviderClass(token)
            is_valid = provider_client.authenticate()
            if is_valid:
                account.last_verified_at = timezone.now()
                account.status = ProviderAccount.AccountStatus.ACTIVE
                account.last_error = ""
                account.retry_count = 0
            else:
                account.status = ProviderAccount.AccountStatus.AUTH_FAILED
                account.last_error = "Authentication failed — token may be expired"
            account.save()
            return Response({"valid": is_valid, "status": account.status})
        except Exception as e:
            return Response({"valid": False, "error": str(e)})

    @action(detail=True, methods=["post"])
    def sync(self, request, pk=None):
        """Trigger a sync for this specific account."""
        account = self.get_object()
        task = sync_provider_account.delay(str(account.id))
        return Response(
            {
                "message": f"Sync started for {account.display_name}",
                "task_id": task.id,
            },
            status=status.HTTP_202_ACCEPTED,
        )

    @action(detail=True, methods=["patch"])
    def relabel(self, request, pk=None):
        """Update the human-readable label for an account."""
        account = self.get_object()
        label = request.data.get("account_label", "")
        account.account_label = label
        account.save(update_fields=["account_label", "updated_at"])
        return Response(ProviderAccountSerializer(account).data)

    @action(detail=False, methods=["get"])
    def summary(self, request):
        """
        Return a per-provider summary of connected accounts and project counts.
        Used by the dashboard provider summary widget.
        """
        from django.db.models import Count

        results = []
        for provider_choice in DeploymentProvider.values:
            if provider_choice == "other":
                continue
            accounts = ProviderAccount.objects.filter(
                user=request.user,
                provider=provider_choice,
            )
            active = accounts.filter(is_active=True)
            failed = active.filter(status=ProviderAccount.AccountStatus.AUTH_FAILED)
            project_count = (
                Deployment.objects.filter(
                    provider_account__in=active,
                    is_active=True,
                )
                .values("project_id")
                .distinct()
                .count()
            )
            results.append({
                "provider": provider_choice,
                "account_count": active.count(),
                "active_accounts": active.filter(
                    status=ProviderAccount.AccountStatus.ACTIVE
                ).count(),
                "failed_accounts": failed.count(),
                "project_count": project_count,
            })

        return Response(results)


class DeploymentViewSet(viewsets.ReadOnlyModelViewSet):
    """List and retrieve deployments with account filtering."""

    permission_classes = [IsAuthenticated]
    serializer_class = DeploymentSerializer
    filterset_fields = ["provider", "status", "is_active"]
    search_fields = [
        "provider_project_name", "production_url",
        "production_domain", "provider_account_email",
    ]
    ordering_fields = ["deployed_at", "provider", "created_at"]
    ordering = ["-deployed_at"]

    def get_queryset(self):
        qs = Deployment.objects.filter(is_active=True).select_related(
            "project", "provider_account"
        )
        # Optional filter by provider account
        account_id = self.request.query_params.get("provider_account")
        if account_id:
            qs = qs.filter(provider_account_id=account_id)
        return qs


# ── Legacy credential view — kept for backward compat ────────────────────

class ProviderCredentialViewSet(viewsets.ModelViewSet):
    """
    Legacy credential endpoint.
    New code should use ProviderAccountViewSet instead.
    This shim translates old single-token calls into ProviderAccount records.
    """

    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        from .models import ProviderCredential
        return ProviderCredential.objects.filter(user=self.request.user)

    def get_serializer_class(self):
        from .serializers import ProviderCredentialSerializer, ProviderCredentialWriteSerializer
        if self.action in ["create", "update", "partial_update"]:
            return ProviderCredentialWriteSerializer
        return ProviderCredentialSerializer

    def perform_create(self, serializer):
        from .models import ProviderCredential
        provider = serializer.validated_data["provider"]
        api_token = serializer.validated_data["api_token"]
        credential, _ = ProviderCredential.objects.update_or_create(
            user=self.request.user,
            provider=provider,
            defaults={"is_active": True, "last_error": ""},
        )
        credential.set_api_token(api_token)
        credential.save()
        sync_provider_account.delay_on_legacy(provider, self.request.user.id, api_token)
        return credential

    def create(self, request, *args, **kwargs):
        from .serializers import ProviderCredentialSerializer, ProviderCredentialWriteSerializer
        serializer = ProviderCredentialWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        provider = serializer.validated_data["provider"]
        api_token = serializer.validated_data["api_token"]

        # Delegate to ProviderAccount creation
        from .models import ProviderCredential
        credential, _ = ProviderCredential.objects.update_or_create(
            user=request.user,
            provider=provider,
            defaults={"is_active": True, "last_error": ""},
        )
        credential.set_api_token(api_token)
        credential.save()

        # Also create/update a ProviderAccount record
        identity = _fetch_account_identity(provider, api_token)
        account, _ = ProviderAccount.objects.update_or_create(
            user=request.user,
            provider=provider,
            account_id=identity["account_id"] or f"legacy_{provider}_{request.user.id}",
            defaults={
                "account_email": identity["account_email"],
                "account_name": identity["account_name"],
                "status": ProviderAccount.AccountStatus.ACTIVE,
                "is_active": True,
                "last_verified_at": timezone.now(),
                "last_error": "",
            },
        )
        account.set_api_token(api_token)
        account.save()

        sync_provider_account.delay(str(account.id))

        return Response(
            ProviderCredentialSerializer(credential).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        credential = self.get_object()
        token = credential.get_api_token()
        ProviderClass = _load_provider_class(credential.provider)
        if not ProviderClass:
            return Response({"valid": False, "error": "Unknown provider"})
        try:
            is_valid = ProviderClass(token).authenticate()
            if is_valid:
                credential.last_verified_at = timezone.now()
                credential.last_error = ""
                credential.save()
            return Response({"valid": is_valid})
        except Exception as e:
            return Response({"valid": False, "error": str(e)})

    @action(detail=True, methods=["post"])
    def sync(self, request, pk=None):
        credential = self.get_object()
        from apps.sync.tasks import sync_single_provider
        task = sync_single_provider.delay(credential.provider)
        return Response({"message": f"Sync started for {credential.provider}", "task_id": task.id})

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.is_active = False
        instance.save()
        return Response({"message": f"{instance.provider} disconnected"})
