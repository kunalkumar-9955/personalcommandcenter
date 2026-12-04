import { ProjectsGrid } from "@/components/projects/ProjectsGrid";

export default function ArchivedPage() {
  return (
    <ProjectsGrid
      statusFilter="archived"
      title="Archived Projects"
      description="Projects you've archived. They can be restored at any time."
    />
  );
}
