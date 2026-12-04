"""
Project Command Center - URL Configuration
"""

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core.views import SystemHealthView
from apps.github_integration.views import GitHubOAuthCallbackView, GitHubIntegrationStatusView

urlpatterns = [
    # Admin
    path("admin/", admin.site.urls),
    # System Health Check
    path("api/health/", SystemHealthView.as_view(), name="system-health-root"),
    # API docs
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    # API routes
    path("api/auth/", include("apps.authentication.urls")),
    path("api/projects/", include("apps.projects.urls")),
    path("api/github/", include("apps.github_integration.urls")),
    path("api/deployments/", include("apps.deployments.urls")),
    path("api/scanner/", include("apps.scanner.urls")),
    path("api/sync/", include("apps.sync.urls")),
    path("api/system/", include("apps.core.urls")),
    path("api/webhooks/", include("apps.webhooks.urls")),
    path("api/agent/", include("apps.agent.urls")),
    # Integration & Callback aliases to ensure external redirects and alternate routes never 404
    path(
        "api/auth/github/callback/",
        GitHubOAuthCallbackView.as_view(),
        name="github-oauth-callback-legacy",
    ),
    path(
        "api/integrations/github/status/",
        GitHubIntegrationStatusView.as_view(),
        name="github-status-alias",
    ),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
