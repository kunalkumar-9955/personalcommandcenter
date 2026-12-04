from django.contrib import admin
from django.utils.html import format_html
from .models import Project, ProjectLocalSource, ProjectTag, ProjectStatusHistory


class ProjectLocalSourceInline(admin.TabularInline):
    model = ProjectLocalSource
    extra = 0
    readonly_fields = ["created_at", "updated_at", "last_scanned_at"]
    fields = [
        "local_path", "folder_name", "has_git", "git_remote_url",
        "detected_frameworks", "is_accessible", "last_scanned_at",
    ]


class ProjectStatusHistoryInline(admin.TabularInline):
    model = ProjectStatusHistory
    extra = 0
    readonly_fields = ["changed_at"]
    fields = ["from_status", "to_status", "reason", "changed_at"]
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = [
        "friendly_name", "status_badge", "is_archived",
        "last_synced_at", "created_at",
    ]
    list_filter = ["status", "is_archived", "project_type"]
    search_fields = ["friendly_name", "notes"]
    readonly_fields = ["id", "created_at", "updated_at", "last_synced_at"]
    inlines = [ProjectLocalSourceInline, ProjectStatusHistoryInline]
    actions = ["archive_projects", "restore_projects", "recompute_status"]

    def status_badge(self, obj):
        colors = {
            "local_only": "#f59e0b",
            "github_only": "#3b82f6",
            "github_deployed": "#10b981",
            "needs_review": "#ef4444",
            "archived": "#6b7280",
        }
        color = colors.get(obj.status, "#6b7280")
        return format_html(
            '<span style="background:{};color:white;padding:2px 8px;border-radius:4px;font-size:11px">{}</span>',
            color,
            obj.get_status_display(),
        )
    status_badge.short_description = "Status"

    def archive_projects(self, request, queryset):
        from django.utils import timezone
        queryset.update(is_archived=True, archived_at=timezone.now(), status="archived")
    archive_projects.short_description = "Archive selected projects"

    def restore_projects(self, request, queryset):
        queryset.update(is_archived=False, archived_at=None)
        for project in queryset:
            project.recompute_status()
    restore_projects.short_description = "Restore selected projects"

    def recompute_status(self, request, queryset):
        for project in queryset:
            project.recompute_status()
    recompute_status.short_description = "Recompute status for selected projects"


@admin.register(ProjectLocalSource)
class ProjectLocalSourceAdmin(admin.ModelAdmin):
    list_display = ["local_path", "project", "has_git", "is_accessible", "last_scanned_at"]
    list_filter = ["has_git", "is_accessible"]
    search_fields = ["local_path", "project__friendly_name"]
    readonly_fields = ["created_at", "updated_at"]


@admin.register(ProjectTag)
class ProjectTagAdmin(admin.ModelAdmin):
    list_display = ["name", "color"]
    search_fields = ["name"]
