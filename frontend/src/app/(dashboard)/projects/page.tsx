"use client";

import { useState } from "react";
import { ProjectsGrid } from "@/components/projects/ProjectsGrid";
import { QuickActionsBar } from "@/components/dashboard/QuickActionsBar";
import { ProjectListItem } from "@/types";

export default function AllProjectsPage() {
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
        showFilters
        defaultView="table"
        title="All Projects"
        description="Complete unified project inventory across local folders, GitHub, and hosting providers."
        selectedIds={selectedIds}
        onSelectedProjectsChange={(projs, ids) => {
          setSelectedIds(ids);
          setSelectedProjects(projs);
        }}
      />
    </div>
  );
}
