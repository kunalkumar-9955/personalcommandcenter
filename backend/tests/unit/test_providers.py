"""
Tests for deployment provider integrations.
"""

import pytest
from unittest.mock import MagicMock, patch


class TestVercelProvider:
    def test_serialize_project_with_github_link(self):
        from apps.deployments.providers.vercel import VercelProvider

        provider = VercelProvider.__new__(VercelProvider)
        provider.api_token = "test-token"

        raw = {
            "id": "prj_abc123",
            "name": "my-app",
            "link": {
                "type": "github",
                "org": "testuser",
                "repo": "my-app",
            },
            "latestDeployments": [
                {
                    "readyState": "READY",
                    "createdAt": 1700000000000,
                    "meta": {"githubCommitSha": "abc1234"},
                }
            ],
            "targets": {},
            "alias": [{"domain": "my-app.vercel.app"}],
        }

        result = provider._serialize_project(raw)

        assert result["provider"] == "vercel"
        assert result["provider_project_id"] == "prj_abc123"
        assert result["provider_project_name"] == "my-app"
        assert result["github_repo_owner"] == "testuser"
        assert result["github_repo_name"] == "my-app"
        assert result["github_repo_url"] == "https://github.com/testuser/my-app"
        assert result["status"] == "ready"
        assert "my-app.vercel.app" in result["production_url"]

    def test_normalize_status_ready(self):
        from apps.deployments.providers.vercel import VercelProvider
        provider = VercelProvider.__new__(VercelProvider)
        assert provider._normalize_status("READY") == "ready"
        assert provider._normalize_status("ERROR") == "failed"
        assert provider._normalize_status("BUILDING") == "building"

    def test_no_github_link_produces_empty_github_fields(self):
        from apps.deployments.providers.vercel import VercelProvider

        provider = VercelProvider.__new__(VercelProvider)
        raw = {
            "id": "prj_xyz",
            "name": "standalone-app",
            "link": {},
            "latestDeployments": [],
            "targets": {},
        }
        result = provider._serialize_project(raw)
        assert result["github_repo_owner"] == ""
        assert result["github_repo_name"] == ""


class TestNetlifyProvider:
    def test_serialize_site_with_github(self):
        from apps.deployments.providers.netlify import NetlifyProvider

        provider = NetlifyProvider.__new__(NetlifyProvider)

        raw = {
            "id": "site_abc",
            "name": "my-netlify-site",
            "ssl_url": "https://my-netlify-site.netlify.app",
            "url": "http://my-netlify-site.netlify.app",
            "build_settings": {
                "repo_url": "https://github.com/testuser/my-repo",
            },
            "published_deploy": {
                "state": "ready",
                "commit_ref": "abc1234",
                "published_at": "2024-01-01T00:00:00Z",
            },
        }

        result = provider._serialize_site(raw)
        assert result["provider"] == "netlify"
        assert result["provider_project_id"] == "site_abc"
        assert result["github_repo_owner"] == "testuser"
        assert result["github_repo_name"] == "my-repo"
        assert result["status"] == "ready"


class TestRenderProvider:
    def test_normalize_live_status(self):
        from apps.deployments.providers.render import RenderProvider
        provider = RenderProvider.__new__(RenderProvider)
        assert provider._normalize_status("live") == "live"
        assert provider._normalize_status("build_in_progress") == "building"
        assert provider._normalize_status("build_failed") == "failed"

    def test_serialize_service(self):
        from apps.deployments.providers.render import RenderProvider

        provider = RenderProvider.__new__(RenderProvider)

        raw = {
            "id": "svc_abc",
            "name": "my-render-service",
            "repo": "https://github.com/testuser/my-project",
            "serviceDetails": {
                "url": "my-render-service.onrender.com",
                "buildDeployStatus": "live",
            },
            "updatedAt": "2024-01-01T00:00:00Z",
        }

        result = provider._serialize_service(raw)
        assert result["provider"] == "render"
        assert result["github_repo_owner"] == "testuser"
        assert result["github_repo_name"] == "my-project"
        assert result["status"] == "live"
