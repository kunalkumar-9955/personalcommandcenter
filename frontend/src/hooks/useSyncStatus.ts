import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { SyncStatus, SyncJob, SyncEvent } from "@/types";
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

export function useSyncAll() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.sync.all(),
    onSuccess: () => {
      toast.success("Full sync started");
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ["sync-status"] });
        queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
        queryClient.invalidateQueries({ queryKey: ["projects"] });
      }, 3000);
    },
    onError: () => {
      toast.error("Failed to start sync");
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
