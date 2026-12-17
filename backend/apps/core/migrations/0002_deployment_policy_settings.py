from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0002_alter_auditlog_event_type"),
    ]

    operations = [
        migrations.AddField(
            model_name="systemsettings",
            name="default_deployment_provider",
            field=models.CharField(
                choices=[
                    ("cloudflare", "Cloudflare"),
                    ("vercel", "Vercel"),
                    ("netlify", "Netlify"),
                    ("render", "Render"),
                ],
                default="cloudflare",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="deployment_policy",
            field=models.CharField(
                choices=[("free_only", "Free Only"), ("approval_required", "Approval Required")],
                default="free_only",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="auto_paid_upgrade_enabled",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="systemsettings",
            name="auto_paid_resource_creation_enabled",
            field=models.BooleanField(default=False),
        ),
    ]
