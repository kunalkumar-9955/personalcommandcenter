import tempfile
from pathlib import Path

import pytest
from django.test import TestCase

from apps.github_integration.discovery import (
    _extract_provider_hint_from_target_url,
    identify_provider_from_url,
)
from apps.projects.classifier import classify_project
from apps.projects.models import Project, ProjectLocalSource, TechnicalClassification


class TestDiscoveryHelpers(TestCase):
    def test_identify_provider_from_url(self):
        assert identify_provider_from_url("https://tour-recommender.vercel.app") == "vercel"
        assert identify_provider_from_url("https://my-api.onrender.com/health") == "render"
        assert identify_provider_from_url("https://demo.netlify.app") == "netlify"
        assert identify_provider_from_url("https://kunalkumar-9955.github.io/portfolio") == "github_pages"
        assert identify_provider_from_url("https://site.pages.dev") == "cloudflare_pages"
        assert identify_provider_from_url("https://github.com/vercel/next.js") is None

    def test_extract_provider_hint_without_guessing(self):
        hint, name = _extract_provider_hint_from_target_url(
            "vercel", "https://vercel.com/kunals-team/my-app/98ab12"
        )
        assert hint == "kunals-team"
        assert name == "my-app"

        # Generic URL without team segment must not guess
        hint2, name2 = _extract_provider_hint_from_target_url(
            "vercel", "https://vercel.com/deployments/abc123"
        )
        assert hint2 == ""
        assert name2 == ""


@pytest.mark.django_db
class TestTechnicalClassifier:
    def test_docs_only_folder_with_technical_name_is_non_technical(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "python_notes.md").write_text("# Notes\nprint('hi')")
            (Path(tmpdir) / "syllabus.pdf").write_bytes(b"%PDF-1.4")

            project = Project.objects.create(friendly_name="python_notes")
            ProjectLocalSource.objects.create(
                project=project,
                folder_name="python_notes",
                local_path=tmpdir,
                location_source="other",
                is_accessible=True,
            )

            res = classify_project(project)
            project.refresh_from_db()
            assert res["classification"] == TechnicalClassification.DOCUMENTATION_NOTES
            assert project.is_technical is False

    def test_web_application_detected_from_package_json(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "package.json").write_text(
                '{"name": "app", "dependencies": {"next": "15.0.0", "react": "19.0.0"}}'
            )
            (Path(tmpdir) / "index.tsx").write_text("export default function App() { return null; }")

            project = Project.objects.create(friendly_name="My Web Portal")
            ProjectLocalSource.objects.create(
                project=project,
                folder_name="my-web-portal",
                local_path=tmpdir,
                location_source="other",
                has_package_json=True,
                is_accessible=True,
            )

            res = classify_project(project)
            project.refresh_from_db()
            assert res["classification"] == TechnicalClassification.WEB_APPLICATION
            assert project.is_technical is True

    def test_ai_ml_project_detected_from_requirements(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "requirements.txt").write_text("torch==2.4.0\nlangchain==0.3.0\n")
            (Path(tmpdir) / "train.py").write_text("import torch\n")

            project = Project.objects.create(friendly_name="rag_assistant")
            ProjectLocalSource.objects.create(
                project=project,
                folder_name="rag_assistant",
                local_path=tmpdir,
                location_source="other",
                has_requirements_txt=True,
                is_accessible=True,
            )

            res = classify_project(project)
            assert res["classification"] == TechnicalClassification.AI_ML_PROJECT
            assert res["is_technical"] is True

    def test_manual_override_preserved_across_rescan(self):
        project = Project.objects.create(
            friendly_name="Important Tool",
            technical_classification=TechnicalClassification.DEVELOPER_TOOL,
            is_technical=True,
            classification_is_manual=True,
            classification_reason="Manual override",
        )
        res = classify_project(project, repo_files=["README.md"], readme_text="# Doc only")
        project.refresh_from_db()
        assert res["skipped_manual"] is True
        assert project.technical_classification == TechnicalClassification.DEVELOPER_TOOL
        assert project.is_technical is True


@pytest.mark.django_db
class TestProviderAccountCreationSafety:
    def test_vercel_identity_handles_null_name_and_email(self, client):
        from unittest.mock import MagicMock, patch
        from django.contrib.auth.models import User
        from rest_framework_simplejwt.tokens import RefreshToken
        from apps.deployments.models import ProviderAccount

        user = User.objects.create_user(username="vc_null_user", password="Password123!")
        token = str(RefreshToken.for_user(user).access_token)

        mock_user_resp = MagicMock(ok=True, status_code=200)
        mock_user_resp.json.return_value = {
            "user": {"uid": "u_null_123", "email": None, "name": None, "username": "kunal-alt"}
        }
        mock_teams_resp = MagicMock(ok=True, status_code=200)
        mock_teams_resp.json.return_value = {"teams": []}

        with patch("apps.deployments.providers.vercel.VercelProvider.authenticate", return_value=True), \
             patch("apps.deployments.views._dispatch_account_sync"), \
             patch("requests.get", side_effect=[mock_user_resp, mock_teams_resp]):
            resp = client.post(
                "/api/deployments/accounts/",
                data={"provider": "vercel", "api_token": "Bearer vcp_test_token_1234567890", "account_label": "Alt"},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {token}",
            )

        assert resp.status_code == 201, resp.content
        acct = ProviderAccount.objects.get(user=user, account_id="u_null_123")
        assert acct.account_name == "kunal-alt"
        assert acct.account_email == ""
        assert acct.get_api_token() == "vcp_test_token_1234567890"

    def test_vercel_team_scoped_token_authenticates_on_user_403(self):
        from unittest.mock import patch
        from apps.deployments.providers.vercel import VercelPermissionError, VercelProvider

        vc = VercelProvider("vcp_team_scoped_123456")

        def fake_get(path, params=None, raise_on_error=False):
            if path == "/v2/user":
                raise VercelPermissionError("Forbidden", status_code=403)
            if path == "/v2/teams":
                return {"teams": [{"id": "team_abc", "name": "My Team"}]}
            if path == "/v9/projects":
                return {"projects": []}
            return None

        with patch.object(vc, "_get", side_effect=fake_get):
            assert vc.authenticate() is True


@pytest.mark.django_db
class TestDeployedClassificationAndAccountPreference:
    def test_discovered_deployment_moves_project_from_github_only_to_deployed(self):
        from apps.github_integration.models import (
            DeploymentDiscoveryStatus,
            GitHubDeploymentDiscovery,
            GitRepository,
        )
        from apps.projects.models import ProjectStatus

        proj = Project.objects.create(friendly_name="Introvert")
        repo = GitRepository.objects.create(
            github_id=999001,
            owner="kunalkumar-9955",
            name="Introvert",
            full_name="kunalkumar-9955/Introvert",
            html_url="https://github.com/kunalkumar-9955/Introvert",
            project=proj,
            is_active=True,
        )
        assert proj.recompute_status() == ProjectStatus.GITHUB_ONLY

        GitHubDeploymentDiscovery.objects.create(
            repository=repo,
            provider="vercel",
            evidence_key="introvert-alpha.vercel.app",
            status=DeploymentDiscoveryStatus.ACCOUNT_CONNECTION_REQUIRED,
            deployment_url="https://introvert-alpha.vercel.app",
            is_url_live=True,
            is_account_unknown=True,
            connection_required=True,
        )
        assert proj.recompute_status() == ProjectStatus.GITHUB_DEPLOYED

    def test_preferred_vercel_account_selects_kunalkr42011(self):
        from django.contrib.auth.models import User
        from apps.agent.analyzer import _select_preferred_provider_account
        from apps.deployments.models import ProviderAccount

        u = User.objects.create_user(username="pref_u", password="Password123!")
        ProviderAccount.objects.create(
            user=u,
            provider="vercel",
            account_id="a1",
            account_email="alt@gmail.com",
            status="active",
            is_active=True,
        )
        k_acc = ProviderAccount.objects.create(
            user=u,
            provider="vercel",
            account_id="a2",
            account_email="kunalkr42011@gmail.com",
            status="active",
            is_active=True,
        )
        selected = _select_preferred_provider_account("vercel")
        assert selected is not None
        assert selected.id == k_acc.id
