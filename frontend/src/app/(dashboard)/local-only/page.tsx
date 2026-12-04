"use client";

import { ProjectsGrid } from "@/components/projects/ProjectsGrid";
import { HardDrive, AlertTriangle } from "lucide-react";

export default function LocalOnlyPage() {
  return (
    <div className="space-y-6">
      <div>
        <div className="flex items-center gap-2 mb-1">
          <HardDrive className="w-5 h-5 text-amber-400" />
          <h2 className="text-xl font-bold text-zinc-100">Local Only</h2>
        </div>
        <p className="text-sm text-zinc-500">
          These projects exist only on your local machine. No GitHub repository has been detected.
        </p>
      </div>

      <div className="bg-amber-500/5 border border-amber-500/20 rounded-xl p-4 flex items-start gap-3">
        <AlertTriangle className="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5" />
        <div className="text-sm">
          <p className="text-amber-300 font-medium mb-1">These projects are only on your local machine.</p>
          <p className="text-zinc-500">
            To change this, push the project to GitHub. Once pushed, Project Command Center will
            automatically detect the repository on next sync.
          </p>
        </div>
      </div>

      <ProjectsGrid
        statusFilter="local_only"
      />
    </div>
  );
}
