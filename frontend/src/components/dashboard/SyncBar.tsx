"use client";

import { RefreshCw, CheckCircle, AlertCircle, Clock, Wifi, WifiOff } from "lucide-react";
import { useSyncStatus, useSyncAll } from "@/hooks/useSyncStatus";
import { formatRelativeTime } from "@/lib/utils";
import { cn } from "@/lib/utils";

export function SyncBar() {
  const { data: syncStatus, isLoading } = useSyncStatus();
  const syncAll = useSyncAll();

  const isSyncing = syncStatus?.is_syncing || syncAll.isPending;

  return (
    <div className="bg-zinc-950 border-b border-zinc-800 px-5 py-1.5 flex items-center gap-5 text-xs overflow-x-auto">
      {/* Overall sync status */}
      <div className="flex items-center gap-1.5 flex-shrink-0">
        {isSyncing ? (
          <>
            <RefreshCw className="w-3 h-3 text-indigo-400 animate-spin" />
            <span className="text-indigo-400">Syncing…</span>
          </>
        ) : syncStatus?.last_local_scan || syncStatus?.last_github_sync ? (
          <>
            <CheckCircle className="w-3 h-3 text-emerald-500" />
            <span className="text-zinc-400">
              Last synced:{" "}
              <span className="text-zinc-300">
                {formatRelativeTime(
                  syncStatus.last_local_scan || syncStatus.last_github_sync
                )}
              </span>
            </span>
          </>
        ) : (
          <>
            <AlertCircle className="w-3 h-3 text-amber-500" />
            <span className="text-zinc-500">Never synced</span>
          </>
        )}
      </div>

      <div className="h-3 w-px bg-zinc-800 flex-shrink-0" />

      {/* GitHub */}
      <ProviderStatus
        label="GitHub"
        lastSync={syncStatus?.last_github_sync}
        connected={syncStatus?.github_connected}
        status={syncStatus?.github_status}
        isLoading={isLoading}
      />

      {/* Vercel */}
      <ProviderStatusMulti
        label="Vercel"
        lastSync={syncStatus?.last_vercel_sync}
        health={syncStatus?.provider_health?.vercel}
        isLoading={isLoading}
      />

      {/* Netlify */}
      <ProviderStatusMulti
        label="Netlify"
        lastSync={syncStatus?.last_netlify_sync}
        health={syncStatus?.provider_health?.netlify}
        isLoading={isLoading}
      />

      {/* Render */}
      <ProviderStatusMulti
        label="Render"
        lastSync={syncStatus?.last_render_sync}
        health={syncStatus?.provider_health?.render}
        isLoading={isLoading}
      />

      <div className="ml-auto flex-shrink-0">
        <button
          onClick={() => syncAll.mutate()}
          disabled={isSyncing}
          className={cn(
            "flex items-center gap-1.5 text-zinc-500 hover:text-zinc-300 transition-colors",
            "disabled:opacity-50 disabled:cursor-not-allowed"
          )}
        >
          <RefreshCw className={cn("w-3.5 h-3.5", isSyncing && "animate-spin")} />
          <span className="hidden sm:inline">{isSyncing ? "Syncing" : "Sync Now"}</span>
        </button>
      </div>
    </div>
  );
}

function ProviderStatus({
  label,
  lastSync,
  connected,
  status,
  isLoading,
}: {
  label: string;
  lastSync: string | null | undefined;
  connected?: boolean;
  status?: string;
  isLoading?: boolean;
}) {
  if (isLoading) {
    return <span className="text-zinc-700 flex-shrink-0">{label}: —</span>;
  }

  if (status === "expired") {
    return (
      <span className="flex items-center gap-1 text-amber-400 flex-shrink-0">
        <AlertCircle className="w-3 h-3" />
        {label}: <span className="text-amber-300">Reconnect Required</span>
      </span>
    );
  }

  if (!connected) {
    return (
      <span className="flex items-center gap-1 text-zinc-500 flex-shrink-0">
        <WifiOff className="w-3 h-3 text-zinc-600" />
        {label}: <span className="text-zinc-600">Not Connected</span>
      </span>
    );
  }

  return (
    <span className="flex items-center gap-1 flex-shrink-0">
      <CheckCircle className="w-3 h-3 text-emerald-400" />
      <span className="text-zinc-400">{label}:</span>{" "}
      <span className="text-emerald-400 font-medium">Connected</span>
      {lastSync && (
        <span className="text-zinc-500 text-[11px] ml-0.5">({formatRelativeTime(lastSync)})</span>
      )}
    </span>
  );
}

function ProviderStatusMulti({
  label,
  lastSync,
  health,
  isLoading,
}: {
  label: string;
  lastSync: string | null | undefined;
  health?: { total: number; failed: number; healthy: number };
  isLoading?: boolean;
}) {
  if (isLoading) {
    return <span className="text-zinc-700 flex-shrink-0">{label}: —</span>;
  }

  if (!health || health.total === 0) {
    return (
      <span className="flex items-center gap-1 text-zinc-500 flex-shrink-0">
        <WifiOff className="w-3 h-3 text-zinc-600" />
        {label}: <span className="text-zinc-600">Not Connected</span>
      </span>
    );
  }

  const allFailed = health.failed > 0 && health.healthy === 0;
  const someFailed = health.failed > 0 && health.healthy > 0;

  if (allFailed) {
    return (
      <span className="flex items-center gap-1 text-amber-400 flex-shrink-0">
        <AlertCircle className="w-3 h-3" />
        {label}: <span className="text-amber-300">Reconnect Required</span>
      </span>
    );
  }

  return (
    <span className="flex items-center gap-1 flex-shrink-0">
      {someFailed ? (
        <AlertCircle className="w-3 h-3 text-amber-400" />
      ) : (
        <CheckCircle className="w-3 h-3 text-emerald-400" />
      )}
      <span className="text-zinc-400">{label}:</span>{" "}
      <span className={someFailed ? "text-amber-300 font-medium" : "text-emerald-400 font-medium"}>
        {health.total} {health.total === 1 ? "Account" : "Accounts"}
        {someFailed && ` (${health.failed} failed)`}
      </span>
    </span>
  );
}
