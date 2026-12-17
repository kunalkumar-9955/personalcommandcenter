"use client";

import { ProjectsGrid } from "@/components/projects/ProjectsGrid";
import { HardDrive, AlertTriangle } from "lucide-react";

export default function LocalOnlyPage() {
  return (
    <div className="space-y-6">
      <div>
        <div className="flex items-center gap-2 mb-1">
          <HardDrive className="w-5 h-5 text-amber-500" />
          <h1 className="text-xl sm:text-2xl font-semibold text-foreground tracking-tight">
            Local Projects
          </h1>
        </div>
        <p className="text-xs sm:text-sm text-muted-foreground">
          Projects discovered on your Desktop or E:\ drive with no verified GitHub repository linked yet.
        </p>
      </div>

      <div className="rounded-xl border border-amber-500/25 bg-amber-500/10 p-4 flex items-start gap-3">
        <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400 flex-shrink-0 mt-0.5" />
        <div className="text-xs sm:text-sm">
          <p className="text-amber-800 dark:text-amber-300 font-medium mb-0.5">
            Local-only workspace detected
          </p>
          <p className="text-muted-foreground">
            Use the Push action on any row to initialize a remote GitHub repository or let the AI Agent link an existing repo.
          </p>
        </div>
      </div>

      <ProjectsGrid statusFilter="local_only" showFilters defaultView="table" />
    </div>
  );
}
