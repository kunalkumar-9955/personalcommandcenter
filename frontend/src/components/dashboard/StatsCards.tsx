"use client";

import Link from "next/link";
import { Rocket, Github, HardDrive, AlertCircle, Layers, Monitor, Database } from "lucide-react";
import { DashboardStats } from "@/types";
import { cn } from "@/lib/utils";

interface StatCardProps {
  title: string;
  value: number;
  icon: React.ReactNode;
  color: string;
  bgColor: string;
  href?: string;
  description?: string;
  size?: "normal" | "compact";
}

function StatCard({ title, value, icon, color, bgColor, href, description, size = "normal" }: StatCardProps) {
  const content = (
    <div
      className={cn(
        "bg-zinc-900 border border-zinc-800 rounded-xl",
        "hover:border-zinc-700 transition-colors",
        href && value > 0 && "cursor-pointer",
        size === "compact" ? "p-4" : "p-6"
      )}
    >
      <div className={cn("flex items-start justify-between", size === "compact" ? "mb-3" : "mb-4")}>
        <div
          className={cn(
            "rounded-lg flex items-center justify-center",
            bgColor,
            size === "compact" ? "w-8 h-8" : "w-10 h-10"
          )}
        >
          <div className={color}>{icon}</div>
        </div>
        {value > 0 && href && (
          <span className="text-xs text-zinc-600 hover:text-zinc-400">View →</span>
        )}
      </div>
      <div>
        <div className={cn(
          "font-bold text-zinc-100 tabular-nums",
          size === "compact" ? "text-2xl" : "text-3xl"
        )}>
          {value}
        </div>
        <div className={cn("text-zinc-500 mt-1", size === "compact" ? "text-xs" : "text-sm")}>{title}</div>
        {description && (
          <div className="text-xs text-zinc-600 mt-0.5">{description}</div>
        )}
      </div>
    </div>
  );

  if (href && value > 0) {
    return <Link href={href}>{content}</Link>;
  }
  return content;
}

interface StatsCardsProps {
  stats: DashboardStats;
}

export function StatsCards({ stats }: StatsCardsProps) {
  return (
    <div className="space-y-4">
      {/* Primary stats row */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4">
        <StatCard
          title="Total Projects"
          value={stats.total}
          icon={<Layers className="w-5 h-5" />}
          color="text-indigo-400"
          bgColor="bg-indigo-500/10"
          href="/"
        />
        <StatCard
          title="Deployed"
          value={stats.github_deployed}
          icon={<Rocket className="w-5 h-5" />}
          color="text-emerald-400"
          bgColor="bg-emerald-500/10"
          href="/deployed"
          description="Live frontend deployment"
        />
        <StatCard
          title="GitHub Only"
          value={stats.github_only}
          icon={<Github className="w-5 h-5" />}
          color="text-blue-400"
          bgColor="bg-blue-500/10"
          href="/github-only"
          description="Not yet deployed"
        />
        <StatCard
          title="Local Only"
          value={stats.local_only}
          icon={<HardDrive className="w-5 h-5" />}
          color="text-amber-400"
          bgColor="bg-amber-500/10"
          href="/local-only"
          description="Never pushed to GitHub"
        />
        <StatCard
          title="Needs Review"
          value={stats.needs_review}
          icon={<AlertCircle className="w-5 h-5" />}
          color="text-red-400"
          bgColor="bg-red-500/10"
          href="/needs-review"
          description="Cannot auto-determine"
        />
      </div>

      {/* Location breakdown row */}
      {(stats.desktop_projects > 0 || stats.e_drive_projects > 0) && (
        <div className="grid grid-cols-2 gap-4">
          <StatCard
            title="Desktop Projects"
            value={stats.desktop_projects}
            icon={<Monitor className="w-4 h-4" />}
            color="text-violet-400"
            bgColor="bg-violet-500/10"
            description={`C:\\Users\\...\\Desktop`}
            size="compact"
          />
          <StatCard
            title="E Drive Projects"
            value={stats.e_drive_projects}
            icon={<Database className="w-4 h-4" />}
            color="text-cyan-400"
            bgColor="bg-cyan-500/10"
            description="E:\\"
            size="compact"
          />
        </div>
      )}
    </div>
  );
}
