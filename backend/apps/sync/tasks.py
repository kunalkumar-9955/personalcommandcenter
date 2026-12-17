"""
Celery tasks for synchronization.

Architecture:
- Webhook → validate → queue task → sync only affected project
- Periodic beat → sync recent data every 5 minutes
- Full reconciliation every 2 hours
- Manual sync available on demand

Never runs heavy processing inside webhook requests.
"""

import logging
from datetime import timedelta
from typing import Optional

from celery import shared_task
from django.utils import timezone
from django.db import transaction
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

logger = logging.getLogger(__name__)

channel_layer = get_channel_layer()


def _broadcast_stats_update():
    """Push updated stats to all connected WebSocket clients."""
    try:
        from apps.projects.models import Project, ProjectStatus
        from apps.deployments.models import Deployment

        base_qs = Project.objects.filter(is_archived=False)
        stats = {
            "total": base_qs.count(),
            "local_only": base_qs.filter(status=ProjectStatus.LOCAL_ONLY).count(),
            "github_only": base_qs.filter(status=ProjectStatus.GITHUB_ONLY).count(),
            "github_deployed": base_qs.filter(status=ProjectStatus.GITHUB_DEPLOYED).count(),
            "needs_review": base_qs.filter(status=ProjectStatus.NEEDS_REVIEW).count(),
        }
        if channel_layer:
            async_to_sync(channel_layer.group_send)(
                "dashboard_updates",
                {"type": "stats_updated", "stats": stats},
            )
    except Exception as e:
        logger.error(f"Failed to broadcast stats update: {e}")


def _broadcast_sync_event(event_type: str, message: str, metadata: dict = None):
    """Push a sync event to all connected WebSocket clients."""
    try:
        if channel_layer:
            async_to_sync(channel_layer.group_send)(
                "dashboard_updates",
                {
                    "type": "sync_event",
                    "data": {
                        "event_type": event_type,
                        "message": message,
                        "metadata": metadata or {},
                        "timestamp": timezone.now().isoformat(),
                    },
                },
            )
    except Exception as e:
        logger.error(f"Failed to broadcast sync event: {e}")


def _create_sync_job(job_type: str, celery_task_id: str = "") -> "SyncJob":
    from apps.sync.models import SyncJob, SyncJobStatus
    return SyncJob.objects.create(
        job_type=job_type,
        status=SyncJobStatus.PENDING,
        celery_task_id=celery_task_id,
    )


def _upsert_source_status(
    source_key: str,
    source_type: str,
    display_name: str,
    provider_account=None,
    **fields,
):
    """Create or update independent SourceDiscoveryStatus telemetry for a discovery source."""
    from apps.deployments.models import SourceDiscoveryStatus

    defaults = {
        "source_type": source_type,
        "display_name": display_name,
        "provider_account": provider_account,
        **fields,
    }
    obj, _ = SourceDiscoveryStatus.objects.update_or_create(
        source_key=source_key,
        defaults=defaults,
    )
    return obj


def run_local_discovery_sync(location: str = None, task_id: str = "") -> dict:
    """
    Independent Local Filesystem discovery connector.
    Scans configured directories + checks previously registered paths for missing folders.
    Deduplicates against existing local sources, GitHub repositories, and deployments.
    Never deletes existing Project records.
    """
    from pathlib import Path as _Path
    from django.db.models import Q
    from apps.sync.models import SyncJobStatus, SyncEvent
    from apps.core.models import SystemSettings
    from apps.projects.models import Project, ProjectLocalSource
    from apps.scanner.scanner import LocalProjectScanner, DEFAULT_IGNORED_DIRS, classify_location_source
    from apps.github_integration.matching import match_project_to_repositories, auto_apply_mappings
    from apps.github_integration.models import GitRepository, ProjectRepositoryMapping
    from apps.deployments.models import Deployment, SourceDiscoveryStatus

    job = _create_sync_job("local_scan", task_id or "")
    job.started_at = timezone.now()
    job.status = SyncJobStatus.RUNNING
    job.save()

    now = timezone.now()
    try:
        settings = SystemSettings.get_settings()
        ignored = set(settings.scanner_ignored_directories) | DEFAULT_IGNORED_DIRS

        if location:
            root_dirs = [location]
        else:
            locs = settings.scanner_locations or []
            root_dirs = [
                loc["path"] for loc in locs if loc.get("enabled", True)
            ] or settings.scanner_root_directories

        if not root_dirs:
            job.status = SyncJobStatus.COMPLETED
            job.completed_at = now
            job.items_checked = 0
            job.save()
            SyncEvent.objects.create(
                job=job,
                event_type="info",
                message="No scan locations configured. Add locations in Settings.",
            )
            _upsert_source_status(
                "local",
                "local",
                "Local Filesystem",
                is_connected=False,
                is_healthy=False,
                sync_state=SourceDiscoveryStatus.SyncState.NOT_CONFIGURED,
                records_discovered=0,
                records_added=0,
                records_updated=0,
                records_skipped=0,
                mapping_conflicts=0,
                error_message="No local scan locations configured.",
                last_sync_at=now,
                metadata={"scanned_roots": [], "missing_paths": []},
            )
            return {
                "ok": True,
                "source": "local",
                "sync_state": "not_configured",
                "records_discovered": 0,
                "records_added": 0,
                "records_updated": 0,
                "records_skipped": 0,
                "mapping_conflicts": 0,
                "missing_paths": [],
                "error": "",
            }

        scanner = LocalProjectScanner(root_dirs, ignored, settings.scanner_max_depth)

        for root_dir in root_dirs:
            loc_label = classify_location_source(root_dir)
            label_text = {"desktop": "Desktop", "e_drive": "E:\\", "other": root_dir}.get(loc_label, root_dir)
            _broadcast_sync_event("scan_progress", f"Scanning {label_text}...")

        scanned_projects = scanner.scan_all()
        active_paths = {str(p.local_path) for p in scanned_projects}
        missing_paths = []

        # Mark previously-known paths in scanned roots (or missing from disk) as inaccessible
        root_resolved_list = []
        for root_dir in root_dirs:
            try:
                root_resolved_list.append(str(_Path(root_dir).resolve()).lower())
            except OSError:
                root_resolved_list.append(str(root_dir).lower())

        for source in ProjectLocalSource.objects.select_related("project").all():
            try:
                src_resolved = str(_Path(source.local_path).resolve()).lower()
            except OSError:
                src_resolved = str(source.local_path).lower()

            in_scanned_root = any(src_resolved.startswith(rr) for rr in root_resolved_list)
            exists_on_disk = _Path(source.local_path).exists()

            if (in_scanned_root and source.local_path not in active_paths) or not exists_on_disk:
                if source.is_accessible:
                    source.is_accessible = False
                    source.save(update_fields=["is_accessible", "updated_at"])
                    SyncEvent.objects.create(
                        job=job,
                        event_type="info",
                        message=f"Local path no longer found: {source.local_path}",
                        project_id=source.project_id,
                        project_name=source.project.friendly_name if source.project else "",
                    )
                missing_paths.append(source.local_path)
                if source.project:
                    source.project.recompute_status()

        job.items_checked = len(scanned_projects)
        created_count = 0
        updated_count = 0
        skipped_count = 0
        mapping_conflicts = 0

        all_repositories = list(GitRepository.objects.filter(is_active=True))

        for scanned in scanned_projects:
            with transaction.atomic():
                existing_source = (
                    ProjectLocalSource.objects.filter(local_path=scanned.local_path)
                    .select_related("project")
                    .first()
                )
                existing_project = existing_source.project if existing_source else None

                # Deduplicate across local paths, GitHub repos, and deployments using git remote identity
                if not existing_project and scanned.is_github_remote and scanned.github_owner and scanned.github_repo_name:
                    sibling_source = (
                        ProjectLocalSource.objects.filter(
                            github_owner__iexact=scanned.github_owner,
                            github_repo_name__iexact=scanned.github_repo_name,
                        )
                        .exclude(local_path=scanned.local_path)
                        .select_related("project")
                        .first()
                    )
                    if sibling_source and sibling_source.project:
                        existing_project = sibling_source.project

                    if not existing_project:
                        matched_repo = (
                            GitRepository.objects.filter(
                                owner__iexact=scanned.github_owner,
                                name__iexact=scanned.github_repo_name,
                                is_active=True,
                                project__isnull=False,
                            )
                            .select_related("project")
                            .first()
                        )
                        if matched_repo and matched_repo.project:
                            existing_project = matched_repo.project

                    if not existing_project:
                        matched_dep = (
                            Deployment.objects.filter(
                                github_repo_owner__iexact=scanned.github_owner,
                                github_repo_name__iexact=scanned.github_repo_name,
                                is_active=True,
                            )
                            .select_related("project")
                            .first()
                        )
                        if matched_dep and matched_dep.project:
                            existing_project = matched_dep.project

                created_new_project = False
                if not existing_project:
                    friendly = (
                        scanned.folder_name
                        .replace("-", " ")
                        .replace("_", " ")
                        .title()
                    )
                    # Check if a matching project was previously removed from inventory
                    removed_match = Project.objects.filter(
                        is_removed_from_inventory=True
                    ).filter(
                        Q(local_sources__local_path=scanned.local_path)
                        | (
                            Q(github_repositories__owner__iexact=scanned.github_owner, github_repositories__name__iexact=scanned.github_repo_name)
                            if (scanned.has_git and scanned.is_github_remote and scanned.github_owner and scanned.github_repo_name)
                            else Q(pk__isnull=True)
                        )
                        | Q(friendly_name__iexact=friendly)
                    ).first()
                    if removed_match:
                        skipped_count += 1
                        continue
                    existing_project = Project.objects.create(friendly_name=friendly)
                    created_new_project = True
                elif existing_project.is_removed_from_inventory:
                    # Preserve user's explicit removal from inventory across future scans
                    skipped_count += 1
                    continue

                source, source_created = ProjectLocalSource.objects.update_or_create(
                    local_path=scanned.local_path,
                    defaults={
                        "project": existing_project,
                        "folder_name": scanned.folder_name,
                        "location_source": scanned.location_source,
                        "has_git": scanned.has_git,
                        "git_remote_url": scanned.git_remote_url,
                        "git_branch": scanned.git_branch,
                        "git_head_commit": scanned.git_head_commit,
                        "is_github_remote": scanned.is_github_remote,
                        "github_owner": scanned.github_owner,
                        "github_repo_name": scanned.github_repo_name,
                        "detected_frameworks": scanned.detected_frameworks,
                        "detected_languages": scanned.detected_languages,
                        "has_package_json": scanned.has_package_json,
                        "has_pyproject_toml": scanned.has_pyproject_toml,
                        "has_requirements_txt": scanned.has_requirements_txt,
                        "has_manage_py": scanned.has_manage_py,
                        "has_cargo_toml": scanned.has_cargo_toml,
                        "has_pom_xml": scanned.has_pom_xml,
                        "has_build_gradle": scanned.has_build_gradle,
                        "has_composer_json": scanned.has_composer_json,
                        "is_accessible": True,
                        "last_scanned_at": timezone.now(),
                    },
                )

                if created_new_project or source_created:
                    created_count += 1
                    job.items_created += 1
                    SyncEvent.objects.create(
                        job=job,
                        event_type="project_discovered" if created_new_project else "project_updated",
                        message=(
                            f"New local project discovered: {scanned.folder_name}"
                            if created_new_project
                            else f"Local source linked: {scanned.folder_name} -> {existing_project.friendly_name}"
                        ),
                        project_id=existing_project.id,
                        project_name=existing_project.friendly_name,
                    )
                    if created_new_project:
                        _broadcast_sync_event(
                            "project_discovered",
                            f"New local project: {scanned.folder_name}",
                        )
                else:
                    updated_count += 1
                    job.items_updated += 1

                # Match local source to GitHub repositories
                if scanned.has_git and scanned.is_github_remote and scanned.git_remote_url and all_repositories:
                    candidates = match_project_to_repositories(existing_project, all_repositories)
                    if candidates:
                        auto_apply_mappings(existing_project, candidates)
                        if candidates[0][1] < 0.95 and candidates[0][1] >= 0.30:
                            mapping_conflicts += 1

                existing_project.last_synced_at = timezone.now()
                existing_project.last_successful_sync_at = timezone.now()
                existing_project.save(update_fields=["last_synced_at", "last_successful_sync_at", "updated_at"])
                existing_project.recompute_status()

                from apps.projects.classifier import classify_project
                classify_project(existing_project)

        # Also count any unconfirmed repo mappings on local projects
        mapping_conflicts = max(
            mapping_conflicts,
            ProjectRepositoryMapping.objects.filter(
                is_confirmed=False, is_rejected=False, project__local_sources__isnull=False
            ).count(),
        )

        completed_at = timezone.now()
        job.status = SyncJobStatus.COMPLETED
        job.completed_at = completed_at
        job.save()

        _upsert_source_status(
            "local",
            "local",
            "Local Filesystem",
            is_connected=True,
            is_healthy=True,
            sync_state=SourceDiscoveryStatus.SyncState.SYNCED,
            records_discovered=len(scanned_projects),
            records_added=created_count,
            records_updated=updated_count,
            records_skipped=skipped_count,
            mapping_conflicts=mapping_conflicts,
            error_message="",
            last_sync_at=completed_at,
            last_successful_sync_at=completed_at,
            metadata={
                "scanned_roots": root_dirs,
                "missing_paths": missing_paths,
            },
        )

        _broadcast_stats_update()
        _broadcast_sync_event(
            "sync_completed",
            f"Local scan complete: {len(scanned_projects)} projects found, {created_count} new",
            {"total": len(scanned_projects), "created": created_count, "updated": updated_count},
        )
        logger.info("Local scan done: %d projects, %d new", len(scanned_projects), created_count)

        return {
            "ok": True,
            "source": "local",
            "sync_state": "synced",
            "records_discovered": len(scanned_projects),
            "records_added": created_count,
            "records_updated": updated_count,
            "records_skipped": skipped_count,
            "mapping_conflicts": mapping_conflicts,
            "missing_paths": missing_paths,
            "error": "",
        }
    except Exception as exc:
        completed_at = timezone.now()
        err_msg = str(exc)
        job.status = SyncJobStatus.FAILED
        job.error_message = err_msg
        job.completed_at = completed_at
        job.save()
        _upsert_source_status(
            "local",
            "local",
            "Local Filesystem",
            is_connected=True,
            is_healthy=False,
            sync_state=SourceDiscoveryStatus.SyncState.FAILED,
            error_message=err_msg,
            last_sync_at=completed_at,
        )
        logger.exception("Local scan failed: %s", exc)
        return {
            "ok": False,
            "source": "local",
            "sync_state": "failed",
            "records_discovered": 0,
            "records_added": 0,
            "records_updated": 0,
            "records_skipped": 0,
            "mapping_conflicts": 0,
            "missing_paths": [],
            "error": err_msg,
        }


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def run_local_scanner(self, location: str = None):
    """Celery wrapper for local filesystem project discovery."""
    result = run_local_discovery_sync(
        location=location,
        task_id=getattr(self.request, "id", "") or "",
    )
    if not result.get("ok"):
        raise self.retry(exc=RuntimeError(result.get("error", "Local scan failed")))
    return result


def run_github_discovery_sync(task_id: str = "", run_deployment_discovery: bool = True) -> dict:
    """
    Independent GitHub discovery connector.
    Fetches all public and private repositories across all pages, tracks archived
    repos separately, links to matching local/deployed Projects or creates unified
    Project records for unmatched repositories, and flags ambiguous matches for review.
    Never silently returns 0 records on API failure.
    """
    from django.db.models import Q
    from apps.sync.models import SyncJobStatus, SyncEvent
    from apps.github_integration.models import (
        GitHubUserIntegration,
        GitRepository,
        ProjectRepositoryMapping,
    )
    from apps.github_integration.client import (
        GitHubClient,
        GitHubAPIError,
        GitHubAuthError,
        GitHubPermissionError,
    )
    from apps.github_integration.matching import match_project_to_repositories, auto_apply_mappings
    from apps.projects.models import Project, ProjectLocalSource, ProjectType
    from apps.deployments.models import Deployment, SourceDiscoveryStatus

    job = _create_sync_job("github", task_id or "")
    job.started_at = timezone.now()
    job.status = SyncJobStatus.RUNNING
    job.save()

    now = timezone.now()
    integrations = GitHubUserIntegration.objects.filter(is_active=True)
    if not integrations.exists():
        job.status = SyncJobStatus.COMPLETED
        job.completed_at = now
        job.save()
        _upsert_source_status(
            "github",
            "github",
            "GitHub",
            is_connected=False,
            is_healthy=False,
            sync_state=SourceDiscoveryStatus.SyncState.NOT_CONFIGURED,
            records_discovered=0,
            records_added=0,
            records_updated=0,
            records_skipped=0,
            mapping_conflicts=0,
            error_message="",
            last_sync_at=now,
        )
        return {
            "ok": True,
            "source": "github",
            "sync_state": "not_configured",
            "records_discovered": 0,
            "records_added": 0,
            "records_updated": 0,
            "records_skipped": 0,
            "mapping_conflicts": 0,
            "archived_repos": 0,
            "repos_without_local": 0,
            "error": "",
        }

    total_repos = 0
    created_count = 0
    updated_count = 0
    skipped_count = 0
    mapping_conflicts = 0
    archived_count = 0
    repos_without_local = 0
    errors: list[str] = []
    final_state = SourceDiscoveryStatus.SyncState.SYNCED
    is_healthy = True

    _upsert_source_status(
        "github",
        "github",
        "GitHub",
        is_connected=True,
        is_healthy=True,
        sync_state=SourceDiscoveryStatus.SyncState.SYNCING,
        error_message="",
    )

    for integration in integrations:
        token = integration.get_access_token()
        if not token:
            errors.append(f"No token stored for GitHub @{integration.github_username}")
            final_state = SourceDiscoveryStatus.SyncState.FAILED
            is_healthy = False
            continue

        client = GitHubClient(token)
        try:
            repos_data = client.list_repositories(raise_on_error=True)
        except GitHubAuthError as exc:
            integration.token_valid = False
            integration.save(update_fields=["token_valid", "updated_at"])
            errors.append(str(exc))
            final_state = SourceDiscoveryStatus.SyncState.FAILED
            is_healthy = False
            SyncEvent.objects.create(job=job, event_type="error", message=str(exc))
            continue
        except GitHubPermissionError as exc:
            errors.append(str(exc))
            final_state = SourceDiscoveryStatus.SyncState.PERMISSION_REQUIRED
            SyncEvent.objects.create(job=job, event_type="error", message=str(exc))
            continue
        except GitHubAPIError as exc:
            errors.append(str(exc))
            final_state = SourceDiscoveryStatus.SyncState.FAILED
            SyncEvent.objects.create(job=job, event_type="error", message=str(exc))
            continue

        if repos_data is None:
            errors.append("GitHub API returned empty response")
            final_state = SourceDiscoveryStatus.SyncState.FAILED
            continue

        integration.token_valid = True
        integration.last_validated_at = timezone.now()
        integration.last_used_at = timezone.now()
        integration.save(update_fields=["token_valid", "last_validated_at", "last_used_at", "updated_at"])

        # Preload candidate unlinked local projects for fuzzy/remote matching
        unlinked_local_projects = list(
            Project.objects.filter(
                is_archived=False,
                is_removed_from_inventory=False,
                local_sources__isnull=False,
            )
            .prefetch_related("local_sources", "github_repositories")
            .distinct()
        )

        integration_repos = []
        for repo_data in repos_data:
            with transaction.atomic():
                repo, created = GitRepository.objects.update_or_create(
                    github_id=repo_data["github_id"],
                    defaults={
                        **repo_data,
                        "is_active": True,
                    },
                )

                if repo.is_archived:
                    archived_count += 1

                if created:
                    created_count += 1
                    job.items_created += 1
                    SyncEvent.objects.create(
                        job=job,
                        event_type="repo_discovered",
                        message=f"Repository discovered: {repo.full_name}",
                        metadata={"repo": repo.full_name, "is_archived": repo.is_archived},
                    )
                else:
                    updated_count += 1
                    job.items_updated += 1

                # Preserve existing confirmed/stored project mapping
                project = repo.project
                if not project:
                    # 1. Exact local source git remote match
                    matched_source = (
                        ProjectLocalSource.objects.filter(
                            github_owner__iexact=repo.owner,
                            github_repo_name__iexact=repo.name,
                        )
                        .select_related("project")
                        .first()
                    )
                    if matched_source and matched_source.project:
                        project = matched_source.project
                        repo.project = project
                        repo.save(update_fields=["project", "updated_at"])
                        ProjectRepositoryMapping.objects.update_or_create(
                            project=project,
                            repository=repo,
                            defaults={
                                "match_method": ProjectRepositoryMapping.MatchMethod.GIT_REMOTE_URL,
                                "confidence": 1.0,
                                "match_reason": f"Exact git remote match for {repo.full_name}",
                                "is_confirmed": True,
                                "is_rejected": False,
                                "confirmed_at": timezone.now(),
                            },
                        )

                if not project:
                    # 2. Exact deployment repository linkage match (Vercel / Render / Netlify)
                    matched_dep = (
                        Deployment.objects.filter(
                            github_repo_owner__iexact=repo.owner,
                            github_repo_name__iexact=repo.name,
                            is_active=True,
                        )
                        .select_related("project")
                        .first()
                    )
                    if matched_dep and matched_dep.project:
                        project = matched_dep.project
                        repo.project = project
                        repo.save(update_fields=["project", "updated_at"])
                        ProjectRepositoryMapping.objects.update_or_create(
                            project=project,
                            repository=repo,
                            defaults={
                                "match_method": ProjectRepositoryMapping.MatchMethod.OWNER_AND_NAME,
                                "confidence": 1.0,
                                "match_reason": f"Matched deployment linkage for {repo.full_name}",
                                "is_confirmed": True,
                                "is_rejected": False,
                                "confirmed_at": timezone.now(),
                            },
                        )

                if not project:
                    # 3. Check local projects that don't have a GitHub repo yet (flag ambiguous matches as NEEDS_REVIEW)
                    ambiguous_matches = []
                    for candidate_proj in unlinked_local_projects:
                        if candidate_proj.github_repositories.filter(is_active=True).exists():
                            continue
                        cands = match_project_to_repositories(candidate_proj, [repo])
                        if cands:
                            ambiguous_matches.append((candidate_proj, cands))

                    if len(ambiguous_matches) == 1 and ambiguous_matches[0][1][0][1] >= 0.95:
                        candidate_proj, cands = ambiguous_matches[0]
                        auto_apply_mappings(candidate_proj, cands)
                        repo.refresh_from_db()
                        project = repo.project or candidate_proj
                    elif ambiguous_matches:
                        # Ambiguous or non-exact similarity: queue for NEEDS_REVIEW, do not auto-merge
                        for candidate_proj, cands in ambiguous_matches:
                            if cands[0][1] >= 0.30:
                                auto_apply_mappings(candidate_proj, cands)
                                candidate_proj.recompute_status()
                                mapping_conflicts += 1

                if not project:
                    # Check if a matching project was previously removed from inventory
                    removed_project = Project.objects.filter(
                        is_removed_from_inventory=True
                    ).filter(
                        Q(repository_mappings__repository=repo)
                        | Q(friendly_name__iexact=repo.name)
                    ).first()
                    if removed_project:
                        repo.project = removed_project
                        repo.save(update_fields=["project", "updated_at"])
                        skipped_count += 1
                        integration_repos.append(repo)
                        continue

                    # 4. Genuinely new GitHub-only repository — create unified Project record
                    project = Project.objects.create(
                        friendly_name=repo.name,
                        project_type=ProjectType.WEB,
                        owner=integration.user,
                        is_archived=repo.is_archived,
                        archived_at=timezone.now() if repo.is_archived else None,
                    )
                    repo.project = project
                    repo.save(update_fields=["project", "updated_at"])
                    ProjectRepositoryMapping.objects.update_or_create(
                        project=project,
                        repository=repo,
                        defaults={
                            "match_method": ProjectRepositoryMapping.MatchMethod.OWNER_AND_NAME,
                            "confidence": 1.0,
                            "match_reason": f"Discovered from GitHub repository {repo.full_name}",
                            "is_confirmed": True,
                            "is_rejected": False,
                            "confirmed_at": timezone.now(),
                        },
                    )

                if project and project.is_removed_from_inventory:
                    skipped_count += 1
                    integration_repos.append(repo)
                    continue

                if project:
                    if not project.local_sources.exists():
                        repos_without_local += 1
                    project.last_synced_at = timezone.now()
                    project.last_successful_sync_at = timezone.now()
                    project.save(update_fields=["last_synced_at", "last_successful_sync_at", "updated_at"])
                    project.recompute_status()

                integration_repos.append(repo)

        if run_deployment_discovery and integration_repos:
            from apps.github_integration.discovery import GitHubDeploymentDiscoveryEngine
            from apps.projects.classifier import classify_project

            engine = GitHubDeploymentDiscoveryEngine(token, user=integration.user)
            prefetched_map = engine.prefetch_repo_signals(integration_repos, probe_urls=True)
            for repo_obj in integration_repos:
                try:
                    info = engine.analyse_repository(
                        repo_obj,
                        probe_urls=True,
                        prefetched=prefetched_map.get(repo_obj.id),
                    )
                    if repo_obj.project and not repo_obj.project.is_removed_from_inventory:
                        classify_project(
                            repo_obj.project,
                            repo_files=info.get("repo_paths"),
                            readme_text=info.get("readme_text", ""),
                            manifest_text=info.get("manifest_text", ""),
                        )
                except Exception as exc:
                    logger.warning("GitHub deployment discovery error on %s: %s", repo_obj.full_name, exc)

        total_repos += len(repos_data)

    completed_at = timezone.now()
    err_str = "; ".join(errors)

    if errors and total_repos == 0:
        job.status = SyncJobStatus.FAILED
    elif errors:
        job.status = SyncJobStatus.PARTIAL
    else:
        job.status = SyncJobStatus.COMPLETED

    job.items_checked = total_repos
    job.error_message = err_str
    job.completed_at = completed_at
    job.save()

    _upsert_source_status(
        "github",
        "github",
        "GitHub",
        is_connected=True,
        is_healthy=is_healthy,
        sync_state=final_state,
        records_discovered=total_repos,
        records_added=created_count,
        records_updated=updated_count,
        records_skipped=skipped_count,
        mapping_conflicts=mapping_conflicts,
        error_message=err_str,
        last_sync_at=completed_at,
        last_successful_sync_at=completed_at if not errors else None,
        metadata={
            "archived_repos": archived_count,
            "repos_without_local": repos_without_local,
        },
    )

    _broadcast_stats_update()
    _broadcast_sync_event(
        "sync_completed",
        f"GitHub sync {'completed' if not errors else 'finished with warnings'}: "
        f"{total_repos} repositories checked, {created_count} new",
        {"total": total_repos, "created": created_count, "archived": archived_count},
    )

    return {
        "ok": not errors or total_repos > 0,
        "source": "github",
        "sync_state": final_state,
        "records_discovered": total_repos,
        "records_added": created_count,
        "records_updated": updated_count,
        "records_skipped": skipped_count,
        "mapping_conflicts": mapping_conflicts,
        "archived_repos": archived_count,
        "repos_without_local": repos_without_local,
        "error": err_str,
    }


@shared_task(bind=True, max_retries=3, default_retry_delay=120)
def sync_github_repositories(self):
    """Celery wrapper for GitHub repository discovery."""
    result = run_github_discovery_sync(task_id=getattr(self.request, "id", "") or "")
    if not result.get("ok"):
        raise self.retry(exc=RuntimeError(result.get("error", "GitHub sync failed")))
    return result


def _is_celery_broker_available() -> bool:
    """Return True only if the configured Celery broker responds quickly."""
    try:
        from config.celery import app as celery_app
        celery_app.connection().ensure_connection(max_retries=1, timeout=1)
        return True
    except Exception:
        return False


def _resolve_project_for_deployment(dep_data: dict, account, existing_deployment=None):
    """
    Resolve or create the Project associated with a provider deployment.
    Preserves existing mappings first, then links via GitRepository / local source,
    and falls back to creating a Project so deployments are never silently dropped.
    """
    from apps.projects.models import Project, ProjectLocalSource, ProjectType
    from apps.github_integration.models import GitRepository, ProjectRepositoryMapping

    # 1. Preserve existing confirmed/stored project mapping on this deployment
    if existing_deployment and existing_deployment.project_id:
        return existing_deployment.project, False

    github_owner = (dep_data.get("github_repo_owner") or "").strip()
    github_repo_name = (dep_data.get("github_repo_name") or "").strip()
    provider_project_name = (dep_data.get("provider_project_name") or "").strip()
    default_project_type = (
        ProjectType.API if dep_data.get("deployment_type") == "backend" else ProjectType.WEB
    )

    # 2. Match via GitRepository
    repo = None
    if github_owner and github_repo_name:
        repo = (
            GitRepository.objects.filter(
                owner__iexact=github_owner,
                name__iexact=github_repo_name,
                is_active=True,
            )
            .select_related("project")
            .first()
        )
        if repo and repo.project:
            return repo.project, False

        # Check if a local source already tracks this exact GitHub repo
        local_source = (
            ProjectLocalSource.objects.filter(
                github_owner__iexact=github_owner,
                github_repo_name__iexact=github_repo_name,
            )
            .select_related("project")
            .first()
        )
        if local_source and local_source.project:
            project = local_source.project
            if repo and not repo.project_id:
                repo.project = project
                repo.save(update_fields=["project", "updated_at"])
                ProjectRepositoryMapping.objects.update_or_create(
                    project=project,
                    repository=repo,
                    defaults={
                        "match_method": "git_remote_url",
                        "confidence": 1.0,
                        "match_reason": f"Matched {repo.full_name} via local git remote and deployment",
                        "is_confirmed": True,
                        "is_rejected": False,
                        "confirmed_at": timezone.now(),
                    },
                )
            return project, False

    if repo:
        friendly_name = repo.name or provider_project_name or "Untitled Project"
        project = Project.objects.create(
            friendly_name=friendly_name,
            project_type=default_project_type,
            owner=account.user,
        )
        repo.project = project
        repo.save(update_fields=["project", "updated_at"])
        ProjectRepositoryMapping.objects.update_or_create(
            project=project,
            repository=repo,
            defaults={
                "match_method": "git_remote_url",
                "confidence": 1.0,
                "match_reason": f"Auto-linked {repo.full_name} during {account.provider} sync",
                "is_confirmed": True,
                "is_rejected": False,
                "confirmed_at": timezone.now(),
            },
        )
        return project, True

    # 3. Fallback: match by exact project name (including removed-from-inventory) or create a Project
    if provider_project_name:
        existing_project = (
            Project.objects.filter(
                friendly_name__iexact=provider_project_name,
                is_archived=False,
            )
            .order_by("is_removed_from_inventory")
            .first()
        )
        if existing_project:
            return existing_project, False

        project = Project.objects.create(
            friendly_name=provider_project_name,
            project_type=default_project_type,
            owner=account.user,
        )
        return project, True

    return None, False


def run_provider_account_sync(account_id: str, task_id: str = "") -> dict:
    """
    Execute a full sync for a SINGLE provider account synchronously and return
    structured counts and error details. Never exposes stored API tokens.
    """
    from apps.sync.models import SyncJob, SyncJobStatus, SyncEvent
    from apps.deployments.models import ProviderAccount, Deployment, ProjectDeploymentMapping
    import importlib

    try:
        account = ProviderAccount.objects.get(id=account_id, is_active=True)
    except ProviderAccount.DoesNotExist:
        logger.warning("ProviderAccount %s not found or inactive", account_id)
        return {
            "ok": False,
            "status_code": 404,
            "sync_status": "failed",
            "error": "Provider account not found or inactive.",
            "result": {
                "projects_discovered": 0,
                "deployments_discovered": 0,
                "new_records": 0,
                "updated_records": 0,
                "skipped_records": 0,
                "failed_records": 0,
            },
        }

    provider_name = account.provider
    job = _create_sync_job(provider_name, task_id or "")
    job.started_at = timezone.now()
    job.status = SyncJobStatus.RUNNING
    job.save()

    account.sync_status = ProviderAccount.SyncStatus.SYNCING
    account.last_sync_error = ""
    account.save(update_fields=["sync_status", "last_sync_error", "updated_at"])

    PROVIDER_CLASS_MAP = {
        "vercel": "apps.deployments.providers.vercel.VercelProvider",
        "netlify": "apps.deployments.providers.netlify.NetlifyProvider",
        "render": "apps.deployments.providers.render.RenderProvider",
    }

    provider_class_path = PROVIDER_CLASS_MAP.get(provider_name)
    if not provider_class_path:
        err_msg = f"Unknown provider: {provider_name}"
        account.sync_status = ProviderAccount.SyncStatus.FAILED
        account.last_sync_error = err_msg
        account.save(update_fields=["sync_status", "last_sync_error", "updated_at"])
        job.status = SyncJobStatus.FAILED
        job.error_message = err_msg
        job.completed_at = timezone.now()
        job.save()
        return {
            "ok": False,
            "status_code": 400,
            "sync_status": "failed",
            "error": err_msg,
            "result": {
                "projects_discovered": 0,
                "deployments_discovered": 0,
                "new_records": 0,
                "updated_records": 0,
                "skipped_records": 0,
                "failed_records": 0,
            },
        }

    module_path, class_name = provider_class_path.rsplit(".", 1)
    module = importlib.import_module(module_path)
    ProviderClass = getattr(module, class_name)

    token = account.get_api_token()
    if not token:
        err_msg = "No token stored for this account."
        account.status = ProviderAccount.AccountStatus.AUTH_FAILED
        account.sync_status = ProviderAccount.SyncStatus.FAILED
        account.last_error = err_msg
        account.last_sync_error = err_msg
        account.save(
            update_fields=[
                "status", "sync_status", "last_error", "last_sync_error", "updated_at"
            ]
        )
        job.status = SyncJobStatus.FAILED
        job.error_message = err_msg
        job.completed_at = timezone.now()
        job.save()
        return {
            "ok": False,
            "status_code": 401,
            "sync_status": "failed",
            "error": err_msg,
            "result": {
                "projects_discovered": 0,
                "deployments_discovered": 0,
                "new_records": 0,
                "updated_records": 0,
                "skipped_records": 0,
                "failed_records": 0,
            },
        }

    provider_client = ProviderClass(token)
    auth_error_classes = ()
    perm_error_classes = ()
    api_error_classes = ()
    if provider_name == "vercel":
        from apps.deployments.providers.vercel import (
            VercelAuthError,
            VercelPermissionError,
            VercelNotFoundError,
            VercelRateLimitError,
            VercelAPIError,
        )
        auth_error_classes = (VercelAuthError,)
        perm_error_classes = (VercelPermissionError,)
        api_error_classes = (
            VercelPermissionError,
            VercelNotFoundError,
            VercelRateLimitError,
            VercelAPIError,
        )
    elif provider_name == "render":
        from apps.deployments.providers.render import (
            RenderAuthError,
            RenderPermissionError,
            RenderNotFoundError,
            RenderRateLimitError,
            RenderAPIError,
        )
        auth_error_classes = (RenderAuthError,)
        perm_error_classes = (RenderPermissionError,)
        api_error_classes = (
            RenderPermissionError,
            RenderNotFoundError,
            RenderRateLimitError,
            RenderAPIError,
        )
    elif provider_name == "netlify":
        from apps.deployments.providers.netlify import (
            NetlifyAuthError,
            NetlifyPermissionError,
            NetlifyNotFoundError,
            NetlifyRateLimitError,
            NetlifyAPIError,
        )
        auth_error_classes = (NetlifyAuthError,)
        perm_error_classes = (NetlifyPermissionError,)
        api_error_classes = (
            NetlifyPermissionError,
            NetlifyNotFoundError,
            NetlifyRateLimitError,
            NetlifyAPIError,
        )

    source_key = f"provider:{account.id}"
    _upsert_source_status(
        source_key,
        provider_name,
        f"{provider_name.title()} ({account.display_name})",
        provider_account=account,
        is_connected=True,
        is_healthy=account.is_healthy,
        sync_state="syncing",
        error_message="",
    )

    try:
        is_authenticated = provider_client.authenticate()
    except auth_error_classes as exc:
        is_authenticated = False
        auth_err_detail = str(exc)
    except api_error_classes as exc:
        err_msg = str(exc)
        account.sync_status = ProviderAccount.SyncStatus.FAILED
        account.last_sync_error = err_msg
        account.save(update_fields=["sync_status", "last_sync_error", "updated_at"])
        SyncEvent.objects.create(
            job=job,
            event_type="error",
            message=f"{provider_name.title()} [{account.display_name}] API error: {err_msg}",
        )
        job.status = SyncJobStatus.FAILED
        job.error_message = err_msg
        job.completed_at = timezone.now()
        job.save()
        _upsert_source_status(
            source_key,
            provider_name,
            f"{provider_name.title()} ({account.display_name})",
            provider_account=account,
            is_connected=True,
            is_healthy=account.is_healthy,
            sync_state="permission_required" if isinstance(exc, perm_error_classes) else "failed",
            error_message=err_msg,
            last_sync_at=timezone.now(),
        )
        return {
            "ok": False,
            "status_code": getattr(exc, "status_code", None) or 502,
            "sync_status": "failed",
            "error": err_msg,
            "result": {
                "projects_discovered": 0,
                "deployments_discovered": 0,
                "new_records": 0,
                "updated_records": 0,
                "skipped_records": 0,
                "failed_records": 0,
            },
        }
    except Exception as exc:
        err_msg = f"Provider authentication error: {exc}"
        account.sync_status = ProviderAccount.SyncStatus.FAILED
        account.last_sync_error = err_msg
        account.save(update_fields=["sync_status", "last_sync_error", "updated_at"])
        job.status = SyncJobStatus.FAILED
        job.error_message = err_msg
        job.completed_at = timezone.now()
        job.save()
        logger.exception("%s account %s auth check failed: %s", provider_name, account.display_name, exc)
        return {
            "ok": False,
            "status_code": 502,
            "sync_status": "failed",
            "error": err_msg,
            "result": {
                "projects_discovered": 0,
                "deployments_discovered": 0,
                "new_records": 0,
                "updated_records": 0,
                "skipped_records": 0,
                "failed_records": 0,
            },
        }
    else:
        auth_err_detail = (
            f"{provider_name.title()} authentication failed. "
            "Token may be expired. Reconnect in Settings -> Connected Accounts."
        )

    if not is_authenticated:
        account.status = ProviderAccount.AccountStatus.AUTH_FAILED
        account.sync_status = ProviderAccount.SyncStatus.FAILED
        account.last_error = auth_err_detail
        account.last_sync_error = auth_err_detail
        account.retry_count = (account.retry_count or 0) + 1
        account.save()

        SyncEvent.objects.create(
            job=job,
            event_type="error",
            message=(
                f"{provider_name.title()} account '{account.display_name}' "
                "authentication failed. Other accounts are unaffected."
            ),
        )
        job.status = SyncJobStatus.FAILED
        job.error_message = auth_err_detail
        job.completed_at = timezone.now()
        job.save()
        _upsert_source_status(
            source_key,
            provider_name,
            f"{provider_name.title()} ({account.display_name})",
            provider_account=account,
            is_connected=True,
            is_healthy=False,
            sync_state="failed",
            error_message=auth_err_detail,
            last_sync_at=timezone.now(),
        )
        return {
            "ok": False,
            "status_code": 401,
            "sync_status": "failed",
            "error": auth_err_detail,
            "result": {
                "projects_discovered": 0,
                "deployments_discovered": 0,
                "new_records": 0,
                "updated_records": 0,
                "skipped_records": 0,
                "failed_records": 0,
            },
        }

    # Authentication succeeded — update Account Health separately from Sync Status
    account.status = ProviderAccount.AccountStatus.ACTIVE
    account.last_verified_at = timezone.now()
    account.last_error = ""
    account.retry_count = 0
    account.save(update_fields=["status", "last_verified_at", "last_error", "retry_count", "updated_at"])

    # Fetch projects and deployments from provider API
    try:
        warnings = []
        skipped_projects = []
        individual_deployments = []
        if hasattr(provider_client, "fetch_sync_bundle"):
            bundle = provider_client.fetch_sync_bundle(preferred_team_id=account.team_id or "")
            projects_discovered = bundle["projects_discovered"]
            deployments_discovered = bundle["deployments_discovered"]
            deployments_data = bundle["deployments"]
            individual_deployments = bundle.get("individual_deployments", [])
            skipped_projects = bundle["skipped_projects"]
            warnings = bundle["warnings"]

            # Update user & team identity metadata from official provider APIs (never overwriting user label)
            user_info = bundle.get("user") or {}
            if user_info:
                if not account.account_id:
                    account.account_id = str(user_info.get("uid") or user_info.get("id") or "")
                if not account.account_email:
                    account.account_email = str(user_info.get("email") or "")
                if not account.account_name:
                    account.account_name = str(
                        user_info.get("name") or user_info.get("full_name") or user_info.get("username") or ""
                    )

            teams_info = bundle.get("teams") or bundle.get("accounts") or []
            if teams_info and isinstance(teams_info, list):
                t0 = teams_info[0] or {}
                if not account.team_id and t0.get("id"):
                    account.team_id = str(t0.get("id") or "")
                if not account.team_name:
                    account.team_name = str(t0.get("name") or t0.get("slug") or "")

            owners_info = bundle.get("owners") or []
            if owners_info and isinstance(owners_info, list):
                o0 = owners_info[0] or {}
                if not account.account_id and o0.get("id"):
                    account.account_id = str(o0.get("id") or "")
                if not account.account_email and o0.get("email"):
                    account.account_email = str(o0.get("email") or "")
                if not account.account_name and o0.get("name"):
                    account.account_name = str(o0.get("name") or "")
                oid = str(o0.get("id") or "")
                if (oid.startswith("tea-") or o0.get("type") == "team") and not account.team_id:
                    account.team_id = oid
                    account.team_name = str(o0.get("name") or account.team_name or "")

            account.save(
                update_fields=[
                    "account_id",
                    "account_email",
                    "account_name",
                    "team_id",
                    "team_name",
                    "updated_at",
                ]
            )
        else:
            deployments_data = provider_client.sync()
            projects_discovered = len(deployments_data)
            deployments_discovered = len(deployments_data)

    except auth_error_classes as exc:
        err_msg = str(exc)
        account.status = ProviderAccount.AccountStatus.AUTH_FAILED
        account.sync_status = ProviderAccount.SyncStatus.FAILED
        account.last_error = err_msg
        account.last_sync_error = err_msg
        account.retry_count = (account.retry_count or 0) + 1
        account.save()
        SyncEvent.objects.create(job=job, event_type="error", message=err_msg)
        job.status = SyncJobStatus.FAILED
        job.error_message = err_msg
        job.completed_at = timezone.now()
        job.save()
        _upsert_source_status(
            source_key,
            provider_name,
            f"{provider_name.title()} ({account.display_name})",
            provider_account=account,
            is_connected=True,
            is_healthy=False,
            sync_state="failed",
            error_message=err_msg,
            last_sync_at=timezone.now(),
        )
        return {
            "ok": False,
            "status_code": 401,
            "sync_status": "failed",
            "error": err_msg,
            "result": {
                "projects_discovered": 0,
                "deployments_discovered": 0,
                "new_records": 0,
                "updated_records": 0,
                "skipped_records": 0,
                "failed_records": 0,
            },
        }
    except api_error_classes as exc:
        err_msg = str(exc)
        account.sync_status = ProviderAccount.SyncStatus.FAILED
        account.last_sync_error = err_msg
        account.save(update_fields=["sync_status", "last_sync_error", "updated_at"])
        SyncEvent.objects.create(job=job, event_type="error", message=err_msg)
        job.status = SyncJobStatus.FAILED
        job.error_message = err_msg
        job.completed_at = timezone.now()
        job.save()
        _upsert_source_status(
            source_key,
            provider_name,
            f"{provider_name.title()} ({account.display_name})",
            provider_account=account,
            is_connected=True,
            is_healthy=True,
            sync_state="permission_required" if isinstance(exc, perm_error_classes) else "failed",
            error_message=err_msg,
            last_sync_at=timezone.now(),
        )
        return {
            "ok": False,
            "status_code": getattr(exc, "status_code", None) or 502,
            "sync_status": "failed",
            "error": err_msg,
            "result": {
                "projects_discovered": 0,
                "deployments_discovered": 0,
                "new_records": 0,
                "updated_records": 0,
                "skipped_records": 0,
                "failed_records": 0,
            },
        }
    except Exception as exc:
        err_msg = str(exc)
        account.sync_status = ProviderAccount.SyncStatus.FAILED
        account.last_sync_error = err_msg
        account.save(update_fields=["sync_status", "last_sync_error", "updated_at"])
        SyncEvent.objects.create(job=job, event_type="error", message=err_msg)
        job.status = SyncJobStatus.FAILED
        job.error_message = err_msg
        job.completed_at = timezone.now()
        job.save()
        logger.exception("%s account %s sync fetch failed: %s", provider_name, account.display_name, exc)
        return {
            "ok": False,
            "status_code": 502,
            "sync_status": "failed",
            "error": err_msg,
            "result": {
                "projects_discovered": 0,
                "deployments_discovered": 0,
                "new_records": 0,
                "updated_records": 0,
                "skipped_records": 0,
                "failed_records": 0,
            },
        }

    # Persist discovered deployments cleanly without duplicates
    created_count = 0
    updated_count = 0
    skipped_count = len(skipped_projects)
    failed_count = 0
    record_errors = list(warnings)

    for dep_data in deployments_data:
        provider_project_id = (dep_data.get("provider_project_id") or "").strip()
        if not provider_project_id:
            skipped_count += 1
            continue

        try:
            with transaction.atomic():
                existing_dep = (
                    Deployment.objects.filter(
                        provider=provider_name,
                        provider_project_id=provider_project_id,
                    )
                    .select_related("project")
                    .first()
                )

                project, _ = _resolve_project_for_deployment(
                    dep_data,
                    account,
                    existing_deployment=existing_dep,
                )

                if not project:
                    skipped_count += 1
                    continue

                # Preserve existing provider_deployment_id / production_url if new payload omits them
                deployment_id = dep_data.get("provider_deployment_id") or (
                    existing_dep.provider_deployment_id if existing_dep else ""
                )
                production_url = dep_data.get("production_url") or (
                    existing_dep.production_url if existing_dep else ""
                )
                production_domain = dep_data.get("production_domain") or (
                    existing_dep.production_domain if existing_dep else ""
                )
                deployment_type = dep_data.get("deployment_type") or (
                    existing_dep.deployment_type if existing_dep else "frontend"
                )

                deployment, created = Deployment.objects.update_or_create(
                    provider=provider_name,
                    provider_project_id=provider_project_id,
                    defaults={
                        "project": project,
                        "provider_account": account,
                        "provider_account_email": account.account_email,
                        "provider_account_name": account.account_name,
                        "provider_project_name": dep_data.get("provider_project_name", ""),
                        "provider_deployment_id": deployment_id,
                        "deployment_type": deployment_type,
                        "resource_type": dep_data.get("resource_type", ""),
                        "team_id": dep_data.get("team_id", ""),
                        "team_name": dep_data.get("team_name", ""),
                        "production_url": production_url,
                        "production_domain": production_domain,
                        "status": dep_data.get("status", "unknown"),
                        "deployed_at": dep_data.get("deployed_at"),
                        "commit_sha": (dep_data.get("commit_sha") or "")[:40],
                        "commit_message": (dep_data.get("commit_message") or "")[:512],
                        "github_repo_owner": dep_data.get("github_repo_owner", ""),
                        "github_repo_name": dep_data.get("github_repo_name", ""),
                        "github_repo_url": dep_data.get("github_repo_url", ""),
                        "is_active": True,
                    },
                )

                match_method = (
                    ProjectDeploymentMapping.MatchMethod.GITHUB_REPO_LINK
                    if (dep_data.get("github_repo_owner") and dep_data.get("github_repo_name"))
                    else ProjectDeploymentMapping.MatchMethod.NAME_SIMILARITY
                )
                existing_mapping = ProjectDeploymentMapping.objects.filter(
                    project=project,
                    deployment=deployment,
                ).first()
                if existing_mapping:
                    # Preserve user's confirmed/manual mapping decisions
                    if not existing_mapping.is_rejected and existing_mapping.match_method != ProjectDeploymentMapping.MatchMethod.MANUAL:
                        existing_mapping.confidence = max(existing_mapping.confidence, 1.0 if match_method == ProjectDeploymentMapping.MatchMethod.GITHUB_REPO_LINK else 0.9)
                        existing_mapping.save(update_fields=["confidence", "updated_at"])
                else:
                    ProjectDeploymentMapping.objects.create(
                        project=project,
                        deployment=deployment,
                        match_method=match_method,
                        confidence=1.0 if match_method == ProjectDeploymentMapping.MatchMethod.GITHUB_REPO_LINK else 0.9,
                        match_reason=f"Synced {provider_name} project '{deployment.provider_project_name}'",
                        is_confirmed=True,
                        confirmed_at=timezone.now(),
                    )

                now_ts = timezone.now()
                project.recompute_status()
                project.last_synced_at = now_ts
                project.last_successful_sync_at = now_ts
                project.sync_error = ""
                project.save(update_fields=["last_synced_at", "last_successful_sync_at", "sync_error", "updated_at"])

                if created:
                    created_count += 1
                    job.items_created += 1
                    SyncEvent.objects.create(
                        job=job,
                        event_type="deployment_discovered",
                        message=(
                            f"Deployment: {dep_data['provider_project_name']} "
                            f"on {provider_name} [{account.display_name}]"
                        ),
                        project_name=project.friendly_name,
                        project_id=project.id,
                        metadata={
                            "provider": provider_name,
                            "provider_project_id": provider_project_id,
                            "provider_deployment_id": deployment_id,
                            "account_email": account.account_email,
                            "production_url": production_url,
                        },
                    )
                    _broadcast_sync_event(
                        "deployment_discovered",
                        f"New deployment: {dep_data['provider_project_name']} ({account.display_name})",
                    )
                else:
                    updated_count += 1
                    job.items_updated += 1

        except Exception as exc:
            failed_count += 1
            job.items_failed += 1
            proj_label = dep_data.get("provider_project_name") or provider_project_id
            err_detail = f"Failed saving '{proj_label}': {exc}"
            record_errors.append(err_detail)
            logger.exception("Failed persisting deployment %s for %s: %s", proj_label, account.display_name, exc)

    # Persist individual deployment records linked to their parent provider project/service
    if individual_deployments:
        from apps.deployments.models import DeploymentRecord
        deployments_by_proj_id = {
            d.provider_project_id: d
            for d in Deployment.objects.filter(provider=provider_name, provider_account=account)
        }
        for rec in individual_deployments:
            ext_dep_id = (rec.get("external_deployment_id") or "").strip()
            ext_proj_id = (rec.get("external_project_id") or "").strip()
            parent_dep = deployments_by_proj_id.get(ext_proj_id)
            if not ext_dep_id or not parent_dep:
                continue
            try:
                DeploymentRecord.objects.update_or_create(
                    provider=provider_name,
                    external_deployment_id=ext_dep_id,
                    defaults={
                        "deployment": parent_dep,
                        "provider_account": account,
                        "external_project_id": ext_proj_id,
                        "target": rec.get("target", ""),
                        "status": rec.get("status", "unknown"),
                        "deployment_url": rec.get("deployment_url", ""),
                        "commit_sha": (rec.get("commit_sha") or "")[:40],
                        "commit_message": (rec.get("commit_message") or "")[:512],
                        "deployed_at": rec.get("deployed_at"),
                    },
                )
            except Exception as exc:
                logger.warning("Failed persisting individual deployment record %s: %s", ext_dep_id, exc)

    summary = {
        "projects_discovered": projects_discovered,
        "deployments_discovered": deployments_discovered,
        "new_records": created_count,
        "updated_records": updated_count,
        "skipped_records": skipped_count,
        "failed_records": failed_count,
    }

    if failed_count > 0 and (created_count + updated_count) == 0:
        final_sync_status = ProviderAccount.SyncStatus.FAILED
        job_status = SyncJobStatus.FAILED
    elif failed_count > 0 or warnings:
        final_sync_status = ProviderAccount.SyncStatus.PARTIAL
        job_status = SyncJobStatus.PARTIAL
    else:
        final_sync_status = ProviderAccount.SyncStatus.SUCCESS
        job_status = SyncJobStatus.COMPLETED

    now = timezone.now()
    account.sync_status = final_sync_status
    account.last_sync_at = now
    if final_sync_status in (ProviderAccount.SyncStatus.SUCCESS, ProviderAccount.SyncStatus.PARTIAL):
        account.last_successful_sync_at = now
    account.last_sync_projects_count = projects_discovered
    account.last_sync_deployments_count = deployments_discovered
    account.last_sync_summary = summary
    account.last_sync_error = "; ".join(record_errors)[:1000] if record_errors else ""
    account.save()

    job.items_checked = deployments_discovered if deployments_discovered else projects_discovered
    job.status = job_status
    job.error_message = account.last_sync_error
    job.completed_at = now
    job.save()

    source_sync_state = (
        "failed" if final_sync_status == ProviderAccount.SyncStatus.FAILED else "synced"
    )
    _upsert_source_status(
        source_key,
        provider_name,
        f"{provider_name.title()} ({account.display_name})",
        provider_account=account,
        is_connected=True,
        is_healthy=account.is_healthy,
        sync_state=source_sync_state,
        records_discovered=projects_discovered,
        records_added=created_count,
        records_updated=updated_count,
        records_skipped=skipped_count,
        mapping_conflicts=0,
        error_message=account.last_sync_error,
        last_sync_at=now,
        last_successful_sync_at=account.last_successful_sync_at,
        metadata={
            "projects_discovered": projects_discovered,
            "deployments_discovered": deployments_discovered,
            "warnings": warnings,
        },
    )

    _broadcast_stats_update()
    _broadcast_sync_event(
        "sync_completed",
        f"{provider_name.title()} [{account.display_name}] sync {final_sync_status} — "
        f"{projects_discovered} projects, {deployments_discovered} deployments, "
        f"{created_count} new, {updated_count} updated",
        summary,
    )

    return {
        "ok": final_sync_status != ProviderAccount.SyncStatus.FAILED,
        "status_code": 200 if final_sync_status != ProviderAccount.SyncStatus.FAILED else 500,
        "sync_status": final_sync_status,
        "error": account.last_sync_error,
        "warnings": warnings,
        "result": summary,
    }


@shared_task(bind=True, max_retries=3, default_retry_delay=120)
def sync_provider_account(self, account_id: str):
    """
    Celery task wrapper for syncing a SINGLE provider account.
    """
    return run_provider_account_sync(account_id, task_id=getattr(self.request, "id", "") or "")


@shared_task(bind=True, max_retries=3, default_retry_delay=120)
def sync_single_provider(self, provider_name: str):
    """
    Sync ALL active accounts for a given provider.
    Each account is synced independently — a failure in one does not
    block the others.
    """
    from apps.deployments.models import ProviderAccount

    accounts = ProviderAccount.objects.filter(
        provider=provider_name, is_active=True
    )

    if not accounts.exists():
        # Fall back to legacy ProviderCredential if no ProviderAccount exists
        from apps.deployments.models import ProviderCredential
        creds = ProviderCredential.objects.filter(
            provider=provider_name, is_active=True
        )
        for cred in creds:
            _sync_legacy_credential(cred, provider_name)
        return

    use_celery = _is_celery_broker_available()
    for account in accounts:
        if use_celery:
            sync_provider_account.delay(str(account.id))
        else:
            run_provider_account_sync(str(account.id))


def _sync_legacy_credential(credential, provider_name: str):
    """
    Compatibility shim: sync using a legacy ProviderCredential.
    Creates a ProviderAccount on the fly.
    """
    from apps.deployments.models import ProviderAccount
    from apps.deployments.views import _fetch_account_identity

    token = credential.get_api_token()
    if not token:
        return

    identity = _fetch_account_identity(provider_name, token)
    account, _ = ProviderAccount.objects.update_or_create(
        user=credential.user,
        provider=provider_name,
        account_id=identity.get("account_id") or f"legacy_{provider_name}_{credential.user_id}",
        defaults={
            "account_email": identity.get("account_email", ""),
            "account_name": identity.get("account_name", ""),
            "status": ProviderAccount.AccountStatus.ACTIVE,
            "is_active": True,
        },
    )
    account.set_api_token(token)
    account.save()
    if _is_celery_broker_available():
        sync_provider_account.delay(str(account.id))
    else:
        run_provider_account_sync(str(account.id))


def _find_project_for_deployment(dep_data: dict):
    """
    Find the project that corresponds to a deployment.
    Uses GitHub repo connection as primary signal.
    """
    from apps.github_integration.models import GitRepository

    github_owner = dep_data.get("github_repo_owner")
    github_repo_name = dep_data.get("github_repo_name")

    if github_owner and github_repo_name:
        try:
            repo = GitRepository.objects.get(
                owner__iexact=github_owner,
                name__iexact=github_repo_name,
                is_active=True,
            )
            if repo.project:
                return repo.project
        except GitRepository.DoesNotExist:
            pass
        except GitRepository.MultipleObjectsReturned:
            pass

    return None


@shared_task(bind=True, max_retries=2, default_retry_delay=300)
def sync_all_deployment_providers(self):
    """Sync ALL active provider accounts across all providers."""
    from apps.deployments.models import ProviderAccount

    use_celery = _is_celery_broker_available()
    accounts = ProviderAccount.objects.filter(is_active=True)
    for account in accounts:
        if use_celery:
            sync_provider_account.delay(str(account.id))
        else:
            run_provider_account_sync(str(account.id))

    # Also handle any remaining legacy credentials not yet migrated
    from apps.deployments.models import ProviderCredential
    legacy = ProviderCredential.objects.filter(is_active=True)
    for cred in legacy:
        # Only sync if no ProviderAccount exists for this provider+user
        has_account = ProviderAccount.objects.filter(
            user=cred.user, provider=cred.provider, is_active=True
        ).exists()
        if not has_account:
            _sync_legacy_credential(cred, cred.provider)


@shared_task(bind=True, max_retries=2, default_retry_delay=600)
def full_reconciliation(self):
    """
    Full reconciliation: unified multi-source discovery across local, GitHub,
    and all connected deployment providers.
    """
    logger.info("Starting full reconciliation")
    return run_global_discovery_and_analysis(run_agent_analysis=False)


def calculate_inventory_metrics() -> dict:
    """
    Calculate unified deduplicated inventory metrics directly from Project,
    GitRepository, GitHubDeploymentDiscovery, Deployment, DeploymentRecord, and AgentTask.
    Excludes projects removed from inventory from active inventory counts.
    """
    from django.db.models import Q
    from apps.projects.models import Project, ProjectStatus, ProjectLocalSource
    from apps.github_integration.models import (
        DeploymentDiscoveryStatus,
        GitHubDeploymentDiscovery,
        GitRepository,
    )
    from apps.deployments.models import Deployment, DeploymentRecord

    base_qs = Project.objects.filter(is_archived=False, is_removed_from_inventory=False)
    all_qs = Project.objects.filter(is_removed_from_inventory=False)

    desktop_ids = set(
        ProjectLocalSource.objects.filter(location_source="desktop", is_accessible=True)
        .values_list("project_id", flat=True)
    )
    e_drive_ids = set(
        ProjectLocalSource.objects.filter(location_source="e_drive", is_accessible=True)
        .values_list("project_id", flat=True)
    )

    fully_deployed_count = base_qs.filter(
        status__in=[ProjectStatus.FULLY_DEPLOYED, ProjectStatus.GITHUB_DEPLOYED, ProjectStatus.DEPLOYED_ONLY]
    ).count()
    partially_deployed_count = base_qs.filter(status=ProjectStatus.PARTIALLY_DEPLOYED).count()
    not_deployed_count = base_qs.filter(
        status__in=[ProjectStatus.LOCAL_ONLY, ProjectStatus.GITHUB_ONLY, ProjectStatus.LOCAL_NOT_FOUND]
    ).count()
    cancelled_excluded_count = (
        base_qs.filter(
            Q(is_automation_excluded=True)
            | Q(agent_tasks__is_excluded=True)
            | Q(agent_tasks__status="cancelled")
        )
        .distinct()
        .count()
    )

    active_repo_qs = GitRepository.objects.filter(is_active=True).filter(
        Q(project__isnull=True) | Q(project__is_removed_from_inventory=False)
    )
    unconnected_count = (
        GitHubDeploymentDiscovery.objects.filter(connection_required=True)
        .filter(Q(repository__project__isnull=True) | Q(repository__project__is_removed_from_inventory=False))
        .count()
    )

    live_statuses = ["ready", "active", "live"]

    from collections import Counter
    from apps.projects.serializers import extract_project_technologies

    tech_counts: Counter = Counter()
    for proj in base_qs.prefetch_related("local_sources", "github_repositories", "agent_tasks"):
        for tech in extract_project_technologies(proj):
            tech_counts[tech] += 1
    technology_distribution = [
        {"name": name, "count": count}
        for name, count in tech_counts.most_common(12)
    ]
    failed_deployments_count = (
        base_qs.filter(
            Q(agent_tasks__status="failed", agent_tasks__is_excluded=False)
            | Q(github_repositories__deployment_discovery_status=DeploymentDiscoveryStatus.DEPLOYMENT_FAILED)
        )
        .distinct()
        .count()
    )

    return {
        "total": base_qs.count(),
        "local_only": base_qs.filter(status=ProjectStatus.LOCAL_ONLY).count(),
        "github_only": base_qs.filter(status=ProjectStatus.GITHUB_ONLY).count(),
        "github_deployed": base_qs.filter(
            status__in=[ProjectStatus.GITHUB_DEPLOYED, ProjectStatus.FULLY_DEPLOYED]
        ).count(),
        "deployed_only": base_qs.filter(status=ProjectStatus.DEPLOYED_ONLY).count(),
        "needs_review": base_qs.filter(status=ProjectStatus.NEEDS_REVIEW).count(),
        "local_not_found": base_qs.filter(status=ProjectStatus.LOCAL_NOT_FOUND).count(),
        "partially_deployed": partially_deployed_count,
        "fully_deployed": base_qs.filter(status=ProjectStatus.FULLY_DEPLOYED).count(),
        "archived": all_qs.filter(is_archived=True).count(),
        "cancelled_excluded": cancelled_excluded_count,
        "local_projects": base_qs.filter(local_sources__isnull=False).distinct().count(),
        "missing_local_projects": base_qs.filter(status=ProjectStatus.LOCAL_NOT_FOUND).count(),
        "desktop_projects": base_qs.filter(id__in=desktop_ids).count(),
        "e_drive_projects": base_qs.filter(id__in=e_drive_ids).count(),
        "github_repositories": active_repo_qs.count(),
        "github_archived_repositories": active_repo_qs.filter(is_archived=True).count(),
        "vercel_projects": Deployment.objects.filter(provider="vercel", is_active=True).count(),
        "vercel_deployments": Deployment.objects.filter(
            provider="vercel", is_active=True, status__in=live_statuses
        ).count(),
        "vercel_deployment_records": DeploymentRecord.objects.filter(provider="vercel").count(),
        "render_services": Deployment.objects.filter(provider="render", is_active=True).count(),
        "render_deployments": Deployment.objects.filter(
            provider="render", is_active=True, status__in=live_statuses
        ).count(),
        "render_deployment_records": DeploymentRecord.objects.filter(provider="render").count(),
        "netlify_sites": Deployment.objects.filter(provider="netlify", is_active=True).count(),
        "netlify_deployments": Deployment.objects.filter(
            provider="netlify", is_active=True, status__in=live_statuses
        ).count(),
        "netlify_deployment_records": DeploymentRecord.objects.filter(provider="netlify").count(),
        "other_provider_resources": Deployment.objects.filter(provider="other", is_active=True).count(),
        "fully_deployed_projects": fully_deployed_count,
        "partially_deployed_projects": partially_deployed_count,
        "not_deployed_projects": not_deployed_count,
        # Part B metrics
        "technical_projects": base_qs.filter(is_technical=True).count(),
        "non_technical_projects": base_qs.filter(is_technical=False)
        .exclude(technical_classification="college_assignment")
        .count(),
        "college_assignments": base_qs.filter(technical_classification="college_assignment").count(),
        "needs_classification_review": base_qs.filter(technical_classification="needs_review").count(),
        "removed_projects": Project.objects.filter(is_removed_from_inventory=True).count(),
        # Part A GitHub Deployment Discovery metrics
        "github_repos_analysed": active_repo_qs.filter(last_discovery_at__isnull=False).count(),
        "github_deployments_verified": active_repo_qs.filter(
            deployment_discovery_status=DeploymentDiscoveryStatus.DEPLOYMENT_VERIFIED
        ).count(),
        "github_deployments_unverified": active_repo_qs.filter(
            deployment_discovery_status=DeploymentDiscoveryStatus.DEPLOYMENT_DETECTED_UNVERIFIED
        ).count(),
        "github_possibly_deployed": active_repo_qs.filter(
            deployment_discovery_status=DeploymentDiscoveryStatus.POSSIBLY_DEPLOYED
        ).count(),
        "github_account_connection_required": active_repo_qs.filter(
            deployment_discovery_status=DeploymentDiscoveryStatus.ACCOUNT_CONNECTION_REQUIRED
        ).count(),
        "github_deployments_failed": active_repo_qs.filter(
            deployment_discovery_status=DeploymentDiscoveryStatus.DEPLOYMENT_FAILED
        ).count(),
        "github_discovery_needs_review": active_repo_qs.filter(
            deployment_discovery_status=DeploymentDiscoveryStatus.NEEDS_REVIEW
        ).count(),
        "unconnected_accounts_detected": unconnected_count,
        "failed_deployments": failed_deployments_count,
        "technology_distribution": technology_distribution,
    }


def run_github_deployment_discovery_analysis() -> dict:
    """
    Analyse every accessible GitHub repository for deployment signals and classify linked projects
    after all connected provider accounts have synced their deployment inventories.
    """
    from apps.github_integration.models import GitHubUserIntegration, GitRepository
    from apps.github_integration.discovery import GitHubDeploymentDiscoveryEngine
    from apps.projects.classifier import classify_project
    from apps.projects.models import Project

    integrations = GitHubUserIntegration.objects.filter(is_active=True)
    analysed_repos = 0
    errors: list[str] = []

    for integration in integrations:
        token = integration.get_access_token()
        if not token:
            continue
        engine = GitHubDeploymentDiscoveryEngine(token, user=integration.user)
        repos_list = list(
            GitRepository.objects.filter(is_active=True).select_related("project")
        )
        prefetched_map = engine.prefetch_repo_signals(repos_list, probe_urls=True)
        for repo in repos_list:
            try:
                info = engine.analyse_repository(
                    repo,
                    probe_urls=True,
                    prefetched=prefetched_map.get(repo.id),
                )
                analysed_repos += 1
                if repo.project and not repo.project.is_removed_from_inventory:
                    classify_project(
                        repo.project,
                        repo_files=info.get("repo_paths"),
                        readme_text=info.get("readme_text", ""),
                        manifest_text=info.get("manifest_text", ""),
                    )
            except Exception as exc:
                errors.append(f"{repo.full_name}: {exc}")

    # Also classify non-removed projects without active GitHub repos (local-only / provider-only)
    for project in (
        Project.objects.filter(is_removed_from_inventory=False)
        .filter(github_repositories__isnull=True)
        .prefetch_related("local_sources", "deployments")
    ):
        try:
            classify_project(project)
        except Exception as exc:
            logger.warning("Classification error for project %s: %s", project.friendly_name, exc)

    return {
        "ok": True,
        "source": "github_deployment_discovery",
        "repositories_analysed": analysed_repos,
        "errors": errors[:10],
    }


def run_global_discovery_and_analysis(user_id=None, run_agent_analysis: bool = True) -> dict:
    """
    Unified Global Discovery & Analyse All Projects pipeline:
      1. Scan configured local directories
      2. Fetch GitHub repositories
      3. Fetch Vercel projects & deployments
      4. Fetch Render services & deployments
      5. Fetch Netlify sites & deployments
      6. Fetch other supported connected providers
      7-12. Normalize, match, detect duplicates/conflicts, create missing projects, detect missing paths
      13. Optionally analyze non-excluded projects & recompute deduplicated project counts
      14. Broadcast dashboard update and return per-source report
    Each source/account runs independently so one failure never stops the others.
    """
    from django.contrib.auth.models import User
    from django.db.models import Q
    from apps.sync.models import SyncJobStatus, SyncEvent
    from apps.projects.models import Project
    from apps.deployments.models import ProviderAccount
    from apps.agent.models import AgentTaskStatus
    from apps.agent.analyzer import ProjectAnalyzer

    job = _create_sync_job("global_discovery", "")
    job.started_at = timezone.now()
    job.status = SyncJobStatus.RUNNING
    job.save()

    source_results = []
    failed_sources = []

    # 1. Local filesystem discovery
    local_res = run_local_discovery_sync()
    source_results.append(local_res)
    if not local_res.get("ok"):
        failed_sources.append({"source": "local", "error": local_res.get("error", "")})

    # 2. GitHub repositories discovery (defer per-repo deployment analysis until providers sync)
    gh_res = run_github_discovery_sync(run_deployment_discovery=False)
    source_results.append(gh_res)
    if not gh_res.get("ok"):
        failed_sources.append({"source": "github", "error": gh_res.get("error", "")})

    # 3-6. Deployment providers (Vercel -> Render -> Netlify -> Other), each account independent
    for provider_key in ("vercel", "render", "netlify", "other"):
        accounts = ProviderAccount.objects.filter(provider=provider_key, is_active=True)
        for account in accounts:
            try:
                outcome = run_provider_account_sync(str(account.id))
                entry = {
                    "ok": outcome.get("ok", False),
                    "source": provider_key,
                    "account_id": str(account.id),
                    "account_name": account.display_name,
                    "account_email": account.account_email,
                    "sync_state": outcome.get("sync_status", "failed"),
                    "result": outcome.get("result", {}),
                    "warnings": outcome.get("warnings", []),
                    "error": outcome.get("error", ""),
                }
            except Exception as exc:
                entry = {
                    "ok": False,
                    "source": provider_key,
                    "account_id": str(account.id),
                    "account_name": account.display_name,
                    "account_email": account.account_email,
                    "sync_state": "failed",
                    "result": {},
                    "warnings": [],
                    "error": str(exc),
                }
            source_results.append(entry)
            if not entry["ok"]:
                failed_sources.append(
                    {
                        "source": f"{provider_key}:{account.display_name}",
                        "error": entry["error"],
                    }
                )

    # 7-12. Automatic GitHub deployment discovery + technical classification + status recomputation
    gh_disc_res = run_github_deployment_discovery_analysis()
    source_results.append(gh_disc_res)

    for project in Project.objects.filter(is_removed_from_inventory=False).prefetch_related(
        "local_sources", "github_repositories", "deployments", "repository_mappings", "deployment_mappings"
    ).all():
        project.recompute_status()

    # 13. Safe AI architecture analysis for non-archived, non-removed, non-excluded projects
    analyzed_count = 0
    excluded_skipped = 0
    if run_agent_analysis:
        owner_user = User.objects.filter(id=user_id).first() if user_id else User.objects.filter(is_active=True).first()
        excluded_project_ids = set(
            Project.objects.filter(
                Q(is_automation_excluded=True)
                | Q(is_removed_from_inventory=True)
                | Q(agent_tasks__is_excluded=True)
                | Q(agent_tasks__status=AgentTaskStatus.CANCELLED)
            ).values_list("id", flat=True)
        )
        excluded_skipped = len(excluded_project_ids)
        eligible_projects = (
            Project.objects.filter(is_archived=False, is_removed_from_inventory=False)
            .exclude(id__in=excluded_project_ids)
            .prefetch_related("local_sources", "github_repositories", "deployments")
        )
        for project in eligible_projects:
            if project.local_sources.exists() or project.agent_tasks.exists():
                try:
                    ProjectAnalyzer(project, owner_user).run_full_analysis()
                    project.recompute_status()
                    analyzed_count += 1
                except Exception as exc:
                    logger.warning("Global analysis skipped error on '%s': %s", project.friendly_name, exc)

    metrics = calculate_inventory_metrics()
    completed_at = timezone.now()

    if failed_sources and len(failed_sources) == len(source_results):
        job.status = SyncJobStatus.FAILED
    elif failed_sources:
        job.status = SyncJobStatus.PARTIAL
    else:
        job.status = SyncJobStatus.COMPLETED

    job.items_checked = metrics["total"]
    job.items_failed = len(failed_sources)
    job.error_message = "; ".join(f"{f['source']}: {f['error']}" for f in failed_sources)[:1000]
    job.completed_at = completed_at
    job.save()

    SyncEvent.objects.create(
        job=job,
        event_type="info",
        message=(
            f"Global discovery complete: {metrics['total']} unique projects "
            f"({len(source_results) - len(failed_sources)}/{len(source_results)} sources succeeded)"
        ),
        metadata={"metrics": metrics, "failed_sources": failed_sources},
    )

    _broadcast_stats_update()
    _broadcast_sync_event(
        "sync_completed",
        f"Global discovery complete — {metrics['total']} unique projects tracked",
        metrics,
    )

    return {
        "ok": len(failed_sources) < len(source_results) or len(source_results) == 0,
        "status": job.status,
        "metrics": metrics,
        "sources": source_results,
        "failed_sources": failed_sources,
        "analyzed_projects": analyzed_count,
        "excluded_projects_preserved": excluded_skipped,
    }


@shared_task(bind=True)
def sync_single_project(self, project_id: str):
    """
    Sync a single project on demand.
    Re-scans its local path, refreshes GitHub data, and recomputes status.
    """
    from apps.projects.models import Project, ProjectLocalSource
    from apps.github_integration.models import GitRepository
    from apps.github_integration.matching import match_project_to_repositories, auto_apply_mappings
    from apps.scanner.scanner import LocalProjectScanner, DEFAULT_IGNORED_DIRS

    try:
        project = Project.objects.prefetch_related(
            "local_sources", "github_repositories", "deployments"
        ).get(id=project_id)
    except Project.DoesNotExist:
        logger.error(f"Project {project_id} not found")
        return

    # 1. Re-scan the project's local path
    for source in project.local_sources.filter(is_accessible=True):
        try:
            scanner = LocalProjectScanner(
                [source.local_path], DEFAULT_IGNORED_DIRS, max_depth=0
            )
            results = scanner.scan_all()
            if results:
                scanned = results[0]
                source.has_git = scanned.has_git
                source.git_remote_url = scanned.git_remote_url
                source.git_branch = scanned.git_branch
                source.git_head_commit = scanned.git_head_commit
                source.is_github_remote = scanned.is_github_remote
                source.github_owner = scanned.github_owner
                source.github_repo_name = scanned.github_repo_name
                source.detected_frameworks = scanned.detected_frameworks
                source.detected_languages = scanned.detected_languages
                source.is_accessible = True
                source.last_scanned_at = timezone.now()
                source.save()
            else:
                # Path no longer exists
                source.is_accessible = False
                source.save(update_fields=["is_accessible", "updated_at"])
        except Exception as e:
            logger.warning(f"Could not re-scan {source.local_path}: {e}")

    # 2. Targeted GitHub matching — only for this project's repos
    all_repositories = list(GitRepository.objects.filter(is_active=True))
    if all_repositories:
        candidates = match_project_to_repositories(project, all_repositories)
        if candidates:
            auto_apply_mappings(project, candidates)

    # 3. Recompute status based on updated data
    project.refresh_from_db()
    project.recompute_status()
    project.last_synced_at = timezone.now()
    project.last_successful_sync_at = timezone.now()
    project.save(update_fields=["last_synced_at", "last_successful_sync_at"])

    _broadcast_stats_update()
    logger.info(f"Single project sync complete: {project.friendly_name}")


@shared_task
def cleanup_old_sync_events():
    """Remove sync events older than 30 days to prevent unbounded growth."""
    from apps.sync.models import SyncEvent, SyncJob

    cutoff = timezone.now() - timedelta(days=30)
    deleted_events, _ = SyncEvent.objects.filter(created_at__lt=cutoff).delete()
    deleted_jobs, _ = SyncJob.objects.filter(created_at__lt=cutoff).delete()
    logger.info(f"Cleanup: deleted {deleted_events} events, {deleted_jobs} jobs older than 30 days")


@shared_task
def process_github_webhook(webhook_event_id: str):
    """
    Process a queued GitHub webhook event.
    Triggers targeted sync for the affected repository/project.
    """
    from apps.sync.models import WebhookEvent
    from apps.projects.models import Project
    from apps.github_integration.models import GitRepository

    try:
        event = WebhookEvent.objects.get(id=webhook_event_id)
        payload = event.payload

        repo_info = payload.get("repository", {})
        full_name = repo_info.get("full_name")

        if full_name:
            try:
                repo = GitRepository.objects.get(full_name=full_name)
                if repo.project:
                    sync_single_project.delay(str(repo.project.id))
            except GitRepository.DoesNotExist:
                # New repository — trigger full GitHub sync
                sync_github_repositories.delay()

        event.processed = True
        event.save()

    except WebhookEvent.DoesNotExist:
        logger.error(f"WebhookEvent {webhook_event_id} not found")
    except Exception as exc:
        logger.exception(f"Failed to process GitHub webhook {webhook_event_id}: {exc}")
        try:
            event.processing_error = str(exc)
            event.save()
        except Exception:
            pass
