"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle, XCircle, HelpCircle } from "lucide-react";
import { api } from "@/lib/api";
import { ProjectRepositoryMapping } from "@/types";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { cn } from "@/lib/utils";
import toast from "react-hot-toast";

function MappingCard({ mapping }: { mapping: ProjectRepositoryMapping }) {
  const queryClient = useQueryClient();

  const confirmMutation = useMutation({
    mutationFn: () => api.github.confirmMapping(mapping.id),
    onMutate: async () => {
      await queryClient.cancelQueries({ queryKey: ["needs-review-mappings"] });
      const previousMappings = queryClient.getQueryData<ProjectRepositoryMapping[]>([
        "needs-review-mappings",
      ]);
      queryClient.setQueryData<ProjectRepositoryMapping[]>(
        ["needs-review-mappings"],
        (old) => (old ? old.filter((m) => m.id !== mapping.id) : [])
      );
      return { previousMappings };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousMappings) {
        queryClient.setQueryData(["needs-review-mappings"], context.previousMappings);
      }
      toast.error("Failed to confirm mapping");
    },
    onSuccess: () => {
      toast.success("Mapping confirmed");
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["needs-review-mappings"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  const rejectMutation = useMutation({
    mutationFn: () => api.github.rejectMapping(mapping.id),
    onMutate: async () => {
      await queryClient.cancelQueries({ queryKey: ["needs-review-mappings"] });
      const previousMappings = queryClient.getQueryData<ProjectRepositoryMapping[]>([
        "needs-review-mappings",
      ]);
      queryClient.setQueryData<ProjectRepositoryMapping[]>(
        ["needs-review-mappings"],
        (old) => (old ? old.filter((m) => m.id !== mapping.id) : [])
      );
      return { previousMappings };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousMappings) {
        queryClient.setQueryData(["needs-review-mappings"], context.previousMappings);
      }
      toast.error("Failed to reject mapping");
    },
    onSuccess: () => {
      toast.success("Mapping rejected");
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["needs-review-mappings"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  const confidencePct = Math.round(mapping.confidence * 100);
  const confidenceColor =
    confidencePct >= 70
      ? "text-emerald-600 dark:text-emerald-400"
      : confidencePct >= 40
      ? "text-amber-600 dark:text-amber-400"
      : "text-red-600 dark:text-red-400";

  const projectName =
    (typeof mapping.project === "object" &&
    mapping.project &&
    "friendly_name" in mapping.project
      ? (mapping.project as { friendly_name: string }).friendly_name
      : null) ||
    (mapping as unknown as { project_name?: string }).project_name ||
    "Unknown Project";

  return (
    <div className="saas-card rounded-xl p-5 space-y-4">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold text-foreground">{projectName}</h3>
          <p className="text-xs text-muted-foreground mt-0.5">Local Project</p>
        </div>
        <span className={cn("text-sm font-semibold tabular-nums", confidenceColor)}>
          {confidencePct}% match
        </span>
      </div>

      <div className="bg-secondary/50 border border-border rounded-lg p-3 space-y-1">
        <p className="text-[11px] text-muted-foreground font-semibold uppercase tracking-wider">
          Possible GitHub Repository
        </p>
        <p className="text-sm font-mono text-foreground">{mapping.repository.full_name}</p>
        <a
          href={mapping.repository.html_url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-xs text-primary hover:underline block truncate"
        >
          {mapping.repository.html_url}
        </a>
      </div>

      <div className="text-xs text-muted-foreground bg-secondary/35 border border-border/70 rounded-lg p-3 space-y-1">
        <p className="font-medium text-foreground">Match reason:</p>
        <p>{mapping.match_reason}</p>
        <p className="text-[11px] text-muted-foreground">
          Method: {mapping.match_method.replace(/_/g, " ")}
        </p>
      </div>

      <div className="flex items-center gap-2 pt-2 border-t border-border">
        <Button
          variant="default"
          size="sm"
          onClick={() => confirmMutation.mutate()}
          loading={confirmMutation.isPending}
          className="flex-1"
        >
          <CheckCircle className="w-3.5 h-3.5" />
          Confirm Match
        </Button>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => rejectMutation.mutate()}
          loading={rejectMutation.isPending}
          className="text-red-600 dark:text-red-400 hover:bg-red-500/10"
        >
          <XCircle className="w-3.5 h-3.5" />
          Reject
        </Button>
      </div>
    </div>
  );
}

export default function NeedsReviewPage() {
  const { data: mappings, isLoading } = useQuery<ProjectRepositoryMapping[]>({
    queryKey: ["needs-review-mappings"],
    queryFn: async () => {
      const res = await api.github.mappings({
        is_confirmed: false,
        is_rejected: false,
      });
      return res.data.results || res.data;
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <div className="flex items-center gap-2 mb-1">
          <HelpCircle className="w-5 h-5 text-red-500" />
          <h1 className="text-xl sm:text-2xl font-semibold text-foreground tracking-tight">
            Needs Review
          </h1>
        </div>
        <p className="text-xs sm:text-sm text-muted-foreground">
          Ambiguous repository mappings that require manual confirmation before merging records.
        </p>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {Array.from({ length: 3 }).map((_, i) => (
            <div key={i} className="saas-card rounded-xl h-64 animate-pulse" />
          ))}
        </div>
      ) : !mappings?.length ? (
        <EmptyState
          icon={CheckCircle}
          title="All clear!"
          description="No projects need manual review. All discovered matches have been resolved."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {mappings.map((mapping) => (
            <MappingCard key={mapping.id} mapping={mapping} />
          ))}
        </div>
      )}
    </div>
  );
}
