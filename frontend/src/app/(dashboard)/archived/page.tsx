import { ProjectsGrid } from "@/components/projects/ProjectsGrid";

export default function ArchivedPage() {
  return (
    <ProjectsGrid
      statusFilter="archived"
      showFilters
      defaultView="table"
      title="Archived Projects"
      description="Projects you have archived. Restore any record back into active discovery anytime."
    />
  );
}
