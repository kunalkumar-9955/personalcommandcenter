"use client";

import Link from "next/link";
import {
  Layers,
  Rocket,
  Clock,
  AlertCircle,
  GitBranch,
  HardDrive,
  Github,
  Cloud,
  Server,
  Globe,
  Ban,
  ArrowUpRight,
} from "lucide-react";
import { DashboardStats } from "@/types";
import { cn } from "@/lib/utils";

interface PrimaryKpi {
  label: string;
  value: number;
  sublabel: string;
  href: string;
  icon: React.ElementType;
  accentClass: string;
  iconBgClass: string;
}

interface StatsCardsProps {
  stats: DashboardStats;
}

export function StatsCards({ stats }: StatsCardsProps) {
  const fullyDeployed = stats.fully_deployed_projects ?? stats.github_deployed ?? 0;
  const partiallyDeployed = stats.partially_deployed_projects ?? stats.partially_deployed ?? 0;
  const notDeployed =
    stats.not_deployed_projects ?? (stats.local_only ?? 0) + (stats.github_only ?? 0);
  const needsReviewTotal = stats.needs_review ?? 0;
  const classificationReview = stats.needs_classification_review ?? 0;

  const primaryKpis: PrimaryKpi[] = [
    {
      label: "Total Unique Projects",
      value: stats.total ?? 0,
      sublabel: `${stats.technical_projects ?? 0} technical · ${stats.non_technical_projects ?? 0} non-tech · ${stats.college_assignments ?? 0} assignments`,
      href: "/projects",
      icon: Layers,
      accentClass: "text-primary",
      iconBgClass: "bg-primary/10 text-primary",
    },
    {
      label: "Fully Deployed",
      value: fullyDeployed,
      sublabel:
        partiallyDeployed > 0
          ? `+${partiallyDeployed} partially deployed`
          : "Verified live endpoints",
      href: "/deployed",
      icon: Rocket,
      accentClass: "text-emerald-600 dark:text-emerald-400",
      iconBgClass: "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
    },
    {
      label: "Not Deployed",
      value: notDeployed,
      sublabel: `${stats.github_only ?? 0} GitHub only · ${stats.local_only ?? 0} local only`,
      href: "/not-deployed",
      icon: Clock,
      accentClass: "text-amber-600 dark:text-amber-400",
      iconBgClass: "bg-amber-500/10 text-amber-600 dark:text-amber-400",
    },
    {
      label: "Needs Review",
      value: needsReviewTotal,
      sublabel:
        classificationReview > 0
          ? `${classificationReview} need classification review`
          : "Ambiguous repo/account matches",
      href: "/needs-review",
      icon: AlertCircle,
      accentClass:
        needsReviewTotal > 0
          ? "text-red-600 dark:text-red-400"
          : "text-muted-foreground",
      iconBgClass:
        needsReviewTotal > 0
          ? "bg-red-500/10 text-red-600 dark:text-red-400"
          : "bg-secondary text-muted-foreground",
    },
  ];

  const secondaryMetrics = [
    {
      label: "Partially Deployed",
      value: partiallyDeployed,
      sub: "Partial stack live",
      icon: GitBranch,
      href: "/deployed",
    },
    {
      label: "Local Projects",
      value: stats.local_projects ?? stats.local_only ?? 0,
      sub: `${stats.desktop_projects ?? 0} Desktop · ${stats.e_drive_projects ?? 0} E:`,
      icon: HardDrive,
      href: "/local-only",
    },
    {
      label: "GitHub Repositories",
      value: stats.github_repositories ?? 0,
      sub:
        (stats.github_archived_repositories ?? 0) > 0
          ? `${stats.github_archived_repositories} archived repos`
          : "Accessible repos",
      icon: Github,
      href: "/github-repos",
    },
    {
      label: "Vercel Projects",
      value: stats.vercel_projects ?? 0,
      sub: `${stats.vercel_deployment_records ?? stats.vercel_deployments ?? 0} deployments`,
      icon: Cloud,
      href: "/settings?section=vercel",
    },
    {
      label: "Render Services",
      value: stats.render_services ?? 0,
      sub: `${stats.render_deployment_records ?? stats.render_deployments ?? 0} deployments`,
      icon: Server,
      href: "/settings?section=render",
    },
    {
      label: "Netlify Sites",
      value: stats.netlify_sites ?? 0,
      sub: `${stats.netlify_deployment_records ?? stats.netlify_deployments ?? 0} deployments`,
      icon: Globe,
      href: "/settings?section=netlify",
    },
    {
      label: "Excluded Automation",
      value: stats.cancelled_excluded ?? 0,
      sub: "Kept visible, AI skipped",
      icon: Ban,
      href: "/agent?tab=cancelled",
    },
  ];

  return (
    <div className="space-y-3">
      {/* Primary 4 KPI cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {primaryKpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <Link
              key={kpi.label}
              href={kpi.href}
              className="saas-card-interactive rounded-xl p-5 flex flex-col justify-between gap-3 group focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-muted-foreground">
                  {kpi.label}
                </span>
                <div className={cn("w-7 h-7 rounded-lg flex items-center justify-center", kpi.iconBgClass)}>
                  <Icon className="w-3.5 h-3.5" />
                </div>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-3xl font-semibold tracking-tight text-foreground tabular-nums">
                  {kpi.value}
                </span>
                <ArrowUpRight className="w-4 h-4 text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity" />
              </div>
              <p className="text-[11px] text-muted-foreground truncate">{kpi.sublabel}</p>
            </Link>
          );
        })}
      </div>

      {/* Compact Secondary Metrics Strip (repo/service/deployment counts strictly separated) */}
      <div className="saas-card rounded-xl p-2 grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 divide-y sm:divide-y-0 sm:divide-x divide-border/60">
        {secondaryMetrics.map((m) => {
          const Icon = m.icon;
          return (
            <Link
              key={m.label}
              href={m.href}
              className="px-3 py-2 flex flex-col gap-0.5 hover:bg-accent/50 rounded-lg transition-colors min-w-0"
            >
              <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                <Icon className="w-3 h-3 flex-shrink-0" />
                <span className="truncate">{m.label}</span>
              </div>
              <div className="text-base font-semibold text-foreground tabular-nums">
                {m.value}
              </div>
              <div className="text-[10px] text-muted-foreground/85 truncate">{m.sub}</div>
            </Link>
          );
        })}
      </div>
    </div>
  );
}
