from rest_framework import serializers
from .models import GitRepository, ProjectRepositoryMapping, GitHubUserIntegration


class GitRepositorySerializer(serializers.ModelSerializer):
    class Meta:
        model = GitRepository
        fields = [
            "id",
            "github_id",
            "owner",
            "name",
            "full_name",
            "html_url",
            "description",
            "is_private",
            "is_fork",
            "is_archived",
            "default_branch",
            "pushed_at",
            "primary_language",
            "topics",
            "stargazers_count",
            "is_active",
            "created_at",
            "updated_at",
        ]


class ProjectRepositoryMappingSerializer(serializers.ModelSerializer):
    repository = GitRepositorySerializer(read_only=True)
    repository_id = serializers.UUIDField(write_only=True, required=False)

    class Meta:
        model = ProjectRepositoryMapping
        fields = [
            "id",
            "project",
            "repository",
            "repository_id",
            "match_method",
            "confidence",
            "match_reason",
            "is_confirmed",
            "is_rejected",
            "confirmed_at",
            "created_at",
        ]
        read_only_fields = ["project", "confidence", "match_method", "match_reason"]


class GitHubIntegrationSerializer(serializers.ModelSerializer):
    class Meta:
        model = GitHubUserIntegration
        fields = [
            "id",
            "github_username",
            "github_email",
            "github_avatar_url",
            "token_scopes",
            "is_active",
            "last_used_at",
            "created_at",
        ]
        # Never expose the token
