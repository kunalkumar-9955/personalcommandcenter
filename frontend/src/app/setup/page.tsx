"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { Command, CheckCircle, Circle, Eye, EyeOff } from "lucide-react";
import { api } from "@/lib/api";
import { useAuthStore } from "@/store/useAuthStore";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { cn } from "@/lib/utils";
import toast from "react-hot-toast";

const STEPS = [
  { id: 1, title: "Account" },
  { id: 2, title: "Local Directories" },
  { id: 3, title: "Connect GitHub" },
  { id: 4, title: "Connect Vercel" },
  { id: 5, title: "Connect Netlify" },
  { id: 6, title: "Initial Scan" },
];

export default function SetupPage() {
  const router = useRouter();
  const { login, isAuthenticated } = useAuthStore();
  const [step, setStep] = useState(1);
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  // Account step — supports both register (first run) and login (user exists)
  const [account, setAccount] = useState({ username: "", password: "", email: "" });
  const [isExistingUser, setIsExistingUser] = useState(false);

  // Step 2
  const [dirs, setDirs] = useState<string[]>([]);
  const [newDir, setNewDir] = useState("");

  // Step 3 (GitHub)
  const [githubPAT, setGithubPAT] = useState("");
  const [showGitHubPAT, setShowGitHubPAT] = useState(false);

  // Step 4-5 (optional)
  const [vercelToken, setVercelToken] = useState("");
  const [netlifyToken, setNetlifyToken] = useState("");

  // If already authenticated, skip step 1
  useEffect(() => {
    if (isAuthenticated) {
      setStep(2);
    }
  }, [isAuthenticated]);

  // Detect whether a user already exists without mutating database state
  useEffect(() => {
    api.auth.status()
      .then((res) => {
        if (res.data?.has_user) {
          setIsExistingUser(true);
        }
      })
      .catch(() => {
        // Ignore probe failures and leave registration form active
      });
  }, []);

  const handleAccountStep = async () => {
    if (!account.username || !account.password) return;
    setLoading(true);
    try {
      if (isExistingUser) {
        // Login with existing account
        const res = await api.auth.login(account.username, account.password);
        login(res.data);
        toast.success(`Welcome back, ${res.data.user.username}!`);
      } else {
        // First-time registration
        const res = await api.auth.register(account);
        login(res.data);
        toast.success("Account created!");
      }
      setStep(2);
    } catch (err: unknown) {
      const error = err as { response?: { data?: { error?: string } } };
      const msg = error?.response?.data?.error || (isExistingUser ? "Invalid credentials" : "Registration failed");
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  };

  const handleSaveDirs = async () => {
    if (dirs.length > 0) {
      try {
        await api.scanner.updateConfig({ root_directories: dirs });
      } catch { /* ignore */ }
    }
    setStep(3);
  };

  const handleConnectGitHub = async () => {
    try {
      const res = await api.github.oauthInit();
      window.location.href = res.data.authorize_url;
    } catch (err: unknown) {
      const e = err as { response?: { data?: { error?: string; code?: string } } };
      if (e?.response?.data?.code === "oauth_credentials_missing") {
        toast.error("GitHub OAuth credentials not configured — use a Personal Access Token instead.", {
          duration: 4000,
        });
        setShowGitHubPAT(true);
      } else {
        toast.error(e?.response?.data?.error || "Failed to initiate GitHub connection. Check credentials or use a Personal Access Token.");
      }
    }
  };

  const handleConnectGitHubPAT = async () => {
    if (!githubPAT.trim()) return;
    setLoading(true);
    try {
      await api.github.connectPAT(githubPAT.trim());
      toast.success("GitHub connected successfully!");
      setStep(4);
    } catch (err: unknown) {
      const e = err as { response?: { data?: { error?: string } } };
      toast.error(e?.response?.data?.error || "Failed to connect with Personal Access Token");
    } finally {
      setLoading(false);
    }
  };

  const handleSaveVercel = async () => {
    if (vercelToken.trim()) {
      try {
        await api.deployments.accounts.create({ provider: "vercel", api_token: vercelToken });
        toast.success("Vercel connected");
      } catch (err: unknown) {
        const e = err as { response?: { data?: { error?: string } } };
        toast.error(e?.response?.data?.error || "Invalid Vercel token");
        return;
      }
    }
    setStep(5);
  };

  const handleSaveNetlify = async () => {
    if (netlifyToken.trim()) {
      try {
        await api.deployments.accounts.create({ provider: "netlify", api_token: netlifyToken });
        toast.success("Netlify connected");
      } catch (err: unknown) {
        const e = err as { response?: { data?: { error?: string } } };
        toast.error(e?.response?.data?.error || "Invalid Netlify token");
        return;
      }
    }
    setStep(6);
  };

  const handleInitialScan = async () => {
    setLoading(true);
    try {
      await api.sync.all();
      toast.success("Initial scan started!");
      setTimeout(() => router.push("/"), 1500);
    } catch {
      router.push("/");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground flex items-center justify-center p-4 relative">
      <div className="fixed top-4 right-4">
        <ThemeToggle variant="compact" />
      </div>
      <div className="w-full max-w-lg">
        {/* Logo */}
        <div className="flex items-center gap-3 mb-7">
          <div className="w-9 h-9 rounded-xl bg-primary flex items-center justify-center shadow-sm">
            <Command className="w-4 h-4 text-primary-foreground" />
          </div>
          <div>
            <h1 className="text-base font-semibold text-foreground tracking-tight">Project Command Center</h1>
            <p className="text-xs text-muted-foreground">Setup wizard</p>
          </div>
        </div>

        {/* Step progress */}
        <div className="flex items-center gap-1 mb-7 overflow-x-auto pb-2">
          {STEPS.map((s) => (
            <div key={s.id} className="flex items-center gap-1">
              <div className={cn(
                "flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full whitespace-nowrap font-medium border",
                step === s.id ? "bg-primary text-primary-foreground border-primary"
                  : step > s.id ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/25"
                  : "bg-secondary text-muted-foreground border-border"
              )}>
                {step > s.id ? <CheckCircle className="w-3 h-3" /> : <Circle className="w-3 h-3" />}
                {s.title}
              </div>
              {s.id < STEPS.length && <div className="w-4 h-px bg-border flex-shrink-0" />}
            </div>
          ))}
        </div>

        {/* Step content */}
        <div className="saas-card rounded-2xl p-6">

          {/* Step 1 — Account (login or register) */}
          {step === 1 && (
            <div className="space-y-4">
              <div>
                <h2 className="text-lg font-semibold text-zinc-100">
                  {isExistingUser ? "Sign in to your account" : "Create your account"}
                </h2>
                <p className="text-sm text-zinc-500 mt-1">
                  {isExistingUser
                    ? "An account already exists. Sign in to continue setup."
                    : "This creates the admin account for Project Command Center."}
                </p>
              </div>

              <Input
                label="Username"
                value={account.username}
                onChange={(e) => setAccount((a) => ({ ...a, username: e.target.value }))}
                autoComplete="username"
              />

              {!isExistingUser && (
                <Input
                  label="Email (optional)"
                  type="email"
                  value={account.email}
                  onChange={(e) => setAccount((a) => ({ ...a, email: e.target.value }))}
                />
              )}

              <div className="relative">
                <Input
                  label="Password"
                  type={showPassword ? "text" : "password"}
                  value={account.password}
                  onChange={(e) => setAccount((a) => ({ ...a, password: e.target.value }))}
                  onKeyDown={(e) => e.key === "Enter" && handleAccountStep()}
                  autoComplete={isExistingUser ? "current-password" : "new-password"}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(s => !s)}
                  className="absolute right-3 top-8 text-zinc-500 hover:text-zinc-300"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>

              <Button
                className="w-full"
                onClick={handleAccountStep}
                loading={loading}
                disabled={!account.username || !account.password}
              >
                {isExistingUser ? "Sign In & Continue" : "Create Account"}
              </Button>

              {isExistingUser && (
                <p className="text-xs text-zinc-600 text-center">
                  Default credentials: <span className="text-zinc-400">admin / admin123</span>
                </p>
              )}
            </div>
          )}

          {/* Step 2 — Local Directories */}
          {step === 2 && (
            <div className="space-y-4">
              <div>
                <h2 className="text-lg font-semibold text-zinc-100">Local project directories</h2>
                <p className="text-sm text-zinc-500 mt-1">
                  Your Desktop and <span className="font-mono">E:\</span> are already configured as default scan locations.
                  Add more if your projects are elsewhere.
                </p>
              </div>

              <div className="bg-zinc-800 rounded-lg p-3 space-y-1">
                <p className="text-xs text-zinc-400 font-medium mb-2">DEFAULT LOCATIONS (auto-configured)</p>
                {[`C:\\Users\\...\\Desktop`, `E:\\`].map(d => (
                  <div key={d} className="flex items-center gap-2 text-sm">
                    <CheckCircle className="w-3.5 h-3.5 text-emerald-400 flex-shrink-0" />
                    <span className="font-mono text-zinc-300 text-xs">{d}</span>
                  </div>
                ))}
              </div>

              <div className="space-y-2">
                {dirs.map((dir) => (
                  <div key={dir} className="flex items-center justify-between bg-zinc-800 rounded-lg px-3 py-2">
                    <span className="text-sm font-mono text-zinc-300">{dir}</span>
                    <button onClick={() => setDirs((d) => d.filter((x) => x !== dir))} className="text-zinc-600 hover:text-red-400 text-xs">Remove</button>
                  </div>
                ))}
              </div>

              <div className="flex gap-2">
                <Input
                  placeholder="Add extra directory (optional)"
                  value={newDir}
                  onChange={(e) => setNewDir(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter" && newDir.trim()) { setDirs(d => [...d, newDir.trim()]); setNewDir(""); } }}
                />
                <Button onClick={() => { if (newDir.trim()) { setDirs(d => [...d, newDir.trim()]); setNewDir(""); } }} size="sm">Add</Button>
              </div>

              <Button className="w-full" onClick={handleSaveDirs}>
                Continue →
              </Button>
            </div>
          )}

          {/* Step 3 — GitHub */}
          {step === 3 && (
            <div className="space-y-4">
              <h2 className="text-lg font-semibold text-zinc-100">Connect GitHub</h2>
              <p className="text-sm text-zinc-500">
                Connect your GitHub account to automatically discover repositories and match them to local projects.
              </p>
              {!showGitHubPAT ? (
                <div className="space-y-3">
                  <Button className="w-full" onClick={handleConnectGitHub}>
                    Connect via GitHub OAuth
                  </Button>
                  <button
                    type="button"
                    onClick={() => setShowGitHubPAT(true)}
                    className="text-xs text-zinc-400 hover:text-zinc-200 transition-colors w-full text-center"
                  >
                    No OAuth app? Use Personal Access Token instead →
                  </button>
                </div>
              ) : (
                <div className="space-y-3">
                  <p className="text-xs text-zinc-400">
                    Create a token at{" "}
                    <a href="https://github.com/settings/tokens/new?scopes=repo,read:user" target="_blank" rel="noreferrer" className="text-indigo-400 hover:text-indigo-300 underline">
                      github.com/settings/tokens
                    </a>{" "}
                    with <code className="bg-zinc-800 px-1 rounded text-xs">repo</code> and <code className="bg-zinc-800 px-1 rounded text-xs">read:user</code> scopes.
                  </p>
                  <div className="relative">
                    <Input
                      type="password"
                      placeholder="Personal access token (ghp_...)"
                      value={githubPAT}
                      onChange={(e) => setGithubPAT(e.target.value)}
                    />
                  </div>
                  <div className="flex gap-2">
                    <Button
                      className="flex-1"
                      onClick={handleConnectGitHubPAT}
                      loading={loading}
                      disabled={!githubPAT.trim()}
                    >
                      Save Token & Continue
                    </Button>
                    <Button
                      variant="ghost"
                      onClick={() => setShowGitHubPAT(false)}
                    >
                      Back
                    </Button>
                  </div>
                </div>
              )}
              <Button variant="ghost" className="w-full text-zinc-500" onClick={() => setStep(4)}>Skip for now</Button>
            </div>
          )}

          {/* Step 4 — Vercel */}
          {step === 4 && (
            <div className="space-y-4">
              <h2 className="text-lg font-semibold text-zinc-100">Connect Vercel (optional)</h2>
              <p className="text-sm text-zinc-500">
                Get your token from{" "}
                <a href="https://vercel.com/account/tokens" target="_blank" rel="noopener noreferrer" className="text-indigo-400">vercel.com/account/tokens</a>.
                You can add multiple Vercel accounts in Settings later.
              </p>
              <Input type="password" placeholder="Vercel API token" value={vercelToken} onChange={(e) => setVercelToken(e.target.value)} />
              <Button className="w-full" onClick={handleSaveVercel} loading={loading}>
                {vercelToken ? "Save & Continue" : "Skip for now"}
              </Button>
            </div>
          )}

          {/* Step 5 — Netlify */}
          {step === 5 && (
            <div className="space-y-4">
              <h2 className="text-lg font-semibold text-zinc-100">Connect Netlify (optional)</h2>
              <p className="text-sm text-zinc-500">
                Get your token from{" "}
                <a href="https://app.netlify.com/user/applications/personal" target="_blank" rel="noopener noreferrer" className="text-indigo-400">app.netlify.com/user/applications</a>.
              </p>
              <Input type="password" placeholder="Netlify personal access token" value={netlifyToken} onChange={(e) => setNetlifyToken(e.target.value)} />
              <Button className="w-full" onClick={handleSaveNetlify} loading={loading}>
                {netlifyToken ? "Save & Continue" : "Skip for now"}
              </Button>
            </div>
          )}

          {/* Step 6 — Initial scan */}
          {step === 6 && (
            <div className="space-y-4">
              <h2 className="text-lg font-semibold text-zinc-100">Ready to scan!</h2>
              <p className="text-sm text-zinc-500">Project Command Center will now:</p>
              <ul className="space-y-2 text-sm text-zinc-400">
                {[
                  "Scan your Desktop and E:\\ for projects",
                  "Fetch your GitHub repositories",
                  "Discover deployments from connected providers",
                  "Match local projects to GitHub repositories",
                  "Build your project inventory",
                ].map((item) => (
                  <li key={item} className="flex items-center gap-2">
                    <CheckCircle className="w-4 h-4 text-emerald-400 flex-shrink-0" />
                    {item}
                  </li>
                ))}
              </ul>
              <Button className="w-full" onClick={handleInitialScan} loading={loading}>
                Start Initial Scan →
              </Button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
