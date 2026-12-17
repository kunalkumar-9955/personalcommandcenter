"use client";

import Link from "next/link";
import {
  RefreshCw,
  CheckCircle2,
  AlertCircle,
  WifiOff,
  Search,
  Menu,
} from "lucide-react";
import { useSyncStatus, useSyncAll } from "@/hooks/useSyncStatus";
import { formatRelativeTime, cn } from "@/lib/utils";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { Button } from "@/components/ui/Button";

interface SyncBarProps {
  onOpenSearch: () => void;
  onOpenMobileMenu: () => void;
}

export function SyncBar({ onOpenSearch, onOpenMobileMenu }: SyncBarProps) {
  const { data: syncStatus, isLoading } = useSyncStatus();
  const syncAll = useSyncAll();

  const isSyncing = syncStatus?.is_syncing || syncAll.isPending;
  const lastSync =
    syncStatus?.last_local_scan ||
    syncStatus?.last_github_sync ||
    syncStatus?.last_vercel_sync ||
    syncStatus?.last_render_sync ||
    syncStatus?.last_netlify_sync;

  return (
    <header className="h-14 sticky top-0 z-30 bg-card/90 backdrop-blur-md border-b border-border px-4 sm:px-6 flex items-center justify-between gap-3">
      {/* Left: mobile menu + global search trigger */}
      <div className="flex items-center gap-2.5 flex-1 min-w-0">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="lg:hidden p-2 rounded-lg text-muted-foreground hover:text-foreground hover:bg-accent transition-colors"
        >
          <Menu className="w-4 h-4" />
        </button>

        <button
          type="button"
          onClick={onOpenSearch}
          className={cn(
            "flex items-center justify-between gap-3 w-full max-w-sm px-3 py-1.5 h-8 rounded-lg",
            "bg-background border border-border text-xs text-muted-foreground",
            "hover:border-muted-foreground/40 hover:text-foreground transition-colors",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          )}
        >
          <span className="flex items-center gap-2 truncate">
            <Search className="w-3.5 h-3.5 flex-shrink-0" />
            <span className="truncate">Search projects, repos, accounts, tech...</span>
          </span>
          <kbd className="hidden sm:inline-flex items-center text-[10px] font-mono px-1.5 py-0.5 rounded bg-secondary border border-border text-muted-foreground flex-shrink-0">
            Ctrl K
          </kbd>
        </button>
      </div>

      {/* Middle-right: compact provider health indicators */}
      <div className="hidden xl:flex items-center gap-3 text-xs">
        <ProviderPill
          label="GitHub"
          connected={syncStatus?.github_connected}
          status={syncStatus?.github_status}
          isLoading={isLoading}
          href="/settings?section=github"
        />
        <MultiProviderPill
          label="Vercel"
          health={syncStatus?.provider_health?.vercel}
          isLoading={isLoading}
          href="/settings?section=vercel"
        />
        <MultiProviderPill
          label="Render"
          health={syncStatus?.provider_health?.render}
          isLoading={isLoading}
          href="/settings?section=render"
        />
        <MultiProviderPill
          label="Netlify"
          health={syncStatus?.provider_health?.netlify}
          isLoading={isLoading}
          href="/settings?section=netlify"
        />
      </div>

      {/* Far right: last synced status + Sync Now + single ThemeToggle */}
      <div className="flex items-center gap-2 sm:gap-3 flex-shrink-0">
        <div className="hidden md:flex items-center gap-1.5 text-xs text-muted-foreground">
          {isSyncing ? (
            <>
              <RefreshCw className="w-3.5 h-3.5 text-primary animate-spin" />
              <span className="text-primary font-medium">Syncing…</span>
            </>
          ) : lastSync ? (
            <>
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />
              <span>Synced {formatRelativeTime(lastSync)}</span>
            </>
          ) : (
            <>
              <AlertCircle className="w-3.5 h-3.5 text-amber-500" />
              <span>Not synced</span>
            </>
          )}
        </div>

        <Button
          variant="outline"
          size="sm"
          onClick={() => syncAll.mutate()}
          disabled={isSyncing}
          className="h-8 gap-1.5"
        >
          <RefreshCw className={cn("w-3.5 h-3.5", isSyncing && "animate-spin")} />
          <span className="hidden sm:inline">{isSyncing ? "Syncing" : "Sync Now"}</span>
        </Button>

        <ThemeToggle variant="compact" />
      </div>
    </header>
  );
}

function ProviderPill({
  label,
  connected,
  status,
  isLoading,
  href,
}: {
  label: string;
  connected?: boolean;
  status?: string;
  isLoading?: boolean;
  href: string;
}) {
  if (isLoading) {
    return <span className="text-[11px] text-muted-foreground">{label}</span>;
  }

  const warning = status === "expired";

  return (
    <Link
      href={href}
      className="inline-flex items-center gap-1.5 px-2 py-1 rounded-md bg-secondary/60 border border-border/80 hover:border-muted-foreground/40 transition-colors"
    >
      {warning ? (
        <AlertCircle className="w-3 h-3 text-amber-500" />
      ) : connected ? (
        <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
      ) : (
        <WifiOff className="w-3 h-3 text-muted-foreground" />
      )}
      <span className="text-[11px] font-medium text-foreground">{label}</span>
    </Link>
  );
}

function MultiProviderPill({
  label,
  health,
  isLoading,
  href,
}: {
  label: string;
  health?: { total: number; failed: number; healthy: number };
  isLoading?: boolean;
  href: string;
}) {
  if (isLoading) {
    return <span className="text-[11px] text-muted-foreground">{label}</span>;
  }

  const total = health?.total ?? 0;
  const failed = health?.failed ?? 0;

  return (
    <Link
      href={href}
      className="inline-flex items-center gap-1.5 px-2 py-1 rounded-md bg-secondary/60 border border-border/80 hover:border-muted-foreground/40 transition-colors"
    >
      {total === 0 ? (
        <span className="w-1.5 h-1.5 rounded-full bg-muted-foreground/40" />
      ) : failed > 0 ? (
        <span className="w-1.5 h-1.5 rounded-full bg-amber-500" />
      ) : (
        <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
      )}
      <span className="text-[11px] font-medium text-foreground">{label}</span>
      {total > 0 && (
        <span className="text-[10px] text-muted-foreground tabular-nums">
          {total}
        </span>
      )}
    </Link>
  );
}
