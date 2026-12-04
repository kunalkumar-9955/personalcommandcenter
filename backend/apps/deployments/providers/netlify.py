"""
Netlify deployment provider integration.
Uses Netlify REST API v1.
"""

import logging
from typing import List, Optional, Dict, Any
from datetime import datetime
import requests

from .base import DeploymentProviderBase

logger = logging.getLogger(__name__)

NETLIFY_API_BASE = "https://api.netlify.com/api/v1"


class NetlifyProvider(DeploymentProviderBase):
    """
    Netlify integration.
    Retrieves sites, deployments, and production URLs.
    """

    PROVIDER_NAME = "netlify"

    def __init__(self, api_token: str):
        super().__init__(api_token)
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {api_token}",
                "Content-Type": "application/json",
            }
        )

    def _get(self, path: str, params: Dict = None) -> Optional[Any]:
        try:
            url = f"{NETLIFY_API_BASE}{path}"
            response = self._session.get(url, params=params or {}, timeout=30)
            if response.status_code == 401:
                logger.error("Netlify: authentication failed")
                raise NetlifyAuthError("Netlify authentication failed")
            response.raise_for_status()
            return response.json()
        except requests.Timeout:
            logger.error(f"Netlify: timeout for {path}")
            return None
        except requests.RequestException as e:
            logger.error(f"Netlify: request failed for {path}: {e}")
            return None

    def authenticate(self) -> bool:
        try:
            data = self._get("/user")
            return data is not None and "id" in data
        except NetlifyAuthError:
            return False

    def list_projects(self) -> List[Dict[str, Any]]:
        """Return all Netlify sites."""
        data = self._get("/sites", params={"per_page": 200})
        if not data:
            return []
        return [self._serialize_site(s) for s in data]

    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        data = self._get(f"/sites/{project_id}")
        if data:
            return self._serialize_site(data)
        return None

    def list_deployments(self, project_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        data = self._get(f"/sites/{project_id}/deploys", params={"per_page": limit})
        if data:
            return [self._serialize_deploy(d) for d in data]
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
        latest = self.get_latest_deployment(project_id)
        if latest:
            return latest.get("status", "unknown")
        return "unknown"

    def get_repository_connection(self, project_id: str) -> Optional[Dict[str, Any]]:
        project = self.get_project(project_id)
        if project:
            return project.get("github_connection")
        return None

    def sync(self) -> List[Dict[str, Any]]:
        return self.list_projects()

    def _serialize_site(self, data: Dict) -> Dict[str, Any]:
        repo = data.get("build_settings", {})
        github_owner = None
        github_repo_name = None
        github_url = repo.get("repo_url", "")

        if github_url:
            from apps.core.utils import parse_github_url
            parsed = parse_github_url(github_url)
            if parsed:
                github_owner, github_repo_name = parsed

        ssl_url = data.get("ssl_url") or data.get("url") or ""
        production_domain = data.get("custom_domain") or data.get("default_domain", "")

        # Get latest deploy status
        published = data.get("published_deploy", {})
        status = self._normalize_status(published.get("state", "unknown"))
        deployed_at_str = published.get("published_at") or published.get("created_at")
        deployed_at = None
        if deployed_at_str:
            try:
                deployed_at = datetime.fromisoformat(deployed_at_str.replace("Z", "+00:00"))
            except ValueError:
                pass

        return {
            "provider": "netlify",
            "provider_project_id": data.get("id", ""),
            "provider_project_name": data.get("name", ""),
            "production_url": ssl_url,
            "production_domain": production_domain,
            "status": status,
            "deployed_at": deployed_at,
            "commit_sha": published.get("commit_ref", ""),
            "commit_message": published.get("title", ""),
            "github_repo_owner": github_owner or "",
            "github_repo_name": github_repo_name or "",
            "github_repo_url": github_url or "",
        }

    def _serialize_deploy(self, data: Dict) -> Dict[str, Any]:
        deployed_at_str = data.get("published_at") or data.get("created_at")
        deployed_at = None
        if deployed_at_str:
            try:
                deployed_at = datetime.fromisoformat(deployed_at_str.replace("Z", "+00:00"))
            except ValueError:
                pass

        return {
            "id": data.get("id", ""),
            "status": self._normalize_status(data.get("state", "unknown")),
            "url": data.get("ssl_url", ""),
            "created_at": deployed_at,
        }


class NetlifyAuthError(Exception):
    pass
