from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("deployments", "0003_deployment_resource_type_deployment_team_id_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="provideraccount",
            name="provider",
            field=models.CharField(
                choices=[
                    ("vercel", "Vercel"),
                    ("netlify", "Netlify"),
                    ("render", "Render"),
                    ("cloudflare", "Cloudflare"),
                    ("other", "Other"),
                ],
                db_index=True,
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="deployment",
            name="provider",
            field=models.CharField(
                choices=[
                    ("vercel", "Vercel"),
                    ("netlify", "Netlify"),
                    ("render", "Render"),
                    ("cloudflare", "Cloudflare"),
                    ("other", "Other"),
                ],
                db_index=True,
                max_length=20,
            ),
        ),
    ]
