"""
Vercel deployment provider integration.
Uses Vercel REST API v9.
"""

import logging
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone as dt_timezone
import requests

from .base import DeploymentProviderBase

logger = logging.getLogger(__name__)

VERCEL_API_BASE = "https://api.vercel.com"


class VercelProvider(DeploymentProviderBase):
    """
    Vercel integration.
    Retrieves projects, deployments, and production URLs.
    """

    PROVIDER_NAME = "vercel"

    def __init__(self, api_token: str):
        super().__init__(api_token)
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {api_token}",
                "Content-Type": "application/json",
            }
        )

    def _get(self, path: str, params: Dict = None) -> Optional[Dict]:
        """Make a GET request to the Vercel API."""
        try:
            url = f"{VERCEL_API_BASE}{path}"
            response = self._session.get(url, params=params or {}, timeout=30)
            if response.status_code == 401:
                logger.error("Vercel: authentication failed — token may be expired")
                raise VercelAuthError("Vercel authentication failed")
            response.raise_for_status()
            return response.json()
        except requests.Timeout:
            logger.error(f"Vercel: request timeout for {path}")
            return None
        except requests.RequestException as e:
            logger.error(f"Vercel: request failed for {path}: {e}")
            return None

    def authenticate(self) -> bool:
        """Verify token by calling the user endpoint."""
        try:
            data = self._get("/v2/user")
            return data is not None and "user" in data
        except VercelAuthError:
            return False

    def list_projects(self) -> List[Dict[str, Any]]:
        """Return all Vercel projects."""
        all_projects = []
        params = {"limit": 100}

        while True:
            data = self._get("/v9/projects", params=params)
            if not data:
                break

            projects = data.get("projects", [])
            all_projects.extend(projects)

            # Pagination
            pagination = data.get("pagination", {})
            next_cursor = pagination.get("next")
            if next_cursor:
                params["until"] = next_cursor
            else:
                break

        return [self._serialize_project(p) for p in all_projects]

    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        data = self._get(f"/v9/projects/{project_id}")
        if data:
            return self._serialize_project(data)
        return None

    def list_deployments(self, project_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        data = self._get(f"/v6/deployments", params={"projectId": project_id, "limit": limit})
        if data:
            return [self._serialize_deployment(d) for d in data.get("deployments", [])]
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
        """Full sync returning normalized deployment data."""
        return self.list_projects()

    def _serialize_project(self, data: Dict) -> Dict[str, Any]:
        """Normalize a Vercel project response."""
        link = data.get("link", {})
        github_owner = None
        github_repo = None
        github_url = None

        if link.get("type") == "github":
            github_owner = link.get("org") or link.get("username")
            github_repo = link.get("repo")
            if github_owner and github_repo:
                github_url = f"https://github.com/{github_owner}/{github_repo}"

        # Production URL: prefer alias with highest priority
        production_url = None
        targets = data.get("targets", {})
        production_target = targets.get("production", {})
        if production_target:
            alias = production_target.get("alias", [])
            if alias:
                domain = alias[0] if not alias[0].startswith("http") else alias[0]
                production_url = f"https://{domain}" if not domain.startswith("http") else domain

        # Fallback: from project's alias
        if not production_url:
            aliases = data.get("alias", [])
            if aliases:
                a = aliases[0].get("domain", "") if isinstance(aliases[0], dict) else aliases[0]
                if a:
                    production_url = f"https://{a}" if not a.startswith("http") else a

        # Latest deployment status
        latest = data.get("latestDeployments", [])
        deploy_status = "unknown"
        deployed_at = None
        commit_sha = None

        if latest:
            ld = latest[0]
            deploy_status = self._normalize_status(ld.get("readyState", "unknown"))
            created_ts = ld.get("createdAt")
            if created_ts:
                deployed_at = datetime.fromtimestamp(created_ts / 1000, tz=dt_timezone.utc)
            meta = ld.get("meta", {})
            commit_sha = meta.get("githubCommitSha", "")

        return {
            "provider": "vercel",
            "provider_project_id": data.get("id", ""),
            "provider_project_name": data.get("name", ""),
            "production_url": production_url or "",
            "production_domain": production_url.replace("https://", "").rstrip("/") if production_url else "",
            "status": deploy_status,
            "deployed_at": deployed_at,
            "commit_sha": commit_sha or "",
            "github_repo_owner": github_owner or "",
            "github_repo_name": github_repo or "",
            "github_repo_url": github_url or "",
        }

    def _serialize_deployment(self, data: Dict) -> Dict[str, Any]:
        created_ts = data.get("createdAt")
        deployed_at = None
        if created_ts:
            deployed_at = datetime.fromtimestamp(created_ts / 1000, tz=dt_timezone.utc)

        return {
            "id": data.get("uid", ""),
            "status": self._normalize_status(data.get("readyState", "unknown")),
            "url": f"https://{data.get('url', '')}" if data.get("url") else "",
            "created_at": deployed_at,
        }


class VercelAuthError(Exception):
    pass
