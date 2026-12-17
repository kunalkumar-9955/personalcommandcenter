// ============================================================
// Core Types for Project Command Center
// ============================================================

export type ProjectStatus =
  | "local_only"
  | "github_only"
  | "github_deployed"
  | "deployed_only"
  | "needs_review"
  | "local_not_found"
  | "partially_deployed"
  | "fully_deployed"
  | "archived";

export type DeploymentProvider = "vercel" | "netlify" | "render" | "other";

export type ProjectType =
  | "web"
  | "api"
  | "mobile"
  | "ml"
  | "cli"
  | "library"
  | "other";

export interface ProjectTag {
  id: string;
  name: string;
  color: string;
}

export interface GitRepository {
  id: string;
  github_id: number;
  owner: string;
  name: string;
  full_name: string;
  html_url: string;
  description: string;
  is_private: boolean;
  is_fork: boolean;
  is_archived: boolean;
  default_branch: string;
  pushed_at: string | null;
  primary_language: string;
  topics: string[];
  stargazers_count: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Deployment {
  id: string;
  provider: DeploymentProvider;
  provider_account: string | null;
  provider_account_email: string;
  provider_account_name: string;
  provider_account_display: {
    id: string;
    email: string;
    name: string;
    label: string;
    display_name: string;
    team_name: string;
  } | null;
  provider_project_id: string;
  provider_project_name: string;
  production_url: string;
  production_domain: string;
  status: string;
  deployment_type?: "frontend" | "backend";
  github_repo_owner: string;
  github_repo_name: string;
  github_repo_url: string;
  deployed_at: string | null;
  commit_sha: string;
  commit_message: string;
  is_active: boolean;
  is_primary: boolean;
  created_at: string;
  updated_at: string;
}

export interface ProjectLocalSource {
  id: string;
  local_path: string;
  folder_name: string;
  has_git: boolean;
  git_remote_url: string;
  git_remote_name: string;
  git_branch: string;
  git_head_commit: string;
  detected_frameworks: string[];
  detected_languages: string[];
  is_accessible: boolean;
  last_scanned_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectRepositoryMapping {
  id: string;
  project: string;
  repository: GitRepository;
  match_method: string;
  confidence: number;
  match_reason: string;
  is_confirmed: boolean;
  is_rejected: boolean;
  confirmed_at: string | null;
  created_at: string;
}

export interface ProjectStatusHistory {
  id: string;
  from_status: ProjectStatus;
  to_status: ProjectStatus;
  changed_at: string;
  reason: string;
}

export interface ProjectKnowledge {
  profile: Record<string, any>;
  manual_fields: string[];
  verified_sources: string[];
  last_refreshed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectDocumentationVersion {
  id: string;
  version: number;
  profile: Record<string, any>;
  manual_fields: string[];
  change_summary: string;
  source: string;
  created_at: string;
}

// List view (lightweight)
export interface ProjectListItem {
  id: string;
  friendly_name: string;
  status: ProjectStatus;
  project_type: ProjectType;
  tags: ProjectTag[];
  github_repo_name: string | null;
  github_repo_url: string | null;
  deployment_platform: DeploymentProvider | string | null;
  deployment_url: string | null;
  deployment_account: string | null;
  local_path: string | null;
  location_source: "desktop" | "e_drive" | "other";
  last_push: string | null;
  last_deployment: string | null;
  last_synced_at: string | null;
  is_archived: boolean;
  is_excluded?: boolean;
  deployment_count?: number;
  technologies?: string[];
  technical_classification?: TechnicalClassification;
  classification_confidence?: number;
  classification_reason?: string;
  classification_is_manual?: boolean;
  is_technical?: boolean;
  is_removed_from_inventory?: boolean;
  removed_at?: string | null;
  removal_reason?: string;
  is_automation_excluded?: boolean;
  automation_excluded_at?: string | null;
  provider_account_email?: string | null;
  provider_account_name?: string | null;
  provider_team?: string | null;
  account_connection_status?: "connected" | "connection_required" | "unknown" | "not_applicable";
  last_verified_at?: string | null;
  deployment_discovery_status?: DeploymentDiscoveryStatus;
  connection_required_count?: number;
}

// Detail view (full)
export interface ProjectDetail {
  id: string;
  friendly_name: string;
  status: ProjectStatus;
  project_type: ProjectType;
  notes: string;
  tags: ProjectTag[];
  local_sources: ProjectLocalSource[];
  github_repositories: GitRepository[];
  deployments: Deployment[];
  repository_mappings: ProjectRepositoryMapping[];
  status_history: ProjectStatusHistory[];
  is_archived: boolean;
  archived_at: string | null;
  last_synced_at: string | null;
  last_successful_sync_at: string | null;
  sync_error: string;
  created_at: string;
  updated_at: string;
  technical_classification?: TechnicalClassification;
  classification_confidence?: number;
  classification_reason?: string;
  classification_is_manual?: boolean;
  is_technical?: boolean;
  is_removed_from_inventory?: boolean;
  removed_at?: string | null;
  removal_reason?: string;
  is_automation_excluded?: boolean;
  automation_excluded_at?: string | null;
  deployment_platform?: DeploymentProvider | string | null;
  deployment_url?: string | null;
  provider_account_email?: string | null;
  provider_account_name?: string | null;
  provider_team?: string | null;
  account_connection_status?: "connected" | "connection_required" | "unknown" | "not_applicable";
  last_verified_at?: string | null;
  deployment_discovery_status?: DeploymentDiscoveryStatus;
  github_discoveries?: GitHubDeploymentDiscovery[];
  knowledge?: ProjectKnowledge | null;
  documentation_versions?: ProjectDocumentationVersion[];
}

// Dashboard statistics
export interface DashboardStats {
  total: number;
  local_only: number;
  github_only: number;
  github_deployed: number;
  deployed_only?: number;
  needs_review: number;
  local_not_found?: number;
  partially_deployed?: number;
  fully_deployed?: number;
  archived: number;
  cancelled_excluded?: number;
  local_projects?: number;
  missing_local_projects?: number;
  desktop_projects: number;
  e_drive_projects: number;
  github_repositories?: number;
  github_archived_repositories?: number;
  vercel_projects?: number;
  vercel_deployments: number;
  vercel_deployment_records?: number;
  render_services?: number;
  render_deployments: number;
  render_deployment_records?: number;
  netlify_sites?: number;
  netlify_deployments: number;
  netlify_deployment_records?: number;
  other_provider_resources?: number;
  fully_deployed_projects?: number;
  partially_deployed_projects?: number;
  not_deployed_projects?: number;
  technical_projects?: number;
  non_technical_projects?: number;
  college_assignments?: number;
  needs_classification_review?: number;
  removed_projects?: number;
  github_repos_analysed?: number;
  github_deployments_verified?: number;
  github_deployments_unverified?: number;
  github_possibly_deployed?: number;
  github_account_connection_required?: number;
  github_deployments_failed?: number;
  github_discovery_needs_review?: number;
  unconnected_accounts_detected?: number;
  failed_deployments?: number;
  technology_distribution?: Array<{ name: string; count: number }>;
}

export type SourceSyncState =
  | "connected"
  | "healthy"
  | "syncing"
  | "synced"
  | "failed"
  | "permission_required"
  | "not_configured";

export interface SourceDiscoveryStatusItem {
  source_key: string;
  source_type: string;
  provider_account_id?: string;
  display_name: string;
  account_email?: string;
  is_connected: boolean;
  is_healthy: boolean;
  sync_state: SourceSyncState;
  records_discovered: number;
  records_added: number;
  records_updated: number;
  records_skipped: number;
  mapping_conflicts: number;
  error_message: string;
  last_sync_at: string | null;
  last_successful_sync_at: string | null;
  metadata?: Record<string, unknown>;
}

export interface GlobalAnalyseResponse {
  ok: boolean;
  status: string;
  message: string;
  metrics: DashboardStats;
  sources: Array<Record<string, unknown>>;
  sources_status?: SourceDiscoveryStatusItem[];
  failed_sources: Array<{ source: string; error: string }>;
  analyzed_projects: number;
  excluded_projects_preserved: number;
}

// Sync types
export interface SyncStatus {
  last_github_sync: string | null;
  last_vercel_sync: string | null;
  last_netlify_sync: string | null;
  last_render_sync: string | null;
  last_local_scan: string | null;
  is_syncing: boolean;
  github_connected: boolean;
  github_status?: string;
  github_username?: string | null;
  provider_health: {
    vercel?: { total: number; failed: number; healthy: number };
    netlify?: { total: number; failed: number; healthy: number };
    render?: { total: number; failed: number; healthy: number };
  };
  sources?: SourceDiscoveryStatusItem[];
}

export interface SyncEvent {
  id: string;
  event_type: string;
  message: string;
  project_id: string | null;
  project_name: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface SyncJob {
  id: string;
  job_type: string;
  status: string;
  started_at: string | null;
  completed_at: string | null;
  error_message: string;
  items_checked: number;
  items_created: number;
  items_updated: number;
  items_failed: number;
  duration_seconds: number | null;
  events: SyncEvent[];
  created_at: string;
}

// Auth types
export interface User {
  id: number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  is_staff: boolean;
  github_connected: boolean;
  github_username: string | null;
}

export interface AuthTokens {
  access: string;
  refresh: string;
  user: User;
}

// Provider account (multi-account)
export type ProviderAccountStatus = "active" | "auth_failed" | "pending" | "disabled";
export type ProviderSyncStatus = "never" | "syncing" | "success" | "partial" | "failed";

export interface ProviderSyncSummary {
  projects_discovered: number;
  deployments_discovered: number;
  new_records: number;
  updated_records: number;
  skipped_records: number;
  failed_records: number;
}

export interface ProviderAccount {
  id: string;
  provider: DeploymentProvider;
  account_label: string;
  account_id: string;
  account_email: string;
  account_name: string;
  team_id: string;
  team_name: string;
  status: ProviderAccountStatus;
  sync_status: ProviderSyncStatus;
  is_active: boolean;
  is_healthy: boolean;
  display_name: string;
  last_verified_at: string | null;
  last_sync_at: string | null;
  last_successful_sync_at: string | null;
  last_sync_projects_count: number;
  last_sync_deployments_count: number;
  last_sync_summary?: ProviderSyncSummary;
  last_sync_error: string;
  last_error: string;
  retry_count: number;
  deployment_count: number;
  frontend_deployment_count?: number;
  backend_deployment_count?: number;
  created_at: string;
  updated_at: string;
}

export interface ProviderSummary {
  provider: DeploymentProvider;
  account_count: number;
  active_accounts: number;
  failed_accounts: number;
  project_count: number;
  resource_count?: number;
  deployment_records_count?: number;
}

// Provider credential
export interface ProviderCredential {
  id: string;
  provider: DeploymentProvider;
  is_active: boolean;
  last_verified_at: string | null;
  last_sync_at: string | null;
  last_error: string;
  created_at: string;
}

// Paginated response
export interface PaginatedResponse<T> {
  count: number;
  total_pages: number;
  current_page: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

// WebSocket message types
export type WSMessageType = "project_updated" | "stats_updated" | "sync_event" | "pong";

export interface WSMessage {
  type: WSMessageType;
  project?: ProjectListItem;
  stats?: DashboardStats;
  event?: SyncEvent;
}

// Attention panel
export interface AttentionData {
  local_only: number;
  github_only: number;
  needs_review: number;
}

// Status display helpers
export const STATUS_CONFIG: Record<
  ProjectStatus,
  { label: string; color: string; bgColor: string; borderColor: string; description: string }
> = {
  local_only: {
    label: "LOCAL ONLY",
    color: "text-amber-700 dark:text-amber-400",
    bgColor: "bg-amber-500/10",
    borderColor: "border-amber-500/25",
    description: "This project exists only on your local machine.",
  },
  github_only: {
    label: "GITHUB ONLY",
    color: "text-blue-700 dark:text-blue-400",
    bgColor: "bg-blue-500/10",
    borderColor: "border-blue-500/25",
    description: "On GitHub but not yet deployed.",
  },
  github_deployed: {
    label: "GITHUB + DEPLOYED",
    color: "text-emerald-700 dark:text-emerald-400",
    bgColor: "bg-emerald-500/10",
    borderColor: "border-emerald-500/25",
    description: "Live on GitHub and deployed.",
  },
  deployed_only: {
    label: "DEPLOYED ONLY",
    color: "text-teal-700 dark:text-teal-400",
    bgColor: "bg-teal-500/10",
    borderColor: "border-teal-500/25",
    description: "Deployment resource exists without a verified GitHub mapping.",
  },
  needs_review: {
    label: "NEEDS REVIEW",
    color: "text-red-700 dark:text-red-400",
    bgColor: "bg-red-500/10",
    borderColor: "border-red-500/25",
    description: "Mapping is ambiguous or source information conflicts.",
  },
  local_not_found: {
    label: "LOCAL NOT FOUND",
    color: "text-orange-700 dark:text-orange-400",
    bgColor: "bg-orange-500/10",
    borderColor: "border-orange-500/25",
    description: "Previously mapped local directory is no longer accessible.",
  },
  partially_deployed: {
    label: "PARTIALLY DEPLOYED",
    color: "text-amber-700 dark:text-yellow-400",
    bgColor: "bg-amber-500/10",
    borderColor: "border-amber-500/25",
    description: "Some deployment components are missing, building, failed, or unverified.",
  },
  fully_deployed: {
    label: "FULLY DEPLOYED",
    color: "text-emerald-700 dark:text-emerald-300",
    bgColor: "bg-emerald-500/15",
    borderColor: "border-emerald-500/30",
    description: "All applicable deployment checklist requirements are verified.",
  },
  archived: {
    label: "ARCHIVED",
    color: "text-zinc-600 dark:text-gray-400",
    bgColor: "bg-zinc-500/10",
    borderColor: "border-zinc-500/25",
    description: "Archived project.",
  },
};

export const PROVIDER_CONFIG: Record<
  DeploymentProvider,
  { label: string; color: string; icon: string }
> = {
  vercel: { label: "Vercel", color: "text-foreground", icon: "▲" },
  netlify: { label: "Netlify", color: "text-teal-500 dark:text-teal-400", icon: "◆" },
  render: { label: "Render", color: "text-violet-600 dark:text-purple-400", icon: "●" },
  other: { label: "Other", color: "text-muted-foreground", icon: "○" },
};

// ============================================================
// AI Agent Types
// ============================================================

export type AgentTaskStatus =
  | "draft"
  | "pending_approval"
  | "approved"
  | "rejected"
  | "executing"
  | "completed"
  | "failed"
  | "blocked"
  | "cancelled"
  // Extended statuses returned by some views/filters
  | "pending"
  | "analyzing"
  | "waiting_approval";

export type AgentTaskType =
  | "full_pipeline"
  | "github_push"
  | "deploy_only"
  | "analysis";

export interface SecretFinding {
  file: string;
  severity: "critical" | "warning";
  message: string;
  recommendation: string;
}

export type EnvVarCategory =
  | "frontend_public"
  | "backend_secret"
  | "database"
  | "third_party_api"
  | "auth"
  | "deployment";

export interface EnvVarItem {
  key: string;
  category: EnvVarCategory;
  target_service: "frontend" | "backend" | "all";
  has_local_value: boolean;
  masked_value: string;
  is_required: boolean;
  description: string;
}

export interface DatabaseDetails {
  technology: string;
  has_database: boolean;
  client_library: string;
  connection_type: "none" | "local" | "cloud_managed" | "sqlite_file";
  is_ephemeral_warning: boolean;
  migration_engine: string;
  migration_files_count: number;
  has_pending_migrations: boolean;
  verification_status: "verified" | "pending" | "unverified" | "error";
  recommendation: string;
}

export interface SubServiceConfig {
  name: string;
  framework: string;
  framework_category: "frontend" | "backend" | "fullstack";
  root_directory: string;
  build_command: string;
  start_command: string;
  output_directory: string;
  detected_languages: string[];
}

export interface ConnectionBinding {
  frontend_api_key_name: string;
  backend_cors_key_name: string;
  description: string;
}

export interface AgentArchitecture {
  framework: string;
  framework_category?: "frontend" | "backend" | "fullstack" | "desktop" | "mobile" | "library";
  project_type: string;
  detected_languages: string[];
  build_command: string;
  start_command: string;
  output_directory: string;
  detected_env_vars: string[];
  env_inventory?: EnvVarItem[];
  database_required: boolean;
  database_type: string;
  database_details?: DatabaseDetails;
  auth_mechanism?: {
    primary: string;
    providers: string[];
  };
  api_architecture?: {
    style: string;
    has_websocket: boolean;
    has_graphql: boolean;
    routes_count: number;
  };
  is_multi_service?: boolean;
  frontend_service?: SubServiceConfig;
  backend_service?: SubServiceConfig;
  is_deployable_web: boolean;
  deployability_reason: string;
}

export interface AgentGitPlan {
  has_git: boolean;
  current_branch: string;
  has_commits: boolean;
  uncommitted_changes_count: number;
  remote_url: string;
  remote_name: string;
  target_repo_name: string;
  target_visibility: string;
  is_synced_with_github: boolean;
  secrets_detected: SecretFinding[];
  operations: string[];
}

export interface AgentDeploymentPlan {
  has_active_deployment: boolean;
  provider: string;
  provider_account_id: string;
  provider_account_label: string;
  target_service_type: string;
  is_multi_service?: boolean;
  backend_service?: {
    provider: string;
    root_directory: string;
    framework: string;
    target_service_type: string;
    build_command: string;
    start_command: string;
    provider_account_id?: string;
    provider_account_label?: string;
  };
  frontend_service?: {
    provider: string;
    root_directory: string;
    framework: string;
    target_service_type: string;
    build_command: string;
    output_directory: string;
    provider_account_id?: string;
    provider_account_label?: string;
  };
  connection_binding?: ConnectionBinding;
  database_plan?: {
    technology: string;
    provider: string;
    migration_step: string;
    connection_type: string;
  };
  order?: string[];
  custom_env_vars?: Record<string, string>;
  configuration: {
    build_command?: string;
    start_command?: string;
    output_directory?: string;
    root_directory?: string;
    env_vars_required?: string[];
  };
  operations: string[];
  potential_cost: string;
  reason?: string;
}

export interface AgentExecutionLog {
  timestamp: string;
  step: string;
  level: "info" | "warning" | "error";
  message: string;
}

export type ChecklistItemStatus =
  | "pending"
  | "running"
  | "passed"
  | "failed"
  | "blocked"
  | "waiting_approval"
  | "not_required";

export interface ChecklistItem {
  title: string;
  status: ChecklistItemStatus;
  message?: string;
}

export interface DeploymentChecklist {
  project_architecture?: ChecklistItem;
  github_repository?: ChecklistItem;
  code_pushed?: ChecklistItem;
  database_connected?: ChecklistItem;
  env_vars_configured?: ChecklistItem;
  backend_deployed?: ChecklistItem;
  frontend_backend_connected?: ChecklistItem;
  frontend_deployed?: ChecklistItem;
  live_app_tested?: ChecklistItem;
  [key: string]: ChecklistItem | undefined;
}

export type FinalDeploymentStatus =
  | "fully_deployed"
  | "partially_deployed"
  | "blocked"
  | "failed"
  | "needs_review";

export interface AgentTask {
  id: string;
  project_id: string;
  project_name: string;
  local_path: string;
  task_type: AgentTaskType;
  status: AgentTaskStatus;
  framework?: string;
  is_deployable_web?: boolean;
  target_repo?: string;
  github_repo_url?: string;
  target_provider?: string;
  live_url?: string;
  has_secrets?: boolean;
  has_critical_secrets?: boolean;
  is_excluded?: boolean;
  excluded_at?: string | null;
  project_architecture?: AgentArchitecture;
  git_plan?: AgentGitPlan;
  deployment_plan?: AgentDeploymentPlan;
  checklist?: DeploymentChecklist;
  deployment_status?: FinalDeploymentStatus;
  plan_hash?: string;
  execution_logs?: AgentExecutionLog[];
  result_details?: {
    github_repo_url?: string;
    live_url?: string;
    frontend_live_url?: string;
    backend_live_url?: string;
    provider?: string;
    backend_provider?: string;
    provider_deployment_id?: string;
    http_verification_status?: number;
    e2e_verification_status?: string;
    database_technology?: string;
    verification_checked_at?: string;
    custom_env_vars?: Record<string, string>;
    repair_session?: {
      session_id?: string;
      branch?: string;
      method?: string;
      created_at?: string;
    };
    errors?: Array<{
      id: string;
      category: string;
      severity: "Critical" | "High" | "Medium" | "Low" | "Informational";
      root_cause: string;
      affected_files: string[];
      repair_plan: string;
      fixable: boolean;
      approval_required: boolean;
      status?: "fixed" | "failed";
      repair_message?: string;
    }>;
    verification?: {
      ok: boolean;
      returncode: number;
      checks?: Array<{ command_text: string; returncode: number }>;
    };
    rollback?: {
      performed_at: string;
      files_restored: string[];
    };
  };
  error_message?: string;
  rejection_reason?: string;
  approved_at?: string | null;
  executed_at?: string | null;
  completed_at?: string | null;
  created_at: string;
  updated_at: string;
  technical_classification?: TechnicalClassification;
  classification_confidence?: number;
  classification_reason?: string;
  classification_is_manual?: boolean;
  is_technical?: boolean;
  is_removed_from_inventory?: boolean;
  removed_at?: string | null;
  removal_reason?: string;
  is_automation_excluded?: boolean;
  automation_excluded_at?: string | null;
  deployment_platform?: DeploymentProvider | string | null;
  deployment_url?: string | null;
  provider_account_email?: string | null;
  provider_account_name?: string | null;
  provider_team?: string | null;
  account_connection_status?: "connected" | "connection_required" | "unknown" | "not_applicable";
  last_verified_at?: string | null;
  deployment_discovery_status?: DeploymentDiscoveryStatus;
  github_discoveries?: GitHubDeploymentDiscovery[];
}

export interface AgentOverview {
  total_projects: number;
  missing_github: number;
  missing_deployment: number;
  ready_for_push: number;
  ready_for_deploy: number;
  waiting_approval: number;
  currently_executing: number;
  completed: number;
  failed: number;
  blocked: number;
  fixable_errors?: number;
  approval_errors?: number;
  repaired_projects?: number;
}

// ── Part A: GitHub Deployment Discovery ──────────────────────────────────────

export type DeploymentDiscoveryStatus =
  | "deployment_verified"
  | "deployment_detected_unverified"
  | "possibly_deployed"
  | "account_connection_required"
  | "no_deployment_evidence"
  | "deployment_failed"
  | "needs_review";

export interface GitHubDeploymentDiscovery {
  id: number;
  repository: number;
  repository_full_name: string;
  repository_name: string;
  repository_language: string;
  project_id: string | null;
  project_name: string;
  provider: string;
  evidence_key: string;
  status: DeploymentDiscoveryStatus;
  discovered_project_name: string;
  deployment_url: string;
  repository_url: string;
  provider_account_hint: string;
  provider_account_email: string;
  provider_account_name: string;
  provider_team_id: string;
  provider_team_name: string;
  account_connection_status: "connected" | "connection_required" | "unknown" | "not_applicable";
  last_verified_at: string | null;
  is_account_unknown: boolean;
  is_account_connected: boolean;
  connection_required: boolean;
  connected_account: string | null;
  connected_account_label: string;
  matched_deployment: string | null;
  matched_deployment_name: string;
  deployment_state: string;
  last_deployment_at: string | null;
  is_url_live: boolean | null;
  http_status_code: number | null;
  commit_verified: boolean;
  evidence_sources: string[];
  evidence_details: Record<string, unknown>;
  reason: string;
  user_review_status: "pending" | "confirmed" | "rejected";
  reviewed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface GitHubDiscoverySummary {
  repositories_analysed: number;
  repositories_total: number;
  deployments_verified: number;
  deployments_detected_unverified: number;
  deployments_possibly_deployed: number;
  deployments_requiring_account_connection: number;
  deployments_failed: number;
  deployments_needs_review: number;
  no_deployment_evidence: number;
  unconnected_accounts_detected: number;
  unconnected_by_provider: Record<string, number>;
  discovery_records_total: number;
  connected_accounts?: Array<{
    id: string;
    provider: string;
    display_name: string;
    account_id: string;
    account_email: string | null;
    account_name: string | null;
    team_id: string | null;
    team_name: string | null;
    status: string;
    last_verified_at: string | null;
  }>;
  unconnected_highlights: GitHubDeploymentDiscovery[];
  needs_review_items: GitHubDeploymentDiscovery[];
}

export const DISCOVERY_STATUS_CONFIG: Record<
  DeploymentDiscoveryStatus,
  { label: string; badgeClass: string; shortLabel: string }
> = {
  deployment_verified: {
    label: "DEPLOYMENT VERIFIED",
    shortLabel: "Verified",
    badgeClass: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30",
  },
  deployment_detected_unverified: {
    label: "DEPLOYMENT DETECTED (UNVERIFIED)",
    shortLabel: "Detected (Unverified)",
    badgeClass: "bg-cyan-500/15 text-cyan-700 dark:text-cyan-400 border-cyan-500/30",
  },
  possibly_deployed: {
    label: "POSSIBLY DEPLOYED",
    shortLabel: "Possibly Deployed",
    badgeClass: "bg-amber-500/15 text-amber-700 dark:text-amber-400 border-amber-500/30",
  },
  account_connection_required: {
    label: "ACCOUNT CONNECTION REQUIRED",
    shortLabel: "Connect Account",
    badgeClass: "bg-orange-500/15 text-orange-700 dark:text-orange-400 border-orange-500/30",
  },
  no_deployment_evidence: {
    label: "NO DEPLOYMENT EVIDENCE",
    shortLabel: "No Evidence",
    badgeClass: "bg-zinc-500/15 text-zinc-600 dark:text-zinc-400 border-zinc-500/30",
  },
  deployment_failed: {
    label: "DEPLOYMENT FAILED",
    shortLabel: "Failed",
    badgeClass: "bg-red-500/15 text-red-700 dark:text-red-400 border-red-500/30",
  },
  needs_review: {
    label: "NEEDS REVIEW",
    shortLabel: "Needs Review",
    badgeClass: "bg-violet-500/15 text-violet-700 dark:text-violet-400 border-violet-500/30",
  },
};

// ── Part B: Technical Classification ──────────────────────────────────────────

export type TechnicalClassification =
  | "software_project"
  | "web_application"
  | "mobile_application"
  | "ai_ml_project"
  | "data_science_project"
  | "backend_api_project"
  | "developer_tool"
  | "college_assignment"
  | "documentation_notes"
  | "non_technical"
  | "needs_review";

export const CLASSIFICATION_CONFIG: Record<
  TechnicalClassification,
  { label: string; isTechnical: boolean; badgeClass: string }
> = {
  web_application: {
    label: "Web Application",
    isTechnical: true,
    badgeClass: "bg-indigo-500/15 text-indigo-700 dark:text-indigo-400 border-indigo-500/30",
  },
  ai_ml_project: {
    label: "AI / ML Project",
    isTechnical: true,
    badgeClass: "bg-fuchsia-500/15 text-fuchsia-700 dark:text-fuchsia-400 border-fuchsia-500/30",
  },
  mobile_application: {
    label: "Mobile Application",
    isTechnical: true,
    badgeClass: "bg-sky-500/15 text-sky-700 dark:text-sky-400 border-sky-500/30",
  },
  data_science_project: {
    label: "Data Science Project",
    isTechnical: true,
    badgeClass: "bg-teal-500/15 text-teal-700 dark:text-teal-400 border-teal-500/30",
  },
  backend_api_project: {
    label: "Backend API Project",
    isTechnical: true,
    badgeClass: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30",
  },
  developer_tool: {
    label: "Developer Tool / Script",
    isTechnical: true,
    badgeClass: "bg-cyan-500/15 text-cyan-700 dark:text-cyan-400 border-cyan-500/30",
  },
  software_project: {
    label: "Software Project",
    isTechnical: true,
    badgeClass: "bg-blue-500/15 text-blue-700 dark:text-blue-400 border-blue-500/30",
  },
  college_assignment: {
    label: "College Assignment",
    isTechnical: false,
    badgeClass: "bg-amber-500/15 text-amber-700 dark:text-amber-400 border-amber-500/30",
  },
  documentation_notes: {
    label: "Documentation / Notes",
    isTechnical: false,
    badgeClass: "bg-slate-500/15 text-slate-700 dark:text-slate-400 border-slate-500/30",
  },
  non_technical: {
    label: "Non-Technical",
    isTechnical: false,
    badgeClass: "bg-zinc-500/15 text-zinc-700 dark:text-zinc-400 border-zinc-500/30",
  },
  needs_review: {
    label: "Needs Review",
    isTechnical: false,
    badgeClass: "bg-violet-500/15 text-violet-700 dark:text-violet-400 border-violet-500/30",
  },
};

