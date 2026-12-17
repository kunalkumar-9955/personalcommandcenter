import { ProjectStatus, STATUS_CONFIG } from "@/types";
import { cn } from "@/lib/utils";

interface StatusBadgeProps {
  status: ProjectStatus;
  size?: "sm" | "md" | "lg";
  showDot?: boolean;
  className?: string;
}

const DOT_COLOR_MAP: Record<string, string> = {
  local_only: "bg-amber-500",
  github_only: "bg-blue-500",
  github_deployed: "bg-emerald-500",
  deployed_only: "bg-teal-500",
  fully_deployed: "bg-emerald-500",
  partially_deployed: "bg-amber-500",
  local_not_found: "bg-orange-500",
  needs_review: "bg-red-500",
  archived: "bg-zinc-400",
};

const COMPACT_LABELS: Partial<Record<ProjectStatus, string>> = {
  local_only: "Local Only",
  github_only: "GitHub Only",
  github_deployed: "Deployed",
  deployed_only: "Deployed Only",
  fully_deployed: "Fully Deployed",
  partially_deployed: "Partially Deployed",
  local_not_found: "Local Missing",
  needs_review: "Needs Review",
  archived: "Archived",
};

export function StatusBadge({
  status,
  size = "md",
  showDot = true,
  className,
}: StatusBadgeProps) {
  const config = STATUS_CONFIG[status] ?? STATUS_CONFIG.local_only;
  const label = COMPACT_LABELS[status] || config.label;

  const sizes = {
    sm: "text-[11px] px-2 py-0.5",
    md: "text-xs px-2.5 py-0.5",
    lg: "text-xs px-3 py-1",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full font-medium border whitespace-nowrap",
        config.color,
        config.bgColor,
        config.borderColor,
        sizes[size],
        className
      )}
      title={config.description}
    >
      {showDot && (
        <span
          className={cn(
            "rounded-full flex-shrink-0",
            size === "sm" ? "w-1.5 h-1.5" : "w-1.5 h-1.5",
            DOT_COLOR_MAP[status] ?? "bg-zinc-400"
          )}
        />
      )}
      {label}
    </span>
  );
}
