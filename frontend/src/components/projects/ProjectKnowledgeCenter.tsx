"use client";

import { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  BookOpen,
  Boxes,
  Bug,
  FileClock,
  Flag,
  Layers3,
  RefreshCw,
  Rocket,
  Settings2,
  Sparkles,
  Wrench,
} from "lucide-react";
import { ProjectDetail } from "@/types";
import { Tabs, TabItem } from "@/components/ui/Tabs";
import { Button } from "@/components/ui/Button";
import {
  useRefreshProjectKnowledge,
  useUpdateProjectDocumentation,
} from "@/hooks/useProjects";
import { formatDateTime } from "@/lib/utils";

type KnowledgeTab =
  | "overview"
  | "problem"
  | "features"
  | "architecture"
  | "technologies"
  | "setup"
  | "history"
  | "status"
  | "roadmap"
  | "documentation";

const NOT_DOCUMENTED = "Not documented";

function textValue(value: unknown): string {
  if (value === undefined || value === null || value === "") return NOT_DOCUMENTED;
  if (typeof value === "string") return value;
  return String(value);
}

function arrayValues(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

function displayItem(item: unknown): string {
  if (typeof item === "string") return item;
  if (item && typeof item === "object") {
    const record = item as Record<string, unknown>;
    return String(record.description || record.name || record.title || record.message || "Documented item");
  }
  return String(item);
}

function Field({
  label,
  value,
  wide = false,
}: {
  label: string;
  value: unknown;
  wide?: boolean;
}) {
  return (
    <div className={wide ? "sm:col-span-2 lg:col-span-3" : ""}>
      <dt className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground mb-1">
        {label}
      </dt>
      <dd className="text-sm text-foreground break-words whitespace-pre-wrap">
        {textValue(value)}
      </dd>
    </div>
  );
}

function Section({
  title,
  icon,
  children,
}: {
  title: string;
  icon?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className="saas-card rounded-xl p-5 space-y-4">
      <h2 className="text-sm font-semibold text-foreground flex items-center gap-2">
        {icon}
        {title}
      </h2>
      {children}
    </section>
  );
}

export function ProjectKnowledgeCenter({ project }: { project: ProjectDetail }) {
  const [activeTab, setActiveTab] = useState<KnowledgeTab>("overview");
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const refresh = useRefreshProjectKnowledge();
  const update = useUpdateProjectDocumentation();

  const profile = useMemo(
    () => project.knowledge?.profile || {},
    [project.knowledge?.profile]
  );

  useEffect(() => {
    setEditing(false);
  }, [activeTab]);

  const tabItems: TabItem<KnowledgeTab>[] = [
    { id: "overview", label: "Overview", icon: <BookOpen className="w-3.5 h-3.5" /> },
    { id: "problem", label: "Problem & Solution", icon: <AlertCircle className="w-3.5 h-3.5" /> },
    { id: "features", label: "Features", icon: <Sparkles className="w-3.5 h-3.5" /> },
    { id: "architecture", label: "Architecture", icon: <Layers3 className="w-3.5 h-3.5" /> },
    { id: "technologies", label: "Technologies", icon: <Boxes className="w-3.5 h-3.5" /> },
    { id: "setup", label: "Setup & Usage", icon: <Wrench className="w-3.5 h-3.5" /> },
    { id: "history", label: "Development History", icon: <FileClock className="w-3.5 h-3.5" /> },
    { id: "status", label: "Current Status", icon: <Rocket className="w-3.5 h-3.5" /> },
    { id: "roadmap", label: "Roadmap", icon: <Flag className="w-3.5 h-3.5" /> },
    { id: "documentation", label: "Documentation", icon: <Settings2 className="w-3.5 h-3.5" /> },
  ];

  const overview = (profile.overview || {}) as Record<string, unknown>;
  const problem = (profile.problem_solution || {}) as Record<string, unknown>;
  const features = (profile.features || {}) as Record<string, unknown>;
  const architecture = (profile.architecture || {}) as Record<string, unknown>;
  const technologies = (profile.technologies || {}) as Record<string, unknown>;
  const setup = (profile.setup || {}) as Record<string, unknown>;
  const history = (profile.development_history || {}) as Record<string, unknown>;
  const status = (profile.current_status || {}) as Record<string, unknown>;
  const roadmap = (profile.roadmap || {}) as Record<string, unknown>;
  const documentation = (profile.documentation || {}) as Record<string, unknown>;

  const editableFields: Array<[string, string]> =
    activeTab === "problem"
      ? [
          ["problem_solution.why_created", "Why was this project created?"],
          ["problem_solution.real_world_problem", "Real-world problem"],
          ["problem_solution.affected_people", "Who faces this problem?"],
          ["problem_solution.importance", "Why is this problem important?"],
          ["problem_solution.existing_solution_limitations", "Existing solution limitations"],
          ["problem_solution.consequence_if_unsolved", "What happens if unsolved?"],
          ["problem_solution.proposed_solution", "Proposed solution"],
          ["problem_solution.how_it_solves_problem", "How it solves the problem"],
          ["problem_solution.how_system_works", "How the system works"],
          ["problem_solution.usefulness", "What makes it useful?"],
          ["problem_solution.advantages", "Main advantages"],
        ]
      : activeTab === "overview"
        ? [
            ["overview.project_name", "Project name"],
            ["overview.project_description", "Project description"],
            ["overview.development_stage", "Development stage"],
          ]
        : activeTab === "roadmap"
          ? [
              ["roadmap.next_steps", "Next development steps (one per line)"],
              ["roadmap.planned_improvements", "Planned improvements (one per line)"],
              ["roadmap.missing_features", "Missing features (one per line)"],
              ["roadmap.potential_integrations", "Potential integrations (one per line)"],
              ["roadmap.long_term_goals", "Long-term goals (one per line)"],
            ]
          : activeTab === "status"
            ? [["current_status.technical_debt", "Technical debt"]]
            : [];

  const beginEdit = () => {
    const next: Record<string, string> = {};
    editableFields.forEach(([path]) => {
      const sectionKey = path.split(".");
      let value: unknown = profile;
      sectionKey.forEach((key) => {
        value = value && typeof value === "object"
          ? (value as Record<string, unknown>)[key]
          : undefined;
      });
      if (Array.isArray(value)) next[path] = value.map(displayItem).join("\n");
      else next[path] = textValue(value) === NOT_DOCUMENTED ? "" : String(value);
    });
    setDraft(next);
    setEditing(true);
  };

  const saveEdit = () => {
    const updates: Record<string, unknown> = {};
    editableFields.forEach(([path]) => {
      const value = draft[path] ?? "";
      if (path.includes("next_steps") || path.includes("planned_improvements") ||
          path.includes("missing_features") || path.includes("potential_integrations") ||
          path.includes("long_term_goals")) {
        updates[path] = value.split("\n").map((item) => item.trim()).filter(Boolean);
      } else {
        updates[path] = value.trim() || NOT_DOCUMENTED;
      }
    });
    update.mutate({
      id: project.id,
      updates,
      changeSummary: `Updated ${activeTab} documentation manually`,
    }, {
      onSuccess: () => setEditing(false),
    });
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-foreground">Complete Project Knowledge</h2>
          <p className="text-xs text-muted-foreground mt-0.5">
            Technical facts are evidence-based. Motivation and solution fields require manual documentation.
          </p>
        </div>
        <Button
          size="sm"
          onClick={() => refresh.mutate(project.id)}
          loading={refresh.isPending}
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh Project Knowledge
        </Button>
      </div>

      {project.knowledge?.last_refreshed_at && (
        <div className="text-xs text-muted-foreground">
          Last refreshed {formatDateTime(project.knowledge.last_refreshed_at)}
        </div>
      )}

      <Tabs items={tabItems} value={activeTab} onChange={setActiveTab} />

      {editableFields.length > 0 && (
        <div className="flex justify-end">
          {editing ? (
            <div className="flex gap-2">
              <Button variant="ghost" size="sm" onClick={() => setEditing(false)}>Cancel</Button>
              <Button size="sm" loading={update.isPending} onClick={saveEdit}>Save Documentation</Button>
            </div>
          ) : (
            <Button variant="outline" size="sm" onClick={beginEdit}>Edit Documentation</Button>
          )}
        </div>
      )}

      {editing ? (
        <Section title="Manual Documentation" icon={<Settings2 className="w-4 h-4" />}>
          <div className="grid grid-cols-1 gap-4">
            {editableFields.map(([path, label]) => (
              <label key={path} className="space-y-1.5">
                <span className="text-xs font-medium text-foreground">{label}</span>
                <textarea
                  value={draft[path] ?? ""}
                  onChange={(event) => setDraft((current) => ({ ...current, [path]: event.target.value }))}
                  className="w-full min-h-24 rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground"
                  placeholder="Enter verified project information"
                />
              </label>
            ))}
          </div>
        </Section>
      ) : activeTab === "overview" ? (
        <Section title="Project Overview" icon={<BookOpen className="w-4 h-4" />}>
          <dl className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            <Field label="Project Name" value={overview.project_name} />
            <Field label="Project Description" value={overview.project_description} wide />
            <Field label="Project Category" value={overview.project_category} />
            <Field label="Project Type" value={overview.project_type} />
            <Field label="Project Status" value={overview.project_status} />
            <Field label="Technologies Used" value={arrayValues(overview.technologies).join(", ")} />
            <Field label="Development Stage" value={overview.development_stage} />
            <Field label="Creation Date" value={overview.creation_date} />
            <Field label="Last Updated" value={overview.last_updated} />
            <Field label="GitHub Repository" value={overview.github_repository} />
            <Field label="Deployment Provider" value={overview.deployment_provider} />
            <Field label="Live URL" value={overview.live_url} />
          </dl>
        </Section>
      ) : activeTab === "problem" ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Section title="Problem Statement" icon={<AlertCircle className="w-4 h-4" />}>
            <dl className="space-y-4">
              <Field label="Why was this project created?" value={problem.why_created} />
              <Field label="Real-world problem" value={problem.real_world_problem} />
              <Field label="Who faces this problem?" value={problem.affected_people} />
              <Field label="Why is this problem important?" value={problem.importance} />
              <Field label="Limitations of existing solutions" value={problem.existing_solution_limitations} />
              <Field label="If the problem remains unsolved" value={problem.consequence_if_unsolved} />
            </dl>
          </Section>
          <Section title="Proposed Solution" icon={<Sparkles className="w-4 h-4" />}>
            <dl className="space-y-4">
              <Field label="Proposed solution" value={problem.proposed_solution} />
              <Field label="How the project solves it" value={problem.how_it_solves_problem} />
              <Field label="How the complete system works" value={problem.how_system_works} />
              <Field label="What makes it useful" value={problem.usefulness} />
              <Field label="Main advantages" value={problem.advantages} />
            </dl>
          </Section>
        </div>
      ) : activeTab === "features" ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {[
            ["Implemented", "implemented", "emerald"],
            ["Pending", "pending", "amber"],
            ["Planned", "planned", "blue"],
            ["Partially Implemented", "partially_implemented", "violet"],
          ].map(([title, key, color]) => (
            <Section key={key} title={`${title} Features`}>
              {arrayValues(features[key]).length ? (
                <ul className="space-y-2">
                  {arrayValues(features[key]).map((item, index) => (
                    <li key={index} className="rounded-lg border border-border p-3 text-sm text-foreground">
                      <span className={`mr-2 inline-block h-2 w-2 rounded-full bg-${color}-500`} />
                      {displayItem(item)}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">{NOT_DOCUMENTED}</p>
              )}
            </Section>
          ))}
        </div>
      ) : activeTab === "architecture" ? (
        <Section title="Technical Architecture" icon={<Layers3 className="w-4 h-4" />}>
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Field label="Frontend Technology" value={architecture.frontend} />
            <Field label="Backend Technology" value={architecture.backend} />
            <Field label="Database" value={architecture.database} />
            <Field label="APIs" value={arrayValues(architecture.apis).join(", ") || NOT_DOCUMENTED} />
            <Field label="AI / ML Models" value={arrayValues(architecture.ai_ml_models).join(", ") || NOT_DOCUMENTED} />
            <Field label="Libraries and Frameworks" value={arrayValues(architecture.libraries_frameworks).join(", ") || NOT_DOCUMENTED} />
            <Field label="Authentication" value={architecture.authentication} />
            <Field label="Third-party Integrations" value={arrayValues(architecture.third_party_integrations).join(", ") || NOT_DOCUMENTED} />
            <Field label="System Architecture" value={architecture.system_architecture} wide />
            <Field label="Data Flow" value={architecture.data_flow} wide />
          </dl>
        </Section>
      ) : activeTab === "technologies" ? (
        <Section title="Technology Inventory" icon={<Boxes className="w-4 h-4" />}>
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Field label="Languages" value={arrayValues(technologies.languages).join(", ") || NOT_DOCUMENTED} />
            <Field label="Frameworks" value={arrayValues(technologies.frameworks).join(", ") || NOT_DOCUMENTED} />
            <Field label="Libraries" value={arrayValues(technologies.libraries).join(", ") || NOT_DOCUMENTED} />
            <Field label="Tools" value={arrayValues(technologies.tools).join(", ") || NOT_DOCUMENTED} />
            <Field label="Databases" value={arrayValues(technologies.databases).join(", ") || NOT_DOCUMENTED} />
          </dl>
        </Section>
      ) : activeTab === "setup" ? (
        <Section title="Setup & Usage" icon={<Wrench className="w-4 h-4" />}>
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Field label="Setup Instructions" value={setup.setup_instructions} wide />
            <Field label="Installation Commands" value={arrayValues(setup.installation_commands).join("\n") || NOT_DOCUMENTED} />
            <Field label="Environment Variable Names" value={arrayValues(setup.environment_variable_names).join(", ") || NOT_DOCUMENTED} />
            <Field label="Start Frontend" value={setup.frontend_start_command} />
            <Field label="Start Backend" value={setup.backend_start_command} />
            <Field label="Database Setup" value={setup.database_setup} />
            <Field label="API Documentation" value={setup.api_documentation} />
            <Field label="Development URLs" value={arrayValues(setup.development_urls).join(", ") || NOT_DOCUMENTED} />
          </dl>
        </Section>
      ) : activeTab === "history" ? (
        <Section title="Development History" icon={<FileClock className="w-4 h-4" />}>
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Field label="Project Creation Date" value={history.creation_date} />
            <Field label="Current Development Progress" value={history.current_progress} />
            <Field label="Major Milestones" value={arrayValues(history.milestones).map(displayItem).join("\n") || NOT_DOCUMENTED} wide />
            <Field label="Features Implemented" value={arrayValues(history.features_implemented).map(displayItem).join("\n") || NOT_DOCUMENTED} />
            <Field label="Important Architectural Decisions" value={arrayValues(history.architectural_decisions).map(displayItem).join("\n") || NOT_DOCUMENTED} />
            <Field label="Bugs Fixed" value={arrayValues(history.bugs_fixed).map(displayItem).join("\n") || NOT_DOCUMENTED} />
            <Field label="Important Changes" value={arrayValues(history.important_changes).map(displayItem).join("\n") || NOT_DOCUMENTED} />
          </dl>
        </Section>
      ) : activeTab === "status" ? (
        <Section title="Current Project Status" icon={<Bug className="w-4 h-4" />}>
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Field label="Working Features" value={arrayValues(status.working_features).map(displayItem).join(", ") || NOT_DOCUMENTED} />
            <Field label="Broken Features" value={arrayValues(status.broken_features).map(displayItem).join(", ") || NOT_DOCUMENTED} />
            <Field label="Known Issues" value={arrayValues(status.known_issues).map(displayItem).join("\n") || NOT_DOCUMENTED} />
            <Field label="Pending Tasks" value={arrayValues(status.pending_tasks).map(displayItem).join("\n") || NOT_DOCUMENTED} />
            <Field label="Technical Debt" value={status.technical_debt} />
            <Field label="Deployment Status" value={status.deployment_status} />
            <Field label="Last Successful Build" value={status.last_successful_build} />
            <Field label="Last Successful Test" value={status.last_successful_test} />
            <Field label="Last Successful Deployment" value={status.last_successful_deployment} />
            <Field label="Verification" value={status.verification} wide />
          </dl>
        </Section>
      ) : activeTab === "roadmap" ? (
        <Section title="Future Roadmap" icon={<Flag className="w-4 h-4" />}>
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Field label="Next Development Steps" value={arrayValues(roadmap.next_steps).join("\n") || NOT_DOCUMENTED} />
            <Field label="Planned Improvements" value={arrayValues(roadmap.planned_improvements).join("\n") || NOT_DOCUMENTED} />
            <Field label="Missing Features" value={arrayValues(roadmap.missing_features).join("\n") || NOT_DOCUMENTED} />
            <Field label="Potential Integrations" value={arrayValues(roadmap.potential_integrations).join("\n") || NOT_DOCUMENTED} />
            <Field label="Long-term Goals" value={arrayValues(roadmap.long_term_goals).join("\n") || NOT_DOCUMENTED} />
          </dl>
        </Section>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <Section title="Documentation Sources" icon={<BookOpen className="w-4 h-4" />}>
            {arrayValues(documentation.sources).length ? (
              <ul className="space-y-2 text-sm text-foreground">
                {arrayValues(documentation.sources).map((source, index) => (
                  <li key={index} className="rounded-md bg-secondary px-3 py-2">{textValue(source)}</li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">{NOT_DOCUMENTED}</p>
            )}
          </Section>
          <Section title="Manual Notes">
            <p className="text-sm text-foreground whitespace-pre-wrap">
              {textValue(documentation.manual_notes)}
            </p>
          </Section>
          <Section title="Version History" icon={<FileClock className="w-4 h-4" />}>
            {project.documentation_versions?.length ? (
              <div className="space-y-2">
                {project.documentation_versions.slice(0, 10).map((version) => (
                  <div key={version.id} className="rounded-md border border-border p-2">
                    <div className="text-xs font-semibold text-foreground">Version {version.version}</div>
                    <div className="text-xs text-muted-foreground">
                      {version.change_summary} · {formatDateTime(version.created_at)}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">{NOT_DOCUMENTED}</p>
            )}
          </Section>
        </div>
      )}
    </div>
  );
}
