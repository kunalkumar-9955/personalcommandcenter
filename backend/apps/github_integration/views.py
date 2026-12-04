"""
GitHub integration views.
"""

import secrets
import logging
from django.utils import timezone
from django.core.cache import cache
from django.conf import settings as django_settings
from django.shortcuts import redirect
from rest_framework import status, viewsets
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.decorators import action
from rest_framework_simplejwt.tokens import RefreshToken

from .models import GitRepository, ProjectRepositoryMapping, GitHubUserIntegration
from .serializers import (
    GitRepositorySerializer,
    ProjectRepositoryMappingSerializer,
    GitHubIntegrationSerializer,
)
from .client import GitHubOAuthClient
from apps.sync.tasks import sync_github_repositories

logger = logging.getLogger(__name__)

OAUTH_STATE_CACHE_TTL = 600  # 10 minutes
FRONTEND_URL = getattr(django_settings, "FRONTEND_URL", "http://localhost:3000")


class GitHubOAuthInitView(APIView):
    """
    Start the GitHub OAuth flow.
    Stores state keyed to user ID so the callback can find it.
    Also embeds user_id into the state cache so the callback
    can bind the integration even though it's AllowAny.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        state = secrets.token_urlsafe(32)
        # Store state → user_id mapping so callback can verify
        cache.set(f"github_oauth_state:{state}", request.user.id, OAUTH_STATE_CACHE_TTL)
        # Also keep the old key for backwards-compat
        cache.set(f"github_oauth_state_{request.user.id}", state, OAUTH_STATE_CACHE_TTL)

        client = GitHubOAuthClient()
        authorize_url = client.get_authorize_url(state)
        return Response({"authorize_url": authorize_url})


class GitHubOAuthCallbackView(APIView):
    """
    Handle GitHub OAuth callback.

    - Verifies the state parameter against the cache.
    - Exchanges the code for an access token.
    - Stores the GitHub integration linked to the correct user.
    - Redirects to the frontend with a success/error indicator.
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        code = request.query_params.get("code")
        state = request.query_params.get("state")
        error = request.query_params.get("error")

        if error:
            return redirect(f"{FRONTEND_URL}/settings?github_error={error}")

        if not code or not state:
            return redirect(f"{FRONTEND_URL}/settings?github_error=missing_params")

        # Verify state and find the user it belongs to
        user_id = cache.get(f"github_oauth_state:{state}")
        if not user_id:
            logger.warning("GitHub OAuth: invalid or expired state token")
            return redirect(f"{FRONTEND_URL}/settings?github_error=invalid_state")

        # Delete state to prevent replay
        cache.delete(f"github_oauth_state:{state}")

        # Load the user
        from django.contrib.auth.models import User
        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return redirect(f"{FRONTEND_URL}/settings?github_error=user_not_found")

        # Exchange code for token
        client = GitHubOAuthClient()
        token_data = client.exchange_code_for_token(code, state)

        if not token_data or not token_data.get("access_token"):
            return redirect(f"{FRONTEND_URL}/settings?github_error=token_exchange_failed")

        access_token = token_data["access_token"]

        # Get GitHub user info
        from .client import GitHubClient
        gh_client = GitHubClient(access_token)
        gh_user = gh_client.get_authenticated_user()

        if not gh_user:
            return redirect(f"{FRONTEND_URL}/settings?github_error=user_info_failed")

        # Store or update the integration
        integration, created = GitHubUserIntegration.objects.update_or_create(
            user=user,
            defaults={
                "github_user_id": gh_user["id"],
                "github_username": gh_user["login"],
                "github_email": gh_user.get("email") or "",
                "github_avatar_url": gh_user.get("avatar_url") or "",
                "token_scopes": token_data.get("scope", ""),
                "is_active": True,
                "last_used_at": timezone.now(),
            },
        )
        integration.set_access_token(access_token)
        integration.save()

        logger.info(f"GitHub connected: {gh_user['login']} for user {user.username}")

        # Trigger initial repository sync immediately
        sync_github_repositories.delay()

        # Redirect to frontend settings page with success signal
        return redirect(
            f"{FRONTEND_URL}/settings?github_connected=1&username={gh_user['login']}"
        )


class GitHubIntegrationStatusView(APIView):
    """Return current GitHub integration status."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            integration = request.user.github_integration
            return Response(
                {
                    "connected": integration.is_active,
                    "username": integration.github_username,
                    "avatar_url": integration.github_avatar_url,
                    "scopes": integration.token_scopes,
                    "last_used_at": integration.last_used_at,
                }
            )
        except GitHubUserIntegration.DoesNotExist:
            return Response({"connected": False})

    def delete(self, request):
        """Disconnect GitHub integration."""
        try:
            integration = request.user.github_integration
            integration.is_active = False
            integration.save()
            return Response({"message": "GitHub disconnected"})
        except GitHubUserIntegration.DoesNotExist:
            return Response({"message": "Not connected"})


class GitRepositoryViewSet(viewsets.ReadOnlyModelViewSet):
    """List and retrieve GitHub repositories."""

    permission_classes = [IsAuthenticated]
    serializer_class = GitRepositorySerializer
    filterset_fields = ["is_private", "is_fork", "is_archived", "is_active"]
    search_fields = ["name", "owner", "full_name", "description"]
    ordering_fields = ["pushed_at", "name", "created_at"]
    ordering = ["-pushed_at"]

    def get_queryset(self):
        return GitRepository.objects.filter(is_active=True)


class ProjectRepositoryMappingViewSet(viewsets.ModelViewSet):
    """Manage project ↔ repository mappings."""

    permission_classes = [IsAuthenticated]
    serializer_class = ProjectRepositoryMappingSerializer

    def get_queryset(self):
        return ProjectRepositoryMapping.objects.select_related(
            "project", "repository"
        ).filter(is_rejected=False)

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        """Manually confirm a project ↔ repository mapping."""
        mapping = self.get_object()
        mapping.is_confirmed = True
        mapping.is_rejected = False
        mapping.confirmed_at = timezone.now()
        mapping.match_method = "manual"
        mapping.confidence = 1.0
        mapping.save()

        # Link repository to project
        mapping.repository.project = mapping.project
        mapping.repository.save(update_fields=["project", "updated_at"])

        mapping.project.recompute_status()
        return Response({"status": "confirmed"})

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        """Reject a mapping suggestion."""
        mapping = self.get_object()
        mapping.is_rejected = True
        mapping.is_confirmed = False
        mapping.save()
        mapping.project.recompute_status()
        return Response({"status": "rejected"})
