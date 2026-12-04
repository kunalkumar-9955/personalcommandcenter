import { ProjectsGrid } from "@/components/projects/ProjectsGrid";

export default function GitHubOnlyPage() {
  return (
    <ProjectsGrid
      statusFilter="github_only"
      title="GitHub Only"
      description="Projects pushed to GitHub but not yet deployed to any platform."
    />
  );
}
