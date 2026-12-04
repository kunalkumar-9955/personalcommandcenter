from django.contrib import admin
from .models import AuditLog, SystemSettings


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ["event_type", "user", "description", "ip_address", "created_at"]
    list_filter = ["event_type", "created_at"]
    search_fields = ["description", "user__username"]
    readonly_fields = ["id", "created_at", "updated_at"]
    ordering = ["-created_at"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(SystemSettings)
class SystemSettingsAdmin(admin.ModelAdmin):
    list_display = ["sync_github_interval", "sync_deployment_interval", "theme"]
    fieldsets = [
        ("Sync Intervals", {
            "fields": ["sync_github_interval", "sync_deployment_interval", "sync_full_interval"],
        }),
        ("Scanner", {
            "fields": ["scanner_root_directories", "scanner_ignored_directories", "scanner_max_depth"],
        }),
        ("UI", {
            "fields": ["theme", "notifications_enabled"],
        }),
    ]
