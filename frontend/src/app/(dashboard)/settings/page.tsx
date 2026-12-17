"use client";

import { useState, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import {
  Settings, Github, FolderOpen, Plus, Trash2, CheckCircle, RefreshCw,
  Monitor, Database, Clock, Play, ToggleLeft, ToggleRight, AlertTriangle,
  Users, Eye, EyeOff, ExternalLink,
  ShieldAlert,
} from "lucide-react";
import { api, extractApiError } from "@/lib/api";
import { ProviderAccount, ProviderSummary, ProviderSyncSummary } from "@/types";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { ProviderBadge } from "@/components/ui/ProviderBadge";
import { LocationBadge } from "@/components/ui/LocationBadge";
import { SettingsSectionNav } from "@/components/settings/SettingsSectionNav";
import { formatRelativeTime } from "@/lib/utils";
import { cn } from "@/lib/utils";
import toast from "react-hot-toast";

// ── Types ─────────────────────────────────────────────────────────────────
interface ScanLocation {
  path: string;
  label: string;
  enabled: boolean;
  is_default: boolean;
}

// ── Scan Status Bar ───────────────────────────────────────────────────────
function ScanStatusBar({ config }: { config: { locations?: ScanLocation[]; scan_interval_seconds?: number; watcher_running?: boolean } }) {
  const { data: syncStatus } = useQuery({
    queryKey: ["sync-status"],
    queryFn: async () => { const res = await api.sync.status(); return res.data; },
    refetchInterval: 15000,
  });

  const interval = config.scan_interval_seconds ?? 300;
  const lastScan = syncStatus?.last_local_scan;
  let nextScanLabel = "—";
  if (lastScan) {
    const diffSec = Math.max(0, Math.floor((new Date(lastScan).getTime() + interval * 1000 - Date.now()) / 1000));
    nextScanLabel = diffSec > 0 ? (Math.floor(diffSec / 60) > 0 ? `${Math.floor(diffSec / 60)}m ${diffSec % 60}s` : `${diffSec}s`) : "Soon";
  }

  return (
    <div className="bg-zinc-800/50 rounded-lg p-3 flex flex-wrap items-center gap-4 text-xs">
      <span className="flex items-center gap-1.5 text-zinc-400">
        <Clock className="w-3.5 h-3.5" /> Last scan: <span className="text-zinc-200">{lastScan ? formatRelativeTime(lastScan) : "Never"}</span>
      </span>
      <span className="flex items-center gap-1.5 text-zinc-400">
        <RefreshCw className="w-3.5 h-3.5" /> Next: <span className="text-zinc-200">{nextScanLabel}</span>
      </span>
      <span className="flex items-center gap-1.5">
        <span className={cn("w-2 h-2 rounded-full", config.watcher_running ? "bg-emerald-400 animate-pulse" : "bg-zinc-600")} />
        <span className="text-zinc-400">Watcher: <span className={config.watcher_running ? "text-emerald-400" : "text-zinc-500"}>{config.watcher_running ? "Active" : "Inactive"}</span></span>
      </span>
    </div>
  );
}

// ── Scanner Section ───────────────────────────────────────────────────────
function ScannerSection() {
  const qc = useQueryClient();
  const { data: config, isLoading } = useQuery({
    queryKey: ["scanner-config"],
    queryFn: async () => { const res = await api.scanner.config(); return res.data as { locations: ScanLocation[]; scan_interval_seconds: number; watcher_running: boolean }; },
  });
  const { data: defaults } = useQuery({
    queryKey: ["scanner-defaults"],
    queryFn: async () => { const res = await api.scanner.defaults(); return res.data.default_locations as ScanLocation[]; },
  });

  const [locations, setLocations] = useState<ScanLocation[]>([]);
  const [newPath, setNewPath] = useState("");

  useEffect(() => {
    if (config?.locations?.length) setLocations(config.locations);
    else if (defaults?.length && !isLoading) setLocations(defaults);
  }, [config, defaults, isLoading]);

  const saveMutation = useMutation({
    mutationFn: (locs: ScanLocation[]) => api.scanner.updateConfig({ locations: locs }),
    onSuccess: () => { toast.success("Saved"); qc.invalidateQueries({ queryKey: ["scanner-config"] }); },
  });
  const scanAllMutation = useMutation({
    mutationFn: () => api.scanner.trigger(),
    onSuccess: () => toast.success("Scanning..."),
  });
  const scanOneMutation = useMutation({
    mutationFn: (path: string) => api.scanner.triggerLocation(path),
    onSuccess: (_, path) => toast.success(`Scanning ${path}...`),
  });

  const save = (locs: ScanLocation[]) => { setLocations(locs); saveMutation.mutate(locs); };
  const getLocSource = (loc: ScanLocation): "desktop" | "e_drive" | "other" =>
    (loc.label === "Desktop" || loc.path.toLowerCase().includes("desktop")) ? "desktop"
    : (loc.path.toUpperCase().startsWith("E:\\")) ? "e_drive" : "other";

  return (
    <Card>
      <CardHeader><CardTitle className="flex items-center gap-2"><FolderOpen className="w-4 h-4 text-indigo-400" />Project Scan Locations</CardTitle></CardHeader>
      <CardContent className="space-y-4">
        <p className="text-sm text-zinc-500">Desktop and E:\ are configured by default. Add more locations as needed.</p>
        {config && <ScanStatusBar config={config} />}
        <div className="space-y-2">
          {locations.map(loc => (
            <div key={loc.path} className={cn("flex items-center gap-3 bg-zinc-800 rounded-lg px-3 py-2.5", !loc.enabled && "opacity-50")}>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-sm font-medium text-zinc-200">{loc.label}</span>
                  <LocationBadge location={getLocSource(loc)} />
                  {loc.is_default && <span className="text-[10px] text-zinc-600 border border-zinc-700 rounded px-1">DEFAULT</span>}
                </div>
                <p className="text-xs text-zinc-500 font-mono truncate">{loc.path}</p>
              </div>
              <div className="flex items-center gap-1">
                <button onClick={() => scanOneMutation.mutate(loc.path)} disabled={!loc.enabled} className="text-zinc-600 hover:text-indigo-400 disabled:opacity-30 p-1" title="Scan"><Play className="w-3.5 h-3.5" /></button>
                <button onClick={() => save(locations.map(l => l.path === loc.path ? { ...l, enabled: !l.enabled } : l))} className={cn("p-1 transition-colors", loc.enabled ? "text-emerald-400" : "text-zinc-600")} title={loc.enabled ? "Disable" : "Enable"}>
                  {loc.enabled ? <ToggleRight className="w-4 h-4" /> : <ToggleLeft className="w-4 h-4" />}
                </button>
                {!loc.is_default && <button onClick={() => save(locations.filter(l => l.path !== loc.path))} className="text-zinc-600 hover:text-red-400 p-1"><Trash2 className="w-3.5 h-3.5" /></button>}
              </div>
            </div>
          ))}
        </div>
        <div className="flex gap-2">
          <Input placeholder="e.g., D:\Projects" value={newPath} onChange={e => setNewPath(e.target.value)} onKeyDown={e => { if (e.key === "Enter" && newPath.trim()) { save([...locations, { path: newPath.trim(), label: newPath.trim(), enabled: true, is_default: false }]); setNewPath(""); } }} />
          <Button onClick={() => { if (newPath.trim()) { save([...locations, { path: newPath.trim(), label: newPath.trim(), enabled: true, is_default: false }]); setNewPath(""); } }} disabled={!newPath.trim()} size="sm"><Plus className="w-4 h-4" />Add</Button>
        </div>
        <div className="flex justify-between items-center pt-2 border-t border-zinc-800">
          <Button variant="default" size="sm" onClick={() => scanAllMutation.mutate()} loading={scanAllMutation.isPending}><RefreshCw className="w-4 h-4" />Scan All</Button>
          <span className="text-xs text-zinc-500">{locations.filter(l => l.enabled).length} enabled</span>
        </div>
      </CardContent>
    </Card>
  );
}

// ── GitHub Section ────────────────────────────────────────────────────────
function GitHubSection() {
  const qc = useQueryClient();
  const searchParams = useSearchParams();
  const [showPAT, setShowPAT] = useState(false);
  const [pat, setPAT] = useState("");
  const [showPATValue, setShowPATValue] = useState(false);

  // Handle OAuth callback result from Django redirect
  useEffect(() => {
    const connected = searchParams.get("github_connected");
    const error = searchParams.get("github_error");
    const username = searchParams.get("username");

    if (connected === "1") {
      toast.success(`GitHub connected${username ? ` as @${username}` : ""}!`);
      qc.invalidateQueries({ queryKey: ["github-status"] });
      qc.invalidateQueries({ queryKey: ["sync-status"] });
      if (typeof window !== "undefined") {
        const url = new URL(window.location.href);
        url.searchParams.delete("github_connected");
        url.searchParams.delete("username");
        window.history.replaceState({}, "", url.pathname);
      }
    } else if (error) {
      const messages: Record<string, string> = {
        missing_params: "GitHub OAuth: missing code or state",
        invalid_state: "GitHub OAuth: invalid or expired state. Try again.",
        token_exchange_failed: "GitHub OAuth: failed to exchange code for token",
        user_info_failed: "GitHub OAuth: could not fetch GitHub user info",
        user_not_found: "GitHub OAuth: user session not found",
      };
      toast.error(messages[error] || `GitHub OAuth error: ${error}`);
      if (typeof window !== "undefined") {
        const url = new URL(window.location.href);
        url.searchParams.delete("github_error");
        window.history.replaceState({}, "", url.pathname);
      }
    }
  }, [searchParams, qc]);

  const { data: status } = useQuery({
    queryKey: ["github-status"],
    queryFn: async () => { const res = await api.github.status(); return res.data; },
    refetchInterval: 10000,
  });
  const connectOAuthMutation = useMutation({
    mutationFn: async () => {
      const res = await api.github.oauthInit();
      if (res.data?.authorize_url) {
        window.location.href = res.data.authorize_url;
      }
    },
    onError: (err: unknown) => {
      const e = err as { response?: { data?: { code?: string } } };
      const errData = e?.response?.data;
      if (errData?.code === "oauth_credentials_missing") {
        toast.error("GitHub OAuth credentials not configured in backend/.env. Opening Personal Access Token...", {
          duration: 5000,
        });
        setShowPAT(true);
      } else {
        toast.error(extractApiError(err, "Failed to initiate GitHub OAuth"));
      }
    },
  });
  const connectPATMutation = useMutation({
    mutationFn: async () => {
      const res = await api.github.connectPAT(pat);
      return res.data;
    },
    onSuccess: (data) => {
      toast.success(data.message || "GitHub connected via PAT!");
      qc.invalidateQueries({ queryKey: ["github-status"] });
      qc.invalidateQueries({ queryKey: ["sync-status"] });
      setPAT("");
      setShowPAT(false);
    },
    onError: (err: unknown) => {
      toast.error(extractApiError(err, "Failed to connect GitHub"));
    },
  });
  const disconnectMutation = useMutation({
    mutationFn: () => api.github.disconnect(),
    onSuccess: () => {
      toast.success("GitHub disconnected");
      qc.invalidateQueries({ queryKey: ["github-status"] });
      qc.invalidateQueries({ queryKey: ["sync-status"] });
    },
  });
  const syncMutation = useMutation({
    mutationFn: () => api.sync.github(),
    onSuccess: () => toast.success("GitHub sync started"),
    onError: () => toast.error("Sync failed — check GitHub connection"),
  });

  return (
    <Card>
      <CardHeader><CardTitle className="flex items-center gap-2"><Github className="w-4 h-4 text-zinc-300" />GitHub <span className="text-xs text-zinc-600 font-normal ml-1">— Single Account</span></CardTitle></CardHeader>
      <CardContent className="space-y-3">
        {status?.connected ? (
          <div className="space-y-3">
            <div className="flex items-start justify-between">
              <div className="flex items-center gap-3">
                <CheckCircle className="w-5 h-5 text-emerald-400 flex-shrink-0" />
                <div>
                  <p className="text-sm font-medium text-zinc-200">
                    @{status.username}
                    {status.display_name && status.display_name !== status.username && (
                      <span className="text-xs text-zinc-400 ml-1.5 font-normal">({status.display_name})</span>
                    )}
                  </p>
                  <p className="text-xs text-zinc-500">Scopes: {status.scopes || "repo, read:user"}</p>
                  {status.last_validated_at && (
                    <p className="text-[11px] text-zinc-600 mt-0.5">
                      Last validated {formatRelativeTime(status.last_validated_at)}
                    </p>
                  )}
                  <a
                    href={`https://github.com/${status.username}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-xs text-indigo-400 hover:text-indigo-300 inline-flex items-center gap-1 mt-1 font-mono"
                  >
                    View Account <ExternalLink className="w-3 h-3" />
                  </a>
                </div>
              </div>
              <div className="flex gap-1.5">
                <Button variant="ghost" size="sm" onClick={() => syncMutation.mutate()} loading={syncMutation.isPending}><RefreshCw className="w-3.5 h-3.5" />Sync</Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    if (window.confirm("Are you sure you want to disconnect GitHub?")) {
                      disconnectMutation.mutate();
                    }
                  }}
                  loading={disconnectMutation.isPending}
                  className="text-red-400 hover:text-red-300"
                >
                  Disconnect
                </Button>
              </div>
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            <p className="text-sm text-zinc-500">
              Connect GitHub to discover repositories and match them to local projects.
            </p>

            {status && !status.oauth_configured && !showPAT && (
              <div className="bg-amber-500/10 border border-amber-500/20 rounded-lg p-3 text-xs text-amber-300 flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5" />
                <div>
                  <p className="font-semibold text-amber-200">GitHub OAuth credentials not configured</p>
                  <p className="text-zinc-400 mt-0.5">
                    <code className="text-zinc-300 bg-zinc-800 px-1 rounded">GITHUB_CLIENT_ID</code> is empty in <code className="text-zinc-300 bg-zinc-800 px-1 rounded">backend/.env</code>.
                    You can connect immediately using a Personal Access Token below.
                  </p>
                </div>
              </div>
            )}

            {!showPAT ? (
              <div className="flex flex-col gap-2">
                <Button
                  onClick={() => {
                    if (status && !status.oauth_configured) {
                      toast("GitHub OAuth credentials not configured in backend/.env. Opening Personal Access Token...", {
                        icon: "ℹ️",
                        duration: 4000,
                      });
                      setShowPAT(true);
                    } else {
                      connectOAuthMutation.mutate();
                    }
                  }}
                  loading={connectOAuthMutation.isPending}
                >
                  <Github className="w-4 h-4" />
                  {status && !status.oauth_configured ? "Connect with Personal Access Token" : "Connect via GitHub OAuth"}
                </Button>
                <button
                  type="button"
                  onClick={() => setShowPAT(true)}
                  className="text-xs text-zinc-500 hover:text-zinc-300 text-left transition-colors cursor-pointer"
                >
                  {status && !status.oauth_configured
                    ? "Enter Personal Access Token (PAT) →"
                    : "No OAuth app? Use a Personal Access Token instead →"}
                </button>
              </div>
            ) : (
              <div className="space-y-3 border border-zinc-700 rounded-lg p-4 bg-zinc-900/50">
                <div className="flex items-center justify-between">
                  <p className="text-sm font-medium text-zinc-200">Connect via Personal Access Token</p>
                  {status?.oauth_configured && (
                    <button
                      type="button"
                      onClick={() => setShowPAT(false)}
                      className="text-xs text-indigo-400 hover:text-indigo-300"
                    >
                      Use OAuth instead
                    </button>
                  )}
                </div>
                <p className="text-xs text-zinc-400">
                  Generate a token at{" "}
                  <a
                    href="https://github.com/settings/tokens/new?scopes=repo,read:user"
                    target="_blank"
                    rel="noreferrer"
                    className="text-indigo-400 hover:text-indigo-300 underline font-mono"
                  >
                    github.com/settings/tokens
                  </a>{" "}
                  with <code className="bg-zinc-800 px-1 rounded text-xs text-zinc-200">repo</code> and <code className="bg-zinc-800 px-1 rounded text-xs text-zinc-200">read:user</code> scopes.
                </p>
                <div className="relative">
                  <Input
                    placeholder="ghp_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
                    type={showPATValue ? "text" : "password"}
                    value={pat}
                    onChange={e => setPAT(e.target.value)}
                    onKeyDown={e => { if (e.key === "Enter" && pat.trim()) connectPATMutation.mutate(); }}
                    autoFocus
                  />
                  <button
                    type="button"
                    onClick={() => setShowPATValue(s => !s)}
                    className="absolute right-3 top-2.5 text-zinc-500 hover:text-zinc-300"
                  >
                    {showPATValue ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
                <div className="flex gap-2">
                  <Button
                    onClick={() => connectPATMutation.mutate()}
                    loading={connectPATMutation.isPending}
                    disabled={!pat.trim()}
                    size="sm"
                  >
                    <Github className="w-4 h-4" /> Connect GitHub
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => { setShowPAT(false); setPAT(""); }}
                  >
                    Cancel
                  </Button>
                </div>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}


// ── Provider Account Card ─────────────────────────────────────────────────
function ProviderAccountCard({ account, onRefresh }: { account: ProviderAccount; onRefresh: () => void }) {
  const qc = useQueryClient();
  const [editingLabel, setEditingLabel] = useState(false);
  const [label, setLabel] = useState(account.account_label);
  const [syncResult, setSyncResult] = useState<ProviderSyncSummary | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);

  const verifyMutation = useMutation({
    mutationFn: () => api.deployments.accounts.verify(account.id),
    onSuccess: (res) => {
      res.data.valid ? toast.success("Token valid ✓") : toast.error(res.data.error || "Token invalid — reconnect");
      qc.invalidateQueries({ queryKey: ["provider-accounts"] });
      qc.invalidateQueries({ queryKey: ["provider-summary"] });
    },
    onError: (err: unknown) => {
      toast.error(extractApiError(err, "Failed to verify token"));
    },
  });

  const syncMutation = useMutation({
    mutationFn: () => api.deployments.accounts.sync(account.id),
    onSuccess: (res) => {
      const data = res.data as {
        message?: string;
        sync_status?: string;
        warnings?: string[];
        result?: ProviderSyncSummary;
      };
      const result = data.result ?? null;
      setSyncResult(result);
      setSyncError(null);

      if (result && result.projects_discovered === 0 && result.deployments_discovered === 0) {
        toast.success(`${account.display_name}: verified empty (0 projects, 0 deployments)`);
      } else if (result) {
        toast.success(
          `Synced ${account.display_name}: ${result.projects_discovered} projects, ${result.deployments_discovered} deployments (${result.new_records} new, ${result.updated_records} updated)`
        );
      } else {
        toast.success(data.message || `Synced ${account.display_name}`);
      }

      if (data.warnings?.length) {
        toast(data.warnings[0], { icon: "⚠️", duration: 5000 });
      }

      onRefresh();
      qc.invalidateQueries({ queryKey: ["provider-accounts"] });
      qc.invalidateQueries({ queryKey: ["provider-summary"] });
      qc.invalidateQueries({ queryKey: ["dashboard-stats"] });
      qc.invalidateQueries({ queryKey: ["projects"] });
      qc.invalidateQueries({ queryKey: ["sync-status"] });
    },
    onError: (err: unknown) => {
      const e = err as { response?: { data?: { result?: ProviderSyncSummary } } };
      const msg = extractApiError(err, `Failed to sync ${account.display_name}`);
      setSyncError(msg);
      if (e?.response?.data?.result) {
        setSyncResult(e.response.data.result);
      }
      toast.error(msg, { duration: 5000 });
      qc.invalidateQueries({ queryKey: ["provider-accounts"] });
      qc.invalidateQueries({ queryKey: ["provider-summary"] });
    },
  });

  const removeMutation = useMutation({
    mutationFn: () => api.deployments.accounts.remove(account.id),
    onSuccess: () => {
      toast.success("Account disconnected");
      qc.invalidateQueries({ queryKey: ["provider-accounts"] });
      qc.invalidateQueries({ queryKey: ["provider-summary"] });
    },
  });

  const relabelMutation = useMutation({
    mutationFn: () => api.deployments.accounts.update(account.id, { account_label: label }),
    onSuccess: () => { toast.success("Label updated"); setEditingLabel(false); qc.invalidateQueries({ queryKey: ["provider-accounts"] }); },
  });

  const healthColor = {
    active: "text-emerald-400",
    auth_failed: "text-red-400",
    pending: "text-amber-400",
    disabled: "text-zinc-500",
  }[account.status] ?? "text-zinc-400";

  const healthLabel = {
    active: "Healthy",
    auth_failed: "Auth Failed",
    pending: "Pending",
    disabled: "Disabled",
  }[account.status] ?? account.status;

  const effectiveSyncStatus = syncMutation.isPending
    ? "syncing"
    : (account.sync_status || (account.last_sync_at ? "success" : "never"));

  const syncBadgeStyle = {
    success: "bg-emerald-500/10 text-emerald-400 border-emerald-500/20",
    partial: "bg-amber-500/10 text-amber-400 border-amber-500/20",
    syncing: "bg-indigo-500/10 text-indigo-400 border-indigo-500/20",
    failed: "bg-red-500/10 text-red-400 border-red-500/20",
    never: "bg-zinc-800 text-zinc-400 border-zinc-700",
  }[effectiveSyncStatus] ?? "bg-zinc-800 text-zinc-400 border-zinc-700";

  const syncStatusLabel = {
    success: "Synced",
    partial: "Partial Sync",
    syncing: "Syncing...",
    failed: "Sync Failed",
    never: "Not Synced",
  }[effectiveSyncStatus] ?? effectiveSyncStatus;

  const summary = syncResult ?? (account.last_sync_summary && Object.keys(account.last_sync_summary).length > 0 ? account.last_sync_summary : null);
  const frontendDeployments = account.frontend_deployment_count ?? account.deployment_count;
  const backendDeployments = account.backend_deployment_count ?? 0;
  const projectsDiscovered = summary?.projects_discovered ?? account.last_sync_projects_count ?? 0;
  const deploymentsDiscovered = summary?.deployments_discovered ?? account.last_sync_deployments_count ?? 0;
  const activeSyncError = syncError || account.last_sync_error;

  return (
    <div className={cn("border rounded-lg p-4 space-y-3 transition-colors", account.status === "auth_failed" ? "border-red-500/30 bg-red-500/5" : "border-zinc-800 bg-zinc-800/30")}>
      {/* Header row */}
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          {editingLabel ? (
            <div className="flex gap-2 items-center">
              <Input value={label} onChange={e => setLabel(e.target.value)} className="h-7 text-xs" onKeyDown={e => { if (e.key === "Enter") relabelMutation.mutate(); if (e.key === "Escape") setEditingLabel(false); }} autoFocus />
              <Button size="sm" className="h-7 text-xs" onClick={() => relabelMutation.mutate()} loading={relabelMutation.isPending}>Save</Button>
              <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={() => setEditingLabel(false)}>✕</Button>
            </div>
          ) : (
            <button className="text-sm font-medium text-zinc-200 hover:text-indigo-400 text-left" onClick={() => setEditingLabel(true)}>
              {account.display_name}
            </button>
          )}
          <p className="text-xs text-zinc-500 mt-0.5">{account.account_email}</p>
          {account.team_name && <p className="text-xs text-zinc-600">Team: {account.team_name}</p>}
        </div>
        <div className="flex flex-col items-end gap-1 flex-shrink-0">
          <div className="flex items-center gap-1.5">
            {account.status === "auth_failed"
              ? <AlertTriangle className="w-3.5 h-3.5 text-red-400" />
              : <CheckCircle className="w-3.5 h-3.5 text-emerald-400" />}
            <span className={cn("text-xs font-medium", healthColor)} title="Token authentication health">
              {healthLabel}
            </span>
          </div>
          <span className={cn("text-[10px] px-2 py-0.5 rounded-full border font-medium", syncBadgeStyle)} title="Last sync execution status">
            {syncStatusLabel}
          </span>
        </div>
      </div>

      {/* Auth Error */}
      {account.last_error && account.status === "auth_failed" && (
        <p className="text-xs text-red-400 bg-red-500/5 rounded p-2">{account.last_error}</p>
      )}

      {/* Sync Error (even when token is healthy) */}
      {activeSyncError && account.status !== "auth_failed" && (
        <p className="text-xs text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded p-2">
          Sync issue: {activeSyncError}
        </p>
      )}

      {/* Meta */}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-zinc-400">
        <span className="font-medium text-emerald-400">
          {frontendDeployments} frontend deployment{frontendDeployments !== 1 ? "s" : ""}
        </span>
        {backendDeployments > 0 && (
          <span className="font-medium text-indigo-400">
            {backendDeployments} backend deployment{backendDeployments !== 1 ? "s" : ""}
          </span>
        )}
        {(account.last_sync_at || summary) && (
          <span>
            {projectsDiscovered} project{projectsDiscovered !== 1 ? "s" : ""} · {deploymentsDiscovered} total deployment{deploymentsDiscovered !== 1 ? "s" : ""}
          </span>
        )}
        {account.last_sync_at && <span>Synced {formatRelativeTime(account.last_sync_at)}</span>}
      </div>

      {/* Verified empty state or detailed sync result */}
      {summary && (
        summary.projects_discovered === 0 && summary.deployments_discovered === 0 ? (
          <div className="text-xs text-zinc-400 bg-zinc-900/60 border border-zinc-700/60 rounded-md px-3 py-2">
            Verified empty: 0 projects and 0 deployments exist in this {account.provider} account.
          </div>
        ) : (
          <div className="grid grid-cols-3 sm:grid-cols-6 gap-2 bg-zinc-900/60 border border-zinc-700/50 rounded-md p-2 text-[11px]">
            <div>
              <span className="text-zinc-500 block">Projects</span>
              <span className="text-zinc-200 font-semibold tabular-nums">{summary.projects_discovered}</span>
            </div>
            <div>
              <span className="text-zinc-500 block">Deployments</span>
              <span className="text-zinc-200 font-semibold tabular-nums">{summary.deployments_discovered}</span>
            </div>
            <div>
              <span className="text-zinc-500 block">New</span>
              <span className="text-emerald-400 font-semibold tabular-nums">{summary.new_records}</span>
            </div>
            <div>
              <span className="text-zinc-500 block">Updated</span>
              <span className="text-blue-400 font-semibold tabular-nums">{summary.updated_records}</span>
            </div>
            <div>
              <span className="text-zinc-500 block">Skipped</span>
              <span className="text-zinc-400 font-semibold tabular-nums">{summary.skipped_records}</span>
            </div>
            <div>
              <span className="text-zinc-500 block">Failed</span>
              <span className={cn("font-semibold tabular-nums", summary.failed_records > 0 ? "text-red-400" : "text-zinc-400")}>
                {summary.failed_records}
              </span>
            </div>
          </div>
        )
      )}

      {/* Actions */}
      <div className="flex items-center gap-2 pt-2 border-t border-zinc-700/50">
        <Button variant="ghost" size="sm" onClick={() => syncMutation.mutate()} loading={syncMutation.isPending} className="text-xs">
          <RefreshCw className="w-3.5 h-3.5" />{syncMutation.isPending ? "Syncing..." : "Sync"}
        </Button>
        <Button variant="ghost" size="sm" onClick={() => verifyMutation.mutate()} loading={verifyMutation.isPending} className="text-xs text-zinc-400">
          Verify Token
        </Button>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            if (window.confirm(`Are you sure you want to disconnect ${account.display_name}?`)) {
              removeMutation.mutate();
            }
          }}
          loading={removeMutation.isPending}
          className="text-xs text-red-400 hover:text-red-300 ml-auto"
        >
          <Trash2 className="w-3.5 h-3.5" />Remove
        </Button>
      </div>
    </div>
  );
}

// ── Add Account Form ──────────────────────────────────────────────────────
function AddAccountForm({ provider, label, onSuccess }: { provider: string; label: string; onSuccess: () => void }) {
  const [token, setToken] = useState("");
  const [accountLabel, setAccountLabel] = useState("");
  const [showToken, setShowToken] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const qc = useQueryClient();

  const addMutation = useMutation({
    mutationFn: () => {
      const cleaned = token.trim().replace(/^Bearer\s+/i, "");
      return api.deployments.accounts.create({
        provider,
        api_token: cleaned,
        account_label: accountLabel.trim(),
      });
    },
    onSuccess: () => {
      setFormError(null);
      toast.success(`${label} account connected`);
      qc.invalidateQueries({ queryKey: ["provider-accounts"] });
      qc.invalidateQueries({ queryKey: ["provider-summary"] });
      setTimeout(() => {
        qc.invalidateQueries({ queryKey: ["provider-accounts"] });
        qc.invalidateQueries({ queryKey: ["dashboard-stats"] });
        qc.invalidateQueries({ queryKey: ["projects"] });
        qc.invalidateQueries({ queryKey: ["sync-status"] });
      }, 2500);
      setToken(""); setAccountLabel("");
      onSuccess();
    },
    onError: (err: unknown) => {
      const msg = extractApiError(err, `Failed to connect ${label} account`);
      setFormError(msg);
      toast.error(msg);
    },
  });

  const handleSubmit = () => {
    const cleaned = token.trim().replace(/^Bearer\s+/i, "");
    if (!cleaned) {
      setFormError("Please paste an API token first.");
      return;
    }
    if (cleaned.length < 10) {
      setFormError("API token looks too short (must be at least 10 characters).");
      return;
    }
    setFormError(null);
    addMutation.mutate();
  };

  return (
    <div className="border border-indigo-500/30 bg-indigo-500/5 rounded-lg p-4 space-y-3">
      <p className="text-sm font-medium text-indigo-300">Add {label} Account</p>
      <Input
        label="Label (optional)"
        placeholder={`e.g., Personal, Work, Team A`}
        value={accountLabel}
        onChange={e => setAccountLabel(e.target.value)}
      />
      <div className="relative">
        <Input
          label="API Token"
          type={showToken ? "text" : "password"}
          placeholder={`${label} API token`}
          value={token}
          onChange={e => { setToken(e.target.value); if (formError) setFormError(null); }}
          onKeyDown={e => { if (e.key === "Enter" && !addMutation.isPending) handleSubmit(); }}
        />
        <button type="button" onClick={() => setShowToken(s => !s)} className="absolute right-3 top-8 text-zinc-500 hover:text-zinc-300">
          {showToken ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
        </button>
      </div>
      {formError && (
        <div className="rounded-md border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
          {formError}
        </div>
      )}
      <p className="text-xs text-zinc-600">
        Token is validated and your account identity is fetched before saving. Invalid tokens are rejected.
      </p>
      <div className="flex gap-2">
        <Button onClick={handleSubmit} loading={addMutation.isPending} disabled={!token.trim()} size="sm"><Plus className="w-4 h-4" />Connect Account</Button>
        <Button variant="ghost" size="sm" onClick={onSuccess}>Cancel</Button>
      </div>
    </div>
  );
}

// ── Provider Section (Multi-account) ─────────────────────────────────────
function ProviderAccountSection({ provider, label }: { provider: string; label: string }) {
  const [showAdd, setShowAdd] = useState(false);
  const qc = useQueryClient();

  const { data: accounts, isLoading } = useQuery<ProviderAccount[]>({
    queryKey: ["provider-accounts", provider],
    queryFn: async () => { const res = await api.deployments.accounts.list({ provider }); return res.data.results || res.data; },
    refetchInterval: 10000,
  });

  const activeAccounts = accounts?.filter(a => a.is_active) ?? [];
  const failedCount = activeAccounts.filter(a => a.status === "auth_failed").length;

  return (
    <div className="space-y-3">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <ProviderBadge provider={provider as "vercel" | "netlify" | "render" | "other"} />
          {activeAccounts.length > 0 && (
            <span className="text-xs text-zinc-500">{activeAccounts.length} account{activeAccounts.length !== 1 ? "s" : ""}</span>
          )}
          {failedCount > 0 && (
            <span className="flex items-center gap-1 text-xs text-red-400">
              <AlertTriangle className="w-3 h-3" />{failedCount} failed
            </span>
          )}
        </div>
        <Button variant="outline" size="sm" onClick={() => setShowAdd(s => !s)}>
          <Plus className="w-3.5 h-3.5" />Add {label} Account
        </Button>
      </div>

      {/* Add form */}
      {showAdd && <AddAccountForm provider={provider} label={label} onSuccess={() => setShowAdd(false)} />}

      {/* Account list */}
      {isLoading ? (
        <div className="h-20 bg-zinc-800 rounded-lg animate-pulse" />
      ) : activeAccounts.length === 0 ? (
        <p className="text-sm text-zinc-600 py-3 text-center">No {label} accounts connected.</p>
      ) : (
        <div className="space-y-2">
          {activeAccounts.map(account => (
            <ProviderAccountCard key={account.id} account={account} onRefresh={() => qc.invalidateQueries({ queryKey: ["provider-accounts", provider] })} />
          ))}
        </div>
      )}
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────
function DeploymentPolicySection() {
  const qc = useQueryClient();
  const { data } = useQuery({
    queryKey: ["system-settings"],
    queryFn: async () => (await api.systemSettings.get()).data,
  });
  const update = useMutation({
    mutationFn: (payload: Record<string, unknown>) => api.systemSettings.update(payload),
    onSuccess: () => {
      toast.success("Deployment policy saved");
      qc.invalidateQueries({ queryKey: ["system-settings"] });
    },
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <ShieldAlert className="w-4 h-4 text-orange-400" />
          Cloudflare Free-Only Deployment Policy
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="rounded-lg border border-orange-500/20 bg-orange-500/5 p-3 text-xs text-muted-foreground">
          Cloudflare is the default provider. Automatic paid upgrades and paid resource creation are permanently disabled.
        </div>
        <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
          <div>
            <dt className="text-xs text-muted-foreground">Default Provider</dt>
            <dd className="font-medium text-foreground">{data?.default_deployment_provider || "cloudflare"}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">Deployment Policy</dt>
            <dd className="font-medium text-foreground">{data?.deployment_policy || "free_only"}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">Paid Upgrades</dt>
            <dd className="font-medium text-emerald-400">Disabled</dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">Paid Resource Creation</dt>
            <dd className="font-medium text-emerald-400">Disabled</dd>
          </div>
        </dl>
        <Button
          variant="outline"
          size="sm"
          loading={update.isPending}
          onClick={() =>
            update.mutate({
              default_deployment_provider: "cloudflare",
              deployment_policy: "free_only",
              auto_paid_upgrade_enabled: false,
              auto_paid_resource_creation_enabled: false,
            })
          }
        >
          Restore Cloudflare Free-Only Policy
        </Button>
      </CardContent>
    </Card>
  );
}

export default function SettingsPage() {
  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <div className="flex items-center gap-2 mb-1">
          <Settings className="w-5 h-5 text-primary" />
          <h1 className="text-xl sm:text-2xl font-semibold text-foreground tracking-tight">
            Settings & Integrations
          </h1>
        </div>
        <p className="text-xs sm:text-sm text-muted-foreground">
          Configure local discovery paths, GitHub OAuth/PAT access, and connected deployment provider accounts.
        </p>
      </div>

      <SettingsSectionNav />

      <div id="section-scanner" className="scroll-mt-20">
        <ScannerSection />
      </div>
      <div id="section-github" className="scroll-mt-20">
        <GitHubSection />
      </div>

      <DeploymentPolicySection />

      {/* Connected Accounts — Deployment Providers */}
      <div id="section-accounts" className="scroll-mt-20">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Users className="w-4 h-4 text-primary" />
              Connected Accounts
              <span className="text-xs text-muted-foreground font-normal ml-1">
                — Multiple accounts per provider
              </span>
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-6">
            <p className="text-sm text-muted-foreground">
              Each account is synced independently. A failed account never affects deployments from other accounts.
              Tokens are encrypted at rest and never returned to the frontend.
            </p>
            <div id="section-cloudflare" className="scroll-mt-20">
              <ProviderAccountSection provider="cloudflare" label="Cloudflare" />
            </div>
            <div className="border-t border-border" />
            <div id="section-vercel" className="scroll-mt-20">
              <ProviderAccountSection provider="vercel" label="Vercel" />
            </div>
            <div className="border-t border-border" />
            <div id="section-netlify" className="scroll-mt-20">
              <ProviderAccountSection provider="netlify" label="Netlify" />
            </div>
            <div className="border-t border-border" />
            <div id="section-render" className="scroll-mt-20">
              <ProviderAccountSection provider="render" label="Render" />
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
