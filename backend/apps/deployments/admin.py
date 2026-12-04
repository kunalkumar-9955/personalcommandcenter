from django.contrib import admin
from django.utils.html import format_html
from .models import Deployment, ProviderAccount, ProviderCredential


@admin.register(ProviderAccount)
class ProviderAccountAdmin(admin.ModelAdmin):
    list_display = [
        "display_name", "provider", "account_email",
        "status_badge", "is_active", "last_sync_at",
    ]
    list_filter = ["provider", "status", "is_active"]
    search_fields = ["account_email", "account_name", "account_label", "team_name"]
    readonly_fields = [
        "id", "created_at", "updated_at",
        "last_verified_at", "last_sync_at", "last_successful_sync_at",
        "retry_count",
    ]
    exclude = ["_api_token"]  # Never show token
    actions = ["mark_active", "mark_disabled"]

    def status_badge(self, obj):
        colors = {
            "active": "#10b981",
            "auth_failed": "#ef4444",
            "pending": "#f59e0b",
            "disabled": "#6b7280",
        }
        color = colors.get(obj.status, "#6b7280")
        return format_html(
            '<span style="background:{};color:white;padding:2px 8px;border-radius:4px;font-size:11px">{}</span>',
            color, obj.get_status_display(),
        )
    status_badge.short_description = "Status"

    def mark_active(self, request, queryset):
        queryset.update(status="active", is_active=True, last_error="")
    mark_active.short_description = "Mark selected accounts as Active"

    def mark_disabled(self, request, queryset):
        queryset.update(status="disabled", is_active=False)
    mark_disabled.short_description = "Disable selected accounts"


@admin.register(Deployment)
class DeploymentAdmin(admin.ModelAdmin):
    list_display = [
        "provider_project_name", "provider", "provider_account_email",
        "project", "status", "production_url", "deployed_at",
    ]
    list_filter = ["provider", "status", "is_active", "is_primary"]
    search_fields = [
        "provider_project_name", "production_url",
        "project__friendly_name", "provider_account_email",
    ]
    readonly_fields = ["id", "created_at", "updated_at"]
    raw_id_fields = ["project", "provider_account"]


@admin.register(ProviderCredential)
class ProviderCredentialAdmin(admin.ModelAdmin):
    list_display = ["user", "provider", "is_active", "last_verified_at"]
    list_filter = ["provider", "is_active"]
    search_fields = ["user__username"]
    readonly_fields = ["created_at", "updated_at", "last_verified_at"]
    exclude = ["_api_token"]
