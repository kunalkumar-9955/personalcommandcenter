"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  HardDrive,
  Github,
  Cloud,
  Server,
  Globe,
  RefreshCw,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  WifiOff,
  ChevronDown,
  ChevronUp,
  Settings2,
} from "lucide-react";
import toast from "react-hot-toast";
import { api, extractApiError } from "@/lib/api";
import { useSourceStatuses } from "@/hooks/useSyncStatus";
import { ProviderAccount, SourceDiscoveryStatusItem } from "@/types";
import { cn, formatRelativeTime } from "@/lib/utils";
import { Button } from "@/components/ui/Button";

function StatusBadgePill({
  state,
  isHealthy,
}: {
  state: string;
  isHealthy: boolean;
}) {
  if (state === "syncing") {
    return (
      <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 border border-indigo-500/20">
        <RefreshCw className="w-3 h-3 animate-spin" />
        Syncing
      </span>
    );
  }
  if (state === "failed" || state === "auth_failed" || (!isHealthy && state !== "not_configured")) {
    return (
      <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-red-500/10 text-red-600 dark:text-red-400 border border-red-500/20">
        <XCircle className="w-3 h-3" />
        Error
      </span>
    );
  }
  if (state === "permission_required") {
    return (
      <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-600 dark:text-amber-400 border border-amber-500/20">
        <AlertTriangle className="w-3 h-3" />
        Auth Required
      </span>
    );
  }
  if (state === "not_configured") {
    return (
      <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-secondary text-muted-foreground border border-border">
        <WifiOff className="w-3 h-3" />
        Not Configured
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/20">
      <CheckCircle2 className="w-3 h-3" />
      {state === "synced" || state === "success" ? "Synced" : "Healthy"}
    </span>
  );
}

const PROVIDER_ICON: Record<string, React.ElementType> = {
  local: HardDrive,
  github: Github,
  vercel: Cloud,
  render: Server,
  netlify: Globe,
};

export function DiscoverySourcesPanel({
  failedSources = [],
}: {
  failedSources?: Array<{ source: string; error: string }>;
}) {
  const [expanded, setExpanded] = useState(true);
  const [syncingKey, setSyncingKey] = useState<string | null>(null);
  const queryClient = useQueryClient();

  const { data: sourcesData } = useSourceStatuses();
  const { data: accountsData } = useQuery<ProviderAccount[]>({
    queryKey: ["provider-accounts"],
    queryFn: async () => {
      const res = await api.deployments.accounts.list();
      return res.data?.results ?? res.data ?? [];
    },
    staleTime: 30_000,
  });

  const syncAccountMutation = useMutation({
    mutationFn: (accountId: string) => api.deployments.accounts.sync(accountId),
    onSuccess: () => {
      toast.success("Account sync completed");
      queryClient.invalidateQueries({ queryKey: ["provider-accounts"] });
      queryClient.invalidateQueries({ queryKey: ["sync-sources"] });
      queryClient.invalidateQueries({ queryKey: ["sync-status"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err) => {
      toast.error(extractApiError(err, "Account sync failed"));
    },
    onSettled: () => setSyncingKey(null),
  });

  const handleSyncSource = async (
    key: string,
    sourceType: string,
    providerAccountId?: string
  ) => {
    setSyncingKey(key);
    try {
      if (providerAccountId) {
        syncAccountMutation.mutate(providerAccountId);
        return;
      }
      if (sourceType === "local") {
        await api.scanner.trigger();
        toast.success("Local filesystem scan complete");
      } else if (sourceType === "github") {
        await api.sync.github();
        toast.success("GitHub sync complete");
      } else {
        await api.sync.deployments();
        toast.success("Provider sync complete");
      }
      queryClient.invalidateQueries({ queryKey: ["sync-sources"] });
      queryClient.invalidateQueries({ queryKey: ["sync-status"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    } catch (err) {
      toast.error(extractApiError(err, "Sync failed"));
    } finally {
      if (!providerAccountId) setSyncingKey(null);
    }
  };

  const sources: SourceDiscoveryStatusItem[] = sourcesData?.sources ?? [];
  const accounts: ProviderAccount[] = Array.isArray(accountsData) ? accountsData : [];

  // Map accounts by id for full metadata enrichment (non-truncated identity)
  const accountById = new Map<string, ProviderAccount>();
  accounts.forEach((a) => accountById.set(String(a.id), a));

  if (sources.length === 0 && accounts.length === 0) return null;

  const connectedCount =
    sources.filter((s) => s.is_connected).length ||
    accounts.filter((a) => a.is_active).length;

  return (
    <section className="saas-card rounded-xl overflow-hidden">
      <div className="px-5 py-3.5 border-b border-border/70 flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-2.5">
          <h2 className="text-sm font-semibold text-foreground">
            Discovery Sources
          </h2>
          <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-secondary text-muted-foreground tabular-nums">
            {connectedCount} connected
          </span>
        </div>

        <div className="flex items-center gap-2">
          <Link
            href="/settings?section=accounts"
            className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground px-2 py-1 rounded-md hover:bg-accent transition-colors"
          >
            <Settings2 className="w-3.5 h-3.5" />
            Manage Accounts
          </Link>
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground px-2 py-1 rounded-md hover:bg-accent transition-colors"
          >
            {expanded ? (
              <>
                <ChevronUp className="w-3.5 h-3.5" /> Hide
              </>
            ) : (
              <>
                <ChevronDown className="w-3.5 h-3.5" /> Show
              </>
            )}
          </button>
        </div>
      </div>

      {expanded && (
        <div className="p-4 space-y-3">
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
            {sources.map((src) => {
              const acct = src.provider_account_id
                ? accountById.get(String(src.provider_account_id))
                : undefined;
              const Icon =
                PROVIDER_ICON[src.source_type] ??
                PROVIDER_ICON[acct?.provider ?? ""] ??
                Globe;
              const isRowSyncing = syncingKey === src.source_key;

              const primaryIdentity =
                acct?.account_email ||
                src.account_email ||
                acct?.account_name ||
                src.display_name;

              const secondaryIdentity = [
                acct?.account_label && `Label: ${acct.account_label}`,
                acct?.team_name && `Team: ${acct.team_name}`,
              ]
                .filter(Boolean)
                .join(" · ");

              return (
                <div
                  key={src.source_key}
                  className={cn(
                    "rounded-lg border p-3.5 flex flex-col justify-between gap-2.5 bg-background/60 transition-colors",
                    src.sync_state === "failed"
                      ? "border-red-500/35"
                      : "border-border hover:border-muted-foreground/35"
                  )}
                >
                  {/* Top row: Icon, title, badge */}
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-start gap-2.5 min-w-0">
                      <div className="w-8 h-8 rounded-lg bg-secondary border border-border flex items-center justify-center flex-shrink-0 mt-0.5">
                        <Icon className="w-4 h-4 text-foreground" />
                      </div>
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-foreground uppercase tracking-wide">
                          {src.source_type === "local"
                            ? "Local Filesystem"
                            : src.source_type === "github"
                            ? "GitHub"
                            : acct?.provider || src.source_type}
                        </div>
                        <div
                          className="text-xs font-medium text-foreground break-all mt-0.5"
                          title={primaryIdentity}
                        >
                          {primaryIdentity}
                        </div>
                        {secondaryIdentity && (
                          <div className="text-[11px] text-muted-foreground mt-0.5">
                            {secondaryIdentity}
                          </div>
                        )}
                      </div>
                    </div>

                    <StatusBadgePill
                      state={isRowSyncing ? "syncing" : src.sync_state}
                      isHealthy={src.is_healthy}
                    />
                  </div>

                  {/* Metrics + sync time + trigger */}
                  <div className="flex items-center justify-between gap-2 pt-2 border-t border-border/60 text-[11px] text-muted-foreground">
                    <div className="flex items-center gap-2 flex-wrap tabular-nums">
                      {src.is_connected ? (
                        <>
                          <span className="font-medium text-foreground">
                            {src.records_discovered}
                          </span>{" "}
                          <span>discovered</span>
                          {acct && acct.last_sync_deployments_count > 0 && (
                            <span>· {acct.last_sync_deployments_count} deploys</span>
                          )}
                          {src.last_sync_at && (
                            <span>· {formatRelativeTime(src.last_sync_at)}</span>
                          )}
                        </>
                      ) : (
                        <span>Add token in Settings</span>
                      )}
                    </div>

                    {src.is_connected && (
                      <Button
                        variant="ghost"
                        size="xs"
                        loading={isRowSyncing}
                        onClick={() =>
                          handleSyncSource(
                            src.source_key,
                            src.source_type,
                            src.provider_account_id
                          )
                        }
                        className="text-xs"
                      >
                        <RefreshCw
                          className={cn("w-3 h-3", isRowSyncing && "animate-spin")}
                        />
                        Sync
                      </Button>
                    )}
                  </div>

                  {(src.error_message || acct?.last_sync_error) && (
                    <div className="text-[11px] text-red-600 dark:text-red-400 bg-red-500/10 border border-red-500/20 rounded-md px-2.5 py-1.5 break-words">
                      {src.error_message || acct?.last_sync_error}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {failedSources.length > 0 && (
            <div className="flex items-center gap-2 text-xs text-amber-700 dark:text-amber-300 bg-amber-500/10 border border-amber-500/25 rounded-lg px-3.5 py-2.5">
              <AlertTriangle className="w-4 h-4 flex-shrink-0" />
              <span>
                Some sources failed while others synced cleanly:{" "}
                {failedSources
                  .map((f) => `${f.source} (${f.error})`)
                  .join("; ")}
              </span>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
