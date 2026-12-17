import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api, extractApiError } from "@/lib/api";
import { SyncStatus, SyncJob, SyncEvent, SourceDiscoveryStatusItem, GlobalAnalyseResponse } from "@/types";
import toast from "react-hot-toast";

export function useSyncStatus() {
  return useQuery<SyncStatus>({
    queryKey: ["sync-status"],
    queryFn: async () => {
      const res = await api.sync.status();
      return res.data;
    },
    refetchInterval: 30000,
    staleTime: 10000,
  });
}

export function useSyncHistory() {
  return useQuery<SyncJob[]>({
    queryKey: ["sync-history"],
    queryFn: async () => {
      const res = await api.sync.history();
      return res.data.results || res.data;
    },
    staleTime: 30000,
  });
}

export function useSyncEvents(limit = 50) {
  return useQuery<SyncEvent[]>({
    queryKey: ["sync-events", limit],
    queryFn: async () => {
      const res = await api.sync.events(limit);
      return res.data;
    },
    refetchInterval: 30000,
    staleTime: 10000,
  });
}

export function useSourceStatuses() {
  return useQuery<{ sources: SourceDiscoveryStatusItem[] }>({
    queryKey: ["sync-sources"],
    queryFn: async () => {
      const res = await api.sync.sources();
      return res.data;
    },
    refetchInterval: 30000,
    staleTime: 10000,
  });
}

export function useSyncAll() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.sync.all(),
    onSuccess: (res) => {
      const data = res.data as Partial<GlobalAnalyseResponse> & { mode?: string };
      if (data?.metrics) {
        toast.success(`Synced: ${data.metrics.total} unique projects across all sources`);
      } else {
        toast.success("Full sync started");
      }
      if (data?.failed_sources?.length) {
        toast.error(
          `${data.failed_sources.length} source(s) reported issues: ${data.failed_sources.map(f => f.source).join(", ")}`,
          { duration: 5000 }
        );
      }
      queryClient.invalidateQueries({ queryKey: ["sync-status"] });
      queryClient.invalidateQueries({ queryKey: ["sync-sources"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["provider-accounts"] });
      queryClient.invalidateQueries({ queryKey: ["provider-summary"] });
      queryClient.invalidateQueries({ queryKey: ["attention"] });
    },
    onError: () => {
      toast.error("Failed to start sync");
    },
  });
}

export function useAnalyseAll() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (runAgentAnalysis: boolean = true) => api.sync.analyseAll(runAgentAnalysis),
    onSuccess: (res) => {
      const data = res.data as GlobalAnalyseResponse;
      toast.success(
        `Analyse All complete: ${data.metrics.total} unique projects discovered`
      );
      if (data.failed_sources?.length) {
        toast.error(
          `Partial warnings (${data.failed_sources.length}): ${data.failed_sources.map(f => f.source).join(", ")}`,
          { duration: 5000 }
        );
      }
      queryClient.invalidateQueries({ queryKey: ["sync-status"] });
      queryClient.invalidateQueries({ queryKey: ["sync-sources"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["provider-accounts"] });
      queryClient.invalidateQueries({ queryKey: ["provider-summary"] });
      queryClient.invalidateQueries({ queryKey: ["attention"] });
      queryClient.invalidateQueries({ queryKey: ["agent-overview"] });
      queryClient.invalidateQueries({ queryKey: ["agent-tasks"] });
    },
    onError: (err: unknown) => {
      toast.error(extractApiError(err, "Global analysis failed"));
    },
  });
}

export function useSyncGitHub() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.sync.github(),
    onSuccess: () => {
      toast.success("GitHub sync started");
    },
  });
}
