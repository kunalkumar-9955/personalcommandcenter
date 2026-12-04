"""
Shared utilities for Project Command Center.
"""

import re
import hashlib
import logging
from typing import Optional, Tuple
from urllib.parse import urlparse
from cryptography.fernet import Fernet
from django.conf import settings

logger = logging.getLogger(__name__)


def get_encryption_key() -> bytes:
    """
    Returns a valid Fernet encryption key from settings.
    Generates a stable key from SECRET_KEY if CREDENTIAL_ENCRYPTION_KEY is not set.
    """
    key = settings.CREDENTIAL_ENCRYPTION_KEY
    if key:
        return key.encode() if isinstance(key, str) else key

    # Derive a stable 32-byte key from SECRET_KEY
    digest = hashlib.sha256(settings.SECRET_KEY.encode()).digest()
    import base64
    return base64.urlsafe_b64encode(digest)


def encrypt_credential(value: str) -> str:
    """Encrypt a credential value for secure storage."""
    if not value:
        return value
    f = Fernet(get_encryption_key())
    return f.encrypt(value.encode()).decode()


def decrypt_credential(encrypted_value: str) -> str:
    """Decrypt a stored credential value."""
    if not encrypted_value:
        return encrypted_value
    try:
        f = Fernet(get_encryption_key())
        return f.decrypt(encrypted_value.encode()).decode()
    except Exception as e:
        logger.error(f"Failed to decrypt credential: {e}")
        return ""


def parse_github_url(url: str) -> Optional[Tuple[str, str]]:
    """
    Parse a GitHub URL or git remote and extract (owner, repo_name).

    Supports:
    - https://github.com/owner/repo
    - https://github.com/owner/repo.git
    - git@github.com:owner/repo.git
    - git@github.com:owner/repo
    """
    if not url:
        return None

    url = url.strip()

    # SSH format: git@github.com:owner/repo.git
    ssh_match = re.match(r"^git@github\.com:([^/]+)/(.+?)(?:\.git)?$", url)
    if ssh_match:
        return ssh_match.group(1), ssh_match.group(2)

    # HTTPS format
    parsed = urlparse(url)
    if parsed.netloc in ("github.com", "www.github.com"):
        path = parsed.path.strip("/")
        if path.endswith(".git"):
            path = path[:-4]
        parts = path.split("/")
        if len(parts) >= 2:
            return parts[0], parts[1]

    return None


def normalize_github_url(url: str) -> Optional[str]:
    """Normalize a GitHub URL to https://github.com/owner/repo format."""
    result = parse_github_url(url)
    if result:
        owner, repo = result
        return f"https://github.com/{owner}/{repo}"
    return None


def is_github_url(url: str) -> bool:
    """Check whether a URL points to GitHub."""
    if not url:
        return False
    parsed = urlparse(url)
    return "github.com" in parsed.netloc or url.startswith("git@github.com")


def slugify_project_name(name: str) -> str:
    """Convert a project name to a URL-safe slug."""
    name = name.lower().strip()
    name = re.sub(r"[^\w\s-]", "", name)
    name = re.sub(r"[\s_-]+", "-", name)
    return name.strip("-")


def calculate_name_similarity(name1: str, name2: str) -> float:
    """
    Calculate simple similarity between two project/repo names.
    Returns 0.0 (no match) to 1.0 (exact match).
    Used only as a low-confidence fallback signal.
    """
    if not name1 or not name2:
        return 0.0

    n1 = slugify_project_name(name1)
    n2 = slugify_project_name(name2)

    if n1 == n2:
        return 1.0

    # Check if one contains the other
    if n1 in n2 or n2 in n1:
        shorter = min(len(n1), len(n2))
        longer = max(len(n1), len(n2))
        return shorter / longer * 0.8

    # Token overlap
    tokens1 = set(n1.split("-"))
    tokens2 = set(n2.split("-"))
    if not tokens1 or not tokens2:
        return 0.0

    overlap = len(tokens1 & tokens2)
    total = len(tokens1 | tokens2)
    return (overlap / total) * 0.6
