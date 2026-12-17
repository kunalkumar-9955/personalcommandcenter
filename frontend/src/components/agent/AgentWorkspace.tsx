"use client";

import { useState, useMemo } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  Sparkles,
  Search,
  Github,
  Rocket,
  ShieldAlert,
  CheckCircle2,
  Loader2,
  RefreshCw,
  ExternalLink,
  Terminal,
  Ban,
  XCircle,
  Clock,
  Play,
  AlertCircle,
  Database,
  ChevronDown,
  ChevronUp,
  Wrench,
  Undo2,
} from "lucide-react";
import {
  useAgentOverview,
  useAgentTasks,
  useAnalyzeProject,
  useApproveAgentTask,
  useRejectAgentTask,
  useRetryAgentTask,
  useCancelAgentTask,
  useRestoreAgentTask,
  useFixAgentTask,
  useFixAllProjects,
  useRollbackAgentTask,
} from "@/hooks/useAgent";
import { AgentTask, AgentOverview, ChecklistItem } from "@/types";
import { PlanReviewModal } from "@/components/agent/PlanReviewModal";
import { ExecutionLogsModal } from "@/components/agent/ExecutionLogsModal";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Tabs, TabItem } from "@/components/ui/Tabs";
import { ProviderBadge } from "@/components/ui/ProviderBadge";
import { cn, formatRelativeTime } from "@/lib/utils";
import { api } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";

const STATUS_CFG: Record<
  string,
  { label: string; color: string; icon: React.ElementType }
> = {
  draft: { label: "Draft", color: "bg-secondary text-muted-foreground border-border", icon: Clock },
  pending: { label: "Pending", color: "bg-secondary text-muted-foreground border-border", icon: Clock },
  analyzing: {
    label: "Analyzing",
    color: "bg-blue-500/10 text-blue-600 dark:text-blue-400 border-blue-500/25",
    icon: Loader2,
  },
  pending_approval: {
    label: "Needs Approval",
    color: "bg-indigo-500/10 text-indigo-600 dark:text-indigo-300 border-indigo-500/25",
    icon: AlertCircle,
  },
  waiting_approval: {
    label: "Needs Approval",
    color: "bg-indigo-500/10 text-indigo-600 dark:text-indigo-300 border-indigo-500/25",
    icon: AlertCircle,
  },
  approved: {
    label: "Queued",
    color: "bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 border-indigo-500/25",
    icon: Play,
  },
  executing: {
    label: "Executing",
    color: "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/25",
    icon: Loader2,
  },
  completed: {
    label: "Completed",
    color: "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/25",
    icon: CheckCircle2,
  },
  failed: {
    label: "Failed",
    color: "bg-red-500/10 text-red-600 dark:text-red-400 border-red-500/25",
    icon: XCircle,
  },
  blocked: {
    label: "Blocked",
    color: "bg-red-500/15 text-red-600 dark:text-red-300 border-red-500/30",
    icon: ShieldAlert,
  },
  rejected: {
    label: "Rejected",
    color: "bg-secondary text-muted-foreground border-border",
    icon: Ban,
  },
  cancelled: {
    label: "Cancelled",
    color: "bg-secondary text-muted-foreground border-border",
    icon: Ban,
  },
};

function AgentStatusBadge({ status }: { status: string }) {
  const cfg = STATUS_CFG[status] ?? STATUS_CFG.pending;
  const Icon = cfg.icon;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full border font-medium whitespace-nowrap",
        cfg.color
      )}
    >
      <Icon
        className={cn(
          "w-3 h-3",
          (status === "analyzing" || status === "executing") && "animate-spin"
        )}
      />
      {cfg.label}
    </span>
  );
}

const OVERVIEW_CARDS: Array<{
  label: string;
  key: keyof AgentOverview;
  filterValue: string;
  icon: React.ElementType;
  toneClass: string;
}> = [
  {
    label: "Missing GitHub",
    key: "missing_github",
    filterValue: "all",
    icon: Github,
    toneClass: "text-blue-600 dark:text-blue-400 bg-blue-500/10",
  },
  {
    label: "Missing Deploy",
    key: "missing_deployment",
    filterValue: "all",
    icon: Rocket,
    toneClass: "text-amber-600 dark:text-amber-400 bg-amber-500/10",
  },
  {
    label: "Needs Approval",
    key: "waiting_approval",
    filterValue: "waiting_approval",
    icon: AlertCircle,
    toneClass: "text-indigo-600 dark:text-indigo-400 bg-indigo-500/10",
  },
  {
    label: "Executing",
    key: "currently_executing",
    filterValue: "executing",
    icon: Loader2,
    toneClass: "text-amber-600 dark:text-amber-400 bg-amber-500/10",
  },
  {
    label: "Completed",
    key: "completed",
    filterValue: "fully_deployed",
    icon: CheckCircle2,
    toneClass: "text-emerald-600 dark:text-emerald-400 bg-emerald-500/10",
  },
  {
    label: "Failed",
    key: "failed",
    filterValue: "failed",
    icon: XCircle,
    toneClass: "text-red-600 dark:text-red-400 bg-red-500/10",
  },
  {
    label: "Blocked",
    key: "blocked",
    filterValue: "blocked",
    icon: ShieldAlert,
    toneClass: "text-red-600 dark:text-red-400 bg-red-500/10",
  },
];

function TaskRow({
  task,
  onReview,
  onApprove,
  onLogs,
  onRetry,
  onCancel,
  onRestore,
  onFix,
  onRollback,
  isApproving,
}: {
  task: AgentTask;
  onReview: (t: AgentTask) => void;
  onApprove: (id: string) => void;
  onLogs: (t: AgentTask) => void;
  onRetry: (id: string) => void;
  onCancel: (id: string) => void;
  onRestore: (id: string) => void;
  onFix: (id: string) => void;
  onRollback: (id: string) => void;
  isApproving: boolean;
}) {
  const [showTimeline, setShowTimeline] = useState(false);

  const isExcludedOrCancelled = task.is_excluded || task.status === "cancelled";
  const canApprove =
    !isExcludedOrCancelled &&
    (task.status === "pending_approval" || task.status === "waiting_approval") &&
    !task.has_critical_secrets;
  const canRetry =
    !isExcludedOrCancelled && (task.status === "failed" || task.status === "rejected");
  const canCancel =
    !isExcludedOrCancelled &&
    [
      "pending",
      "draft",
      "analyzing",
      "pending_approval",
      "waiting_approval",
      "approved",
      "blocked",
      "failed",
    ].includes(task.status);
  const canFix =
    !isExcludedOrCancelled &&
    ["draft", "pending_approval", "approved", "blocked", "failed", "completed"].includes(task.status);
  const canRollback = Boolean(task.result_details?.repair_session?.session_id);
  const hasLogs =
    (task.execution_logs && task.execution_logs.length > 0) ||
    ["executing", "completed", "failed"].includes(task.status);

  const checklistEntries = task.checklist
    ? (Object.entries(task.checklist).filter(([, v]) => Boolean(v)) as Array<
        [string, ChecklistItem]
      >)
    : [];
  const passedCount = checklistEntries.filter(([, i]) => i.status === "passed").length;
  const notReqCount = checklistEntries.filter(([, i]) => i.status === "not_required").length;
  const totalSteps = checklistEntries.length || 9;
  const progressPct = Math.round(((passedCount + notReqCount) / Math.max(totalSteps, 1)) * 100);

  return (
    <div
      className={cn(
        "saas-card rounded-xl overflow-hidden transition-colors",
        isExcludedOrCancelled && "opacity-75"
      )}
    >
      <div className="p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="flex-1 min-w-0 space-y-2">
          <div className="flex items-center gap-2 flex-wrap">
            <Link
              href={`/projects/${task.project_id}`}
              className="text-sm font-semibold text-foreground hover:text-primary transition-colors truncate max-w-[240px]"
            >
              {task.project_name}
            </Link>
            <AgentStatusBadge status={task.status} />
            {task.is_excluded && (
              <span className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full bg-secondary text-muted-foreground border border-border font-medium">
                <Ban className="w-3 h-3" /> Excluded
              </span>
            )}
            {task.deployment_status === "fully_deployed" && (
              <span className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/25 font-medium">
                <CheckCircle2 className="w-3 h-3" /> Fully Deployed
              </span>
            )}
            {task.deployment_status === "partially_deployed" && (
              <span className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-700 dark:text-amber-400 border border-amber-500/25 font-medium">
                <Clock className="w-3 h-3" /> Partial
              </span>
            )}
            {task.has_critical_secrets && (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-red-500/15 text-red-600 dark:text-red-400 border border-red-500/30 font-medium">
                Critical Secrets Detected
              </span>
            )}
          </div>

          <div className="flex items-center gap-3 flex-wrap text-xs text-muted-foreground">
            {task.framework && (
              <span className="font-mono text-[11px] px-1.5 py-0.5 rounded bg-secondary border border-border text-foreground">
                {task.framework}
              </span>
            )}
            {task.github_repo_url || task.result_details?.github_repo_url ? (
              <a
                href={task.github_repo_url || task.result_details?.github_repo_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-foreground hover:text-primary hover:underline"
              >
                <Github className="w-3 h-3" />
                {task.target_repo || "Repository"}
              </a>
            ) : task.target_repo ? (
              <span className="inline-flex items-center gap-1">
                <Github className="w-3 h-3" />
                {task.target_repo}
              </span>
            ) : null}

            {task.target_provider && task.target_provider !== "none" && (
              <ProviderBadge provider={task.target_provider} />
            )}

            {task.result_details?.frontend_live_url && (
              <a
                href={task.result_details.frontend_live_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400 hover:underline"
              >
                <ExternalLink className="w-3 h-3" />
                Frontend Live
              </a>
            )}
            {task.result_details?.backend_live_url && (
              <a
                href={task.result_details.backend_live_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400 hover:underline"
              >
                <ExternalLink className="w-3 h-3" />
                Backend Live
              </a>
            )}
            {!task.result_details?.frontend_live_url && task.live_url && (
              <a
                href={task.live_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400 hover:underline"
              >
                <ExternalLink className="w-3 h-3" />
                Live
              </a>
            )}
            {task.project_architecture?.database_details?.has_database && (
              <span className="inline-flex items-center gap-1 text-emerald-700 dark:text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 px-1.5 py-0.5 rounded text-[11px]">
                <Database className="w-3 h-3" />
                {task.project_architecture.database_details.technology}
              </span>
            )}
          </div>

          <div className="flex items-center gap-3 flex-wrap">
            {checklistEntries.length > 0 && (
              <div className="flex items-center gap-2 min-w-[190px]">
                <div className="w-24 h-1.5 rounded-full bg-secondary overflow-hidden">
                  <div
                    className="h-full bg-primary rounded-full transition-all"
                    style={{ width: `${progressPct}%` }}
                  />
                </div>
                <span className="text-[11px] font-mono text-muted-foreground tabular-nums">
                  {passedCount}/{totalSteps} steps
                </span>
              </div>
            )}
            {task.local_path && (
              <span
                className="text-[11px] text-muted-foreground font-mono truncate max-w-md"
                title={task.local_path}
              >
                {task.local_path}
              </span>
            )}
            <span className="text-[11px] text-muted-foreground">
              Updated {formatRelativeTime(task.updated_at)}
            </span>
          </div>

          {task.error_message && (
            <div className="text-xs text-red-600 dark:text-red-400 bg-red-500/10 border border-red-500/20 rounded-lg px-3 py-1.5">
              {task.error_message}
            </div>
          )}
        </div>

        <div className="flex items-center gap-1.5 flex-wrap justify-start lg:justify-end flex-shrink-0">
          {(checklistEntries.length > 0 || (task.execution_logs?.length ?? 0) > 0) && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setShowTimeline((v) => !v)}
            >
              {showTimeline ? (
                <ChevronUp className="w-3.5 h-3.5" />
              ) : (
                <ChevronDown className="w-3.5 h-3.5" />
              )}
              Timeline
            </Button>
          )}

          {(task.status === "pending_approval" || task.status === "waiting_approval") && (
            <Button variant="outline" size="sm" onClick={() => onReview(task)}>
              Review Plan
            </Button>
          )}

          {canApprove && (
            <Button
              size="sm"
              loading={isApproving}
              onClick={() => onApprove(task.id)}
            >
              <Play className="w-3.5 h-3.5" />
              Approve
            </Button>
          )}

          {canFix && (
            <Button variant="outline" size="sm" onClick={() => onFix(task.id)}>
              <Wrench className="w-3.5 h-3.5" />
              Fix Now
            </Button>
          )}

          {canRollback && (
            <Button variant="outline" size="sm" onClick={() => onRollback(task.id)}>
              <Undo2 className="w-3.5 h-3.5" />
              Rollback
            </Button>
          )}

          {hasLogs && (
            <Button variant="ghost" size="sm" onClick={() => onLogs(task)}>
              <Terminal className="w-3.5 h-3.5" />
              Logs
            </Button>
          )}

          {isExcludedOrCancelled ? (
            <Button
              variant="outline"
              size="sm"
              onClick={() => onRestore(task.id)}
              className="text-primary border-primary/30"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Restore
            </Button>
          ) : (
            <>
              {canRetry && (
                <Button variant="outline" size="sm" onClick={() => onRetry(task.id)}>
                  <RefreshCw className="w-3.5 h-3.5" />
                  Retry
                </Button>
              )}
              {canCancel && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => onCancel(task.id)}
                  className="text-muted-foreground hover:text-red-500"
                  title="Cancel and exclude from automation queue"
                >
                  <Ban className="w-3.5 h-3.5" />
                  Cancel
                </Button>
              )}
            </>
          )}
        </div>
      </div>

      {showTimeline && (
        <div className="border-t border-border bg-secondary/25 px-4 py-3 space-y-3">
          {checklistEntries.length > 0 && (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
              {checklistEntries.map(([key, step]) => (
                <div
                  key={key}
                  className="flex items-start gap-2 rounded-lg bg-card border border-border/80 px-2.5 py-2 text-xs"
                >
                  <span
                    className={cn(
                      "w-2 h-2 rounded-full mt-1.5 flex-shrink-0",
                      step.status === "passed" && "bg-emerald-500",
                      step.status === "failed" && "bg-red-500",
                      step.status === "blocked" && "bg-red-500",
                      step.status === "running" && "bg-amber-500 animate-pulse",
                      step.status === "waiting_approval" && "bg-indigo-500",
                      (step.status === "pending" || step.status === "not_required") &&
                        "bg-muted-foreground/40"
                    )}
                  />
                  <div className="min-w-0">
                    <div className="font-medium text-foreground truncate">
                      {step.title}
                    </div>
                    {step.message && (
                      <div className="text-[11px] text-muted-foreground truncate">
                        {step.message}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          {task.execution_logs && task.execution_logs.length > 0 && (
            <div className="rounded-lg border border-border bg-card p-3 space-y-1.5">
              <div className="flex items-center justify-between text-[11px] text-muted-foreground font-medium">
                <span>Latest Execution Logs</span>
                <button
                  type="button"
                  onClick={() => onLogs(task)}
                  className="text-primary hover:underline"
                >
                  Open full viewer
                </button>
              </div>
              <div className="space-y-1 font-mono text-[11px]">
                {task.execution_logs.slice(-5).map((log, idx) => (
                  <div
                    key={idx}
                    className={cn(
                      "flex items-start gap-2 truncate",
                      log.level === "error"
                        ? "text-red-500"
                        : log.level === "warning"
                        ? "text-amber-500"
                        : "text-foreground"
                    )}
                  >
                    <span className="text-muted-foreground/70 flex-shrink-0">
                      [{log.step}]
                    </span>
                    <span className="truncate">{log.message}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function AgentWorkspace({
  title = "AI Deployment Agent",
  subtitle = "Analyse project architecture, approve deployment plans, and monitor live automation execution.",
  initialFilter = "all",
}: {
  title?: string;
  subtitle?: string;
  initialFilter?: string;
}) {
  const searchParams = useSearchParams();
  const urlStatus = searchParams.get("status");
  const [activeFilter, setActiveFilter] = useState(urlStatus || initialFilter);
  const [search, setSearch] = useState("");
  const [reviewTask, setReviewTask] = useState<AgentTask | null>(null);
  const [logsTask, setLogsTask] = useState<AgentTask | null>(null);

  const { data: overview, isLoading: overviewLoading } = useAgentOverview();
  const analyzeAll = useAnalyzeProject();
  const approve = useApproveAgentTask();
  const reject = useRejectAgentTask();
  const retry = useRetryAgentTask();
  const cancel = useCancelAgentTask();
  const restore = useRestoreAgentTask();
  const fixTask = useFixAgentTask();
  const fixAll = useFixAllProjects();
  const rollbackTask = useRollbackAgentTask();

  const taskParams = useMemo(() => {
    const params: Record<string, string | undefined> = {};
    if (search) params.search = search;
    if (activeFilter === "executing") params.status = "executing";
    else if (activeFilter === "waiting_approval") params.status = "pending_approval";
    else if (activeFilter === "blocked") params.status = "blocked";
    else if (activeFilter === "failed") params.status = "failed";
    else if (activeFilter === "cancelled") params.status = "cancelled";
    return params;
  }, [activeFilter, search]);

  const { data: allTasks, isLoading: tasksLoading } = useAgentTasks(taskParams);
  const compatibilityQuery = useQuery({
    queryKey: ["cloudflare-compatibility"],
    queryFn: async () => (await api.agent.getCloudflareCompatibility()).data,
  });
  const qc = useQueryClient();
  const deployEligible = useMutation({
    mutationFn: () => api.agent.deployEligible(),
    onSuccess: (response) => {
      const report = response.data?.report || [];
      toast.success(`Cloudflare deployment report ready: ${report.length} project(s) evaluated`);
      qc.invalidateQueries({ queryKey: ["cloudflare-compatibility"] });
      qc.invalidateQueries({ queryKey: ["agent-overview"] });
    },
  });

  const tasks = useMemo(() => {
    if (!allTasks) return [];
    if (activeFilter === "queue") {
      return allTasks.filter((t) =>
        [
          "pending",
          "draft",
          "analyzing",
          "pending_approval",
          "waiting_approval",
          "approved",
          "executing",
          "failed",
          "blocked",
        ].includes(t.status) && !t.is_excluded
      );
    }
    if (activeFilter === "fully_deployed") {
      return allTasks.filter((t) => t.deployment_status === "fully_deployed");
    }
    if (activeFilter === "partially_deployed") {
      return allTasks.filter((t) => t.deployment_status === "partially_deployed");
    }
    if (activeFilter === "cancelled") {
      return allTasks.filter((t) => t.is_excluded || t.status === "cancelled");
    }
    return allTasks;
  }, [allTasks, activeFilter]);

  const tabItems: TabItem[] = [
    { id: "all", label: "All Active" },
    { id: "queue", label: "Deployment Queue" },
    {
      id: "waiting_approval",
      label: "Needs Approval",
      count: overview?.waiting_approval,
    },
    {
      id: "executing",
      label: "Executing",
      count: overview?.currently_executing,
    },
    { id: "failed", label: "Failed", count: overview?.failed },
    { id: "blocked", label: "Blocked", count: overview?.blocked },
    { id: "fully_deployed", label: "Completed", count: overview?.completed },
    { id: "cancelled", label: "Excluded / Cancelled" },
  ];

  const executingCount = overview?.currently_executing ?? 0;
  const approvalCount = overview?.waiting_approval ?? 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <h1 className="text-xl sm:text-2xl font-semibold text-foreground tracking-tight">
              {title}
            </h1>
            <span
              className={cn(
                "inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-0.5 rounded-full border",
                executingCount > 0
                  ? "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/25"
                  : approvalCount > 0
                  ? "bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 border-indigo-500/25"
                  : "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/25"
              )}
            >
              <span
                className={cn(
                  "w-1.5 h-1.5 rounded-full",
                  executingCount > 0
                    ? "bg-amber-500 animate-pulse"
                    : approvalCount > 0
                    ? "bg-indigo-500"
                    : "bg-emerald-500"
                )}
              />
              {executingCount > 0
                ? `Executing ${executingCount} task${executingCount > 1 ? "s" : ""}`
                : approvalCount > 0
                ? `${approvalCount} awaiting approval`
                : "Agent Ready"}
            </span>
          </div>
          <p className="text-xs sm:text-sm text-muted-foreground mt-1">
            {subtitle}
          </p>
        </div>

        <Button
          size="sm"
          loading={analyzeAll.isPending}
          onClick={() => analyzeAll.mutate({ all: true })}
        >
          <Sparkles className="w-3.5 h-3.5" />
          Analyse All Projects
        </Button>
        <Button
          size="sm"
          variant="outline"
          loading={fixAll.isPending}
          onClick={() => fixAll.mutate()}
        >
          <Wrench className="w-3.5 h-3.5" />
          Fix All Fixable Errors
        </Button>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
        {OVERVIEW_CARDS.map((card) => {
          const Icon = card.icon;
          const value = overview?.[card.key] ?? 0;
          return (
            <button
              key={card.key}
              type="button"
              onClick={() => setActiveFilter(card.filterValue)}
              className="saas-card-interactive rounded-xl p-3.5 text-left"
            >
              <div className="flex items-center justify-between mb-2">
                <div
                  className={cn(
                    "w-7 h-7 rounded-lg flex items-center justify-center",
                    card.toneClass
                  )}
                >
                  <Icon
                    className={cn(
                      "w-3.5 h-3.5",
                      card.key === "currently_executing" &&
                        value > 0 &&
                        "animate-spin"
                    )}
                  />
                </div>
              </div>
              <div className="text-xl font-semibold text-foreground tabular-nums">
                {overviewLoading ? "—" : value}
              </div>
              <div className="text-[11px] text-muted-foreground mt-0.5 truncate">
                {card.label}
              </div>
            </button>
          );
        })}
      </div>

      <section className="saas-card rounded-xl p-4 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-foreground">Cloudflare Free Compatibility</h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              Default provider: Cloudflare · Free-only policy · Paid upgrades disabled
            </p>
          </div>
          <Button
            size="sm"
            variant="outline"
            loading={deployEligible.isPending}
            onClick={() => deployEligible.mutate()}
          >
            <Rocket className="w-3.5 h-3.5" />
            Deploy Eligible Projects
          </Button>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2">
          {[
            ["total", "Analysed"],
            ["compatible", "Free Compatible"],
            ["changes", "Requires Changes"],
            ["not_compatible", "Not Compatible"],
            ["paid_required", "Paid Required"],
            ["needs_configuration", "Needs Config"],
            ["successful", "Deployed"],
            ["failed", "Failed"],
          ].map(([key, label]) => (
            <div key={key} className="rounded-lg border border-border/70 p-3">
              <div className="text-lg font-semibold text-foreground">
                {(compatibilityQuery.data?.counts as Record<string, number> | undefined)?.[key] ?? 0}
              </div>
              <div className="text-[10px] text-muted-foreground">{label}</div>
            </div>
          ))}
        </div>

        {(compatibilityQuery.data?.projects as Array<Record<string, unknown>> | undefined)?.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-border text-left text-muted-foreground">
                  <th className="py-2 pr-3">Project</th>
                  <th className="py-2 pr-3">Frontend</th>
                  <th className="py-2 pr-3">Backend</th>
                  <th className="py-2 pr-3">Database</th>
                  <th className="py-2 pr-3">Compatibility</th>
                  <th className="py-2 pr-3">Blocking Reason / Alternative</th>
                </tr>
              </thead>
              <tbody>
                {(compatibilityQuery.data.projects as Array<Record<string, unknown>>).map((item) => (
                  <tr key={String(item.project_id)} className="border-b border-border/60 align-top">
                    <td className="py-2 pr-3 font-medium text-foreground">{String(item.project_name)}</td>
                    <td className="py-2 pr-3 text-muted-foreground">{String(item.frontend)}</td>
                    <td className="py-2 pr-3 text-muted-foreground">{String(item.backend)}</td>
                    <td className="py-2 pr-3 text-muted-foreground">{String(item.database)}</td>
                    <td className="py-2 pr-3">{String(item.status)}</td>
                    <td className="py-2 pr-3 text-muted-foreground">
                      {String(item.reason)}
                      {item.alternative_provider ? ` Alternative: ${String(item.alternative_provider)} (${String(item.alternative_tier)})` : ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">No eligible project analysis is available yet.</p>
        )}
      </section>

      <div className="space-y-3">
        <Tabs
          items={tabItems}
          value={activeFilter}
          onChange={setActiveFilter}
        />

        <div className="flex items-center justify-between gap-3 flex-wrap">
          <div className="w-full max-w-md">
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search automation tasks by project, framework, or repo..."
              leftIcon={<Search className="w-3.5 h-3.5" />}
            />
          </div>
          <span className="text-xs text-muted-foreground tabular-nums">
            {tasks.length} task{tasks.length !== 1 ? "s" : ""}
          </span>
        </div>
      </div>

      <div className="space-y-2.5">
        {tasksLoading ? (
          <div className="saas-card rounded-xl flex items-center justify-center py-14 text-muted-foreground text-sm">
            <Loader2 className="w-5 h-5 animate-spin mr-2" />
            Loading automation tasks…
          </div>
        ) : tasks.length === 0 ? (
          <div className="saas-card rounded-xl flex flex-col items-center justify-center py-16 text-center px-6">
            <Sparkles className="w-8 h-8 text-muted-foreground mb-3" />
            <p className="text-sm font-medium text-foreground mb-1">
              No tasks in this view
            </p>
            <p className="text-xs text-muted-foreground">
              Click &ldquo;Analyse All Projects&rdquo; or switch filter tabs above.
            </p>
          </div>
        ) : (
          tasks.map((task) => (
            <TaskRow
              key={task.id}
              task={task}
              onReview={setReviewTask}
              onApprove={(id) => approve.mutate(id)}
              onLogs={setLogsTask}
              onRetry={(id) => retry.mutate(id)}
              onCancel={(id) => cancel.mutate(id)}
              onRestore={(id) => restore.mutate(id)}
              onFix={(id) => fixTask.mutate(id)}
              onRollback={(id) => rollbackTask.mutate(id)}
              isApproving={approve.isPending}
            />
          ))
        )}
      </div>

      {reviewTask && (
        <PlanReviewModal
          task={reviewTask}
          onApprove={() => {
            approve.mutate(reviewTask.id, {
              onSettled: () => setReviewTask(null),
            });
          }}
          onReject={(reason) => {
            reject.mutate(
              { taskId: reviewTask.id, reason },
              { onSettled: () => setReviewTask(null) }
            );
          }}
          onClose={() => setReviewTask(null)}
          isApproving={approve.isPending}
          isRejecting={reject.isPending}
        />
      )}

      {logsTask && (
        <ExecutionLogsModal
          task={logsTask}
          onClose={() => setLogsTask(null)}
        />
      )}
    </div>
  );
}
