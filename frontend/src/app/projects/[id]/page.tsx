"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowLeft, Github, Globe, HardDrive, RefreshCw,
  ExternalLink, Clock, GitBranch, Archive, RotateCcw,
  Compass, CheckCircle2, XCircle, AlertCircle,
  Rocket, Sparkles, UploadCloud, Terminal, ShieldAlert, Loader2, SlidersHorizontal
} from "lucide-react";
import { useProject, useSyncProject, useArchiveProject, useRestoreProject } from "@/hooks/useProjects";
import {
  useProjectAgentTask,
  useOneClickAgent,
  useApproveAgentTask,
  useRejectAgentTask,
  useRetryAgentTask,
} from "@/hooks/useAgent";
import { PlanReviewModal } from "@/components/agent/PlanReviewModal";
import { ExecutionLogsModal } from "@/components/agent/ExecutionLogsModal";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ProviderBadge } from "@/components/ui/ProviderBadge";
import { LocationBadge } from "@/components/ui/LocationBadge";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { formatRelativeTime } from "@/lib/utils";

interface ProjectDetailPageProps {
  params: { id: string };
}

export default function ProjectDetailPage({ params }: ProjectDetailPageProps) {
  const { id } = params;
  const router = useRouter();

  const { data: project, isLoading, error, refetch: refetchProject } = useProject(id);
  const syncProject = useSyncProject(id);
  const archiveProject = useArchiveProject();
  const restoreProject = useRestoreProject();

  const { data: agentTask } = useProjectAgentTask(id);
  const oneClick = useOneClickAgent();
  const approveTask = useApproveAgentTask();
  const rejectTask = useRejectAgentTask();
  const retryTask = useRetryAgentTask();

  const [showPlanModal, setShowPlanModal] = useState(false);
  const [showLogsModal, setShowLogsModal] = useState(false);
  const [activeMode, setActiveMode] = useState<"github_push" | "deploy_only" | "full_pipeline" | null>(null);

  useEffect(() => {
    if (agentTask?.status === "completed") {
      refetchProject();
    }
  }, [agentTask?.status, refetchProject]);

  if (isLoading) {
    return (
      <div className="space-y-6 max-w-4xl p-6">
        <Skeleton className="h-8 w-64" />
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <Skeleton className="h-48 w-full rounded-xl" />
          <Skeleton className="h-48 w-full rounded-xl" />
          <Skeleton className="h-48 w-full rounded-xl" />
          <Skeleton className="h-48 w-full rounded-xl" />
        </div>
      </div>
    );
  }

  if (error || !project) {
    return (
      <div className="max-w-2xl mx-auto text-center py-20 px-4 space-y-4">
        <div className="inline-flex p-3 rounded-full bg-zinc-800/80 text-zinc-400 mb-2">
          <HardDrive className="w-8 h-8" />
        </div>
        <h2 className="text-xl font-bold text-zinc-100">Project Not Found</h2>
        <p className="text-zinc-500 text-sm max-w-md mx-auto">
          The requested project record could not be found or may have been removed.
        </p>
        <p className="text-xs font-mono text-zinc-600">ID: {id}</p>
        <div className="pt-2">
          <Button variant="outline" size="sm" onClick={() => router.push("/")} className="gap-2">
            <ArrowLeft className="w-4 h-4" /> Back to Dashboard
          </Button>
        </div>
      </div>
    );
  }

  const primaryRepo = project.github_repositories?.[0];
  const primaryDeploy = project.deployments?.find(d => d.is_primary) ?? project.deployments?.[0];
  const primarySource = project.local_sources?.[0];
  const locSource = (primarySource as unknown as { location_source?: string })?.location_source ?? "other";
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
        onSettled: () => setActiveMode(null),
      }
    );
  };

  const checklistItems = agentTask?.checklist ? Object.values(agentTask.checklist).filter(Boolean) : [];
  const passedChecks = checklistItems.filter((i: any) => i?.status === "passed").length;
  const notReqChecks = checklistItems.filter((i: any) => i?.status === "not_required").length;

  return (
    <div className="space-y-6 max-w-4xl p-2 sm:p-6">
      {/* Top Header */}
      <div>
        <Button variant="ghost" size="sm" onClick={() => router.back()} className="mb-4 text-zinc-500 hover:text-zinc-200 gap-1.5 -ml-2">
          <ArrowLeft className="w-4 h-4" /> Back to Projects
        </Button>
        <div className="flex items-start justify-between gap-4 flex-wrap sm:flex-nowrap">
          <div>
            <div className="flex items-center gap-2.5 flex-wrap">
              <h1 className="text-2xl font-bold text-zinc-100">{project.friendly_name}</h1>
              <LocationBadge location={locSource} />
              {project.project_type && (
                <span className="text-[10px] font-semibold tracking-wider uppercase px-2 py-0.5 rounded bg-zinc-800 text-zinc-400 border border-zinc-700/50">
                  {project.project_type}
                </span>
              )}
            </div>
            {primarySource?.local_path ? (
              <p className="text-xs font-mono text-zinc-400 mt-1.5 break-all">
                {primarySource.local_path}
              </p>
            ) : (
              <p className="text-xs text-zinc-500 mt-1.5 italic">
                Local source: Not connected
              </p>
            )}
          </div>
          <div className="flex-shrink-0">
            <StatusBadge status={project.status} size="lg" />
          </div>
        </div>
      </div>

      {/* Actions Bar */}
      <div className="flex items-center gap-2 flex-wrap pb-3 border-b border-zinc-800">
        {primarySource && (!primaryRepo || !primaryDeploy) && (
          <Button
            variant="default"
            size="sm"
            disabled={isAgentBusy}
            loading={isAgentBusy && activeMode === "full_pipeline"}
            onClick={() => triggerOneClick("full_pipeline")}
            className="gap-1.5"
          >
            <Sparkles className="w-4 h-4" />
            {isAgentBusy && activeMode === "full_pipeline" ? "Running..." : "Push & Deploy (1-Click)"}
          </Button>
        )}

        {primarySource && (
          <Button
            variant="secondary"
            size="sm"
            disabled={isAgentBusy}
            loading={isAgentBusy && activeMode === "github_push"}
            onClick={() => triggerOneClick("github_push")}
            className="gap-1.5"
          >
            <UploadCloud className="w-4 h-4" />
            {primaryRepo ? "Push Updates to GitHub" : "Push to GitHub"}
          </Button>
        )}

        <Button
          variant="secondary"
          size="sm"
          disabled={isAgentBusy}
          loading={isAgentBusy && activeMode === "deploy_only"}
          onClick={() => triggerOneClick("deploy_only")}
          className="gap-1.5 text-emerald-300 hover:text-emerald-200"
        >
          <Rocket className="w-4 h-4" />
          {primaryDeploy ? "Redeploy" : "Deploy Now"}
        </Button>

        {primaryRepo ? (
          <Button variant="outline" size="sm" onClick={() => window.open(primaryRepo.html_url, "_blank")} className="gap-1.5">
            <Github className="w-4 h-4" /> Open GitHub
          </Button>
        ) : null}
        {primaryDeploy?.production_url ? (
          <Button variant="outline" size="sm" onClick={() => window.open(primaryDeploy.production_url, "_blank")} className="text-emerald-400 border-emerald-800/50 gap-1.5">
            <Globe className="w-4 h-4" /> Open Live Site
          </Button>
        ) : null}
        <Button variant="outline" size="sm" onClick={() => syncProject.mutate()} loading={syncProject.isPending} className="gap-1.5">
          <RefreshCw className="w-4 h-4" /> Sync Now
        </Button>
        <div className="ml-auto">
          {project.is_archived ? (
            <Button variant="ghost" size="sm" onClick={() => restoreProject.mutate(id)} loading={restoreProject.isPending} className="gap-1.5 text-zinc-400">
              <RotateCcw className="w-4 h-4" /> Restore
            </Button>
          ) : (
            <Button variant="ghost" size="sm" onClick={() => archiveProject.mutate(id)} loading={archiveProject.isPending} className="text-zinc-500 hover:text-zinc-300 gap-1.5">
              <Archive className="w-4 h-4" /> Archive
            </Button>
          )}
        </div>
      </div>

      {/* Live AI Automation & Pipeline Status Banner */}
      {agentTask && (
        <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4 space-y-3">
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <div className="flex items-center gap-2.5 flex-wrap">
              {agentTask.status === "executing" || agentTask.status === "approved" || agentTask.status === "analyzing" ? (
                <Loader2 className="w-4 h-4 text-amber-400 animate-spin" />
              ) : agentTask.status === "completed" ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-400" />
              ) : agentTask.status === "blocked" ? (
                <ShieldAlert className="w-4 h-4 text-red-400" />
              ) : agentTask.status === "failed" ? (
                <XCircle className="w-4 h-4 text-red-400" />
              ) : (
                <Sparkles className="w-4 h-4 text-indigo-400" />
              )}
              <span className="text-sm font-semibold text-zinc-200">
                Automation Status:
              </span>
              <span className="text-xs font-mono uppercase px-2 py-0.5 rounded bg-zinc-800 text-zinc-300 border border-zinc-700">
                {agentTask.status.replace("_", " ")}
              </span>
              {checklistItems.length > 0 && (
                <span className="text-xs font-mono text-zinc-400">
                  {passedChecks}/9 Passed {notReqChecks > 0 ? `(${notReqChecks} N/A)` : ""}
                </span>
              )}
            </div>

            <div className="flex items-center gap-2 flex-wrap">
              <Button variant="ghost" size="sm" onClick={() => setShowPlanModal(true)} className="text-xs gap-1.5">
                <SlidersHorizontal className="w-3.5 h-3.5" /> Plan & Env
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setShowLogsModal(true)} className="text-xs gap-1.5">
                <Terminal className="w-3.5 h-3.5" /> View Logs
              </Button>
              {(agentTask.status === "failed" || agentTask.status === "blocked") && (
                <Button
                  variant="outline"
                  size="sm"
                  loading={retryTask.isPending}
                  onClick={() => retryTask.mutate(agentTask.id)}
                  className="text-xs gap-1.5"
                >
                  <RefreshCw className="w-3.5 h-3.5" /> Retry
                </Button>
              )}
            </div>
          </div>

          {agentTask.error_message && (
            <div className="text-xs text-red-300 bg-red-950/40 border border-red-800/50 rounded-lg p-2.5">
              {agentTask.error_message}
            </div>
          )}

          {agentTask.execution_logs && agentTask.execution_logs.length > 0 && (
            <div className="text-xs font-mono text-zinc-400 bg-zinc-950/60 border border-zinc-800/80 rounded-lg px-3 py-2 truncate">
              Latest: [{agentTask.execution_logs[agentTask.execution_logs.length - 1].step}]{" "}
              {agentTask.execution_logs[agentTask.execution_logs.length - 1].message}
            </div>
          )}
        </div>
      )}

      {/* Info grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* Local Source Details */}
        <DetailSection icon={<HardDrive className="w-4 h-4 text-amber-400" />} title="Local Project Status">
          {primarySource ? (
            <dl className="space-y-2.5">
              <DetailRow label="Location" value={primarySource.local_path} mono />
              <DetailRow label="Git Initialized" value={primarySource.has_git ? "Yes" : "No"} />
              {primarySource.git_branch ? (
                <DetailRow label="Current Branch" value={primarySource.git_branch} mono icon={<GitBranch className="w-3.5 h-3.5" />} />
              ) : null}
              {primarySource.git_remote_url ? (
                <DetailRow label="Remote Origin" value={primarySource.git_remote_url} mono truncate />
              ) : (
                <DetailRow label="Remote Origin" value="None configured" />
              )}
              {primarySource.detected_frameworks?.length > 0 ? (
                <DetailRow label="Frameworks" value={primarySource.detected_frameworks.join(", ")} />
              ) : null}
              {primarySource.detected_languages?.length > 0 ? (
                <DetailRow label="Languages" value={primarySource.detected_languages.join(", ")} />
              ) : null}
              <DetailRow
                label="Last Scanned"
                value={primarySource.last_scanned_at ? formatRelativeTime(primarySource.last_scanned_at) : "Never"}
              />
            </dl>
          ) : (
            <div className="text-sm text-zinc-500 space-y-1">
              <p className="font-medium text-amber-400">Local Source: Not connected</p>
              <p className="text-xs">No local directory linked to this project record.</p>
            </div>
          )}
        </DetailSection>

        {/* GitHub Repository Details */}
        <DetailSection icon={<Github className="w-4 h-4 text-zinc-300" />} title="GitHub Integration">
          {primaryRepo ? (
            <dl className="space-y-2.5">
              <DetailRow label="Repository" value={primaryRepo.name} mono link={primaryRepo.html_url} />
              <DetailRow label="Owner" value={primaryRepo.owner} />
              <DetailRow label="Visibility" value={primaryRepo.is_private ? "Private" : "Public"} />
              <DetailRow label="Default Branch" value={primaryRepo.default_branch} mono />
              {primaryRepo.primary_language ? (
                <DetailRow label="Language" value={primaryRepo.primary_language} />
              ) : null}
              {primaryRepo.pushed_at ? (
                <DetailRow label="Last Push" value={formatRelativeTime(primaryRepo.pushed_at)} icon={<Clock className="w-3.5 h-3.5" />} />
              ) : null}
            </dl>
          ) : (
            <div className="text-sm text-zinc-500 space-y-1">
              <p className="font-medium text-zinc-400">GitHub: Not found</p>
              <p className="text-xs">No active GitHub repository linked to this project.</p>
            </div>
          )}
        </DetailSection>

        {/* Deployments Section */}
        <DetailSection
          icon={<Globe className="w-4 h-4 text-emerald-400" />}
          title={`Deployment Information${project.deployments?.length > 1 ? ` (${project.deployments.length})` : ""}`}
        >
          {(!project.deployments || project.deployments.length === 0) ? (
            <div className="text-sm text-zinc-500 space-y-1">
              <p className="font-medium text-zinc-400">Not Deployed</p>
              <p className="text-xs">No deployment verified on any connected provider account.</p>
            </div>
          ) : (
            <div className="space-y-4">
              {project.deployments.map((dep, idx) => (
                <div key={dep.id} className={idx > 0 ? "pt-4 border-t border-zinc-800" : ""}>
                  <div className="flex items-center gap-2 mb-2 flex-wrap">
                    <ProviderBadge provider={dep.provider} />
                    <span className={`text-xs font-medium px-1.5 py-0.5 rounded ${
                      ["ready", "live", "active"].includes(dep.status)
                        ? "bg-emerald-500/10 text-emerald-400"
                        : "bg-zinc-800 text-zinc-400"
                    }`}>
                      {dep.status}
                    </span>
                    <span className={`text-[10px] font-semibold px-1.5 py-0.5 rounded uppercase tracking-wider ${
                      dep.deployment_type === "frontend"
                        ? "bg-sky-500/10 text-sky-400 border border-sky-500/20"
                        : "bg-purple-500/10 text-purple-400 border border-purple-500/20"
                    }`}>
                      {dep.deployment_type || "frontend"}
                    </span>
                    {dep.is_primary && (
                      <span className="text-[10px] bg-indigo-500/20 text-indigo-400 border border-indigo-500/30 rounded px-1 font-semibold">PRIMARY</span>
                    )}
                  </div>
                  <dl className="space-y-2">
                    {dep.provider_account_display?.display_name ? (
                      <DetailRow label="Account" value={dep.provider_account_display.display_name} />
                    ) : dep.provider_account_email ? (
                      <DetailRow label="Account" value={dep.provider_account_email} />
                    ) : null}
                    <DetailRow label="Provider Project" value={dep.provider_project_name} mono />
                    {dep.production_url ? (
                      <DetailRow label="Live URL" value={dep.production_url} link={dep.production_url} />
                    ) : null}
                    {dep.production_domain ? (
                      <DetailRow label="Domain" value={dep.production_domain} mono />
                    ) : null}
                    {dep.deployed_at ? (
                      <DetailRow label="Last Deploy" value={formatRelativeTime(dep.deployed_at)} icon={<Clock className="w-3.5 h-3.5" />} />
                    ) : null}
                    {dep.commit_sha ? (
                      <DetailRow label="Commit" value={dep.commit_sha.slice(0, 8)} mono />
                    ) : null}
                  </dl>
                </div>
              ))}
            </div>
          )}
        </DetailSection>

        {/* Sync & Health */}
        <DetailSection icon={<RefreshCw className="w-4 h-4 text-indigo-400" />} title="Sync Status">
          <dl className="space-y-2.5">
            <DetailRow label="Last Synced" value={project.last_synced_at ? formatRelativeTime(project.last_synced_at) : "Never"} />
            <DetailRow label="Last Successful" value={project.last_successful_sync_at ? formatRelativeTime(project.last_successful_sync_at) : "Never"} />
            <DetailRow label="Project Classification" value={project.status.replace("_", " ").toUpperCase()} />
            {project.sync_error ? (
              <div className="text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded p-2.5 mt-2">
                <span className="font-medium block mb-0.5">Sync Alert:</span>
                {project.sync_error}
              </div>
            ) : null}
          </dl>
        </DetailSection>
      </div>

      {/* Detection & Mapping Details (if any mappings exist) */}
      {project.repository_mappings && project.repository_mappings.length > 0 && (
        <DetailSection icon={<Compass className="w-4 h-4 text-violet-400" />} title="Detection & Repository Mapping">
          <div className="space-y-3">
            {project.repository_mappings.map((mapping) => (
              <div key={mapping.id} className="p-3 rounded-lg bg-zinc-800/40 border border-zinc-700/50 flex items-center justify-between gap-3 text-xs flex-wrap sm:flex-nowrap">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-zinc-200">{mapping.repository?.full_name || mapping.repository?.name}</span>
                    <span className="text-[10px] bg-zinc-700 text-zinc-300 px-1.5 py-0.5 rounded font-mono">
                      {Math.round(mapping.confidence * 100)}% Match
                    </span>
                    {mapping.is_confirmed ? (
                      <span className="flex items-center gap-1 text-emerald-400 text-[10px]">
                        <CheckCircle2 className="w-3 h-3" /> Confirmed
                      </span>
                    ) : mapping.is_rejected ? (
                      <span className="flex items-center gap-1 text-zinc-500 text-[10px]">
                        <XCircle className="w-3 h-3" /> Rejected
                      </span>
                    ) : (
                      <span className="flex items-center gap-1 text-amber-400 text-[10px]">
                        <AlertCircle className="w-3 h-3" /> Needs Review
                      </span>
                    )}
                  </div>
                  {mapping.match_reason && (
                    <p className="text-zinc-400">{mapping.match_reason}</p>
                  )}
                  <p className="text-[10px] text-zinc-500 font-mono">Method: {mapping.match_method}</p>
                </div>
              </div>
            ))}
          </div>
        </DetailSection>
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

// ── Sub-components ────────────────────────────────────────────────────────

function DetailSection({ icon, title, children }: {
  icon: React.ReactNode;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5">
      <div className="flex items-center gap-2 mb-4">
        {icon}
        <h3 className="text-sm font-semibold text-zinc-300 uppercase tracking-wide">{title}</h3>
      </div>
      {children}
    </div>
  );
}

function DetailRow({ label, value, mono, link, icon, truncate }: {
  label: string;
  value: string | null | undefined;
  mono?: boolean;
  link?: string;
  icon?: React.ReactNode;
  truncate?: boolean;
}) {
  if (!value) return null;
  return (
    <div className="flex items-start gap-2 justify-between">
      <dt className="text-xs text-zinc-500 flex-shrink-0 min-w-[80px]">{label}</dt>
      <dd className={`text-sm text-zinc-200 text-right ${mono ? "font-mono" : ""} ${truncate ? "truncate max-w-[200px]" : ""}`}>
        {link ? (
          <a href={link} target="_blank" rel="noopener noreferrer" className="text-indigo-400 hover:text-indigo-300 flex items-center gap-1 justify-end">
            {icon}{value}<ExternalLink className="w-3 h-3" />
          </a>
        ) : (
          <span className="flex items-center gap-1 justify-end">{icon}{value}</span>
        )}
      </dd>
    </div>
  );
}

