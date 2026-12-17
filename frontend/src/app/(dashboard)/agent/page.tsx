"use client";

import { Suspense } from "react";
import { AgentWorkspace } from "@/components/agent/AgentWorkspace";

export default function AgentPage() {
  return (
    <Suspense
      fallback={
        <div className="py-12 text-center text-sm text-muted-foreground">
          Loading AI Deployment Agent…
        </div>
      }
    >
      <AgentWorkspace />
    </Suspense>
  );
}
