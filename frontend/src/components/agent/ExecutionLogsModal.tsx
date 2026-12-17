"use client";

import { useEffect, useRef } from "react";
import {
  X,
  Terminal,
  Clock,
  AlertCircle,
  Info,
  AlertTriangle,
  CheckCircle2,
} from "lucide-react";
import { AgentTask, AgentExecutionLog } from "@/types";
import { cn } from "@/lib/utils";
import { useAgentTask } from "@/hooks/useAgent";

interface ExecutionLogsModalProps {
  task: AgentTask;
  onClose: () => void;
}

const levelConfig = {
  info: {
    icon: Info,
    color: "text-foreground",
    bg: "bg-secondary/50",
  },
  warning: {
    icon: AlertTriangle,
    color: "text-amber-700 dark:text-amber-400",
    bg: "bg-amber-500/10",
  },
  error: {
    icon: AlertCircle,
    color: "text-red-700 dark:text-red-400",
    bg: "bg-red-500/10",
  },
};

function LogEntry({ log }: { log: AgentExecutionLog }) {
  const cfg = levelConfig[log.level] ?? levelConfig.info;
  const Icon = cfg.icon;
  const time = new Date(log.timestamp).toLocaleTimeString("en-US", {
    hour12: false,
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });

  return (
    <div className={cn("flex items-start gap-2.5 px-3 py-2 rounded-lg", cfg.bg)}>
      <span className="text-[10px] font-mono text-muted-foreground mt-0.5 flex-shrink-0 w-16">
        {time}
      </span>
      <Icon className={cn("w-3.5 h-3.5 flex-shrink-0 mt-0.5", cfg.color)} />
      <div className="flex-1 min-w-0">
        <span className="text-xs font-semibold text-muted-foreground mr-2">
          [{log.step}]
        </span>
        <span className={cn("text-xs break-words", cfg.color)}>{log.message}</span>
      </div>
    </div>
  );
}

const STATUS_LABELS: Record<string, string> = {
  pending: "Pending",
  analyzing: "Analyzing…",
  waiting_approval: "Waiting Approval",
  approved: "Queued",
  executing: "Executing…",
  completed: "Completed",
  failed: "Failed",
  blocked: "Blocked",
  rejected: "Rejected",
  cancelled: "Cancelled",
};

const STATUS_COLORS: Record<string, string> = {
  pending: "text-muted-foreground",
  analyzing: "text-blue-600 dark:text-blue-400",
  waiting_approval: "text-indigo-600 dark:text-indigo-400",
  approved: "text-indigo-600 dark:text-indigo-300",
  executing: "text-amber-600 dark:text-amber-400",
  completed: "text-emerald-700 dark:text-emerald-400",
  failed: "text-red-600 dark:text-red-400",
  blocked: "text-red-600 dark:text-red-500",
  rejected: "text-muted-foreground",
  cancelled: "text-muted-foreground",
};

export function ExecutionLogsModal({
  task: initialTask,
  onClose,
}: ExecutionLogsModalProps) {
  const isActive =
    initialTask.status === "executing" ||
    initialTask.status === "approved" ||
    initialTask.status === "draft";

  const { data: liveTask } = useAgentTask(isActive ? initialTask.id : null);
  const task = liveTask ?? initialTask;

  const logs: AgentExecutionLog[] = task.execution_logs ?? [];
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [logs.length]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-4 bg-black/60 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label="Execution Logs"
    >
      <div className="bg-card border border-border rounded-2xl w-full max-w-2xl max-h-[80vh] flex flex-col shadow-2xl">
        {/* Header */}
        <div className="flex items-start justify-between p-5 border-b border-border flex-shrink-0">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <Terminal className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
              <h2 className="text-sm font-semibold text-foreground">
                Execution Logs
              </h2>
              {isActive && (
                <span className="flex items-center gap-1 text-xs text-amber-600 dark:text-amber-400">
                  <span className="w-1.5 h-1.5 rounded-full bg-amber-500 animate-pulse inline-block" />
                  Live
                </span>
              )}
            </div>
            <p className="text-xs text-muted-foreground">{task.project_name}</p>
          </div>
          <div className="flex items-center gap-3">
            <span
              className={cn(
                "text-xs font-semibold",
                STATUS_COLORS[task.status] ?? "text-muted-foreground"
              )}
            >
              {STATUS_LABELS[task.status] ?? task.status}
            </span>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close modal"
              className="text-muted-foreground hover:text-foreground transition-colors"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Result summary if completed */}
        {task.status === "completed" && task.result_details && (
          <div className="px-5 pt-4 pb-0 flex-shrink-0">
            <div className="rounded-xl bg-emerald-500/10 border border-emerald-500/25 p-3 space-y-1">
              <div className="flex items-center gap-2 mb-1.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                <span className="text-xs font-semibold text-emerald-700 dark:text-emerald-300">
                  Completed Successfully
                </span>
              </div>
              {task.result_details.github_repo_url && (
                <a
                  href={task.result_details.github_repo_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-xs text-primary hover:underline block"
                >
                  GitHub → {task.result_details.github_repo_url}
                </a>
              )}
              {task.result_details.live_url && (
                <a
                  href={task.result_details.live_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-xs text-emerald-700 dark:text-emerald-400 hover:underline block"
                >
                  Live → {task.result_details.live_url}
                </a>
              )}
              {task.result_details.http_verification_status && (
                <span className="text-xs text-muted-foreground">
                  HTTP {task.result_details.http_verification_status} verified
                </span>
              )}
            </div>
          </div>
        )}

        {/* Error summary if failed */}
        {(task.status === "failed" || task.status === "blocked") &&
          task.error_message && (
            <div className="px-5 pt-4 pb-0 flex-shrink-0">
              <div className="rounded-xl bg-red-500/10 border border-red-500/25 p-3">
                <div className="flex items-center gap-2 mb-1">
                  <AlertCircle className="w-4 h-4 text-red-600 dark:text-red-400" />
                  <span className="text-xs font-semibold text-red-700 dark:text-red-300">
                    Error
                  </span>
                </div>
                <p className="text-xs text-red-700 dark:text-red-400 break-words">
                  {task.error_message}
                </p>
              </div>
            </div>
          )}

        {/* Logs */}
        <div className="flex-1 overflow-y-auto p-5 space-y-1.5">
          {logs.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-32 text-muted-foreground">
              <Clock className="w-7 h-7 mb-2" />
              <span className="text-xs">No logs recorded yet…</span>
            </div>
          ) : (
            <>
              {logs.map((log, i) => (
                <LogEntry key={i} log={log} />
              ))}
              <div ref={bottomRef} />
            </>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between px-5 py-3 border-t border-border flex-shrink-0">
          <span className="text-xs text-muted-foreground">
            {logs.length} log entr{logs.length === 1 ? "y" : "ies"}
          </span>
          <button
            type="button"
            onClick={onClose}
            className="text-xs text-muted-foreground hover:text-foreground transition-colors"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
