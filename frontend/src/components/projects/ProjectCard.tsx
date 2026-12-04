"use client";

import Link from "next/link";
import {
  Github,
  Globe,
  Clock,
  ExternalLink,
  RefreshCw,
  Rocket,
  UploadCloud,
} from "lucide-react";
import { ProjectListItem } from "@/types";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ProviderBadge } from "@/components/ui/ProviderBadge";
import { LocationBadge } from "@/components/ui/LocationBadge";
import { Button } from "@/components/ui/Button";
import { cn, formatRelativeTime, truncatePath } from "@/lib/utils";
import { useSyncProject } from "@/hooks/useProjects";
import { useOneClickAgent } from "@/hooks/useAgent";

interface ProjectCardProps {
  project: ProjectListItem;
}

export function ProjectCard({ project }: ProjectCardProps) {
  const syncProject = useSyncProject(project.id);
  const oneClick = useOneClickAgent();

  return (
    <div
      className={cn(
        "bg-zinc-900 border border-zinc-800 rounded-xl p-5",
        "hover:border-zinc-700 transition-colors",
        "flex flex-col gap-3"
      )}
    >
      {/* Header */}
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap mb-1">
            <Link
              href={`/projects/${project.id}`}
              className="text-base font-semibold text-zinc-100 hover:text-indigo-400 transition-colors line-clamp-1"
            >
              {project.friendly_name}
            </Link>
            {/* Location badge — shows where the project lives */}
            <LocationBadge location={project.location_source || "other"} />
          </div>
          {project.local_path && (
            <p className="text-xs text-zinc-600 font-mono truncate">
              {truncatePath(project.local_path, 55)}
            </p>
          )}
        </div>
        <StatusBadge status={project.status} size="sm" />
      </div>

      {/* GitHub + Deployment */}
      <div className="space-y-1.5">
        <div className="flex items-center gap-2 text-sm">
          <Github className="w-3.5 h-3.5 text-zinc-500 flex-shrink-0" />
          {project.github_repo_name ? (
            <a
              href={project.github_repo_url || "#"}
              target="_blank"
              rel="noopener noreferrer"
              className="text-zinc-300 hover:text-indigo-400 font-mono text-xs transition-colors flex items-center gap-1"
            >
              {project.github_repo_name}
              <ExternalLink className="w-3 h-3" />
            </a>
          ) : (
            <span className="text-zinc-600 text-xs">Not Found</span>
          )}
        </div>

        <div className="flex items-center gap-2 text-sm">
          <Globe className="w-3.5 h-3.5 text-zinc-500 flex-shrink-0" />
          {project.deployment_url ? (
            <div className="flex items-center gap-1.5 flex-wrap">
              <ProviderBadge provider={project.deployment_platform || "other"} />
              <a
                href={project.deployment_url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-zinc-300 hover:text-emerald-400 text-xs transition-colors font-mono flex items-center gap-1 max-w-[160px] truncate"
              >
                {project.deployment_url.replace(/^https?:\/\//, "")}
                <ExternalLink className="w-3 h-3 flex-shrink-0" />
              </a>
              {project.deployment_account && (
                <span className="text-zinc-600 text-xs truncate max-w-[120px]" title={project.deployment_account}>
                  {project.deployment_account}
                </span>
              )}
            </div>
          ) : (
            <span className="text-zinc-600 text-xs">Not Deployed</span>
          )}
        </div>
      </div>

      {/* Timestamps */}
      <div className="flex items-center gap-4 text-xs text-zinc-600">
        {project.last_push && (
          <div className="flex items-center gap-1">
            <Clock className="w-3 h-3" />
            <span>Pushed {formatRelativeTime(project.last_push)}</span>
          </div>
        )}
        {project.last_synced_at && (
          <div className="flex items-center gap-1">
            <RefreshCw className="w-3 h-3" />
            <span>Synced {formatRelativeTime(project.last_synced_at)}</span>
          </div>
        )}
      </div>

      {/* Actions */}
      <div className="flex items-center gap-2 pt-1 border-t border-zinc-800 flex-wrap">
        {project.github_repo_url ? (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => window.open(project.github_repo_url!, "_blank")}
            className="text-xs"
          >
            <Github className="w-3.5 h-3.5" />
            GitHub
          </Button>
        ) : (
          <Button
            variant="ghost"
            size="sm"
            disabled={oneClick.isPending}
            loading={oneClick.isPending && oneClick.variables?.mode === "github_push"}
            onClick={() => oneClick.mutate({ project_id: project.id, mode: "github_push" })}
            className="text-xs text-indigo-400 hover:text-indigo-300"
            title="Push project to GitHub in 1 click"
          >
            <UploadCloud className="w-3.5 h-3.5" />
            Push
          </Button>
        )}
        {project.deployment_url ? (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => window.open(project.deployment_url!, "_blank")}
            className="text-xs text-emerald-400 hover:text-emerald-300"
          >
            <Globe className="w-3.5 h-3.5" />
            Live Site
          </Button>
        ) : (
          <Button
            variant="ghost"
            size="sm"
            disabled={oneClick.isPending}
            loading={oneClick.isPending && oneClick.variables?.mode !== "github_push"}
            onClick={() =>
              oneClick.mutate({
                project_id: project.id,
                mode: project.github_repo_url ? "deploy_only" : "full_pipeline",
              })
            }
            className="text-xs text-emerald-400 hover:text-emerald-300"
            title={project.github_repo_url ? "Deploy in 1 click" : "Push & Deploy in 1 click"}
          >
            <Rocket className="w-3.5 h-3.5" />
            {project.github_repo_url ? "Deploy" : "Push & Deploy"}
          </Button>
        )}
        <div className="ml-auto flex items-center gap-2">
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
            <Button variant="ghost" size="sm" className="text-xs">
              Details
            </Button>
          </Link>
        </div>
      </div>
    </div>
  );
}
