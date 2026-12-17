"use client";

import { useEffect, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { cn } from "@/lib/utils";

const SECTIONS = [
  { id: "all", label: "All Settings" },
  { id: "scanner", label: "Scanner" },
  { id: "github", label: "GitHub" },
  { id: "accounts", label: "Connected Accounts" },
  { id: "vercel", label: "Vercel" },
  { id: "render", label: "Render" },
  { id: "netlify", label: "Netlify" },
] as const;

function SettingsSectionNavInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const active = searchParams.get("section") || "all";

  useEffect(() => {
    if (!active || active === "all") return;
    const el = document.getElementById(`section-${active}`);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [active]);

  return (
    <div className="flex items-center gap-1.5 flex-wrap border-b border-border pb-3">
      {SECTIONS.map((s) => {
        const isSelected = active === s.id;
        return (
          <button
            key={s.id}
            type="button"
            onClick={() => {
              if (s.id === "all") router.push("/settings");
              else router.push(`/settings?section=${s.id}`);
            }}
            className={cn(
              "px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors",
              isSelected
                ? "bg-primary text-primary-foreground border-primary"
                : "bg-card text-muted-foreground border-border hover:text-foreground hover:bg-accent/50"
            )}
          >
            {s.label}
          </button>
        );
      })}
    </div>
  );
}

export function SettingsSectionNav() {
  return (
    <Suspense fallback={null}>
      <SettingsSectionNavInner />
    </Suspense>
  );
}
