"use client";

import { useState } from "react";
import { Search, Filter, SlidersHorizontal } from "lucide-react";
import { ProjectListItem, ProjectStatus } from "@/types";
import { ProjectCard } from "./ProjectCard";
import { Input } from "@/components/ui/Input";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { ProjectCardSkeleton } from "@/components/ui/Skeleton";
import { useProjects } from "@/hooks/useProjects";
import { Layers } from "lucide-react";
import { cn } from "@/lib/utils";

interface ProjectsGridProps {
  statusFilter?: ProjectStatus;
  title?: string;
  description?: string;
}

type SortKey = "friendly_name" | "-last_synced_at" | "-updated_at";

export function ProjectsGrid({ statusFilter, title, description }: ProjectsGridProps) {
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<SortKey>("friendly_name");
  const [page, setPage] = useState(1);

  const params: Record<string, unknown> = {
    ordering: sort,
    page,
    page_size: 24,
  };

  if (statusFilter) params.status = statusFilter;
  if (search) params.search = search;
  if (statusFilter === "archived") {
    params.archived = "true";
    delete params.status;
  } else {
    params.archived = "false";
  }

  const { data, isLoading, isFetching } = useProjects(params);
  const projects = data?.results || [];
  const totalPages = data?.total_pages || 1;

  return (
    <div className="space-y-6">
      {/* Header */}
      {(title || description) && (
        <div>
          {title && <h2 className="text-xl font-bold text-zinc-100">{title}</h2>}
          {description && (
            <p className="text-sm text-zinc-500 mt-1">{description}</p>
          )}
        </div>
      )}

      {/* Search + Sort + Filter */}
      <div className="flex items-center gap-3 flex-wrap">
        <div className="flex-1 min-w-[200px] max-w-md">
          <Input
            placeholder="Search projects, repos, URLs..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            leftIcon={<Search className="w-4 h-4" />}
          />
        </div>

        <div className="flex items-center gap-1 flex-wrap">
          {(
            [
              { value: "friendly_name", label: "Name" },
              { value: "-last_synced_at", label: "Synced" },
              { value: "-updated_at", label: "Updated" },
            ] as { value: SortKey; label: string }[]
          ).map((opt) => (
            <button
              key={opt.value}
              onClick={() => setSort(opt.value)}
              className={cn(
                "text-xs px-2.5 py-1.5 rounded-lg transition-colors",
                sort === opt.value
                  ? "bg-zinc-800 text-zinc-100"
                  : "text-zinc-500 hover:text-zinc-300"
              )}
            >
              {opt.label}
            </button>
          ))}
        </div>

        {data && (
          <span className="text-xs text-zinc-600 ml-auto">
            {data.count} project{data.count !== 1 ? "s" : ""}
          </span>
        )}
      </div>

      {/* Grid */}
      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <ProjectCardSkeleton key={i} />
          ))}
        </div>
      ) : projects.length === 0 ? (
        <EmptyState
          icon={Layers}
          title={
            search
              ? `No projects matching "${search}"`
              : statusFilter
              ? "No projects in this category"
              : "No projects found"
          }
          description={
            !search && !statusFilter
              ? "Configure your local directories in Settings and run a scan to discover projects."
              : undefined
          }
          action={
            search
              ? { label: "Clear search", onClick: () => setSearch("") }
              : undefined
          }
        />
      ) : (
        <>
          <div
            className={cn(
              "grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4",
              isFetching && "opacity-70 transition-opacity"
            )}
          >
            {projects.map((project: ProjectListItem) => (
              <ProjectCard key={project.id} project={project} />
            ))}
          </div>

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="flex items-center justify-center gap-2 pt-4">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={page === 1}
              >
                Previous
              </Button>
              <span className="text-sm text-zinc-400">
                {page} / {totalPages}
              </span>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                disabled={page === totalPages}
              >
                Next
              </Button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
