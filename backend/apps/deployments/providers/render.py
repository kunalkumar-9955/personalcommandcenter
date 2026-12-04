"""
Render deployment provider integration.
Uses Render REST API v1.
"""

import logging
from typing import List, Optional, Dict, Any
from datetime import datetime
import requests

from .base import DeploymentProviderBase

logger = logging.getLogger(__name__)

RENDER_API_BASE = "https://api.render.com/v1"


class RenderProvider(DeploymentProviderBase):
    """
    Render integration.
    Retrieves services (web services, static sites, etc.) and deployment state.
    """

    PROVIDER_NAME = "render"

    def __init__(self, api_token: str):
        super().__init__(api_token)
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {api_token}",
                "Accept": "application/json",
            }
        )

    def _get(self, path: str, params: Dict = None) -> Optional[Any]:
        try:
            url = f"{RENDER_API_BASE}{path}"
            response = self._session.get(url, params=params or {}, timeout=30)
            if response.status_code == 401:
                logger.error("Render: authentication failed")
                raise RenderAuthError("Render authentication failed")
            response.raise_for_status()
            return response.json()
        except requests.Timeout:
            logger.error(f"Render: timeout for {path}")
            return None
        except requests.RequestException as e:
            logger.error(f"Render: request failed for {path}: {e}")
            return None

    def authenticate(self) -> bool:
        try:
            # Render doesn't have a dedicated /me endpoint — check owner
            data = self._get("/owners")
            return data is not None
        except RenderAuthError:
            return False

    def list_projects(self) -> List[Dict[str, Any]]:
        """Return all Render services."""
        all_services = []
        params = {"limit": 100}
        cursor = None

        while True:
            if cursor:
                params["cursor"] = cursor
            data = self._get("/services", params=params)
            if not data:
                break

            services = data if isinstance(data, list) else data.get("services", [])
            all_services.extend(services)

            # Check for next cursor
            if isinstance(data, list) and len(data) == 100:
                # May have more, but no explicit cursor returned
                break
            elif isinstance(data, dict):
                cursor = data.get("cursor")
                if not cursor:
                    break
            else:
                break

        return [self._serialize_service(s) for s in all_services]

    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        data = self._get(f"/services/{project_id}")
        if data:
            return self._serialize_service(data)
        return None

    def list_deployments(self, project_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        data = self._get(f"/services/{project_id}/deploys", params={"limit": limit})
        if data:
            items = data if isinstance(data, list) else data.get("deploys", [])
            return [self._serialize_deploy(d) for d in items]
        return []

    def get_latest_deployment(self, project_id: str) -> Optional[Dict[str, Any]]:
        deployments = self.list_deployments(project_id, limit=1)
        return deployments[0] if deployments else None

    def get_production_domain(self, project_id: str) -> Optional[str]:
        project = self.get_project(project_id)
        if project:
            return project.get("production_url")
        return None

    def get_deployment_status(self, project_id: str) -> str:
        project = self.get_project(project_id)
        if project:
            return project.get("status", "unknown")
        return "unknown"

    def get_repository_connection(self, project_id: str) -> Optional[Dict[str, Any]]:
        project = self.get_project(project_id)
        if project:
            return project.get("github_connection")
        return None

    def sync(self) -> List[Dict[str, Any]]:
        return self.list_projects()

    def _serialize_service(self, data: Dict) -> Dict[str, Any]:
        # Handle both wrapped and unwrapped responses
        service = data.get("service", data)

        repo = service.get("repo", "")
        github_owner = None
        github_repo_name = None
        github_url = None

        if repo and "github.com" in repo:
            from apps.core.utils import parse_github_url
            parsed = parse_github_url(repo)
            if parsed:
                github_owner, github_repo_name = parsed
                github_url = f"https://github.com/{github_owner}/{github_repo_name}"

        service_url = service.get("serviceDetails", {}).get("url", "")
        if service_url and not service_url.startswith("http"):
            service_url = f"https://{service_url}"

        raw_status = service.get("serviceDetails", {}).get("buildDeployStatus") or service.get("status", "unknown")
        normalized_status = self._normalize_status(raw_status)

        updated_at_str = service.get("updatedAt")
        deployed_at = None
        if updated_at_str:
            try:
                deployed_at = datetime.fromisoformat(updated_at_str.replace("Z", "+00:00"))
            except ValueError:
                pass

        return {
            "provider": "render",
            "provider_project_id": service.get("id", ""),
            "provider_project_name": service.get("name", ""),
            "production_url": service_url,
            "production_domain": service_url.replace("https://", "").rstrip("/") if service_url else "",
            "status": normalized_status,
            "deployed_at": deployed_at,
            "commit_sha": "",
            "commit_message": "",
            "github_repo_owner": github_owner or "",
            "github_repo_name": github_repo_name or "",
            "github_repo_url": github_url or "",
        }

    def _serialize_deploy(self, data: Dict) -> Dict[str, Any]:
        deploy = data.get("deploy", data)
        created_at_str = deploy.get("createdAt")
        deployed_at = None
        if created_at_str:
            try:
                deployed_at = datetime.fromisoformat(created_at_str.replace("Z", "+00:00"))
            except ValueError:
                pass

        return {
            "id": deploy.get("id", ""),
            "status": self._normalize_status(deploy.get("status", "unknown")),
            "url": "",
            "created_at": deployed_at,
        }


class RenderAuthError(Exception):
    pass
