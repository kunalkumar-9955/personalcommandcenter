"use client";

import { Suspense } from "react";
import { AgentWorkspace } from "@/components/agent/AgentWorkspace";

export default function DeploymentQueuePage() {
  return (
    <Suspense
      fallback={
        <div className="py-12 text-center text-sm text-muted-foreground">
          Loading Deployment Queue…
        </div>
      }
    >
      <AgentWorkspace
        title="Deployment Queue"
        subtitle="Active, pending-approval, blocked, and failed deployment plans awaiting your action."
        initialFilter="queue"
      />
    </Suspense>
  );
}
