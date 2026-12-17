"use client";

import { useState, useEffect, useMemo } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  Github,
  Globe,
  HardDrive,
  RefreshCw,
  ExternalLink,
  Clock,
  GitBranch,
  Archive,
  RotateCcw,
  CheckCircle2,
  XCircle,
  AlertCircle,
  Rocket,
  Sparkles,
  UploadCloud,
  Terminal,
  ShieldAlert,
  Loader2,
  KeyRound,
  Save,
  Code2,
  Activity,
  FileText,
  SlidersHorizontal,
} from "lucide-react";
import {
  useProject,
  useSyncProject,
  useArchiveProject,
  useRestoreProject,
  useReviewDiscovery,
} from "@/hooks/useProjects";
import {
  useProjectAgentTask,
  useOneClickAgent,
  useApproveAgentTask,
  useRejectAgentTask,
  useRetryAgentTask,
  useAnalyzeProject,
  useSetEnvVars,
} from "@/hooks/useAgent";
import { useSyncEvents } from "@/hooks/useSyncStatus";
import { PlanReviewModal } from "@/components/agent/PlanReviewModal";
import { ExecutionLogsModal } from "@/components/agent/ExecutionLogsModal";
import { ProjectDetailGovernanceSection } from "@/components/projects/ProjectDetailGovernanceSection";
import { ProjectKnowledgeCenter } from "@/components/projects/ProjectKnowledgeCenter";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ProviderBadge } from "@/components/ui/ProviderBadge";
import { LocationBadge } from "@/components/ui/LocationBadge";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { Tabs, TabItem } from "@/components/ui/Tabs";
import {
  CLASSIFICATION_CONFIG,
  DISCOVERY_STATUS_CONFIG,
  EnvVarItem,
} from "@/types";
import { cn, formatRelativeTime, formatDateTime } from "@/lib/utils";

type DetailTab =
  | "knowledge"
  | "overview"
  | "source"
  | "github"
  | "deployments"
  | "env_vars"
  | "ai_analysis"
  | "activity"
  | "logs";

export default function ProjectDetailPage({
  params,
}: {
  params: { id: string };
}) {
  const { id } = params;
  const router = useRouter();

  const [activeTab, setActiveTab] = useState<DetailTab>("knowledge");
  const [logLevelFilter, setLogLevelFilter] = useState<"all" | "info" | "warning" | "error">("all");
  const [envDraft, setEnvDraft] = useState<Record<string, string>>({});
  const [showPlanModal, setShowPlanModal] = useState(false);
  const [showLogsModal, setShowLogsModal] = useState(false);
  const [activeMode, setActiveMode] = useState<"github_push" | "deploy_only" | "full_pipeline" | null>(null);

  const { data: project, isLoading, error, refetch: refetchProject } = useProject(id);
  const syncProject = useSyncProject(id);
  const archiveProject = useArchiveProject();
  const restoreProject = useRestoreProject();
  const reviewDiscovery = useReviewDiscovery();

  const { data: agentTask } = useProjectAgentTask(id);
  const { data: allSyncEvents } = useSyncEvents(100);
  const oneClick = useOneClickAgent();
  const analyzeSingle = useAnalyzeProject();
  const approveTask = useApproveAgentTask();
  const rejectTask = useRejectAgentTask();
  const retryTask = useRetryAgentTask();
  const setEnvVarsMutation = useSetEnvVars();

  useEffect(() => {
    if (agentTask?.deployment_plan?.custom_env_vars) {
      setEnvDraft(agentTask.deployment_plan.custom_env_vars);
    }
  }, [agentTask?.deployment_plan?.custom_env_vars]);

  useEffect(() => {
    if (agentTask?.status === "completed") {
      refetchProject();
    }
  }, [agentTask?.status, refetchProject]);

  const projectEvents = useMemo(() => {
    if (!allSyncEvents) return [];
    return allSyncEvents.filter(
      (ev) =>
        ev.project_id === id ||
        (project?.friendly_name &&
          ev.project_name?.toLowerCase() === project.friendly_name.toLowerCase())
    );
  }, [allSyncEvents, id, project?.friendly_name]);

  if (isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-72" />
        <Skeleton className="h-12 w-full rounded-xl" />
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <Skeleton className="h-52 rounded-xl" />
          <Skeleton className="h-52 rounded-xl" />
        </div>
      </div>
    );
  }

  if (error || !project) {
    return (
      <div className="saas-card rounded-xl max-w-xl mx-auto text-center py-16 px-6 space-y-4">
        <div className="inline-flex p-3 rounded-xl bg-secondary text-muted-foreground">
          <HardDrive className="w-7 h-7" />
        </div>
        <h2 className="text-lg font-semibold text-foreground">Project Not Found</h2>
        <p className="text-sm text-muted-foreground">
          The requested project record could not be located or may have been removed.
        </p>
        <p className="text-xs font-mono text-muted-foreground">ID: {id}</p>
        <Button variant="outline" size="sm" onClick={() => router.push("/")}>
          <ArrowLeft className="w-4 h-4" />
          Back to Dashboard
        </Button>
      </div>
    );
  }

  const primaryRepo = project.github_repositories?.[0];
  const primaryDeploy =
    project.deployments?.find((d) => d.is_primary) ?? project.deployments?.[0];
  const primarySource = project.local_sources?.[0];
  const locSource =
    (primarySource as unknown as { location_source?: string })?.location_source ??
    "other";
  const clsCfg = project.technical_classification
    ? CLASSIFICATION_CONFIG[project.technical_classification]
    : undefined;

  const isAgentBusy =
    oneClick.isPending ||
    agentTask?.status === "executing" ||
    agentTask?.status === "approved" ||
    agentTask?.status === "analyzing";

  const triggerOneClick = (mode: "github_push" | "deploy_only" | "full_pipeline") => {
    setActiveMode(mode);
    oneClick.mutate(
      { project_id: id, mode },
      {
        onSuccess: () => setActiveMode(null),
        onError: () => setActiveMode(null),
      }
    );
  };

  const envInventory: EnvVarItem[] =
    agentTask?.project_architecture?.env_inventory ?? [];
  const executionLogs = agentTask?.execution_logs ?? [];
  const filteredLogs =
    logLevelFilter === "all"
      ? executionLogs
      : executionLogs.filter((l) => l.level === logLevelFilter);

  const checklistEntries = agentTask?.checklist
    ? Object.entries(agentTask.checklist).filter(([, item]) => Boolean(item))
    : [];

  const tabItems: TabItem<DetailTab>[] = [
    { id: "overview", label: "Overview", icon: <FileText className="w-3.5 h-3.5" /> },
    {
      id: "source",
      label: "Source Code",
      count: project.local_sources?.length ?? 0,
      icon: <Code2 className="w-3.5 h-3.5" />,
    },
    {
      id: "github",
      label: "GitHub",
      count: project.github_repositories?.length ?? 0,
      icon: <Github className="w-3.5 h-3.5" />,
    },
    {
      id: "deployments",
      label: "Deployments",
      count: project.deployments?.length ?? 0,
      icon: <Rocket className="w-3.5 h-3.5" />,
    },
    {
      id: "env_vars",
      label: "Environment Variables",
      count: envInventory.length,
      icon: <KeyRound className="w-3.5 h-3.5" />,
    },
    {
      id: "ai_analysis",
      label: "AI Analysis",
      icon: <SlidersHorizontal className="w-3.5 h-3.5" />,
    },
    {
      id: "activity",
      label: "Activity",
      count: (project.status_history?.length ?? 0) + projectEvents.length,
      icon: <Activity className="w-3.5 h-3.5" />,
    },
    {
      id: "logs",
      label: "Logs",
      count: executionLogs.length,
      icon: <Terminal className="w-3.5 h-3.5" />,
    },
  ];

  const liveUrl =
    primaryDeploy?.production_url ||
    project.deployment_url ||
    agentTask?.result_details?.frontend_live_url ||
    agentTask?.live_url;

  return (
    <div className="space-y-6">
      {/* Breadcrumb & Header */}
      <div className="space-y-3">
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <Link href="/projects" className="hover:text-foreground inline-flex items-center gap-1">
            <ArrowLeft className="w-3.5 h-3.5" />
            Projects
          </Link>
          <span>/</span>
          <span className="text-foreground font-medium truncate">
            {project.friendly_name}
          </span>
        </div>

        <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4">
          <div className="space-y-2">
            <div className="flex items-center gap-2.5 flex-wrap">
              <h1 className="text-xl sm:text-2xl font-semibold text-foreground tracking-tight">
                {project.friendly_name}
              </h1>
              <StatusBadge status={project.status} size="md" />
              {clsCfg && (
                <span
                  className={cn(
                    "text-xs px-2 py-0.5 rounded-md border font-medium",
                    clsCfg.badgeClass
                  )}
                >
                  {clsCfg.label}
                </span>
              )}
              {primarySource && <LocationBadge location={locSource} />}
            </div>

            <div className="flex items-center gap-3 flex-wrap text-xs text-muted-foreground">
              <span className="capitalize">Type: {project.project_type}</span>
              <span>·</span>
              <span>Synced {formatRelativeTime(project.last_synced_at)}</span>
              {project.is_automation_excluded && (
                <>
                  <span>·</span>
                  <span className="text-amber-600 dark:text-amber-400 font-medium">
                    Excluded from AI Automation
                  </span>
                </>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            {liveUrl && (
              <a
                href={liveUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-lg bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/25 hover:bg-emerald-500/15 transition-colors"
              >
                <Globe className="w-3.5 h-3.5" />
                Live Site
                <ExternalLink className="w-3 h-3" />
              </a>
            )}

            {!primaryRepo && primarySource && !project.is_archived && !project.is_automation_excluded && (
              <Button
                variant="outline"
                size="sm"
                loading={isAgentBusy && activeMode === "github_push"}
                disabled={isAgentBusy}
                onClick={() => triggerOneClick("github_push")}
              >
                <UploadCloud className="w-3.5 h-3.5" />
                Push to GitHub
              </Button>
            )}

            {!primaryDeploy && !project.is_archived && !project.is_automation_excluded && (
              <Button
                size="sm"
                loading={isAgentBusy && activeMode !== "github_push"}
                disabled={isAgentBusy}
                onClick={() =>
                  triggerOneClick(primaryRepo ? "deploy_only" : "full_pipeline")
                }
              >
                <Rocket className="w-3.5 h-3.5" />
                Deploy Project
              </Button>
            )}

            <Button
              variant="outline"
              size="sm"
              onClick={() => syncProject.mutate()}
              loading={syncProject.isPending}
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Sync
            </Button>

            {project.is_archived ? (
              <Button
                variant="outline"
                size="sm"
                onClick={() => restoreProject.mutate(project.id)}
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Restore
              </Button>
            ) : (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => archiveProject.mutate(project.id)}
              >
                <Archive className="w-3.5 h-3.5" />
                Archive
              </Button>
            )}
          </div>
        </div>
      </div>

      {/* Live AI Agent Banner */}
      {agentTask && (
        <div
          className={cn(
            "saas-card rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3",
            (agentTask.status === "waiting_approval" ||
              agentTask.status === "pending_approval") &&
              "border-primary/40",
            (agentTask.status === "failed" || agentTask.status === "blocked") &&
              "border-red-500/40"
          )}
        >
          <div className="flex items-start gap-3">
            {agentTask.status === "executing" || agentTask.status === "analyzing" ? (
              <Loader2 className="w-4 h-4 text-amber-500 animate-spin mt-0.5 flex-shrink-0" />
            ) : agentTask.status === "completed" ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-500 mt-0.5 flex-shrink-0" />
            ) : agentTask.status === "failed" || agentTask.status === "blocked" ? (
              <ShieldAlert className="w-4 h-4 text-red-500 mt-0.5 flex-shrink-0" />
            ) : (
              <Sparkles className="w-4 h-4 text-primary mt-0.5 flex-shrink-0" />
            )}

            <div className="space-y-0.5">
              <div className="text-xs font-semibold text-foreground">
                AI Agent Status:{" "}
                <span className="capitalize">{agentTask.status.replace(/_/g, " ")}</span>
                {agentTask.framework && (
                  <span className="ml-2 font-mono text-[11px] text-muted-foreground">
                    ({agentTask.framework})
                  </span>
                )}
              </div>
              {agentTask.error_message && (
                <p className="text-xs text-red-500">{agentTask.error_message}</p>
              )}
              {agentTask.project_architecture?.deployability_reason && (
                <p className="text-xs text-muted-foreground">
                  {agentTask.project_architecture.deployability_reason}
                </p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 flex-wrap flex-shrink-0">
            {(agentTask.status === "waiting_approval" ||
              agentTask.status === "pending_approval") && (
              <>
                <Button size="sm" variant="outline" onClick={() => setShowPlanModal(true)}>
                  Review Plan
                </Button>
                {!agentTask.has_critical_secrets && (
                  <Button
                    size="sm"
                    loading={approveTask.isPending}
                    onClick={() => approveTask.mutate(agentTask.id)}
                  >
                    Approve & Run
                  </Button>
                )}
              </>
            )}

            {(agentTask.status === "failed" || agentTask.status === "rejected") && (
              <Button
                size="sm"
                variant="outline"
                loading={retryTask.isPending}
                onClick={() => retryTask.mutate(agentTask.id)}
              >
                <RefreshCw className="w-3.5 h-3.5" />
                Retry
              </Button>
            )}

            {executionLogs.length > 0 && (
              <Button size="sm" variant="ghost" onClick={() => setShowLogsModal(true)}>
                <Terminal className="w-3.5 h-3.5" />
                Live Modal
              </Button>
            )}
          </div>
        </div>
      )}

      {/* Sync error banner */}
      {project.sync_error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-3.5 flex items-start gap-2.5 text-xs text-red-600 dark:text-red-400">
          <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
          <div>
            <span className="font-semibold">Sync Error: </span>
            {project.sync_error}
          </div>
        </div>
      )}

      {/* Complete Project Knowledge Center */}
      {activeTab === "knowledge" && (
        <ProjectKnowledgeCenter project={project} />
      )}

      {/* ─── TAB 1: OVERVIEW ─── */}
      {activeTab === "overview" && (
        <div className="space-y-4">
          <div className="saas-card rounded-xl p-5 space-y-4">
            <h2 className="text-sm font-semibold text-foreground">
              Deployment & Account Identity Overview
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
              <IdentityCell
                label="Deployment Platform"
                value={
                  project.deployment_platform ? (
                    <ProviderBadge provider={project.deployment_platform} />
                  ) : (
                    "None Detected"
                  )
                }
              />
              <IdentityCell
                label="Live URL"
                value={
                  liveUrl ? (
                    <a
                      href={liveUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-primary hover:underline inline-flex items-center gap-1 break-all"
                    >
                      {liveUrl}
                      <ExternalLink className="w-3 h-3 flex-shrink-0" />
                    </a>
                  ) : (
                    "Not Deployed"
                  )
                }
              />
              <IdentityCell
                label="Account Email"
                value={
                  project.provider_account_email ||
                  (project.deployment_platform ? "Unknown / Connect Account" : "—")
                }
              />
              <IdentityCell
                label="Account Name / Team"
                value={
                  [project.provider_account_name, project.provider_team]
                    .filter(Boolean)
                    .join(" · ") || "—"
                }
              />
              <IdentityCell
                label="Account Connection"
                value={
                  project.account_connection_status
                    ? project.account_connection_status.replace(/_/g, " ")
                    : "—"
                }
              />
              <IdentityCell
                label="Discovery Status"
                value={
                  project.deployment_discovery_status &&
                  DISCOVERY_STATUS_CONFIG[project.deployment_discovery_status] ? (
                    <span>
                      {DISCOVERY_STATUS_CONFIG[project.deployment_discovery_status].shortLabel}
                    </span>
                  ) : (
                    "—"
                  )
                }
              />
              <IdentityCell
                label="Last Verified"
                value={
                  project.last_verified_at
                    ? formatDateTime(project.last_verified_at)
                    : "Never"
                }
              />
              <IdentityCell
                label="Last Synced"
                value={
                  project.last_synced_at
                    ? formatDateTime(project.last_synced_at)
                    : "Never"
                }
              />
            </div>
          </div>

          {project.notes && (
            <div className="saas-card rounded-xl p-5 space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                Project Notes
              </h3>
              <p className="text-sm text-foreground whitespace-pre-wrap">
                {project.notes}
              </p>
            </div>
          )}
        </div>
      )}

      {/* ─── TAB 2: SOURCE CODE ─── */}
      {activeTab === "source" && (
        <div className="space-y-3">
          {project.local_sources?.length === 0 ? (
            <div className="saas-card rounded-xl p-8 text-center text-sm text-muted-foreground">
              No local filesystem folder mapped to this project yet.
            </div>
          ) : (
            project.local_sources.map((src) => (
              <div key={src.id} className="saas-card rounded-xl p-5 space-y-3">
                <div className="flex items-start justify-between gap-3 flex-wrap">
                  <div>
                    <div className="text-sm font-semibold text-foreground font-mono break-all">
                      {src.local_path}
                    </div>
                    <div className="text-xs text-muted-foreground mt-0.5">
                      Folder: {src.folder_name} · Scanned{" "}
                      {formatRelativeTime(src.last_scanned_at)}
                    </div>
                  </div>
                  <span
                    className={cn(
                      "text-xs px-2.5 py-0.5 rounded-full border font-medium",
                      src.is_accessible
                        ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/25"
                        : "bg-red-500/10 text-red-600 dark:text-red-400 border-red-500/25"
                    )}
                  >
                    {src.is_accessible ? "Accessible on Disk" : "Missing on Disk"}
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs pt-2 border-t border-border/60">
                  <div>
                    <span className="text-muted-foreground block">Git Status</span>
                    <span className="font-medium text-foreground">
                      {src.has_git ? `Branch: ${src.git_branch || "default"}` : "No .git repository"}
                    </span>
                  </div>
                  <div>
                    <span className="text-muted-foreground block">Git Remote</span>
                    <span className="font-mono text-foreground break-all">
                      {src.git_remote_url || "—"}
                    </span>
                  </div>
                  <div>
                    <span className="text-muted-foreground block">Head Commit</span>
                    <span className="font-mono text-foreground">
                      {src.git_head_commit ? src.git_head_commit.slice(0, 10) : "—"}
                    </span>
                  </div>
                </div>

                {(src.detected_frameworks?.length > 0 ||
                  src.detected_languages?.length > 0) && (
                  <div className="flex items-center gap-1.5 flex-wrap pt-2">
                    {[...(src.detected_frameworks || []), ...(src.detected_languages || [])].map(
                      (tech) => (
                        <span
                          key={tech}
                          className="text-[11px] font-mono px-2 py-0.5 rounded bg-secondary border border-border text-foreground"
                        >
                          {tech}
                        </span>
                      )
                    )}
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      )}

      {/* ─── TAB 3: GITHUB ─── */}
      {activeTab === "github" && (
        <div className="space-y-4">
          {project.github_repositories?.length === 0 ? (
            <div className="saas-card rounded-xl p-8 text-center text-sm text-muted-foreground">
              No GitHub repository linked to this project.
            </div>
          ) : (
            project.github_repositories.map((repo) => (
              <div key={repo.id} className="saas-card rounded-xl p-5 space-y-3">
                <div className="flex items-start justify-between gap-3 flex-wrap">
                  <div>
                    <a
                      href={repo.html_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-sm font-semibold text-foreground hover:text-primary font-mono inline-flex items-center gap-1.5"
                    >
                      <Github className="w-4 h-4" />
                      {repo.full_name}
                      <ExternalLink className="w-3.5 h-3.5" />
                    </a>
                    {repo.description && (
                      <p className="text-xs text-muted-foreground mt-1">
                        {repo.description}
                      </p>
                    )}
                  </div>
                  <div className="flex items-center gap-2 text-xs">
                    <span className="px-2 py-0.5 rounded bg-secondary border border-border text-foreground">
                      {repo.is_private ? "Private" : "Public"}
                    </span>
                    {repo.primary_language && (
                      <span className="px-2 py-0.5 rounded bg-secondary border border-border font-mono text-foreground">
                        {repo.primary_language}
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-4 text-xs text-muted-foreground pt-2 border-t border-border/60">
                  <span className="inline-flex items-center gap-1 font-mono">
                    <GitBranch className="w-3.5 h-3.5" />
                    {repo.default_branch}
                  </span>
                  <span>Last pushed {formatRelativeTime(repo.pushed_at)}</span>
                </div>
              </div>
            ))
          )}

          {project.github_discoveries && project.github_discoveries.length > 0 && (
            <div className="saas-card rounded-xl p-5 space-y-3">
              <h3 className="text-sm font-semibold text-foreground">
                GitHub Deployment Discovery Signals ({project.github_discoveries.length})
              </h3>
              <div className="space-y-2">
                {project.github_discoveries.map((disc) => (
                  <div
                    key={disc.id}
                    className="rounded-lg border border-border p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <ProviderBadge provider={disc.provider} />
                        <span className="font-medium text-foreground">
                          {disc.discovered_project_name || disc.repository_full_name}
                        </span>
                        <span
                          className={cn(
                            "text-[10px] px-2 py-0.5 rounded-full border",
                            DISCOVERY_STATUS_CONFIG[disc.status]?.badgeClass
                          )}
                        >
                          {DISCOVERY_STATUS_CONFIG[disc.status]?.shortLabel || disc.status}
                        </span>
                      </div>
                      <p className="text-muted-foreground">{disc.reason}</p>
                    </div>
                    {disc.user_review_status === "pending" && (
                      <div className="flex items-center gap-1.5 flex-shrink-0">
                        <Button
                          size="xs"
                          variant="outline"
                          onClick={() =>
                            reviewDiscovery.mutate({ id: disc.id, action: "confirm" })
                          }
                        >
                          Confirm
                        </Button>
                        <Button
                          size="xs"
                          variant="ghost"
                          onClick={() =>
                            reviewDiscovery.mutate({ id: disc.id, action: "reject" })
                          }
                        >
                          Dismiss
                        </Button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ─── TAB 4: DEPLOYMENTS ─── */}
      {activeTab === "deployments" && (
        <div className="space-y-3">
          {project.deployments?.length === 0 ? (
            <div className="saas-card rounded-xl p-8 text-center text-sm text-muted-foreground">
              No deployments discovered for this project yet.
            </div>
          ) : (
            project.deployments.map((dep) => (
              <div key={dep.id} className="saas-card rounded-xl p-5 space-y-3">
                <div className="flex items-start justify-between gap-3 flex-wrap">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <ProviderBadge provider={dep.provider} />
                    <span className="text-sm font-semibold text-foreground">
                      {dep.provider_project_name || project.friendly_name}
                    </span>
                    {dep.deployment_type && (
                      <span className="text-[11px] uppercase px-2 py-0.5 rounded bg-secondary border border-border text-muted-foreground">
                        {dep.deployment_type}
                      </span>
                    )}
                    {dep.is_primary && (
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-primary/15 text-primary font-medium">
                        Primary
                      </span>
                    )}
                  </div>

                  <span
                    className={cn(
                      "text-xs font-medium px-2.5 py-0.5 rounded-full border capitalize",
                      ["ready", "active", "live"].includes(dep.status)
                        ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/25"
                        : "bg-secondary text-muted-foreground border-border"
                    )}
                  >
                    {dep.status || "unknown"}
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs pt-2 border-t border-border/60">
                  <div>
                    <span className="text-muted-foreground block">Production URL</span>
                    {dep.production_url ? (
                      <a
                        href={dep.production_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-primary hover:underline inline-flex items-center gap-1 break-all font-medium"
                      >
                        {dep.production_url}
                        <ExternalLink className="w-3 h-3 flex-shrink-0" />
                      </a>
                    ) : (
                      <span className="text-muted-foreground">—</span>
                    )}
                  </div>
                  <div>
                    <span className="text-muted-foreground block">Connected Account</span>
                    <span className="text-foreground font-medium break-all">
                      {dep.provider_account_display?.email ||
                        dep.provider_account_email ||
                        dep.provider_account_display?.display_name ||
                        dep.provider_account_name ||
                        "Unknown"}
                    </span>
                  </div>
                  <div>
                    <span className="text-muted-foreground block">Last Deployed</span>
                    <span className="text-foreground">
                      {dep.deployed_at ? formatDateTime(dep.deployed_at) : "—"}
                    </span>
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* ─── TAB 5: ENVIRONMENT VARIABLES ─── */}
      {activeTab === "env_vars" && (
        <div className="saas-card rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <div>
              <h2 className="text-sm font-semibold text-foreground">
                Detected Environment Variables
              </h2>
              <p className="text-xs text-muted-foreground mt-0.5">
                Configure required runtime secrets & variables passed cleanly during AI deployment.
              </p>
            </div>
            <div className="flex items-center gap-2">
              {!agentTask && (
                <Button
                  size="sm"
                  variant="outline"
                  loading={analyzeSingle.isPending}
                  onClick={() => analyzeSingle.mutate({ projectId: id })}
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  Scan Env Vars
                </Button>
              )}
              {agentTask && envInventory.length > 0 && (
                <Button
                  size="sm"
                  loading={setEnvVarsMutation.isPending}
                  onClick={() =>
                    setEnvVarsMutation.mutate({
                      taskId: agentTask.id,
                      envVars: envDraft,
                    })
                  }
                >
                  <Save className="w-3.5 h-3.5" />
                  Save Values
                </Button>
              )}
            </div>
          </div>

          {envInventory.length === 0 ? (
            <p className="text-xs text-muted-foreground py-6 text-center">
              No environment variables inventoried yet. Run AI Analysis to detect required variables.
            </p>
          ) : (
            <div className="space-y-2.5">
              {envInventory.map((envItem) => (
                <div
                  key={envItem.key}
                  className="rounded-lg border border-border p-3 grid grid-cols-1 md:grid-cols-12 gap-3 items-center"
                >
                  <div className="md:col-span-5 space-y-0.5">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-mono text-xs font-semibold text-foreground">
                        {envItem.key}
                      </span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-secondary border border-border text-muted-foreground uppercase">
                        {envItem.category.replace(/_/g, " ")}
                      </span>
                      {envItem.is_required && (
                        <span className="text-[10px] text-amber-600 dark:text-amber-400 font-medium">
                          Required
                        </span>
                      )}
                    </div>
                    {envItem.description && (
                      <p className="text-[11px] text-muted-foreground">
                        {envItem.description}
                      </p>
                    )}
                  </div>

                  <div className="md:col-span-3 text-[11px] text-muted-foreground">
                    Service: <span className="font-medium text-foreground capitalize">{envItem.target_service}</span>
                    <div>
                      Local: {envItem.has_local_value ? "Present (.env)" : "Not set locally"}
                    </div>
                  </div>

                  <div className="md:col-span-4">
                    <input
                      type="password"
                      value={envDraft[envItem.key] ?? ""}
                      onChange={(e) =>
                        setEnvDraft((prev) => ({
                          ...prev,
                          [envItem.key]: e.target.value,
                        }))
                      }
                      placeholder={
                        envItem.has_local_value
                          ? envItem.masked_value || "Configured locally (override...)"
                          : "Enter variable value..."
                      }
                      className="w-full h-8 px-2.5 text-xs font-mono rounded-lg bg-background border border-input text-foreground"
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* ─── TAB 6: AI ANALYSIS & GOVERNANCE ─── */}
      {activeTab === "ai_analysis" && (
        <div className="space-y-4">
          {checklistEntries.length > 0 && (
            <div className="saas-card rounded-xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-foreground">
                  9-Step Deployment Readiness Checklist
                </h2>
                {agentTask?.project_architecture?.framework && (
                  <span className="text-xs font-mono px-2 py-0.5 rounded bg-secondary border border-border text-foreground">
                    {agentTask.project_architecture.framework}
                  </span>
                )}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
                {checklistEntries.map(([key, item]) => (
                  <div
                    key={key}
                    className="rounded-lg border border-border p-3 flex items-start gap-2.5 text-xs"
                  >
                    <span
                      className={cn(
                        "w-2 h-2 rounded-full mt-1.5 flex-shrink-0",
                        item?.status === "passed" && "bg-emerald-500",
                        item?.status === "failed" && "bg-red-500",
                        item?.status === "blocked" && "bg-red-500",
                        item?.status === "waiting_approval" && "bg-indigo-500",
                        (!item ||
                          item.status === "pending" ||
                          item.status === "not_required") &&
                          "bg-muted-foreground/40"
                      )}
                    />
                    <div className="min-w-0">
                      <div className="font-medium text-foreground">{item?.title}</div>
                      {item?.message && (
                        <div className="text-[11px] text-muted-foreground mt-0.5">
                          {item.message}
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Preserved Governance Controls: Manual Classification, AI Exclusion, Inventory Removal */}
          <ProjectDetailGovernanceSection project={project} />
        </div>
      )}

      {/* ─── TAB 7: ACTIVITY ─── */}
      {activeTab === "activity" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="saas-card rounded-xl p-5 space-y-3">
            <h2 className="text-sm font-semibold text-foreground">
              Status Transitions
            </h2>
            {project.status_history?.length === 0 ? (
              <p className="text-xs text-muted-foreground py-6 text-center">
                No status transitions recorded yet.
              </p>
            ) : (
              <div className="space-y-2.5">
                {project.status_history.map((h) => (
                  <div
                    key={h.id}
                    className="border-b border-border/60 pb-2.5 last:border-0 text-xs flex items-start justify-between gap-3"
                  >
                    <div className="space-y-0.5">
                      <div className="font-medium text-foreground">
                        {h.from_status.replace(/_/g, " ")} →{" "}
                        {h.to_status.replace(/_/g, " ")}
                      </div>
                      {h.reason && (
                        <div className="text-muted-foreground">{h.reason}</div>
                      )}
                    </div>
                    <time className="text-[11px] text-muted-foreground flex-shrink-0">
                      {formatRelativeTime(h.changed_at)}
                    </time>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="saas-card rounded-xl p-5 space-y-3">
            <h2 className="text-sm font-semibold text-foreground">
              Recent Sync Events
            </h2>
            {projectEvents.length === 0 ? (
              <p className="text-xs text-muted-foreground py-6 text-center">
                No recent project-specific sync events.
              </p>
            ) : (
              <div className="space-y-2.5">
                {projectEvents.map((ev) => (
                  <div
                    key={ev.id}
                    className="border-b border-border/60 pb-2.5 last:border-0 text-xs flex items-start justify-between gap-3"
                  >
                    <span className="text-foreground">{ev.message}</span>
                    <time className="text-[11px] text-muted-foreground flex-shrink-0">
                      {formatRelativeTime(ev.created_at)}
                    </time>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* ─── TAB 8: LOGS ─── */}
      {activeTab === "logs" && (
        <div className="saas-card rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <h2 className="text-sm font-semibold text-foreground">
              AI Execution Logs ({filteredLogs.length})
            </h2>
            <div className="flex items-center gap-1.5">
              {(["all", "info", "warning", "error"] as const).map((lvl) => (
                <button
                  key={lvl}
                  type="button"
                  onClick={() => setLogLevelFilter(lvl)}
                  className={cn(
                    "text-xs px-2.5 py-1 rounded-md border capitalize transition-colors",
                    logLevelFilter === lvl
                      ? "bg-primary text-primary-foreground border-primary"
                      : "bg-card text-muted-foreground border-border hover:text-foreground"
                  )}
                >
                  {lvl}
                </button>
              ))}
              {agentTask && (
                <Button size="sm" variant="outline" onClick={() => setShowLogsModal(true)}>
                  Live Stream
                </Button>
              )}
            </div>
          </div>

          {filteredLogs.length === 0 ? (
            <p className="text-xs text-muted-foreground py-8 text-center">
              No execution logs recorded yet for this filter.
            </p>
          ) : (
            <div className="rounded-lg border border-border bg-background/60 p-3 space-y-1.5 font-mono text-xs max-h-[460px] overflow-y-auto">
              {filteredLogs.map((log, i) => (
                <div
                  key={i}
                  className={cn(
                    "flex items-start gap-3 py-1 border-b border-border/40 last:border-0",
                    log.level === "error"
                      ? "text-red-500"
                      : log.level === "warning"
                      ? "text-amber-500"
                      : "text-foreground"
                  )}
                >
                  <span className="text-[11px] text-muted-foreground flex-shrink-0">
                    {new Date(log.timestamp).toLocaleTimeString()}
                  </span>
                  <span className="text-muted-foreground flex-shrink-0">
                    [{log.step}]
                  </span>
                  <span className="break-words">{log.message}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {showPlanModal && agentTask && (
        <PlanReviewModal
          task={agentTask}
          onApprove={() => {
            approveTask.mutate(agentTask.id, {
              onSettled: () => setShowPlanModal(false),
            });
          }}
          onReject={(reason) => {
            rejectTask.mutate(
              { taskId: agentTask.id, reason },
              { onSettled: () => setShowPlanModal(false) }
            );
          }}
          onClose={() => setShowPlanModal(false)}
          isApproving={approveTask.isPending}
          isRejecting={rejectTask.isPending}
        />
      )}

      {showLogsModal && agentTask && (
        <ExecutionLogsModal
          task={agentTask}
          onClose={() => setShowLogsModal(false)}
        />
      )}
    </div>
  );
}

function IdentityCell({
  label,
  value,
}: {
  label: string;
  value: React.ReactNode;
}) {
  return (
    <div className="rounded-lg border border-border/80 bg-background/50 p-3 space-y-1">
      <div className="text-[11px] text-muted-foreground">{label}</div>
      <div className="font-medium text-foreground capitalize">{value}</div>
    </div>
  );
}
