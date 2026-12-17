"use client";

import { useState } from "react";
import Link from "next/link";
import {
  Github,
  Globe,
  Clock,
  ExternalLink,
  RefreshCw,
  Rocket,
  UploadCloud,
  Trash2,
} from "lucide-react";
import {
  CLASSIFICATION_CONFIG,
  DISCOVERY_STATUS_CONFIG,
  ProjectListItem,
} from "@/types";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ProviderBadge } from "@/components/ui/ProviderBadge";
import { LocationBadge } from "@/components/ui/LocationBadge";
import { Button } from "@/components/ui/Button";
import { RemoveFromInventoryModal } from "@/components/projects/RemoveFromInventoryModal";
import { cn, formatRelativeTime, truncatePath } from "@/lib/utils";
import { useRemoveProjectFromInventory, useSyncProject } from "@/hooks/useProjects";
import { useOneClickAgent } from "@/hooks/useAgent";

interface ProjectCardProps {
  project: ProjectListItem;
}

export function ProjectCard({ project }: ProjectCardProps) {
  const syncProject = useSyncProject(project.id);
  const removeMutation = useRemoveProjectFromInventory();
  const oneClick = useOneClickAgent();
  const [showRemoveModal, setShowRemoveModal] = useState(false);

  const clsConfig = project.technical_classification
    ? CLASSIFICATION_CONFIG[project.technical_classification]
    : undefined;
  const discConfig = project.deployment_discovery_status
    ? DISCOVERY_STATUS_CONFIG[project.deployment_discovery_status]
    : undefined;

  return (
    <div className="saas-card-interactive rounded-xl p-5 flex flex-col justify-between gap-3.5">
      {/* Header */}
      <div className="space-y-2">
        <div className="flex items-start justify-between gap-3">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap mb-1">
              <Link
                href={`/projects/${project.id}`}
                className="text-sm font-semibold text-foreground hover:text-primary transition-colors line-clamp-1"
              >
                {project.friendly_name}
              </Link>
              <LocationBadge location={project.location_source || "other"} />
              {project.is_excluded && (
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-secondary text-muted-foreground border border-border font-medium">
                  AI Excluded
                </span>
              )}
            </div>
            {(clsConfig ||
              (discConfig &&
                project.deployment_discovery_status !== "no_deployment_evidence")) && (
              <div className="flex items-center gap-1.5 flex-wrap mb-1.5">
                {clsConfig && (
                  <span
                    className={cn(
                      "rounded-full border px-2 py-0.5 text-[10px] font-medium",
                      clsConfig.badgeClass
                    )}
                  >
                    {clsConfig.label}
                  </span>
                )}
                {discConfig &&
                  project.deployment_discovery_status !== "no_deployment_evidence" && (
                    <span
                      className={cn(
                        "rounded-full border px-2 py-0.5 text-[10px] font-medium",
                        discConfig.badgeClass
                      )}
                    >
                      {discConfig.shortLabel}
                    </span>
                  )}
              </div>
            )}
            {project.local_path && (
              <p className="text-xs text-muted-foreground font-mono truncate">
                {truncatePath(project.local_path, 55)}
              </p>
            )}
          </div>
          <StatusBadge status={project.status} size="sm" />
        </div>

        {/* GitHub + Deployment */}
        <div className="space-y-1.5 pt-1">
          <div className="flex items-center gap-2 text-xs">
            <Github className="w-3.5 h-3.5 text-muted-foreground flex-shrink-0" />
            {project.github_repo_name ? (
              <a
                href={project.github_repo_url || "#"}
                target="_blank"
                rel="noopener noreferrer"
                className="text-foreground hover:text-primary font-mono transition-colors flex items-center gap-1 truncate"
              >
                {project.github_repo_name}
                <ExternalLink className="w-3 h-3 flex-shrink-0" />
              </a>
            ) : (
              <span className="text-muted-foreground">Not linked</span>
            )}
          </div>

          <div className="flex items-center gap-2 text-xs">
            <Globe className="w-3.5 h-3.5 text-muted-foreground flex-shrink-0" />
            {project.deployment_url || project.deployment_platform ? (
              <div className="flex items-center gap-1.5 flex-wrap min-w-0">
                <ProviderBadge
                  provider={
                    project.deployment_platform === "vercel" ||
                    project.deployment_platform === "netlify" ||
                    project.deployment_platform === "render"
                      ? project.deployment_platform
                      : "other"
                  }
                />
                {project.deployment_url ? (
                  <a
                    href={project.deployment_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-foreground hover:text-emerald-600 dark:hover:text-emerald-400 transition-colors font-mono flex items-center gap-1 max-w-[165px] truncate"
                  >
                    {project.deployment_url.replace(/^https?:\/\//, "")}
                    <ExternalLink className="w-3 h-3 flex-shrink-0" />
                  </a>
                ) : (
                  <span className="text-muted-foreground uppercase">
                    {project.deployment_platform} clue
                  </span>
                )}
              </div>
            ) : (
              <span className="text-muted-foreground">Not Deployed</span>
            )}
          </div>

          {(project.deployment_platform ||
            project.account_connection_status !== "not_applicable") && (
            <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
              <span
                className={cn(
                  "rounded px-1.5 py-0.5 text-[10px] font-medium border",
                  project.account_connection_status === "connected"
                    ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/25"
                    : project.account_connection_status === "connection_required"
                    ? "bg-amber-500/10 text-amber-700 dark:text-amber-400 border-amber-500/25"
                    : "bg-secondary text-muted-foreground border-border"
                )}
              >
                {project.account_connection_status === "connected"
                  ? "Connected"
                  : project.account_connection_status === "connection_required"
                  ? "Connect Account"
                  : "Account Unknown"}
              </span>
              <span
                className="truncate max-w-[190px] text-foreground/90"
                title={
                  project.provider_account_email ||
                  project.provider_account_name ||
                  "UNKNOWN"
                }
              >
                {project.provider_account_email ||
                  project.provider_account_name ||
                  "UNKNOWN"}
              </span>
              {project.provider_team && (
                <span className="text-muted-foreground truncate max-w-[120px]">
                  · {project.provider_team}
                </span>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="space-y-2">
        {/* Timestamps */}
        <div className="flex items-center gap-3 text-[11px] text-muted-foreground flex-wrap">
          {project.last_push && (
            <span className="inline-flex items-center gap-1">
              <Clock className="w-3 h-3" />
              Pushed {formatRelativeTime(project.last_push)}
            </span>
          )}
          {project.last_verified_at && (
            <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400">
              <RefreshCw className="w-3 h-3" />
              Verified {formatRelativeTime(project.last_verified_at)}
            </span>
          )}
          {project.last_synced_at && (
            <span className="inline-flex items-center gap-1">
              <RefreshCw className="w-3 h-3" />
              Synced {formatRelativeTime(project.last_synced_at)}
            </span>
          )}
        </div>

        {/* Actions */}
        <div className="flex items-center gap-1.5 pt-2.5 border-t border-border flex-wrap">
          {project.github_repo_url ? (
            <Button
              variant="ghost"
              size="xs"
              onClick={() => window.open(project.github_repo_url!, "_blank")}
            >
              <Github className="w-3.5 h-3.5" />
              GitHub
            </Button>
          ) : (
            <Button
              variant="ghost"
              size="xs"
              disabled={oneClick.isPending}
              loading={oneClick.isPending && oneClick.variables?.mode === "github_push"}
              onClick={() =>
                oneClick.mutate({ project_id: project.id, mode: "github_push" })
              }
              className="text-primary"
              title="Push project to GitHub in 1 click"
            >
              <UploadCloud className="w-3.5 h-3.5" />
              Push
            </Button>
          )}
          {project.deployment_url ? (
            <Button
              variant="ghost"
              size="xs"
              onClick={() => window.open(project.deployment_url!, "_blank")}
              className="text-emerald-600 dark:text-emerald-400"
            >
              <Globe className="w-3.5 h-3.5" />
              Live Site
            </Button>
          ) : null}
          {(!project.deployment_url ||
            (project.github_repo_url &&
              project.account_connection_status !== "connected")) && (
            <Button
              variant="ghost"
              size="xs"
              disabled={oneClick.isPending}
              loading={
                oneClick.isPending && oneClick.variables?.mode !== "github_push"
              }
              onClick={() =>
                oneClick.mutate({
                  project_id: project.id,
                  mode: project.github_repo_url ? "deploy_only" : "full_pipeline",
                })
              }
              className="text-emerald-600 dark:text-emerald-400"
              title={
                project.github_repo_url
                  ? "Deploy via AI Agent to Vercel (kunalkr42011@gmail.com)"
                  : "Push & Deploy in 1 click"
              }
            >
              <Rocket className="w-3.5 h-3.5" />
              {project.github_repo_url ? "Deploy" : "Push & Deploy"}
            </Button>
          )}
          <div className="ml-auto flex items-center gap-1">
            <Button
              variant="ghost"
              size="icon"
              onClick={() => setShowRemoveModal(true)}
              title="Remove from Inventory"
              className="w-7 h-7 text-muted-foreground hover:text-red-500"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              onClick={() => syncProject.mutate()}
              loading={syncProject.isPending}
              title="Sync this project"
              className="w-7 h-7"
            >
              <RefreshCw className="w-3.5 h-3.5" />
            </Button>
            <Link href={`/projects/${project.id}`}>
              <Button variant="outline" size="xs">
                Details
              </Button>
            </Link>
          </div>
        </div>
      </div>

      <RemoveFromInventoryModal
        isOpen={showRemoveModal}
        projectName={project.friendly_name}
        isSubmitting={removeMutation.isPending}
        onClose={() => setShowRemoveModal(false)}
        onConfirm={async (reason) => {
          await removeMutation.mutateAsync({ id: project.id, reason });
          setShowRemoveModal(false);
        }}
      />
    </div>
  );
}
