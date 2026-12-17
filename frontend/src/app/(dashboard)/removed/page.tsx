"use client";

import { useState } from "react";
import Link from "next/link";
import { ArchiveRestore, ArrowLeft, FolderGit2, ShieldCheck } from "lucide-react";
import { useProjects, useRestoreProjectToInventory } from "@/hooks/useProjects";
import { CLASSIFICATION_CONFIG, TechnicalClassification } from "@/types";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { cn } from "@/lib/utils";

export default function RemovedProjectsPage() {
  const { data, isLoading } = useProjects({ removed: "true", page_size: 100 });
  const removedProjects = data?.results || [];
  const restoreMutation = useRestoreProjectToInventory();
  const [restoringId, setRestoringId] = useState<string | null>(null);

  const handleRestore = async (id: string) => {
    setRestoringId(id);
    try {
      await restoreMutation.mutateAsync(id);
    } finally {
      setRestoringId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link
            href="/projects"
            className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground mb-2"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Inventory
          </Link>
          <h1 className="text-xl sm:text-2xl font-semibold text-foreground tracking-tight">
            Removed Projects
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-1">
            Projects hidden from your active Command Center inventory. Local folders, GitHub
            repositories, and live deployments remain untouched.
          </p>
        </div>
        <div className="flex items-center gap-2 rounded-lg border border-emerald-500/25 bg-emerald-500/10 px-3.5 py-2 text-xs text-emerald-700 dark:text-emerald-400">
          <ShieldCheck className="h-4 w-4 shrink-0" />
          Restoring reinstates a project without triggering auto-deployment.
        </div>
      </div>

      {isLoading ? (
        <div className="saas-card rounded-xl p-10 text-center text-sm text-muted-foreground">
          Loading removed projects…
        </div>
      ) : removedProjects.length === 0 ? (
        <EmptyState
          icon={ArchiveRestore}
          title="No removed projects"
          description="Projects you remove from inventory appear here so you can restore them anytime."
        />
      ) : (
        <div className="space-y-3">
          {removedProjects.map((proj) => {
            const clsKey = (proj.technical_classification ||
              "needs_review") as TechnicalClassification;
            const clsCfg =
              CLASSIFICATION_CONFIG[clsKey] || CLASSIFICATION_CONFIG.needs_review;
            const isBusy = restoringId === proj.id;

            return (
              <div
                key={proj.id}
                className="saas-card rounded-xl p-4 flex flex-wrap items-center justify-between gap-4"
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <FolderGit2 className="h-4 w-4 text-muted-foreground" />
                    <span className="font-semibold text-foreground">
                      {proj.friendly_name}
                    </span>
                    <span
                      className={cn(
                        "rounded-full border px-2 py-0.5 text-[11px] font-medium",
                        clsCfg.badgeClass
                      )}
                    >
                      {clsCfg.label}
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    {proj.removal_reason
                      ? `Reason: ${proj.removal_reason}`
                      : "Removed from Command Center inventory by user."}
                  </p>
                  <div className="flex flex-wrap gap-3 text-[11px] text-muted-foreground">
                    {proj.github_repo_name && (
                      <span>GitHub: {proj.github_repo_name}</span>
                    )}
                    {proj.local_path && (
                      <span className="truncate max-w-md font-mono">
                        Local: {proj.local_path}
                      </span>
                    )}
                    {proj.removed_at && (
                      <span>
                        Removed: {new Date(proj.removed_at).toLocaleString()}
                      </span>
                    )}
                  </div>
                </div>

                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  loading={isBusy}
                  onClick={() => handleRestore(proj.id)}
                  className="border-primary/30 text-primary hover:bg-primary/10"
                >
                  <ArchiveRestore className="h-3.5 w-3.5" />
                  Restore to Inventory
                </Button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
