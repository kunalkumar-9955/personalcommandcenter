"""
URL routing for core system endpoints.
"""

from django.urls import path
from .views import SystemHealthView, SystemSettingsView, AuditLogListView

urlpatterns = [
    path("health/", SystemHealthView.as_view(), name="system-health"),
    path("settings/", SystemSettingsView.as_view(), name="system-settings"),
    path("audit-logs/", AuditLogListView.as_view(), name="system-audit-logs"),
]
