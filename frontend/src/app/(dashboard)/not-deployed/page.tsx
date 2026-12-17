"use client";

import { useState } from "react";
import { ProjectsGrid } from "@/components/projects/ProjectsGrid";
import { QuickActionsBar } from "@/components/dashboard/QuickActionsBar";
import { ProjectListItem } from "@/types";

export default function NotDeployedPage() {
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [selectedProjects, setSelectedProjects] = useState<ProjectListItem[]>([]);

  return (
    <div className="space-y-6">
      <QuickActionsBar
        selectedProjects={selectedProjects}
        onClearSelection={() => {
          setSelectedIds(new Set());
          setSelectedProjects([]);
        }}
      />
      <ProjectsGrid
        statusFilter="not_deployed"
        showFilters
        defaultView="table"
        title="Not Deployed"
        description="Local-only and GitHub-only projects that have not yet been deployed to a hosting provider."
        selectedIds={selectedIds}
        onSelectedProjectsChange={(projs, ids) => {
          setSelectedIds(ids);
          setSelectedProjects(projs);
        }}
      />
    </div>
  );
}
