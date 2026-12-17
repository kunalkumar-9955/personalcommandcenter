import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { ProjectListItem, ProjectDetail, DashboardStats, PaginatedResponse } from "@/types";
import toast from "react-hot-toast";

export function useProjects(params?: Record<string, unknown>) {
  return useQuery<PaginatedResponse<ProjectListItem>>({
    queryKey: ["projects", params],
    queryFn: async () => {
      const res = await api.projects.list(params);
      return res.data;
    },
    staleTime: 30000,
  });
}

export function useProject(id: string) {
  return useQuery<ProjectDetail>({
    queryKey: ["project", id],
    queryFn: async () => {
      const res = await api.projects.detail(id);
      return res.data;
    },
    enabled: !!id,
  });
}

export function useDashboardStats() {
  return useQuery<DashboardStats>({
    queryKey: ["dashboard-stats"],
    queryFn: async () => {
      const res = await api.projects.stats();
      return res.data;
    },
    staleTime: 15000,
    refetchInterval: 60000,
  });
}

export function useSyncProject(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.projects.sync(projectId),
    onSuccess: () => {
      toast.success("Sync started");
      queryClient.invalidateQueries({ queryKey: ["project", projectId] });
    },
    onError: () => {
      toast.error("Failed to start sync");
    },
  });
}

export function useArchiveProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.projects.archive(id),
    onSuccess: () => {
      toast.success("Project archived");
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
  });
}

export function useRestoreProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.projects.restore(id),
    onSuccess: () => {
      toast.success("Project restored");
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
  });
}

export function useRefreshProjectKnowledge() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.projects.refreshKnowledge(id),
    onSuccess: (_, id) => {
      toast.success("Verified project knowledge refreshed");
      queryClient.invalidateQueries({ queryKey: ["project", id] });
    },
    onError: () => toast.error("Failed to refresh project knowledge"),
  });
}

export function useUpdateProjectDocumentation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      updates,
      changeSummary,
    }: {
      id: string;
      updates: Record<string, unknown>;
      changeSummary?: string;
    }) =>
      api.projects.updateDocumentation(id, {
        updates,
        change_summary: changeSummary,
      }),
    onSuccess: (_, { id }) => {
      toast.success("Project documentation saved");
      queryClient.invalidateQueries({ queryKey: ["project", id] });
    },
    onError: () => toast.error("Failed to save project documentation"),
  });
}

export function useUpdateProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: Record<string, unknown> }) =>
      api.projects.update(id, data),
    onSuccess: (_, { id }) => {
      toast.success("Project updated");
      queryClient.invalidateQueries({ queryKey: ["project", id] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });
}

export function useClassifyProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      data,
    }: {
      id: string;
      data: { technical_classification?: string; reason?: string; auto?: boolean };
    }) => api.projects.classify(id, data).then((r) => r.data),
    onSuccess: (_, { id }) => {
      toast.success("Project classification updated");
      queryClient.invalidateQueries({ queryKey: ["project", id] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
  });
}

export function useRemoveProjectFromInventory() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason?: string }) =>
      api.projects.removeFromInventory(id, reason).then((r) => r.data),
    onSuccess: (res, { id }) => {
      toast.success(res.message || "Removed from Command Center inventory");
      queryClient.invalidateQueries({ queryKey: ["project", id] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["github-discoveries"] });
    },
  });
}

export function useRestoreProjectToInventory() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      api.projects.restoreToInventory(id).then((r) => r.data),
    onSuccess: (res, id) => {
      toast.success(res.message || "Restored to active inventory");
      queryClient.invalidateQueries({ queryKey: ["project", id] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["github-discoveries"] });
    },
  });
}

export function useToggleAutomationExclusion() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, exclude }: { id: string; exclude: boolean }) =>
      (exclude
        ? api.projects.excludeAutomation(id)
        : api.projects.includeAutomation(id)
      ).then((r) => r.data),
    onSuccess: (_, { id, exclude }) => {
      toast.success(
        exclude
          ? "Excluded from AI Automation (kept visible in inventory)"
          : "Re-included in AI Automation"
      );
      queryClient.invalidateQueries({ queryKey: ["project", id] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["agent-tasks"] });
      queryClient.invalidateQueries({ queryKey: ["agent-overview"] });
    },
  });
}

export function useGitHubDiscoverySummary() {
  return useQuery({
    queryKey: ["github-discoveries", "summary"],
    queryFn: async () => (await api.github.discoveries.summary()).data,
    refetchInterval: 30_000,
  });
}

export function useReviewDiscovery() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, action }: { id: number; action: "confirm" | "reject" }) =>
      (action === "confirm"
        ? api.github.discoveries.confirm(id)
        : api.github.discoveries.reject(id)
      ).then((r) => r.data),
    onSuccess: (_, { action }) => {
      toast.success(
        action === "confirm" ? "Discovery confirmed" : "Discovery dismissed"
      );
      queryClient.invalidateQueries({ queryKey: ["github-discoveries"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
  });
}

export function useReanalyseDiscoveries() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.github.discoveries.reanalyse().then((r) => r.data),
    onSuccess: (res) => {
      toast.success(
        `Verified providers & account identities across ${res.repositories_analysed} repos`
      );
      queryClient.invalidateQueries({ queryKey: ["github-discoveries"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["provider-accounts"] });
    },
  });
}
