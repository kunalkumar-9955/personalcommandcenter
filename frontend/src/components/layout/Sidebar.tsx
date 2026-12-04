"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  Rocket,
  Github,
  HardDrive,
  AlertCircle,
  Archive,
  Activity,
  Settings,
  RefreshCw,
  Command,
  LogOut,
  Sparkles,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useDashboardStats } from "@/hooks/useProjects";
import { useSyncAll } from "@/hooks/useSyncStatus";
import { useAuthStore } from "@/store/useAuthStore";
import { useAgentOverview } from "@/hooks/useAgent";

const navItems = [
  {
    label: "All Projects",
    href: "/",
    icon: LayoutDashboard,
    countKey: "total" as const,
  },
  {
    label: "Deployed",
    href: "/deployed",
    icon: Rocket,
    countKey: "github_deployed" as const,
    countColor: "bg-emerald-500/20 text-emerald-400",
  },
  {
    label: "GitHub Only",
    href: "/github-only",
    icon: Github,
    countKey: "github_only" as const,
    countColor: "bg-blue-500/20 text-blue-400",
  },
  {
    label: "Local Only",
    href: "/local-only",
    icon: HardDrive,
    countKey: "local_only" as const,
    countColor: "bg-amber-500/20 text-amber-400",
  },
  {
    label: "Needs Review",
    href: "/needs-review",
    icon: AlertCircle,
    countKey: "needs_review" as const,
    countColor: "bg-red-500/20 text-red-400",
    highlight: true,
  },
  {
    label: "Archived",
    href: "/archived",
    icon: Archive,
    countKey: "archived" as const,
    countColor: "bg-zinc-600/30 text-zinc-500",
  },
];

export function Sidebar() {
  const pathname = usePathname();
  const { data: stats } = useDashboardStats();
  const { data: agentOverview } = useAgentOverview();
  const syncAll = useSyncAll();
  const { user, logout } = useAuthStore();

  return (
    <aside className="w-64 flex-shrink-0 bg-zinc-950 border-r border-zinc-800 flex flex-col h-screen sticky top-0">
      {/* Logo */}
      <div className="p-5 border-b border-zinc-800">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-indigo-600 flex items-center justify-center">
            <Command className="w-4 h-4 text-white" />
          </div>
          <div>
            <h1 className="text-sm font-bold text-zinc-100 leading-tight">
              Project
            </h1>
            <p className="text-xs text-zinc-500 leading-tight">
              Command Center
            </p>
          </div>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto p-3 space-y-0.5">
        {navItems.map((item) => {
          const Icon = item.icon;
          const count = stats?.[item.countKey];
          const isActive = pathname === item.href || 
            (item.href !== "/" && pathname.startsWith(item.href));

          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "flex items-center justify-between px-3 py-2 rounded-lg text-sm transition-colors group",
                isActive
                  ? "bg-zinc-800 text-zinc-100"
                  : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200",
                item.highlight && !isActive && count && count > 0
                  ? "text-red-400 hover:text-red-300"
                  : ""
              )}
            >
              <div className="flex items-center gap-2.5">
                <Icon className="w-4 h-4 flex-shrink-0" />
                <span>{item.label}</span>
              </div>
              {count !== undefined && count > 0 && (
                <span
                  className={cn(
                    "text-xs px-1.5 py-0.5 rounded-full font-medium min-w-[20px] text-center",
                    item.countColor || "bg-zinc-800 text-zinc-400"
                  )}
                >
                  {count}
                </span>
              )}
            </Link>
          );
        })}

        <div className="pt-3 mt-3 border-t border-zinc-800">
          {/* AI Agent link */}
          <Link
            href="/agent"
            className={cn(
              "flex items-center justify-between px-3 py-2 rounded-lg text-sm transition-colors",
              pathname === "/agent" || pathname.startsWith("/agent")
                ? "bg-indigo-600/20 text-indigo-300"
                : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"
            )}
          >
            <div className="flex items-center gap-2.5">
              <Sparkles className="w-4 h-4 flex-shrink-0" />
              <span>AI Agent</span>
            </div>
            {agentOverview && agentOverview.waiting_approval > 0 && (
              <span className="text-xs px-1.5 py-0.5 rounded-full font-medium min-w-[20px] text-center bg-indigo-500/20 text-indigo-400">
                {agentOverview.waiting_approval}
              </span>
            )}
          </Link>

          <Link
            href="/sync-activity"
            className={cn(
              "flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition-colors",
              pathname === "/sync-activity"
                ? "bg-zinc-800 text-zinc-100"
                : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"
            )}
          >
            <Activity className="w-4 h-4" />
            <span>Sync Activity</span>
          </Link>
          <Link
            href="/settings"
            className={cn(
              "flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition-colors",
              pathname === "/settings"
                ? "bg-zinc-800 text-zinc-100"
                : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"
            )}
          >
            <Settings className="w-4 h-4" />
            <span>Settings</span>
          </Link>
        </div>
      </nav>

      {/* Bottom: sync + user */}
      <div className="p-3 border-t border-zinc-800 space-y-1">
        <button
          onClick={() => syncAll.mutate()}
          disabled={syncAll.isPending}
          className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200 transition-colors disabled:opacity-50"
        >
          <RefreshCw
            className={cn("w-4 h-4", syncAll.isPending && "animate-spin")}
          />
          <span>{syncAll.isPending ? "Syncing..." : "Sync Now"}</span>
        </button>

        {user && (
          <div className="flex items-center justify-between px-3 py-2">
            <span className="text-xs text-zinc-500 truncate">
              {user.username}
            </span>
            <button
              onClick={logout}
              className="text-zinc-600 hover:text-zinc-400 transition-colors"
              title="Logout"
            >
              <LogOut className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
      </div>
    </aside>
  );
}
