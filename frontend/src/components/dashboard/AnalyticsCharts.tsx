"use client";

import { useMemo } from "react";
import { DashboardStats, ProjectListItem } from "@/types";
import { cn } from "@/lib/utils";

interface AnalyticsChartsProps {
  stats: DashboardStats;
  projects: ProjectListItem[];
}

interface Segment {
  label: string;
  value: number;
  color: string;
  dotClass: string;
}

function HorizontalBarCard({
  title,
  subtitle,
  segments,
  total,
}: {
  title: string;
  subtitle: string;
  segments: Segment[];
  total: number;
}) {
  const safeTotal = Math.max(total, 1);

  return (
    <div className="saas-card rounded-xl p-5 flex flex-col justify-between gap-4">
      <div>
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-foreground">{title}</h3>
          <span className="text-xs font-medium text-muted-foreground tabular-nums">
            {total} total
          </span>
        </div>
        <p className="text-xs text-muted-foreground mt-0.5">{subtitle}</p>
      </div>

      {/* Stacked proportional bar */}
      <div
        className="h-2.5 w-full rounded-full bg-secondary overflow-hidden flex"
        role="img"
        aria-label={`${title} bar chart`}
      >
        {segments
          .filter((s) => s.value > 0)
          .map((seg) => (
            <div
              key={seg.label}
              style={{
                width: `${(seg.value / safeTotal) * 100}%`,
                backgroundColor: seg.color,
              }}
              title={`${seg.label}: ${seg.value}`}
              className="h-full transition-all duration-300 first:rounded-l-full last:rounded-r-full"
            />
          ))}
      </div>

      {/* Clean legend breakdown */}
      <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
        {segments.map((seg) => {
          const pct = total > 0 ? Math.round((seg.value / total) * 100) : 0;
          return (
            <div key={seg.label} className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-2 text-muted-foreground truncate">
                <span className={cn("w-2 h-2 rounded-full flex-shrink-0", seg.dotClass)} />
                <span className="truncate">{seg.label}</span>
              </span>
              <span className="font-medium text-foreground tabular-nums flex-shrink-0">
                {seg.value}{" "}
                <span className="text-[10px] text-muted-foreground">({pct}%)</span>
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function DonutChartCard({
  title,
  subtitle,
  segments,
}: {
  title: string;
  subtitle: string;
  segments: Segment[];
}) {
  const total = segments.reduce((acc, s) => acc + s.value, 0);
  const size = 108;
  const stroke = 13;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;

  let cumulativeOffset = 0;

  return (
    <div className="saas-card rounded-xl p-5 flex flex-col justify-between gap-4">
      <div>
        <h3 className="text-sm font-semibold text-foreground">{title}</h3>
        <p className="text-xs text-muted-foreground mt-0.5">{subtitle}</p>
      </div>

      <div className="flex items-center gap-6 flex-wrap sm:flex-nowrap">
        <div className="relative flex-shrink-0" style={{ width: size, height: size }}>
          <svg
            width={size}
            height={size}
            viewBox={`0 0 ${size} ${size}`}
            className="-rotate-90"
            role="img"
            aria-label={`${title} donut chart`}
          >
            <circle
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke="hsl(var(--secondary))"
              strokeWidth={stroke}
            />
            {total > 0 &&
              segments
                .filter((s) => s.value > 0)
                .map((seg) => {
                  const dashLen = (seg.value / total) * circumference;
                  const dashOffset = -cumulativeOffset;
                  cumulativeOffset += dashLen;
                  return (
                    <circle
                      key={seg.label}
                      cx={size / 2}
                      cy={size / 2}
                      r={radius}
                      fill="none"
                      stroke={seg.color}
                      strokeWidth={stroke}
                      strokeDasharray={`${dashLen} ${circumference}`}
                      strokeDashoffset={dashOffset}
                      strokeLinecap="butt"
                    />
                  );
                })}
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
            <span className="text-lg font-semibold text-foreground tabular-nums leading-none">
              {total}
            </span>
            <span className="text-[10px] text-muted-foreground mt-0.5">projects</span>
          </div>
        </div>

        <div className="flex-1 w-full space-y-2 text-xs">
          {segments.map((seg) => (
            <div key={seg.label} className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-2 text-muted-foreground truncate">
                <span className={cn("w-2 h-2 rounded-full flex-shrink-0", seg.dotClass)} />
                <span className="truncate">{seg.label}</span>
              </span>
              <span className="font-medium text-foreground tabular-nums">
                {seg.value}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export function AnalyticsCharts({ stats, projects }: AnalyticsChartsProps) {
  // A. Project Distribution
  const projectSegments: Segment[] = [
    {
      label: "Technical Projects",
      value: stats.technical_projects ?? 0,
      color: "#6366F1",
      dotClass: "bg-indigo-500",
    },
    {
      label: "Non-Technical / Assignments",
      value: (stats.non_technical_projects ?? 0) + (stats.college_assignments ?? 0),
      color: "#F59E0B",
      dotClass: "bg-amber-500",
    },
    {
      label: "Excluded Automation",
      value: stats.cancelled_excluded ?? 0,
      color: "#64748B",
      dotClass: "bg-slate-500",
    },
    {
      label: "Removed Inventory",
      value: stats.removed_projects ?? 0,
      color: "#EF4444",
      dotClass: "bg-red-500",
    },
  ];
  const projectDistTotal = projectSegments.reduce((s, x) => s + x.value, 0);

  // B. Deployment Distribution
  const failedDeployments =
    stats.failed_deployments ?? stats.github_deployments_failed ?? 0;
  const deploymentSegments: Segment[] = [
    {
      label: "Fully Deployed",
      value: stats.fully_deployed_projects ?? stats.github_deployed ?? 0,
      color: "#10B981",
      dotClass: "bg-emerald-500",
    },
    {
      label: "Partially Deployed",
      value: stats.partially_deployed_projects ?? stats.partially_deployed ?? 0,
      color: "#06B6D4",
      dotClass: "bg-cyan-500",
    },
    {
      label: "Not Deployed",
      value:
        stats.not_deployed_projects ??
        (stats.local_only ?? 0) + (stats.github_only ?? 0),
      color: "#F59E0B",
      dotClass: "bg-amber-500",
    },
    {
      label: "Failed",
      value: failedDeployments,
      color: "#EF4444",
      dotClass: "bg-red-500",
    },
    {
      label: "Needs Review",
      value: stats.needs_review ?? 0,
      color: "#8B5CF6",
      dotClass: "bg-violet-500",
    },
  ];

  // C. Provider Distribution
  const providers = [
    {
      name: "Vercel",
      projects: stats.vercel_projects ?? 0,
      deploys: stats.vercel_deployment_records ?? stats.vercel_deployments ?? 0,
      colorClass: "bg-foreground",
    },
    {
      name: "Render",
      projects: stats.render_services ?? 0,
      deploys: stats.render_deployment_records ?? stats.render_deployments ?? 0,
      colorClass: "bg-violet-500",
    },
    {
      name: "Netlify",
      projects: stats.netlify_sites ?? 0,
      deploys: stats.netlify_deployment_records ?? stats.netlify_deployments ?? 0,
      colorClass: "bg-teal-500",
    },
    {
      name: "Other",
      projects: stats.other_provider_resources ?? 0,
      deploys: 0,
      colorClass: "bg-zinc-500",
    },
  ];
  const maxProviderProjects = Math.max(
    1,
    ...providers.map((p) => p.projects)
  );

  // D. Technology Distribution (from live stats.technology_distribution or project technologies array)
  const techItems = useMemo(() => {
    if (stats.technology_distribution && stats.technology_distribution.length > 0) {
      return stats.technology_distribution.slice(0, 7);
    }
    const counts = new Map<string, number>();
    projects.forEach((p) => {
      (p.technologies ?? []).forEach((t) => {
        counts.set(t, (counts.get(t) ?? 0) + 1);
      });
    });
    return Array.from(counts.entries())
      .map(([name, count]) => ({ name, count }))
      .sort((a, b) => b.count - a.count)
      .slice(0, 7);
  }, [stats.technology_distribution, projects]);

  const maxTechCount = Math.max(1, ...techItems.map((t) => t.count));

  return (
    <section aria-label="Visual analytics" className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-foreground">
          Inventory Analytics
        </h2>
        <span className="text-xs text-muted-foreground">
          Computed live from synchronized sources
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* A. Project Distribution */}
        <HorizontalBarCard
          title="Project Classification"
          subtitle="Technical applications vs non-technical folders & exclusions"
          segments={projectSegments}
          total={projectDistTotal}
        />

        {/* B. Deployment Distribution */}
        <DonutChartCard
          title="Deployment Coverage"
          subtitle="Live verification across unique projects"
          segments={deploymentSegments}
        />

        {/* C. Provider Distribution */}
        <div className="saas-card rounded-xl p-5 flex flex-col justify-between gap-4">
          <div>
            <h3 className="text-sm font-semibold text-foreground">
              Provider Distribution
            </h3>
            <p className="text-xs text-muted-foreground mt-0.5">
              Connected hosting services vs recorded builds
            </p>
          </div>
          <div className="space-y-3">
            {providers.map((prov) => (
              <div key={prov.name} className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-foreground">{prov.name}</span>
                  <span className="text-muted-foreground tabular-nums">
                    <span className="font-medium text-foreground">{prov.projects}</span>{" "}
                    services
                    {prov.deploys > 0 && ` · ${prov.deploys} deployments`}
                  </span>
                </div>
                <div className="h-2 w-full rounded-full bg-secondary overflow-hidden">
                  <div
                    className={cn("h-full rounded-full transition-all duration-300", prov.colorClass)}
                    style={{
                      width: `${prov.projects > 0 ? Math.max(4, (prov.projects / maxProviderProjects) * 100) : 0}%`,
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* D. Technology Distribution */}
        <div className="saas-card rounded-xl p-5 flex flex-col justify-between gap-4">
          <div>
            <h3 className="text-sm font-semibold text-foreground">
              Technology Stack Distribution
            </h3>
            <p className="text-xs text-muted-foreground mt-0.5">
              Detected frameworks and primary languages across active projects
            </p>
          </div>

          {techItems.length === 0 ? (
            <p className="text-xs text-muted-foreground py-6 text-center">
              No framework or language signals discovered yet. Run Analyse All Projects.
            </p>
          ) : (
            <div className="space-y-2.5">
              {techItems.map((item) => (
                <div key={item.name} className="flex items-center gap-3 text-xs">
                  <span className="w-24 truncate font-medium text-foreground flex-shrink-0">
                    {item.name}
                  </span>
                  <div className="flex-1 h-2 rounded-full bg-secondary overflow-hidden">
                    <div
                      className="h-full rounded-full bg-primary transition-all duration-300"
                      style={{
                        width: `${Math.max(6, (item.count / maxTechCount) * 100)}%`,
                      }}
                    />
                  </div>
                  <span className="w-8 text-right font-medium text-muted-foreground tabular-nums">
                    {item.count}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
