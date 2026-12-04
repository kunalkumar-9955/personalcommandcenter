"""
Abstract base class for deployment provider integrations.
All providers must implement this interface.
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any


class DeploymentProviderBase(ABC):
    """
    Base class for deployment provider integrations.
    Each provider (Vercel, Netlify, Render) implements this.
    """

    PROVIDER_NAME: str = ""

    def __init__(self, api_token: str):
        self.api_token = api_token

    @abstractmethod
    def authenticate(self) -> bool:
        """Verify the API token is valid. Returns True if valid."""
        ...

    @abstractmethod
    def list_projects(self) -> List[Dict[str, Any]]:
        """Return all projects/sites from this provider."""
        ...

    @abstractmethod
    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        """Return details for a single project."""
        ...

    @abstractmethod
    def list_deployments(self, project_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Return recent deployments for a project."""
        ...

    @abstractmethod
    def get_latest_deployment(self, project_id: str) -> Optional[Dict[str, Any]]:
        """Return the latest deployment for a project."""
        ...

    @abstractmethod
    def get_production_domain(self, project_id: str) -> Optional[str]:
        """Return the production domain/URL for a project."""
        ...

    @abstractmethod
    def get_deployment_status(self, project_id: str) -> str:
        """Return the current deployment status string."""
        ...

    @abstractmethod
    def get_repository_connection(self, project_id: str) -> Optional[Dict[str, Any]]:
        """
        Return the GitHub repository connected to this project.
        Returns dict with owner, name, url or None.
        """
        ...

    @abstractmethod
    def sync(self) -> List[Dict[str, Any]]:
        """
        Full sync — return all project data with deployment info.
        Returns list of normalized deployment data dicts.
        """
        ...

    def _normalize_status(self, raw_status: str) -> str:
        """Normalize provider-specific status strings to standard ones."""
        status_map = {
            # Vercel
            "READY": "ready",
            "ERROR": "failed",
            "BUILDING": "building",
            "QUEUED": "queued",
            "CANCELED": "cancelled",
            # Netlify
            "ready": "ready",
            "building": "building",
            "error": "failed",
            "enqueued": "queued",
            # Render
            "live": "live",
            "build_in_progress": "building",
            "update_in_progress": "building",
            "build_failed": "failed",
            "deactivated": "deactivated",
            "suspended": "suspended",
        }
        return status_map.get(raw_status, raw_status.lower() if raw_status else "unknown")
