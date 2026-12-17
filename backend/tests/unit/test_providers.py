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

    def test_pagination_and_team_scopes_and_skip_zero_deployments(self):
        from apps.deployments.providers.vercel import VercelProvider

        provider = VercelProvider("test-token")

        responses = {
            ("/v2/user", None, None): {
                "user": {"id": "usr_1", "username": "u1", "defaultTeamId": ""}
            },
            ("/v2/teams", None, None): {
                "teams": [{"id": "team_1", "name": "Team One", "slug": "team-one"}],
                "pagination": {"next": None},
            },
            ("/v9/projects", None, None): {
                "projects": [
                    {
                        "id": "prj_1",
                        "name": "web-app",
                        "framework": "nextjs",
                        "link": {"type": "github", "org": "u1", "repo": "web-app"},
                        "targets": {"production": {"alias": ["web-app.vercel.app"]}},
                    }
                ],
                "pagination": {"next": 111},
            },
            ("/v9/projects", None, 111): {
                "projects": [
                    {
                        "id": "prj_empty",
                        "name": "never-deployed",
                        "framework": "vite",
                        "link": {},
                        "latestDeployments": [],
                    }
                ],
                "pagination": {"next": None},
            },
            ("/v6/deployments", None, None): {
                "deployments": [
                    {
                        "uid": "dpl_1",
                        "projectId": "prj_1",
                        "readyState": "READY",
                        "target": "production",
                        "createdAt": 1700000000000,
                        "url": "web-app-1.vercel.app",
                        "meta": {"githubCommitSha": "abc123", "githubCommitMessage": "init"},
                    }
                ],
                "pagination": {"next": 222},
            },
            ("/v6/deployments", None, 222): {
                "deployments": [
                    {
                        "uid": "dpl_2",
                        "projectId": "prj_1",
                        "readyState": "READY",
                        "target": "preview",
                        "createdAt": 1699999000000,
                        "url": "web-app-prev.vercel.app",
                    }
                ],
                "pagination": {"next": None},
            },
            ("/v9/projects", "team_1", None): {
                "projects": [
                    {
                        "id": "prj_api",
                        "name": "service-api",
                        "rootDirectory": "backend",
                        "link": {},
                    }
                ],
                "pagination": {"next": None},
            },
            ("/v6/deployments", "team_1", None): {
                "deployments": [
                    {
                        "uid": "dpl_api_1",
                        "projectId": "prj_api",
                        "readyState": "READY",
                        "target": "production",
                        "createdAt": 1700000500000,
                        "url": "service-api.vercel.app",
                    }
                ],
                "pagination": {"next": None},
            },
        }

        def fake_get(path, params=None, raise_on_error=False):
            params = params or {}
            key = (path, params.get("teamId"), params.get("until"))
            return responses[key]

        provider._get = fake_get
        bundle = provider.fetch_sync_bundle()

        assert bundle["projects_discovered"] == 3
        assert bundle["deployments_discovered"] == 3
        assert len(bundle["deployments"]) == 2
        assert len(bundle["skipped_projects"]) == 1
        assert bundle["skipped_projects"][0]["provider_project_id"] == "prj_empty"

        by_id = {d["provider_project_id"]: d for d in bundle["deployments"]}
        assert by_id["prj_1"]["provider_deployment_id"] == "dpl_1"
        assert by_id["prj_1"]["deployment_type"] == "frontend"
        assert by_id["prj_1"]["commit_message"] == "init"
        assert by_id["prj_api"]["provider_deployment_id"] == "dpl_api_1"
        assert by_id["prj_api"]["deployment_type"] == "backend"
        assert by_id["prj_api"]["team_id"] == "team_1"

    def test_error_handling_raises_specific_exceptions(self):
        import pytest
        from apps.deployments.providers.vercel import (
            VercelProvider,
            VercelAuthError,
            VercelPermissionError,
            VercelNotFoundError,
            VercelRateLimitError,
        )

        provider = VercelProvider("test-token")

        for status_code, exc_cls in [
            (401, VercelAuthError),
            (403, VercelPermissionError),
            (404, VercelNotFoundError),
            (429, VercelRateLimitError),
        ]:
            resp = MagicMock()
            resp.status_code = status_code
            resp.ok = False
            resp.reason = "Error"
            resp.headers = {"Retry-After": "10"}
            resp.json.return_value = {"error": {"message": f"HTTP {status_code}"}}
            provider._session.get = MagicMock(return_value=resp)

            with pytest.raises(exc_cls):
                provider._get("/v9/projects", raise_on_error=True)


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

    def test_render_cursor_pagination_and_deploys_bundle(self):
        from apps.deployments.providers.render import RenderProvider

        provider = RenderProvider("test-token")

        def fake_get(path, params=None, raise_on_error=False):
            params = params or {}
            if path == "/owners":
                return [{"owner": {"id": "own_1", "name": "Kunal", "email": "k@example.com"}}]
            if path == "/services":
                cursor = params.get("cursor")
                if not cursor:
                    return [
                        {
                            "cursor": "cur_1",
                            "service": {
                                "id": "srv_api",
                                "name": "backend-api",
                                "type": "web_service",
                                "ownerId": "own_1",
                                "repo": "https://github.com/u1/app",
                                "serviceDetails": {"url": "backend-api.onrender.com", "buildDeployStatus": "live"},
                            },
                        }
                    ] * 100
                return [
                    {
                        "cursor": "cur_2",
                        "service": {
                            "id": "srv_empty",
                            "name": "empty-worker",
                            "type": "background_worker",
                            "ownerId": "own_1",
                            "repo": "",
                            "serviceDetails": {},
                        },
                    }
                ]
            if path == "/services/srv_api/deploys":
                return [{"deploy": {"id": "dep_r1", "status": "live", "createdAt": "2026-01-01T00:00:00Z"}}]
            if path == "/services/srv_empty/deploys":
                return []
            return []

        provider._get = fake_get
        bundle = provider.fetch_sync_bundle()
        assert bundle["projects_discovered"] == 2
        assert bundle["deployments_discovered"] == 1
        assert len(bundle["deployments"]) == 1
        assert bundle["deployments"][0]["deployment_type"] == "backend"
        assert bundle["deployments"][0]["provider_deployment_id"] == "dep_r1"
        assert len(bundle["skipped_projects"]) == 1

    def test_netlify_pagination_and_bundle(self):
        from apps.deployments.providers.netlify import NetlifyProvider

        provider = NetlifyProvider("test-token")

        resp1 = MagicMock()
        resp1.status_code = 200
        resp1.ok = True
        resp1.json.return_value = [
            {
                "id": "site_1",
                "name": "site-one",
                "ssl_url": "https://site-one.netlify.app",
                "build_settings": {"repo_url": "https://github.com/u1/site-one"},
                "published_deploy": {"id": "dep_n1", "state": "ready", "published_at": "2026-01-01T00:00:00Z"},
            }
        ]
        resp1.links = {"next": {"url": "https://api.netlify.com/api/v1/sites?page=2"}}

        resp2 = MagicMock()
        resp2.status_code = 200
        resp2.ok = True
        resp2.json.return_value = [
            {
                "id": "site_empty",
                "name": "site-empty",
                "ssl_url": "",
                "build_settings": {},
                "published_deploy": {},
            }
        ]
        resp2.links = {}

        dep_resp1 = MagicMock()
        dep_resp1.status_code = 200
        dep_resp1.ok = True
        dep_resp1.json.return_value = [
            {"id": "dep_n1", "state": "ready", "ssl_url": "https://site-one.netlify.app", "created_at": "2026-01-01T00:00:00Z"}
        ]
        dep_resp2 = MagicMock()
        dep_resp2.status_code = 200
        dep_resp2.ok = True
        dep_resp2.json.return_value = []

        def fake_session_get(url, params=None, timeout=30):
            if url.endswith("/sites") and params and params.get("page") == 1:
                return resp1
            if "page=2" in url:
                return resp2
            if "/sites/site_1/deploys" in url:
                return dep_resp1
            if "/sites/site_empty/deploys" in url:
                return dep_resp2
            return dep_resp2

        provider._session.get = fake_session_get
        bundle = provider.fetch_sync_bundle()
        assert bundle["projects_discovered"] == 2
        assert bundle["deployments_discovered"] == 1
        assert len(bundle["deployments"]) == 1
        assert bundle["deployments"][0]["provider_deployment_id"] == "dep_n1"
        assert len(bundle["skipped_projects"]) == 1
