"use client";

import { useState, useEffect, Suspense } from "react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import {
  LayoutDashboard,
  Layers,
  Rocket,
  Clock,
  AlertCircle,
  Github,
  HardDrive,
  Trash2,
  Archive,
  Sparkles,
  ListChecks,
  Activity,
  Cloud,
  Server,
  Globe,
  Users,
  Settings,
  Command,
  LogOut,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useDashboardStats } from "@/hooks/useProjects";
import { useAuthStore } from "@/store/useAuthStore";
import { useAgentOverview } from "@/hooks/useAgent";

interface NavItem {
  label: string;
  href: string;
  icon: React.ElementType;
  badge?: number;
  badgeTone?: "neutral" | "success" | "warning" | "danger" | "primary" | "info";
  sectionParam?: string;
}

interface NavGroup {
  title: string;
  items: NavItem[];
}

const BADGE_TONE_CLASSES: Record<NonNullable<NavItem["badgeTone"]>, string> = {
  neutral: "bg-secondary text-muted-foreground",
  primary: "bg-indigo-500/15 text-indigo-600 dark:text-indigo-300",
  success: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-400",
  warning: "bg-amber-500/15 text-amber-700 dark:text-amber-400",
  danger: "bg-red-500/15 text-red-700 dark:text-red-400",
  info: "bg-sky-500/15 text-sky-700 dark:text-sky-400",
};

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onMobileClose: () => void;
}

function SidebarContent({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onMobileClose,
}: SidebarProps) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const activeSection = searchParams.get("section");
  const { data: stats } = useDashboardStats();
  const { data: agentOverview } = useAgentOverview();
  const { user, logout } = useAuthStore();

  const notDeployedCount =
    stats?.not_deployed_projects ??
    (stats ? (stats.local_only ?? 0) + (stats.github_only ?? 0) : undefined);

  const deployedCount =
    stats?.fully_deployed_projects ?? stats?.github_deployed;

  const queueCount = agentOverview
    ? (agentOverview.waiting_approval ?? 0) + (agentOverview.currently_executing ?? 0)
    : undefined;

  const groups: NavGroup[] = [
    {
      title: "Overview",
      items: [
        { label: "Dashboard", href: "/", icon: LayoutDashboard },
        {
          label: "All Projects",
          href: "/projects",
          icon: Layers,
          badge: stats?.total,
          badgeTone: "neutral",
        },
        {
          label: "Deployed",
          href: "/deployed",
          icon: Rocket,
          badge: deployedCount,
          badgeTone: "success",
        },
        {
          label: "Not Deployed",
          href: "/not-deployed",
          icon: Clock,
          badge: notDeployedCount,
          badgeTone: "warning",
        },
        {
          label: "Needs Review",
          href: "/needs-review",
          icon: AlertCircle,
          badge: stats?.needs_review,
          badgeTone: "danger",
        },
      ],
    },
    {
      title: "Project Management",
      items: [
        {
          label: "GitHub Repositories",
          href: "/github-repos",
          icon: Github,
          badge: stats?.github_repositories,
          badgeTone: "info",
        },
        {
          label: "Local Projects",
          href: "/local-only",
          icon: HardDrive,
          badge: stats?.local_projects ?? stats?.local_only,
          badgeTone: "neutral",
        },
        {
          label: "Removed Projects",
          href: "/removed",
          icon: Trash2,
          badge: stats?.removed_projects,
          badgeTone: "neutral",
        },
        {
          label: "Archived Projects",
          href: "/archived",
          icon: Archive,
          badge: stats?.archived,
          badgeTone: "neutral",
        },
      ],
    },
    {
      title: "Automation",
      items: [
        {
          label: "AI Agent",
          href: "/agent",
          icon: Sparkles,
          badge: agentOverview?.waiting_approval,
          badgeTone: "primary",
        },
        {
          label: "Deployment Queue",
          href: "/deployment-queue",
          icon: ListChecks,
          badge: queueCount,
          badgeTone: "primary",
        },
        { label: "Sync Activity", href: "/sync-activity", icon: Activity },
      ],
    },
    {
      title: "Integrations",
      items: [
        {
          label: "GitHub",
          href: "/settings?section=github",
          icon: Github,
          sectionParam: "github",
        },
        {
          label: "Vercel",
          href: "/settings?section=vercel",
          icon: Cloud,
          sectionParam: "vercel",
        },
        {
          label: "Render",
          href: "/settings?section=render",
          icon: Server,
          sectionParam: "render",
        },
        {
          label: "Netlify",
          href: "/settings?section=netlify",
          icon: Globe,
          sectionParam: "netlify",
        },
        {
          label: "Connected Accounts",
          href: "/settings?section=accounts",
          icon: Users,
          sectionParam: "accounts",
        },
      ],
    },
    {
      title: "System",
      items: [{ label: "Settings", href: "/settings", icon: Settings }],
    },
  ];

  const isItemActive = (item: NavItem): boolean => {
    if (item.sectionParam) {
      return pathname === "/settings" && activeSection === item.sectionParam;
    }
    if (item.href === "/settings") {
      return pathname === "/settings" && !activeSection;
    }
    if (item.href === "/") {
      return pathname === "/";
    }
    return pathname === item.href || pathname.startsWith(`${item.href}/`);
  };

  const renderSidebarBody = (isMobile = false) => {
    const isCollapsed = collapsed && !isMobile;

    return (
      <div className="flex flex-col h-full bg-card border-r border-border select-none">
        {/* Brand header */}
        <div
          className={cn(
            "h-14 flex items-center border-b border-border px-3.5",
            isCollapsed ? "justify-center" : "justify-between"
          )}
        >
          <Link
            href="/"
            onClick={isMobile ? onMobileClose : undefined}
            className="flex items-center gap-2.5 min-w-0"
          >
            <div className="w-7 h-7 rounded-lg bg-primary flex items-center justify-center flex-shrink-0 shadow-sm">
              <Command className="w-3.5 h-3.5 text-primary-foreground" />
            </div>
            {!isCollapsed && (
              <div className="min-w-0">
                <span className="text-sm font-semibold text-foreground tracking-tight block leading-none">
                  Command Center
                </span>
                <span className="text-[11px] text-muted-foreground block mt-0.5 leading-none">
                  Global Inventory
                </span>
              </div>
            )}
          </Link>

          {isMobile ? (
            <button
              type="button"
              onClick={onMobileClose}
              aria-label="Close navigation menu"
              className="p-1.5 rounded-md text-muted-foreground hover:text-foreground hover:bg-accent"
            >
              <X className="w-4 h-4" />
            </button>
          ) : (
            !isCollapsed && (
              <button
                type="button"
                onClick={onToggleCollapse}
                aria-label="Collapse sidebar"
                title="Collapse sidebar"
                className="p-1.5 rounded-md text-muted-foreground hover:text-foreground hover:bg-accent transition-colors"
              >
                <PanelLeftClose className="w-4 h-4" />
              </button>
            )
          )}
        </div>

        {/* Navigation groups */}
        <nav
          aria-label="Main navigation"
          className="flex-1 overflow-y-auto px-2.5 py-3 space-y-5"
        >
          {isCollapsed && (
            <div className="flex justify-center pb-1">
              <button
                type="button"
                onClick={onToggleCollapse}
                aria-label="Expand sidebar"
                title="Expand sidebar"
                className="p-1.5 rounded-md text-muted-foreground hover:text-foreground hover:bg-accent transition-colors"
              >
                <PanelLeftOpen className="w-4 h-4" />
              </button>
            </div>
          )}

          {groups.map((group) => (
            <div key={group.title} className="space-y-1">
              {!isCollapsed && (
                <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground/75">
                  {group.title}
                </div>
              )}
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const active = isItemActive(item);
                  const showBadge =
                    item.badge !== undefined && item.badge > 0 && !isCollapsed;

                  return (
                    <Link
                      key={item.label}
                      href={item.href}
                      onClick={isMobile ? onMobileClose : undefined}
                      title={isCollapsed ? item.label : undefined}
                      className={cn(
                        "flex items-center rounded-lg text-[13px] font-medium transition-colors",
                        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                        isCollapsed
                          ? "justify-center p-2"
                          : "justify-between px-2.5 py-1.5",
                        active
                          ? "bg-primary/12 text-foreground border border-primary/20"
                          : "text-muted-foreground hover:bg-accent hover:text-foreground border border-transparent"
                      )}
                    >
                      <span className="flex items-center gap-2.5 min-w-0">
                        <Icon
                          className={cn(
                            "w-4 h-4 flex-shrink-0",
                            active ? "text-primary" : "text-muted-foreground"
                          )}
                        />
                        {!isCollapsed && (
                          <span className="truncate">{item.label}</span>
                        )}
                      </span>
                      {showBadge && (
                        <span
                          className={cn(
                            "text-[11px] px-1.5 py-0.5 rounded-full font-medium tabular-nums min-w-[20px] text-center leading-none",
                            BADGE_TONE_CLASSES[item.badgeTone ?? "neutral"]
                          )}
                        >
                          {item.badge}
                        </span>
                      )}
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        {/* Footer: user profile only (no duplicate Dark Mode toggle here) */}
        {user && (
          <div
            className={cn(
              "p-3 border-t border-border",
              isCollapsed ? "flex justify-center" : ""
            )}
          >
            {isCollapsed ? (
              <button
                type="button"
                onClick={logout}
                title={`Sign out (${user.username})`}
                aria-label="Sign out"
                className="p-2 rounded-lg text-muted-foreground hover:text-foreground hover:bg-accent transition-colors"
              >
                <LogOut className="w-4 h-4" />
              </button>
            ) : (
              <div className="flex items-center justify-between gap-2 px-1.5 py-1 rounded-lg bg-secondary/50 border border-border/60">
                <div className="flex items-center gap-2 min-w-0">
                  <div className="w-6 h-6 rounded-full bg-primary/15 text-primary flex items-center justify-center text-[11px] font-semibold flex-shrink-0">
                    {(user.username?.[0] || "U").toUpperCase()}
                  </div>
                  <div className="min-w-0">
                    <p className="text-xs font-medium text-foreground truncate">
                      {user.username}
                    </p>
                    {user.github_username && (
                      <p className="text-[10px] text-muted-foreground truncate">
                        @{user.github_username}
                      </p>
                    )}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={logout}
                  title="Sign out"
                  aria-label="Sign out"
                  className="p-1.5 rounded-md text-muted-foreground hover:text-foreground hover:bg-accent transition-colors flex-shrink-0"
                >
                  <LogOut className="w-3.5 h-3.5" />
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    );
  };

  return (
    <>
      {/* Desktop rail */}
      <aside
        className={cn(
          "hidden lg:block flex-shrink-0 h-screen sticky top-0 transition-[width] duration-200",
          collapsed ? "w-[68px]" : "w-64"
        )}
      >
        {renderSidebarBody(false)}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 lg:hidden flex"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation menu"
        >
          <div
            className="fixed inset-0 bg-black/60 backdrop-blur-xs"
            onClick={onMobileClose}
          />
          <aside className="relative w-72 max-w-[85vw] h-full z-10 shadow-2xl">
            {renderSidebarBody(true)}
          </aside>
        </div>
      )}
    </>
  );
}

export function Sidebar(props: SidebarProps) {
  useEffect(() => {
    if (!props.mobileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") props.onMobileClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [props]);

  return (
    <Suspense
      fallback={
        <aside className="hidden lg:block w-64 flex-shrink-0 h-screen bg-card border-r border-border" />
      }
    >
      <SidebarContent {...props} />
    </Suspense>
  );
}
