"use client";

import { useState } from "react";
import Link from "next/link";
import {
  Github,
  ExternalLink,
  RefreshCw,
  Rocket,
  UploadCloud,
  Trash2,
  ArrowUpRight,
  HardDrive,
  Ban,
} from "lucide-react";
import {
  ProjectListItem,
  CLASSIFICATION_CONFIG,
  DISCOVERY_STATUS_CONFIG,
} from "@/types";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ProviderBadge } from "@/components/ui/ProviderBadge";
import { RemoveFromInventoryModal } from "@/components/projects/RemoveFromInventoryModal";
import { cn, formatRelativeTime, formatDateTime } from "@/lib/utils";
import { api, extractApiError } from "@/lib/api";
import { useRemoveProjectFromInventory } from "@/hooks/useProjects";
import { useOneClickAgent } from "@/hooks/useAgent";
import { useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";

interface ProjectsTableProps {
  projects: ProjectListItem[];
  selectedIds?: Set<string>;
  onToggleSelect?: (project: ProjectListItem) => void;
  onToggleSelectAll?: (projects: ProjectListItem[]) => void;
  isFetching?: boolean;
}

export function ProjectsTable({
  projects,
  selectedIds,
  onToggleSelect,
  onToggleSelectAll,
  isFetching,
}: ProjectsTableProps) {
  const queryClient = useQueryClient();
  const oneClick = useOneClickAgent();
  const removeMutation = useRemoveProjectFromInventory();
  const [syncingId, setSyncingId] = useState<string | null>(null);
  const [removeTarget, setRemoveTarget] = useState<ProjectListItem | null>(null);

  const selectable = Boolean(selectedIds && onToggleSelect);
  const allSelected =
    selectable &&
    projects.length > 0 &&
    projects.every((p) => selectedIds!.has(p.id));

  const handleRowSync = async (projectId: string) => {
    setSyncingId(projectId);
    try {
      await api.projects.sync(projectId);
      toast.success("Project synced");
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    } catch (err) {
      toast.error(extractApiError(err, "Sync failed"));
    } finally {
      setSyncingId(null);
    }
  };

  return (
    <>
      <div
        className={cn(
          "saas-card rounded-xl overflow-hidden transition-opacity",
          isFetching && "opacity-75"
        )}
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-border bg-secondary/40 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                {selectable && (
                  <th className="w-10 px-3.5 py-3">
                    <input
                      type="checkbox"
                      checked={allSelected}
                      onChange={() => onToggleSelectAll?.(projects)}
                      aria-label="Select all visible projects"
                      className="rounded border-border text-primary focus:ring-ring cursor-pointer"
                    />
                  </th>
                )}
                <th className="px-3.5 py-3 min-w-[180px]">Project Name</th>
                <th className="px-3.5 py-3 min-w-[140px]">Project Type</th>
                <th className="px-3.5 py-3 min-w-[145px]">Technology</th>
                <th className="px-3.5 py-3 min-w-[150px]">GitHub Repository</th>
                <th className="px-3.5 py-3 min-w-[115px]">Provider</th>
                <th className="px-3.5 py-3 min-w-[180px]">Provider Account</th>
                <th className="px-3.5 py-3 min-w-[150px]">Deployment Status</th>
                <th className="px-3.5 py-3 min-w-[110px]">Last Updated</th>
                <th className="px-3.5 py-3 text-right min-w-[175px]">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/70 text-xs">
              {projects.map((p) => {
                const isSelected = selectedIds?.has(p.id) ?? false;
                const clsCfg = p.technical_classification
                  ? CLASSIFICATION_CONFIG[p.technical_classification]
                  : undefined;
                const discCfg = p.deployment_discovery_status
                  ? DISCOVERY_STATUS_CONFIG[p.deployment_discovery_status]
                  : undefined;
                const isExcluded = Boolean(p.is_automation_excluded || p.is_excluded);
                const canPush =
                  !isExcluded &&
                  !p.is_archived &&
                  !p.github_repo_url &&
                  Boolean(p.local_path);
                const canDeploy =
                  !isExcluded &&
                  !p.is_archived &&
                  !["github_deployed", "fully_deployed"].includes(p.status) &&
                  (p.is_technical ?? true);

                const updatedAt =
                  p.last_deployment || p.last_push || p.last_synced_at;

                const accountLabel =
                  p.provider_account_email ||
                  p.provider_account_name ||
                  p.deployment_account;

                return (
                  <tr
                    key={p.id}
                    className={cn(
                      "transition-colors hover:bg-accent/35",
                      isSelected && "bg-primary/5"
                    )}
                  >
                    {selectable && (
                      <td className="px-3.5 py-3 align-middle">
                        <input
                          type="checkbox"
                          checked={isSelected}
                          onChange={() => onToggleSelect?.(p)}
                          aria-label={`Select ${p.friendly_name}`}
                          className="rounded border-border text-primary focus:ring-ring cursor-pointer"
                        />
                      </td>
                    )}

                    {/* Project Name */}
                    <td className="px-3.5 py-3 align-middle">
                      <div className="flex flex-col gap-0.5 max-w-[230px]">
                        <div className="flex items-center gap-1.5">
                          <Link
                            href={`/projects/${p.id}`}
                            className="font-semibold text-foreground hover:text-primary truncate transition-colors"
                          >
                            {p.friendly_name}
                          </Link>
                          {isExcluded && (
                            <span
                              title="Excluded from AI Automation"
                              className="text-muted-foreground flex-shrink-0"
                            >
                              <Ban className="w-3 h-3" />
                            </span>
                          )}
                        </div>
                        <div className="flex items-center gap-1.5 text-[10px] text-muted-foreground">
                          {p.local_path && (
                            <span className="inline-flex items-center gap-1">
                              <HardDrive className="w-2.5 h-2.5" />
                              {p.location_source === "desktop"
                                ? "Desktop"
                                : p.location_source === "e_drive"
                                ? "E: Drive"
                                : "Local"}
                            </span>
                          )}
                          {p.local_path && p.github_repo_name && <span>·</span>}
                          {p.github_repo_name && <span>GitHub</span>}
                        </div>
                      </div>
                    </td>

                    {/* Project Type */}
                    <td className="px-3.5 py-3 align-middle">
                      {clsCfg ? (
                        <span
                          className={cn(
                            "inline-flex items-center px-2 py-0.5 rounded-md border text-[11px] font-medium whitespace-nowrap",
                            clsCfg.badgeClass
                          )}
                        >
                          {clsCfg.label}
                        </span>
                      ) : (
                        <span className="text-muted-foreground capitalize">
                          {p.project_type || "—"}
                        </span>
                      )}
                    </td>

                    {/* Technology */}
                    <td className="px-3.5 py-3 align-middle">
                      {p.technologies && p.technologies.length > 0 ? (
                        <div className="flex items-center gap-1 flex-wrap max-w-[180px]">
                          {p.technologies.slice(0, 2).map((tech) => (
                            <span
                              key={tech}
                              className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-secondary border border-border text-foreground whitespace-nowrap"
                            >
                              {tech}
                            </span>
                          ))}
                          {p.technologies.length > 2 && (
                            <span
                              className="text-[10px] text-muted-foreground"
                              title={p.technologies.slice(2).join(", ")}
                            >
                              +{p.technologies.length - 2}
                            </span>
                          )}
                        </div>
                      ) : (
                        <span className="text-muted-foreground">—</span>
                      )}
                    </td>

                    {/* GitHub Repository */}
                    <td className="px-3.5 py-3 align-middle">
                      {p.github_repo_url ? (
                        <a
                          href={p.github_repo_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1.5 text-foreground hover:text-primary font-mono text-[11px] max-w-[175px]"
                          title={p.github_repo_url}
                        >
                          <Github className="w-3.5 h-3.5 text-muted-foreground flex-shrink-0" />
                          <span className="truncate">
                            {p.github_repo_name || "Repository"}
                          </span>
                        </a>
                      ) : (
                        <span className="text-muted-foreground">—</span>
                      )}
                    </td>

                    {/* Deployment Provider */}
                    <td className="px-3.5 py-3 align-middle">
                      {p.deployment_platform ? (
                        <ProviderBadge provider={p.deployment_platform} />
                      ) : (
                        <span className="text-muted-foreground">—</span>
                      )}
                    </td>

                    {/* Provider Account */}
                    <td className="px-3.5 py-3 align-middle">
                      {p.deployment_platform ? (
                        <div className="flex flex-col gap-0.5 max-w-[220px]">
                          {accountLabel && accountLabel !== "UNKNOWN" ? (
                            <span
                              className="text-xs font-medium text-foreground break-all"
                              title={accountLabel}
                            >
                              {accountLabel}
                            </span>
                          ) : (
                            <Link
                              href={`/settings?section=${p.deployment_platform}`}
                              className="text-[11px] font-medium text-amber-600 dark:text-amber-400 hover:underline"
                            >
                              {p.account_connection_status === "connection_required"
                                ? "Connect Account Required"
                                : "Account Unknown"}
                            </Link>
                          )}
                          {p.provider_team && (
                            <span className="text-[10px] text-muted-foreground truncate">
                              Team: {p.provider_team}
                            </span>
                          )}
                        </div>
                      ) : (
                        <span className="text-muted-foreground">—</span>
                      )}
                    </td>

                    {/* Deployment Status */}
                    <td className="px-3.5 py-3 align-middle">
                      <div className="flex flex-col items-start gap-1">
                        <StatusBadge status={p.status} size="sm" />
                        {discCfg &&
                          p.deployment_discovery_status &&
                          p.deployment_discovery_status !== "no_deployment_evidence" &&
                          p.deployment_discovery_status !== "deployment_verified" && (
                            <span className="text-[10px] text-muted-foreground">
                              {discCfg.shortLabel}
                            </span>
                          )}
                      </div>
                    </td>

                    {/* Last Updated */}
                    <td
                      className="px-3.5 py-3 align-middle text-muted-foreground whitespace-nowrap tabular-nums"
                      title={formatDateTime(updatedAt)}
                    >
                      {formatRelativeTime(updatedAt)}
                    </td>

                    {/* Actions */}
                    <td className="px-3.5 py-3 align-middle">
                      <div className="flex items-center justify-end gap-1">
                        {p.deployment_url && (
                          <a
                            href={p.deployment_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            title={`Open ${p.deployment_url}`}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium text-emerald-700 dark:text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 hover:bg-emerald-500/15 transition-colors"
                          >
                            Live
                            <ExternalLink className="w-3 h-3" />
                          </a>
                        )}

                        {canPush && (
                          <button
                            type="button"
                            onClick={() =>
                              oneClick.mutate({
                                project_id: p.id,
                                mode: "github_push",
                              })
                            }
                            disabled={oneClick.isPending}
                            title="Push to GitHub"
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium text-foreground bg-secondary border border-border hover:bg-accent transition-colors disabled:opacity-50"
                          >
                            <UploadCloud className="w-3 h-3" />
                            Push
                          </button>
                        )}

                        {canDeploy && (
                          <button
                            type="button"
                            onClick={() =>
                              oneClick.mutate({
                                project_id: p.id,
                                mode: p.github_repo_url
                                  ? "deploy_only"
                                  : "full_pipeline",
                              })
                            }
                            disabled={oneClick.isPending}
                            title="Deploy Project"
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium text-primary-foreground bg-primary hover:bg-primary/90 transition-colors disabled:opacity-50"
                          >
                            <Rocket className="w-3 h-3" />
                            Deploy
                          </button>
                        )}

                        <button
                          type="button"
                          onClick={() => handleRowSync(p.id)}
                          disabled={syncingId === p.id}
                          title="Sync project"
                          aria-label={`Sync ${p.friendly_name}`}
                          className="p-1.5 rounded-md text-muted-foreground hover:text-foreground hover:bg-accent transition-colors disabled:opacity-50"
                        >
                          <RefreshCw
                            className={cn(
                              "w-3.5 h-3.5",
                              syncingId === p.id && "animate-spin"
                            )}
                          />
                        </button>

                        <Link
                          href={`/projects/${p.id}`}
                          title="Open Project Details"
                          aria-label={`Open ${p.friendly_name} details`}
                          className="p-1.5 rounded-md text-muted-foreground hover:text-foreground hover:bg-accent transition-colors"
                        >
                          <ArrowUpRight className="w-3.5 h-3.5" />
                        </Link>

                        <button
                          type="button"
                          onClick={() => setRemoveTarget(p)}
                          title="Remove from Command Center inventory"
                          aria-label={`Remove ${p.friendly_name}`}
                          className="p-1.5 rounded-md text-muted-foreground hover:text-red-500 hover:bg-red-500/10 transition-colors"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <RemoveFromInventoryModal
        isOpen={Boolean(removeTarget)}
        projectName={removeTarget?.friendly_name || ""}
        isSubmitting={removeMutation.isPending}
        onClose={() => setRemoveTarget(null)}
        onConfirm={async (reason) => {
          if (!removeTarget) return;
          await removeMutation.mutateAsync({ id: removeTarget.id, reason });
          setRemoveTarget(null);
        }}
      />
    </>
  );
}
