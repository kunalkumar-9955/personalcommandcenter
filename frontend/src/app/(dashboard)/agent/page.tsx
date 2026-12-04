"use client";

import { useState, useMemo } from "react";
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
  ChevronDown,
  Database,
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
} from "@/hooks/useAgent";
import { AgentTask, AgentOverview, AgentTaskStatus } from "@/types";
import { PlanReviewModal } from "@/components/agent/PlanReviewModal";
import { ExecutionLogsModal } from "@/components/agent/ExecutionLogsModal";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/utils";

// ─── Status Badge ─────────────────────────────────────────────────────────────

const STATUS_CFG: Record<
  string,
  { label: string; color: string; icon: React.ElementType }
> = {
  draft: { label: "Draft", color: "bg-zinc-800 text-zinc-400", icon: Clock },
  pending: { label: "Pending", color: "bg-zinc-800 text-zinc-400", icon: Clock },
  analyzing: { label: "Analyzing", color: "bg-blue-900/40 text-blue-400", icon: Loader2 },
  pending_approval: {
    label: "Needs Approval",
    color: "bg-indigo-900/40 text-indigo-300",
    icon: AlertCircle,
  },
  waiting_approval: {
    label: "Needs Approval",
    color: "bg-indigo-900/40 text-indigo-300",
    icon: AlertCircle,
  },
  approved: { label: "Queued", color: "bg-indigo-900/30 text-indigo-400", icon: Play },
  executing: {
    label: "Executing",
    color: "bg-amber-900/40 text-amber-400",
    icon: Loader2,
  },
  completed: {
    label: "Completed",
    color: "bg-emerald-900/40 text-emerald-400",
    icon: CheckCircle2,
  },
  failed: { label: "Failed", color: "bg-red-900/40 text-red-400", icon: XCircle },
  blocked: {
    label: "Blocked",
    color: "bg-red-900/60 text-red-300",
    icon: ShieldAlert,
  },
  rejected: { label: "Rejected", color: "bg-zinc-800 text-zinc-500", icon: Ban },
  cancelled: { label: "Cancelled", color: "bg-zinc-800 text-zinc-500", icon: Ban },
};

function StatusBadge({ status }: { status: string }) {
  const cfg = STATUS_CFG[status] ?? STATUS_CFG.pending;
  const Icon = cfg.icon;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full font-medium",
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

// ─── Provider Badge ───────────────────────────────────────────────────────────

const PROVIDER_CFG: Record<string, { label: string; color: string }> = {
  vercel: { label: "Vercel", color: "text-white" },
  render: { label: "Render", color: "text-green-400" },
  netlify: { label: "Netlify", color: "text-teal-400" },
  none: { label: "No deploy", color: "text-zinc-600" },
};

function ProviderBadge({ provider }: { provider?: string }) {
  if (!provider) return null;
  const cfg = PROVIDER_CFG[provider] ?? { label: provider, color: "text-zinc-400" };
  return (
    <span className={cn("text-xs font-medium", cfg.color)}>{cfg.label}</span>
  );
}

// ─── Overview Summary Cards ───────────────────────────────────────────────────

interface OverviewCard {
  label: string;
  key: keyof AgentOverview;
  icon: React.ElementType;
  color: string;
  bg: string;
}

const OVERVIEW_CARDS: OverviewCard[] = [
  {
    label: "Missing GitHub",
    key: "missing_github",
    icon: Github,
    color: "text-blue-400",
    bg: "bg-blue-500/10",
  },
  {
    label: "Missing Deploy",
    key: "missing_deployment",
    icon: Rocket,
    color: "text-amber-400",
    bg: "bg-amber-500/10",
  },
  {
    label: "Needs Approval",
    key: "waiting_approval",
    icon: AlertCircle,
    color: "text-indigo-400",
    bg: "bg-indigo-500/10",
  },
  {
    label: "Executing",
    key: "currently_executing",
    icon: Loader2,
    color: "text-amber-400",
    bg: "bg-amber-500/10",
  },
  {
    label: "Completed",
    key: "completed",
    icon: CheckCircle2,
    color: "text-emerald-400",
    bg: "bg-emerald-500/10",
  },
  {
    label: "Blocked",
    key: "blocked",
    icon: ShieldAlert,
    color: "text-red-400",
    bg: "bg-red-500/10",
  },
];

// ─── Filter tabs ──────────────────────────────────────────────────────────────

const FILTER_TABS: { label: string; value: string }[] = [
  { label: "Active", value: "all" },
  { label: "Needs Approval", value: "waiting_approval" },
  { label: "Fully Deployed", value: "fully_deployed" },
  { label: "Partially Deployed", value: "partially_deployed" },
  { label: "Executing", value: "executing" },
  { label: "Blocked", value: "blocked" },
  { label: "Failed", value: "failed" },
  { label: "Cancelled / Excluded", value: "cancelled" },
];

// ─── Task Row ─────────────────────────────────────────────────────────────────

interface TaskRowProps {
  task: AgentTask;
  onReview: (t: AgentTask) => void;
  onApprove: (id: string) => void;
  onLogs: (t: AgentTask) => void;
  onRetry: (id: string) => void;
  onCancel: (id: string) => void;
  onRestore: (id: string) => void;
  isApproving: boolean;
}

function TaskRow({
  task,
  onReview,
  onApprove,
  onLogs,
  onRetry,
  onCancel,
  onRestore,
  isApproving,
}: TaskRowProps) {
  const isExcludedOrCancelled = task.is_excluded || task.status === "cancelled";
  const canApprove =
    !isExcludedOrCancelled &&
    (task.status === "pending_approval" || task.status === "waiting_approval") &&
    !task.has_critical_secrets;
  const canRetry = !isExcludedOrCancelled && (task.status === "failed" || task.status === "rejected");
  const canCancel =
    !isExcludedOrCancelled &&
    (task.status === "pending" ||
      task.status === "draft" ||
      task.status === "analyzing" ||
      task.status === "pending_approval" ||
      task.status === "waiting_approval" ||
      task.status === "approved" ||
      task.status === "blocked" ||
      task.status === "failed");
  const hasLogs =
    (task.execution_logs && task.execution_logs.length > 0) ||
    task.status === "executing" ||
    task.status === "completed" ||
    task.status === "failed";

  return (
    <div className={cn(
      "border rounded-xl px-4 py-3 transition-colors",
      isExcludedOrCancelled
        ? "bg-zinc-950/60 border-zinc-800/60 opacity-80"
        : "bg-zinc-900 border-zinc-800 hover:border-zinc-700"
    )}>
      <div className="flex items-start gap-3">
        {/* Left: info */}
        <div className="flex-1 min-w-0 space-y-1">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-sm font-semibold text-zinc-100 truncate max-w-[200px]">
              {task.project_name}
            </span>
            <StatusBadge status={task.status} />
            {task.is_excluded && (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-zinc-800/80 text-zinc-400 border border-zinc-700/60 font-medium flex items-center gap-1">
                <Ban className="w-3 h-3 text-zinc-500" /> Excluded
              </span>
            )}
            {task.deployment_status === "fully_deployed" && (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-emerald-950/60 text-emerald-400 border border-emerald-800/60 font-semibold flex items-center gap-1">
                <CheckCircle2 className="w-3 h-3" /> FULLY DEPLOYED
              </span>
            )}
            {task.deployment_status === "partially_deployed" && (
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-amber-950/60 text-amber-400 border border-amber-800/60 font-semibold flex items-center gap-1">
                <Clock className="w-3 h-3" /> PARTIALLY DEPLOYED
              </span>
            )}
            {task.checklist && (() => {
              const items = Object.values(task.checklist).filter(Boolean);
              const passed = items.filter((i: any) => i?.status === "passed").length;
              const notReq = items.filter((i: any) => i?.status === "not_required").length;
              const isAllGood = passed + notReq === 9 && passed > 0;
              return (
                <span
                  className={cn(
                    "text-[10px] font-mono px-1.5 py-0.5 rounded border",
                    isAllGood
                      ? "bg-emerald-950/40 text-emerald-400 border-emerald-800/50"
                      : "bg-zinc-800/60 text-zinc-400 border-zinc-700/50"
                  )}
                  title={`${passed} Passed, ${notReq} Not Required out of 9`}
                >
                  {passed}/9 Passed {notReq > 0 ? `(${notReq} N/A)` : ""}
                </span>
              );
            })()}
            {task.has_critical_secrets && (
              <span className="text-xs px-1.5 py-0.5 rounded bg-red-900/60 text-red-400 font-medium">
                Secrets!
              </span>
            )}
          </div>

          <div className="flex items-center gap-3 flex-wrap text-xs text-zinc-500">
            {task.framework && (
              <span className="font-mono bg-zinc-800 px-1.5 py-0.5 rounded text-zinc-300">
                {task.framework}
              </span>
            )}
            {task.github_repo_url || task.result_details?.github_repo_url ? (
              <a
                href={task.github_repo_url || task.result_details?.github_repo_url}
                target="_blank"
                rel="noreferrer"
                className="flex items-center gap-1 text-blue-400 hover:text-blue-300 hover:underline"
                title="Open GitHub Repository"
              >
                <Github className="w-3 h-3" />
                {task.target_repo}
              </a>
            ) : task.target_repo ? (
              <span className="flex items-center gap-1">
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
                className="flex items-center gap-1 text-emerald-400 hover:underline"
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
                className="flex items-center gap-1 text-green-400 hover:underline"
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
                className="flex items-center gap-1 text-emerald-400 hover:underline"
              >
                <ExternalLink className="w-3 h-3" />
                Live
              </a>
            )}
            {task.project_architecture?.database_details?.has_database && (
              <span className="flex items-center gap-1 text-emerald-400/90 bg-emerald-950/40 px-1.5 py-0.5 rounded border border-emerald-800/40 text-[11px]">
                <Database className="w-3 h-3" />
                {task.project_architecture.database_details.technology}
              </span>
            )}
          </div>

          <p
            className="text-xs text-zinc-600 font-mono truncate"
            title={task.local_path}
          >
            {task.local_path}
          </p>
        </div>

        {/* Right: actions */}
        <div className="flex items-center gap-1.5 flex-shrink-0 flex-wrap justify-end">
          {(task.status === "pending_approval" || task.status === "waiting_approval") && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => onReview(task)}
              className="text-xs"
            >
              Review Plan
            </Button>
          )}
          {canApprove && (
            <Button
              variant="default"
              size="sm"
              loading={isApproving}
              onClick={() => onApprove(task.id)}
              className="text-xs"
            >
              <Play className="w-3 h-3" /> Approve
            </Button>
          )}
          {hasLogs && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => onLogs(task)}
              className="text-xs"
            >
              <Terminal className="w-3 h-3" /> Logs
            </Button>
          )}
          {isExcludedOrCancelled ? (
            <Button
              variant="outline"
              size="sm"
              onClick={() => onRestore(task.id)}
              className="text-xs text-indigo-400 border-indigo-800/60 hover:bg-indigo-950/40"
            >
              <RefreshCw className="w-3 h-3 mr-1" /> Restore to Queue
            </Button>
          ) : (
            <>
              {canRetry && (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => onRetry(task.id)}
                  className="text-xs"
                >
                  <RefreshCw className="w-3 h-3" /> Retry
                </Button>
              )}
              {canCancel && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => onCancel(task.id)}
                  className="text-xs text-zinc-500 hover:text-red-400"
                  title="Cancel and exclude from automation queue"
                >
                  <Ban className="w-3 h-3" /> Cancel & Exclude
                </Button>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

// ─── Main Page ────────────────────────────────────────────────────────────────

export default function AgentPage() {
  const [activeFilter, setActiveFilter] = useState("all");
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

  // Build query params for API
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

  // Client-side filtering for composite filters
  const tasks = useMemo(() => {
    if (!allTasks) return [];
    let filtered = allTasks;
    if (activeFilter === "fully_deployed") {
      filtered = allTasks.filter((t) => t.deployment_status === "fully_deployed");
    } else if (activeFilter === "partially_deployed") {
      filtered = allTasks.filter((t) => t.deployment_status === "partially_deployed");
    } else if (activeFilter === "cancelled") {
      filtered = allTasks.filter((t) => t.is_excluded || t.status === "cancelled");
    }
    return filtered;
  }, [allTasks, activeFilter]);

  return (
    <div className="space-y-8">
      {/* Page header */}
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <div className="flex items-center gap-2.5 mb-1">
            <div className="w-9 h-9 rounded-xl bg-indigo-600/20 flex items-center justify-center">
              <Sparkles className="w-5 h-5 text-indigo-400" />
            </div>
            <h1 className="text-2xl font-bold text-zinc-100 tracking-tight">
              AI Deployment Agent
            </h1>
          </div>
          <p className="text-sm text-zinc-500 ml-11">
            Automatically push local projects to GitHub and deploy to Vercel,
            Render, or Netlify.
          </p>
        </div>
        <Button
          variant="default"
          loading={analyzeAll.isPending}
          onClick={() => analyzeAll.mutate({ all: true })}
          className="flex-shrink-0"
        >
          <Sparkles className="w-4 h-4" />
          Analyse All Projects
        </Button>
      </div>

      {/* Overview cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        {OVERVIEW_CARDS.map((card) => {
          const Icon = card.icon;
          const value = overview?.[card.key] ?? 0;
          return (
            <div
              key={card.key}
              className="bg-zinc-900 border border-zinc-800 rounded-xl p-4 hover:border-zinc-700 transition-colors"
            >
              <div
                className={cn(
                  "w-8 h-8 rounded-lg flex items-center justify-center mb-3",
                  card.bg
                )}
              >
                <Icon className={cn("w-4 h-4", card.color)} />
              </div>
              <div className="text-2xl font-bold text-zinc-100 tabular-nums">
                {overviewLoading ? "—" : value}
              </div>
              <div className="text-xs text-zinc-500 mt-0.5">{card.label}</div>
            </div>
          );
        })}
      </div>

      {/* Filters + search */}
      <div className="flex items-center gap-3 flex-wrap">
        <div className="flex bg-zinc-900 border border-zinc-800 rounded-lg p-1 flex-wrap gap-0.5">
          {FILTER_TABS.map((tab) => (
            <button
              key={tab.value}
              onClick={() => setActiveFilter(tab.value)}
              className={cn(
                "px-3 py-1.5 text-xs rounded-md font-medium transition-colors",
                activeFilter === tab.value
                  ? "bg-indigo-600 text-white"
                  : "text-zinc-500 hover:text-zinc-300 hover:bg-zinc-800"
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <div className="relative flex-1 min-w-[200px]">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-zinc-600" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search projects…"
            className="w-full bg-zinc-900 border border-zinc-800 rounded-lg pl-9 pr-3 py-2 text-sm text-zinc-200 placeholder-zinc-600 focus:outline-none focus:border-zinc-600"
          />
        </div>
      </div>

      {/* Task list */}
      <div className="space-y-2">
        {tasksLoading ? (
          <div className="flex items-center justify-center py-16 text-zinc-600">
            <Loader2 className="w-6 h-6 animate-spin mr-2" />
            <span className="text-sm">Loading tasks…</span>
          </div>
        ) : tasks.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-20 text-zinc-600">
            <Sparkles className="w-10 h-10 mb-3" />
            <p className="text-sm font-medium mb-1">No tasks yet</p>
            <p className="text-xs text-zinc-600">
              Click &quot;Analyse All Projects&quot; to get started.
            </p>
          </div>
        ) : (
          <>
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs text-zinc-500">
                {tasks.length} task{tasks.length !== 1 ? "s" : ""}
              </span>
            </div>
            {tasks.map((task) => (
              <TaskRow
                key={task.id}
                task={task}
                onReview={setReviewTask}
                onApprove={(id) => approve.mutate(id)}
                onLogs={setLogsTask}
                onRetry={(id) => retry.mutate(id)}
                onCancel={(id) => cancel.mutate(id)}
                onRestore={(id) => restore.mutate(id)}
                isApproving={approve.isPending}
              />
            ))}
          </>
        )}
      </div>

      {/* Plan Review Modal */}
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

      {/* Execution Logs Modal */}
      {logsTask && (
        <ExecutionLogsModal
          task={logsTask}
          onClose={() => setLogsTask(null)}
        />
      )}
    </div>
  );
}
