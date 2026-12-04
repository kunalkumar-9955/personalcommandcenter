import { useEffect, useCallback } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { getDashboardWebSocket } from "@/lib/websocket";
import { WSMessage, DashboardStats, ProjectListItem } from "@/types";

export function useDashboardWebSocket() {
  const queryClient = useQueryClient();

  const handleMessage = useCallback(
    (message: WSMessage) => {
      switch (message.type) {
        case "stats_updated":
          // Update stats cache in place without refetch
          if (message.stats) {
            queryClient.setQueryData<DashboardStats>(
              ["dashboard-stats"],
              message.stats
            );
          }
          break;

        case "project_updated":
          if (message.project) {
            // Update the project in the list cache
            queryClient.setQueriesData<{ results: ProjectListItem[] }>(
              { queryKey: ["projects"] },
              (old) => {
                if (!old) return old;
                return {
                  ...old,
                  results: old.results.map((p) =>
                    p.id === message.project!.id ? message.project! : p
                  ),
                };
              }
            );
            // Invalidate individual project cache
            queryClient.invalidateQueries({
              queryKey: ["project", message.project.id],
            });
          }
          break;

        case "sync_event":
          // Invalidate sync events to show new activity
          queryClient.invalidateQueries({ queryKey: ["sync-events"] });
          queryClient.invalidateQueries({ queryKey: ["sync-status"] });
          break;
      }
    },
    [queryClient]
  );

  useEffect(() => {
    const ws = getDashboardWebSocket();
    ws.connect();
    const removeHandler = ws.addHandler(handleMessage);

    return () => {
      removeHandler();
    };
  }, [handleMessage]);
}
