"use client";

import { Activity, CheckCircle, XCircle, Clock, RefreshCw } from "lucide-react";
import { useSyncEvents, useSyncHistory, useSyncAll } from "@/hooks/useSyncStatus";
import { SyncEvent, SyncJob } from "@/types";
import { formatRelativeTime, formatDateTime, cn } from "@/lib/utils";
import { Button } from "@/components/ui/Button";

const EVENT_ICONS: Record<string, React.ReactNode> = {
  project_discovered: <span className="text-indigo-400">◆</span>,
  project_updated: <span className="text-blue-400">↑</span>,
  repo_discovered: <span className="text-emerald-400">◉</span>,
  deployment_discovered: <span className="text-emerald-400">🚀</span>,
  deployment_updated: <span className="text-blue-400">↑</span>,
  status_changed: <span className="text-amber-400">⟳</span>,
  match_found: <span className="text-emerald-400">✓</span>,
  match_queued: <span className="text-amber-400">?</span>,
  sync_completed: <span className="text-emerald-400">✓</span>,
  error: <span className="text-red-400">✗</span>,
  info: <span className="text-zinc-400">i</span>,
};

function SyncEventItem({ event }: { event: SyncEvent }) {
  return (
    <div className="flex items-start gap-3 py-3 border-b border-zinc-800 last:border-0">
      <div className="w-6 h-6 flex items-center justify-center rounded-full bg-zinc-800 flex-shrink-0 text-xs mt-0.5">
        {EVENT_ICONS[event.event_type] || <span className="text-zinc-400">·</span>}
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-sm text-zinc-200">{event.message}</p>
        {event.project_name && (
          <p className="text-xs text-zinc-500 mt-0.5">
            Project: {event.project_name}
          </p>
        )}
      </div>
      <time className="text-xs text-zinc-600 flex-shrink-0 mt-0.5">
        {formatRelativeTime(event.created_at)}
      </time>
    </div>
  );
}

function SyncJobCard({ job }: { job: SyncJob }) {
  const statusColors = {
    completed: "text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
    failed: "text-red-400 bg-red-500/10 border-red-500/20",
    running: "text-blue-400 bg-blue-500/10 border-blue-500/20",
    pending: "text-zinc-400 bg-zinc-800 border-zinc-700",
    partial: "text-amber-400 bg-amber-500/10 border-amber-500/20",
  };

  const statusClass =
    statusColors[job.status as keyof typeof statusColors] ||
    "text-zinc-400 bg-zinc-800 border-zinc-700";

  return (
    <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4">
      <div className="flex items-center justify-between mb-3">
        <div>
          <span className="text-sm font-medium text-zinc-200 capitalize">
            {job.job_type.replace(/_/g, " ")}
          </span>
          <p className="text-xs text-zinc-500 mt-0.5">
            {formatDateTime(job.started_at || job.created_at)}
          </p>
        </div>
        <span
          className={cn(
            "text-xs font-semibold px-2 py-1 rounded-full border capitalize",
            statusClass
          )}
        >
          {job.status}
        </span>
      </div>

      <div className="grid grid-cols-3 gap-3 text-center">
        <div className="bg-zinc-800 rounded-lg p-2">
          <div className="text-lg font-bold text-zinc-100">{job.items_checked}</div>
          <div className="text-xs text-zinc-500">Checked</div>
        </div>
        <div className="bg-zinc-800 rounded-lg p-2">
          <div className="text-lg font-bold text-emerald-400">{job.items_created}</div>
          <div className="text-xs text-zinc-500">New</div>
        </div>
        <div className="bg-zinc-800 rounded-lg p-2">
          <div className="text-lg font-bold text-blue-400">{job.items_updated}</div>
          <div className="text-xs text-zinc-500">Updated</div>
        </div>
      </div>

      {job.duration_seconds !== null && job.duration_seconds !== undefined && (
        <p className="text-xs text-zinc-600 mt-3">
          Duration: {job.duration_seconds.toFixed(1)}s
        </p>
      )}

      {job.error_message && (
        <p className="text-xs text-red-400 mt-2 bg-red-500/5 rounded p-2">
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
    <div className="space-y-8">
      <div className="flex items-center justify-between">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <Activity className="w-5 h-5 text-indigo-400" />
            <h2 className="text-xl font-bold text-zinc-100">Sync Activity</h2>
          </div>
          <p className="text-sm text-zinc-500">
            Real-time log of all synchronization events.
          </p>
        </div>
        <Button
          onClick={() => syncAll.mutate()}
          loading={syncAll.isPending}
          variant="secondary"
          size="sm"
        >
          <RefreshCw className="w-4 h-4" />
          Sync Now
        </Button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Event Feed */}
        <div className="lg:col-span-2">
          <h3 className="text-sm font-semibold text-zinc-400 mb-3">EVENT FEED</h3>
          <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5">
            {eventsLoading ? (
              <div className="space-y-3">
                {Array.from({ length: 5 }).map((_, i) => (
                  <div key={i} className="h-12 bg-zinc-800 rounded animate-pulse" />
                ))}
              </div>
            ) : !events?.length ? (
              <p className="text-sm text-zinc-500 text-center py-8">
                No sync events yet. Run a sync to start.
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

        {/* Recent Sync Jobs */}
        <div>
          <h3 className="text-sm font-semibold text-zinc-400 mb-3">RECENT JOBS</h3>
          <div className="space-y-3">
            {jobsLoading ? (
              Array.from({ length: 3 }).map((_, i) => (
                <div key={i} className="h-32 bg-zinc-900 border border-zinc-800 rounded-xl animate-pulse" />
              ))
            ) : jobs?.slice(0, 6).map((job) => (
              <SyncJobCard key={job.id} job={job} />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
