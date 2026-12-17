from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import uuid


class Migration(migrations.Migration):

    dependencies = [
        ("projects", "0003_project_automation_excluded_at_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ProjectKnowledge",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("profile", models.JSONField(blank=True, default=dict)),
                ("manual_fields", models.JSONField(blank=True, default=list)),
                ("verified_sources", models.JSONField(blank=True, default=list)),
                ("last_refreshed_at", models.DateTimeField(blank=True, null=True)),
                ("last_refreshed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
                ("project", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="knowledge", to="projects.project")),
            ],
        ),
        migrations.CreateModel(
            name="ProjectDocumentationVersion",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("version", models.PositiveIntegerField()),
                ("profile", models.JSONField(blank=True, default=dict)),
                ("manual_fields", models.JSONField(blank=True, default=list)),
                ("change_summary", models.CharField(blank=True, max_length=255)),
                ("source", models.CharField(default="manual", max_length=32)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
                ("project", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="documentation_versions", to="projects.project")),
            ],
            options={
                "ordering": ["-version"],
                "unique_together": {("project", "version")},
            },
        ),
    ]
