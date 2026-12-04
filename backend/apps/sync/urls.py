from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    SyncStatusView,
    SyncAllView,
    SyncGitHubView,
    SyncDeploymentsView,
    SyncHistoryViewSet,
    SyncEventListView,
)

router = DefaultRouter()
router.register(r"history", SyncHistoryViewSet, basename="sync-history")

urlpatterns = [
    path("status/", SyncStatusView.as_view(), name="sync-status"),
    path("all/", SyncAllView.as_view(), name="sync-all"),
    path("github/", SyncGitHubView.as_view(), name="sync-github"),
    path("deployments/", SyncDeploymentsView.as_view(), name="sync-deployments"),
    path("events/", SyncEventListView.as_view(), name="sync-events"),
    path("", include(router.urls)),
]
