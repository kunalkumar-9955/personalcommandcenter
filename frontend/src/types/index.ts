// ============================================================
// Core Types for Project Command Center
// ============================================================

export type ProjectStatus =
  | "local_only"
  | "github_only"
  | "github_deployed"
  | "needs_review"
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

// List view (lightweight)
export interface ProjectListItem {
  id: string;
  friendly_name: string;
  status: ProjectStatus;
  project_type: ProjectType;
  tags: ProjectTag[];
  github_repo_name: string | null;
  github_repo_url: string | null;
  deployment_platform: DeploymentProvider | null;
  deployment_url: string | null;
  deployment_account: string | null;
  local_path: string | null;
  location_source: "desktop" | "e_drive" | "other";
  last_push: string | null;
  last_deployment: string | null;
  last_synced_at: string | null;
  is_archived: boolean;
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
}

// Dashboard statistics
export interface DashboardStats {
  total: number;
  local_only: number;
  github_only: number;
  github_deployed: number;
  needs_review: number;
  archived: number;
  desktop_projects: number;
  e_drive_projects: number;
  vercel_deployments: number;
  netlify_deployments: number;
  render_deployments: number;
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
  is_active: boolean;
  is_healthy: boolean;
  display_name: string;
  last_verified_at: string | null;
  last_sync_at: string | null;
  last_successful_sync_at: string | null;
  last_error: string;
  retry_count: number;
  deployment_count: number;
  created_at: string;
  updated_at: string;
}

export interface ProviderSummary {
  provider: DeploymentProvider;
  account_count: number;
  active_accounts: number;
  failed_accounts: number;
  project_count: number;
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
    color: "text-amber-400",
    bgColor: "bg-amber-500/10",
    borderColor: "border-amber-500/20",
    description: "This project exists only on your local machine.",
  },
  github_only: {
    label: "GITHUB ONLY",
    color: "text-blue-400",
    bgColor: "bg-blue-500/10",
    borderColor: "border-blue-500/20",
    description: "On GitHub but not yet deployed.",
  },
  github_deployed: {
    label: "DEPLOYED",
    color: "text-emerald-400",
    bgColor: "bg-emerald-500/10",
    borderColor: "border-emerald-500/20",
    description: "Live on GitHub and deployed.",
  },
  needs_review: {
    label: "NEEDS REVIEW",
    color: "text-red-400",
    bgColor: "bg-red-500/10",
    borderColor: "border-red-500/20",
    description: "Cannot confidently determine status.",
  },
  archived: {
    label: "ARCHIVED",
    color: "text-gray-400",
    bgColor: "bg-gray-500/10",
    borderColor: "border-gray-500/20",
    description: "Archived project.",
  },
};

export const PROVIDER_CONFIG: Record<
  DeploymentProvider,
  { label: string; color: string; icon: string }
> = {
  vercel: { label: "Vercel", color: "text-white", icon: "▲" },
  netlify: { label: "Netlify", color: "text-teal-400", icon: "◆" },
  render: { label: "Render", color: "text-purple-400", icon: "●" },
  other: { label: "Other", color: "text-gray-400", icon: "○" },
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
  };
  error_message?: string;
  rejection_reason?: string;
  approved_at?: string | null;
  executed_at?: string | null;
  completed_at?: string | null;
  created_at: string;
  updated_at: string;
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
}

