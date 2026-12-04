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


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def run_local_scanner(self, location: str = None):
    """
    Scan configured local directories for projects.
    If `location` is given, scan only that path.
    Creates/updates ProjectLocalSource and Project records.
    Marks missing paths as inaccessible — never deletes records.
    Never uploads source code or reads sensitive files.
    """
    from apps.sync.models import SyncJob, SyncJobStatus, SyncEvent
    from apps.core.models import SystemSettings
    from apps.projects.models import Project, ProjectLocalSource
    from apps.scanner.scanner import LocalProjectScanner, DEFAULT_IGNORED_DIRS, classify_location_source
    from apps.github_integration.matching import match_project_to_repositories, auto_apply_mappings
    from apps.github_integration.models import GitRepository

    job = _create_sync_job("local_scan", self.request.id or "")
    job.started_at = timezone.now()
    job.status = SyncJobStatus.RUNNING
    job.save()

    try:
        settings = SystemSettings.get_settings()
        ignored = set(settings.scanner_ignored_directories) | DEFAULT_IGNORED_DIRS

        # Determine which locations to scan
        if location:
            root_dirs = [location]
        else:
            # Use enabled locations from scanner_locations; fall back to root_directories
            locs = settings.scanner_locations or []
            root_dirs = [
                loc["path"] for loc in locs
                if loc.get("enabled", True)
            ] or settings.scanner_root_directories

        if not root_dirs:
            job.status = SyncJobStatus.COMPLETED
            job.completed_at = timezone.now()
            job.items_checked = 0
            job.save()
            SyncEvent.objects.create(
                job=job,
                event_type="info",
                message="No scan locations configured. Add locations in Settings.",
            )
            return

        scanner = LocalProjectScanner(root_dirs, ignored, settings.scanner_max_depth)

        # Broadcast scanning progress
        for root_dir in root_dirs:
            loc_label = classify_location_source(root_dir)
            label_text = {"desktop": "Desktop", "e_drive": "E:\\", "other": root_dir}.get(loc_label, root_dir)
            _broadcast_sync_event("scan_progress", f"Scanning {label_text}...")

        scanned_projects = scanner.scan_all()

        # Mark paths from this scan run that are now accessible
        active_paths = {str(p.local_path) for p in scanned_projects}

        # Mark previously-known paths in these roots as inaccessible if not found
        for root_dir in root_dirs:
            from pathlib import Path as _Path
            root_resolved = str(_Path(root_dir).resolve()).lower()
            for source in ProjectLocalSource.objects.filter(is_accessible=True):
                src_resolved = str(_Path(source.local_path).resolve()).lower()
                if src_resolved.startswith(root_resolved):
                    if source.local_path not in active_paths:
                        source.is_accessible = False
                        source.save(update_fields=["is_accessible", "updated_at"])
                        SyncEvent.objects.create(
                            job=job,
                            event_type="info",
                            message=f"Local path no longer found: {source.local_path}",
                            project_id=source.project_id,
                            project_name=source.project.friendly_name,
                        )

        job.items_checked = len(scanned_projects)
        created_count = 0
        updated_count = 0

        all_repositories = list(GitRepository.objects.filter(is_active=True))

        for scanned in scanned_projects:
            with transaction.atomic():
                source, source_created = ProjectLocalSource.objects.update_or_create(
                    local_path=scanned.local_path,
                    defaults={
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

                if source_created:
                    # Friendly name from folder: replace separators, title-case
                    friendly = (
                        scanned.folder_name
                        .replace("-", " ")
                        .replace("_", " ")
                        .title()
                    )

                    # Check for project identity match via Git remote
                    # to avoid creating duplicates when a project moved
                    existing_project = None
                    if scanned.is_github_remote and scanned.github_owner and scanned.github_repo_name:
                        # Try to find an existing project with the same remote
                        existing_source = ProjectLocalSource.objects.filter(
                            github_owner__iexact=scanned.github_owner,
                            github_repo_name__iexact=scanned.github_repo_name,
                        ).exclude(local_path=scanned.local_path).select_related("project").first()
                        if existing_source and existing_source.project:
                            existing_project = existing_source.project

                    if existing_project:
                        # Same project, different path — link without creating a new record
                        source.project = existing_project
                        source.save(update_fields=["project"])
                        SyncEvent.objects.create(
                            job=job,
                            event_type="project_updated",
                            message=f"Project path updated: {scanned.folder_name} (same repo as {existing_project.friendly_name})",
                            project_id=existing_project.id,
                            project_name=existing_project.friendly_name,
                        )
                        job.items_updated += 1
                        updated_count += 1
                    else:
                        project = Project.objects.create(friendly_name=friendly)
                        source.project = project
                        source.save(update_fields=["project"])
                        job.items_created += 1
                        created_count += 1
                        SyncEvent.objects.create(
                            job=job,
                            event_type="project_discovered",
                            message=f"New local project discovered: {scanned.folder_name}",
                            project_id=project.id,
                            project_name=project.friendly_name,
                        )
                        _broadcast_sync_event(
                            "project_discovered",
                            f"New local project: {scanned.folder_name}",
                        )
                else:
                    project = source.project
                    job.items_updated += 1
                    updated_count += 1

                # Only attempt GitHub matching if the remote IS a GitHub URL
                if scanned.has_git and scanned.is_github_remote and scanned.git_remote_url and all_repositories:
                    candidates = match_project_to_repositories(project, all_repositories)
                    if candidates:
                        auto_apply_mappings(project, candidates)

                project.recompute_status()

        job.status = SyncJobStatus.COMPLETED
        job.completed_at = timezone.now()
        job.save()

        _broadcast_stats_update()
        _broadcast_sync_event(
            "sync_completed",
            f"Scan complete: {len(scanned_projects)} projects found, {created_count} new",
            {"total": len(scanned_projects), "created": created_count, "updated": updated_count},
        )
        logger.info(f"Local scan done: {len(scanned_projects)} projects, {created_count} new")

    except Exception as exc:
        job.status = SyncJobStatus.FAILED
        job.error_message = str(exc)
        job.completed_at = timezone.now()
        job.save()
        logger.exception(f"Local scan failed: {exc}")
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=120)
def sync_github_repositories(self):
    """
    Sync all GitHub repositories from the API.
    Uses cached data if API is unavailable — never destroys known state.
    """
    from apps.sync.models import SyncJob, SyncJobStatus, SyncEvent
    from apps.github_integration.models import GitHubUserIntegration, GitRepository
    from apps.github_integration.client import GitHubClient
    from apps.github_integration.matching import match_project_to_repositories, auto_apply_mappings
    from apps.projects.models import Project, ProjectLocalSource

    job = _create_sync_job("github", self.request.id or "")
    job.started_at = timezone.now()
    job.status = SyncJobStatus.RUNNING
    job.save()

    try:
        integrations = GitHubUserIntegration.objects.filter(is_active=True)
        if not integrations.exists():
            job.status = SyncJobStatus.COMPLETED
            job.completed_at = timezone.now()
            job.save()
            return

        total_repos = 0
        created_count = 0
        updated_count = 0

        for integration in integrations:
            token = integration.get_access_token()
            if not token:
                continue

            client = GitHubClient(token)
            repos_data = client.list_repositories()

            if repos_data is None:
                # API unavailable — log but don't destroy existing data
                SyncEvent.objects.create(
                    job=job,
                    event_type="error",
                    message="GitHub API temporarily unavailable. Using cached data.",
                )
                job.status = SyncJobStatus.PARTIAL
                continue

            for repo_data in repos_data:
                with transaction.atomic():
                    repo, created = GitRepository.objects.update_or_create(
                        github_id=repo_data["github_id"],
                        defaults={
                            **repo_data,
                            "is_active": True,
                        },
                    )

                    if created:
                        created_count += 1
                        job.items_created += 1
                        SyncEvent.objects.create(
                            job=job,
                            event_type="repo_discovered",
                            message=f"Repository discovered: {repo.full_name}",
                            metadata={"repo": repo.full_name},
                        )
                    else:
                        updated_count += 1
                        job.items_updated += 1

                    # Attempt matching to existing projects
                    all_projects = list(
                        Project.objects.filter(is_archived=False).prefetch_related("local_sources")
                    )
                    for project in all_projects:
                        candidates = match_project_to_repositories(project, [repo])
                        if candidates:
                            auto_apply_mappings(project, candidates)
                            project.recompute_status()

            total_repos += len(repos_data)
            integration.last_used_at = timezone.now()
            integration.save(update_fields=["last_used_at"])

        job.items_checked = total_repos
        job.status = SyncJobStatus.COMPLETED if job.status == SyncJobStatus.RUNNING else job.status
        job.completed_at = timezone.now()
        job.save()

        _broadcast_stats_update()
        _broadcast_sync_event(
            "sync_completed",
            f"GitHub sync completed: {total_repos} repositories checked, {created_count} new",
            {"total": total_repos, "created": created_count},
        )

    except Exception as exc:
        job.status = SyncJobStatus.FAILED
        job.error_message = str(exc)
        job.completed_at = timezone.now()
        job.save()
        logger.exception(f"GitHub sync failed: {exc}")
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=120)
def sync_provider_account(self, account_id: str):
    """
    Sync deployments for a SINGLE provider account.

    Failure of one account never affects other accounts' projects.
    Marks the account as AUTH_FAILED if credentials are invalid,
    instead of silently failing or wiping good data.
    """
    from apps.sync.models import SyncJob, SyncJobStatus, SyncEvent
    from apps.deployments.models import ProviderAccount, Deployment
    from apps.projects.models import Project
    from apps.github_integration.models import GitRepository
    import importlib

    try:
        account = ProviderAccount.objects.get(id=account_id, is_active=True)
    except ProviderAccount.DoesNotExist:
        logger.warning(f"ProviderAccount {account_id} not found or inactive")
        return

    provider_name = account.provider
    job = _create_sync_job(provider_name, self.request.id or "")
    job.started_at = timezone.now()
    job.status = SyncJobStatus.RUNNING
    job.save()

    PROVIDER_CLASS_MAP = {
        "vercel": "apps.deployments.providers.vercel.VercelProvider",
        "netlify": "apps.deployments.providers.netlify.NetlifyProvider",
        "render": "apps.deployments.providers.render.RenderProvider",
    }

    provider_class_path = PROVIDER_CLASS_MAP.get(provider_name)
    if not provider_class_path:
        job.status = SyncJobStatus.FAILED
        job.error_message = f"Unknown provider: {provider_name}"
        job.completed_at = timezone.now()
        job.save()
        return

    module_path, class_name = provider_class_path.rsplit(".", 1)
    module = importlib.import_module(module_path)
    ProviderClass = getattr(module, class_name)

    token = account.get_api_token()
    if not token:
        job.status = SyncJobStatus.FAILED
        job.error_message = "No token stored for this account"
        job.completed_at = timezone.now()
        job.save()
        return

    try:
        provider_client = ProviderClass(token)

        if not provider_client.authenticate():
            # Mark ONLY this account as failed — others keep running
            account.status = ProviderAccount.AccountStatus.AUTH_FAILED
            account.last_error = (
                f"{provider_name.title()} authentication failed. "
                "Token may be expired. Reconnect in Settings → Connected Accounts."
            )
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
            job.error_message = account.last_error
            job.completed_at = timezone.now()
            job.save()
            return

        # Clear any previous auth error
        account.status = ProviderAccount.AccountStatus.ACTIVE
        account.last_error = ""
        account.retry_count = 0

        deployments_data = provider_client.sync()
        job.items_checked = len(deployments_data)
        created_count = 0
        updated_count = 0

        for dep_data in deployments_data:
            with transaction.atomic():
                project = _find_project_for_deployment(dep_data)

                if project:
                    deployment, created = Deployment.objects.update_or_create(
                        provider=provider_name,
                        provider_project_id=dep_data["provider_project_id"],
                        defaults={
                            "project": project,
                            "provider_account": account,
                            "provider_account_email": account.account_email,
                            "provider_account_name": account.account_name,
                            "provider_project_name": dep_data["provider_project_name"],
                            "production_url": dep_data.get("production_url", ""),
                            "production_domain": dep_data.get("production_domain", ""),
                            "status": dep_data.get("status", "unknown"),
                            "deployed_at": dep_data.get("deployed_at"),
                            "commit_sha": dep_data.get("commit_sha", ""),
                            "commit_message": dep_data.get("commit_message", ""),
                            "github_repo_owner": dep_data.get("github_repo_owner", ""),
                            "github_repo_name": dep_data.get("github_repo_name", ""),
                            "github_repo_url": dep_data.get("github_repo_url", ""),
                            "is_active": True,
                        },
                    )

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
                                "account_email": account.account_email,
                                "production_url": dep_data.get("production_url", ""),
                            },
                        )
                        _broadcast_sync_event(
                            "deployment_discovered",
                            f"New deployment: {dep_data['provider_project_name']} ({account.display_name})",
                        )
                    else:
                        updated_count += 1
                        job.items_updated += 1

                    project.recompute_status()

        account.last_sync_at = timezone.now()
        account.last_successful_sync_at = timezone.now()
        account.save()

        job.status = SyncJobStatus.COMPLETED
        job.completed_at = timezone.now()
        job.save()

        _broadcast_stats_update()
        _broadcast_sync_event(
            "sync_completed",
            f"{provider_name.title()} [{account.display_name}] sync complete — "
            f"{len(deployments_data)} checked, {created_count} new",
        )

    except Exception as exc:
        account.last_error = str(exc)
        account.save(update_fields=["last_error", "updated_at"])
        job.status = SyncJobStatus.FAILED
        job.error_message = str(exc)
        job.completed_at = timezone.now()
        job.save()
        logger.exception(f"{provider_name} account {account.display_name} sync failed: {exc}")
        raise self.retry(exc=exc)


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

    for account in accounts:
        sync_provider_account.delay(str(account.id))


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
    sync_provider_account.delay(str(account.id))


def _find_project_for_deployment(dep_data: dict):
    """
    Find the project that corresponds to a deployment.
    Uses GitHub repo connection as primary signal.
    """
    from apps.projects.models import Project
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

    accounts = ProviderAccount.objects.filter(is_active=True)
    for account in accounts:
        sync_provider_account.delay(str(account.id))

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
    Full reconciliation: scan local + sync GitHub + sync all providers.
    Runs every 2 hours as a safety net for missed webhooks.
    """
    logger.info("Starting full reconciliation")
    run_local_scanner.delay()
    sync_github_repositories.delay()
    sync_all_deployment_providers.delay()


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
