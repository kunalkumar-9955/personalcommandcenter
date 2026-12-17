"use client";

import { useState, useMemo } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Github,
  Search,
  ExternalLink,
  Star,
  Lock,
  Archive,
  GitBranch,
  RefreshCw,
} from "lucide-react";
import { api } from "@/lib/api";
import { GitRepository } from "@/types";
import { Input } from "@/components/ui/Input";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { formatRelativeTime, cn } from "@/lib/utils";
import { useSyncGitHub } from "@/hooks/useSyncStatus";

interface GitRepoRow extends GitRepository {
  project?: string | null;
  project_name?: string | null;
  deployment_discovery_status?: string;
}

export default function GitHubRepositoriesPage() {
  const [search, setSearch] = useState("");
  const [visibility, setVisibility] = useState<"all" | "public" | "private" | "archived">("all");
  const syncGitHub = useSyncGitHub();

  const { data: reposRaw, isLoading } = useQuery<GitRepoRow[]>({
    queryKey: ["github-repositories"],
    queryFn: async () => {
      const res = await api.github.repositories({ page_size: 200 });
      return res.data?.results ?? res.data ?? [];
    },
    staleTime: 30_000,
  });

  const repos = useMemo(() => {
    const list = Array.isArray(reposRaw) ? reposRaw : [];
    const q = search.trim().toLowerCase();
    return list.filter((r) => {
      if (visibility === "public" && r.is_private) return false;
      if (visibility === "private" && !r.is_private) return false;
      if (visibility === "archived" && !r.is_archived) return false;
      if (!q) return true;
      return [r.full_name, r.name, r.description, r.primary_language]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
        .includes(q);
    });
  }, [reposRaw, search, visibility]);

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-xl font-semibold text-foreground tracking-tight">
            GitHub Repositories
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">
            All repositories accessible to your connected GitHub integration, including archived and unlinked repos.
          </p>
        </div>

        <Button
          variant="outline"
          size="sm"
          onClick={() => syncGitHub.mutate()}
          loading={syncGitHub.isPending}
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Sync GitHub
        </Button>
      </div>

      {/* Filters */}
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="w-full max-w-md">
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter repositories by name, language, or description..."
            leftIcon={<Search className="w-3.5 h-3.5" />}
          />
        </div>

        <div className="flex items-center gap-1.5 flex-wrap">
          {(["all", "public", "private", "archived"] as const).map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setVisibility(tab)}
              className={cn(
                "text-xs px-2.5 py-1 rounded-md border font-medium capitalize transition-colors",
                visibility === tab
                  ? "bg-primary text-primary-foreground border-primary"
                  : "bg-card text-muted-foreground border-border hover:text-foreground"
              )}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="saas-card rounded-xl h-16 animate-pulse" />
          ))}
        </div>
      ) : repos.length === 0 ? (
        <EmptyState
          icon={Github}
          title="No repositories found"
          description="Connect GitHub in Settings or clear your active filter."
        />
      ) : (
        <div className="saas-card rounded-xl overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-border bg-secondary/40 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                  <th className="px-4 py-3">Repository</th>
                  <th className="px-4 py-3">Language</th>
                  <th className="px-4 py-3">Branch</th>
                  <th className="px-4 py-3">Visibility</th>
                  <th className="px-4 py-3">Last Pushed</th>
                  <th className="px-4 py-3 text-right">Links</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70">
                {repos.map((repo) => (
                  <tr key={repo.id} className="hover:bg-accent/35 transition-colors">
                    <td className="px-4 py-3">
                      <div className="flex flex-col gap-0.5 max-w-md">
                        <div className="flex items-center gap-2">
                          <a
                            href={repo.html_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="font-semibold text-foreground hover:text-primary font-mono"
                          >
                            {repo.full_name}
                          </a>
                          {repo.is_archived && (
                            <span className="inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded bg-secondary text-muted-foreground border border-border">
                              <Archive className="w-2.5 h-2.5" /> Archived
                            </span>
                          )}
                        </div>
                        {repo.description && (
                          <p className="text-[11px] text-muted-foreground line-clamp-1">
                            {repo.description}
                          </p>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      {repo.primary_language ? (
                        <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-secondary border border-border text-foreground">
                          {repo.primary_language}
                        </span>
                      ) : (
                        <span className="text-muted-foreground">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-muted-foreground font-mono">
                      <span className="inline-flex items-center gap-1">
                        <GitBranch className="w-3 h-3" />
                        {repo.default_branch || "main"}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <span className="inline-flex items-center gap-1 text-[11px] text-muted-foreground">
                        {repo.is_private ? (
                          <>
                            <Lock className="w-3 h-3" /> Private
                          </>
                        ) : (
                          "Public"
                        )}
                        {repo.stargazers_count > 0 && (
                          <span className="inline-flex items-center gap-0.5 ml-2">
                            <Star className="w-3 h-3 text-amber-500" />
                            {repo.stargazers_count}
                          </span>
                        )}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-muted-foreground tabular-nums">
                      {formatRelativeTime(repo.pushed_at)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        {repo.project && (
                          <Link
                            href={`/projects/${repo.project}`}
                            className="text-xs font-medium text-primary hover:underline"
                          >
                            Project Details
                          </Link>
                        )}
                        <a
                          href={repo.html_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
                        >
                          GitHub <ExternalLink className="w-3 h-3" />
                        </a>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
