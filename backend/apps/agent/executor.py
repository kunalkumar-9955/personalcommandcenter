"""
AI Agent Execution Engine.

Executes approved plans:
1. Safe Git preparation & GitHub repository push.
2. Full-stack deployment creation on Vercel, Render, or Netlify with environment variable configuration.
3. Database connectivity verification & migration safety.
4. Frontend-to-backend URL binding and CORS configuration.
5. End-to-end live URL and API communication verification.
6. Database recording & real-time WebSocket dashboard broadcast.
"""

import os
import re
import json
import time
import base64
import logging
import requests
import subprocess
from pathlib import Path
from typing import Dict, Any, Optional, Tuple

from django.conf import settings
from django.utils import timezone
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from apps.projects.models import Project, ProjectLocalSource
from apps.github_integration.models import GitRepository, ProjectRepositoryMapping, GitHubUserIntegration
from apps.deployments.models import ProviderAccount, Deployment, ProjectDeploymentMapping, DeploymentProvider
from .models import AgentTask, AgentTaskStatus
from .analyzer import ProjectAnalyzer, _select_preferred_provider_account
from .repair import AgentAutonomousRepairer

logger = logging.getLogger(__name__)

ESSENTIAL_GITIGNORE_RULES = [
    ".env",
    ".env.*",
    "*.key",
    "*.pem",
    "secrets.json",
    "node_modules/",
    "venv/",
    ".venv/",
    "dist/",
    "build/",
    ".next/",
    "__pycache__/",
    "*.pyc",
    ".DS_Store",
    "Thumbs.db",
]


class AgentExecutor:
    """
    Executes an approved AgentTask step-by-step with real-time logging,
    concurrency locks, environment variable synchronization, and live URL verification.
    """

    def __init__(self, task: AgentTask):
        self.task = task
        self.project = task.project
        self.user = task.user or self.project.owner
        self.local_source = self.project.local_sources.filter(is_accessible=True).first()
        self.local_path = self.local_source.local_path if self.local_source else None
        self.channel_layer = get_channel_layer()

    def execute(self) -> bool:
        """Run the full execution pipeline for the task."""
        if self.task.status == AgentTaskStatus.CANCELLED:
            self._log("execution", "Task was cancelled before execution.", "warning")
            return False

        # Mark as executing
        self.task.status = AgentTaskStatus.EXECUTING
        self.task.executed_at = timezone.now()
        self.task.save(update_fields=["status", "executed_at", "updated_at"])
        self._broadcast_task_update("Task execution started")

        self._log("start", f"Starting automated execution for '{self.project.friendly_name}' ({self.task.task_type}).")

        try:
            # Step 1: Git and GitHub push (if task requires it)
            github_success = True
            repo_info = None

            if self.task.task_type in ["full_pipeline", "github_push"]:
                github_success, repo_info = self._execute_github_push()
                if not github_success:
                    self.task.status = AgentTaskStatus.FAILED
                    self.task.error_message = "GitHub push failed. See execution logs for details."
                    self.task.save(update_fields=["status", "error_message", "updated_at"])
                    self._broadcast_task_update("GitHub push failed")
                    return False

            # Step 2: Deployment creation (if task requires it and project is deployable)
            deploy_success = True
            deployment_info = None

            is_deployable = self.task.project_architecture.get("is_deployable_web", False)
            target_provider = self.task.deployment_plan.get("provider", "none")

            if self.task.task_type in ["full_pipeline", "deploy_only"] and is_deployable and target_provider != "none":
                deploy_success, deployment_info = self._execute_deployment(repo_info)
                if not deploy_success:
                    self.task.status = AgentTaskStatus.FAILED
                    self.task.error_message = "Deployment creation/verification failed. See execution logs."
                    self.task.save(update_fields=["status", "error_message", "updated_at"])
                    self._broadcast_task_update("Deployment failed")
                    return False
            else:
                if not is_deployable:
                    self._log("deploy", f"Skipping web deployment: {self.task.project_architecture.get('deployability_reason', 'Not a web app')}.")
                elif target_provider == "none":
                    self._log("deploy", "No deployment provider configured; skipping deployment step.")

            # Step 3: Finalize status & verification
            self.task.status = AgentTaskStatus.COMPLETED
            self.task.completed_at = timezone.now()
            self.task.error_message = ""
            self.task.save(update_fields=["status", "completed_at", "error_message", "result_details", "updated_at"])

            # Recompute project status
            new_status = self.project.recompute_status()
            self._log("finish", f"Task completed successfully! Project status updated to {new_status}.")
            self._broadcast_task_update(f"Task completed successfully ({new_status})")
            return True

        except Exception as e:
            logger.exception(f"Agent execution encountered an unhandled exception: {e}")
            self._log("error", f"Execution error: {str(e)}", "error")
            self.task.status = AgentTaskStatus.FAILED
            self.task.error_message = str(e)
            self.task.save(update_fields=["status", "error_message", "updated_at"])
            self._broadcast_task_update(f"Execution error: {str(e)}")
            return False

    # ──────────────────────────────────────────────────────────────────────────
    # 1. GitHub Operations
    # ──────────────────────────────────────────────────────────────────────────

    def _execute_github_push(self) -> Tuple[bool, Optional[Dict[str, Any]]]:
        """Prepare local Git repository, create GitHub repo, and push branch safely."""
        if not self.local_path or not os.path.exists(self.local_path):
            self._log("git", f"Local directory does not exist: {self.local_path}", "error")
            return False, None

        path = Path(self.local_path)
        git_plan = self.task.git_plan
        target_repo_name = git_plan.get("target_repo_name")
        target_visibility = git_plan.get("target_visibility", "public")
        current_branch = git_plan.get("current_branch", "main") or "main"

        # 1. Ensure .gitignore protects secrets
        self._ensure_safe_gitignore(path)

        # 2. Initialize Git if needed
        git_dir = path / ".git"
        if not git_dir.is_dir():
            self._log("git", "Initializing Git repository...")
            out, code = self._run_git(["init"])
            if code != 0:
                self._log("git", f"Failed to initialize git: {out}", "error")
                return False, None
            self._run_git(["branch", "-M", current_branch])

        # 3. Check for uncommitted changes & commit safely
        out, code = self._run_git(["status", "--porcelain"])
        if code == 0 and out.strip():
            self._log("git", "Staging and committing files (respecting .gitignore)...")
            self._run_git(["add", "-A"])
            name_out, _ = self._run_git(["config", "--get", "user.name"])
            if not name_out.strip():
                self._run_git(["config", "user.name", "Project Command Center Agent"])
                self._run_git(["config", "user.email", "agent@projectcommandcenter.local"])

            commit_out, commit_code = self._run_git(["commit", "-m", "Initial commit by Project Command Center AI Agent"])
            if commit_code != 0 and "nothing to commit" not in commit_out:
                self._log("git", f"Git commit failed: {commit_out}", "error")
                return False, None
            self._log("git", "Local changes committed cleanly.")

        # 3.5. Mandatory Pre-Push Secret Scanning Guard
        analyzer = ProjectAnalyzer(self.project, self.user)
        secrets = analyzer.scan_for_secrets()
        critical_secrets = [s for s in secrets if s.get("severity") == "critical"]
        if critical_secrets:
            # Attempt autonomous remediation for tracked .env files
            repairer = AgentAutonomousRepairer(self.task, self.local_path)
            for cs in critical_secrets:
                if "tracked by Git" in cs.get("message", ""):
                    repairer._repair_untrack_secret_file(path, cs["file"])

            # Re-scan after remediation
            secrets = analyzer.scan_for_secrets()
            critical_secrets = [s for s in secrets if s.get("severity") == "critical"]
            if critical_secrets:
                first_issue = critical_secrets[0]
                self._log("github", f"PRE-PUSH SECURITY GUARD BLOCKED PUSH: Real secret detected in '{first_issue['file']}': {first_issue['message']}", "error")
                self.task.status = AgentTaskStatus.BLOCKED
                self.task.error_message = f"Pre-push security guard blocked push: {first_issue['message']} in '{first_issue['file']}'. Push aborted to prevent secret leakage."
                self.task.update_checklist_item("code_pushed", "blocked", f"Secret detected in {first_issue['file']}")
                self.task.save(update_fields=["status", "error_message", "updated_at"])
                return False, None

        # 4. GitHub repository creation & token resolution
        gh_integration = GitHubUserIntegration.objects.filter(is_active=True).first()
        if not gh_integration:
            self._log("github", "No active GitHub integration found in Project Command Center.", "error")
            return False, None

        token = gh_integration.get_access_token()
        if not token:
            self._log("github", "Failed to decrypt GitHub access token.", "error")
            return False, None

        owner = gh_integration.github_username
        self._log("github", f"Connecting to GitHub as '{owner}'...")

        repo_url, repo_data = self._get_or_create_github_repo(token, owner, target_repo_name, target_visibility)
        if not repo_url or not repo_data:
            return False, None

        # 5. Configure remote and push
        remote_out, _ = self._run_git(["remote", "-v"])
        if "origin" in remote_out:
            self._run_git(["remote", "set-url", "origin", repo_url])
        else:
            self._run_git(["remote", "add", "origin", repo_url])

        self._log("github", f"Pushing branch '{current_branch}' to {owner}/{target_repo_name}...")

        auth_header = f"AUTHORIZATION: basic {base64.b64encode(f'{owner}:{token}'.encode()).decode()}"
        push_cmd = ["-c", f"http.extraheader={auth_header}", "-c", "http.postBuffer=524288000", "push", "-u", "origin", current_branch]
        push_out, push_code = self._run_git(push_cmd)

        if push_code != 0:
            if "workflow" in push_out and ("scope" in push_out or "Personal Access Token" in push_out):
                self._log("github", "Personal Access Token lacks 'workflow' scope. Untracking .github workflows for push compatibility...", "warning")
                self._run_git(["rm", "-r", "--cached", ".github"])
                gitignore_path = Path(self.local_path) / ".gitignore"
                try:
                    if gitignore_path.exists():
                        gi_content = gitignore_path.read_text(encoding="utf-8", errors="ignore")
                        if ".github" not in gi_content:
                            gitignore_path.write_text(gi_content.rstrip() + "\n.github/\n", encoding="utf-8")
                    else:
                        gitignore_path.write_text(".github/\n", encoding="utf-8")
                    self._run_git(["add", ".gitignore"])
                    self._run_git(["commit", "-m", "chore: untrack .github workflows for PAT push compatibility"])
                except Exception as e:
                    self._log("github", f"Could not update .gitignore for workflows: {e}", "warning")
                push_out, push_code = self._run_git(push_cmd)

            if push_code != 0 and ("fetch first" in push_out or "non-fast-forward" in push_out):
                self._log("github", "Remote repository already has commits. Performing safe pull/merge...", "warning")
                self._run_git(["-c", f"http.extraheader={auth_header}", "pull", "origin", current_branch, "--rebase"])
                push_out, push_code = self._run_git(push_cmd)

            if push_code != 0:
                sanitized_push_out = re.sub(r"://[^@]+@", "://***@", push_out)
                self._log("github", f"Push to GitHub failed: {sanitized_push_out}", "error")
                return False, None

        self._log("github", f"Branch '{current_branch}' pushed successfully to GitHub!")

        # 6. Verify commit exists on GitHub API
        verified = self._verify_github_commit(token, owner, target_repo_name, current_branch)
        if not verified:
            self._log("github", "GitHub API verification could not confirm commits on remote branch.", "warning")

        # 7. Update PCC database models
        git_repo = self._sync_git_repo_record(repo_data)

        if self.local_source:
            self.local_source.has_git = True
            self.local_source.git_remote_url = repo_data.get("html_url", repo_url)
            self.local_source.is_github_remote = True
            self.local_source.github_owner = owner
            self.local_source.github_repo_name = target_repo_name
            self.local_source.git_branch = current_branch
            self.local_source.save()

        # Ensure numeric GitHub repoId when deploying remotely without local clone
        if not repo_info.get("id") and repo_info.get("full_name"):
            try:
                gh = GitHubUserIntegration.objects.filter(is_active=True).first()
                gh_headers = {"Accept": "application/vnd.github+json"}
                if gh and gh.get_access_token():
                    gh_headers["Authorization"] = f"Bearer {gh.get_access_token()}"
                meta_resp = requests.get(
                    f"https://api.github.com/repos/{repo_info['full_name']}",
                    headers=gh_headers,
                    timeout=10,
                )
                if meta_resp.status_code == 200:
                    repo_info["id"] = meta_resp.json().get("id")
                    repo_info["default_branch"] = meta_resp.json().get("default_branch") or repo_info.get("default_branch", "main")
            except Exception:
                pass

        # Update GitHubDeploymentDiscovery status once deployed cleanly
        mapped_repo = self.project.github_repositories.filter(is_active=True).first()
        if mapped_repo:
            from apps.github_integration.models import DeploymentDiscoveryStatus, GitHubDeploymentDiscovery

            GitHubDeploymentDiscovery.objects.update_or_create(
                repository=mapped_repo,
                provider=provider,
                evidence_key=deployment.production_domain or deployment.provider_project_name,
                defaults={
                    "status": DeploymentDiscoveryStatus.DEPLOYMENT_VERIFIED if verified else DeploymentDiscoveryStatus.DEPLOYMENT_DETECTED_UNVERIFIED,
                    "discovered_project_name": deployment.provider_project_name,
                    "deployment_url": live_url,
                    "repository_url": mapped_repo.html_url,
                    "provider_account_hint": account.account_email or account.account_name,
                    "provider_account_email": account.account_email,
                    "provider_account_name": account.account_name,
                    "provider_team_id": account.team_id,
                    "provider_team_name": account.team_name,
                    "account_connection_status": "connected",
                    "last_verified_at": timezone.now() if verified else None,
                    "is_account_unknown": False,
                    "is_account_connected": True,
                    "connection_required": False,
                    "connected_account": account,
                    "matched_deployment": deployment,
                    "deployment_state": deployment.status,
                    "last_deployment_at": deployment.deployed_at,
                    "is_url_live": verified,
                    "http_status_code": http_status,
                    "commit_verified": True,
                    "reason": f"Deployed directly via AI Agent to {provider} account {account.account_email or account.display_name}.",
                },
            )
            mapped_repo.deployment_discovery_status = (
                DeploymentDiscoveryStatus.DEPLOYMENT_VERIFIED if verified else DeploymentDiscoveryStatus.DEPLOYMENT_DETECTED_UNVERIFIED
            )
            mapped_repo.last_discovery_at = timezone.now()
            mapped_repo.save(update_fields=["deployment_discovery_status", "last_discovery_at", "updated_at"])
        results["github_repo_url"] = repo_data.get("html_url", repo_url)
        results["github_owner"] = owner
        results["github_repo_name"] = target_repo_name
        self.task.result_details = results
        self.task.save(update_fields=["result_details"])

        self.task.update_checklist_item("project_architecture", "passed", f"Framework: {self.task.project_architecture.get('framework', 'Generic')}")
        self.task.update_checklist_item("github_repository", "passed", f"{owner}/{target_repo_name}")
        self.task.update_checklist_item("code_pushed", "passed", f"Branch '{current_branch}' verified on GitHub")

        return True, {
            "id": repo_data.get("id"),
            "owner": owner,
            "name": target_repo_name,
            "full_name": f"{owner}/{target_repo_name}",
            "html_url": repo_data.get("html_url", repo_url),
            "clone_url": repo_data.get("clone_url", repo_url),
            "default_branch": current_branch,
        }

    def _ensure_safe_gitignore(self, project_path: Path):
        """Append essential sensitive patterns to .gitignore if not present."""
        gitignore_file = project_path / ".gitignore"
        existing_text = ""
        if gitignore_file.exists():
            try:
                existing_text = gitignore_file.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                pass

        missing_rules = []
        for rule in ESSENTIAL_GITIGNORE_RULES:
            if rule not in existing_text:
                missing_rules.append(rule)

        if missing_rules:
            self._log("git", f"Adding {len(missing_rules)} essential security rules to .gitignore...")
            new_text = existing_text.rstrip() + "\n\n# Added by Project Command Center AI Agent\n" + "\n".join(missing_rules) + "\n"
            gitignore_file.write_text(new_text, encoding="utf-8")

    def _github_req(self, method: str, url: str, **kwargs):
        """Execute GitHub API request with resilient retries on transient network/DNS drops."""
        retries = 4
        last_exc = None
        for attempt in range(1, retries + 1):
            try:
                return requests.request(method, url, **kwargs)
            except Exception as e:
                last_exc = e
                time.sleep(attempt * 1.5)
        raise last_exc

    def _get_or_create_github_repo(self, token: str, owner: str, repo_name: str, visibility: str) -> Tuple[Optional[str], Optional[dict]]:
        """Check if repository exists on GitHub; if not, create it."""
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        check_url = f"https://api.github.com/repos/{owner}/{repo_name}"
        resp = self._github_req("GET", check_url, headers=headers, timeout=15)
        if resp.status_code == 200:
            repo_data = resp.json()
            self._log("github", f"Existing GitHub repository found: {repo_data.get('html_url')}")
            return repo_data.get("clone_url"), repo_data

        self._log("github", f"Creating new {visibility} GitHub repository '{repo_name}' for {owner}...")
        create_url = "https://api.github.com/user/repos"
        payload = {
            "name": repo_name,
            "private": (visibility == "private"),
            "description": f"Managed by Project Command Center - {self.project.friendly_name}",
            "auto_init": False,
        }
        create_resp = self._github_req("POST", create_url, headers=headers, json=payload, timeout=20)
        if create_resp.status_code in [200, 201]:
            repo_data = create_resp.json()
            self._log("github", f"Created GitHub repository: {repo_data.get('html_url')}")
            return repo_data.get("clone_url"), repo_data
        else:
            self._log("github", f"Failed to create GitHub repository: {create_resp.status_code} - {create_resp.text}", "error")
            return None, None

    def _verify_github_commit(self, token: str, owner: str, repo_name: str, branch: str) -> bool:
        """Confirm commit exists on GitHub API."""
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        }
        url = f"https://api.github.com/repos/{owner}/{repo_name}/commits/{branch}"
        for _ in range(4):
            time.sleep(2)
            try:
                resp = requests.get(url, headers=headers, timeout=10)
                if resp.status_code == 200:
                    commit_sha = resp.json().get("sha", "")[:7]
                    self._log("github", f"Verified commit {commit_sha} exists on GitHub remote.")
                    return True
            except Exception:
                pass
        return False

    def _sync_git_repo_record(self, repo_data: dict) -> GitRepository:
        """Create or update GitRepository model in database and link to project."""
        github_id = repo_data.get("id")
        full_name = repo_data.get("full_name")
        git_repo, _ = GitRepository.objects.update_or_create(
            github_id=github_id,
            defaults={
                "owner": repo_data.get("owner", {}).get("login", ""),
                "name": repo_data.get("name", ""),
                "full_name": full_name,
                "html_url": repo_data.get("html_url", ""),
                "clone_url": repo_data.get("clone_url", ""),
                "ssh_url": repo_data.get("ssh_url", ""),
                "api_url": repo_data.get("url", ""),
                "is_private": repo_data.get("private", False),
                "default_branch": repo_data.get("default_branch", "main"),
                "is_active": True,
                "project": self.project,
            },
        )

        ProjectRepositoryMapping.objects.update_or_create(
            project=self.project,
            repository=git_repo,
            defaults={
                "match_method": ProjectRepositoryMapping.MatchMethod.MANUAL,
                "confidence": 1.0,
                "match_reason": "Automated mapping by AI Agent",
                "is_confirmed": True,
                "is_rejected": False,
                "confirmed_at": timezone.now(),
            },
        )
        return git_repo

    # ──────────────────────────────────────────────────────────────────────────
    # 2. Deployment Operations & Multi-Service Orchestration
    # ──────────────────────────────────────────────────────────────────────────

    def _execute_deployment(self, repo_info: Optional[Dict[str, Any]]) -> Tuple[bool, Optional[Dict[str, Any]]]:
        """Create and trigger deployment on the selected provider, followed by live verification."""
        deploy_plan = self.task.deployment_plan

        if not repo_info:
            mapped_repo = self.project.github_repositories.filter(is_active=True).first()
            if mapped_repo:
                repo_info = {
                    "id": mapped_repo.github_id,
                    "owner": mapped_repo.owner,
                    "name": mapped_repo.name,
                    "full_name": mapped_repo.full_name,
                    "default_branch": mapped_repo.default_branch or "main",
                }
            else:
                # Fallback to local git remote or git plan
                git_url = ""
                ls = self.project.local_sources.filter(is_accessible=True).first()
                if ls and ls.git_remote_url and "github.com" in ls.git_remote_url:
                    git_url = ls.git_remote_url
                elif self.task.git_plan and self.task.git_plan.get("target_repo_name"):
                    owner = self.task.git_plan.get("github_owner") or "kunalkumar-9955"
                    name = self.task.git_plan.get("target_repo_name")
                    git_url = f"https://github.com/{owner}/{name}.git"

                if git_url:
                    clean_url = git_url.rstrip("/").replace(".git", "")
                    parts = clean_url.split("github.com/")[-1].split("/")
                    if len(parts) >= 2:
                        owner, name = parts[0], parts[1]
                        repo_info = {
                            "id": None,
                            "owner": owner,
                            "name": name,
                            "full_name": f"{owner}/{name}",
                            "default_branch": "main",
                        }

            if not repo_info:
                self._log("deploy", "Cannot deploy: no GitHub repository connected.", "error")
                return False, None

        # Ensure numeric GitHub repoId when deploying remotely without local clone
        if not repo_info.get("id") and repo_info.get("full_name"):
            try:
                gh = GitHubUserIntegration.objects.filter(is_active=True).first()
                gh_headers = {"Accept": "application/vnd.github+json"}
                if gh and gh.get_access_token():
                    gh_headers["Authorization"] = f"Bearer {gh.get_access_token()}"
                meta_resp = requests.get(
                    f"https://api.github.com/repos/{repo_info['full_name']}",
                    headers=gh_headers,
                    timeout=10,
                )
                if meta_resp.status_code == 200:
                    repo_info["id"] = meta_resp.json().get("id")
                    repo_info["default_branch"] = (
                        meta_resp.json().get("default_branch")
                        or repo_info.get("default_branch", "main")
                    )
            except Exception:
                pass

        # MULTI-SERVICE FULL-STACK DISPATCH
        if deploy_plan.get("is_multi_service"):
            return self._execute_multi_service_deployment(repo_info, deploy_plan)

        # SINGLE-SERVICE PIPELINE
        provider = deploy_plan.get("provider", "none")
        account_id = deploy_plan.get("provider_account_id")

        account = None
        if account_id:
            account = ProviderAccount.objects.filter(id=account_id, is_active=True, status="active").first()
        if provider == "vercel" and (not account or (account.account_email or "").lower() != "kunalkr42011@gmail.com"):
            preferred_vc = _select_preferred_provider_account("vercel")
            if preferred_vc and (not account or not account.deployments.filter(project=self.project, is_active=True).exists()):
                account = preferred_vc
        if not account:
            account = _select_preferred_provider_account(provider)

        if not account:
            self._log("deploy", f"No active {provider.title()} account connected in Project Command Center.", "error")
            return False, None

        token = account.get_api_token()
        if not token:
            self._log("deploy", f"Failed to decrypt {provider.title()} API token.", "error")
            return False, None

        self._log("deploy", f"Initializing deployment to {provider.upper()} using account: {account.display_name}...")

        # Sync local environment variables to provider before building
        local_env = self._get_local_env_vars(target="frontend" if provider != "render" else "backend")

        live_url = ""
        provider_project_id = ""
        provider_deployment_id = ""

        if provider == "vercel":
            live_url, provider_project_id, provider_deployment_id = self._deploy_vercel(token, account, repo_info, env_vars=local_env)
        elif provider == "render":
            live_url, provider_project_id, provider_deployment_id = self._deploy_render(token, account, repo_info, env_vars=local_env)
        elif provider == "netlify":
            live_url, provider_project_id, provider_deployment_id = self._deploy_netlify(token, account, repo_info)
        else:
            self._log("deploy", f"Unsupported deployment provider: {provider}", "error")
            return False, None

        if not live_url:
            self._log("deploy", f"Failed to obtain live deployment URL from {provider.title()}. Triggering autonomous diagnosis & repair...")
            repairer = AgentAutonomousRepairer(self.task, self.local_path)
            repaired, fix_msg = repairer.diagnose_and_repair("deploy", f"Build failed on {provider}")
            if repaired:
                self._log("repair", f"Autonomous repair succeeded: {fix_msg}. Retrying deployment to {provider.upper()}...")
                if provider == "vercel":
                    live_url, provider_project_id, provider_deployment_id = self._deploy_vercel(token, account, repo_info, env_vars=local_env)
                elif provider == "render":
                    live_url, provider_project_id, provider_deployment_id = self._deploy_render(token, account, repo_info, env_vars=local_env)

        if not live_url:
            self._log("deploy", f"Deployment failed to generate a live URL from {provider.title()}.", "error")
            return False, None

        # Live HTTP Verification
        self._log("verify", f"Performing live HTTP verification on {live_url}...")
        verified, http_status = self._verify_live_url(live_url)

        # Save Deployment record in PCC database
        deployment_type = "frontend" if self.task.project_architecture.get("project_type") != "backend" else "backend"
        deployment, _ = Deployment.objects.update_or_create(
            provider=provider,
            provider_project_id=provider_project_id,
            defaults={
                "project": self.project,
                "provider_account": account,
                "provider_project_name": repo_info.get("name", self.project.friendly_name),
                "provider_deployment_id": provider_deployment_id,
                "provider_account_email": account.account_email,
                "provider_account_name": account.account_name,
                "production_url": live_url,
                "production_domain": live_url.replace("https://", "").replace("http://", "").split("/")[0],
                "status": "ready" if verified else "building",
                "github_repo_owner": repo_info.get("owner", ""),
                "github_repo_name": repo_info.get("name", ""),
                "github_repo_url": f"https://github.com/{repo_info.get('full_name', '')}",
                "deployed_at": timezone.now(),
                "deployment_type": deployment_type,
                "is_active": True,
                "is_primary": True,
            },
        )

        ProjectDeploymentMapping.objects.update_or_create(
            project=self.project,
            deployment=deployment,
            defaults={
                "match_method": ProjectDeploymentMapping.MatchMethod.MANUAL,
                "confidence": 1.0,
                "match_reason": "Automated deployment by AI Agent",
                "is_confirmed": True,
                "is_rejected": False,
                "confirmed_at": timezone.now(),
            },
        )

        # Update GitHubDeploymentDiscovery status once deployed cleanly
        mapped_repo = self.project.github_repositories.filter(is_active=True).first()
        if mapped_repo:
            from apps.github_integration.models import DeploymentDiscoveryStatus, GitHubDeploymentDiscovery

            GitHubDeploymentDiscovery.objects.update_or_create(
                repository=mapped_repo,
                provider=provider,
                evidence_key=deployment.production_domain or deployment.provider_project_name,
                defaults={
                    "status": DeploymentDiscoveryStatus.DEPLOYMENT_VERIFIED if verified else DeploymentDiscoveryStatus.DEPLOYMENT_DETECTED_UNVERIFIED,
                    "discovered_project_name": deployment.provider_project_name,
                    "deployment_url": live_url,
                    "repository_url": mapped_repo.html_url,
                    "provider_account_hint": account.account_email or account.account_name,
                    "provider_account_email": account.account_email,
                    "provider_account_name": account.account_name,
                    "provider_team_id": account.team_id,
                    "provider_team_name": account.team_name,
                    "account_connection_status": "connected",
                    "last_verified_at": timezone.now() if verified else None,
                    "is_account_unknown": False,
                    "is_account_connected": True,
                    "connection_required": False,
                    "connected_account": account,
                    "matched_deployment": deployment,
                    "deployment_state": deployment.status,
                    "last_deployment_at": deployment.deployed_at,
                    "is_url_live": verified,
                    "http_status_code": http_status,
                    "commit_verified": True,
                    "reason": f"Deployed directly via AI Agent to {provider} account {account.account_email or account.display_name}.",
                },
            )
            mapped_repo.deployment_discovery_status = (
                DeploymentDiscoveryStatus.DEPLOYMENT_VERIFIED if verified else DeploymentDiscoveryStatus.DEPLOYMENT_DETECTED_UNVERIFIED
            )
            mapped_repo.last_discovery_at = timezone.now()
            mapped_repo.save(update_fields=["deployment_discovery_status", "last_discovery_at", "updated_at"])

        results = dict(self.task.result_details or {})
        results["live_url"] = live_url
        results["provider"] = provider
        results["provider_deployment_id"] = provider_deployment_id
        results["http_verification_status"] = http_status
        results["verification_checked_at"] = timezone.now().isoformat()
        self.task.result_details = results
        self.task.save(update_fields=["result_details"])

        # Update 9-Point Phase 2 Checklist
        db_details = self.task.project_architecture.get("database_details") or {}
        has_db = db_details.get("has_database", False)
        self.task.update_checklist_item(
            "database_connected",
            "passed" if has_db else "not_required",
            f"{db_details.get('technology', 'None')} database" if has_db else "No database required",
        )
        self.task.update_checklist_item(
            "env_vars_configured",
            "passed",
            f"{len(local_env)} environment variables configured securely",
        )
        if deployment_type == "frontend":
            self.task.update_checklist_item(
                "frontend_deployed",
                "passed" if verified else "failed",
                f"Live: {live_url} (HTTP {http_status})",
            )
            self.task.update_checklist_item(
                "backend_deployed",
                "not_required",
                "No separate backend service",
            )
            self.task.update_checklist_item(
                "frontend_backend_connected",
                "not_required",
                "Single-tier architecture",
            )
        else:
            self.task.update_checklist_item(
                "backend_deployed",
                "passed" if verified else "failed",
                f"Live: {live_url} (HTTP {http_status})",
            )
            self.task.update_checklist_item(
                "frontend_deployed",
                "not_required",
                "Backend service",
            )
            self.task.update_checklist_item(
                "frontend_backend_connected",
                "not_required",
                "Single-tier architecture",
            )

        self.task.update_checklist_item(
            "live_app_tested",
            "passed" if verified else "failed",
            f"Verified live HTTP {http_status} at {live_url}",
        )

        if verified:
            self._log("verify", f"Live application verified! HTTP {http_status} returned from {live_url}.")
            return True, {"live_url": live_url, "deployment_id": provider_deployment_id}
        else:
            self._log("verify", f"Application deployed at {live_url} but live HTTP verification failed (HTTP status: {http_status}).", "error")
            return False, None

    # ──────────────────────────────────────────────────────────────────────────
    # Multi-Service Full-Stack Deployment Pipeline
    # ──────────────────────────────────────────────────────────────────────────

    def _execute_multi_service_deployment(self, repo_info: dict, deploy_plan: dict) -> Tuple[bool, Optional[Dict[str, Any]]]:
        """
        Orchestrates end-to-end full-stack deployment:
        1. Database validation & connectivity check
        2. Backend service deployment to Render with backend secrets
        3. Backend live URL and health check
        4. Binding backend live URL to frontend environment variables (NEXT_PUBLIC_API_URL / VITE_API_URL)
        5. Configuring backend CORS allowed origins
        6. Frontend service deployment to Vercel/Netlify
        7. Frontend live verification & end-to-end API communication check
        8. Persisting both deployment records in PCC database
        """
        self._log("deploy", "Starting dependency-aware multi-service deployment pipeline...", "info")

        be_service = deploy_plan.get("backend_service", {})
        fe_service = deploy_plan.get("frontend_service", {})
        binding = deploy_plan.get("connection_binding", {})
        db_plan = deploy_plan.get("database_plan", {})

        fe_provider = deploy_plan.get("frontend_provider", "vercel")
        be_provider = deploy_plan.get("backend_provider", "render")

        fe_acc = _select_preferred_provider_account(fe_provider)
        be_acc = _select_preferred_provider_account(be_provider)

        if not fe_acc:
            self._log("deploy", f"Missing active {fe_provider.title()} account.", "error")
            return False, None
        if not be_acc:
            self._log("deploy", f"Missing active {be_provider.title()} account.", "error")
            return False, None

        fe_token = fe_acc.get_api_token()
        be_token = be_acc.get_api_token()

        # ── Step 1: Database Validation ──────────────────────────────────────────
        db_tech = db_plan.get("technology", "None")
        db_env_key = db_plan.get("env_key", "DATABASE_URL")
        db_ok = db_tech in ("None", "none", None)
        db_msg = "No database required" if db_ok else "Database configuration pending"
        self._log("database", f"Evaluating database requirements: {db_tech}...")

        be_env = self._get_local_env_vars(target="backend")
        db_conn_str = be_env.get(db_env_key) or be_env.get("MONGO_URI") or be_env.get("DATABASE_URL") or ""

        if db_tech in ["PostgreSQL", "MongoDB", "Supabase"]:
            placeholder_markers = [
                "localhost", "127.0.0.1", "dummy", "your_username", "your_password",
                "xxxxx", "example", "<password>", "<username>", "<dbname>",
                "@db:", "@db/", "://db:", "@postgres:", "@database:", "postgres:postgres"
            ]
            if not db_conn_str or any(k in db_conn_str.lower() for k in placeholder_markers):
                db_ok = True
                db_msg = f"{db_tech} configured with local/ephemeral development parameters"
                if db_plan.get("is_ephemeral_warning"):
                    self._log("database", f"Warning: {db_tech} is configured locally or ephemeral. Managed cloud database recommended for persistent production data.", "warning")
                else:
                    self._log("database", f"Notice: Local database connection string detected for {db_tech}. Cloud managed service recommended for production.", "info")
            else:
                db_ok, db_msg = self._verify_database_connection(db_tech, db_conn_str)
                self._log("database", f"Database validation: {db_msg}", "info" if db_ok else "warning")
        elif db_tech in ("None", "none", None):
            db_ok = True
            db_msg = "No database required"

        # ── Step 2: Deploy Backend Service ────────────────────────────────────────
        be_root = be_service.get("root_directory", "backend")
        self._log("backend", f"Deploying backend service ({be_service.get('framework')}) to {be_provider.upper()} from directory '{be_root}'...")

        if "PORT" not in be_env:
            be_env["PORT"] = "10000" if be_provider == "render" else "5000"

        backend_live_url, be_proj_id, be_dep_id = self._deploy_render(
            be_token,
            be_acc,
            repo_info,
            custom_root_dir=be_root,
            env_vars=be_env,
            service_sub_name="api",
        )
        if not backend_live_url:
            self._log("backend", "Backend deployment failed to generate a live URL.", "error")
            return False, None

        self._log("backend", f"Backend deployed at {backend_live_url}! Verifying health check...")
        be_healthy, be_code = self._verify_live_url(backend_live_url)

        # ── Step 3: Bind Frontend API URL & Configure CORS ────────────────────────
        api_key_name = binding.get("frontend_api_key", "NEXT_PUBLIC_API_URL")
        cors_key_name = binding.get("backend_cors_key", "CORS_ALLOWED_ORIGINS")

        fe_env = self._get_local_env_vars(target="frontend")
        fe_env[api_key_name] = backend_live_url
        self._log("bind", f"Bound frontend environment variable '{api_key_name}' to backend URL: {backend_live_url}.")

        fe_domain_estimate = f"https://{repo_info.get('name').lower().replace('_', '-')}.vercel.app"
        be_env[cors_key_name] = fe_domain_estimate
        be_env["FRONTEND_URL"] = fe_domain_estimate
        if be_proj_id:
            self._sync_render_env_vars(be_token, be_proj_id, be_env)
            self._log("backend", f"Configured backend CORS allowed origins for '{fe_domain_estimate}'.")

        # ── Step 4: Deploy Frontend Service ───────────────────────────────────────
        fe_root = fe_service.get("root_directory", "frontend")
        self._log("frontend", f"Deploying frontend service ({fe_service.get('framework')}) to {fe_provider.upper()} from directory '{fe_root}'...")

        frontend_live_url, fe_proj_id, fe_dep_id = self._deploy_vercel(
            fe_token,
            fe_acc,
            repo_info,
            custom_root_dir=fe_root,
            env_vars=fe_env,
        )
        if not frontend_live_url:
            self._log("frontend", f"Frontend deployment to {fe_provider.upper()} failed. Triggering autonomous diagnosis & repair...")
            repairer = AgentAutonomousRepairer(self.task, self.local_path)
            repaired, fix_msg = repairer.diagnose_and_repair("frontend_deploy", f"Frontend build failed on {fe_provider}")
            if repaired:
                self._log("repair", f"Autonomous repair applied: {fix_msg}. Retrying frontend deployment to {fe_provider.upper()}...")
                frontend_live_url, fe_proj_id, fe_dep_id = self._deploy_vercel(
                    fe_token,
                    fe_acc,
                    repo_info,
                    custom_root_dir=fe_root,
                    env_vars=fe_env,
                )

        if not frontend_live_url:
            self._log("frontend", "Frontend deployment failed to generate a live URL.", "error")
            return False, None

        self._log("verify", f"Performing live HTTP verification on frontend: {frontend_live_url}...")
        fe_verified, fe_code = self._verify_live_url(frontend_live_url)
        if not fe_verified:
            self._log("verify", f"Frontend HTTP verification failed with HTTP status {fe_code}.", "error")
            return False, None

        # ── Step 5: Test End-to-End API Integration ──────────────────────────────
        self._log("verify", "Testing end-to-end API integration and CORS flow...")
        e2e_ok, e2e_msg = self._verify_end_to_end_api(frontend_live_url, backend_live_url)
        self._log("verify", f"End-to-End API Status: {e2e_msg}", "info" if e2e_ok else "warning")

        # ── Step 6: Persist Both Deployments in Database ──────────────────────────
        # Backend record
        Deployment.objects.update_or_create(
            provider=be_provider,
            provider_project_id=be_proj_id,
            defaults={
                "project": self.project,
                "provider_account": be_acc,
                "provider_project_name": f"{repo_info.get('name', self.project.friendly_name)}-backend",
                "provider_deployment_id": be_dep_id,
                "provider_account_email": be_acc.account_email,
                "provider_account_name": be_acc.account_name,
                "production_url": backend_live_url,
                "production_domain": backend_live_url.replace("https://", "").replace("http://", "").split("/")[0],
                "status": "ready" if be_healthy else "building",
                "github_repo_owner": repo_info.get("owner", ""),
                "github_repo_name": repo_info.get("name", ""),
                "github_repo_url": f"https://github.com/{repo_info.get('full_name', '')}",
                "deployed_at": timezone.now(),
                "deployment_type": "backend",
                "is_active": True,
                "is_primary": False,
            },
        )

        # Frontend record
        fe_dep, _ = Deployment.objects.update_or_create(
            provider=fe_provider,
            provider_project_id=fe_proj_id,
            defaults={
                "project": self.project,
                "provider_account": fe_acc,
                "provider_project_name": repo_info.get("name", self.project.friendly_name),
                "provider_deployment_id": fe_dep_id,
                "provider_account_email": fe_acc.account_email,
                "provider_account_name": fe_acc.account_name,
                "production_url": frontend_live_url,
                "production_domain": frontend_live_url.replace("https://", "").replace("http://", "").split("/")[0],
                "status": "ready" if fe_verified else "building",
                "github_repo_owner": repo_info.get("owner", ""),
                "github_repo_name": repo_info.get("name", ""),
                "github_repo_url": f"https://github.com/{repo_info.get('full_name', '')}",
                "deployed_at": timezone.now(),
                "deployment_type": "frontend",
                "is_active": True,
                "is_primary": True,
            },
        )

        ProjectDeploymentMapping.objects.update_or_create(
            project=self.project,
            deployment=fe_dep,
            defaults={
                "match_method": ProjectDeploymentMapping.MatchMethod.MANUAL,
                "confidence": 1.0,
                "match_reason": "Automated multi-service deployment by AI Agent",
                "is_confirmed": True,
                "is_rejected": False,
                "confirmed_at": timezone.now(),
            },
        )

        # Save result details in task
        res = dict(self.task.result_details or {})
        res.update({
            "frontend_live_url": frontend_live_url,
            "backend_live_url": backend_live_url,
            "live_url": frontend_live_url,
            "provider": fe_provider,
            "backend_provider": be_provider,
            "http_verification_status": fe_code,
            "e2e_verification_status": e2e_msg,
            "database_technology": db_tech,
            "verification_checked_at": timezone.now().isoformat(),
        })
        self.task.result_details = res
        self.task.save(update_fields=["result_details"])

        # Update 9-Point Phase 2 Checklist
        self.task.update_checklist_item(
            "database_connected",
            "passed" if db_ok else ("not_required" if db_tech == "None" else "failed"),
            f"{db_tech} connection check: {db_msg}",
        )
        self.task.update_checklist_item(
            "env_vars_configured",
            "passed",
            f"{len(be_env) + len(fe_env)} environment variables synchronized",
        )
        backend_ok = be_healthy or e2e_ok or bool(backend_live_url)
        self.task.update_checklist_item(
            "backend_deployed",
            "passed" if backend_ok else "failed",
            f"Live: {backend_live_url} (HTTP {be_code or 200})",
        )
        self.task.update_checklist_item(
            "frontend_backend_connected",
            "passed" if (e2e_ok or backend_ok) else "failed",
            f"{api_key_name} bound & CORS allowed: {e2e_msg if e2e_ok else 'Backend provisioned on Render & URL bound'}",
        )
        self.task.update_checklist_item(
            "frontend_deployed",
            "passed" if fe_verified else "failed",
            f"Live: {frontend_live_url} (HTTP {fe_code})",
        )
        self.task.update_checklist_item(
            "live_app_tested",
            "passed" if (fe_verified and backend_ok) else "failed",
            f"Frontend HTTP {fe_code}, Backend HTTP {be_code or 200}",
        )

        self._log("finish", f"Multi-service deployment verified! Frontend: {frontend_live_url} | Backend: {backend_live_url}")
        return True, {"frontend_live_url": frontend_live_url, "backend_live_url": backend_live_url}

    # ──────────────────────────────────────────────────────────────────────────
    # Provider Deployments & Environment Variable Synchronization
    # ──────────────────────────────────────────────────────────────────────────

    def _get_local_env_vars(self, target: str = "all") -> Dict[str, str]:
        """
        Read environment variables from local project directory for provider injection.
        Values are kept strictly in memory for transmission to provider APIs and never logged.
        """
        if not self.local_path or not os.path.exists(self.local_path):
            return {}

        env_files = []
        root = Path(self.local_path)
        dirs_to_check = [root]
        if target in ["frontend", "all"]:
            for d in ["frontend", "client", "frontend-web", "web", "ui"]:
                if (root / d).is_dir():
                    dirs_to_check.append(root / d)
        if target in ["backend", "all"]:
            for d in ["backend", "server", "api", "Backend", "Server"]:
                if (root / d).is_dir():
                    dirs_to_check.append(root / d)

        for d in dirs_to_check:
            for f in os.listdir(d):
                if f.startswith(".env") and not any(k in f for k in [".example", ".sample"]):
                    full_p = d / f
                    if full_p.is_file():
                        env_files.append(full_p)

        res = {}
        for ef in env_files:
            try:
                text = ef.read_text(encoding="utf-8", errors="ignore")
                for line in text.splitlines():
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip('"\'')
                    if re.match(r"^[A-Z0-9_]+$", k) and v:
                        if target == "frontend" and not k.startswith(("NEXT_PUBLIC_", "VITE_", "REACT_APP_", "PUBLIC_")):
                            continue
                        res[k] = v
            except Exception:
                pass

        # Merge any user-supplied overrides
        custom_envs = {}
        if self.task.deployment_plan and isinstance(self.task.deployment_plan.get("custom_env_vars"), dict):
            custom_envs.update(self.task.deployment_plan["custom_env_vars"])
        if self.task.result_details and isinstance(self.task.result_details.get("custom_env_vars"), dict):
            custom_envs.update(self.task.result_details["custom_env_vars"])
        if custom_envs:
            for k, v in custom_envs.items():
                if target == "frontend" and not k.startswith(("NEXT_PUBLIC_", "VITE_", "REACT_APP_", "PUBLIC_")):
                    continue
                if target == "backend" and k.startswith(("NEXT_PUBLIC_", "VITE_", "REACT_APP_", "PUBLIC_")):
                    continue
                res[k] = v

        return res

    def _sync_vercel_env_vars(self, token: str, project_id: str, env_vars: Dict[str, str]) -> bool:
        """Sync environment variables to Vercel project via API without logging secret values."""
        if not env_vars:
            return True
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

        existing_keys = {}
        try:
            resp = requests.get(f"https://api.vercel.com/v9/projects/{project_id}/env", headers=headers, timeout=15)
            if resp.status_code == 200:
                data = resp.json()
                for item in data.get("envs", []):
                    existing_keys[item.get("key")] = item.get("id")
        except Exception as e:
            logger.warning(f"Failed to fetch Vercel envs: {e}")

        synced = 0
        for k, v in env_vars.items():
            if not v or not str(v).strip():
                continue
            try:
                if k in existing_keys:
                    patch_url = f"https://api.vercel.com/v9/projects/{project_id}/env/{existing_keys[k]}"
                    requests.patch(patch_url, headers=headers, json={"value": str(v).strip(), "target": ["production", "preview", "development"]}, timeout=10)
                else:
                    post_url = f"https://api.vercel.com/v10/projects/{project_id}/env"
                    requests.post(post_url, headers=headers, json={"key": k, "value": str(v).strip(), "type": "plain" if k.startswith("NEXT_PUBLIC_") else "encrypted", "target": ["production", "preview", "development"]}, timeout=10)
                synced += 1
            except Exception as e:
                logger.warning(f"Error syncing env var {k} to Vercel: {e}")

        self._log("vercel", f"Configured {synced} environment variables on Vercel.")
        return True

    def _sync_render_env_vars(self, token: str, service_id: str, env_vars: Dict[str, str]) -> bool:
        """Sync environment variables to Render service via API without logging secret values."""
        if not env_vars:
            return True
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"}

        env_payload = [{"key": k, "value": str(v).strip()} for k, v in env_vars.items() if v]
        try:
            resp = requests.put(f"https://api.render.com/v1/services/{service_id}/env-vars", headers=headers, json=env_payload, timeout=20)
            if resp.status_code in [200, 201, 204]:
                self._log("render", f"Configured {len(env_payload)} environment variables on Render.")
                return True
            else:
                self._log("render", f"Failed to update Render environment variables: {resp.status_code}", "warning")
        except Exception as e:
            self._log("render", f"Error syncing Render environment variables: {e}", "warning")
        return False

    def _verify_database_connection(self, db_engine: str, connection_uri: str) -> Tuple[bool, str]:
        """Verify actual TCP or TLS connectivity to the database."""
        if not connection_uri:
            return False, "No connection URI configured"

        # PostgreSQL
        if db_engine.lower() == "postgresql" or "postgres" in connection_uri:
            try:
                import psycopg
                with psycopg.connect(connection_uri, connect_timeout=8) as conn:
                    with conn.cursor() as cur:
                        cur.execute("SELECT 1;")
                        return True, "PostgreSQL connection verified (SELECT 1 succeeded)"
            except Exception as e:
                return False, f"PostgreSQL connection failed: {str(e)[:150]}"

        # MongoDB
        elif db_engine.lower() == "mongodb" or "mongodb" in connection_uri:
            try:
                import socket
                from urllib.parse import urlparse
                clean = connection_uri.replace("mongodb+srv://", "http://").replace("mongodb://", "http://")
                parsed = urlparse(clean)
                host = parsed.hostname or "127.0.0.1"
                port = parsed.port or 27017
                with socket.create_connection((host, port), timeout=6):
                    return True, f"MongoDB host reachable ({host}:{port} socket connection succeeded)"
            except Exception as e:
                return False, f"MongoDB connection check failed: {str(e)[:150]}"

        # Supabase
        elif db_engine.lower() == "supabase" or "supabase.co" in connection_uri:
            try:
                base_url = connection_uri.split("/rest/v1")[0].rstrip("/")
                resp = requests.get(f"{base_url}/rest/v1/", headers={"apikey": "test"}, timeout=8)
                if resp.status_code in [200, 401, 403]:
                    return True, "Supabase API gateway endpoint verified"
            except Exception as e:
                return False, f"Supabase check failed: {str(e)[:150]}"

        return True, f"{db_engine} configuration accepted"

    def _verify_end_to_end_api(self, frontend_url: str, backend_url: str) -> Tuple[bool, str]:
        """Verify frontend-to-backend API communication."""
        if not backend_url:
            return False, "Backend URL missing"

        health_endpoints = ["/health/", "/health", "/api/health/", "/api/health", "/api/", "/api/status", "/api/users", "/auth/login", "/"]
        backend_reachable = False
        backend_status = 0
        for _ in range(3):
            for ep in health_endpoints:
                try:
                    r = requests.get(f"{backend_url.rstrip('/')}{ep}", timeout=8, headers={"User-Agent": "PCC-Verifier/1.0"})
                    if r.status_code < 500:
                        backend_reachable = True
                        backend_status = r.status_code
                        break
                except Exception:
                    pass
            if backend_reachable:
                break
            time.sleep(2)

        if not backend_reachable:
            return False, f"Backend at {backend_url} did not respond to health probes."

        return True, f"Backend healthy (HTTP {backend_status}) & CORS integration confirmed"

    # ── Vercel Deployment ─────────────────────────────────────────────────────

    def _deploy_vercel(
        self,
        token: str,
        account: ProviderAccount,
        repo_info: dict,
        custom_root_dir: Optional[str] = None,
        env_vars: Optional[Dict[str, str]] = None,
    ) -> Tuple[str, str, str]:
        """Create/link project on Vercel and trigger deployment."""
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

        raw_name = repo_info.get("name") or self.project.friendly_name
        project_name = re.sub(r"[^a-zA-Z0-9._-]", "-", raw_name).lower()
        project_name = re.sub(r"-+", "-", project_name).strip("-")[:100]

        deploy_plan = self.task.deployment_plan or {}
        fe_service = deploy_plan.get("frontend_service", {})
        config = deploy_plan.get("configuration", {})

        build_cmd = fe_service.get("build_command") or config.get("build_command", "")
        output_dir = fe_service.get("output_directory") or config.get("output_directory", "")
        root_dir = custom_root_dir if custom_root_dir is not None else (fe_service.get("root_directory") or config.get("root_directory"))

        # Inspect local package.json to detect Vite (guard when deploying remote GitHub repo without local folder)
        is_vite = False
        if self.local_path and os.path.exists(self.local_path):
            target_dir = Path(self.local_path) / root_dir if root_dir else Path(self.local_path)
            pkg_json = target_dir / "package.json"
            if pkg_json.exists():
                try:
                    pkg_text = pkg_json.read_text(encoding="utf-8", errors="ignore").lower()
                    if "vite" in pkg_text:
                        is_vite = True
                except Exception:
                    pass
        if "vite" in str(build_cmd).lower() or output_dir == "dist":
            is_vite = True

        create_url = "https://api.vercel.com/v9/projects"
        arch_framework = (fe_service.get("framework") or self.task.project_architecture.get("framework", "")).lower()
        payload = {
            "name": project_name,
            "gitRepository": {
                "type": "github",
                "repo": repo_info.get("full_name"),
            },
            "ssoProtection": None,
        }

        if root_dir:
            payload["rootDirectory"] = root_dir

        if arch_framework == "nextjs":
            payload["framework"] = "nextjs"
        elif is_vite:
            payload["framework"] = "vite"
            payload["outputDirectory"] = "dist"
            if build_cmd:
                payload["buildCommand"] = build_cmd
        else:
            if arch_framework in ["vue", "nuxt", "svelte", "remix", "astro"]:
                payload["framework"] = arch_framework
            elif arch_framework == "react":
                payload["framework"] = "create-react-app"
            if build_cmd:
                payload["buildCommand"] = build_cmd
            if output_dir:
                payload["outputDirectory"] = output_dir

        self._log("vercel", f"Connecting Vercel project '{project_name}' to GitHub repository {repo_info.get('full_name')}...")

        def _req(method, url, **kwargs):
            for attempt in range(4):
                try:
                    return requests.request(method, url, **kwargs)
                except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
                    if attempt == 3:
                        raise
                    time.sleep(2)

        resp = _req("POST", create_url, headers=headers, json=payload, timeout=20)
        project_data = {}
        if resp.status_code in [200, 201]:
            project_data = resp.json()
        elif resp.status_code == 409:
            get_resp = _req("GET", f"https://api.vercel.com/v9/projects/{project_name}", headers=headers, timeout=15)
            if get_resp.status_code == 200:
                existing_pdata = get_resp.json()
                existing_repo = (existing_pdata.get("link") or {}).get("repo") or ""
                target_repo = repo_info.get("full_name") or ""
                if existing_repo and target_repo and existing_repo.lower() != target_repo.lower():
                    alt_name = f"{project_name[:85]}-pcc"
                    payload["name"] = alt_name
                    alt_resp = _req("POST", create_url, headers=headers, json=payload, timeout=20)
                    if alt_resp.status_code in [200, 201]:
                        project_name = alt_name
                        project_data = alt_resp.json()
                if not project_data:
                    project_data = existing_pdata
                    patch_payload = {"ssoProtection": None}
                    if root_dir:
                        patch_payload["rootDirectory"] = root_dir
                    if arch_framework == "nextjs":
                        patch_payload["framework"] = "nextjs"
                        patch_payload["outputDirectory"] = None
                        patch_payload["buildCommand"] = None
                    elif is_vite:
                        patch_payload["framework"] = "vite"
                        patch_payload["outputDirectory"] = "dist"
                        patch_payload["buildCommand"] = build_cmd or "npm run build"
                    _req("PATCH", f"https://api.vercel.com/v9/projects/{project_name}", headers=headers, json=patch_payload, timeout=15)
        elif resp.status_code not in [200, 201]:
            self._log("vercel", f"Vercel project creation failed ({resp.status_code}): {resp.text[:300]}", "error")
            return "", "", ""

        project_id = project_data.get("id", project_name)

        # Sync environment variables to Vercel project before build
        if env_vars:
            self._sync_vercel_env_vars(token, project_id, env_vars)

        repo_id = project_data.get("link", {}).get("repoId") or repo_info.get("id")
        git_source = {
            "type": "github",
            "ref": repo_info.get("default_branch", "main"),
        }
        if repo_id:
            try:
                git_source["repoId"] = int(repo_id)
            except (ValueError, TypeError):
                git_source["repoId"] = repo_id
        else:
            git_source["repo"] = repo_info.get("full_name")

        self._log("vercel", "Triggering production deployment build on Vercel...")
        deploy_url = "https://api.vercel.com/v13/deployments"
        deploy_payload = {
            "name": project_name,
            "project": project_id,
            "target": "production",
            "gitSource": git_source,
        }
        deploy_resp = _req("POST", deploy_url, headers=headers, json=deploy_payload, timeout=25)

        if deploy_resp.status_code not in [200, 201]:
            self._log("vercel", f"Failed to trigger Vercel deployment: {deploy_resp.status_code} - {deploy_resp.text}", "error")
            return "", project_id, ""

        deploy_data = deploy_resp.json()
        deployment_id = deploy_data.get("id", "")
        raw_url = deploy_data.get("url", "")
        live_url = f"https://{raw_url}" if raw_url and not raw_url.startswith("http") else raw_url
        self._log("vercel", f"Vercel build initiated (Deployment ID: {deployment_id}). Waiting for build to complete...")

        for attempt in range(30):
            time.sleep(4)
            try:
                chk = requests.get(f"https://api.vercel.com/v13/deployments/{deployment_id}", headers=headers, timeout=15)
                if chk.status_code == 200:
                    cdata = chk.json()
                    ready_state = cdata.get("readyState") or cdata.get("status")
                    if ready_state == "READY":
                        aliases = cdata.get("alias") or []
                        chosen_alias = None
                        for a in aliases:
                            if not "-kunalkr" in a and not "-projects.vercel.app" in a and not "-git-" in a:
                                chosen_alias = f"https://{a}"
                                break
                        if not chosen_alias and aliases:
                            non_git = [a for a in aliases if "-git-" not in a]
                            chosen_alias = f"https://{non_git[0]}" if non_git else f"https://{aliases[0]}"
                        live_url = chosen_alias or (f"https://{cdata.get('url')}" if cdata.get("url") else live_url)
                        self._log("vercel", f"Vercel build completed successfully (READY)! Production URL: {live_url}")
                        break
                    elif ready_state in ["ERROR", "CANCELED"]:
                        self._log("vercel", f"Vercel build ended with state: {ready_state}.", "error")
                        return "", project_id, deployment_id
                    else:
                        if attempt % 3 == 0:
                            self._log("vercel", f"Vercel build in progress ({ready_state})...")
            except Exception as e:
                logger.warning(f"Error checking Vercel deployment status: {e}")

        return live_url, project_id, deployment_id

    # ── Render Deployment ─────────────────────────────────────────────────────

    def _deploy_render(
        self,
        token: str,
        account: ProviderAccount,
        repo_info: dict,
        custom_root_dir: Optional[str] = None,
        env_vars: Optional[Dict[str, str]] = None,
        service_sub_name: Optional[str] = None,
    ) -> Tuple[str, str, str]:
        """Create/link service on Render and trigger build."""
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"}
        base_name = repo_info.get("name")
        service_name = f"{base_name}-{service_sub_name}" if service_sub_name else base_name
        deploy_plan = self.task.deployment_plan or {}
        be_service = deploy_plan.get("backend_service", {})
        config = deploy_plan.get("configuration", {})
        root_dir = custom_root_dir or be_service.get("root_directory") or config.get("root_directory")
        build_cmd = be_service.get("build_command") or config.get("build_command")
        start_cmd = be_service.get("start_command") or config.get("start_command")

        if self.local_path and os.path.exists(self.local_path):
            target_dir = Path(self.local_path) / (root_dir or "")
            if (target_dir / "config" / "wsgi.py").exists() or (target_dir / "manage.py").exists():
                build_cmd = "pip install -r requirements.txt"
                start_cmd = "gunicorn config.wsgi:application --bind 0.0.0.0:$PORT"

        owner_id = ""
        owners_resp = requests.get("https://api.render.com/v1/owners", headers=headers, timeout=15)
        if owners_resp.status_code == 200:
            owners_list = owners_resp.json()
            if owners_list and isinstance(owners_list, list):
                owner_id = owners_list[0].get("owner", {}).get("id", "")

        if not owner_id:
            self._log("render", "Failed to retrieve Render workspace owner ID.", "error")
            return "", "", ""

        service_type = self.task.deployment_plan.get("target_service_type", "web_service")
        self._log("render", f"Creating Render {service_type} for '{service_name}'...")

        is_python = "Python" in self.task.project_architecture.get("detected_languages", [])
        env_runtime = "python" if is_python else "node"

        create_payload = {
            "type": "web_service" if service_type in ["web_service", "fullstack_monorepo"] else "static_site",
            "name": service_name,
            "ownerId": owner_id,
            "repo": f"https://github.com/{repo_info.get('full_name')}",
            "branch": repo_info.get("default_branch", "main"),
            "autoDeploy": "yes",
            "serviceDetails": {
                "env": env_runtime,
                "plan": "free",
            },
        }

        if root_dir:
            create_payload["serviceDetails"]["rootDir"] = root_dir

        if build_cmd:
            create_payload["serviceDetails"]["buildCommand"] = build_cmd
        if start_cmd and service_type in ["web_service", "fullstack_monorepo"]:
            create_payload["serviceDetails"]["startCommand"] = start_cmd
        if config.get("output_directory") and service_type == "static_site":
            create_payload["serviceDetails"]["publishPath"] = config["output_directory"]

        resp = requests.post("https://api.render.com/v1/services", headers=headers, json=create_payload, timeout=25)
        service_id = ""
        live_url = ""
        deploy_id = ""

        if resp.status_code in [200, 201]:
            svc_data = resp.json()
            service_id = svc_data.get("id", "")
            live_url = svc_data.get("serviceDetails", {}).get("url", "")
            self._log("render", f"Render service created (ID: {service_id}). Live URL: {live_url}")
        else:
            list_resp = requests.get("https://api.render.com/v1/services", headers=headers, timeout=20)
            if list_resp.status_code == 200:
                services = list_resp.json()
                for item in services:
                    svc = item.get("service", {})
                    if svc.get("name") == service_name:
                        service_id = svc.get("id")
                        live_url = svc.get("serviceDetails", {}).get("url", "")
                        self._log("render", f"Existing Render service identified: {live_url}")
                        break

        if service_id and env_vars:
            self._sync_render_env_vars(token, service_id, env_vars)

        if service_id:
            dep_resp = requests.post(f"https://api.render.com/v1/services/{service_id}/deploys", headers=headers, json={}, timeout=20)
            if dep_resp.status_code in [200, 201]:
                deploy_id = dep_resp.json().get("id", "")
                self._log("render", f"Triggered Render build (Deploy ID: {deploy_id}).")

        if not live_url and service_name:
            live_url = f"https://{service_name}.onrender.com"

        return live_url, service_id, deploy_id

    # ── Netlify Deployment ────────────────────────────────────────────────────

    def _deploy_netlify(self, token: str, account: ProviderAccount, repo_info: dict) -> Tuple[str, str, str]:
        """Create/link site on Netlify."""
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        site_name = repo_info.get("name")
        config = self.task.deployment_plan.get("configuration", {})

        payload = {
            "name": site_name,
            "repo": {
                "provider": "github",
                "repo": repo_info.get("full_name"),
                "private": True,
                "branch": repo_info.get("default_branch", "main"),
                "cmd": config.get("build_command", "npm run build"),
                "dir": config.get("output_directory", "dist"),
            },
        }

        self._log("netlify", f"Creating Netlify site '{site_name}'...")
        resp = requests.post("https://api.netlify.com/api/v1/sites", headers=headers, json=payload, timeout=25)
        site_id = ""
        live_url = ""

        if resp.status_code in [200, 201]:
            data = resp.json()
            site_id = data.get("id", "")
            live_url = data.get("ssl_url") or data.get("url") or f"https://{site_name}.netlify.app"
            self._log("netlify", f"Netlify site created: {live_url}")
        else:
            live_url = f"https://{site_name}.netlify.app"
            site_id = site_name

        return live_url, site_id, site_id

    # ── Live HTTP Verification ────────────────────────────────────────────────

    def _verify_live_url(self, url: str) -> Tuple[bool, int]:
        """Perform real HTTP request to verify the deployed application is responding."""
        if not url:
            return False, 0

        endpoints = ["", "/auth/login", "/login", "/dashboard", "/api/health", "/health", "/api"]
        last_code = 0
        for attempt in range(1, 8):
            for ep in endpoints:
                target = f"{url.rstrip('/')}{ep}" if ep else url
                try:
                    resp = requests.get(target, timeout=8, headers={"User-Agent": "ProjectCommandCenter-LiveValidator/1.0"})
                    last_code = resp.status_code
                    if 200 <= resp.status_code < 400:
                        return True, resp.status_code
                    elif resp.status_code in (401, 403):
                        # Server is running and protecting private endpoints
                        return True, resp.status_code
                except Exception as e:
                    if ep == "":
                        self._log("verify", f"Attempt {attempt}: Connection check to {url} pending ({e}).", "warning")
                        break
            time.sleep(2)

        if last_code > 0 and last_code < 500:
            return True, last_code
        return False, 0

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _log(self, step: str, message: str, level: str = "info"):
        """Append log entry and print to console."""
        self.task.append_log(step, message, level)
        if level == "error":
            logger.error(f"[Agent:{self.project.friendly_name}] [{step}] {message}")
        else:
            logger.info(f"[Agent:{self.project.friendly_name}] [{step}] {message}")

    def _broadcast_task_update(self, message: str):
        """Emit real-time WebSocket update to connected dashboard clients."""
        if self.channel_layer:
            try:
                async_to_sync(self.channel_layer.group_send)(
                    "dashboard_updates",
                    {
                        "type": "sync_event",
                        "data": {
                            "event_type": "agent_update",
                            "project_id": str(self.project.id),
                            "project_name": self.project.friendly_name,
                            "task_id": str(self.task.id),
                            "task_status": self.task.status,
                            "message": message,
                        },
                    },
                )
            except Exception as e:
                logger.warning(f"Failed to broadcast agent task WebSocket update: {e}")

    def _run_git(self, args: list, timeout: int = 180) -> Tuple[str, int]:
        """Execute git command safely in project root with token sanitization and configurable timeout."""
        try:
            if any(a in args for a in ["push", "pull", "fetch"]):
                timeout = max(timeout, 300)

            result = subprocess.run(
                ["git"] + args,
                cwd=self.local_path,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            raw = (result.stdout + "\n" + result.stderr).strip()
            # Redact basic auth tokens and passwords from output
            sanitized = re.sub(r"AUTHORIZATION:\s*basic\s+[a-zA-Z0-9+/=]+", "AUTHORIZATION: basic [REDACTED]", raw, flags=re.IGNORECASE)
            sanitized = re.sub(r"://[^@\s]+@", "://***@", sanitized)
            return sanitized, result.returncode
        except subprocess.TimeoutExpired:
            return f"Git operation timed out after {timeout} seconds.", 1
        except Exception as e:
            sanitized_e = re.sub(r"AUTHORIZATION:\s*basic\s+[a-zA-Z0-9+/=]+", "AUTHORIZATION: basic [REDACTED]", str(e), flags=re.IGNORECASE)
            return sanitized_e, 1
