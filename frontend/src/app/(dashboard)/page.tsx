"use client";

import { StatsCards } from "@/components/dashboard/StatsCards";
import { ProjectsGrid } from "@/components/projects/ProjectsGrid";
import { AttentionPanel } from "@/components/dashboard/AttentionPanel";
import { ProviderSummaryWidget } from "@/components/dashboard/ProviderSummary";
import { StatCardSkeleton } from "@/components/ui/Skeleton";
import { useDashboardStats } from "@/hooks/useProjects";

export default function DashboardPage() {
  const { data: stats, isLoading } = useDashboardStats();

  return (
    <div className="space-y-8">
      {/* Page header */}
      <div>
        <h1 className="text-2xl font-bold text-zinc-100 tracking-tight">
          Project Command Center
        </h1>
        <p className="text-sm text-zinc-500 mt-1">
          Your complete project inventory — local, GitHub, and deployed.
        </p>
      </div>

      {/* Stats cards */}
      {isLoading ? (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <StatCardSkeleton key={i} />
          ))}
        </div>
      ) : stats ? (
        <StatsCards stats={stats} />
      ) : null}

      {/* Attention panel */}
      <AttentionPanel />

      {/* Provider summary */}
      <ProviderSummaryWidget />

      {/* All projects */}
      <ProjectsGrid />
    </div>
  );
}
