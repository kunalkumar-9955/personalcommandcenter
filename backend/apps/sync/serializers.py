from rest_framework import serializers
from .models import SyncJob, SyncEvent, WebhookEvent


class SyncEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = SyncEvent
        fields = [
            "id",
            "event_type",
            "message",
            "project_id",
            "project_name",
            "metadata",
            "created_at",
        ]


class SyncJobSerializer(serializers.ModelSerializer):
    events = SyncEventSerializer(many=True, read_only=True)
    duration_seconds = serializers.SerializerMethodField()

    class Meta:
        model = SyncJob
        fields = [
            "id",
            "job_type",
            "status",
            "started_at",
            "completed_at",
            "error_message",
            "retry_count",
            "items_checked",
            "items_created",
            "items_updated",
            "items_failed",
            "duration_seconds",
            "events",
            "created_at",
        ]

    def get_duration_seconds(self, obj):
        return obj.duration_seconds()


class SyncStatusSerializer(serializers.Serializer):
    last_github_sync = serializers.DateTimeField(allow_null=True)
    last_vercel_sync = serializers.DateTimeField(allow_null=True)
    last_netlify_sync = serializers.DateTimeField(allow_null=True)
    last_render_sync = serializers.DateTimeField(allow_null=True)
    last_local_scan = serializers.DateTimeField(allow_null=True)
    is_syncing = serializers.BooleanField()
    github_connected = serializers.BooleanField(default=False)
    github_status = serializers.CharField(required=False, allow_blank=True, default="")
    github_username = serializers.CharField(required=False, allow_null=True, default=None)
    provider_health = serializers.DictField(default=dict)
    sources = serializers.ListField(required=False, default=list)
