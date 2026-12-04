import { ProjectStatus, STATUS_CONFIG } from "@/types";
import { cn } from "@/lib/utils";

interface StatusBadgeProps {
  status: ProjectStatus;
  size?: "sm" | "md" | "lg";
  showDot?: boolean;
  className?: string;
}

export function StatusBadge({
  status,
  size = "md",
  showDot = true,
  className,
}: StatusBadgeProps) {
  const config = STATUS_CONFIG[status];

  const sizes = {
    sm: "text-[10px] px-1.5 py-0.5",
    md: "text-xs px-2 py-1",
    lg: "text-sm px-3 py-1.5",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full font-semibold border tracking-wide",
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
            size === "sm" ? "w-1.5 h-1.5" : "w-2 h-2",
            // Dot color
            status === "local_only" && "bg-amber-400",
            status === "github_only" && "bg-blue-400",
            status === "github_deployed" && "bg-emerald-400",
            status === "needs_review" && "bg-red-400",
            status === "archived" && "bg-gray-400"
          )}
        />
      )}
      {config.label}
    </span>
  );
}
