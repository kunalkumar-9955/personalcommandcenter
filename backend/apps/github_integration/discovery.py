"""
Part A: Automatic Deployment Discovery from GitHub Repositories.

Analyses every accessible GitHub repository (public and private) using:
- Repository metadata (homepage, has_pages, description, topics)
- GitHub Deployments & Deployment Statuses API
- GitHub Pages API
- GitHub Actions workflows (.github/workflows/*.yml)
- Provider configuration files (vercel.json, .vercel/project.json, render.yaml,
  netlify.toml, .netlify/state.json, wrangler.toml, railway.json, fly.toml, Procfile, CNAME)
- README deployment references and live URLs

Never exposes credentials, never guesses unknown account identities (marks ACCOUNT UNKNOWN),
and never assumes a repository is deployed merely from a config file or live URL alone.
"""

import base64
import json
import logging
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.deployments.models import (
    Deployment,
    DeploymentProvider,
    DeploymentRecord,
    ProjectDeploymentMapping,
    ProviderAccount,
)
from apps.github_integration.models import (
    DeploymentDiscoveryStatus,
    GitHubDeploymentDiscovery,
    GitRepository,
)

logger = logging.getLogger("apps.github_integration")

PROVIDER_GITHUB_PAGES = "github_pages"
PROVIDER_CLOUDFLARE_PAGES = "cloudflare_pages"
PROVIDER_RAILWAY = "railway"
PROVIDER_FLY_IO = "fly_io"
PROVIDER_HEROKU = "heroku"

# Provider host patterns mapped to canonical provider identifier
HOST_PROVIDER_PATTERNS: List[Tuple[str, str]] = [
    (".vercel.app", DeploymentProvider.VERCEL),
    (".now.sh", DeploymentProvider.VERCEL),
    (".onrender.com", DeploymentProvider.RENDER),
    (".netlify.app", DeploymentProvider.NETLIFY),
    (".netlify.com", DeploymentProvider.NETLIFY),
    (".github.io", PROVIDER_GITHUB_PAGES),
    (".pages.dev", PROVIDER_CLOUDFLARE_PAGES),
    (".workers.dev", PROVIDER_CLOUDFLARE_PAGES),
    (".railway.app", PROVIDER_RAILWAY),
    (".up.railway.app", PROVIDER_RAILWAY),
    (".fly.dev", PROVIDER_FLY_IO),
    (".herokuapp.com", PROVIDER_HEROKU),
]

# Non-deployment domains we must ignore when scanning README URLs
IGNORED_URL_DOMAINS = {
    "github.com",
    "raw.githubusercontent.com",
    "gist.github.com",
    "img.shields.io",
    "shields.io",
    "badge.fury.io",
    "badges.pufler.dev",
    "vercel.com",
    "render.com",
    "netlify.com",
    "docs.github.com",
    "nodejs.org",
    "reactjs.org",
    "react.dev",
    "nextjs.org",
    "tailwindcss.com",
    "python.org",
    "djangoproject.com",
    "postgresql.org",
    "youtu.be",
    "youtube.com",
    "twitter.com",
    "x.com",
    "linkedin.com",
    "fonts.googleapis.com",
    "github-readme-stats.vercel.app",
    "github-readme-streak-stats.herokuapp.com",
    "readme-typing-svg.herokuapp.com",
    "your-backend.onrender.com",
    "your-app.onrender.com",
    "your-site.netlify.app",
    "your-app.vercel.app",
    "example.vercel.app",
    "example.onrender.com",
    "example.netlify.app",
    "localhost",
    "127.0.0.1",
    "example.com",
}

# Config filenames mapped to provider identifier
CONFIG_FILE_PROVIDERS: Dict[str, str] = {
    "vercel.json": DeploymentProvider.VERCEL,
    ".vercel/project.json": DeploymentProvider.VERCEL,
    "render.yaml": DeploymentProvider.RENDER,
    "render.yml": DeploymentProvider.RENDER,
    "netlify.toml": DeploymentProvider.NETLIFY,
    ".netlify/state.json": DeploymentProvider.NETLIFY,
    "wrangler.toml": PROVIDER_CLOUDFLARE_PAGES,
    "wrangler.json": PROVIDER_CLOUDFLARE_PAGES,
    "wrangler.jsonc": PROVIDER_CLOUDFLARE_PAGES,
    "railway.json": PROVIDER_RAILWAY,
    "railway.toml": PROVIDER_RAILWAY,
    "fly.toml": PROVIDER_FLY_IO,
    "procfile": PROVIDER_HEROKU,
    "cname": PROVIDER_GITHUB_PAGES,
}

MONOREPO_SUBDIRS = {"frontend", "client", "web", "app", "backend", "server", "api", "docs"}

WORKFLOW_PROVIDER_KEYWORDS: List[Tuple[str, str]] = [
    ("vercel", DeploymentProvider.VERCEL),
    ("netlify", DeploymentProvider.NETLIFY),
    ("render", DeploymentProvider.RENDER),
    ("gh-pages", PROVIDER_GITHUB_PAGES),
    ("deploy-pages", PROVIDER_GITHUB_PAGES),
    ("github-pages", PROVIDER_GITHUB_PAGES),
    ("pages-build-deployment", PROVIDER_GITHUB_PAGES),
    ("wrangler", PROVIDER_CLOUDFLARE_PAGES),
    ("cloudflare", PROVIDER_CLOUDFLARE_PAGES),
    ("railway", PROVIDER_RAILWAY),
    ("flyctl", PROVIDER_FLY_IO),
    ("fly.io", PROVIDER_FLY_IO),
    ("heroku", PROVIDER_HEROKU),
]

URL_REGEX = re.compile(r"https?://[^\s\)\]\>\"\'`]+", re.IGNORECASE)

STATUS_PRIORITY = {
    DeploymentDiscoveryStatus.DEPLOYMENT_VERIFIED: 7,
    DeploymentDiscoveryStatus.DEPLOYMENT_FAILED: 6,
    DeploymentDiscoveryStatus.ACCOUNT_CONNECTION_REQUIRED: 5,
    DeploymentDiscoveryStatus.DEPLOYMENT_DETECTED_UNVERIFIED: 4,
    DeploymentDiscoveryStatus.NEEDS_REVIEW: 3,
    DeploymentDiscoveryStatus.POSSIBLY_DEPLOYED: 2,
    DeploymentDiscoveryStatus.NO_DEPLOYMENT_EVIDENCE: 1,
}

LIVE_DEPLOYMENT_STATES = {"ready", "active", "live", "success", "built"}
FAILED_DEPLOYMENT_STATES = {"error", "failure", "failed", "errored"}


def identify_provider_from_url(url: str) -> Optional[str]:
    """Identify deployment provider purely from URL host suffixes."""
    if not url:
        return None
    try:
        parsed = urlparse(url.strip())
        host = (parsed.netloc or "").lower().split(":")[0]
    except Exception:
        return None
    if not host or host in IGNORED_URL_DOMAINS:
        return None
    for suffix, provider in HOST_PROVIDER_PATTERNS:
        if host.endswith(suffix):
            return provider
    return None


def _normalize_url(url: str) -> str:
    """Clean punctuation and ensure consistent scheme/format for URLs."""
    if not url:
        return ""
    cleaned = url.strip().rstrip(".,;:")
    if not cleaned.startswith(("http://", "https://")):
        return ""
    try:
        parsed = urlparse(cleaned)
        if not parsed.netloc:
            return ""
        return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{parsed.path}".rstrip("/")
    except Exception:
        return ""


def _host_key(url: str) -> str:
    try:
        return (urlparse(url).netloc or "").lower().split(":")[0]
    except Exception:
        return ""


VERCEL_SCOPE_HOST_REGEX = re.compile(
    r"^[a-z0-9-]+-[a-z0-9]{9}-([a-z0-9-]+-projects)\.vercel\.app$", re.IGNORECASE
)


def _extract_vercel_scope_from_url(url: str) -> str:
    """
    Extract explicit Vercel team/scope slug from deployment-specific URLs like
    <proj>-<hash>-<team-slug>.vercel.app strictly as a team hint (never an email).
    """
    host = _host_key(url)
    if not host:
        return ""
    m = VERCEL_SCOPE_HOST_REGEX.match(host)
    return m.group(1) if m else ""


def _extract_provider_hint_from_target_url(provider: str, target_url: str) -> Tuple[str, str]:
    """
    Extract (account_hint, project_name) from provider dashboard target_url if explicitly present.
    Never guesses: returns ("", "") if not present in the URL.
    """
    if not target_url:
        return "", ""
    try:
        parsed = urlparse(target_url)
        host = (parsed.netloc or "").lower()
        parts = [p for p in parsed.path.split("/") if p]
        if provider == DeploymentProvider.VERCEL and host in ("vercel.com", "www.vercel.com"):
            if len(parts) >= 2 and parts[0] not in ("deployments", "docs", "new", "templates"):
                return parts[0], parts[1]
        if provider == DeploymentProvider.RENDER and "dashboard.render.com" in host:
            if len(parts) >= 2:
                return "", parts[1]
        if provider == DeploymentProvider.NETLIFY and "app.netlify.com" in host:
            if "sites" in parts:
                idx = parts.index("sites")
                if idx + 1 < len(parts):
                    return "", parts[idx + 1]
    except Exception:
        pass
    return "", ""


class GitHubDeploymentDiscoveryEngine:
    """
    Analyses a GitHub repository via REST API to extract all deployment signals,
    matches against connected ProviderAccount resources, checks live availability,
    and writes idempotent GitHubDeploymentDiscovery records.
    """

    BASE_URL = "https://api.github.com"

    def __init__(self, access_token: str, user=None):
        self.user = user
        self._access_token = access_token
        self._tls = threading.local()
        self._cache_lock = threading.Lock()
        self._url_health_cache: Dict[str, Tuple[Optional[bool], Optional[int]]] = {}
        self._load_connected_context()

    def _get_session(self) -> requests.Session:
        sess = getattr(self._tls, "session", None)
        if sess is None:
            sess = requests.Session()
            sess.headers.update(
                {
                    "Authorization": f"Bearer {self._access_token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                    "User-Agent": "ProjectCommandCenter/2.0",
                }
            )
            self._tls.session = sess
        return sess

    def _load_connected_context(self):
        """Pre-load connected provider accounts, deployments, and deployment records for matching."""
        acct_qs = ProviderAccount.objects.filter(is_active=True)
        dep_qs = Deployment.objects.filter(is_active=True).select_related(
            "provider_account", "project"
        )
        if self.user is not None:
            acct_qs = acct_qs.filter(user=self.user) | ProviderAccount.objects.filter(
                user__isnull=True, is_active=True
            )
            dep_qs = dep_qs.filter(provider_account__user=self.user) | Deployment.objects.filter(
                provider_account__user__isnull=True, is_active=True
            ).select_related("provider_account", "project")

        self.connected_accounts_by_provider: Dict[str, List[ProviderAccount]] = {}
        for acct in acct_qs.distinct():
            self.connected_accounts_by_provider.setdefault(acct.provider, []).append(acct)

        self.deployments_by_repo_fullname: Dict[str, List[Deployment]] = {}
        self.deployments_by_project_id: Dict[str, List[Deployment]] = {}
        self.deployments_by_host: Dict[str, List[Deployment]] = {}
        self.deployments_by_provider_project_id: Dict[Tuple[str, str], List[Deployment]] = {}

        for dep in dep_qs.distinct():
            if dep.github_repo_owner and dep.github_repo_name:
                full = f"{dep.github_repo_owner.lower()}/{dep.github_repo_name.lower()}"
                self.deployments_by_repo_fullname.setdefault(full, []).append(dep)
            if dep.project_id:
                self.deployments_by_project_id.setdefault(str(dep.project_id), []).append(dep)
            if dep.production_url:
                host = _host_key(dep.production_url)
                if host:
                    self.deployments_by_host.setdefault(host, []).append(dep)
            if dep.production_domain:
                self.deployments_by_host.setdefault(dep.production_domain.lower(), []).append(dep)
            if dep.provider_project_id:
                self.deployments_by_provider_project_id.setdefault(
                    (dep.provider, dep.provider_project_id), []
                ).append(dep)

        # Also index DeploymentRecord hosts (aliases/branch preview URLs)
        for rec in (
            DeploymentRecord.objects.select_related("deployment", "provider_account")
            .exclude(deployment_url="")
            .iterator()
        ):
            if rec.deployment and (
                self.user is None
                or (rec.provider_account and rec.provider_account.user_id in (self.user.id, None))
            ):
                host = _host_key(rec.deployment_url)
                if host:
                    self.deployments_by_host.setdefault(host, []).append(rec.deployment)

    def _gh_get(self, path_or_url: str, params: Optional[dict] = None) -> Tuple[int, Any]:
        url = (
            path_or_url
            if path_or_url.startswith("http")
            else f"{self.BASE_URL}{path_or_url}"
        )
        try:
            resp = self._get_session().get(url, params=params, timeout=6)
            if resp.status_code == 200:
                return 200, resp.json()
            return resp.status_code, None
        except Exception as exc:
            logger.debug("GitHub discovery GET error for %s: %s", url, exc)
            return 0, None

    def _probe_live_url(self, url: str) -> Tuple[Optional[bool], Optional[int]]:
        norm = _normalize_url(url)
        if not norm:
            return None, None
        with self._cache_lock:
            if norm in self._url_health_cache:
                return self._url_health_cache[norm]
        try:
            resp = requests.head(
                norm,
                timeout=2.5,
                allow_redirects=True,
                headers={"User-Agent": "ProjectCommandCenter/2.0"},
            )
            if resp.status_code in (405, 403):
                resp = requests.get(
                    norm,
                    timeout=3,
                    allow_redirects=True,
                    stream=True,
                    headers={"User-Agent": "ProjectCommandCenter/2.0"},
                )
            code = int(resp.status_code)
            is_live = 200 <= code < 400
            with self._cache_lock:
                self._url_health_cache[norm] = (is_live, code)
            return is_live, code
        except Exception:
            with self._cache_lock:
                self._url_health_cache[norm] = (False, None)
            return False, None

    def collect_raw_signals(
        self, full_name: str, has_pages: bool = False, probe_urls: bool = True, homepage: str = ""
    ) -> Dict[str, Any]:
        """Thread-safe network-only signal collector for a single GitHub repository."""
        repo_paths, config_files, vercel_meta, manifest_text = (
            self._fetch_repo_contents_and_configs(full_name)
        )
        workflows = self._fetch_workflows(full_name)
        readme_text, readme_urls = self._fetch_readme_urls(full_name)
        gh_deployments = self._fetch_github_deployments(full_name)
        pages_info = self._fetch_github_pages(full_name) if has_pages else None

        if probe_urls:
            urls_to_probe = set()
            if homepage:
                norm_hp = _normalize_url(homepage)
                if norm_hp:
                    urls_to_probe.add(norm_hp)
            if pages_info and pages_info.get("html_url"):
                urls_to_probe.add(_normalize_url(pages_info["html_url"]))
            for d in gh_deployments:
                if d.get("environment_url"):
                    urls_to_probe.add(d["environment_url"])
            for ru in readme_urls:
                urls_to_probe.add(ru["url"])
            for u in urls_to_probe:
                if u:
                    self._probe_live_url(u)

        return {
            "repo_paths": repo_paths,
            "config_files": config_files,
            "vercel_meta": vercel_meta,
            "manifest_text": manifest_text,
            "workflows": workflows,
            "readme_text": readme_text,
            "readme_urls": readme_urls,
            "gh_deployments": gh_deployments,
            "pages_info": pages_info,
        }

    def prefetch_repo_signals(
        self, repos: List[GitRepository], probe_urls: bool = True, max_workers: int = 8
    ) -> Dict[int, Dict[str, Any]]:
        """Concurrently fetch GitHub API & live HTTP signals before writing ORM records sequentially."""
        specs = [(r.id, r.full_name, r.has_pages, r.homepage or "") for r in repos]
        prefetched: Dict[int, Dict[str, Any]] = {}
        if not specs:
            return prefetched
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            future_map = {
                pool.submit(
                    self.collect_raw_signals, full_name, has_pages, probe_urls, homepage
                ): repo_id
                for (repo_id, full_name, has_pages, homepage) in specs
            }
            for fut in as_completed(future_map):
                repo_id = future_map[fut]
                try:
                    prefetched[repo_id] = fut.result()
                except Exception as exc:
                    logger.debug("Prefetch error for repo id %s: %s", repo_id, exc)
        return prefetched

    def _fetch_repo_contents_and_configs(
        self, full_name: str
    ) -> Tuple[List[str], List[str], Optional[Dict[str, str]], str]:
        """
        Inspect root directory + key monorepo subdirectories for files, deployment configs,
        and primary dependency manifests.
        Returns (all_discovered_paths, config_file_paths, vercel_project_meta, manifest_text).
        """
        code, root_items = self._gh_get(f"/repos/{full_name}/contents")
        if code != 200 or not isinstance(root_items, list):
            return [], [], None, ""

        all_paths: List[str] = []
        config_files: List[str] = []
        vercel_project_meta: Optional[Dict[str, str]] = None
        manifest_chunks: List[str] = []
        manifest_candidates: List[str] = []

        dirs_to_peek: List[str] = []
        for item in root_items:
            name = item.get("name", "")
            path = item.get("path", name)
            itype = item.get("type", "")
            if not name:
                continue
            all_paths.append(path)
            lower_name = name.lower()
            if itype == "file":
                if lower_name in CONFIG_FILE_PROVIDERS:
                    config_files.append(path)
                if lower_name in (
                    "package.json",
                    "requirements.txt",
                    "pyproject.toml",
                    "pubspec.yaml",
                ):
                    manifest_candidates.append(path)
            elif itype == "dir":
                if lower_name in (".vercel", ".netlify"):
                    dirs_to_peek.append(path)
                elif lower_name in MONOREPO_SUBDIRS and len(dirs_to_peek) < 5:
                    dirs_to_peek.append(path)

        for subdir in dirs_to_peek:
            sub_code, sub_items = self._gh_get(f"/repos/{full_name}/contents/{subdir}")
            if sub_code != 200 or not isinstance(sub_items, list):
                continue
            for item in sub_items:
                sub_path = item.get("path", "")
                sub_name = item.get("name", "").lower()
                if not sub_path:
                    continue
                all_paths.append(sub_path)
                rel = sub_path.lower()
                if rel in CONFIG_FILE_PROVIDERS or sub_name in CONFIG_FILE_PROVIDERS:
                    config_files.append(sub_path)
                if (
                    sub_name in ("package.json", "requirements.txt", "pubspec.yaml")
                    and len(manifest_candidates) < 4
                ):
                    manifest_candidates.append(sub_path)
                if rel == ".vercel/project.json":
                    _, pj_data = self._gh_get(f"/repos/{full_name}/contents/{sub_path}")
                    if isinstance(pj_data, dict) and pj_data.get("content"):
                        try:
                            raw = base64.b64decode(pj_data["content"]).decode("utf-8", errors="ignore")
                            parsed = json.loads(raw)
                            if isinstance(parsed, dict):
                                vercel_project_meta = {
                                    "projectId": str(parsed.get("projectId", "")),
                                    "orgId": str(parsed.get("orgId", "")),
                                }
                        except Exception:
                            pass

        for mpath in manifest_candidates[:2]:
            mcode, mdata = self._gh_get(f"/repos/{full_name}/contents/{mpath}")
            if mcode == 200 and isinstance(mdata, dict) and mdata.get("content"):
                try:
                    raw = base64.b64decode(mdata["content"]).decode("utf-8", errors="ignore")
                    manifest_chunks.append(raw[:6000])
                except Exception:
                    pass

        return all_paths, sorted(set(config_files)), vercel_project_meta, "\n".join(manifest_chunks)

    def _fetch_workflows(self, full_name: str) -> List[Dict[str, Any]]:
        """Inspect GitHub Actions workflows and check deployment-relevant workflow YAML contents."""
        code, data = self._gh_get(f"/repos/{full_name}/actions/workflows", params={"per_page": 30})
        if code != 200 or not isinstance(data, dict):
            return []

        workflows = data.get("workflows", []) or []
        summaries: List[Dict[str, Any]] = []
        inspected_yaml = 0

        for wf in workflows:
            wf_name = wf.get("name", "") or ""
            wf_path = wf.get("path", "") or ""
            wf_state = wf.get("state", "")
            matched_providers: List[str] = []

            combined_text = f"{wf_name} {wf_path}".lower()
            for kw, prov in WORKFLOW_PROVIDER_KEYWORDS:
                if kw in combined_text and prov not in matched_providers:
                    matched_providers.append(prov)

            if (
                wf_path
                and inspected_yaml < 3
                and wf_path.startswith(".github/workflows/")
                and not wf_path.startswith("dynamic/")
            ):
                inspected_yaml += 1
                fcode, fdata = self._gh_get(f"/repos/{full_name}/contents/{wf_path}")
                if fcode == 200 and isinstance(fdata, dict) and fdata.get("content"):
                    try:
                        yaml_text = base64.b64decode(fdata["content"]).decode(
                            "utf-8", errors="ignore"
                        ).lower()
                        for kw, prov in WORKFLOW_PROVIDER_KEYWORDS:
                            if kw in yaml_text and prov not in matched_providers:
                                matched_providers.append(prov)
                    except Exception:
                        pass

            summaries.append(
                {
                    "name": wf_name,
                    "path": wf_path,
                    "state": wf_state,
                    "providers": matched_providers,
                }
            )

        return summaries

    def _fetch_readme_urls(self, full_name: str) -> Tuple[str, List[Dict[str, str]]]:
        """Decode README and extract candidate live deployment URLs (excluding badge/docs links)."""
        code, data = self._gh_get(f"/repos/{full_name}/readme")
        if code != 200 or not isinstance(data, dict) or not data.get("content"):
            return "", []
        try:
            text = base64.b64decode(data["content"]).decode("utf-8", errors="ignore")
        except Exception:
            return "", []

        found: List[Dict[str, str]] = []
        seen_urls = set()
        for raw_url in URL_REGEX.findall(text):
            norm = _normalize_url(raw_url)
            if not norm or norm in seen_urls:
                continue
            provider = identify_provider_from_url(norm)
            if not provider:
                continue
            seen_urls.add(norm)
            found.append({"url": norm, "provider": provider})
        return text, found

    def _fetch_github_deployments(self, full_name: str) -> List[Dict[str, Any]]:
        """Fetch GitHub Deployments API records + latest statuses (up to 8 deployments)."""
        code, deps = self._gh_get(f"/repos/{full_name}/deployments", params={"per_page": 10})
        if code != 200 or not isinstance(deps, list):
            return []

        results: List[Dict[str, Any]] = []
        for dep in deps[:3]:
            dep_id = dep.get("id")
            if not dep_id:
                continue
            sc, statuses = self._gh_get(
                f"/repos/{full_name}/deployments/{dep_id}/statuses", params={"per_page": 5}
            )
            latest_status = (
                statuses[0] if (sc == 200 and isinstance(statuses, list) and statuses) else {}
            )
            creator = dep.get("creator") or {}
            results.append(
                {
                    "id": dep_id,
                    "environment": dep.get("environment", ""),
                    "sha": dep.get("sha", ""),
                    "ref": dep.get("ref", ""),
                    "creator_login": creator.get("login", ""),
                    "creator_type": creator.get("type", ""),
                    "created_at": dep.get("created_at", ""),
                    "state": latest_status.get("state", "unknown"),
                    "environment_url": _normalize_url(latest_status.get("environment_url") or ""),
                    "target_url": latest_status.get("target_url") or "",
                    "log_url": latest_status.get("log_url") or "",
                    "description": latest_status.get("description") or "",
                }
            )
        return results

    def _fetch_github_pages(self, full_name: str) -> Optional[Dict[str, Any]]:
        code, data = self._gh_get(f"/repos/{full_name}/pages")
        if code == 200 and isinstance(data, dict):
            return data
        return None

    def _dep_linked_to_repo(self, dep: Deployment, repo: GitRepository) -> bool:
        if dep.github_repo_owner and dep.github_repo_name:
            if (
                dep.github_repo_owner.lower() == (repo.owner or "").lower()
                and dep.github_repo_name.lower() == (repo.name or "").lower()
            ):
                return True
        if dep.project_id and repo.project_id and dep.project_id == repo.project_id:
            return True
        return False

    def _match_connected_deployment(
        self,
        repo: GitRepository,
        provider: str,
        candidate_url: str,
        vercel_project_id: str = "",
    ) -> Tuple[Optional[Deployment], bool, str]:
        """
        Match candidate discovery against connected ProviderAccount resources.
        Returns (matched_deployment, repo_verified, match_note).
        """
        # 1. Exact URL host match against synced deployments / deployment records
        host = _host_key(candidate_url) if candidate_url else ""
        if host and host in self.deployments_by_host:
            for dep in self.deployments_by_host[host]:
                if dep.provider == provider:
                    repo_verified = self._dep_linked_to_repo(dep, repo)
                    return (
                        dep,
                        repo_verified,
                        f"Matched host {host} to synced {provider} project '{dep.provider_project_name}'",
                    )

        # 2. Exact provider project ID (from .vercel/project.json)
        if vercel_project_id and (provider, vercel_project_id) in self.deployments_by_provider_project_id:
            dep = self.deployments_by_provider_project_id[(provider, vercel_project_id)][0]
            repo_verified = self._dep_linked_to_repo(dep, repo)
            return (
                dep,
                repo_verified,
                f"Matched .vercel/project.json projectId {vercel_project_id}",
            )

        # 3. Repository linkage in connected provider deployments
        repo_deps = list(self.deployments_by_repo_fullname.get((repo.full_name or "").lower(), []))
        if not repo_deps and repo.project_id:
            repo_deps = list(self.deployments_by_project_id.get(str(repo.project_id), []))
        for dep in repo_deps:
            if dep.provider == provider:
                return (
                    dep,
                    True,
                    f"Verified repository association on connected {provider} project '{dep.provider_project_name}'",
                )

        return None, False, ""

    def analyse_repository(
        self,
        repo: GitRepository,
        probe_urls: bool = True,
        prefetched: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Run full deployment analysis on a single GitRepository.
        Returns summary dict including paths/readme_text/manifest_text for Part B classifier reuse.
        """
        now = timezone.now()
        full_name = repo.full_name

        if prefetched is not None:
            repo_paths = prefetched.get("repo_paths", [])
            config_files = prefetched.get("config_files", [])
            vercel_meta = prefetched.get("vercel_meta")
            manifest_text = prefetched.get("manifest_text", "")
            workflows = prefetched.get("workflows", [])
            readme_text = prefetched.get("readme_text", "")
            readme_urls = prefetched.get("readme_urls", [])
            gh_deployments = prefetched.get("gh_deployments", [])
            pages_info = prefetched.get("pages_info")
        else:
            repo_paths, config_files, vercel_meta, manifest_text = (
                self._fetch_repo_contents_and_configs(full_name)
            )
            workflows = self._fetch_workflows(full_name)
            readme_text, readme_urls = self._fetch_readme_urls(full_name)
            gh_deployments = self._fetch_github_deployments(full_name)
            pages_info = self._fetch_github_pages(full_name) if repo.has_pages else None

        candidates: Dict[str, Dict[str, Any]] = {}

        def _ensure_bucket(provider: str) -> Dict[str, Any]:
            if provider not in candidates:
                candidates[provider] = {
                    "provider": provider,
                    "urls": [],
                    "gh_deployments": [],
                    "config_files": [],
                    "workflow_files": [],
                    "sources": set(),
                    "account_hints": set(),
                    "discovered_project_name": "",
                    "last_deployed_at": None,
                    "states": [],
                    "vercel_project_id": "",
                    "vercel_org_id": "",
                }
            return candidates[provider]

        # 1. Repository homepage metadata
        homepage_url = _normalize_url(repo.homepage)
        if homepage_url:
            hp_provider = identify_provider_from_url(homepage_url) or DeploymentProvider.OTHER
            if hp_provider != DeploymentProvider.OTHER or not homepage_url.startswith(
                "https://github.com"
            ):
                b = _ensure_bucket(hp_provider)
                b["urls"].append(homepage_url)
                b["sources"].add("repository_homepage")

        # 2. GitHub Pages metadata
        if repo.has_pages or pages_info:
            b = _ensure_bucket(PROVIDER_GITHUB_PAGES)
            b["sources"].add("github_pages")
            pages_url = _normalize_url((pages_info or {}).get("html_url") or "")
            if not pages_url and repo.owner and repo.name:
                pages_url = f"https://{repo.owner.lower()}.github.io/{repo.name}"
            if pages_url:
                b["urls"].append(pages_url)
            if pages_info and pages_info.get("status"):
                b["states"].append(pages_info.get("status"))

        # 3. GitHub Deployments API + statuses
        for d in gh_deployments:
            env_url = d.get("environment_url") or ""
            target_url = d.get("target_url") or ""
            creator = (d.get("creator_login") or "").lower()
            prov = identify_provider_from_url(env_url)
            if not prov:
                if "vercel" in creator or "vercel.com" in target_url:
                    prov = DeploymentProvider.VERCEL
                elif "netlify" in creator or "netlify.com" in target_url:
                    prov = DeploymentProvider.NETLIFY
                elif "render" in creator or "render.com" in target_url:
                    prov = DeploymentProvider.RENDER
                elif "github-pages" in creator or "pages" in (d.get("environment") or "").lower():
                    prov = PROVIDER_GITHUB_PAGES
                elif "cloudflare" in creator:
                    prov = PROVIDER_CLOUDFLARE_PAGES
                elif "railway" in creator:
                    prov = PROVIDER_RAILWAY
                elif "fly" in creator:
                    prov = PROVIDER_FLY_IO
                else:
                    prov = DeploymentProvider.OTHER

            b = _ensure_bucket(prov)
            b["gh_deployments"].append(d)
            b["sources"].add("github_deployments_api")
            if env_url:
                b["urls"].append(env_url)
            if d.get("state"):
                b["states"].append(d["state"].lower())
            if d.get("created_at"):
                dt = parse_datetime(d["created_at"])
                if dt and (b["last_deployed_at"] is None or dt > b["last_deployed_at"]):
                    b["last_deployed_at"] = dt
            hint, pname = _extract_provider_hint_from_target_url(prov, target_url)
            if hint:
                b["account_hints"].add(hint)
            if pname and not b["discovered_project_name"]:
                b["discovered_project_name"] = pname

        # 4. Connected provider deployments already linked to this repo
        repo_linked_deps = list(
            self.deployments_by_repo_fullname.get((repo.full_name or "").lower(), [])
        )
        for dep in repo_linked_deps:
            b = _ensure_bucket(dep.provider)
            b["sources"].add("connected_provider_sync")
            if dep.production_url:
                b["urls"].append(_normalize_url(dep.production_url))
            if dep.provider_project_name and not b["discovered_project_name"]:
                b["discovered_project_name"] = dep.provider_project_name

        # 5. Config files
        for cfg in config_files:
            base = cfg.split("/")[-1].lower()
            rel = cfg.lower()
            prov = CONFIG_FILE_PROVIDERS.get(rel) or CONFIG_FILE_PROVIDERS.get(base)
            if prov:
                b = _ensure_bucket(prov)
                b["config_files"].append(cfg)
                b["sources"].add("config_file")
                if prov == DeploymentProvider.VERCEL and vercel_meta:
                    b["vercel_project_id"] = vercel_meta.get("projectId", "")
                    b["vercel_org_id"] = vercel_meta.get("orgId", "")
                    if b["vercel_org_id"]:
                        b["account_hints"].add(b["vercel_org_id"])

        # 6. GitHub Actions workflows
        for wf in workflows:
            for prov in wf.get("providers", []):
                b = _ensure_bucket(prov)
                b["workflow_files"].append(wf["path"])
                b["sources"].add("github_actions")

        # 7. README URLs
        for ru in readme_urls:
            b = _ensure_bucket(ru["provider"])
            b["urls"].append(ru["url"])
            b["sources"].add("readme_url")

        best_status = DeploymentDiscoveryStatus.NO_DEPLOYMENT_EVIDENCE
        kept_keys = set()

        for prov, bucket in candidates.items():
            unique_urls: List[str] = []
            for u in bucket["urls"]:
                if u and u not in unique_urls:
                    unique_urls.append(u)
            primary_url = unique_urls[0] if unique_urls else ""

            evidence_key = (
                _host_key(primary_url)
                or bucket["discovered_project_name"]
                or f"{prov}:config"
            )
            kept_keys.add((prov, evidence_key))

            matched_dep, repo_verified, match_note = self._match_connected_deployment(
                repo,
                prov,
                primary_url,
                vercel_project_id=bucket.get("vercel_project_id", ""),
            )

            connected_accounts = self.connected_accounts_by_provider.get(prov, [])
            is_github_pages = prov == PROVIDER_GITHUB_PAGES

            is_live: Optional[bool] = None
            http_code: Optional[int] = None
            if probe_urls and primary_url:
                is_live, http_code = self._probe_live_url(primary_url)

            connected_acct: Optional[ProviderAccount] = None
            is_account_connected = False
            connection_required = False
            account_hint = ""
            is_account_unknown = False
            official_email = ""
            official_name = ""
            official_team_id = ""
            official_team_name = ""
            acct_conn_status = "not_applicable"

            if is_github_pages:
                is_account_connected = True
                acct_conn_status = "connected"
                account_hint = repo.owner or ""
                official_name = repo.owner or ""
                from apps.github_integration.models import GitHubUserIntegration

                gh_user = GitHubUserIntegration.objects.filter(
                    is_active=True, github_username__iexact=(repo.owner or "")
                ).first()
                if gh_user:
                    official_email = str(gh_user.github_email or "")
                    official_name = str(
                        gh_user.github_display_name or gh_user.github_username or ""
                    )
            elif matched_dep is not None:
                connected_acct = matched_dep.provider_account
                is_account_connected = True
                acct_conn_status = "connected"
                official_email = str(
                    (connected_acct.account_email if connected_acct else matched_dep.provider_account_email)
                    or ""
                )
                official_name = str(
                    (connected_acct.account_name if connected_acct else matched_dep.provider_account_name)
                    or ""
                )
                official_team_id = str(
                    (matched_dep.team_id or (connected_acct.team_id if connected_acct else ""))
                    or ""
                )
                official_team_name = str(
                    (matched_dep.team_name or (connected_acct.team_name if connected_acct else ""))
                    or ""
                )
                account_hint = official_email or official_name or official_team_name
                if not primary_url and matched_dep.production_url:
                    primary_url = _normalize_url(matched_dep.production_url)
                if not bucket["discovered_project_name"]:
                    bucket["discovered_project_name"] = matched_dep.provider_project_name
            else:
                # Never infer email from URL/project/GitHub username. Collect explicit hints only.
                scope_slug = (
                    _extract_vercel_scope_from_url(primary_url)
                    if prov == DeploymentProvider.VERCEL and primary_url
                    else ""
                )
                if scope_slug:
                    bucket["account_hints"].add(scope_slug)

                has_concrete_deployment = bool(primary_url or bucket["gh_deployments"])
                if bucket["account_hints"]:
                    account_hint = sorted(bucket["account_hints"])[0]
                    is_account_unknown = False
                    if bucket.get("vercel_org_id"):
                        official_team_id = str(bucket["vercel_org_id"])
                    if scope_slug:
                        official_team_name = scope_slug
                    elif not account_hint.startswith("team_"):
                        official_team_name = account_hint
                elif has_concrete_deployment:
                    account_hint = "UNKNOWN"
                    is_account_unknown = True

                if has_concrete_deployment and prov in (
                    DeploymentProvider.VERCEL,
                    DeploymentProvider.RENDER,
                    DeploymentProvider.NETLIFY,
                    PROVIDER_CLOUDFLARE_PAGES,
                    PROVIDER_RAILWAY,
                    PROVIDER_FLY_IO,
                    PROVIDER_HEROKU,
                ):
                    connection_required = True
                    acct_conn_status = "connection_required"
                elif bucket["config_files"] or bucket["workflow_files"]:
                    acct_conn_status = "unknown"

            commit_verified = False
            dep_state = "unknown"
            last_dep_at = bucket["last_deployed_at"]

            if matched_dep is not None:
                dep_state = matched_dep.status
                last_dep_at = matched_dep.deployed_at or last_dep_at
                if matched_dep.commit_sha and repo_verified:
                    commit_verified = True
                elif repo_verified and matched_dep.status in LIVE_DEPLOYMENT_STATES:
                    commit_verified = True
            elif is_github_pages and pages_info:
                dep_state = pages_info.get("status") or "unknown"
                if dep_state == "built":
                    commit_verified = True
            elif bucket["states"]:
                dep_state = bucket["states"][0]

            has_failure = any(s in FAILED_DEPLOYMENT_STATES for s in bucket["states"]) or (
                matched_dep is not None and (matched_dep.status or "").lower() in FAILED_DEPLOYMENT_STATES
            )
            has_success = any(s in LIVE_DEPLOYMENT_STATES for s in bucket["states"]) or (
                matched_dep is not None and (matched_dep.status or "").lower() in LIVE_DEPLOYMENT_STATES
            )

            reason_parts: List[str] = []
            if matched_dep is not None:
                reason_parts.append(match_note)
                if has_failure:
                    disc_status = DeploymentDiscoveryStatus.DEPLOYMENT_FAILED
                    reason_parts.append("Latest deployment state indicates failure.")
                elif repo_verified and (has_success or is_live):
                    disc_status = DeploymentDiscoveryStatus.DEPLOYMENT_VERIFIED
                elif is_live:
                    disc_status = DeploymentDiscoveryStatus.DEPLOYMENT_DETECTED_UNVERIFIED
                    reason_parts.append(
                        "URL resolves to connected provider account, but GitHub repository association is unverified."
                    )
                else:
                    disc_status = DeploymentDiscoveryStatus.DEPLOYMENT_DETECTED_UNVERIFIED
                    reason_parts.append("Matched provider resource without active live confirmation.")
            elif is_github_pages:
                if has_failure:
                    disc_status = DeploymentDiscoveryStatus.DEPLOYMENT_FAILED
                    reason_parts.append("GitHub Pages build reported an error status.")
                elif (pages_info and pages_info.get("status") == "built") or (primary_url and is_live):
                    disc_status = DeploymentDiscoveryStatus.DEPLOYMENT_VERIFIED
                    reason_parts.append(f"GitHub Pages enabled and live at {primary_url}.")
                elif primary_url:
                    disc_status = DeploymentDiscoveryStatus.DEPLOYMENT_DETECTED_UNVERIFIED
                    reason_parts.append("GitHub Pages enabled on repository.")
                else:
                    disc_status = DeploymentDiscoveryStatus.POSSIBLY_DEPLOYED
                    reason_parts.append("GitHub Pages workflow/CNAME config detected.")
            elif connection_required:
                disc_status = DeploymentDiscoveryStatus.ACCOUNT_CONNECTION_REQUIRED
                if connected_accounts:
                    reason_parts.append(
                        f"Detected {prov} deployment ({primary_url or 'GitHub deployment record'}), "
                        f"but it was not found in the currently connected {prov} account(s). "
                        f"Owner account: {account_hint}. Connect the owning {prov} account."
                    )
                else:
                    reason_parts.append(
                        f"Detected {prov} deployment ({primary_url or 'GitHub deployment record'}), "
                        f"but no {prov} account is connected. Owner account: {account_hint}."
                    )
            elif primary_url:
                disc_status = DeploymentDiscoveryStatus.DEPLOYMENT_DETECTED_UNVERIFIED
                reason_parts.append(
                    f"Deployment URL detected ({primary_url}) with HTTP status {http_code or 'n/a'}; "
                    "not verified against a connected provider API."
                )
            elif bucket["config_files"] or bucket["workflow_files"]:
                disc_status = DeploymentDiscoveryStatus.POSSIBLY_DEPLOYED
                files_str = ", ".join(bucket["config_files"] or bucket["workflow_files"])
                reason_parts.append(
                    f"Found deployment configuration/workflow ({files_str}) without verified live deployment evidence."
                )
            else:
                disc_status = DeploymentDiscoveryStatus.NO_DEPLOYMENT_EVIDENCE

            project_name = (
                bucket["discovered_project_name"]
                or (matched_dep.provider_project_name if matched_dep else "")
                or repo.name
            )

            last_verified_val = (
                now
                if disc_status == DeploymentDiscoveryStatus.DEPLOYMENT_VERIFIED
                else (
                    connected_acct.last_verified_at
                    if connected_acct and disc_status != DeploymentDiscoveryStatus.DEPLOYMENT_FAILED
                    else None
                )
            )

            defaults = {
                "status": disc_status,
                "discovered_project_name": project_name[:255],
                "deployment_url": primary_url[:512],
                "repository_url": repo.html_url[:512],
                "provider_account_hint": account_hint[:255],
                "provider_account_email": official_email[:254],
                "provider_account_name": official_name[:255],
                "provider_team_id": official_team_id[:255],
                "provider_team_name": official_team_name[:255],
                "account_connection_status": acct_conn_status,
                "last_verified_at": last_verified_val,
                "is_account_unknown": is_account_unknown,
                "is_account_connected": is_account_connected,
                "connection_required": connection_required,
                "connected_account": connected_acct,
                "matched_deployment": matched_dep,
                "deployment_state": str(dep_state)[:64],
                "last_deployment_at": last_dep_at,
                "is_url_live": is_live,
                "http_status_code": http_code,
                "commit_verified": commit_verified,
                "evidence_sources": sorted(bucket["sources"]),
                "evidence_details": {
                    "urls": unique_urls,
                    "config_files": bucket["config_files"],
                    "workflow_files": bucket["workflow_files"],
                    "github_deployments_count": len(bucket["gh_deployments"]),
                    "github_deployments": bucket["gh_deployments"][:5],
                    "vercel_project_id": bucket.get("vercel_project_id", ""),
                    "vercel_org_id": bucket.get("vercel_org_id", ""),
                },
                "reason": " ".join(reason_parts).strip(),
            }

            obj, _ = GitHubDeploymentDiscovery.objects.update_or_create(
                repository=repo,
                provider=prov,
                evidence_key=evidence_key[:255],
                defaults=defaults,
            )

            # Link matched deployment back to Project cleanly if unlinked
            if matched_dep and repo.project and matched_dep.project_id is None:
                matched_dep.project = repo.project
                if not matched_dep.github_repo_owner and repo.owner:
                    matched_dep.github_repo_owner = repo.owner
                    matched_dep.github_repo_name = repo.name
                matched_dep.save(
                    update_fields=["project", "github_repo_owner", "github_repo_name", "updated_at"]
                )
                ProjectDeploymentMapping.objects.get_or_create(
                    project=repo.project,
                    deployment=matched_dep,
                    defaults={
                        "match_method": ProjectDeploymentMapping.MatchMethod.GITHUB_REPO_LINK,
                        "confidence": 0.9,
                        "is_confirmed": True,
                        "match_reason": "Linked via GitHub deployment discovery",
                    },
                )

            if obj.user_review_status != "rejected" and STATUS_PRIORITY.get(obj.status, 0) > STATUS_PRIORITY.get(best_status, 0):
                best_status = obj.status

        # Remove stale discovery entries for this repo that are no longer observed
        for existing in GitHubDeploymentDiscovery.objects.filter(repository=repo):
            if (existing.provider, existing.evidence_key) not in kept_keys:
                existing.delete()

        # Respect user dismissals if still no higher new signal arrived
        repo.deployment_discovery_status = best_status
        repo.last_discovery_at = now
        repo.detected_workflows = workflows
        repo.detected_config_files = config_files
        repo.save(
            update_fields=[
                "deployment_discovery_status",
                "last_discovery_at",
                "detected_workflows",
                "detected_config_files",
                "updated_at",
            ]
        )

        return {
            "repository": repo.full_name,
            "status": best_status,
            "discoveries": len(kept_keys),
            "repo_paths": repo_paths,
            "readme_text": readme_text,
            "manifest_text": manifest_text,
            "config_files": config_files,
        }
