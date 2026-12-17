"use client";

import { Activity, RefreshCw } from "lucide-react";
import { useSyncEvents, useSyncHistory, useSyncAll } from "@/hooks/useSyncStatus";
import { SyncEvent, SyncJob } from "@/types";
import { formatRelativeTime, formatDateTime, cn } from "@/lib/utils";
import { Button } from "@/components/ui/Button";

const EVENT_BADGES: Record<string, { symbol: string; tone: string }> = {
  project_discovered: { symbol: "◆", tone: "text-primary bg-primary/10" },
  project_updated: { symbol: "↑", tone: "text-blue-600 dark:text-blue-400 bg-blue-500/10" },
  repo_discovered: { symbol: "◉", tone: "text-emerald-600 dark:text-emerald-400 bg-emerald-500/10" },
  deployment_discovered: { symbol: "▲", tone: "text-emerald-600 dark:text-emerald-400 bg-emerald-500/10" },
  deployment_updated: { symbol: "↑", tone: "text-blue-600 dark:text-blue-400 bg-blue-500/10" },
  status_changed: { symbol: "⟳", tone: "text-amber-600 dark:text-amber-400 bg-amber-500/10" },
  match_found: { symbol: "✓", tone: "text-emerald-600 dark:text-emerald-400 bg-emerald-500/10" },
  match_queued: { symbol: "?", tone: "text-amber-600 dark:text-amber-400 bg-amber-500/10" },
  sync_completed: { symbol: "✓", tone: "text-emerald-600 dark:text-emerald-400 bg-emerald-500/10" },
  error: { symbol: "✗", tone: "text-red-600 dark:text-red-400 bg-red-500/10" },
  info: { symbol: "i", tone: "text-muted-foreground bg-secondary" },
};

function SyncEventItem({ event }: { event: SyncEvent }) {
  const cfg = EVENT_BADGES[event.event_type] ?? EVENT_BADGES.info;
  return (
    <div className="flex items-start gap-3 py-3 border-b border-border/70 last:border-0">
      <div
        className={cn(
          "w-6 h-6 flex items-center justify-center rounded-full flex-shrink-0 text-xs font-semibold mt-0.5",
          cfg.tone
        )}
      >
        {cfg.symbol}
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-sm text-foreground">{event.message}</p>
        {event.project_name && (
          <p className="text-xs text-muted-foreground mt-0.5">
            Project: {event.project_name}
          </p>
        )}
      </div>
      <time className="text-xs text-muted-foreground flex-shrink-0 mt-0.5">
        {formatRelativeTime(event.created_at)}
      </time>
    </div>
  );
}

function SyncJobCard({ job }: { job: SyncJob }) {
  const statusColors: Record<string, string> = {
    completed: "text-emerald-700 dark:text-emerald-400 bg-emerald-500/10 border-emerald-500/25",
    failed: "text-red-700 dark:text-red-400 bg-red-500/10 border-red-500/25",
    running: "text-blue-700 dark:text-blue-400 bg-blue-500/10 border-blue-500/25",
    pending: "text-muted-foreground bg-secondary border-border",
    partial: "text-amber-700 dark:text-amber-400 bg-amber-500/10 border-amber-500/25",
  };

  const statusClass =
    statusColors[job.status] || "text-muted-foreground bg-secondary border-border";

  return (
    <div className="saas-card rounded-xl p-4">
      <div className="flex items-center justify-between mb-3 gap-2">
        <div>
          <span className="text-sm font-medium text-foreground capitalize">
            {job.job_type.replace(/_/g, " ")}
          </span>
          <p className="text-xs text-muted-foreground mt-0.5">
            {formatDateTime(job.started_at || job.created_at)}
          </p>
        </div>
        <span
          className={cn(
            "text-xs font-semibold px-2 py-0.5 rounded-full border capitalize",
            statusClass
          )}
        >
          {job.status}
        </span>
      </div>

      <div className="grid grid-cols-3 gap-2.5 text-center">
        <div className="bg-secondary/60 border border-border/60 rounded-lg p-2">
          <div className="text-base font-semibold text-foreground tabular-nums">
            {job.items_checked}
          </div>
          <div className="text-[11px] text-muted-foreground">Checked</div>
        </div>
        <div className="bg-secondary/60 border border-border/60 rounded-lg p-2">
          <div className="text-base font-semibold text-emerald-600 dark:text-emerald-400 tabular-nums">
            {job.items_created}
          </div>
          <div className="text-[11px] text-muted-foreground">New</div>
        </div>
        <div className="bg-secondary/60 border border-border/60 rounded-lg p-2">
          <div className="text-base font-semibold text-blue-600 dark:text-blue-400 tabular-nums">
            {job.items_updated}
          </div>
          <div className="text-[11px] text-muted-foreground">Updated</div>
        </div>
      </div>

      {job.duration_seconds !== null && job.duration_seconds !== undefined && (
        <p className="text-xs text-muted-foreground mt-3">
          Duration: {job.duration_seconds.toFixed(1)}s
        </p>
      )}

      {job.error_message && (
        <p className="text-xs text-red-600 dark:text-red-400 mt-2 bg-red-500/10 border border-red-500/20 rounded-md p-2">
          {job.error_message}
        </p>
      )}
    </div>
  );
}

export default function SyncActivityPage() {
  const { data: events, isLoading: eventsLoading } = useSyncEvents(100);
  const { data: jobs, isLoading: jobsLoading } = useSyncHistory();
  const syncAll = useSyncAll();

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <Activity className="w-5 h-5 text-primary" />
            <h1 className="text-xl sm:text-2xl font-semibold text-foreground tracking-tight">
              Sync Activity
            </h1>
          </div>
          <p className="text-xs sm:text-sm text-muted-foreground">
            Real-time audit stream of discovery runs, provider synchronization jobs, and state updates.
          </p>
        </div>
        <Button
          onClick={() => syncAll.mutate()}
          loading={syncAll.isPending}
          variant="outline"
          size="sm"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Sync Now
        </Button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-2.5">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            Event Feed
          </h2>
          <div className="saas-card rounded-xl p-5">
            {eventsLoading ? (
              <div className="space-y-3">
                {Array.from({ length: 5 }).map((_, i) => (
                  <div key={i} className="h-12 bg-muted rounded animate-pulse" />
                ))}
              </div>
            ) : !events?.length ? (
              <p className="text-sm text-muted-foreground text-center py-10">
                No sync events yet. Click Sync Now to begin.
              </p>
            ) : (
              <div>
                {events.map((event) => (
                  <SyncEventItem key={event.id} event={event} />
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="space-y-2.5">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            Recent Jobs
          </h2>
          <div className="space-y-3">
            {jobsLoading ? (
              Array.from({ length: 3 }).map((_, i) => (
                <div key={i} className="h-32 saas-card rounded-xl animate-pulse" />
              ))
            ) : (
              jobs?.slice(0, 6).map((job) => <SyncJobCard key={job.id} job={job} />)
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
