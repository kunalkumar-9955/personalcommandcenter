"use client";

import { useState } from "react";
import {
  X,
  Github,
  Rocket,
  Shield,
  ShieldAlert,
  GitBranch,
  Code2,
  ExternalLink,
  ChevronDown,
  ChevronRight,
  AlertTriangle,
  CheckCircle2,
  Info,
  Lock,
  Database,
  Layers,
  Key,
  ArrowRight,
  Server,
  Globe,
  Save,
  Check,
  ListChecks,
  MinusCircle,
  Clock,
  Loader2,
  XCircle,
  AlertCircle,
} from "lucide-react";
import {
  AgentTask,
  SecretFinding,
  EnvVarItem,
  EnvVarCategory,
  ChecklistItemStatus,
} from "@/types";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/utils";
import { useSetEnvVars } from "@/hooks/useAgent";

interface PlanReviewModalProps {
  task: AgentTask;
  onApprove: () => void;
  onReject: (reason?: string) => void;
  onClose: () => void;
  isApproving?: boolean;
  isRejecting?: boolean;
}

function SectionHeader({
  icon,
  title,
  children,
}: {
  icon: React.ReactNode;
  title: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between mb-3">
      <div className="flex items-center gap-2 text-sm font-semibold text-zinc-200">
        {icon}
        {title}
      </div>
      {children}
    </div>
  );
}

function InfoRow({
  label,
  value,
  mono,
}: {
  label: string;
  value: string | undefined | null;
  mono?: boolean;
}) {
  if (!value) return null;
  return (
    <div className="flex items-start justify-between gap-4 py-1.5 border-b border-zinc-800/60 last:border-0">
      <span className="text-xs text-zinc-500 flex-shrink-0 w-36">{label}</span>
      <span
        className={cn(
          "text-xs text-zinc-300 text-right break-all",
          mono && "font-mono"
        )}
      >
        {value}
      </span>
    </div>
  );
}

function SecretFindingRow({ finding }: { finding: SecretFinding }) {
  return (
    <div
      className={cn(
        "rounded-lg p-3 border",
        finding.severity === "critical"
          ? "bg-red-950/40 border-red-800/60"
          : "bg-amber-950/30 border-amber-800/40"
      )}
    >
      <div className="flex items-center gap-2 mb-1">
        <ShieldAlert
          className={cn(
            "w-3.5 h-3.5",
            finding.severity === "critical"
              ? "text-red-400"
              : "text-amber-400"
          )}
        />
        <span
          className={cn(
            "text-xs font-mono font-semibold",
            finding.severity === "critical"
              ? "text-red-300"
              : "text-amber-300"
          )}
        >
          {finding.file}
        </span>
        <span
          className={cn(
            "ml-auto text-xs px-1.5 py-0.5 rounded-full",
            finding.severity === "critical"
              ? "bg-red-900/60 text-red-400"
              : "bg-amber-900/40 text-amber-400"
          )}
        >
          {finding.severity}
        </span>
      </div>
      <p className="text-xs text-zinc-400 mb-0.5">{finding.message}</p>
      <p className="text-xs text-zinc-500 italic">{finding.recommendation}</p>
    </div>
  );
}

// ─── Env Var Category Badges ──────────────────────────────────────────────────

const ENV_CATEGORY_CFG: Record<
  EnvVarCategory,
  { label: string; bg: string; text: string }
> = {
  frontend_public: {
    label: "Frontend Public",
    bg: "bg-blue-900/40 border-blue-700/50",
    text: "text-blue-300",
  },
  backend_secret: {
    label: "Backend Secret",
    bg: "bg-purple-900/40 border-purple-700/50",
    text: "text-purple-300",
  },
  database: {
    label: "Database",
    bg: "bg-emerald-900/40 border-emerald-700/50",
    text: "text-emerald-300",
  },
  third_party_api: {
    label: "3rd-Party API",
    bg: "bg-amber-900/40 border-amber-700/50",
    text: "text-amber-300",
  },
  auth: {
    label: "Auth Secret",
    bg: "bg-rose-900/40 border-rose-700/50",
    text: "text-rose-300",
  },
  deployment: {
    label: "Config",
    bg: "bg-zinc-800 border-zinc-700",
    text: "text-zinc-300",
  },
};

// ─── Checklist Configuration ──────────────────────────────────────────────────

const CHECKLIST_KEYS: Array<{ key: string; num: number; defaultTitle: string }> = [
  { key: "project_architecture", num: 1, defaultTitle: "Project architecture detected" },
  { key: "github_repository", num: 2, defaultTitle: "GitHub repository created / mapped" },
  { key: "code_pushed", num: 3, defaultTitle: "Code safely pushed to GitHub" },
  { key: "database_connected", num: 4, defaultTitle: "Database identified and connected" },
  { key: "env_vars_configured", num: 5, defaultTitle: "Environment variables configured" },
  { key: "backend_deployed", num: 6, defaultTitle: "Backend deployed and verified" },
  { key: "frontend_backend_connected", num: 7, defaultTitle: "Frontend connected to backend" },
  { key: "frontend_deployed", num: 8, defaultTitle: "Frontend deployed and verified" },
  { key: "live_app_tested", num: 9, defaultTitle: "Live application tested" },
];

const CHECKLIST_STATUS_CFG: Record<
  ChecklistItemStatus,
  { label: string; bg: string; text: string; icon: React.ElementType }
> = {
  passed: { label: "PASSED", bg: "bg-emerald-950/40 border-emerald-700/50", text: "text-emerald-400", icon: CheckCircle2 },
  running: { label: "RUNNING", bg: "bg-amber-950/40 border-amber-700/50", text: "text-amber-400", icon: Loader2 },
  pending: { label: "PENDING", bg: "bg-zinc-900 border-zinc-800", text: "text-zinc-500", icon: Clock },
  waiting_approval: { label: "WAITING FOR APPROVAL", bg: "bg-indigo-950/40 border-indigo-700/50", text: "text-indigo-400", icon: AlertCircle },
  blocked: { label: "BLOCKED", bg: "bg-red-950/40 border-red-700/50", text: "text-red-400", icon: ShieldAlert },
  failed: { label: "FAILED", bg: "bg-red-950/40 border-red-700/50", text: "text-red-400", icon: XCircle },
  not_required: { label: "NOT REQUIRED", bg: "bg-zinc-900/60 border-zinc-800/60", text: "text-zinc-500", icon: MinusCircle },
};

export function PlanReviewModal({
  task,
  onApprove,
  onReject,
  onClose,
  isApproving,
  isRejecting,
}: PlanReviewModalProps) {
  const [rejectReason, setRejectReason] = useState("");
  const [showRejectInput, setShowRejectInput] = useState(false);
  const [checklistSection, setChecklistSection] = useState(true);
  const [archSection, setArchSection] = useState(true);
  const [multiServiceSection, setMultiServiceSection] = useState(true);
  const [databaseSection, setDatabaseSection] = useState(true);
  const [envSection, setEnvSection] = useState(true);
  const [gitSection, setGitSection] = useState(true);
  const [deploySection, setDeploySection] = useState(true);

  // Environment variables inline editing state
  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [editingVal, setEditingVal] = useState("");
  const setEnvVarsMutation = useSetEnvVars();

  const arch = task.project_architecture;
  const git = task.git_plan;
  const deploy = task.deployment_plan;
  const checklist = task.checklist || {};
  const deployStatus = task.deployment_status;

  const isMultiService = Boolean(
    arch?.is_multi_service || deploy?.is_multi_service
  );
  const dbDetails = arch?.database_details;
  const envInventory = arch?.env_inventory || [];

  const secrets = git?.secrets_detected ?? [];
  const hasCritical = secrets.some((s) => s.severity === "critical");
  const isBlocked = task.status === "blocked";

  const providerColors: Record<string, string> = {
    vercel: "text-white",
    render: "text-green-400",
    netlify: "text-teal-400",
    none: "text-zinc-500",
  };

  const handleSaveEnvVar = async (key: string) => {
    if (!editingVal.trim()) return;
    await setEnvVarsMutation.mutateAsync({
      taskId: task.id,
      envVars: { [key]: editingVal.trim() },
    });
    setEditingKey(null);
    setEditingVal("");
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm">
      <div className="bg-zinc-950 border border-zinc-800 rounded-2xl w-full max-w-3xl max-h-[92vh] flex flex-col shadow-2xl">
        {/* Header */}
        <div className="flex items-start justify-between p-5 border-b border-zinc-800 flex-shrink-0">
          <div>
            <div className="flex items-center gap-2 mb-1 flex-wrap">
              {isBlocked ? (
                <ShieldAlert className="w-5 h-5 text-red-400" />
              ) : (
                <Shield className="w-5 h-5 text-indigo-400" />
              )}
              <h2 className="text-base font-bold text-zinc-100">
                Phase 2 Deployment Plan
              </h2>
              {isMultiService && (
                <span className="text-xs px-2 py-0.5 rounded-full bg-indigo-900/50 text-indigo-300 border border-indigo-700/60 font-medium">
                  Multi-Service
                </span>
              )}
              {deployStatus === "fully_deployed" && (
                <span className="text-xs px-2 py-0.5 rounded-full bg-emerald-900/50 text-emerald-300 border border-emerald-700/60 font-semibold">
                  FULLY DEPLOYED
                </span>
              )}
              {deployStatus === "partially_deployed" && (
                <span className="text-xs px-2 py-0.5 rounded-full bg-amber-900/50 text-amber-300 border border-amber-700/60 font-semibold">
                  PARTIALLY DEPLOYED
                </span>
              )}
            </div>
            <p className="text-sm text-zinc-500">{task.project_name}</p>
          </div>
          <button
            onClick={onClose}
            className="text-zinc-500 hover:text-zinc-300 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Scrollable body */}
        <div className="overflow-y-auto flex-1 p-5 space-y-5">
          {/* Blocked banner */}
          {isBlocked && (
            <div className="rounded-xl bg-red-950/50 border border-red-800 p-4">
              <div className="flex items-center gap-2 mb-2">
                <AlertTriangle className="w-4 h-4 text-red-400" />
                <span className="text-sm font-semibold text-red-300">
                  Blocked — Critical Secrets Detected
                </span>
              </div>
              <p className="text-xs text-red-400">
                This project has exposed secrets in Git. Automated push and
                deployment are blocked until sensitive files are removed from Git
                tracking.
              </p>
            </div>
          )}

          {/* 9-Point Deployment Checklist Card */}
          <div className="bg-zinc-900 rounded-xl border border-zinc-800 overflow-hidden">
            <button
              onClick={() => setChecklistSection((v) => !v)}
              className="w-full flex items-center justify-between px-4 py-3 hover:bg-zinc-800/60 transition-colors"
            >
              <SectionHeader
                icon={<ListChecks className="w-4 h-4 text-indigo-400" />}
                title="9-Point Automated Deployment Checklist"
              />
              {checklistSection ? (
                <ChevronDown className="w-4 h-4 text-zinc-500" />
              ) : (
                <ChevronRight className="w-4 h-4 text-zinc-500" />
              )}
            </button>
            {checklistSection && (
              <div className="px-4 pb-4 space-y-2">
                <p className="text-xs text-zinc-400 mb-2">
                  A project is marked <span className="font-semibold text-emerald-400">FULLY DEPLOYED</span> only when every applicable checkpoint passes verification.
                </p>
                <div className="space-y-1.5">
                  {CHECKLIST_KEYS.map(({ key, num, defaultTitle }) => {
                    const item = checklist[key];
                    const itemStatus: ChecklistItemStatus = (item?.status as ChecklistItemStatus) || "pending";
                    const cfg = CHECKLIST_STATUS_CFG[itemStatus] || CHECKLIST_STATUS_CFG.pending;
                    const Icon = cfg.icon;
                    return (
                      <div
                        key={key}
                        className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-2.5 rounded-lg bg-zinc-950 border border-zinc-800/80"
                      >
                        <div className="flex items-start gap-2.5 min-w-0">
                          <span className="text-xs font-mono text-zinc-500 mt-0.5">
                            {num}.
                          </span>
                          <div>
                            <div className="text-xs font-semibold text-zinc-200">
                              {item?.title || defaultTitle}
                            </div>
                            {item?.message && (
                              <div className="text-[11px] text-zinc-400 truncate max-w-md">
                                {item.message}
                              </div>
                            )}
                          </div>
                        </div>

                        <div className="flex items-center gap-1.5 flex-shrink-0 self-end sm:self-center">
                          <span
                            className={cn(
                              "inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded border font-medium",
                              cfg.bg,
                              cfg.text
                            )}
                          >
                            <Icon
                              className={cn(
                                "w-3 h-3",
                                itemStatus === "running" && "animate-spin"
                              )}
                            />
                            {cfg.label}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>

          {/* Multi-Service Pipeline Flow (if applicable) */}
          {isMultiService && (
            <div className="bg-zinc-900 rounded-xl border border-zinc-800 overflow-hidden">
              <button
                onClick={() => setMultiServiceSection((v) => !v)}
                className="w-full flex items-center justify-between px-4 py-3 hover:bg-zinc-800/60 transition-colors"
              >
                <SectionHeader
                  icon={<Layers className="w-4 h-4 text-indigo-400" />}
                  title="Full-Stack Deployment Pipeline"
                />
                {multiServiceSection ? (
                  <ChevronDown className="w-4 h-4 text-zinc-500" />
                ) : (
                  <ChevronRight className="w-4 h-4 text-zinc-500" />
                )}
              </button>
              {multiServiceSection && (
                <div className="px-4 pb-4 space-y-3">
                  <p className="text-xs text-zinc-400">
                    Dependency-aware orchestration sequence:
                  </p>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
                    <div className="rounded-lg bg-zinc-950 border border-zinc-800 p-3 space-y-1">
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-400">
                        <Database className="w-3.5 h-3.5" />
                        <span>1. Database</span>
                      </div>
                      <p className="text-[11px] text-zinc-400">
                        {dbDetails?.technology || "Managed DB"} connectivity check &amp; migrations.
                      </p>
                    </div>

                    <div className="rounded-lg bg-zinc-950 border border-zinc-800 p-3 space-y-1">
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-green-400">
                        <Server className="w-3.5 h-3.5" />
                        <span>2. Backend Service</span>
                      </div>
                      <p className="text-[11px] text-zinc-400">
                        Render Web Service ({arch?.backend_service?.framework || "Backend"}), secrets synced &amp; health probe.
                      </p>
                    </div>

                    <div className="rounded-lg bg-zinc-950 border border-zinc-800 p-3 space-y-1">
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-blue-400">
                        <Globe className="w-3.5 h-3.5" />
                        <span>3. Frontend Service</span>
                      </div>
                      <p className="text-[11px] text-zinc-400">
                        Vercel ({arch?.frontend_service?.framework || "Frontend"}) with live API URL &amp; CORS configured.
                      </p>
                    </div>
                  </div>

                  {deploy?.connection_binding && (
                    <div className="rounded-lg bg-zinc-950/80 border border-zinc-800 p-3 text-xs text-zinc-300 flex items-center gap-2">
                      <ArrowRight className="w-3.5 h-3.5 text-indigo-400 flex-shrink-0" />
                      <span>
                        <span className="font-semibold text-zinc-100">
                          Cross-Binding:
                        </span>{" "}
                        Inject backend live URL into{" "}
                        <code className="text-indigo-300 font-mono">
                          {deploy.connection_binding.frontend_api_key_name}
                        </code>{" "}
                        and frontend origin into{" "}
                        <code className="text-emerald-300 font-mono">
                          {deploy.connection_binding.backend_cors_key_name}
                        </code>
                        .
                      </span>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Database & Persistence Card */}
          {dbDetails && dbDetails.has_database && (
            <div className="bg-zinc-900 rounded-xl border border-zinc-800 overflow-hidden">
              <button
                onClick={() => setDatabaseSection((v) => !v)}
                className="w-full flex items-center justify-between px-4 py-3 hover:bg-zinc-800/60 transition-colors"
              >
                <SectionHeader
                  icon={<Database className="w-4 h-4 text-emerald-400" />}
                  title="Database &amp; Persistence"
                />
                {databaseSection ? (
                  <ChevronDown className="w-4 h-4 text-zinc-500" />
                ) : (
                  <ChevronRight className="w-4 h-4 text-zinc-500" />
                )}
              </button>
              {databaseSection && (
                <div className="px-4 pb-4 space-y-2">
                  <div className="space-y-0.5">
                    <InfoRow label="Engine" value={dbDetails.technology} />
                    <InfoRow
                      label="Client Library"
                      value={dbDetails.client_library}
                      mono
                    />
                    <InfoRow
                      label="Connection Mode"
                      value={dbDetails.connection_type}
                    />
                    {dbDetails.migration_engine && (
                      <InfoRow
                        label="Migration Engine"
                        value={dbDetails.migration_engine}
                        mono
                      />
                    )}
                    {dbDetails.migration_files_count > 0 && (
                      <InfoRow
                        label="Migration Files"
                        value={String(dbDetails.migration_files_count)}
                      />
                    )}
                  </div>

                  {dbDetails.is_ephemeral_warning && (
                    <div className="rounded-lg bg-amber-950/40 border border-amber-800/60 p-3 mt-2">
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-300 mb-1">
                        <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />
                        <span>Ephemeral Filesystem Warning</span>
                      </div>
                      <p className="text-xs text-amber-200/80">
                        {dbDetails.recommendation ||
                          "SQLite database file is stored on an ephemeral container. Data will be reset on restarts. We recommend connecting to managed PostgreSQL or Supabase."}
                      </p>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Environment Variable Inventory & Management */}
          {envInventory.length > 0 && (
            <div className="bg-zinc-900 rounded-xl border border-zinc-800 overflow-hidden">
              <button
                onClick={() => setEnvSection((v) => !v)}
                className="w-full flex items-center justify-between px-4 py-3 hover:bg-zinc-800/60 transition-colors"
              >
                <SectionHeader
                  icon={<Key className="w-4 h-4 text-amber-400" />}
                  title={`Environment Variables (${envInventory.length})`}
                />
                {envSection ? (
                  <ChevronDown className="w-4 h-4 text-zinc-500" />
                ) : (
                  <ChevronRight className="w-4 h-4 text-zinc-500" />
                )}
              </button>
              {envSection && (
                <div className="px-4 pb-4 space-y-3">
                  <p className="text-xs text-zinc-400">
                    Classified inventory securely injected into provider APIs
                    during deployment. Secrets are never logged or committed to
                    git.
                  </p>
                  <div className="space-y-1.5">
                    {envInventory.map((item: EnvVarItem) => {
                      const badge =
                        ENV_CATEGORY_CFG[item.category] ||
                        ENV_CATEGORY_CFG.deployment;
                      const isEditing = editingKey === item.key;
                      return (
                        <div
                          key={item.key}
                          className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-2 rounded-lg bg-zinc-950 border border-zinc-800/80 text-xs"
                        >
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="font-mono text-zinc-200 font-semibold">
                              {item.key}
                            </span>
                            <span
                              className={cn(
                                "text-[10px] px-1.5 py-0.5 rounded border",
                                badge.bg,
                                badge.text
                              )}
                            >
                              {badge.label}
                            </span>
                            <span className="text-[10px] px-1 py-0.2 rounded bg-zinc-800 text-zinc-400 uppercase">
                              {item.target_service}
                            </span>
                          </div>

                          <div className="flex items-center gap-2">
                            {isEditing ? (
                              <div className="flex items-center gap-1.5">
                                <input
                                  type="text"
                                  value={editingVal}
                                  onChange={(e) => setEditingVal(e.target.value)}
                                  placeholder="Enter value..."
                                  className="bg-zinc-900 border border-zinc-700 text-zinc-100 px-2 py-1 rounded text-xs focus:outline-none focus:border-indigo-500"
                                />
                                <Button
                                  variant="default"
                                  size="sm"
                                  loading={setEnvVarsMutation.isPending}
                                  onClick={() => handleSaveEnvVar(item.key)}
                                  className="h-6 px-2 text-xs"
                                >
                                  <Save className="w-3 h-3" />
                                </Button>
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={() => {
                                    setEditingKey(null);
                                    setEditingVal("");
                                  }}
                                  className="h-6 px-1.5 text-xs text-zinc-400"
                                >
                                  <X className="w-3 h-3" />
                                </Button>
                              </div>
                            ) : (
                              <>
                                {item.has_local_value ? (
                                  <span className="font-mono text-zinc-400 bg-zinc-900 px-2 py-0.5 rounded border border-zinc-800 flex items-center gap-1">
                                    <Check className="w-3 h-3 text-emerald-400" />
                                    {item.masked_value || "***"}
                                  </span>
                                ) : (
                                  <span className="text-amber-400/90 bg-amber-950/40 px-2 py-0.5 rounded border border-amber-800/40">
                                    Missing
                                  </span>
                                )}
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={() => {
                                    setEditingKey(item.key);
                                    setEditingVal("");
                                  }}
                                  className="h-6 px-1.5 text-[11px] text-zinc-400 hover:text-zinc-200"
                                >
                                  Edit
                                </Button>
                              </>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Architecture */}
          {arch && (
            <div className="bg-zinc-900 rounded-xl border border-zinc-800 overflow-hidden">
              <button
                onClick={() => setArchSection((v) => !v)}
                className="w-full flex items-center justify-between px-4 py-3 hover:bg-zinc-800/60 transition-colors"
              >
                <SectionHeader
                  icon={<Code2 className="w-4 h-4 text-indigo-400" />}
                  title="Project Architecture"
                />
                {archSection ? (
                  <ChevronDown className="w-4 h-4 text-zinc-500" />
                ) : (
                  <ChevronRight className="w-4 h-4 text-zinc-500" />
                )}
              </button>
              {archSection && (
                <div className="px-4 pb-4 space-y-0.5">
                  <InfoRow label="Framework" value={arch.framework} />
                  <InfoRow label="Project Type" value={arch.project_type} />
                  <InfoRow
                    label="Languages"
                    value={arch.detected_languages.join(", ")}
                  />
                  {arch.auth_mechanism?.primary && (
                    <InfoRow
                      label="Authentication"
                      value={arch.auth_mechanism.primary}
                    />
                  )}
                  {arch.api_architecture?.style && (
                    <InfoRow
                      label="API Style"
                      value={arch.api_architecture.style}
                    />
                  )}
                  <InfoRow label="Build Command" value={arch.build_command} mono />
                  <InfoRow label="Start Command" value={arch.start_command} mono />
                  <InfoRow
                    label="Output Directory"
                    value={arch.output_directory}
                    mono
                  />
                  <InfoRow
                    label="Web Deployable"
                    value={arch.is_deployable_web ? "Yes" : "No"}
                  />
                  {arch.deployability_reason && (
                    <InfoRow
                      label="Reason"
                      value={arch.deployability_reason}
                    />
                  )}
                </div>
              )}
            </div>
          )}

          {/* Git Plan */}
          {git && (
            <div className="bg-zinc-900 rounded-xl border border-zinc-800 overflow-hidden">
              <button
                onClick={() => setGitSection((v) => !v)}
                className="w-full flex items-center justify-between px-4 py-3 hover:bg-zinc-800/60 transition-colors"
              >
                <SectionHeader
                  icon={<Github className="w-4 h-4 text-zinc-300" />}
                  title="Git / GitHub Plan"
                />
                {gitSection ? (
                  <ChevronDown className="w-4 h-4 text-zinc-500" />
                ) : (
                  <ChevronRight className="w-4 h-4 text-zinc-500" />
                )}
              </button>
              {gitSection && (
                <div className="px-4 pb-4 space-y-3">
                  <div className="space-y-0.5">
                    <InfoRow
                      label="Target Repo"
                      value={git.target_repo_name}
                      mono
                    />
                    <InfoRow
                      label="Branch"
                      value={git.current_branch || "main"}
                      mono
                    />
                    <InfoRow
                      label="Visibility"
                      value={git.target_visibility}
                    />
                    {git.uncommitted_changes_count > 0 && (
                      <InfoRow
                        label="Uncommitted Files"
                        value={String(git.uncommitted_changes_count)}
                      />
                    )}
                    <InfoRow
                      label="Synced with GitHub"
                      value={git.is_synced_with_github ? "Yes" : "No"}
                    />
                  </div>

                  {/* Operations */}
                  {git.operations.length > 0 && (
                    <div>
                      <p className="text-xs text-zinc-500 mb-2 font-semibold uppercase tracking-wider">
                        Operations
                      </p>
                      <div className="space-y-1">
                        {git.operations.map((op, i) => (
                          <div
                            key={i}
                            className="flex items-center gap-2 text-xs text-zinc-400"
                          >
                            <ChevronRight className="w-3 h-3 text-zinc-600" />
                            {op}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Secrets */}
                  {secrets.length > 0 ? (
                    <div className="space-y-2">
                      <p className="text-xs font-semibold uppercase tracking-wider text-red-400">
                        ⚠ {secrets.length} Secret{secrets.length > 1 ? "s" : ""} Detected
                      </p>
                      {secrets.map((s, i) => (
                        <SecretFindingRow key={i} finding={s} />
                      ))}
                    </div>
                  ) : (
                    <div className="flex items-center gap-2 text-xs text-emerald-400">
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      No secrets detected — safe to push
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Deployment Plan */}
          {deploy && (
            <div className="bg-zinc-900 rounded-xl border border-zinc-800 overflow-hidden">
              <button
                onClick={() => setDeploySection((v) => !v)}
                className="w-full flex items-center justify-between px-4 py-3 hover:bg-zinc-800/60 transition-colors"
              >
                <SectionHeader
                  icon={
                    <Rocket
                      className={cn(
                        "w-4 h-4",
                        providerColors[deploy.provider] ?? "text-zinc-400"
                      )}
                    />
                  }
                  title="Deployment Plan"
                />
                {deploySection ? (
                  <ChevronDown className="w-4 h-4 text-zinc-500" />
                ) : (
                  <ChevronRight className="w-4 h-4 text-zinc-500" />
                )}
              </button>
              {deploySection && (
                <div className="px-4 pb-4 space-y-3">
                  {deploy.provider === "none" ? (
                    <div className="flex items-center gap-2 text-xs text-zinc-500">
                      <Info className="w-3.5 h-3.5" />
                      No web deployment — GitHub push only.
                    </div>
                  ) : (
                    <>
                      <div className="space-y-0.5">
                        <InfoRow
                          label="Provider"
                          value={deploy.provider.toUpperCase()}
                        />
                        <InfoRow
                          label="Account"
                          value={deploy.provider_account_label}
                        />
                        <InfoRow
                          label="Service Type"
                          value={deploy.target_service_type}
                        />
                        <InfoRow
                          label="Build Command"
                          value={deploy.configuration.build_command}
                          mono
                        />
                        <InfoRow
                          label="Start Command"
                          value={deploy.configuration.start_command}
                          mono
                        />
                        <InfoRow
                          label="Output Directory"
                          value={deploy.configuration.output_directory}
                          mono
                        />
                        <InfoRow
                          label="Root Directory"
                          value={deploy.configuration.root_directory}
                          mono
                        />
                        <InfoRow
                          label="Estimated Cost"
                          value={deploy.potential_cost}
                        />
                      </div>

                      {deploy.operations.length > 0 && (
                        <div>
                          <p className="text-xs text-zinc-500 mb-2 font-semibold uppercase tracking-wider">
                            Operations
                          </p>
                          <div className="space-y-1">
                            {deploy.operations.map((op, i) => (
                              <div
                                key={i}
                                className="flex items-center gap-2 text-xs text-zinc-400"
                              >
                                <ChevronRight className="w-3 h-3 text-zinc-600" />
                                {op}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Reject reason input */}
          {showRejectInput && (
            <div className="space-y-2">
              <label className="text-xs text-zinc-400 font-medium">
                Rejection Reason (optional)
              </label>
              <textarea
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                placeholder="e.g. Wrong repository name, incorrect provider..."
                rows={3}
                className="w-full rounded-lg bg-zinc-900 border border-zinc-700 text-sm text-zinc-200 placeholder-zinc-600 px-3 py-2 focus:outline-none focus:border-zinc-500 resize-none"
              />
            </div>
          )}
        </div>

        {/* Footer actions */}
        <div className="flex items-center justify-between gap-3 p-5 border-t border-zinc-800 flex-shrink-0">
          <Button variant="ghost" size="sm" onClick={onClose}>
            Cancel
          </Button>
          <div className="flex items-center gap-2">
            {!showRejectInput ? (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowRejectInput(true)}
                disabled={isApproving}
              >
                Reject
              </Button>
            ) : (
              <Button
                variant="destructive"
                size="sm"
                loading={isRejecting}
                onClick={() => {
                  onReject(rejectReason || undefined);
                  setShowRejectInput(false);
                }}
              >
                Confirm Reject
              </Button>
            )}
            <Button
              variant="default"
              size="sm"
              loading={isApproving}
              disabled={isBlocked || hasCritical}
              onClick={onApprove}
              className="gap-1.5"
            >
              {isBlocked ? (
                <>
                  <ShieldAlert className="w-3.5 h-3.5" /> Blocked
                </>
              ) : (
                <>
                  <CheckCircle2 className="w-3.5 h-3.5" /> Approve &amp; Execute
                </>
              )}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
