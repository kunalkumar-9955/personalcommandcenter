from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    GitHubOAuthInitView,
    GitHubOAuthCallbackView,
    GitHubConnectPATView,
    GitHubIntegrationStatusView,
    GitRepositoryViewSet,
    ProjectRepositoryMappingViewSet,
)
from .discovery_views import GitHubDeploymentDiscoveryViewSet

router = DefaultRouter()
router.register(r"repositories", GitRepositoryViewSet, basename="git-repository")
router.register(r"mappings", ProjectRepositoryMappingViewSet, basename="repository-mapping")
router.register(r"discoveries", GitHubDeploymentDiscoveryViewSet, basename="github-discovery")

urlpatterns = [
    path("oauth/init/", GitHubOAuthInitView.as_view(), name="github-oauth-init"),
    path("oauth/callback/", GitHubOAuthCallbackView.as_view(), name="github-oauth-callback"),
    path("connect-pat/", GitHubConnectPATView.as_view(), name="github-connect-pat"),
    path("status/", GitHubIntegrationStatusView.as_view(), name="github-status"),
    path("", include(router.urls)),
]
