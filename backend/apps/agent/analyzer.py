"""
AI Agent Project Analyzer Engine.

Performs deep architectural detection, Git state inspection, secret/credential scanning,
full-stack environment variable inventory classification, database requirement analysis,
and dependency-aware deployment provider selection for Project Command Center.
"""

import os
import re
import json
import logging
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from django.contrib.auth.models import User

from apps.projects.models import Project, ProjectLocalSource
from apps.github_integration.models import GitRepository, ProjectRepositoryMapping, GitHubUserIntegration
from apps.deployments.models import ProviderAccount, Deployment, DeploymentProvider
from .models import AgentTask, AgentTaskType, AgentTaskStatus

logger = logging.getLogger(__name__)

import base64
import requests

PREFERRED_VERCEL_EMAIL = "kunalkr42011@gmail.com"


def _select_preferred_provider_account(provider: str) -> Optional[ProviderAccount]:
    """Select active ProviderAccount for a provider, preferring kunalkr42011@gmail.com for Vercel."""
    qs = ProviderAccount.objects.filter(provider=provider, is_active=True, status="active")
    if provider == DeploymentProvider.VERCEL:
        preferred = qs.filter(account_email__iexact=PREFERRED_VERCEL_EMAIL).first()
        if preferred:
            return preferred
        with_projects = qs.order_by("-last_sync_projects_count", "account_email").first()
        if with_projects:
            return with_projects
    return qs.first()


# Sensitive patterns that should never be pushed to a repository
SECRET_PATTERNS = [
    (r"AIza[0-9A-Za-z\-_]{35}", "Google API Key"),
    (r"sk-(?:proj-)?[a-zA-Z0-9_\-]{32,}", "OpenAI Secret Key"),
    (r"(?:ghp|gho|ghu|ghs|ghr)_[0-9a-zA-Z]{36}", "GitHub Personal Access Token"),
    (r"github_pat_[0-9a-zA-Z_]{82}", "GitHub Fine-Grained Token"),
    (r"AKIA[0-9A-Z]{16}", "AWS Access Key ID"),
    (r"(?:aws_secret_access_key|AWS_SECRET_ACCESS_KEY)\s*[:=]\s*['\"][0-9a-zA-Z/+]{40}['\"]", "AWS Secret Access Key"),
    (r"(?:sk|rk)_(?:live|test)_[0-9a-zA-Z]{24,}", "Stripe Secret Key"),
    (r"xox[baprs]-[0-9a-zA-Z]{10,48}", "Slack Token"),
    (r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----", "Private Key"),
    (r"postgres(?:ql)?:\/\/[^:]+:[^@\s]+@[^:]+:\d+\/[^\s\"\'\\]+", "PostgreSQL Connection String with Password"),
    (r"mongodb(?:\+srv)?:\/\/[^:]+:[^@\s]+@[^\s\"\'\\]+", "MongoDB Connection String with Password"),
    (r"mysql:\/\/[^:]+:[^@\s]+@[^:]+:\d+\/[^\s\"\'\\]+", "MySQL Connection String with Password"),
]

# Sensitive file names that should never be tracked
SENSITIVE_FILES = [
    ".env",
    ".env.local",
    ".env.production",
    ".env.staging",
    "id_rsa",
    "id_ed25519",
    "secrets.json",
    "service-account.json",
    "serviceAccountKey.json",
]


class ProjectAnalyzer:
    """
    Analyzes local and connected project metadata to build a safe,
    deterministic plan for GitHub push and deployment.
    """

    def __init__(self, project: Project, user: Optional[User] = None):
        self.project = project
        self.user = user or project.owner
        self.local_source = project.local_sources.filter(is_accessible=True).first()
        self.local_path = self.local_source.local_path if self.local_source else None

    def run_full_analysis(self) -> AgentTask:
        """Run complete analysis and return an updated or newly created AgentTask."""
        # Permanent Cancellation / Exclusion / Removal Guard before mutating or analyzing anything
        excluded_task = (
            AgentTask.objects.filter(project=self.project)
            .filter(Q(is_excluded=True) | Q(status=AgentTaskStatus.CANCELLED))
            .order_by("-updated_at")
            .first()
        )
        if excluded_task:
            return excluded_task
        if self.project.is_automation_excluded or self.project.is_removed_from_inventory:
            existing = AgentTask.objects.filter(project=self.project).order_by("-updated_at").first()
            if existing:
                return existing
            raise ValueError(
                f"Project '{self.project.friendly_name}' is excluded from AI automation or removed from inventory."
            )

        architecture = self.detect_architecture()
        git_plan = self.inspect_git_and_github()
        secrets_scan = self.scan_for_secrets()
        git_plan["secrets_detected"] = secrets_scan

        deployment_plan = self.select_deployment_provider(architecture, git_plan)

        # Determine task type
        has_github = git_plan.get("is_synced_with_github", False)
        is_deployable = architecture.get("is_deployable_web", False)
        has_active_deployment = deployment_plan.get("has_active_deployment", False)

        if not has_github and is_deployable:
            task_type = AgentTaskType.FULL_PIPELINE
        elif not has_github and not is_deployable:
            task_type = AgentTaskType.GITHUB_PUSH
        elif has_github and is_deployable and not has_active_deployment:
            task_type = AgentTaskType.DEPLOY_ONLY
        else:
            task_type = AgentTaskType.ANALYSIS

        # Determine task status
        critical_secrets = [s for s in secrets_scan if s.get("severity") == "critical"]
        if critical_secrets:
            status = AgentTaskStatus.BLOCKED
        elif has_github and (has_active_deployment or not is_deployable):
            status = AgentTaskStatus.COMPLETED
        else:
            status = AgentTaskStatus.PENDING_APPROVAL

        # Create or update AgentTask record
        task, created = AgentTask.objects.get_or_create(
            project=self.project,
            defaults={
                "user": self.user,
                "task_type": task_type,
                "status": status,
                "project_architecture": architecture,
                "git_plan": git_plan,
                "deployment_plan": deployment_plan,
            },
        )

        # Permanent Cancellation / Exclusion Guard: Never overwrite excluded tasks
        if not created and (task.is_excluded or task.status == AgentTaskStatus.CANCELLED):
            return task

        if not created and task.status in [
            AgentTaskStatus.DRAFT,
            AgentTaskStatus.PENDING_APPROVAL,
            AgentTaskStatus.BLOCKED,
            AgentTaskStatus.FAILED,
        ]:
            task.user = self.user or task.user
            task.task_type = task_type
            task.status = status
            task.project_architecture = architecture
            task.git_plan = git_plan
            task.deployment_plan = deployment_plan

        task.plan_hash = task.calculate_plan_hash()
        task.init_checklist()
        if critical_secrets:
            task.update_checklist_item("code_pushed", "blocked", f"{len(critical_secrets)} critical secret(s) detected in git")
        task.save()
        return task

    # ──────────────────────────────────────────────────────────────────────────
    # 1. Architecture & Framework Detection
    # ──────────────────────────────────────────────────────────────────────────

    def _detect_architecture_from_github(self) -> Optional[Dict[str, Any]]:
        """
        Inspect a remote GitHub repository when no accessible local path exists,
        enabling 1-click Deploy for GitHub-only projects directly to Vercel/Render/Netlify.
        """
        repo = self.project.github_repositories.filter(is_active=True).first()
        if not repo:
            return None

        gh = GitHubUserIntegration.objects.filter(is_active=True).first()
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "ProjectCommandCenter/2.0"}
        if gh and gh.get_access_token():
            headers["Authorization"] = f"Bearer {gh.get_access_token()}"

        def _gh_json(path: str):
            try:
                r = requests.get(f"https://api.github.com/repos/{repo.full_name}{path}", headers=headers, timeout=10)
                return r.json() if r.status_code == 200 else None
            except Exception:
                return None

        def _gh_text(path: str) -> str:
            data = _gh_json(f"/contents/{path}")
            if isinstance(data, dict) and data.get("content"):
                try:
                    return base64.b64decode(data["content"]).decode("utf-8", errors="ignore")
                except Exception:
                    return ""
            return ""

        root_items = _gh_json("/contents")
        if not isinstance(root_items, list):
            root_items = []

        files_by_name = {
            (item.get("name") or "").lower(): item.get("path") or ""
            for item in root_items
            if item.get("type") == "file"
        }
        dirs_by_name = {
            (item.get("name") or "").lower(): item.get("path") or ""
            for item in root_items
            if item.get("type") == "dir"
        }

        framework = "static_html"
        project_type = "frontend"
        languages = [repo.primary_language] if repo.primary_language else []
        build_cmd = ""
        start_cmd = ""
        output_dir = "."
        is_deployable_web = True
        reason = f"Detected deployable GitHub repository ({repo.full_name})."
        is_fullstack = False
        fe_details: Dict[str, Any] = {}
        be_details: Dict[str, Any] = {}

        if "androidmanifest.xml" in files_by_name or (
            "pubspec.yaml" in files_by_name and "web" not in dirs_by_name
        ):
            return {
                "framework": "mobile",
                "project_type": "mobile",
                "detected_languages": languages,
                "build_command": "",
                "start_command": "",
                "output_directory": "",
                "detected_env_vars": [],
                "database_required": False,
                "database_type": "",
                "is_deployable_web": False,
                "deployability_reason": "Mobile app repository — web deployment not applicable.",
                "is_fullstack_separate": False,
                "frontend_details": {},
                "backend_details": {},
                "api_architecture": "Mobile Native",
                "auth_mechanism": "None",
                "database_details": {},
                "env_inventory": [],
                "external_services": [],
            }

        # Check monorepo frontend/backend split
        fe_dir = next((dirs_by_name[k] for k in ("frontend", "client", "web", "app") if k in dirs_by_name), None)
        be_dir = next((dirs_by_name[k] for k in ("backend", "server", "api") if k in dirs_by_name), None)

        pkg_text = _gh_text("package.json")
        if not pkg_text and fe_dir:
            pkg_text = _gh_text(f"{fe_dir}/package.json")
            if pkg_text:
                fe_details["root_directory"] = fe_dir

        req_text = _gh_text("requirements.txt") or _gh_text("pyproject.toml")
        if not req_text and be_dir:
            req_text = _gh_text(f"{be_dir}/requirements.txt")
            if req_text:
                be_details["root_directory"] = be_dir

        if pkg_text:
            pkg_lower = pkg_text.lower()
            if '"next"' in pkg_lower:
                framework = "nextjs"
                build_cmd = "npm run build"
                output_dir = ".next"
            elif '"vite"' in pkg_lower:
                framework = "vite"
                build_cmd = "npm run build"
                output_dir = "dist"
            elif '"react-scripts"' in pkg_lower or '"react"' in pkg_lower:
                framework = "react"
                build_cmd = "npm run build"
                output_dir = "build" if "react-scripts" in pkg_lower else "dist"
            elif '"vue"' in pkg_lower:
                framework = "vue"
                build_cmd = "npm run build"
                output_dir = "dist"
            elif '"svelte"' in pkg_lower:
                framework = "svelte"
                build_cmd = "npm run build"
                output_dir = "dist"
            elif '"express"' in pkg_lower and not fe_dir:
                framework = "express"
                project_type = "backend"
            else:
                framework = "react"
                build_cmd = "npm run build"
                output_dir = "dist"
            reason = f"Remote GitHub repo uses {framework.title()} — ready to deploy on Vercel."
        elif "index.html" in files_by_name:
            framework = "static_html"
            output_dir = "."
            reason = "Static HTML/JS GitHub repository ready for Vercel deployment."
        elif req_text or "manage.py" in files_by_name:
            req_lower = req_text.lower()
            if "django" in req_lower or "manage.py" in files_by_name:
                framework = "django"
            elif "fastapi" in req_lower:
                framework = "fastapi"
            elif "flask" in req_lower:
                framework = "flask"
            else:
                framework = "python_generic"
            project_type = "backend"
            reason = f"Remote GitHub Python ({framework}) repository ready for deployment."
        elif fe_dir:
            framework = "react"
            fe_details["root_directory"] = fe_dir
            build_cmd = "npm run build"
            output_dir = "dist"
            reason = f"Frontend directory '{fe_dir}/' ready for Vercel deployment."
        elif (repo.primary_language or "").lower() in ("", "markdown") and not files_by_name.get("index.html"):
            has_any_code = any(
                fn.endswith((".js", ".jsx", ".ts", ".tsx", ".html", ".py"))
                for fn in files_by_name
            )
            if not has_any_code:
                is_deployable_web = False
                framework = "documentation"
                project_type = "other"
                reason = "Documentation/notes repository without deployable web code."

        if fe_details and not fe_details.get("framework"):
            fe_details.update(
                {
                    "framework": framework,
                    "build_command": build_cmd,
                    "output_directory": output_dir,
                    "languages": languages,
                }
            )
        if be_details and not be_details.get("framework"):
            be_details.update({"framework": "python_generic", "languages": ["Python"]})
        if fe_dir and be_dir and pkg_text and req_text:
            is_fullstack = True
            project_type = "fullstack"

        return {
            "framework": framework,
            "project_type": project_type,
            "detected_languages": languages,
            "build_command": build_cmd,
            "start_command": start_cmd,
            "output_directory": output_dir,
            "detected_env_vars": [],
            "database_required": False,
            "database_type": "",
            "is_deployable_web": is_deployable_web,
            "deployability_reason": reason,
            "is_fullstack_separate": is_fullstack,
            "frontend_details": fe_details,
            "backend_details": be_details,
            "api_architecture": "REST" if is_deployable_web else "None",
            "auth_mechanism": "None",
            "database_details": {},
            "env_inventory": [],
            "external_services": [],
        }

    def detect_architecture(self) -> Dict[str, Any]:
        """Inspect filesystem (or remote GitHub repo when local path is absent) to classify project type and build settings."""
        if not self.local_path or not os.path.exists(self.local_path):
            remote_arch = self._detect_architecture_from_github()
            if remote_arch is not None:
                return remote_arch
            return {
                "framework": "unknown",
                "project_type": "unknown",
                "detected_languages": [],
                "build_command": "",
                "start_command": "",
                "output_directory": "",
                "detected_env_vars": [],
                "database_required": False,
                "database_type": "",
                "is_deployable_web": False,
                "deployability_reason": "Local directory and remote GitHub repository were not accessible.",
                "is_fullstack_separate": False,
                "frontend_details": {},
                "backend_details": {},
                "api_architecture": "None",
                "auth_mechanism": "None",
                "database_details": {},
                "env_inventory": [],
                "external_services": [],
            }

        path = Path(self.local_path)
        package_json_path = path / "package.json"
        requirements_path = path / "requirements.txt"
        pyproject_path = path / "pyproject.toml"
        manage_py_path = path / "manage.py"
        android_manifest = path / "app" / "src" / "main" / "AndroidManifest.xml"
        build_gradle = path / "build.gradle"
        index_html = path / "index.html"

        # Check for multi-tier / separate subdirectories first
        sub_fe, sub_be = self._discover_sub_services(path)
        is_fullstack_separate = bool(sub_fe and sub_be)

        framework = "generic"
        project_type = "web"
        languages = []
        build_cmd = ""
        start_cmd = ""
        output_dir = ""
        is_deployable_web = True
        deployability_reason = "Ready for web deployment."
        db_required = False
        db_type = ""

        fe_details = {}
        be_details = {}

        # Check Android / Mobile
        if android_manifest.exists() or (build_gradle.exists() and "com.android" in self._read_safe(build_gradle)):
            framework = "android"
            project_type = "mobile_android"
            languages = ["Kotlin", "Java"]
            is_deployable_web = False
            deployability_reason = "Android mobile application. Source code can be pushed to GitHub, but web deployment is not applicable."
            return {
                "framework": framework,
                "project_type": project_type,
                "detected_languages": languages,
                "build_command": "./gradlew assembleRelease",
                "start_command": "",
                "output_directory": "app/build/outputs/apk",
                "detected_env_vars": [],
                "database_required": False,
                "database_type": "Room / SQLite (embedded)",
                "is_deployable_web": is_deployable_web,
                "deployability_reason": deployability_reason,
                "is_fullstack_separate": False,
                "frontend_details": {},
                "backend_details": {},
                "api_architecture": "Mobile Native",
                "auth_mechanism": "Local / Firebase",
                "database_details": {"engine": "SQLite / Room", "status": "embedded"},
                "env_inventory": [],
                "external_services": [],
            }

        # Full-stack separate repository (Frontend + Backend in distinct folders)
        if is_fullstack_separate:
            project_type = "fullstack"
            fe_details = self._inspect_node_app(sub_fe)
            be_details = self._inspect_backend_app(sub_be)

            framework = fe_details.get("framework", "react")
            build_cmd = fe_details.get("build_command", "npm run build")
            start_cmd = fe_details.get("start_command", "npm start")
            output_dir = fe_details.get("output_directory", "dist")

            languages = list(set(fe_details.get("languages", []) + be_details.get("languages", [])))
            deployability_reason = f"Full-stack architecture: Frontend ({framework}) in '{sub_fe.name}/' and Backend ({be_details.get('framework')}) in '{sub_be.name}/'."

        # Single-tier Node.js / Next.js / React at root
        elif package_json_path.exists():
            fe_details = self._inspect_node_app(path)
            framework = fe_details.get("framework", "generic_node")
            project_type = "fullstack" if framework == "nextjs" else ("backend" if framework in ["express", "nestjs"] else "frontend")
            languages = fe_details.get("languages", ["JavaScript"])
            build_cmd = fe_details.get("build_command", "")
            start_cmd = fe_details.get("start_command", "")
            output_dir = fe_details.get("output_directory", "")
            deployability_reason = f"{framework.title()} application ready for deployment."

        # Single-tier Python / Django / Flask / FastAPI at root
        elif manage_py_path.exists() or requirements_path.exists() or pyproject_path.exists():
            be_details = self._inspect_backend_app(path)
            framework = be_details.get("framework", "python_generic")
            project_type = "backend"
            languages = be_details.get("languages", ["Python"])
            build_cmd = be_details.get("build_command", "")
            start_cmd = be_details.get("start_command", "")
            output_dir = be_details.get("output_directory", "")
            is_deployable_web = be_details.get("is_deployable", True)
            deployability_reason = be_details.get("reason", "Python service ready for deployment.")

        # Static HTML
        elif index_html.exists():
            framework = "static_html"
            project_type = "frontend"
            languages = ["HTML", "CSS", "JavaScript"]
            build_cmd = ""
            start_cmd = ""
            output_dir = "."
            deployability_reason = "Static HTML site compatible with Vercel and Netlify."

        else:
            framework = "unknown"
            project_type = "other"
            is_deployable_web = False
            deployability_reason = "No recognized web framework or build system detected."

        # Detect Database details
        db_details = self._detect_database_details(path, sub_fe, sub_be)
        if db_details.get("engine") and db_details.get("engine") != "None":
            db_required = True
            db_type = db_details.get("engine")

        # Detect Auth mechanism
        auth_mech = self._detect_auth_mechanism(path, sub_fe, sub_be)

        # Detect API architecture
        api_arch = self._detect_api_architecture(path, sub_fe, sub_be)

        # Build full Environment Variable Inventory
        env_inventory = self._build_env_inventory(path, sub_fe, sub_be)
        detected_env_vars = [item["key"] for item in env_inventory]

        # Detect External Services
        external_services = self._detect_external_services(path, sub_fe, sub_be)

        return {
            "framework": framework,
            "project_type": project_type,
            "detected_languages": languages,
            "build_command": build_cmd,
            "start_command": start_cmd,
            "output_directory": output_dir,
            "detected_env_vars": detected_env_vars,
            "database_required": db_required,
            "database_type": db_type,
            "is_deployable_web": is_deployable_web,
            "deployability_reason": deployability_reason,
            # Enhanced Full-Stack & Database Metadata
            "is_fullstack_separate": is_fullstack_separate,
            "frontend_details": fe_details,
            "backend_details": be_details,
            "api_architecture": api_arch,
            "auth_mechanism": auth_mech,
            "database_details": db_details,
            "env_inventory": env_inventory,
            "external_services": external_services,
        }

    # ──────────────────────────────────────────────────────────────────────────
    # Sub-service Inspection Helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _discover_sub_services(self, path: Path) -> Tuple[Optional[Path], Optional[Path]]:
        """Identify if project contains separate frontend and backend subdirectories."""
        fe_candidates = ["frontend", "client", "frontend-web", "web", "ui"]
        be_candidates = ["backend", "server", "api", "Backend", "Server"]

        sub_fe = None
        for cand in fe_candidates:
            target = path / cand
            if target.is_dir() and ((target / "package.json").exists() or (target / "index.html").exists()):
                sub_fe = target
                break

        sub_be = None
        for cand in be_candidates:
            target = path / cand
            if target.is_dir() and (
                (target / "package.json").exists()
                or (target / "requirements.txt").exists()
                or (target / "manage.py").exists()
                or (target / "server.js").exists()
                or (target / "app.py").exists()
            ):
                sub_be = target
                break

        return sub_fe, sub_be

    def _inspect_node_app(self, app_path: Path) -> Dict[str, Any]:
        """Inspect a Node.js / React / Next.js app directory."""
        pkg_file = app_path / "package.json"
        pkg_data = self._read_json_safe(pkg_file) if pkg_file.exists() else {}
        deps = {**pkg_data.get("dependencies", {}), **pkg_data.get("devDependencies", {})}
        scripts = pkg_data.get("scripts", {})

        languages = ["TypeScript" if (app_path / "tsconfig.json").exists() else "JavaScript"]

        if "next" in deps:
            return {
                "framework": "nextjs",
                "languages": languages,
                "root_directory": app_path.name if app_path != Path(self.local_path) else "",
                "build_command": scripts.get("build", "next build"),
                "start_command": scripts.get("start", "next start"),
                "output_directory": "",  # Vercel handles Next.js natively
                "is_deployable": True,
            }
        elif "react" in deps:
            is_vite = "vite" in deps or (app_path / "vite.config.ts").exists() or (app_path / "vite.config.js").exists()
            return {
                "framework": "react",
                "languages": languages,
                "root_directory": app_path.name if app_path != Path(self.local_path) else "",
                "build_command": scripts.get("build", "npm run build"),
                "start_command": scripts.get("start", "serve -s dist" if is_vite else "serve -s build"),
                "output_directory": "dist" if is_vite else "build",
                "is_deployable": True,
            }
        elif "vue" in deps:
            return {
                "framework": "vue",
                "languages": languages,
                "root_directory": app_path.name if app_path != Path(self.local_path) else "",
                "build_command": scripts.get("build", "npm run build"),
                "start_command": scripts.get("start", "serve -s dist"),
                "output_directory": "dist",
                "is_deployable": True,
            }
        elif "express" in deps or (app_path / "server.js").exists():
            return {
                "framework": "express",
                "languages": languages,
                "root_directory": app_path.name if app_path != Path(self.local_path) else "",
                "build_command": scripts.get("build", "npm install"),
                "start_command": scripts.get("start", "node server.js"),
                "output_directory": "",
                "is_deployable": True,
            }
        elif "@nestjs/core" in deps:
            return {
                "framework": "nestjs",
                "languages": languages,
                "root_directory": app_path.name if app_path != Path(self.local_path) else "",
                "build_command": scripts.get("build", "npm run build"),
                "start_command": scripts.get("start", "npm run start:prod"),
                "output_directory": "dist",
                "is_deployable": True,
            }

        return {
            "framework": "node_generic",
            "languages": languages,
            "root_directory": app_path.name if app_path != Path(self.local_path) else "",
            "build_command": scripts.get("build", "npm install"),
            "start_command": scripts.get("start", "node index.js"),
            "output_directory": "",
            "is_deployable": True,
        }

    def _inspect_backend_app(self, app_path: Path) -> Dict[str, Any]:
        """Inspect a backend app (Python/Django/Node/Express)."""
        root_dir_name = app_path.name if app_path != Path(self.local_path) else ""

        # Django
        if (app_path / "manage.py").exists():
            return {
                "framework": "django",
                "languages": ["Python"],
                "root_directory": root_dir_name,
                "build_command": "pip install -r requirements.txt && python manage.py collectstatic --noinput",
                "start_command": "gunicorn config.wsgi:application",
                "output_directory": "staticfiles",
                "is_deployable": True,
            }

        # Python / Flask / FastAPI
        req_file = app_path / "requirements.txt"
        if req_file.exists():
            req_text = self._read_safe(req_file).lower()
            if "fastapi" in req_text:
                return {
                    "framework": "fastapi",
                    "languages": ["Python"],
                    "root_directory": root_dir_name,
                    "build_command": "pip install -r requirements.txt",
                    "start_command": "uvicorn main:app --host 0.0.0.0 --port 10000",
                    "output_directory": "",
                    "is_deployable": True,
                }
            elif "flask" in req_text:
                return {
                    "framework": "flask",
                    "languages": ["Python"],
                    "root_directory": root_dir_name,
                    "build_command": "pip install -r requirements.txt",
                    "start_command": "gunicorn app:app",
                    "output_directory": "",
                    "is_deployable": True,
                }

        # Express / Node in backend folder
        pkg_file = app_path / "package.json"
        if pkg_file.exists() or (app_path / "server.js").exists():
            return self._inspect_node_app(app_path)

        return {
            "framework": "python_generic",
            "languages": ["Python"],
            "root_directory": root_dir_name,
            "build_command": "pip install -r requirements.txt",
            "start_command": "python app.py",
            "output_directory": "",
            "is_deployable": True,
        }

    # ──────────────────────────────────────────────────────────────────────────
    # Database, Auth & Architecture Detection
    # ──────────────────────────────────────────────────────────────────────────

    def _detect_database_details(self, root_path: Path, sub_fe: Optional[Path], sub_be: Optional[Path]) -> Dict[str, Any]:
        """Deep detection of database engine, existing connections, migrations, and persistent storage needs."""
        all_pkg_deps = {}
        for path_target in [root_path, sub_fe, sub_be]:
            if path_target and (path_target / "package.json").exists():
                pkg = self._read_json_safe(path_target / "package.json")
                all_pkg_deps.update(pkg.get("dependencies", {}))
                all_pkg_deps.update(pkg.get("devDependencies", {}))

        all_req_text = ""
        for path_target in [root_path, sub_fe, sub_be]:
            if path_target and (path_target / "requirements.txt").exists():
                all_req_text += self._read_safe(path_target / "requirements.txt").lower() + " "

        db_engine = "None"
        env_key = "DATABASE_URL"
        migration_system = "none"
        is_ephemeral_warning = False
        recommendation = ""

        # MongoDB
        if any(k in all_pkg_deps for k in ["mongoose", "mongodb", "multer-gridfs-storage"]) or "pymongo" in all_req_text:
            db_engine = "MongoDB"
            env_key = "MONGO_URI"
            recommendation = "Compatible with MongoDB Atlas or managed MongoDB instance."

        # PostgreSQL
        elif (
            "django" in all_req_text
            or any(k in all_req_text for k in ["psycopg", "psycopg2", "asyncpg"])
            or any(k in all_pkg_deps for k in ["pg", "postgres", "@prisma/client", "typeorm", "sequelize"])
        ):
            db_engine = "PostgreSQL"
            env_key = "DATABASE_URL"
            recommendation = "Compatible with Neon Serverless Postgres or Render PostgreSQL."
            if "django" in all_req_text or (root_path / "manage.py").exists() or (sub_be and (sub_be / "manage.py").exists()):
                migration_system = "django"
            elif "@prisma/client" in all_pkg_deps:
                migration_system = "prisma"

        # Supabase
        elif any(k in all_pkg_deps for k in ["@supabase/supabase-js", "@supabase/ssr"]):
            db_engine = "Supabase"
            env_key = "NEXT_PUBLIC_SUPABASE_URL"
            recommendation = "Managed Supabase Postgres & Auth backend."

        # SQLite
        elif (root_path / "db.sqlite3").exists() or (sub_be and (sub_be / "db.sqlite3").exists()) or "sqlite3" in all_req_text:
            db_engine = "SQLite"
            env_key = "DATABASE_URL"
            is_ephemeral_warning = True
            recommendation = "Warning: Cloud serverless/free tiers have ephemeral storage. Data will reset on restart. Recommend migrating to PostgreSQL for production."

        # Check existing connection configuration in local env files
        env_files = self._find_all_env_files(root_path)
        existing_val = ""
        for ef in env_files:
            content = self._read_safe(ef)
            for line in content.splitlines():
                line = line.strip()
                if line.startswith(f"{env_key}=") or line.startswith("MONGODB_URI=") or line.startswith("DATABASE_URL="):
                    parts = line.split("=", 1)
                    if len(parts) == 2 and parts[1].strip():
                        existing_val = parts[1].strip().strip('"\'')
                        break
            if existing_val:
                break

        is_configured = bool(existing_val and not any(k in existing_val for k in ["localhost", "127.0.0.1", "dummy", "your_"]))

        return {
            "engine": db_engine,
            "env_key": env_key,
            "existing_connection_configured": is_configured,
            "has_local_connection": bool(existing_val and ("localhost" in existing_val or "127.0.0.1" in existing_val)),
            "migration_system": migration_system,
            "is_ephemeral_warning": is_ephemeral_warning,
            "recommendation": recommendation,
        }

    def _detect_auth_mechanism(self, root_path: Path, sub_fe: Optional[Path], sub_be: Optional[Path]) -> str:
        """Detect the project's user authentication mechanism."""
        all_pkg_deps = {}
        for p in [root_path, sub_fe, sub_be]:
            if p and (p / "package.json").exists():
                pkg = self._read_json_safe(p / "package.json")
                all_pkg_deps.update(pkg.get("dependencies", {}))
                all_pkg_deps.update(pkg.get("devDependencies", {}))

        all_req = ""
        for p in [root_path, sub_fe, sub_be]:
            if p and (p / "requirements.txt").exists():
                all_req += self._read_safe(p / "requirements.txt").lower() + " "

        if any(k in all_pkg_deps for k in ["firebase", "@firebase/auth"]):
            return "Firebase Auth"
        elif any(k in all_pkg_deps for k in ["@supabase/supabase-js", "@supabase/ssr"]):
            return "Supabase Auth"
        elif any(k in all_pkg_deps for k in ["next-auth", "@auth/core"]):
            return "NextAuth / Auth.js"
        elif any(k in all_pkg_deps for k in ["@clerk/nextjs", "@clerk/clerk-react"]):
            return "Clerk Authentication"
        elif any(k in all_pkg_deps for k in ["jsonwebtoken", "jwt-decode"]) or "simplejwt" in all_req:
            return "JWT Authentication"
        elif "django.contrib.auth" in all_req or "express-session" in all_pkg_deps:
            return "Session / Cookie Authentication"

        return "Custom / None"

    def _detect_api_architecture(self, root_path: Path, sub_fe: Optional[Path], sub_be: Optional[Path]) -> str:
        """Detect API architecture style."""
        all_pkg_deps = {}
        for p in [root_path, sub_fe, sub_be]:
            if p and (p / "package.json").exists():
                pkg = self._read_json_safe(p / "package.json")
                all_pkg_deps.update(pkg.get("dependencies", {}))

        if any(k in all_pkg_deps for k in ["socket.io", "ws"]):
            return "REST + WebSocket Realtime"
        elif any(k in all_pkg_deps for k in ["graphql", "apollo-server"]):
            return "GraphQL API"
        elif sub_be or (root_path / "manage.py").exists() or (root_path / "server.js").exists():
            return "REST API"
        elif (root_path / "app" / "api").exists() or (root_path / "pages" / "api").exists():
            return "Next.js Route Handlers"
        return "Client-Side SPA"

    def _detect_external_services(self, root_path: Path, sub_fe: Optional[Path], sub_be: Optional[Path]) -> List[str]:
        """Detect third-party external integrations."""
        services = set()
        all_text = ""
        for p in [root_path, sub_fe, sub_be]:
            if p:
                for cand in [p / "package.json", p / "requirements.txt"]:
                    if cand.exists():
                        all_text += self._read_safe(cand).lower() + " "

        if "stripe" in all_text:
            services.add("Stripe Payments")
        if any(k in all_text for k in ["@google/generative-ai", "openai", "anthropic"]):
            services.add("AI / LLM API (Google Gemini / OpenAI)")
        if "cloudinary" in all_text:
            services.add("Cloudinary Media Storage")
        if any(k in all_text for k in ["aws-sdk", "@aws-sdk", "boto3"]):
            services.add("AWS Cloud / S3")
        if any(k in all_text for k in ["nodemailer", "resend", "sendgrid"]):
            services.add("Email Service (SMTP / Resend)")

        return sorted(list(services))

    # ──────────────────────────────────────────────────────────────────────────
    # Environment Variable Inventory & Classification
    # ──────────────────────────────────────────────────────────────────────────

    def _find_all_env_files(self, project_path: Path) -> List[Path]:
        """Discover all environment variable files across the repository, ignoring node_modules and venv."""
        env_files = []
        for root, dirs, files in os.walk(project_path):
            dirs[:] = [d for d in dirs if d not in {".git", "node_modules", "venv", ".venv", "dist", "build", ".next", "__pycache__"}]
            for f in files:
                if f.startswith(".env") or f in ["example.env", "local.env"]:
                    env_files.append(Path(root) / f)
        return env_files

    def _build_env_inventory(self, root_path: Path, sub_fe: Optional[Path], sub_be: Optional[Path]) -> List[Dict[str, Any]]:
        """
        Build a secure, classified inventory of all environment variables across frontend & backend.
        Never exposes raw secrets; values are masked for safe dashboard display.
        """
        env_files = self._find_all_env_files(root_path)
        var_dict = {}

        for ef in env_files:
            rel = ef.relative_to(root_path).as_posix()
            is_fe_file = "frontend" in rel.lower() or "client" in rel.lower()
            is_example_file = ".example" in rel or ".sample" in rel

            content = self._read_safe(ef)
            for line in content.splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"\'')

                if not re.match(r"^[A-Z0-9_]+$", k):
                    continue

                if k in {"PATH", "HOME", "USER", "SHELL", "PWD", "LANG", "TERM"}:
                    continue

                target = "frontend" if (is_fe_file or k.startswith(("NEXT_PUBLIC_", "VITE_", "REACT_APP_"))) else "backend"
                category = self._classify_env_key(k, target)

                if k not in var_dict:
                    var_dict[k] = {
                        "key": k,
                        "category": category,
                        "target": target,
                        "has_local_value": False,
                        "masked_value": "",
                        "is_required": is_example_file,
                        "description": self._describe_env_key(k),
                    }

                if not is_example_file and v:
                    var_dict[k]["has_local_value"] = True
                    var_dict[k]["masked_value"] = self._mask_secret_value(v)
                elif is_example_file:
                    var_dict[k]["is_required"] = True

        # Sort items: frontend public first, then backend secrets
        sorted_items = sorted(
            var_dict.values(),
            key=lambda x: (0 if x["target"] == "frontend" else 1, x["category"], x["key"]),
        )
        return sorted_items

    def _classify_env_key(self, key: str, target: str) -> str:
        """Classify environment variable into structured security categories."""
        if key.startswith(("NEXT_PUBLIC_", "VITE_", "REACT_APP_", "PUBLIC_")):
            return "frontend_public"
        if any(w in key for w in ["DATABASE", "MONGO", "POSTGRES", "SQLITE", "MYSQL", "REDIS", "DB_"]):
            return "database"
        if any(w in key for w in ["JWT", "AUTH", "SECRET_KEY", "SESSION", "PASSWORD", "PASS", "CLERK", "FIREBASE_PRIVATE"]):
            return "auth"
        if any(w in key for w in ["STRIPE", "OPENAI", "GEMINI", "AWS", "S3", "CLOUDINARY", "RESEND", "SENDGRID", "MAIL", "TWILIO"]):
            return "third_party_api"
        if key in ["PORT", "NODE_ENV", "CORS_ALLOWED_ORIGINS", "FRONTEND_URL", "BACKEND_URL", "ALLOWED_HOSTS", "HOST", "DEBUG"]:
            return "deployment"
        if target == "backend":
            return "backend_secret"
        return "frontend_public"

    def _describe_env_key(self, key: str) -> str:
        """Provide human-readable explanation for an environment variable."""
        if "API_URL" in key:
            return "Backend REST API endpoint URL"
        if "DATABASE_URL" in key or "POSTGRES" in key:
            return "PostgreSQL database connection URI"
        if "MONGO" in key:
            return "MongoDB cluster connection URI"
        if "JWT" in key or "SECRET_KEY" in key:
            return "Cryptographic token signing secret"
        if "CORS" in key or "FRONTEND_URL" in key:
            return "Cross-origin allowed frontend domain"
        if "PORT" in key:
            return "HTTP server listening port"
        if "STRIPE" in key:
            return "Stripe payment processing API credential"
        if any(k in key for k in ["OPENAI", "GEMINI"]):
            return "AI model / LLM provider API key"
        return "Application configuration variable"

    def _mask_secret_value(self, val: str) -> str:
        """Mask a sensitive value safely for display."""
        if not val:
            return ""
        val = val.strip()
        if len(val) <= 6:
            return "***"
        return f"{val[:3]}...{val[-4:]}"

    # ──────────────────────────────────────────────────────────────────────────
    # 2. Git & GitHub Inspection
    # ──────────────────────────────────────────────────────────────────────────

    def inspect_git_and_github(self) -> Dict[str, Any]:
        """Inspect local Git repository state and existing GitHub mappings."""
        has_git = False
        current_branch = "main"
        uncommitted_count = 0
        has_commits = False
        remote_url = ""
        remote_name = "origin"
        is_synced_with_github = False

        folder_name = os.path.basename(self.local_path) if self.local_path else self.project.friendly_name
        sanitized_repo_name = re.sub(r"[^a-zA-Z0-9._-]", "-", folder_name).strip("-").lower()
        if not sanitized_repo_name:
            sanitized_repo_name = f"project-{self.project.id.hex[:8]}"

        target_repo_name = sanitized_repo_name
        # Permanent Policy: New repositories are PUBLIC by default
        target_visibility = "public"

        # Check existing database mapping
        mapped_repo = self.project.github_repositories.filter(is_active=True).first()
        if mapped_repo:
            target_repo_name = mapped_repo.name
            remote_url = mapped_repo.html_url or mapped_repo.clone_url
            target_visibility = "private" if mapped_repo.is_private else "public"

        if self.local_path and os.path.exists(self.local_path):
            git_dir = os.path.join(self.local_path, ".git")
            if os.path.isdir(git_dir):
                has_git = True
                out, code = self._run_git(["branch", "--show-current"])
                if code == 0 and out.strip():
                    current_branch = out.strip()

                out, code = self._run_git(["status", "--porcelain"])
                if code == 0:
                    uncommitted_count = len([line for line in out.splitlines() if line.strip()])

                out, code = self._run_git(["rev-parse", "--verify", "HEAD"])
                has_commits = (code == 0 and bool(out.strip()))

                out, code = self._run_git(["remote", "-v"])
                if code == 0 and out:
                    for line in out.splitlines():
                        parts = line.split()
                        if len(parts) >= 2:
                            remote_name = parts[0]
                            remote_url = parts[1]
                            break

                if has_commits and remote_url:
                    out, code = self._run_git(["log", "@{u}..HEAD", "--oneline"])
                    if code == 0 and not out.strip() and uncommitted_count == 0:
                        is_synced_with_github = True

        if self.project.status in ["github_only", "github_deployed"] and mapped_repo:
            if not self.local_path or uncommitted_count == 0:
                is_synced_with_github = True

        operations = []
        if not has_git:
            operations = ["init_git", "ensure_safe_gitignore", "initial_commit", "create_github_repo", "add_remote", "push_main"]
        elif not remote_url:
            if uncommitted_count > 0:
                operations.append("ensure_safe_gitignore")
                operations.append("commit_pending_changes")
            operations.extend(["create_github_repo", "add_remote", "push_main"])
        elif not is_synced_with_github:
            if uncommitted_count > 0:
                operations.append("ensure_safe_gitignore")
                operations.append("commit_pending_changes")
            operations.append("push_main")
        else:
            operations = ["verified_on_github"]

        return {
            "has_git": has_git,
            "current_branch": current_branch,
            "has_commits": has_commits,
            "uncommitted_changes_count": uncommitted_count,
            "remote_url": remote_url,
            "remote_name": remote_name,
            "target_repo_name": target_repo_name,
            "target_visibility": target_visibility,
            "is_synced_with_github": is_synced_with_github,
            "operations": operations,
        }

    # ──────────────────────────────────────────────────────────────────────────
    # 3. Secret & Credential Scanning
    # ──────────────────────────────────────────────────────────────────────────

    def scan_for_secrets(self) -> List[Dict[str, Any]]:
        """Scan local files for unignored secrets, private keys, or exposed credentials."""
        if not self.local_path or not os.path.exists(self.local_path):
            return []

        findings = []
        path = Path(self.local_path)
        gitignore_path = path / ".gitignore"
        gitignore_text = self._read_safe(gitignore_path) if gitignore_path.exists() else ""

        for sensitive_file in SENSITIVE_FILES:
            target = path / sensitive_file
            if target.exists():
                is_ignored = (
                    sensitive_file in gitignore_text
                    or f"*{sensitive_file}*" in gitignore_text
                    or ".env" in gitignore_text
                )
                if not is_ignored:
                    findings.append({
                        "file": sensitive_file,
                        "severity": "critical",
                        "message": f"Sensitive file '{sensitive_file}' exists and is NOT listed in .gitignore.",
                        "recommendation": "Add to .gitignore before pushing to GitHub.",
                    })

        if (path / ".git").is_dir():
            out, code = self._run_git(["ls-files"])
            if code == 0:
                tracked = out.splitlines()
                for sensitive_file in SENSITIVE_FILES:
                    for t in tracked:
                        t_clean = t.strip()
                        if t_clean == sensitive_file or t_clean.endswith("/" + sensitive_file) or ".env" in t_clean.lower():
                            if any(k in t_clean.lower() for k in [".example", ".sample", "next-env.d.ts"]):
                                continue
                            findings.append({
                                "file": t_clean,
                                "severity": "critical",
                                "message": f"Sensitive file '{t_clean}' is currently tracked by Git!",
                                "recommendation": "Untrack file from git (git rm --cached) before pushing.",
                            })

        sample_extensions = {".py", ".js", ".ts", ".jsx", ".tsx", ".json", ".yaml", ".yml", ".html"}
        skip_dirs = {".git", "node_modules", "venv", ".venv", "dist", "build", ".next", "__pycache__", ".turbo"}

        for root, dirs, files in os.walk(self.local_path):
            dirs[:] = [
                d for d in dirs
                if d not in skip_dirs
                and "venv" not in d.lower()
                and "site-packages" not in d.lower()
                and not d.startswith(".")
            ]
            for fname in files:
                if fname.startswith(".env"):
                    continue
                ext = os.path.splitext(fname)[1].lower()
                if ext in sample_extensions:
                    fpath = os.path.join(root, fname)
                    rel_path = os.path.relpath(fpath, self.local_path)
                    try:
                        if os.path.getsize(fpath) < 500 * 1024:
                            content = self._read_safe(Path(fpath))
                            for pattern, desc in SECRET_PATTERNS:
                                m = re.search(pattern, content)
                                if m:
                                    val = m.group(0)
                                    val_low = val.lower()
                                    token_body = val.split("_", 1)[-1] if "_" in val else val
                                    if (
                                        "dummy" in val_low
                                        or "example" in val_low
                                        or "placeholder" in val_low
                                        or "xxxx" in val_low
                                        or "000000" in val_low
                                        or "your_" in val_low
                                        or len(set(token_body)) <= 3
                                        or "${" in val
                                        or "@db:" in val
                                        or "@localhost:" in val
                                        or "@127.0.0.1:" in val
                                        or "postgres:postgres" in val
                                    ):
                                        continue
                                    findings.append({
                                        "file": rel_path,
                                        "severity": "critical",
                                        "message": f"Real {desc} detected in '{rel_path}'.",
                                        "recommendation": "Replace with environment variable reference before deployment.",
                                    })
                                    break
                    except Exception:
                        pass

        return findings

    # ──────────────────────────────────────────────────────────────────────────
    # 4. Intelligent Deployment Provider Selection (Multi-Service & Database Aware)
    # ──────────────────────────────────────────────────────────────────────────

    def select_deployment_provider(self, architecture: Dict[str, Any], git_plan: Dict[str, Any]) -> Dict[str, Any]:
        """Match architecture with user's connected accounts, supporting multi-service full-stack applications."""
        from .cloudflare_policy import classify_cloudflare_free
        cloudflare_account = ProviderAccount.objects.filter(
            provider="cloudflare", is_active=True, status="active"
        ).first()
        cloudflare_compatibility = classify_cloudflare_free(
            self.project,
            architecture,
            cloudflare_account,
        )
        existing_deployment = self.project.deployments.filter(is_active=True).first()
        is_multi_service = architecture.get("is_fullstack_separate", False)
        fe_details = architecture.get("frontend_details", {})
        be_details = architecture.get("backend_details", {})
        db_details = architecture.get("database_details", {})

        if existing_deployment:
            return {
                "has_active_deployment": True,
                "provider": existing_deployment.provider,
                "provider_account_id": str(existing_deployment.provider_account_id) if existing_deployment.provider_account_id else "",
                "provider_account_label": existing_deployment.provider_account_name or existing_deployment.provider_account_email or "Existing Deployment",
                "production_url": existing_deployment.production_url,
                "status": existing_deployment.status,
                "is_multi_service": is_multi_service,
                "target_service_type": "fullstack_monorepo" if is_multi_service else "single_service",
                "backend_service": be_details,
                "frontend_service": fe_details,
                "database_plan": {
                    "technology": db_details.get("engine", "None"),
                    "env_key": db_details.get("env_key", "DATABASE_URL"),
                    "is_configured": db_details.get("existing_connection_configured", False),
                    "is_ephemeral_warning": db_details.get("is_ephemeral_warning", False),
                    "recommendation": db_details.get("recommendation", ""),
                },
                "operations": ["already_deployed"],
                "potential_cost": "Free / Active Tier",
                "cloudflare_compatibility": cloudflare_compatibility,
            }

        if not architecture.get("is_deployable_web", False):
            return {
                "has_active_deployment": False,
                "provider": "none",
                "provider_account_id": "",
                "provider_account_label": "Not Applicable",
                "target_service_type": "none",
                "configuration": {},
                "operations": ["skip_web_deployment"],
                "potential_cost": "No cost (code hosting only)",
                "reason": architecture.get("deployability_reason", "Not a deployable web application."),
                "cloudflare_compatibility": cloudflare_compatibility,
            }

        vercel_acc = _select_preferred_provider_account(DeploymentProvider.VERCEL)
        netlify_acc = _select_preferred_provider_account(DeploymentProvider.NETLIFY)
        render_acc = _select_preferred_provider_account(DeploymentProvider.RENDER)
        user_accounts = [a for a in (vercel_acc, netlify_acc, render_acc) if a is not None]

        is_multi_service = architecture.get("is_fullstack_separate", False)
        fe_details = architecture.get("frontend_details", {})
        be_details = architecture.get("backend_details", {})
        db_details = architecture.get("database_details", {})

        # MULTI-SERVICE FULL-STACK PLAN
        if is_multi_service:
            fe_provider = "vercel" if vercel_acc else ("netlify" if netlify_acc else "none")
            fe_account = vercel_acc or netlify_acc
            be_provider = "render" if render_acc else "none"
            be_account = render_acc

            # Determine API Binding Key (what frontend looks for)
            fe_fw = fe_details.get("framework", "react")
            if fe_fw == "nextjs":
                api_key_name = "NEXT_PUBLIC_API_URL"
            elif fe_fw == "react" and "vite" in str(fe_details.get("build_command", "")).lower():
                api_key_name = "VITE_API_URL"
            else:
                api_key_name = "REACT_APP_API_URL"

            operations = [
                "validate_database_connection",
                "sync_backend_environment_variables",
                "deploy_backend_service",
                "verify_backend_health",
                "bind_frontend_api_url",
                "configure_backend_cors",
                "deploy_frontend_service",
                "verify_frontend_health",
                "verify_end_to_end_api",
            ]

            return {
                "has_active_deployment": False,
                "provider": fe_provider,  # Primary public provider
                "provider_account_id": str(fe_account.id) if fe_account else "",
                "provider_account_label": fe_account.display_name if fe_account else "Account Required",
                "target_service_type": "fullstack_monorepo",
                "is_multi_service": True,
                "backend_provider": be_provider,
                "backend_account_id": str(be_account.id) if be_account else "",
                "frontend_provider": fe_provider,
                "frontend_account_id": str(fe_account.id) if fe_account else "",
                "backend_service": {
                    "framework": be_details.get("framework", "node"),
                    "root_directory": be_details.get("root_directory", "backend"),
                    "build_command": be_details.get("build_command", "npm install"),
                    "start_command": be_details.get("start_command", "node server.js"),
                },
                "frontend_service": {
                    "framework": fe_details.get("framework", "react"),
                    "root_directory": fe_details.get("root_directory", "frontend"),
                    "build_command": fe_details.get("build_command", "npm run build"),
                    "output_directory": fe_details.get("output_directory", "dist"),
                },
                "connection_binding": {
                    "frontend_api_key": api_key_name,
                    "backend_cors_key": "CORS_ALLOWED_ORIGINS",
                },
                "database_plan": {
                    "technology": db_details.get("engine", "None"),
                    "env_key": db_details.get("env_key", "DATABASE_URL"),
                    "is_configured": db_details.get("existing_connection_configured", False),
                    "is_ephemeral_warning": db_details.get("is_ephemeral_warning", False),
                    "recommendation": db_details.get("recommendation", ""),
                },
                "operations": operations,
                "potential_cost": "Free Tier (Render Web Service + Vercel Starter)",
                "cloudflare_compatibility": cloudflare_compatibility,
            }

        # SINGLE-SERVICE PLAN
        framework = architecture.get("framework", "")
        selected_provider = "none"
        selected_account = None
        service_type = "web_service"

        if framework in ["nextjs", "react", "vue", "svelte", "nuxt", "vite", "static_html"]:
            if vercel_acc:
                selected_provider = "vercel"
                selected_account = vercel_acc
                service_type = "frontend"
            elif netlify_acc:
                selected_provider = "netlify"
                selected_account = netlify_acc
                service_type = "frontend"
            elif render_acc:
                selected_provider = "render"
                selected_account = render_acc
                service_type = "static_site"
        elif framework in ["django", "flask", "fastapi", "express", "nestjs", "python_generic"]:
            if vercel_acc and framework in ["express", "python_generic"]:
                selected_provider = "vercel"
                selected_account = vercel_acc
                service_type = "frontend"
            elif render_acc:
                selected_provider = "render"
                selected_account = render_acc
                service_type = "web_service"

        if selected_provider == "none":
            if vercel_acc:
                selected_account = vercel_acc
                selected_provider = "vercel"
                service_type = "frontend"
            elif user_accounts:
                selected_account = user_accounts[0]
                selected_provider = selected_account.provider
                service_type = "web_service" if selected_provider == "render" else "frontend"

        operations = []
        if selected_provider != "none":
            operations = [
                f"connect_{selected_provider}_project",
                "configure_build_settings",
                "trigger_deployment",
                "monitor_build_status",
                "verify_live_url",
            ]
        else:
            operations = ["connect_provider_account_required"]

        return {
            "has_active_deployment": False,
            "provider": selected_provider,
            "provider_account_id": str(selected_account.id) if selected_account else "",
            "provider_account_label": selected_account.display_name if selected_account else "No matching account connected",
            "target_service_type": service_type,
            "is_multi_service": False,
            "configuration": {
                "build_command": architecture.get("build_command", ""),
                "start_command": architecture.get("start_command", ""),
                "output_directory": architecture.get("output_directory", ""),
                "root_directory": "",
                "env_vars_required": architecture.get("detected_env_vars", []),
            },
            "operations": operations,
            "potential_cost": "Free Tier" if selected_account else "Account Required",
            "cloudflare_compatibility": cloudflare_compatibility,
        }

    # ──────────────────────────────────────────────────────────────────────────
    # Helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _read_safe(self, file_path: Path) -> str:
        try:
            return file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return ""

    def _read_json_safe(self, file_path: Path) -> dict:
        try:
            return json.loads(file_path.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            return {}

    def _run_git(self, args: List[str]) -> Tuple[str, int]:
        try:
            result = subprocess.run(
                ["git"] + args,
                cwd=self.local_path,
                capture_output=True,
                text=True,
                timeout=15,
            )
            return result.stdout.strip(), result.returncode
        except Exception as e:
            return str(e), 1
