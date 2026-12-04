from django.contrib import admin
from .models import GitRepository, ProjectRepositoryMapping, GitHubUserIntegration


@admin.register(GitRepository)
class GitRepositoryAdmin(admin.ModelAdmin):
    list_display = [
        "full_name", "owner", "name", "is_private", "is_active",
        "project", "pushed_at",
    ]
    list_filter = ["is_private", "is_fork", "is_archived", "is_active"]
    search_fields = ["name", "owner", "full_name", "description"]
    readonly_fields = ["id", "github_id", "created_at", "updated_at"]
    raw_id_fields = ["project"]


@admin.register(ProjectRepositoryMapping)
class ProjectRepositoryMappingAdmin(admin.ModelAdmin):
    list_display = [
        "project", "repository", "match_method",
        "confidence", "is_confirmed", "is_rejected",
    ]
    list_filter = ["match_method", "is_confirmed", "is_rejected"]
    search_fields = ["project__friendly_name", "repository__full_name"]
    readonly_fields = ["id", "created_at", "updated_at"]
    raw_id_fields = ["project", "repository"]
    actions = ["confirm_mappings", "reject_mappings"]

    def confirm_mappings(self, request, queryset):
        from django.utils import timezone
        queryset.update(is_confirmed=True, is_rejected=False, confirmed_at=timezone.now())
    confirm_mappings.short_description = "Confirm selected mappings"

    def reject_mappings(self, request, queryset):
        queryset.update(is_confirmed=False, is_rejected=True)
    reject_mappings.short_description = "Reject selected mappings"


@admin.register(GitHubUserIntegration)
class GitHubUserIntegrationAdmin(admin.ModelAdmin):
    list_display = ["user", "github_username", "is_active", "last_used_at"]
    list_filter = ["is_active"]
    search_fields = ["github_username", "user__username"]
    readonly_fields = ["created_at", "updated_at", "last_used_at"]
    exclude = ["_access_token"]  # Never show token in admin
