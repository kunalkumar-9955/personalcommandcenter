"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Tag,
  Radar,
  Ban,
  PlayCircle,
  Trash2,
  ExternalLink,
  Check,
  X,
  KeyRound,
  RefreshCw,
} from "lucide-react";
import {
  CLASSIFICATION_CONFIG,
  DISCOVERY_STATUS_CONFIG,
  ProjectDetail,
  TechnicalClassification,
} from "@/types";
import {
  useClassifyProject,
  useRemoveProjectFromInventory,
  useReviewDiscovery,
  useToggleAutomationExclusion,
} from "@/hooks/useProjects";
import { RemoveFromInventoryModal } from "@/components/projects/RemoveFromInventoryModal";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/utils";

export function ProjectDetailGovernanceSection({
  project,
}: {
  project: ProjectDetail;
}) {
  const router = useRouter();
  const classifyMutation = useClassifyProject();
  const exclusionMutation = useToggleAutomationExclusion();
  const removeMutation = useRemoveProjectFromInventory();
  const reviewMutation = useReviewDiscovery();

  const currentCls = (project.technical_classification ||
    "needs_review") as TechnicalClassification;
  const [selectedCls, setSelectedCls] =
    useState<TechnicalClassification>(currentCls);
  const [showRemoveModal, setShowRemoveModal] = useState(false);

  useEffect(() => {
    setSelectedCls(
      (project.technical_classification || "needs_review") as TechnicalClassification
    );
  }, [project.technical_classification]);

  const clsCfg =
    CLASSIFICATION_CONFIG[currentCls] || CLASSIFICATION_CONFIG.needs_review;
  const isExcluded = Boolean(project.is_automation_excluded);
  const discoveries = project.github_discoveries || [];

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Technical Classification */}
        <div className="saas-card rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-2">
              <Tag className="w-4 h-4 text-primary" />
              <h3 className="text-sm font-semibold text-foreground">
                Technical Project Classification
              </h3>
            </div>
            <span
              className={cn(
                "rounded-full border px-2.5 py-0.5 text-xs font-medium",
                clsCfg.badgeClass
              )}
            >
              {clsCfg.label}
            </span>
          </div>

          <p className="text-xs text-muted-foreground leading-relaxed">
            {project.classification_reason ||
              "Run discovery & classification to inspect project files."}
          </p>

          <div className="flex items-center gap-3 flex-wrap text-xs text-muted-foreground">
            <span>
              Mode:{" "}
              <strong className="text-foreground">
                {project.classification_is_manual ? "Manual Override" : "Automatic"}
              </strong>
            </span>
            {typeof project.classification_confidence === "number" && (
              <span>
                Confidence:{" "}
                <strong className="text-foreground">
                  {Math.round(project.classification_confidence * 100)}%
                </strong>
              </span>
            )}
            <span>
              Scope:{" "}
              <strong className="text-foreground">
                {project.is_technical === false ? "Non-Technical / Academic" : "Technical"}
              </strong>
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-3 border-t border-border">
            <select
              value={selectedCls}
              onChange={(e) =>
                setSelectedCls(e.target.value as TechnicalClassification)
              }
              aria-label="Select technical classification"
              className="h-8 rounded-lg border border-input bg-background px-2.5 text-xs text-foreground focus:border-primary focus:outline-none"
            >
              {Object.entries(CLASSIFICATION_CONFIG).map(([key, cfg]) => (
                <option key={key} value={key}>
                  {cfg.label}
                </option>
              ))}
            </select>
            <Button
              type="button"
              size="sm"
              loading={classifyMutation.isPending}
              onClick={() =>
                classifyMutation.mutate({
                  id: project.id,
                  data: { technical_classification: selectedCls },
                })
              }
            >
              Save Classification
            </Button>
            {project.classification_is_manual && (
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={classifyMutation.isPending}
                onClick={() =>
                  classifyMutation.mutate({
                    id: project.id,
                    data: { auto: true },
                  })
                }
              >
                <RefreshCw className="w-3 h-3" />
                Reset Auto
              </Button>
            )}
          </div>
        </div>

        {/* Inventory & AI Automation Governance */}
        <div className="saas-card rounded-xl p-5 space-y-4">
          <h3 className="text-sm font-semibold text-foreground">
            Inventory &amp; AI Automation Governance
          </h3>
          <div className="space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-secondary/35 p-3.5">
              <div className="min-w-0 flex-1">
                <p className="font-medium text-foreground">AI Deployment Automation</p>
                <p className="text-muted-foreground mt-0.5">
                  {isExcluded
                    ? "Excluded from AI automation, while remaining visible in inventory."
                    : "Eligible for safe read-only analysis and user-approved deployment automation."}
                </p>
              </div>
              <Button
                type="button"
                size="sm"
                variant="outline"
                loading={exclusionMutation.isPending}
                onClick={() =>
                  exclusionMutation.mutate({
                    id: project.id,
                    exclude: !isExcluded,
                  })
                }
                className={
                  isExcluded
                    ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 hover:bg-emerald-500/15"
                    : "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-400 hover:bg-amber-500/15"
                }
              >
                {isExcluded ? (
                  <>
                    <PlayCircle className="w-3.5 h-3.5" />
                    Include in AI
                  </>
                ) : (
                  <>
                    <Ban className="w-3.5 h-3.5" />
                    Exclude from AI
                  </>
                )}
              </Button>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-red-500/25 bg-red-500/5 p-3.5">
              <div className="min-w-0 flex-1">
                <p className="font-medium text-foreground">Inventory Visibility</p>
                <p className="text-muted-foreground mt-0.5">
                  Safely hide from Command Center inventory without deleting local or remote files.
                </p>
              </div>
              <Button
                type="button"
                size="sm"
                variant="destructive"
                onClick={() => setShowRemoveModal(true)}
              >
                <Trash2 className="w-3.5 h-3.5" />
                Remove from Inventory
              </Button>
            </div>
          </div>
        </div>
      </div>

      {/* GitHub Deployment Discovery Evidence */}
      <div className="saas-card rounded-xl p-5 space-y-4">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-2">
            <Radar className="w-4 h-4 text-primary" />
            <h3 className="text-sm font-semibold text-foreground">
              GitHub Deployment Discovery Evidence ({discoveries.length})
            </h3>
          </div>
          {project.deployment_discovery_status && (
            <span
              className={cn(
                "rounded-full border px-2.5 py-0.5 text-xs font-medium",
                DISCOVERY_STATUS_CONFIG[project.deployment_discovery_status]?.badgeClass ||
                  "bg-secondary text-muted-foreground border-border"
              )}
            >
              {DISCOVERY_STATUS_CONFIG[project.deployment_discovery_status]?.label ||
                project.deployment_discovery_status}
            </span>
          )}
        </div>

        {discoveries.length === 0 ? (
          <p className="text-xs text-muted-foreground">
            No GitHub deployment clues recorded yet. Click Analyse All Projects on the dashboard to
            inspect workflows, configs, GitHub Deployments API, and README links.
          </p>
        ) : (
          <div className="space-y-3">
            {discoveries.map((item) => {
              const cfg =
                DISCOVERY_STATUS_CONFIG[item.status] ||
                DISCOVERY_STATUS_CONFIG.needs_review;
              return (
                <div
                  key={item.id}
                  className="rounded-lg border border-border bg-background/60 p-4 space-y-2.5 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="rounded px-2 py-0.5 font-semibold uppercase bg-secondary border border-border text-foreground">
                        {item.provider}
                      </span>
                      <span
                        className={cn(
                          "rounded-full border px-2 py-0.5 text-[11px] font-medium",
                          cfg.badgeClass
                        )}
                      >
                        {cfg.label}
                      </span>
                      {(item.provider_account_email ||
                        item.provider_account_name ||
                        item.provider_team_name) && (
                        <span className="rounded border border-border bg-card px-2 py-0.5 text-[11px] text-foreground">
                          {item.provider_account_email || item.provider_account_name}
                          {item.provider_team_name ? ` (${item.provider_team_name})` : ""}
                        </span>
                      )}
                      {item.is_account_unknown && !item.provider_account_email && (
                        <span className="rounded border border-border bg-card px-2 py-0.5 text-[11px] text-muted-foreground">
                          UNKNOWN
                        </span>
                      )}
                      {!item.is_account_unknown &&
                        !item.provider_account_email &&
                        item.provider_account_hint && (
                          <span className="rounded border border-border bg-card px-2 py-0.5 text-[11px] text-foreground">
                            Hint: {item.provider_account_hint}
                          </span>
                        )}
                      {item.last_verified_at && (
                        <span className="rounded border border-emerald-500/25 bg-emerald-500/10 px-2 py-0.5 text-[10px] text-emerald-700 dark:text-emerald-400">
                          Verified: {new Date(item.last_verified_at).toLocaleDateString()}
                        </span>
                      )}
                      {item.is_url_live !== null && (
                        <span
                          className={cn(
                            "rounded px-2 py-0.5 text-[11px] font-medium",
                            item.is_url_live
                              ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400"
                              : "bg-red-500/10 text-red-700 dark:text-red-400"
                          )}
                        >
                          {item.is_url_live
                            ? `Live (HTTP ${item.http_status_code})`
                            : `Unreachable (${item.http_status_code || "err"})`}
                        </span>
                      )}
                    </div>

                    <div className="flex items-center gap-1.5">
                      {item.connection_required && (
                        <Link
                          href={`/settings?section=${item.provider}`}
                          className="inline-flex items-center gap-1 rounded-md border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 text-[11px] font-medium text-amber-700 dark:text-amber-300 hover:bg-amber-500/20"
                        >
                          <KeyRound className="w-3 h-3" />
                          Connect {item.provider} Account
                        </Link>
                      )}
                      {item.user_review_status === "pending" && (
                        <>
                          <Button
                            type="button"
                            size="xs"
                            variant="outline"
                            disabled={reviewMutation.isPending}
                            onClick={() =>
                              reviewMutation.mutate({ id: item.id, action: "confirm" })
                            }
                            className="border-emerald-500/30 text-emerald-700 dark:text-emerald-400"
                          >
                            <Check className="w-3 h-3" /> Confirm
                          </Button>
                          <Button
                            type="button"
                            size="xs"
                            variant="ghost"
                            disabled={reviewMutation.isPending}
                            onClick={() =>
                              reviewMutation.mutate({ id: item.id, action: "reject" })
                            }
                          >
                            <X className="w-3 h-3" /> Dismiss
                          </Button>
                        </>
                      )}
                    </div>
                  </div>

                  {item.deployment_url && (
                    <a
                      href={item.deployment_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-primary hover:underline font-mono break-all"
                    >
                      {item.deployment_url}
                      <ExternalLink className="w-3 h-3 flex-shrink-0" />
                    </a>
                  )}

                  {item.reason && <p className="text-muted-foreground">{item.reason}</p>}

                  {item.evidence_sources.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 text-[10px] text-muted-foreground">
                      <span>Evidence:</span>
                      {item.evidence_sources.map((src) => (
                        <span
                          key={src}
                          className="rounded bg-secondary border border-border px-1.5 py-0.5 text-foreground"
                        >
                          {src}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      <RemoveFromInventoryModal
        isOpen={showRemoveModal}
        projectName={project.friendly_name}
        isSubmitting={removeMutation.isPending}
        onClose={() => setShowRemoveModal(false)}
        onConfirm={async (reason) => {
          await removeMutation.mutateAsync({ id: project.id, reason });
          setShowRemoveModal(false);
          router.push("/");
        }}
      />
    </div>
  );
}
