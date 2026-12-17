"""
Deployment views — multi-account provider management.
"""

import importlib
import logging
import threading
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
from apps.sync.tasks import (
    sync_provider_account,
    run_provider_account_sync,
    _is_celery_broker_available,
)


def _sync_and_rediscover(account_id: str):
    """Sync newly added provider account and automatically re-match GitHub discoveries."""
    from apps.sync.tasks import (
        run_github_deployment_discovery_analysis,
        _broadcast_stats_update,
    )

    run_provider_account_sync(account_id)
    try:
        run_github_deployment_discovery_analysis()
    except Exception as exc:
        logger.warning("Auto re-discovery after account connect failed: %s", exc)
    _broadcast_stats_update()


def _dispatch_account_sync(account_id: str):
    """Dispatch an account sync + discovery re-match via Celery if available, else background thread."""
    if _is_celery_broker_available():
        sync_provider_account.delay(account_id)
        threading.Thread(
            target=_sync_and_rediscover,
            args=(account_id,),
            daemon=True,
        ).start()
    else:
        threading.Thread(
            target=_sync_and_rediscover,
            args=(account_id,),
            daemon=True,
        ).start()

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
                data = r.json().get("user") or {}
                identity["account_id"] = str(data.get("uid") or data.get("id") or "").strip()
                identity["account_email"] = str(data.get("email") or "").strip()
                identity["account_name"] = str(
                    data.get("name") or data.get("username") or data.get("email") or ""
                ).strip()
                if data.get("defaultTeamId"):
                    identity["team_id"] = str(data.get("defaultTeamId") or "").strip()

            # Check accessible Vercel teams (essential when /v2/user is 403 on team tokens or user has team scope)
            tr = requests.get(
                "https://api.vercel.com/v2/teams",
                headers={"Authorization": f"Bearer {token}"},
                timeout=15,
            )
            if tr.ok:
                teams = (tr.json() or {}).get("teams") or []
                if isinstance(teams, list) and teams:
                    first_team = teams[0]
                    if not identity["team_id"]:
                        identity["team_id"] = str(first_team.get("id") or "").strip()
                    identity["team_name"] = str(
                        first_team.get("name") or first_team.get("slug") or identity["team_id"]
                    ).strip()
                    if not identity["account_id"] and identity["team_id"]:
                        identity["account_id"] = f"team_{identity['team_id']}"
                    if not identity["account_name"]:
                        identity["account_name"] = identity["team_name"] or "Vercel Team"

        elif provider_name == "netlify":
            import requests
            r = requests.get(
                "https://api.netlify.com/api/v1/user",
                headers={"Authorization": f"Bearer {token}"},
                timeout=15,
            )
            if r.ok:
                data = r.json() or {}
                identity["account_id"] = str(data.get("id") or "").strip()
                identity["account_email"] = str(data.get("email") or "").strip()
                identity["account_name"] = str(
                    data.get("full_name") or data.get("slug") or data.get("email") or ""
                ).strip()
            ar = requests.get(
                "https://api.netlify.com/api/v1/accounts",
                headers={"Authorization": f"Bearer {token}"},
                timeout=15,
            )
            if ar.ok:
                accs = ar.json()
                if isinstance(accs, list) and accs:
                    first_acc = accs[0] or {}
                    identity["team_id"] = str(first_acc.get("id") or "").strip()
                    identity["team_name"] = str(
                        first_acc.get("name") or first_acc.get("slug") or ""
                    ).strip()

        elif provider_name == "render":
            import requests
            r = requests.get(
                "https://api.render.com/v1/owners",
                headers={"Authorization": f"Bearer {token}"},
                timeout=15,
            )
            if r.ok:
                data = r.json()
                # Render returns a list of owners (user or team workspace)
                if isinstance(data, list) and data:
                    owner = data[0].get("owner", data[0]) or {}
                    oid = str(owner.get("id") or "").strip()
                    oname = str(owner.get("name") or owner.get("email") or "").strip()
                    identity["account_id"] = oid
                    identity["account_email"] = str(owner.get("email") or "").strip()
                    identity["account_name"] = oname
                    if oid.startswith("tea-") or owner.get("type") == "team":
                        identity["team_id"] = oid
                        identity["team_name"] = oname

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

        # 2. Fetch account identity (guaranteed non-null string fields)
        identity = _fetch_account_identity(provider, token)
        safe_account_id = str(identity.get("account_id") or "")[:255]
        safe_email = str(identity.get("account_email") or "")[:254]
        safe_name = str(identity.get("account_name") or "")[:255]
        safe_team_id = str(identity.get("team_id") or "")[:255]
        safe_team_name = str(identity.get("team_name") or "")[:255]

        # 3. Check for duplicate account by provider-account-id
        if safe_account_id:
            existing = ProviderAccount.objects.filter(
                user=request.user,
                provider=provider,
                account_id=safe_account_id,
            ).first()
            if existing:
                # Re-activate if it was soft-deleted
                existing.is_active = True
                existing.status = ProviderAccount.AccountStatus.ACTIVE
                existing.set_api_token(token)
                if safe_email:
                    existing.account_email = safe_email
                if safe_name:
                    existing.account_name = safe_name
                if safe_team_id:
                    existing.team_id = safe_team_id
                if safe_team_name:
                    existing.team_name = safe_team_name
                if label:
                    existing.account_label = label
                existing.last_verified_at = timezone.now()
                existing.last_error = ""
                existing.save()
                _dispatch_account_sync(str(existing.id))
                return Response(
                    ProviderAccountSerializer(existing).data,
                    status=status.HTTP_200_OK,
                )

        # 4. Create the account record
        account = ProviderAccount.objects.create(
            user=request.user,
            provider=provider,
            account_label=label,
            account_id=safe_account_id,
            account_email=safe_email,
            account_name=safe_name,
            team_id=safe_team_id,
            team_name=safe_team_name,
            status=ProviderAccount.AccountStatus.ACTIVE,
            last_verified_at=timezone.now(),
        )
        account.set_api_token(token)
        account.save()

        # 5. Trigger initial sync for this account
        _dispatch_account_sync(str(account.id))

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
        """
        Execute a sync for this specific account immediately and return
        verified discovery, persistence, and error results.
        """
        account = self.get_object()
        outcome = run_provider_account_sync(str(account.id))
        account.refresh_from_db()
        serialized_account = ProviderAccountSerializer(account).data

        if not outcome.get("ok"):
            return Response(
                {
                    "error": outcome.get("error") or f"Sync failed for {account.display_name}",
                    "sync_status": outcome.get("sync_status", "failed"),
                    "account": serialized_account,
                    "result": outcome.get("result", {}),
                },
                status=outcome.get("status_code", status.HTTP_502_BAD_GATEWAY),
            )

        res = outcome.get("result", {})
        return Response(
            {
                "message": (
                    f"Synced {account.display_name}: "
                    f"{res.get('projects_discovered', 0)} projects, "
                    f"{res.get('deployments_discovered', 0)} deployments discovered"
                ),
                "sync_status": outcome.get("sync_status", "success"),
                "warnings": outcome.get("warnings", []),
                "account": serialized_account,
                "result": res,
            },
            status=status.HTTP_200_OK,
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
            from .models import DeploymentRecord
            project_count = (
                Deployment.objects.filter(
                    provider_account__in=active,
                    is_active=True,
                )
                .values("project_id")
                .distinct()
                .count()
            )
            resource_count = Deployment.objects.filter(
                provider_account__in=active,
                is_active=True,
            ).count()
            deployment_records_count = DeploymentRecord.objects.filter(
                provider_account__in=active,
            ).count()
            results.append({
                "provider": provider_choice,
                "account_count": active.count(),
                "active_accounts": active.filter(
                    status=ProviderAccount.AccountStatus.ACTIVE
                ).count(),
                "failed_accounts": failed.count(),
                "project_count": project_count,
                "resource_count": resource_count,
                "deployment_records_count": deployment_records_count,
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

        _dispatch_account_sync(str(account.id))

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
        if _is_celery_broker_available():
            task = sync_single_provider.delay(credential.provider)
            return Response({"message": f"Sync started for {credential.provider}", "task_id": task.id})
        sync_single_provider(credential.provider)
        return Response({"message": f"Sync completed for {credential.provider}"})

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.is_active = False
        instance.save()
        return Response({"message": f"{instance.provider} disconnected"})
