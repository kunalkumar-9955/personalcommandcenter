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


class RenderAPIError(Exception):
    """Base error for Render API communication failures."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


class RenderAuthError(RenderAPIError):
    """401 Unauthorized — Render token invalid or expired."""


class RenderPermissionError(RenderAPIError):
    """403 Forbidden — Render token lacks access."""


class RenderNotFoundError(RenderAPIError):
    """404 Not Found — Render resource missing."""


class RenderRateLimitError(RenderAPIError):
    """429 Too Many Requests — Render API rate limit exceeded."""


class RenderProvider(DeploymentProviderBase):
    """
    Render integration.
    Retrieves owners, services (web services, static sites, workers, etc.),
    and deployment history with cursor pagination and explicit error reporting.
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

    def _extract_error_message(self, response: requests.Response) -> str:
        try:
            body = response.json()
            if isinstance(body, dict) and body.get("message"):
                return str(body["message"])
        except ValueError:
            pass
        return response.reason or f"HTTP {response.status_code}"

    def _get(
        self,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        raise_on_error: bool = False,
    ) -> Optional[Any]:
        url = f"{RENDER_API_BASE}{path}"
        try:
            response = self._session.get(url, params=params or {}, timeout=30)
        except requests.Timeout as exc:
            logger.error("Render: request timeout for %s", path)
            if raise_on_error:
                raise RenderAPIError(f"Render API request timed out on {path}") from exc
            return None
        except requests.RequestException as exc:
            logger.error("Render: network error for %s: %s", path, type(exc).__name__)
            if raise_on_error:
                raise RenderAPIError(f"Network error contacting Render API on {path}: {type(exc).__name__}") from exc
            return None

        if response.status_code == 401:
            msg = self._extract_error_message(response)
            logger.error("Render: 401 authentication failed on %s: %s", path, msg)
            raise RenderAuthError(f"Render authentication failed (401): {msg}", status_code=401)

        if response.status_code == 403:
            msg = self._extract_error_message(response)
            logger.warning("Render: 403 permission error on %s: %s", path, msg)
            if raise_on_error:
                raise RenderPermissionError(f"Render permission denied (403) on {path}: {msg}", status_code=403)
            return None

        if response.status_code == 404:
            msg = self._extract_error_message(response)
            logger.warning("Render: 404 resource not found on %s: %s", path, msg)
            if raise_on_error:
                raise RenderNotFoundError(f"Render resource not found (404) on {path}: {msg}", status_code=404)
            return None

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After", "")
            msg = self._extract_error_message(response)
            suffix = f" (retry after {retry_after}s)" if retry_after else ""
            logger.warning("Render: 429 rate limited on %s%s", path, suffix)
            if raise_on_error:
                raise RenderRateLimitError(
                    f"Render API rate limit exceeded (429){suffix}: {msg}",
                    status_code=429,
                )
            return None

        if not response.ok:
            msg = self._extract_error_message(response)
            logger.error("Render: HTTP %s on %s: %s", response.status_code, path, msg)
            if raise_on_error:
                raise RenderAPIError(
                    f"Render API error ({response.status_code}) on {path}: {msg}",
                    status_code=response.status_code,
                )
            return None

        try:
            return response.json()
        except ValueError as exc:
            logger.error("Render: invalid JSON response on %s", path)
            if raise_on_error:
                raise RenderAPIError(f"Invalid JSON returned by Render API on {path}") from exc
            return None

    def _paginate(
        self,
        path: str,
        list_key: Optional[str] = None,
        base_params: Optional[Dict[str, Any]] = None,
        max_pages: int = 50,
    ) -> List[Dict[str, Any]]:
        """Paginate Render v1 cursor endpoints (`cursor` returned on list items or wrapper)."""
        items: List[Dict[str, Any]] = []
        params: Dict[str, Any] = {"limit": 100}
        if base_params:
            params.update({k: v for k, v in base_params.items() if v is not None and v != ""})

        cursor = None
        seen_cursors = set()
        for _ in range(max_pages):
            req_params = dict(params)
            if cursor:
                req_params["cursor"] = cursor

            data = self._get(path, params=req_params, raise_on_error=True)
            if not data:
                break

            if isinstance(data, list):
                batch = data
                next_cursor = batch[-1].get("cursor") if batch and isinstance(batch[-1], dict) else None
                if len(batch) < req_params["limit"]:
                    items.extend(batch)
                    break
            elif isinstance(data, dict):
                batch = data.get(list_key, []) if list_key else []
                next_cursor = data.get("cursor")
            else:
                raise RenderAPIError(f"Unexpected response format from Render API on {path}")

            if not batch:
                break
            items.extend(batch)

            if not next_cursor or next_cursor in seen_cursors:
                break
            seen_cursors.add(next_cursor)
            cursor = next_cursor

        return items

    def authenticate(self) -> bool:
        try:
            data = self._get("/owners", raise_on_error=True)
            return data is not None
        except (RenderAuthError, RenderPermissionError):
            return False

    def list_owners(self) -> List[Dict[str, Any]]:
        raw = self._paginate("/owners")
        return [item.get("owner", item) for item in raw if isinstance(item, dict)]

    def list_raw_services(self) -> List[Dict[str, Any]]:
        return self._paginate("/services", list_key="services")

    def list_projects(self) -> List[Dict[str, Any]]:
        """Return all Render services."""
        all_services = self.list_raw_services()
        return [self._serialize_service(s) for s in all_services]

    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        data = self._get(f"/services/{project_id}", raise_on_error=False)
        if data:
            return self._serialize_service(data)
        return None

    def list_raw_deploys(self, project_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        data = self._get(f"/services/{project_id}/deploys", params={"limit": limit}, raise_on_error=True)
        if not data:
            return []
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return data.get("deploys", [])
        return []

    def list_deployments(self, project_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        items = self.list_raw_deploys(project_id, limit=limit)
        return [self._serialize_deploy(d) for d in items]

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
        if project and project.get("github_repo_owner") and project.get("github_repo_name"):
            return {
                "owner": project["github_repo_owner"],
                "name": project["github_repo_name"],
                "url": project["github_repo_url"],
            }
        return None

    def fetch_sync_bundle(self, preferred_team_id: str = "") -> Dict[str, Any]:
        """Fetch all Render services and recent deploys across the account."""
        owners = []
        owner_names: Dict[str, str] = {}
        try:
            owners = self.list_owners()
            for o in owners:
                if o.get("id"):
                    owner_names[o["id"]] = o.get("name") or o.get("email") or o["id"]
        except RenderPermissionError:
            pass

        raw_services = self.list_raw_services()
        serialized_services: List[Dict[str, Any]] = []
        normalized_deployments: List[Dict[str, Any]] = []
        individual_deployments: List[Dict[str, Any]] = []
        skipped_projects: List[Dict[str, Any]] = []
        warnings: List[str] = []
        seen_service_ids = set()
        seen_deploy_ids = set()

        for raw in raw_services:
            service = raw.get("service", raw) if isinstance(raw, dict) else {}
            sid = service.get("id") or ""
            if not sid or sid in seen_service_ids:
                continue
            seen_service_ids.add(sid)

            deploys_raw: List[Dict[str, Any]] = []
            try:
                deploys_raw = self.list_raw_deploys(sid, limit=20)
            except RenderAPIError as exc:
                warnings.append(f"Could not fetch deploys for Render service '{service.get('name', sid)}': {exc}")

            latest_deploy = deploys_raw[0].get("deploy", deploys_raw[0]) if deploys_raw else None
            owner_id = service.get("ownerId") or ""
            serialized = self._serialize_service(
                raw,
                latest_deploy=latest_deploy,
                team_id=owner_id,
                team_name=owner_names.get(owner_id, ""),
            )
            serialized_services.append(serialized)

            for d_wrap in deploys_raw:
                dep = d_wrap.get("deploy", d_wrap) if isinstance(d_wrap, dict) else {}
                did = dep.get("id") or ""
                if not did or did in seen_deploy_ids:
                    continue
                seen_deploy_ids.add(did)
                commit = dep.get("commit") if isinstance(dep.get("commit"), dict) else {}
                created_at_str = dep.get("finishedAt") or dep.get("createdAt") or dep.get("updatedAt")
                dep_at = None
                if created_at_str:
                    try:
                        dep_at = datetime.fromisoformat(str(created_at_str).replace("Z", "+00:00"))
                    except ValueError:
                        pass
                individual_deployments.append(
                    {
                        "provider": "render",
                        "external_deployment_id": did,
                        "external_project_id": sid,
                        "target": "production",
                        "status": self._normalize_status(dep.get("status") or serialized["status"]),
                        "deployment_url": serialized.get("production_url", ""),
                        "commit_sha": (commit.get("id") or "")[:40],
                        "commit_message": (commit.get("message") or "")[:512],
                        "deployed_at": dep_at,
                    }
                )

            if serialized["has_deployment"]:
                normalized_deployments.append(serialized)
            else:
                skipped_projects.append(
                    {
                        "provider_project_id": sid,
                        "provider_project_name": service.get("name", ""),
                        "reason": "no_deployments",
                    }
                )

        return {
            "owners": owners,
            "projects_discovered": len(serialized_services),
            "deployments_discovered": len(individual_deployments),
            "projects": serialized_services,
            "deployments": normalized_deployments,
            "individual_deployments": individual_deployments,
            "skipped_projects": skipped_projects,
            "warnings": warnings,
        }

    def sync(self) -> List[Dict[str, Any]]:
        return self.fetch_sync_bundle()["deployments"]

    def _serialize_service(
        self,
        data: Dict[str, Any],
        latest_deploy: Optional[Dict[str, Any]] = None,
        team_id: str = "",
        team_name: str = "",
    ) -> Dict[str, Any]:
        service = data.get("service", data) if isinstance(data, dict) else {}

        repo = service.get("repo", "") or ""
        github_owner = None
        github_repo_name = None
        github_url = None

        if repo and "github.com" in repo:
            from apps.core.utils import parse_github_url
            parsed = parse_github_url(repo)
            if parsed:
                github_owner, github_repo_name = parsed
                github_url = f"https://github.com/{github_owner}/{github_repo_name}"

        details = service.get("serviceDetails") or {}
        if not isinstance(details, dict):
            details = {}

        service_url = details.get("url", "") or ""
        if service_url and not service_url.startswith("http"):
            service_url = f"https://{service_url}"

        service_type = (service.get("type") or "").lower()
        deployment_type = "frontend" if service_type == "static_site" else "backend"

        raw_status = (
            (latest_deploy or {}).get("status")
            or details.get("buildDeployStatus")
            or service.get("status")
            or "unknown"
        )
        normalized_status = self._normalize_status(raw_status)
        if service.get("suspended") == "suspended":
            normalized_status = "suspended"

        updated_at_str = (
            (latest_deploy or {}).get("finishedAt")
            or (latest_deploy or {}).get("createdAt")
            or service.get("updatedAt")
        )
        deployed_at = None
        if updated_at_str:
            try:
                deployed_at = datetime.fromisoformat(str(updated_at_str).replace("Z", "+00:00"))
            except ValueError:
                pass

        commit = (latest_deploy or {}).get("commit") if isinstance(latest_deploy, dict) else {}
        if not isinstance(commit, dict):
            commit = {}

        has_deployment = bool(latest_deploy) or bool(service_url and normalized_status in {"live", "ready", "building", "failed", "deactivated", "suspended"})

        return {
            "provider": "render",
            "provider_project_id": service.get("id", ""),
            "provider_project_name": service.get("name", ""),
            "provider_deployment_id": (latest_deploy or {}).get("id", ""),
            "has_deployment": has_deployment,
            "deployment_type": deployment_type,
            "resource_type": service_type or "service",
            "team_id": team_id or service.get("ownerId", "") or "",
            "team_name": team_name or "",
            "production_url": service_url,
            "production_domain": service_url.replace("https://", "").replace("http://", "").rstrip("/") if service_url else "",
            "status": normalized_status,
            "deployed_at": deployed_at,
            "commit_sha": (commit.get("id") or "")[:40],
            "commit_message": (commit.get("message") or "")[:512],
            "github_repo_owner": github_owner or "",
            "github_repo_name": github_repo_name or "",
            "github_repo_url": github_url or "",
        }

    def _serialize_deploy(self, data: Dict[str, Any]) -> Dict[str, Any]:
        deploy = data.get("deploy", data) if isinstance(data, dict) else {}
        created_at_str = deploy.get("createdAt")
        deployed_at = None
        if created_at_str:
            try:
                deployed_at = datetime.fromisoformat(str(created_at_str).replace("Z", "+00:00"))
            except ValueError:
                pass

        return {
            "id": deploy.get("id", ""),
            "status": self._normalize_status(deploy.get("status", "unknown")),
            "url": "",
            "created_at": deployed_at,
        }
