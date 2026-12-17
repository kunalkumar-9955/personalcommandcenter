"use client";

import { useState } from "react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import {
  Sparkles,
  UploadCloud,
  Rocket,
  RefreshCw,
  AlertTriangle,
  Users,
  X,
} from "lucide-react";
import toast from "react-hot-toast";
import { api, extractApiError } from "@/lib/api";
import { ProjectListItem } from "@/types";
import { useAnalyseAll, useSyncAll } from "@/hooks/useSyncStatus";
import { Button } from "@/components/ui/Button";

interface QuickActionsBarProps {
  selectedProjects: ProjectListItem[];
  onClearSelection: () => void;
}

export function QuickActionsBar({
  selectedProjects,
  onClearSelection,
}: QuickActionsBarProps) {
  const queryClient = useQueryClient();
  const analyseAll = useAnalyseAll();
  const syncAll = useSyncAll();
  const [batchBusy, setBatchBusy] = useState<"github_push" | "deploy" | null>(null);

  const selectedEligible = selectedProjects.filter(
    (p) => !p.is_automation_excluded && !p.is_excluded && !p.is_archived
  );

  const runBatchAction = async (mode: "github_push" | "deploy") => {
    if (selectedProjects.length === 0) {
      toast.error("Select one or more rows from the Recent Projects table first.");
      return;
    }
    if (selectedEligible.length === 0) {
      toast.error("Selected projects are excluded from automation or archived.");
      return;
    }

    const targets =
      mode === "github_push"
        ? selectedEligible.filter((p) => !p.github_repo_url)
        : selectedEligible;

    if (targets.length === 0) {
      toast("Selected projects already have GitHub repositories linked.");
      return;
    }

    setBatchBusy(mode);
    let started = 0;
    let failed = 0;
    let lastError = "";

    for (const proj of targets) {
      const resolvedMode =
        mode === "github_push"
          ? "github_push"
          : proj.github_repo_url
          ? "deploy_only"
          : "full_pipeline";
      try {
        await api.agent.oneClick({ project_id: proj.id, mode: resolvedMode });
        started += 1;
      } catch (err) {
        failed += 1;
        lastError = extractApiError(err, "Action failed");
      }
    }

    setBatchBusy(null);
    queryClient.invalidateQueries({ queryKey: ["agent"] });
    queryClient.invalidateQueries({ queryKey: ["projects"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });

    if (started > 0) {
      toast.success(
        `${mode === "github_push" ? "GitHub push" : "Deployment"} queued for ${started} project${started > 1 ? "s" : ""}`
      );
      onClearSelection();
    }
    if (failed > 0) {
      toast.error(
        `${failed} failed: ${lastError || "Check project eligibility or accounts"}`
      );
    }
  };

  return (
    <section
      aria-label="Quick actions"
      className="saas-card rounded-xl px-4 py-3 flex items-center justify-between gap-3 flex-wrap"
    >
      <div className="flex items-center gap-2 flex-wrap">
        <Button
          size="sm"
          onClick={() => analyseAll.mutate(true)}
          loading={analyseAll.isPending}
          disabled={syncAll.isPending}
        >
          <Sparkles className="w-3.5 h-3.5" />
          Analyse All Projects
        </Button>

        <Button
          size="sm"
          variant="outline"
          loading={batchBusy === "github_push"}
          disabled={batchBusy !== null}
          onClick={() => runBatchAction("github_push")}
          title={
            selectedProjects.length > 0
              ? `Push ${selectedEligible.length} eligible selected project(s) to GitHub`
              : "Select rows below to push to GitHub"
          }
        >
          <UploadCloud className="w-3.5 h-3.5" />
          Push Selected to GitHub
          {selectedProjects.length > 0 && (
            <span className="ml-1 px-1.5 py-0.2 rounded bg-primary/15 text-primary text-[10px] tabular-nums">
              {selectedEligible.length}
            </span>
          )}
        </Button>

        <Button
          size="sm"
          variant="outline"
          loading={batchBusy === "deploy"}
          disabled={batchBusy !== null}
          onClick={() => runBatchAction("deploy")}
          title={
            selectedProjects.length > 0
              ? `Deploy ${selectedEligible.length} eligible selected project(s)`
              : "Select rows below to deploy"
          }
        >
          <Rocket className="w-3.5 h-3.5" />
          Deploy Selected
          {selectedProjects.length > 0 && (
            <span className="ml-1 px-1.5 py-0.2 rounded bg-primary/15 text-primary text-[10px] tabular-nums">
              {selectedEligible.length}
            </span>
          )}
        </Button>

        <Button
          size="sm"
          variant="secondary"
          loading={syncAll.isPending}
          disabled={analyseAll.isPending}
          onClick={() => syncAll.mutate()}
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Sync All Providers
        </Button>
      </div>

      <div className="flex items-center gap-2 flex-wrap">
        {selectedProjects.length > 0 && (
          <button
            type="button"
            onClick={onClearSelection}
            className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground px-2 py-1 rounded-md hover:bg-accent"
          >
            <X className="w-3 h-3" />
            Clear {selectedProjects.length} selected
          </button>
        )}

        <Link
          href="/agent?status=failed"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground px-2.5 py-1.5 rounded-lg border border-border hover:bg-accent transition-colors"
        >
          <AlertTriangle className="w-3.5 h-3.5 text-amber-500" />
          Review Failed Deployments
        </Link>

        <Link
          href="/settings?section=accounts"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground px-2.5 py-1.5 rounded-lg border border-border hover:bg-accent transition-colors"
        >
          <Users className="w-3.5 h-3.5 text-primary" />
          Manage Accounts
        </Link>
      </div>
    </section>
  );
}
