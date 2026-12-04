from django.contrib import admin
from .models import SyncJob, SyncEvent, WebhookEvent


class SyncEventInline(admin.TabularInline):
    model = SyncEvent
    extra = 0
    readonly_fields = ["created_at"]
    fields = ["event_type", "message", "project_name", "created_at"]
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(SyncJob)
class SyncJobAdmin(admin.ModelAdmin):
    list_display = [
        "job_type", "status", "items_checked",
        "items_created", "items_updated", "started_at", "completed_at",
    ]
    list_filter = ["job_type", "status"]
    readonly_fields = [
        "id", "created_at", "updated_at",
        "started_at", "completed_at",
    ]
    inlines = [SyncEventInline]
    search_fields = ["error_message", "celery_task_id"]


@admin.register(SyncEvent)
class SyncEventAdmin(admin.ModelAdmin):
    list_display = ["event_type", "message", "project_name", "created_at"]
    list_filter = ["event_type"]
    search_fields = ["message", "project_name"]
    readonly_fields = ["id", "created_at"]


@admin.register(WebhookEvent)
class WebhookEventAdmin(admin.ModelAdmin):
    list_display = [
        "provider", "event_type", "signature_valid",
        "processed", "created_at",
    ]
    list_filter = ["provider", "processed", "signature_valid"]
    readonly_fields = ["id", "created_at", "updated_at"]
    search_fields = ["event_type", "provider"]
