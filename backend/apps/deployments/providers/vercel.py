"""
Vercel deployment provider integration.
Uses Vercel REST API (v2 user/teams, v9 projects, v6 deployments).
"""

import logging
from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime, timezone as dt_timezone
import requests

from .base import DeploymentProviderBase

logger = logging.getLogger(__name__)

VERCEL_API_BASE = "https://api.vercel.com"

FRONTEND_FRAMEWORKS = {
    "nextjs", "vite", "create-react-app", "gatsby", "remix", "astro",
    "nuxtjs", "svelte", "sveltekit", "sveltekit-1", "vue", "angular",
    "solidstart", "preact", "ember", "docusaurus", "docusaurus-2",
    "hugo", "eleventy", "jekyll", "parcel", "gridsome", "blitzjs",
    "storybook", "umijs", "ionic-react", "ionic-angular",
}

BACKEND_FRAMEWORKS = {
    "fastapi", "flask", "django", "express", "nestjs", "hono",
    "koa", "fastify", "sanic", "tornado", "rails", "laravel",
    "gin", "fiber",
}


class VercelAPIError(Exception):
    """Base error for Vercel API communication failures."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


class VercelAuthError(VercelAPIError):
    """401 Unauthorized — token invalid or expired."""


class VercelPermissionError(VercelAPIError):
    """403 Forbidden — token lacks required scope or team access."""


class VercelNotFoundError(VercelAPIError):
    """404 Not Found — endpoint or resource unavailable."""


class VercelRateLimitError(VercelAPIError):
    """429 Too Many Requests — Vercel API rate limit reached."""


class VercelProvider(DeploymentProviderBase):
    """
    Vercel integration.
    Retrieves teams, projects, deployments, and production URLs across
    both personal and accessible team scopes with full pagination.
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

    def _extract_error_message(self, response: requests.Response) -> str:
        try:
            body = response.json()
            if isinstance(body, dict):
                err = body.get("error")
                if isinstance(err, dict) and err.get("message"):
                    return str(err["message"])
                if body.get("message"):
                    return str(body["message"])
        except ValueError:
            pass
        return response.reason or f"HTTP {response.status_code}"

    def _get(
        self,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        raise_on_error: bool = False,
    ) -> Optional[Dict[str, Any]]:
        """Make a GET request to the Vercel API with explicit error handling."""
        url = f"{VERCEL_API_BASE}{path}"
        try:
            response = self._session.get(url, params=params or {}, timeout=30)
        except requests.Timeout as exc:
            logger.error("Vercel: request timeout for %s", path)
            if raise_on_error:
                raise VercelAPIError(f"Vercel API request timed out on {path}") from exc
            return None
        except requests.RequestException as exc:
            logger.error("Vercel: network error for %s: %s", path, type(exc).__name__)
            if raise_on_error:
                raise VercelAPIError(f"Network error contacting Vercel API on {path}: {type(exc).__name__}") from exc
            return None

        if response.status_code == 401:
            msg = self._extract_error_message(response)
            logger.error("Vercel: 401 authentication failed on %s: %s", path, msg)
            raise VercelAuthError(f"Vercel authentication failed (401): {msg}", status_code=401)

        if response.status_code == 403:
            msg = self._extract_error_message(response)
            logger.warning("Vercel: 403 permission error on %s: %s", path, msg)
            if raise_on_error:
                raise VercelPermissionError(f"Vercel permission denied (403) on {path}: {msg}", status_code=403)
            return None

        if response.status_code == 404:
            msg = self._extract_error_message(response)
            logger.warning("Vercel: 404 resource not found on %s: %s", path, msg)
            if raise_on_error:
                raise VercelNotFoundError(f"Vercel resource not found (404) on {path}: {msg}", status_code=404)
            return None

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After", "")
            msg = self._extract_error_message(response)
            suffix = f" (retry after {retry_after}s)" if retry_after else ""
            logger.warning("Vercel: 429 rate limited on %s%s", path, suffix)
            if raise_on_error:
                raise VercelRateLimitError(
                    f"Vercel API rate limit exceeded (429){suffix}: {msg}",
                    status_code=429,
                )
            return None

        if not response.ok:
            msg = self._extract_error_message(response)
            logger.error("Vercel: HTTP %s on %s: %s", response.status_code, path, msg)
            if raise_on_error:
                raise VercelAPIError(
                    f"Vercel API error ({response.status_code}) on {path}: {msg}",
                    status_code=response.status_code,
                )
            return None

        try:
            data = response.json()
        except ValueError as exc:
            logger.error("Vercel: invalid JSON response from %s", path)
            if raise_on_error:
                raise VercelAPIError(f"Invalid JSON returned by Vercel API on {path}") from exc
            return None

        if not isinstance(data, dict):
            logger.error("Vercel: unexpected non-object response from %s", path)
            if raise_on_error:
                raise VercelAPIError(f"Unexpected response format from Vercel API on {path}")
            return None

        return data

    def _paginate(
        self,
        path: str,
        list_key: str,
        base_params: Optional[Dict[str, Any]] = None,
        raise_on_error: bool = True,
    ) -> List[Dict[str, Any]]:
        """Paginate through a Vercel cursor-paginated endpoint using `pagination.next`."""
        items: List[Dict[str, Any]] = []
        params: Dict[str, Any] = {"limit": 100}
        if base_params:
            params.update({k: v for k, v in base_params.items() if v is not None and v != ""})

        seen_cursors = set()
        while True:
            data = self._get(path, params=params, raise_on_error=raise_on_error)
            if not data:
                break

            batch = data.get(list_key)
            if batch is None:
                if raise_on_error:
                    raise VercelAPIError(f"Vercel API response on {path} missing '{list_key}'")
                break
            if not isinstance(batch, list):
                raise VercelAPIError(f"Vercel API response on {path} returned invalid '{list_key}' format")

            items.extend(batch)

            pagination = data.get("pagination") or {}
            next_cursor = pagination.get("next") if isinstance(pagination, dict) else None
            if not next_cursor or next_cursor in seen_cursors:
                break
            seen_cursors.add(next_cursor)
            params["until"] = next_cursor

        return items

    def get_user_info(self) -> Optional[Dict[str, Any]]:
        """Return raw authenticated user payload from /v2/user, or None for team-scoped tokens."""
        try:
            data = self._get("/v2/user", raise_on_error=True)
        except VercelPermissionError:
            return None
        user = data.get("user") if data else None
        if user is not None and not isinstance(user, dict):
            raise VercelAPIError("Vercel /v2/user returned invalid user payload")
        return user

    def authenticate(self) -> bool:
        """Verify token via /v2/user, falling back to /v2/teams or /v9/projects for team tokens."""
        try:
            data = self._get("/v2/user", raise_on_error=True)
            if data is not None and isinstance(data.get("user"), dict):
                return True
        except VercelPermissionError:
            pass
        except VercelAuthError:
            return False

        try:
            teams = self.list_teams()
            for t in teams:
                tid = t.get("id")
                if tid:
                    self._get("/v9/projects", params={"teamId": tid, "limit": 1}, raise_on_error=True)
                    return True
            proj_data = self._get("/v9/projects", params={"limit": 1}, raise_on_error=True)
            return proj_data is not None
        except (VercelAuthError, VercelPermissionError):
            return False

    def list_teams(self) -> List[Dict[str, Any]]:
        """Return all Vercel teams accessible to this token."""
        try:
            return self._paginate("/v2/teams", "teams", raise_on_error=True)
        except VercelPermissionError as exc:
            logger.warning("Vercel: token cannot list teams (%s); proceeding with personal scope", exc)
            return []
        except VercelNotFoundError:
            return []

    def list_raw_projects(self, team_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return raw Vercel project objects from /v9/projects with pagination."""
        params = {"teamId": team_id} if team_id else None
        return self._paginate("/v9/projects", "projects", base_params=params, raise_on_error=True)

    def list_raw_deployments(
        self,
        project_id: Optional[str] = None,
        team_id: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Return raw Vercel deployment objects from /v6/deployments with pagination."""
        base_params: Dict[str, Any] = {}
        if project_id:
            base_params["projectId"] = project_id
        if team_id:
            base_params["teamId"] = team_id

        if limit is not None and limit <= 100:
            base_params["limit"] = limit
            data = self._get("/v6/deployments", params=base_params, raise_on_error=True)
            if not data:
                return []
            deployments = data.get("deployments")
            if not isinstance(deployments, list):
                raise VercelAPIError("Vercel /v6/deployments returned invalid 'deployments' format")
            return deployments

        return self._paginate("/v6/deployments", "deployments", base_params=base_params, raise_on_error=True)

    def list_projects(self, team_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return normalized Vercel projects across personal and team scopes."""
        if team_id:
            raw_projects = self.list_raw_projects(team_id=team_id)
            return [self._serialize_project(p) for p in raw_projects]

        bundle = self.fetch_sync_bundle()
        return bundle["projects"]

    def get_project(self, project_id: str, team_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        params = {"teamId": team_id} if team_id else None
        data = self._get(f"/v9/projects/{project_id}", params=params, raise_on_error=False)
        if data:
            return self._serialize_project(data)
        return None

    def list_deployments(
        self,
        project_id: Optional[str] = None,
        limit: int = 100,
        team_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        raw = self.list_raw_deployments(project_id=project_id, team_id=team_id, limit=limit)
        return [self._serialize_deployment(d) for d in raw]

    def get_latest_deployment(self, project_id: str) -> Optional[Dict[str, Any]]:
        deployments = self.list_deployments(project_id=project_id, limit=1)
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
        """
        Fetch all accessible projects and deployments across personal and team scopes.
        Does NOT count projects with zero deployments as deployments.
        """
        user_info = self.get_user_info()
        default_team_id = (user_info or {}).get("defaultTeamId") or ""

        teams = self.list_teams()
        team_names_by_id: Dict[str, str] = {}
        scopes: List[Tuple[str, str]] = [("", "personal")]
        seen_team_ids = {""}

        for team in teams:
            tid = team.get("id") or ""
            tname = team.get("name") or team.get("slug") or tid
            if tid:
                team_names_by_id[tid] = tname
            if tid and tid not in seen_team_ids:
                seen_team_ids.add(tid)
                scopes.append((tid, tname))

        for extra_tid in (preferred_team_id, default_team_id):
            if extra_tid and extra_tid not in seen_team_ids:
                seen_team_ids.add(extra_tid)
                scopes.append((extra_tid, extra_tid))

        projects_by_id: Dict[str, Tuple[Dict[str, Any], str]] = {}
        deployments_by_uid: Dict[str, Dict[str, Any]] = {}
        warnings: List[str] = []
        succeeded_scopes = 0

        for tid, scope_label in scopes:
            try:
                raw_projects = self.list_raw_projects(team_id=tid or None)
                raw_deployments = self.list_raw_deployments(team_id=tid or None)
                succeeded_scopes += 1
            except VercelPermissionError as exc:
                # Personal or another scope might still succeed; record access warning when more scopes remain
                if tid or len(scopes) > 1:
                    msg = f"Scope '{scope_label}' skipped: {exc}"
                    logger.warning("Vercel: %s", msg)
                    warnings.append(msg)
                    continue
                raise

            for proj in raw_projects:
                pid = proj.get("id")
                if not pid:
                    continue
                if pid not in projects_by_id:
                    projects_by_id[pid] = (proj, tid)
                elif tid and not projects_by_id[pid][1]:
                    # Preserve team association when project belongs to a team scope
                    projects_by_id[pid] = (proj, tid)

            for dep in raw_deployments:
                uid = dep.get("uid") or dep.get("id")
                if not uid:
                    continue
                if uid not in deployments_by_uid:
                    deployments_by_uid[uid] = dep

        if succeeded_scopes == 0:
            raise VercelPermissionError("Vercel token does not have permission to access any projects or deployments")

        # Group deployments by projectId
        deployments_by_project: Dict[str, List[Dict[str, Any]]] = {}
        for dep in deployments_by_uid.values():
            pid = dep.get("projectId") or ""
            if pid:
                deployments_by_project.setdefault(pid, []).append(dep)

        serialized_projects: List[Dict[str, Any]] = []
        normalized_deployments: List[Dict[str, Any]] = []
        skipped_projects: List[Dict[str, Any]] = []

        for pid, (proj, scope_tid) in projects_by_id.items():
            proj_deps = deployments_by_project.get(pid, [])

            # Safety check: if project reports hasDeployments but wasn't covered above, query project-scoped deployments
            if not proj_deps and proj.get("hasDeployments"):
                try:
                    extra_deps = self.list_raw_deployments(
                        project_id=pid,
                        team_id=scope_tid or None,
                        limit=20,
                    )
                    for dep in extra_deps:
                        uid = dep.get("uid") or dep.get("id")
                        if uid and uid not in deployments_by_uid:
                            deployments_by_uid[uid] = dep
                    proj_deps = [d for d in deployments_by_uid.values() if d.get("projectId") == pid]
                except VercelAPIError as exc:
                    warnings.append(f"Could not fetch deployments for project '{proj.get('name', pid)}': {exc}")

            # Fallback to embedded latestDeployments if /v6/deployments didn't include them
            if not proj_deps and proj.get("latestDeployments"):
                proj_deps = list(proj.get("latestDeployments") or [])

            serialized = self._serialize_project(
                proj,
                project_deployments=proj_deps,
                team_id=scope_tid,
                team_name=team_names_by_id.get(scope_tid, ""),
            )
            serialized_projects.append(serialized)

            if serialized["has_deployment"]:
                normalized_deployments.append(serialized)
            else:
                skipped_projects.append(
                    {
                        "provider_project_id": pid,
                        "provider_project_name": proj.get("name", ""),
                        "reason": "no_deployments",
                    }
                )

        individual_deployments: List[Dict[str, Any]] = []
        for dep in deployments_by_uid.values():
            uid = dep.get("uid") or dep.get("id") or ""
            pid = dep.get("projectId") or ""
            if not uid or not pid:
                continue
            created_ts = dep.get("createdAt") or dep.get("created")
            dep_at = (
                datetime.fromtimestamp(created_ts / 1000, tz=dt_timezone.utc)
                if created_ts
                else None
            )
            raw_url = dep.get("url") or ""
            meta = dep.get("meta") if isinstance(dep.get("meta"), dict) else {}
            individual_deployments.append(
                {
                    "provider": "vercel",
                    "external_deployment_id": uid,
                    "external_project_id": pid,
                    "target": dep.get("target") or "",
                    "status": self._normalize_status(dep.get("readyState") or dep.get("state") or "unknown"),
                    "deployment_url": raw_url if raw_url.startswith("http") else (f"https://{raw_url}" if raw_url else ""),
                    "commit_sha": (meta.get("githubCommitSha") or "")[:40],
                    "commit_message": (meta.get("githubCommitMessage") or "")[:512],
                    "deployed_at": dep_at,
                }
            )

        return {
            "user": user_info or {},
            "teams": teams,
            "projects_discovered": len(projects_by_id),
            "deployments_discovered": len(deployments_by_uid),
            "projects": serialized_projects,
            "deployments": normalized_deployments,
            "individual_deployments": individual_deployments,
            "skipped_projects": skipped_projects,
            "warnings": warnings,
        }

    def sync(self) -> List[Dict[str, Any]]:
        """Full sync returning normalized deployment records for projects with actual deployments."""
        bundle = self.fetch_sync_bundle()
        return bundle["deployments"]

    def _detect_deployment_type(self, data: Dict[str, Any]) -> str:
        """Detect whether a Vercel project is a frontend or backend service."""
        framework = (data.get("framework") or "").strip().lower()
        if framework in BACKEND_FRAMEWORKS:
            return "backend"
        if framework in FRONTEND_FRAMEWORKS:
            return "frontend"

        root_dir = (data.get("rootDirectory") or "").strip().lower().strip("/")
        if root_dir:
            if root_dir in {"backend", "server", "api", "apps/api", "apps/backend", "services/api"} or root_dir.endswith(("/backend", "/api", "/server")):
                return "backend"
            if root_dir in {"frontend", "web", "client", "apps/web", "apps/frontend", "frontend-web", "portfolio/frontend"} or root_dir.endswith(("/frontend", "/web", "/client")):
                return "frontend"

        name = (data.get("name") or "").strip().lower()
        if name.endswith(("-api", "-backend", "-server", "_api", "_backend")):
            return "backend"

        return "frontend"

    def _extract_production_url(self, data: Dict[str, Any], selected_dep: Optional[Dict[str, Any]] = None) -> str:
        """Determine the best production URL from project targets, aliases, or deployment URL."""
        targets = data.get("targets") or {}
        production_target = targets.get("production") if isinstance(targets, dict) else {}
        if isinstance(production_target, dict):
            alias = production_target.get("alias") or []
            if isinstance(alias, list) and alias:
                domain = alias[0]
                if isinstance(domain, str) and domain:
                    return domain if domain.startswith("http") else f"https://{domain}"
            target_url = production_target.get("url")
            if isinstance(target_url, str) and target_url:
                return target_url if target_url.startswith("http") else f"https://{target_url}"

        aliases = data.get("alias") or []
        if isinstance(aliases, list) and aliases:
            first_alias = aliases[0]
            domain = first_alias.get("domain", "") if isinstance(first_alias, dict) else str(first_alias)
            if domain:
                return domain if domain.startswith("http") else f"https://{domain}"

        if selected_dep:
            dep_aliases = selected_dep.get("alias") or []
            if isinstance(dep_aliases, list) and dep_aliases:
                domain = str(dep_aliases[0])
                if domain:
                    return domain if domain.startswith("http") else f"https://{domain}"
            dep_url = selected_dep.get("url")
            if isinstance(dep_url, str) and dep_url:
                return dep_url if dep_url.startswith("http") else f"https://{dep_url}"

        return ""

    def _select_authoritative_deployment(
        self,
        project_deployments: Optional[List[Dict[str, Any]]] = None,
        embedded_latest: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Pick the newest production deployment (or newest deployment overall)."""
        candidates = list(project_deployments or [])
        if not candidates and embedded_latest:
            candidates = list(embedded_latest)
        if not candidates:
            return None

        candidates.sort(key=lambda d: d.get("createdAt") or d.get("created") or 0, reverse=True)
        prod_candidates = [d for d in candidates if d.get("target") == "production"]
        return prod_candidates[0] if prod_candidates else candidates[0]

    def _serialize_project(
        self,
        data: Dict[str, Any],
        project_deployments: Optional[List[Dict[str, Any]]] = None,
        team_id: str = "",
        team_name: str = "",
    ) -> Dict[str, Any]:
        """Normalize a Vercel project + its authoritative deployment into internal representation."""
        link = data.get("link") or {}
        github_owner = None
        github_repo = None
        github_url = None

        if isinstance(link, dict) and link.get("type") == "github":
            github_owner = link.get("org") or link.get("username")
            github_repo = link.get("repo")
            if github_owner and github_repo:
                github_url = f"https://github.com/{github_owner}/{github_repo}"

        selected_dep = self._select_authoritative_deployment(
            project_deployments=project_deployments,
            embedded_latest=data.get("latestDeployments"),
        )

        # Fallback: extract GitHub repo metadata from deployment meta if project.link was absent
        if (not github_owner or not github_repo) and selected_dep:
            dep_meta = selected_dep.get("meta") or {}
            if isinstance(dep_meta, dict):
                github_owner = github_owner or dep_meta.get("githubOrg") or dep_meta.get("githubCommitOrg")
                github_repo = github_repo or dep_meta.get("githubRepo") or dep_meta.get("githubCommitRepo")
                if github_owner and github_repo:
                    github_url = f"https://github.com/{github_owner}/{github_repo}"

        production_url = self._extract_production_url(data, selected_dep=selected_dep)

        deploy_status = "unknown"
        deployed_at = None
        commit_sha = ""
        commit_message = ""
        deployment_id = ""
        has_deployment = selected_dep is not None

        if selected_dep:
            deployment_id = selected_dep.get("uid") or selected_dep.get("id") or ""
            raw_state = selected_dep.get("readyState") or selected_dep.get("state") or "unknown"
            deploy_status = self._normalize_status(raw_state)
            created_ts = selected_dep.get("createdAt") or selected_dep.get("created")
            if created_ts:
                deployed_at = datetime.fromtimestamp(created_ts / 1000, tz=dt_timezone.utc)
            meta = selected_dep.get("meta") or {}
            if isinstance(meta, dict):
                commit_sha = (meta.get("githubCommitSha") or "")[:40]
                commit_message = (meta.get("githubCommitMessage") or "")[:512]

        production_domain = ""
        if production_url:
            production_domain = production_url.replace("https://", "").replace("http://", "").split("/")[0]

        return {
            "provider": "vercel",
            "provider_project_id": data.get("id", ""),
            "provider_project_name": data.get("name", ""),
            "provider_deployment_id": deployment_id,
            "has_deployment": has_deployment,
            "deployment_count_for_project": len(project_deployments or []),
            "deployment_type": self._detect_deployment_type(data),
            "resource_type": "project",
            "framework": data.get("framework") or "",
            "root_directory": data.get("rootDirectory") or "",
            "team_id": team_id or "",
            "team_name": team_name or "",
            "production_url": production_url,
            "production_domain": production_domain,
            "status": deploy_status,
            "deployed_at": deployed_at,
            "commit_sha": commit_sha,
            "commit_message": commit_message,
            "github_repo_owner": github_owner or "",
            "github_repo_name": github_repo or "",
            "github_repo_url": github_url or "",
        }

    def _serialize_deployment(self, data: Dict[str, Any]) -> Dict[str, Any]:
        created_ts = data.get("createdAt") or data.get("created")
        deployed_at = None
        if created_ts:
            deployed_at = datetime.fromtimestamp(created_ts / 1000, tz=dt_timezone.utc)

        raw_state = data.get("readyState") or data.get("state") or "unknown"
        url = data.get("url") or ""
        return {
            "id": data.get("uid") or data.get("id") or "",
            "project_id": data.get("projectId") or "",
            "name": data.get("name") or "",
            "target": data.get("target") or "",
            "status": self._normalize_status(raw_state),
            "url": url if url.startswith("http") else (f"https://{url}" if url else ""),
            "created_at": deployed_at,
        }
