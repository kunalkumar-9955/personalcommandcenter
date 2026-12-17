"use client";

import { useEffect, useState, useMemo } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  Search,
  X,
  FolderGit2,
  Github,
  ExternalLink,
  UserCheck,
  ArrowRight,
  Compass,
} from "lucide-react";
import { api } from "@/lib/api";
import {
  ProjectListItem,
  ProviderAccount,
  CLASSIFICATION_CONFIG,
} from "@/types";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ProviderBadge } from "@/components/ui/ProviderBadge";
import { cn } from "@/lib/utils";

interface GlobalSearchModalProps {
  open: boolean;
  onClose: () => void;
}

const QUICK_NAV = [
  { label: "Dashboard Overview", href: "/", keywords: "home overview dashboard metrics" },
  { label: "All Projects", href: "/projects", keywords: "projects inventory all" },
  { label: "Deployed Projects", href: "/deployed", keywords: "deployed production live" },
  { label: "Not Deployed", href: "/not-deployed", keywords: "not deployed pending local github" },
  { label: "Needs Review", href: "/needs-review", keywords: "review ambiguous conflict" },
  { label: "GitHub Repositories", href: "/github-repos", keywords: "github repos repositories" },
  { label: "AI Deployment Agent", href: "/agent", keywords: "ai agent automation approve" },
  { label: "Deployment Queue", href: "/deployment-queue", keywords: "queue pending executing" },
  { label: "Sync Activity", href: "/sync-activity", keywords: "sync logs history events" },
  { label: "Connected Accounts & Settings", href: "/settings", keywords: "settings integrations vercel render netlify" },
];

export function GlobalSearchModal({ open, onClose }: GlobalSearchModalProps) {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);

  const { data: projectsData } = useQuery({
    queryKey: ["global-search-projects"],
    queryFn: async () => {
      const res = await api.projects.list({ page_size: 200 });
      return res.data?.results ?? res.data ?? [];
    },
    enabled: open,
    staleTime: 30_000,
  });

  const { data: accountsData } = useQuery<ProviderAccount[]>({
    queryKey: ["provider-accounts"],
    queryFn: async () => {
      const res = await api.deployments.accounts.list();
      return res.data?.results ?? res.data ?? [];
    },
    enabled: open,
    staleTime: 60_000,
  });

  const q = query.trim().toLowerCase();

  const matchingProjects = useMemo(() => {
    const list: ProjectListItem[] = Array.isArray(projectsData) ? projectsData : [];
    if (!q) return list.slice(0, 6);
    return list
      .filter((p) => {
        const clsLabel = p.technical_classification
          ? CLASSIFICATION_CONFIG[p.technical_classification]?.label ?? ""
          : "";
        const haystack = [
          p.friendly_name,
          p.github_repo_name,
          p.deployment_url,
          p.deployment_platform,
          p.provider_account_email,
          p.provider_account_name,
          p.provider_team,
          p.local_path,
          p.project_type,
          clsLabel,
          ...(p.technologies ?? []),
        ]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        return haystack.includes(q);
      })
      .slice(0, 10);
  }, [projectsData, q]);

  const matchingAccounts = useMemo(() => {
    const list: ProviderAccount[] = Array.isArray(accountsData) ? accountsData : [];
    if (!q) return list.slice(0, 4);
    return list
      .filter((a) =>
        [a.provider, a.account_email, a.account_name, a.account_label, a.team_name, a.display_name]
          .filter(Boolean)
          .join(" ")
          .toLowerCase()
          .includes(q)
      )
      .slice(0, 6);
  }, [accountsData, q]);

  const matchingNav = useMemo(() => {
    if (!q) return QUICK_NAV.slice(0, 5);
    return QUICK_NAV.filter(
      (n) =>
        n.label.toLowerCase().includes(q) || n.keywords.toLowerCase().includes(q)
    ).slice(0, 5);
  }, [q]);

  const flattenedItems = useMemo(() => {
    const items: Array<{ kind: "project" | "account" | "nav"; href: string; id: string }> = [];
    matchingProjects.forEach((p) =>
      items.push({ kind: "project", href: `/projects/${p.id}`, id: `p-${p.id}` })
    );
    matchingAccounts.forEach((a) =>
      items.push({
        kind: "account",
        href: `/settings?section=${a.provider}`,
        id: `a-${a.id}`,
      })
    );
    matchingNav.forEach((n) =>
      items.push({ kind: "nav", href: n.href, id: `n-${n.href}` })
    );
    return items;
  }, [matchingProjects, matchingAccounts, matchingNav]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query, open]);

  useEffect(() => {
    if (!open) {
      setQuery("");
      return;
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        setActiveIndex((idx) =>
          flattenedItems.length ? (idx + 1) % flattenedItems.length : 0
        );
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setActiveIndex((idx) =>
          flattenedItems.length
            ? (idx - 1 + flattenedItems.length) % flattenedItems.length
            : 0
        );
      } else if (e.key === "Enter" && flattenedItems[activeIndex]) {
        e.preventDefault();
        router.push(flattenedItems[activeIndex].href);
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, flattenedItems, activeIndex, router, onClose]);

  if (!open) return null;

  let cursor = -1;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-[10vh] px-4"
      role="dialog"
      aria-modal="true"
      aria-label="Global Search"
    >
      <div
        className="fixed inset-0 bg-black/60 backdrop-blur-xs"
        onClick={onClose}
      />
      <div className="relative w-full max-w-2xl bg-card border border-border rounded-xl shadow-2xl overflow-hidden animate-in fade-in duration-150">
        {/* Search input */}
        <div className="flex items-center gap-3 px-4 py-3 border-b border-border">
          <Search className="w-4 h-4 text-muted-foreground flex-shrink-0" />
          <input
            type="text"
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search projects, GitHub repos, deployment URLs, provider accounts, technologies..."
            className="flex-1 bg-transparent text-sm text-foreground placeholder:text-muted-foreground focus:outline-none border-0 !bg-transparent"
          />
          {query && (
            <button
              type="button"
              onClick={() => setQuery("")}
              className="p-1 rounded text-muted-foreground hover:text-foreground"
              aria-label="Clear search"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
          <kbd className="hidden sm:inline-flex text-[10px] font-mono text-muted-foreground bg-secondary border border-border px-1.5 py-0.5 rounded">
            ESC
          </kbd>
        </div>

        {/* Results */}
        <div className="max-h-[60vh] overflow-y-auto p-2 space-y-3">
          {flattenedItems.length === 0 ? (
            <div className="py-10 text-center text-sm text-muted-foreground">
              No matches found for &ldquo;{query}&rdquo;
            </div>
          ) : (
            <>
              {matchingProjects.length > 0 && (
                <div>
                  <div className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                    Projects ({matchingProjects.length})
                  </div>
                  <div className="space-y-0.5">
                    {matchingProjects.map((p) => {
                      cursor += 1;
                      const isSelected = cursor === activeIndex;
                      return (
                        <button
                          key={p.id}
                          type="button"
                          onClick={() => {
                            router.push(`/projects/${p.id}`);
                            onClose();
                          }}
                          className={cn(
                            "w-full flex items-center justify-between gap-3 px-3 py-2 rounded-lg text-left transition-colors",
                            isSelected ? "bg-accent" : "hover:bg-accent/60"
                          )}
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <FolderGit2 className="w-4 h-4 text-primary flex-shrink-0" />
                            <div className="min-w-0">
                              <div className="text-sm font-medium text-foreground truncate">
                                {p.friendly_name}
                              </div>
                              <div className="flex items-center gap-2 text-[11px] text-muted-foreground truncate">
                                {p.github_repo_name && (
                                  <span className="inline-flex items-center gap-1">
                                    <Github className="w-3 h-3" />
                                    {p.github_repo_name}
                                  </span>
                                )}
                                {p.provider_account_email && (
                                  <span className="truncate">
                                    · {p.provider_account_email}
                                  </span>
                                )}
                                {p.technologies && p.technologies.length > 0 && (
                                  <span className="font-mono text-[10px] text-muted-foreground">
                                    · {p.technologies.slice(0, 2).join(", ")}
                                  </span>
                                )}
                              </div>
                            </div>
                          </div>
                          <div className="flex items-center gap-2 flex-shrink-0">
                            <StatusBadge status={p.status} size="sm" />
                            {p.deployment_url && (
                              <ExternalLink className="w-3.5 h-3.5 text-muted-foreground" />
                            )}
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {matchingAccounts.length > 0 && (
                <div>
                  <div className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                    Provider Accounts ({matchingAccounts.length})
                  </div>
                  <div className="space-y-0.5">
                    {matchingAccounts.map((a) => {
                      cursor += 1;
                      const isSelected = cursor === activeIndex;
                      return (
                        <button
                          key={a.id}
                          type="button"
                          onClick={() => {
                            router.push(`/settings?section=${a.provider}`);
                            onClose();
                          }}
                          className={cn(
                            "w-full flex items-center justify-between gap-3 px-3 py-2 rounded-lg text-left transition-colors",
                            isSelected ? "bg-accent" : "hover:bg-accent/60"
                          )}
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <UserCheck className="w-4 h-4 text-emerald-500 flex-shrink-0" />
                            <div className="min-w-0">
                              <div className="text-xs font-medium text-foreground truncate">
                                {a.account_email || a.display_name}
                              </div>
                              <div className="text-[11px] text-muted-foreground truncate">
                                {a.account_label || a.team_name || a.account_name}
                              </div>
                            </div>
                          </div>
                          <ProviderBadge provider={a.provider} />
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {matchingNav.length > 0 && (
                <div>
                  <div className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                    Pages
                  </div>
                  <div className="space-y-0.5">
                    {matchingNav.map((n) => {
                      cursor += 1;
                      const isSelected = cursor === activeIndex;
                      return (
                        <button
                          key={n.href}
                          type="button"
                          onClick={() => {
                            router.push(n.href);
                            onClose();
                          }}
                          className={cn(
                            "w-full flex items-center justify-between px-3 py-1.5 rounded-lg text-xs font-medium transition-colors",
                            isSelected
                              ? "bg-accent text-foreground"
                              : "text-muted-foreground hover:bg-accent/60 hover:text-foreground"
                          )}
                        >
                          <span className="flex items-center gap-2">
                            <Compass className="w-3.5 h-3.5" />
                            {n.label}
                          </span>
                          <ArrowRight className="w-3 h-3 opacity-60" />
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
