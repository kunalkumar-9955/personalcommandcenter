import { ProjectsGrid } from "@/components/projects/ProjectsGrid";

export default function DeployedPage() {
  return (
    <ProjectsGrid
      statusFilter="github_deployed"
      title="GitHub + Deployed"
      description="Projects that have both a GitHub repository and an active deployment."
    />
  );
}
