"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api, extractApiError } from "@/lib/api";
import { AgentOverview, AgentTask } from "@/types";
import toast from "react-hot-toast";

export const AGENT_KEYS = {
  overview: ["agent", "overview"] as const,
  tasks: (params?: Record<string, string | undefined>) => ["agent", "tasks", params] as const,
  task: (id: string) => ["agent", "task", id] as const,
  byProject: (projectId: string) => ["agent", "project", projectId] as const,
};

export function useAgentOverview() {
  return useQuery<AgentOverview>({
    queryKey: AGENT_KEYS.overview,
    queryFn: async () => {
      const res = await api.agent.getOverview();
      return res.data;
    },
    refetchInterval: 5000, // Poll every 5s for live progress
  });
}

export function useAgentTasks(params?: { status?: string; task_type?: string; search?: string }) {
  return useQuery<AgentTask[]>({
    queryKey: AGENT_KEYS.tasks(params),
    queryFn: async () => {
      const res = await api.agent.getTasks(params);
      // Handle both paginated {count, results: [...]} and plain array responses
      const data = res.data;
      if (Array.isArray(data)) return data;
      if (data && Array.isArray(data.results)) return data.results;
      return [];
    },
    refetchInterval: 5000,
  });
}

export function useAgentTask(id: string | null) {
  return useQuery<AgentTask>({
    queryKey: AGENT_KEYS.task(id || ""),
    queryFn: async () => {
      if (!id) throw new Error("No task ID");
      const res = await api.agent.getTask(id);
      return res.data;
    },
    enabled: !!id,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "executing" ? 2000 : 10000;
    },
  });
}

export function useAnalyzeProject() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({ projectId, all }: { projectId?: string; all?: boolean }) => {
      const res = await api.agent.analyze({ project_id: projectId, all });
      return res.data;
    },
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ["agent"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      if (variables.all) {
        toast.success("AI analysis started for all projects.");
      } else {
        toast.success("Project analyzed successfully.");
      }
    },
    onError: (err: unknown) => {
      toast.error(extractApiError(err, "Analysis failed."));
    },
  });
}

export function useApproveAgentTask() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (taskId: string) => {
      const res = await api.agent.approve(taskId);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["agent"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      toast.success("Plan approved! Execution queued.");
    },
    onError: (err: unknown) => {
      toast.error(extractApiError(err, "Failed to approve task."));
    },
  });
}

export function useRejectAgentTask() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({ taskId, reason }: { taskId: string; reason?: string }) => {
      const res = await api.agent.reject(taskId, reason);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["agent"] });
      toast.success("Plan rejected.");
    },
    onError: (err: unknown) => {
      toast.error(extractApiError(err, "Failed to reject plan."));
    },
  });
}

export function useRetryAgentTask() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (taskId: string) => {
      const res = await api.agent.retry(taskId);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["agent"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      toast.success("Task re-analyzed and queued.");
    },
    onError: (err: unknown) => {
      toast.error(extractApiError(err, "Retry failed."));
    },
  });
}

export function useFixAgentTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (taskId: string) => {
      const res = await api.agent.fixProject(taskId);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["agent"] });
      toast.success("Safe project repair started.");
    },
    onError: (err: unknown) => {
      toast.error(extractApiError(err, "Failed to start repair."));
    },
  });
}

export function useFixAllProjects() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const res = await api.agent.fixAll();
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["agent"] });
      toast.success("Safe repair started for all eligible projects.");
    },
    onError: (err: unknown) => {
      toast.error(extractApiError(err, "Failed to start batch repair."));
    },
  });
}

export function useRollbackAgentTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (taskId: string) => {
      const res = await api.agent.rollback(taskId);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["agent"] });
      toast.success("AI repair changes rolled back.");
    },
    onError: (err: unknown) => {
      toast.error(extractApiError(err, "Rollback failed."));
    },
  });
}

export function useCancelAgentTask() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (taskId: string) => {
      const res = await api.agent.cancel(taskId);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["agent"] });
      toast.success("Task cancelled.");
    },
    onError: (err: unknown) => {
      toast.error(extractApiError(err, "Failed to cancel task."));
    },
  });
}

export function useRestoreAgentTask() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (taskId: string) => {
      const res = await api.agent.restore(taskId);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["agent"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      toast.success("Project restored to active queue.");
    },
    onError: (err: unknown) => {
      toast.error(extractApiError(err, "Failed to restore project."));
    },
  });
}

export function useSetEnvVars() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({ taskId, envVars }: { taskId: string; envVars: Record<string, string> }) => {
      const res = await api.agent.setEnvVars(taskId, envVars);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["agent"] });
      toast.success("Environment variables saved.");
    },
    onError: (err: unknown) => {
      toast.error(extractApiError(err, "Failed to save environment variables."));
    },
  });
}

export function useProjectAgentTask(projectId: string) {
  return useQuery<AgentTask | null>({
    queryKey: AGENT_KEYS.byProject(projectId),
    queryFn: async () => {
      const res = await api.agent.getTaskByProject(projectId);
      return res.data?.task ?? null;
    },
    enabled: !!projectId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "executing" || status === "approved" || status === "analyzing"
        ? 2000
        : 10000;
    },
  });
}

export function useOneClickAgent() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (payload: {
      project_id: string;
      mode: "full_pipeline" | "github_push" | "deploy_only";
    }) => {
      const res = await api.agent.oneClick(payload);
      return res.data;
    },
    onSuccess: (data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["agent"] });
      queryClient.invalidateQueries({ queryKey: AGENT_KEYS.byProject(variables.project_id) });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["project", variables.project_id] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["github-discoveries"] });
      toast.success(data?.message || "Automation started!");
    },
    onError: (err: unknown, variables) => {
      queryClient.invalidateQueries({ queryKey: ["agent"] });
      queryClient.invalidateQueries({ queryKey: AGENT_KEYS.byProject(variables.project_id) });
      toast.error(extractApiError(err, "Automation failed to start."));
    },
  });
}


