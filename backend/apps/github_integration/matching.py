"""
Project ↔ GitHub Repository matching engine.

Priority:
1. Exact GitHub remote URL match
2. Repository owner + name match from git remote
3. Git remote origin normalization
4. Strong metadata match
5. Name similarity (fallback only, low confidence)

Never silently maps two unrelated projects.
Low-confidence matches go to NEEDS_REVIEW.
"""

import logging
from typing import Optional, Tuple, List
from apps.core.utils import parse_github_url, calculate_name_similarity

logger = logging.getLogger(__name__)

# Confidence thresholds
CONFIDENCE_HIGH = 0.95      # Auto-confirm mapping
CONFIDENCE_MEDIUM = 0.70    # Suggest but require confirmation
CONFIDENCE_LOW = 0.30       # Put in NEEDS_REVIEW
CONFIDENCE_IGNORE = 0.10    # Ignore entirely


def match_project_to_repositories(project, repositories) -> List[Tuple]:
    """
    Attempt to match a project to one or more GitHub repositories.

    Returns a list of (repository, confidence, method, reason) tuples,
    sorted by confidence descending.
    """
    candidates = []

    local_sources = list(project.local_sources.all())

    for repo in repositories:
        best = _compute_match(project, local_sources, repo)
        if best and best[0] >= CONFIDENCE_IGNORE:
            confidence, method, reason = best
            candidates.append((repo, confidence, method, reason))

    candidates.sort(key=lambda x: x[1], reverse=True)
    return candidates


def _compute_match(project, local_sources, repo) -> Optional[Tuple[float, str, str]]:
    """
    Compute the best match confidence between a project and a repository.
    Returns (confidence, method, reason) or None.
    """

    # 1. Exact remote URL match
    for source in local_sources:
        if source.git_remote_url:
            parsed = parse_github_url(source.git_remote_url)
            if parsed:
                owner, name = parsed
                if (owner.lower() == repo.owner.lower() and
                        name.lower() == repo.name.lower()):
                    return (
                        1.0,
                        "git_remote_url",
                        f"Git remote '{source.git_remote_url}' exactly matches {repo.full_name}",
                    )

    # 2. Owner + name from any git remote (could be SSH or variant URL)
    for source in local_sources:
        if source.git_remote_url:
            parsed = parse_github_url(source.git_remote_url)
            if parsed:
                owner, name = parsed
                if owner.lower() == repo.owner.lower() and name.lower() == repo.name.lower():
                    return (
                        0.98,
                        "owner_and_name",
                        f"Git remote owner/name matches {repo.full_name}",
                    )

    # 3. Folder name matches repository name exactly
    for source in local_sources:
        if source.folder_name.lower() == repo.name.lower():
            # Check git exists to increase confidence
            if source.has_git:
                return (
                    0.75,
                    "metadata_match",
                    f"Folder name '{source.folder_name}' exactly matches repository name",
                )
            else:
                return (
                    0.40,
                    "metadata_match",
                    f"Folder name '{source.folder_name}' matches repository name (no .git)",
                )

    # 4. Friendly name similarity (fallback)
    friendly_slug = project.friendly_name.lower().replace(" ", "-")
    repo_name_lower = repo.name.lower()
    similarity = calculate_name_similarity(friendly_slug, repo_name_lower)

    if similarity >= 0.85:
        return (
            0.50,
            "name_similarity",
            f"Project name '{project.friendly_name}' similar to repository '{repo.name}' ({similarity:.0%})",
        )

    if similarity >= 0.60:
        return (
            0.25,
            "name_similarity",
            f"Project name loosely similar to repository name ({similarity:.0%})",
        )

    return None


def auto_apply_mappings(project, candidates):
    """
    Apply high-confidence matches automatically.
    Put medium/low confidence matches into NEEDS_REVIEW.
    """
    from apps.github_integration.models import ProjectRepositoryMapping
    from apps.projects.models import ProjectStatus
    from django.utils import timezone

    if not candidates:
        return

    best_repo, best_confidence, best_method, best_reason = candidates[0]

    if best_confidence >= CONFIDENCE_HIGH:
        # Auto-confirm
        mapping, created = ProjectRepositoryMapping.objects.update_or_create(
            project=project,
            repository=best_repo,
            defaults={
                "match_method": best_method,
                "confidence": best_confidence,
                "match_reason": best_reason,
                "is_confirmed": True,
                "is_rejected": False,
                "confirmed_at": timezone.now(),
            },
        )
        # Link repo to project
        best_repo.project = project
        best_repo.save(update_fields=["project", "updated_at"])
        logger.info(
            f"Auto-confirmed mapping: {project.friendly_name} → {best_repo.full_name} "
            f"({best_confidence:.0%})"
        )
    elif best_confidence >= CONFIDENCE_LOW:
        # Create unconfirmed mapping for NEEDS_REVIEW
        mapping, created = ProjectRepositoryMapping.objects.update_or_create(
            project=project,
            repository=best_repo,
            defaults={
                "match_method": best_method,
                "confidence": best_confidence,
                "match_reason": best_reason,
                "is_confirmed": False,
                "is_rejected": False,
            },
        )
        logger.info(
            f"Queued for review: {project.friendly_name} → {best_repo.full_name} "
            f"({best_confidence:.0%})"
        )
