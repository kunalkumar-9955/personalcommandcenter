"""
URL routing for AI Agent API.
"""

from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import AgentOverviewView, AgentTaskViewSet

router = DefaultRouter()
router.register(r"tasks", AgentTaskViewSet, basename="agent-tasks")

urlpatterns = [
    path("overview/", AgentOverviewView.as_view(), name="agent-overview"),
    path("analyze/", AgentTaskViewSet.as_view({"post": "analyze"}), name="agent-analyze"),
    path("one-click/", AgentTaskViewSet.as_view({"post": "one_click"}), name="agent-one-click"),
    path("by-project/", AgentTaskViewSet.as_view({"get": "by_project"}), name="agent-by-project"),
    path("", include(router.urls)),
]
