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


class NetlifyAPIError(Exception):
    """Base error for Netlify API communication failures."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


class NetlifyAuthError(NetlifyAPIError):
    """401 Unauthorized — Netlify token invalid or expired."""


class NetlifyPermissionError(NetlifyAPIError):
    """403 Forbidden — Netlify token lacks permission."""


class NetlifyNotFoundError(NetlifyAPIError):
    """404 Not Found — Netlify resource missing."""


class NetlifyRateLimitError(NetlifyAPIError):
    """429 Too Many Requests — Netlify API rate limit reached."""


class NetlifyProvider(DeploymentProviderBase):
    """
    Netlify integration.
    Retrieves sites, deployments, and production URLs across multiple pages.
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

    def _extract_error_message(self, response: requests.Response) -> str:
        try:
            body = response.json()
            if isinstance(body, dict) and body.get("message"):
                return str(body["message"])
        except ValueError:
            pass
        return response.reason or f"HTTP {response.status_code}"

    def _request(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        raise_on_error: bool = False,
    ) -> Optional[requests.Response]:
        try:
            response = self._session.get(url, params=params or {}, timeout=30)
        except requests.Timeout as exc:
            logger.error("Netlify: request timeout for %s", url)
            if raise_on_error:
                raise NetlifyAPIError("Netlify API request timed out") from exc
            return None
        except requests.RequestException as exc:
            logger.error("Netlify: network error for %s: %s", url, type(exc).__name__)
            if raise_on_error:
                raise NetlifyAPIError(f"Network error contacting Netlify API: {type(exc).__name__}") from exc
            return None

        if response.status_code == 401:
            msg = self._extract_error_message(response)
            logger.error("Netlify: 401 authentication failed: %s", msg)
            raise NetlifyAuthError(f"Netlify authentication failed (401): {msg}", status_code=401)

        if response.status_code == 403:
            msg = self._extract_error_message(response)
            logger.warning("Netlify: 403 permission error: %s", msg)
            if raise_on_error:
                raise NetlifyPermissionError(f"Netlify permission denied (403): {msg}", status_code=403)
            return None

        if response.status_code == 404:
            msg = self._extract_error_message(response)
            logger.warning("Netlify: 404 resource not found: %s", msg)
            if raise_on_error:
                raise NetlifyNotFoundError(f"Netlify resource not found (404): {msg}", status_code=404)
            return None

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After", "")
            msg = self._extract_error_message(response)
            suffix = f" (retry after {retry_after}s)" if retry_after else ""
            logger.warning("Netlify: 429 rate limited%s", suffix)
            if raise_on_error:
                raise NetlifyRateLimitError(
                    f"Netlify API rate limit exceeded (429){suffix}: {msg}",
                    status_code=429,
                )
            return None

        if not response.ok:
            msg = self._extract_error_message(response)
            logger.error("Netlify: HTTP %s: %s", response.status_code, msg)
            if raise_on_error:
                raise NetlifyAPIError(
                    f"Netlify API error ({response.status_code}): {msg}",
                    status_code=response.status_code,
                )
            return None

        return response

    def _get(
        self,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        raise_on_error: bool = False,
    ) -> Optional[Any]:
        resp = self._request(f"{NETLIFY_API_BASE}{path}", params=params, raise_on_error=raise_on_error)
        if not resp:
            return None
        try:
            return resp.json()
        except ValueError as exc:
            logger.error("Netlify: invalid JSON response on %s", path)
            if raise_on_error:
                raise NetlifyAPIError(f"Invalid JSON returned by Netlify API on {path}") from exc
            return None

    def _paginate_list(self, path: str, per_page: int = 100, max_pages: int = 50) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        next_url: Optional[str] = f"{NETLIFY_API_BASE}{path}"
        params: Optional[Dict[str, Any]] = {"per_page": per_page, "page": 1}

        for _ in range(max_pages):
            if not next_url:
                break
            resp = self._request(next_url, params=params, raise_on_error=True)
            if not resp:
                break
            try:
                batch = resp.json()
            except ValueError as exc:
                raise NetlifyAPIError(f"Invalid JSON returned by Netlify API on {path}") from exc
            if not isinstance(batch, list):
                raise NetlifyAPIError(f"Unexpected response format from Netlify API on {path}")
            items.extend(batch)

            next_link = resp.links.get("next", {}).get("url") if hasattr(resp, "links") else None
            if next_link:
                next_url = next_link
                params = None  # next_link already encodes query parameters
            elif len(batch) == per_page and params is not None:
                params["page"] += 1
            else:
                break

        return items

    def authenticate(self) -> bool:
        try:
            data = self._get("/user", raise_on_error=True)
            return isinstance(data, dict) and "id" in data
        except (NetlifyAuthError, NetlifyPermissionError):
            return False

    def get_user_info(self) -> Optional[Dict[str, Any]]:
        """Return official authenticated Netlify user profile from /user."""
        try:
            data = self._get("/user", raise_on_error=True)
            return data if isinstance(data, dict) else None
        except NetlifyAPIError:
            return None

    def list_accounts(self) -> List[Dict[str, Any]]:
        """Return official Netlify teams/accounts accessible to the token."""
        try:
            data = self._get("/accounts", raise_on_error=True)
            return data if isinstance(data, list) else []
        except NetlifyAPIError:
            return []

    def list_raw_sites(self) -> List[Dict[str, Any]]:
        return self._paginate_list("/sites", per_page=100)

    def list_projects(self) -> List[Dict[str, Any]]:
        """Return all Netlify sites."""
        sites = self.list_raw_sites()
        return [self._serialize_site(s) for s in sites]

    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        data = self._get(f"/sites/{project_id}", raise_on_error=False)
        if data:
            return self._serialize_site(data)
        return None

    def list_raw_deploys(self, project_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        data = self._get(f"/sites/{project_id}/deploys", params={"per_page": limit}, raise_on_error=True)
        return data if isinstance(data, list) else []

    def list_deployments(self, project_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        data = self.list_raw_deploys(project_id, limit=limit)
        return [self._serialize_deploy(d) for d in data]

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
        if project and project.get("github_repo_owner") and project.get("github_repo_name"):
            return {
                "owner": project["github_repo_owner"],
                "name": project["github_repo_name"],
                "url": project["github_repo_url"],
            }
        return None

    def fetch_sync_bundle(self, preferred_team_id: str = "") -> Dict[str, Any]:
        """Fetch all Netlify sites and recent deployments with full error visibility."""
        user_info = self.get_user_info()
        accounts_info = self.list_accounts()
        raw_sites = self.list_raw_sites()
        serialized_sites: List[Dict[str, Any]] = []
        normalized_deployments: List[Dict[str, Any]] = []
        individual_deployments: List[Dict[str, Any]] = []
        skipped_projects: List[Dict[str, Any]] = []
        warnings: List[str] = []

        for site in raw_sites:
            sid = site.get("id") or ""
            if not sid:
                continue

            deploys_raw: List[Dict[str, Any]] = []
            try:
                deploys_raw = self.list_raw_deploys(sid, limit=25)
            except NetlifyAPIError as exc:
                warnings.append(f"Could not fetch deploys for Netlify site '{site.get('name', sid)}': {exc}")

            latest_deploy = deploys_raw[0] if deploys_raw else None
            serialized = self._serialize_site(site, latest_deploy=latest_deploy)
            serialized_sites.append(serialized)

            for dep in deploys_raw:
                did = dep.get("id") or ""
                if not did:
                    continue
                dep_at_str = dep.get("published_at") or dep.get("created_at")
                dep_at = None
                if dep_at_str:
                    try:
                        dep_at = datetime.fromisoformat(str(dep_at_str).replace("Z", "+00:00"))
                    except ValueError:
                        pass
                individual_deployments.append(
                    {
                        "provider": "netlify",
                        "external_deployment_id": did,
                        "external_project_id": sid,
                        "target": dep.get("context") or "production",
                        "status": self._normalize_status(dep.get("state", "unknown")),
                        "deployment_url": dep.get("ssl_url") or dep.get("deploy_ssl_url") or serialized.get("production_url", ""),
                        "commit_sha": (dep.get("commit_ref") or "")[:40],
                        "commit_message": (dep.get("title") or "")[:512],
                        "deployed_at": dep_at,
                    }
                )

            if serialized["has_deployment"]:
                normalized_deployments.append(serialized)
            else:
                skipped_projects.append(
                    {
                        "provider_project_id": sid,
                        "provider_project_name": site.get("name", ""),
                        "reason": "no_deployments",
                    }
                )

        return {
            "user": user_info or {},
            "accounts": accounts_info,
            "projects_discovered": len(serialized_sites),
            "deployments_discovered": len(individual_deployments),
            "projects": serialized_sites,
            "deployments": normalized_deployments,
            "individual_deployments": individual_deployments,
            "skipped_projects": skipped_projects,
            "warnings": warnings,
        }

    def sync(self) -> List[Dict[str, Any]]:
        return self.fetch_sync_bundle()["deployments"]

    def _serialize_site(
        self,
        data: Dict[str, Any],
        latest_deploy: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        repo = data.get("build_settings") or {}
        if not isinstance(repo, dict):
            repo = {}
        github_owner = None
        github_repo_name = None
        github_url = repo.get("repo_url", "") or ""

        if github_url:
            from apps.core.utils import parse_github_url
            parsed = parse_github_url(github_url)
            if parsed:
                github_owner, github_repo_name = parsed

        ssl_url = data.get("ssl_url") or data.get("url") or ""
        production_domain = data.get("custom_domain") or data.get("default_domain", "") or ""

        published = data.get("published_deploy") or latest_deploy or {}
        if not isinstance(published, dict):
            published = {}
        raw_state = published.get("state", "unknown")
        status = self._normalize_status(raw_state)
        deployed_at_str = published.get("published_at") or published.get("created_at")
        deployed_at = None
        if deployed_at_str:
            try:
                deployed_at = datetime.fromisoformat(str(deployed_at_str).replace("Z", "+00:00"))
            except ValueError:
                pass

        deploy_id = published.get("id") or ""
        has_deployment = bool(deploy_id) or bool(data.get("published_deploy"))

        return {
            "provider": "netlify",
            "provider_project_id": data.get("id", ""),
            "provider_project_name": data.get("name", ""),
            "provider_deployment_id": deploy_id,
            "has_deployment": has_deployment,
            "deployment_type": "frontend",
            "resource_type": "site",
            "team_id": data.get("account_slug", "") or "",
            "team_name": data.get("account_name", "") or "",
            "production_url": ssl_url,
            "production_domain": production_domain,
            "status": status,
            "deployed_at": deployed_at,
            "commit_sha": (published.get("commit_ref") or "")[:40],
            "commit_message": (published.get("title") or "")[:512],
            "github_repo_owner": github_owner or "",
            "github_repo_name": github_repo_name or "",
            "github_repo_url": github_url or "",
        }

    def _serialize_deploy(self, data: Dict[str, Any]) -> Dict[str, Any]:
        deployed_at_str = data.get("published_at") or data.get("created_at")
        deployed_at = None
        if deployed_at_str:
            try:
                deployed_at = datetime.fromisoformat(str(deployed_at_str).replace("Z", "+00:00"))
            except ValueError:
                pass

        return {
            "id": data.get("id", ""),
            "status": self._normalize_status(data.get("state", "unknown")),
            "url": data.get("ssl_url", ""),
            "created_at": deployed_at,
        }
