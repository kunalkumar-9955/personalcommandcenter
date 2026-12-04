"""
GitHub API client.
Wraps PyGithub to provide the data needed for Project Command Center.
"""

import logging
from typing import List, Optional, Dict, Any
from datetime import datetime
import requests
from github import Github, GithubException
from django.conf import settings

logger = logging.getLogger(__name__)


class GitHubClient:
    """
    GitHub API client for fetching repository and user data.
    """

    BASE_URL = "https://api.github.com"

    def __init__(self, access_token: str):
        self.access_token = access_token
        self._client = Github(access_token, per_page=100)

    def get_authenticated_user(self) -> Optional[Dict]:
        """Return authenticated user info."""
        try:
            user = self._client.get_user()
            return {
                "id": user.id,
                "login": user.login,
                "email": user.email or "",
                "avatar_url": user.avatar_url,
            }
        except GithubException as e:
            logger.error(f"GitHub: failed to get user: {e}")
            return None

    def list_repositories(self) -> List[Dict]:
        """
        Return all repositories accessible to the authenticated user.
        Includes both owned repos and organization repos.
        """
        repos = []
        try:
            user = self._client.get_user()
            for repo in user.get_repos(type="all", sort="updated"):
                repos.append(self._serialize_repository(repo))
        except GithubException as e:
            logger.error(f"GitHub: failed to list repositories: {e}")
        return repos

    def get_repository(self, full_name: str) -> Optional[Dict]:
        """Return a single repository by full name (owner/repo)."""
        try:
            repo = self._client.get_repo(full_name)
            return self._serialize_repository(repo)
        except GithubException as e:
            logger.error(f"GitHub: failed to get repository {full_name}: {e}")
            return None

    def _serialize_repository(self, repo) -> Dict[str, Any]:
        """Convert a PyGithub repo object to a plain dict."""
        return {
            "github_id": repo.id,
            "owner": repo.owner.login,
            "name": repo.name,
            "full_name": repo.full_name,
            "html_url": repo.html_url,
            "clone_url": repo.clone_url,
            "ssh_url": repo.ssh_url,
            "api_url": repo.url,
            "description": repo.description or "",
            "is_private": repo.private,
            "is_fork": repo.fork,
            "is_archived": repo.archived,
            "default_branch": repo.default_branch or "main",
            "github_created_at": repo.created_at,
            "github_updated_at": repo.updated_at,
            "pushed_at": repo.pushed_at,
            "primary_language": repo.language or "",
            "topics": repo.topics or [],
            "stargazers_count": repo.stargazers_count,
            "forks_count": repo.forks_count,
        }


class GitHubOAuthClient:
    """
    Handles GitHub OAuth 2.0 flow.
    """

    AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
    TOKEN_URL = "https://github.com/login/oauth/access_token"

    def __init__(self):
        self.client_id = settings.GITHUB_CLIENT_ID
        self.client_secret = settings.GITHUB_CLIENT_SECRET
        self.redirect_uri = settings.GITHUB_REDIRECT_URI

    def get_authorize_url(self, state: str) -> str:
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "scope": "repo read:user user:email",
            "state": state,
        }
        from urllib.parse import urlencode
        return f"{self.AUTHORIZE_URL}?{urlencode(params)}"

    def exchange_code_for_token(self, code: str, state: str) -> Optional[Dict]:
        """Exchange OAuth code for access token."""
        try:
            response = requests.post(
                self.TOKEN_URL,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "code": code,
                    "redirect_uri": self.redirect_uri,
                    "state": state,
                },
                headers={"Accept": "application/json"},
                timeout=30,
            )
            response.raise_for_status()
            data = response.json()

            if "error" in data:
                logger.error(f"GitHub OAuth error: {data}")
                return None

            return {
                "access_token": data.get("access_token"),
                "token_type": data.get("token_type"),
                "scope": data.get("scope", ""),
            }
        except requests.RequestException as e:
            logger.error(f"GitHub OAuth token exchange failed: {e}")
            return None
