import { ProjectsGrid } from "@/components/projects/ProjectsGrid";

export default function DeployedPage() {
  return (
    <ProjectsGrid
      statusFilter="deployed"
      showFilters
      defaultView="table"
      title="Deployed Projects"
      description="All projects with active or partial deployments across Vercel, Render, and Netlify."
    />
  );
}
