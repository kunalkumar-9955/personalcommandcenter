"use client";

import Link from "next/link";
import {
  Radar,
  CheckCircle2,
  AlertTriangle,
  HelpCircle,
  KeyRound,
  ExternalLink,
  Check,
  X,
  XCircle,
  RefreshCw,
} from "lucide-react";
import {
  useGitHubDiscoverySummary,
  useReanalyseDiscoveries,
  useReviewDiscovery,
} from "@/hooks/useProjects";
import { DISCOVERY_STATUS_CONFIG, GitHubDeploymentDiscovery } from "@/types";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/utils";

export function DeploymentDiscoveryPanel() {
  const { data: summary, isLoading } = useGitHubDiscoverySummary();
  const reviewMutation = useReviewDiscovery();
  const reanalyseMutation = useReanalyseDiscoveries();

  if (isLoading || !summary) {
    return null;
  }

  const handleReview = (id: number, action: "confirm" | "reject") => {
    reviewMutation.mutate({ id, action });
  };

  return (
    <section className="saas-card rounded-xl p-5 space-y-4">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary/10 text-primary flex-shrink-0">
            <Radar className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-foreground">
              GitHub Deployment Discovery
            </h2>
            <p className="text-xs text-muted-foreground">
              Automatic deployment forensics across all GitHub repositories (including unconnected accounts)
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <Button
            type="button"
            variant="outline"
            size="sm"
            loading={reanalyseMutation.isPending}
            onClick={() => reanalyseMutation.mutate()}
          >
            <RefreshCw
              className={cn(
                "h-3.5 w-3.5 text-primary",
                reanalyseMutation.isPending && "animate-spin"
              )}
            />
            {reanalyseMutation.isPending ? "Verifying..." : "Verify Identities"}
          </Button>
          <Link
            href="/settings?section=accounts"
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-card px-3 h-7 text-xs font-medium text-foreground hover:bg-accent transition-colors"
          >
            <KeyRound className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
            Connect Provider Accounts
          </Link>
        </div>
      </div>

      {/* Connected Provider Accounts Identity Summary */}
      {summary.connected_accounts && summary.connected_accounts.length > 0 && (
        <div className="rounded-lg border border-border bg-secondary/35 p-3.5 space-y-2.5">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
            Verified Connected Provider Identities ({summary.connected_accounts.length})
          </p>
          <div className="flex flex-wrap gap-2">
            {summary.connected_accounts.map((acc) => (
              <div
                key={acc.id}
                className="flex items-center flex-wrap gap-2 rounded-lg border border-border bg-card px-3 py-1.5 text-xs shadow-2xs"
              >
                <span className="rounded-md px-1.5 py-0.5 text-[10px] font-semibold uppercase bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border border-emerald-500/25">
                  {acc.provider}
                </span>
                <span className="font-medium text-foreground">
                  {acc.account_email || acc.account_name || acc.display_name}
                </span>
                {acc.account_name && acc.account_email && (
                  <span className="text-muted-foreground">({acc.account_name})</span>
                )}
                {acc.team_name && (
                  <span className="rounded-md bg-secondary border border-border px-1.5 py-0.5 text-[11px] text-muted-foreground">
                    Team: {acc.team_name}
                  </span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Discovery Status Counters */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
        <MetricPill
          label="Repos Analysed"
          value={`${summary.repositories_analysed}/${summary.repositories_total}`}
          color="text-foreground"
        />
        <MetricPill
          label="Verified"
          value={summary.deployments_verified}
          color="text-emerald-600 dark:text-emerald-400"
        />
        <MetricPill
          label="Detected (Unverified)"
          value={summary.deployments_detected_unverified}
          color="text-cyan-600 dark:text-cyan-400"
        />
        <MetricPill
          label="Possibly Deployed"
          value={summary.deployments_possibly_deployed}
          color="text-amber-600 dark:text-amber-400"
        />
        <MetricPill
          label="Account Required"
          value={summary.deployments_requiring_account_connection}
          color="text-orange-600 dark:text-orange-400"
        />
        <MetricPill
          label="Failed"
          value={summary.deployments_failed}
          color="text-red-600 dark:text-red-400"
        />
      </div>

      {/* Unconnected Accounts Detected */}
      {summary.unconnected_highlights.length > 0 && (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-semibold text-amber-800 dark:text-amber-300">
              <AlertTriangle className="h-4 w-4 text-amber-600 dark:text-amber-400" />
              Unconnected Provider Accounts Detected ({summary.unconnected_accounts_detected})
            </div>
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(summary.unconnected_by_provider).map(([prov, count]) => (
                <span
                  key={prov}
                  className="rounded-full bg-amber-500/15 border border-amber-500/30 px-2.5 py-0.5 text-[11px] font-medium text-amber-800 dark:text-amber-300 capitalize"
                >
                  {prov}: {count}
                </span>
              ))}
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {summary.unconnected_highlights.slice(0, 6).map((item) => (
              <DiscoveryHighlightRow key={item.id} item={item} />
            ))}
          </div>
        </div>
      )}

      {/* Needs Review / Possibly Deployed Action Queue */}
      {summary.needs_review_items.length > 0 && (
        <div className="rounded-lg border border-border bg-secondary/35 p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
              <HelpCircle className="h-4 w-4 text-amber-600 dark:text-amber-400" />
              Review Deployment Clues ({summary.needs_review_items.length})
            </div>
          </div>
          <div className="space-y-2">
            {summary.needs_review_items.slice(0, 5).map((item) => {
              const cfg =
                DISCOVERY_STATUS_CONFIG[item.status] ||
                DISCOVERY_STATUS_CONFIG.needs_review;
              return (
                <div
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-card px-3 py-2 text-xs"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      {item.project_id ? (
                        <Link
                          href={`/projects/${item.project_id}`}
                          className="font-medium text-foreground hover:text-primary transition-colors"
                        >
                          {item.repository_full_name}
                        </Link>
                      ) : (
                        <span className="font-medium text-foreground">
                          {item.repository_full_name}
                        </span>
                      )}
                      <span className="rounded px-1.5 py-0.5 text-[10px] font-medium uppercase bg-secondary border border-border text-foreground">
                        {item.provider}
                      </span>
                      <span
                        className={cn(
                          "rounded-full border px-2 py-0.5 text-[10px] font-medium",
                          cfg.badgeClass
                        )}
                      >
                        {cfg.shortLabel}
                      </span>
                    </div>
                    <p className="text-[11px] text-muted-foreground mt-0.5 truncate">
                      {item.reason}
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <Button
                      type="button"
                      size="xs"
                      variant="outline"
                      disabled={reviewMutation.isPending}
                      onClick={() => handleReview(item.id, "confirm")}
                      className="text-emerald-700 dark:text-emerald-400 border-emerald-500/30 hover:bg-emerald-500/10"
                      title="Confirm discovery"
                    >
                      <Check className="h-3 w-3" /> Confirm
                    </Button>
                    <Button
                      type="button"
                      size="xs"
                      variant="ghost"
                      disabled={reviewMutation.isPending}
                      onClick={() => handleReview(item.id, "reject")}
                      title="Dismiss false positive"
                    >
                      <X className="h-3 w-3" /> Dismiss
                    </Button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}

function MetricPill({
  label,
  value,
  color,
}: {
  label: string;
  value: string | number;
  color: string;
}) {
  return (
    <div className="rounded-lg border border-border bg-background/60 px-3 py-2.5">
      <p className="text-[11px] text-muted-foreground truncate">{label}</p>
      <p className={cn("text-lg font-semibold tabular-nums mt-0.5", color)}>
        {value}
      </p>
    </div>
  );
}

function DiscoveryHighlightRow({ item }: { item: GitHubDeploymentDiscovery }) {
  return (
    <div className="flex items-center justify-between gap-2 rounded-lg border border-border bg-card px-3 py-2.5 text-xs">
      <div className="min-w-0">
        <div className="flex items-center gap-1.5 flex-wrap">
          {item.project_id ? (
            <Link
              href={`/projects/${item.project_id}`}
              className="font-semibold text-foreground hover:text-primary truncate"
            >
              {item.repository_name}
            </Link>
          ) : (
            <span className="font-semibold text-foreground truncate">
              {item.repository_name}
            </span>
          )}
          <span className="rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase bg-amber-500/15 text-amber-800 dark:text-amber-300 border border-amber-500/25">
            {item.provider}
          </span>
          <span className="rounded px-1.5 py-0.5 text-[10px] font-medium bg-secondary border border-border text-muted-foreground">
            {item.is_account_unknown
              ? "UNKNOWN"
              : item.provider_team_name || item.provider_account_hint || "UNKNOWN"}
          </span>
        </div>
        {item.deployment_url && (
          <a
            href={item.deployment_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-[11px] text-muted-foreground hover:text-primary mt-1 truncate max-w-full"
          >
            {item.deployment_url}
            <ExternalLink className="h-2.5 w-2.5 shrink-0" />
          </a>
        )}
      </div>
      <div className="shrink-0">
        {item.is_url_live === true ? (
          <span title="Live HTTP 2xx/3xx">
            <CheckCircle2 className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
          </span>
        ) : item.is_url_live === false ? (
          <span title="URL unreachable">
            <XCircle className="h-4 w-4 text-red-600 dark:text-red-400" />
          </span>
        ) : null}
      </div>
    </div>
  );
}
