"use client";

import { useState, useMemo } from "react";
import { Sparkles, RefreshCw, Clock } from "lucide-react";
import { StatsCards } from "@/components/dashboard/StatsCards";
import { DiscoverySourcesPanel } from "@/components/dashboard/DiscoverySourcesPanel";
import { AnalyticsCharts } from "@/components/dashboard/AnalyticsCharts";
import { QuickActionsBar } from "@/components/dashboard/QuickActionsBar";
import { AttentionPanel } from "@/components/dashboard/AttentionPanel";
import { DeploymentDiscoveryPanel } from "@/components/dashboard/DeploymentDiscoveryPanel";
import { ProjectsGrid } from "@/components/projects/ProjectsGrid";
import { StatCardSkeleton } from "@/components/ui/Skeleton";
import { Button } from "@/components/ui/Button";
import { useDashboardStats, useProjects } from "@/hooks/useProjects";
import { useAnalyseAll, useSyncAll, useSyncStatus } from "@/hooks/useSyncStatus";
import { ProjectListItem } from "@/types";
import { formatRelativeTime } from "@/lib/utils";

export default function DashboardPage() {
  const { data: stats, isLoading: statsLoading } = useDashboardStats();
  const { data: syncStatus } = useSyncStatus();
  const { data: allProjectsResp } = useProjects({ page_size: 200 });
  const analyseAll = useAnalyseAll();
  const syncAll = useSyncAll();

  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [selectedProjects, setSelectedProjects] = useState<ProjectListItem[]>([]);

  const allProjects = useMemo(
    () => allProjectsResp?.results ?? [],
    [allProjectsResp]
  );

  const lastSynced =
    syncStatus?.last_local_scan ||
    syncStatus?.last_github_sync ||
    syncStatus?.last_vercel_sync ||
    syncStatus?.last_render_sync ||
    syncStatus?.last_netlify_sync;

  const isBusy = Boolean(
    syncStatus?.is_syncing || syncAll.isPending || analyseAll.isPending
  );

  return (
    <div className="space-y-6">
      {/* Clean SaaS Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold text-foreground tracking-tight">
            Project Command Center
          </h1>
          <div className="flex items-center gap-3 flex-wrap mt-1">
            <p className="text-xs sm:text-sm text-muted-foreground">
              Unified global inventory across local storage, GitHub, Vercel, Render, and Netlify.
            </p>
            {lastSynced && (
              <span className="inline-flex items-center gap-1 text-[11px] text-muted-foreground bg-secondary/70 border border-border px-2 py-0.5 rounded-full">
                <Clock className="w-3 h-3" />
                Last synced {formatRelativeTime(lastSynced)}
              </span>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2 flex-shrink-0">
          <Button
            variant="outline"
            size="sm"
            onClick={() => syncAll.mutate()}
            loading={syncAll.isPending}
            disabled={isBusy}
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Sync Now
          </Button>
          <Button
            size="sm"
            onClick={() => analyseAll.mutate(true)}
            loading={analyseAll.isPending}
            disabled={syncAll.isPending}
          >
            <Sparkles className="w-3.5 h-3.5" />
            {analyseAll.isPending ? "Analysing..." : "Analyse All Projects"}
          </Button>
        </div>
      </div>

      {/* Primary KPIs & Secondary Metrics */}
      {statsLoading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <StatCardSkeleton key={i} />
          ))}
        </div>
      ) : stats ? (
        <StatsCards stats={stats} />
      ) : null}

      {/* Action Recommended Banner (only renders if attention items > 0) */}
      <AttentionPanel />

      {/* Discovery Sources (Local, GitHub, Vercel/Render/Netlify accounts) */}
      <DiscoverySourcesPanel
        failedSources={analyseAll.data?.data?.failed_sources ?? []}
      />

      {/* Visual Analytics Section (Real Data Only) */}
      {stats && <AnalyticsCharts stats={stats} projects={allProjects} />}

      {/* GitHub Deployment Discovery Insights */}
      <DeploymentDiscoveryPanel />

      {/* Quick Actions Bar */}
      <QuickActionsBar
        selectedProjects={selectedProjects}
        onClearSelection={() => {
          setSelectedIds(new Set());
          setSelectedProjects([]);
        }}
      />

      {/* Unified Recent Projects Table + View Toggle */}
      <section className="space-y-3" aria-label="Unified project inventory">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-foreground">
            Recent Projects
          </h2>
          <span className="text-xs text-muted-foreground">
            Select rows to batch-push or deploy via Quick Actions
          </span>
        </div>
        <ProjectsGrid
          showFilters
          defaultView="table"
          selectedIds={selectedIds}
          onSelectedProjectsChange={(projs, ids) => {
            setSelectedIds(ids);
            setSelectedProjects(projs);
          }}
        />
      </section>
    </div>
  );
}
