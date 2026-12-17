"use client";

import { useState, useMemo } from "react";
import { Search, Layers, LayoutGrid, Table as TableIcon, SlidersHorizontal } from "lucide-react";
import { ProjectListItem, ProjectStatus } from "@/types";
import { ProjectCard } from "./ProjectCard";
import { ProjectsTable } from "./ProjectsTable";
import { Input } from "@/components/ui/Input";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { ProjectCardSkeleton } from "@/components/ui/Skeleton";
import { useProjects } from "@/hooks/useProjects";
import { cn } from "@/lib/utils";

interface ProjectsGridProps {
  statusFilter?: ProjectStatus | "deployed" | "not_deployed" | "excluded";
  title?: string;
  description?: string;
  showFilters?: boolean;
  defaultView?: "table" | "grid";
  selectedIds?: Set<string>;
  onSelectedProjectsChange?: (projects: ProjectListItem[], nextIds: Set<string>) => void;
}

type SortKey = "friendly_name" | "-last_synced_at" | "-updated_at";

const STATUS_FILTER_OPTIONS = [
  { value: "all", label: "All Statuses" },
  { value: "deployed", label: "Deployed" },
  { value: "not_deployed", label: "Not Deployed" },
  { value: "github_only", label: "GitHub Only" },
  { value: "local_only", label: "Local Only" },
  { value: "partially_deployed", label: "Partial" },
  { value: "local_not_found", label: "Local Missing" },
  { value: "needs_review", label: "Needs Review" },
  { value: "excluded", label: "Excluded" },
];

const SOURCE_FILTER_OPTIONS = [
  { value: "all", label: "All Sources" },
  { value: "local", label: "Local" },
  { value: "github", label: "GitHub" },
  { value: "vercel", label: "Vercel" },
  { value: "render", label: "Render" },
  { value: "netlify", label: "Netlify" },
];

const CATEGORY_FILTER_OPTIONS = [
  { value: "all", label: "All Categories" },
  { value: "technical", label: "Technical" },
  { value: "non_technical", label: "Non-Technical" },
  { value: "college_assignment", label: "Assignments" },
  { value: "excluded", label: "AI Excluded" },
  { value: "needs_review", label: "Needs Classification" },
];

export function ProjectsGrid({
  statusFilter,
  title,
  description,
  showFilters = false,
  defaultView = "table",
  selectedIds,
  onSelectedProjectsChange,
}: ProjectsGridProps) {
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<SortKey>("friendly_name");
  const [page, setPage] = useState(1);
  const [viewMode, setViewMode] = useState<"table" | "grid">(defaultView);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [selectedStatus, setSelectedStatus] = useState<string>("all");
  const [selectedSource, setSelectedSource] = useState<string>("all");
  const [selectedCategory, setSelectedCategory] = useState<string>("all");

  const activeStatus =
    statusFilter ?? (selectedStatus !== "all" ? selectedStatus : undefined);

  const queryParams = useMemo(() => {
    const p: Record<string, unknown> = {
      page,
      page_size: 20,
      ordering: sort,
    };
    if (search.trim()) p.search = search.trim();
    if (activeStatus === "excluded") p.excluded = "true";
    else if (activeStatus) p.status = activeStatus;

    if (selectedSource !== "all") p.source = selectedSource;

    if (selectedCategory === "technical") p.technical = "true";
    else if (selectedCategory === "non_technical") p.technical = "false";
    else if (selectedCategory === "college_assignment") p.classification = "college_assignment";
    else if (selectedCategory === "needs_review") p.classification = "needs_review";
    else if (selectedCategory === "excluded") p.excluded = "true";

    return p;
  }, [page, sort, search, activeStatus, selectedSource, selectedCategory]);

  const { data, isLoading, isFetching } = useProjects(queryParams);
  const projects = data?.results ?? [];
  const totalCount = data?.count ?? 0;
  const totalPages = data?.total_pages ?? 1;

  const handleToggleOne = (proj: ProjectListItem) => {
    if (!selectedIds || !onSelectedProjectsChange) return;
    const next = new Set(selectedIds);
    if (next.has(proj.id)) next.delete(proj.id);
    else next.add(proj.id);
    const nextProjects = projects.filter((item) => next.has(item.id));
    onSelectedProjectsChange(nextProjects, next);
  };

  const handleToggleAll = (rows: ProjectListItem[]) => {
    if (!selectedIds || !onSelectedProjectsChange) return;
    const allChecked = rows.length > 0 && rows.every((r) => selectedIds.has(r.id));
    const next = new Set(selectedIds);
    if (allChecked) {
      rows.forEach((r) => next.delete(r.id));
    } else {
      rows.forEach((r) => next.add(r.id));
    }
    const nextProjects = rows.filter((item) => next.has(item.id));
    onSelectedProjectsChange(nextProjects, next);
  };

  return (
    <div className="space-y-4">
      {(title || description) && (
        <div className="flex items-start justify-between gap-4 flex-wrap">
          <div>
            {title && (
              <h1 className="text-xl font-semibold text-foreground tracking-tight">
                {title}
              </h1>
            )}
            {description && (
              <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">
                {description}
              </p>
            )}
          </div>
        </div>
      )}

      {/* Search, Sort & View Controls */}
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-2 flex-1 min-w-[240px] max-w-lg">
          <Input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search projects by name, path, repo, or provider..."
            leftIcon={<Search className="w-3.5 h-3.5" />}
          />
          {showFilters && (
            <Button
              type="button"
              variant={showAdvanced ? "secondary" : "outline"}
              size="md"
              onClick={() => setShowAdvanced((v) => !v)}
              className="flex-shrink-0"
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Filters</span>
            </Button>
          )}
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-muted-foreground tabular-nums">
            {totalCount} project{totalCount !== 1 ? "s" : ""}
          </span>

          <select
            value={sort}
            onChange={(e) => {
              setSort(e.target.value as SortKey);
              setPage(1);
            }}
            aria-label="Sort projects"
            className="h-8 bg-card border border-border rounded-lg text-xs text-foreground px-2.5 focus:outline-none focus:ring-2 focus:ring-ring"
          >
            <option value="friendly_name">Name (A–Z)</option>
            <option value="-last_synced_at">Recently Synced</option>
            <option value="-updated_at">Recently Updated</option>
          </select>

          <div className="inline-flex items-center p-0.5 rounded-lg bg-secondary border border-border">
            <button
              type="button"
              onClick={() => setViewMode("table")}
              aria-label="Table view"
              title="Table view"
              className={cn(
                "p-1.5 rounded-md transition-colors",
                viewMode === "table"
                  ? "bg-card text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              <TableIcon className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setViewMode("grid")}
              aria-label="Card grid view"
              title="Card grid view"
              className={cn(
                "p-1.5 rounded-md transition-colors",
                viewMode === "grid"
                  ? "bg-card text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              <LayoutGrid className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Quick Status Strip + Collapsible Advanced Source/Category Filters */}
      {showFilters && (
        <div className="space-y-2.5">
          {!statusFilter && (
            <div className="flex items-center gap-1.5 flex-wrap">
              {STATUS_FILTER_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => {
                    setSelectedStatus(opt.value);
                    setPage(1);
                  }}
                  className={cn(
                    "text-xs px-2.5 py-1 rounded-md border font-medium transition-colors",
                    selectedStatus === opt.value
                      ? "bg-primary text-primary-foreground border-primary"
                      : "bg-card text-muted-foreground border-border hover:text-foreground hover:bg-accent/50"
                  )}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          )}

          {showAdvanced && (
            <div className="saas-card rounded-lg p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-center gap-1.5 flex-wrap">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground mr-1">
                  Source:
                </span>
                {SOURCE_FILTER_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => {
                      setSelectedSource(opt.value);
                      setPage(1);
                    }}
                    className={cn(
                      "text-[11px] px-2 py-0.5 rounded-md border transition-colors",
                      selectedSource === opt.value
                        ? "bg-primary/15 text-primary border-primary/30 font-medium"
                        : "bg-background text-muted-foreground border-border hover:text-foreground"
                    )}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              <div className="flex items-center gap-1.5 flex-wrap">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground mr-1">
                  Category:
                </span>
                {CATEGORY_FILTER_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => {
                      setSelectedCategory(opt.value);
                      setPage(1);
                    }}
                    className={cn(
                      "text-[11px] px-2 py-0.5 rounded-md border transition-colors",
                      selectedCategory === opt.value
                        ? "bg-primary/15 text-primary border-primary/30 font-medium"
                        : "bg-background text-muted-foreground border-border hover:text-foreground"
                    )}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Results View */}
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
              : activeStatus
              ? "No projects match this filter"
              : "No projects discovered yet"
          }
          description={
            !search && !activeStatus
              ? "Connect GitHub or deployment accounts in Settings and click Analyse All Projects."
              : undefined
          }
          action={
            search ||
            selectedStatus !== "all" ||
            selectedSource !== "all" ||
            selectedCategory !== "all"
              ? {
                  label: "Reset filters",
                  onClick: () => {
                    setSearch("");
                    setSelectedStatus("all");
                    setSelectedSource("all");
                    setSelectedCategory("all");
                    setPage(1);
                  },
                }
              : undefined
          }
        />
      ) : (
        <>
          {viewMode === "table" ? (
            <ProjectsTable
              projects={projects}
              selectedIds={selectedIds}
              onToggleSelect={handleToggleOne}
              onToggleSelectAll={handleToggleAll}
              isFetching={isFetching}
            />
          ) : (
            <div
              className={cn(
                "grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4",
                isFetching && "opacity-75 transition-opacity"
              )}
            >
              {projects.map((project: ProjectListItem) => (
                <ProjectCard key={project.id} project={project} />
              ))}
            </div>
          )}

          {totalPages > 1 && (
            <div className="flex items-center justify-between pt-2 text-xs text-muted-foreground">
              <span>
                Page {page} of {totalPages} ({totalCount} projects)
              </span>
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                >
                  Previous
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  disabled={page === totalPages}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
