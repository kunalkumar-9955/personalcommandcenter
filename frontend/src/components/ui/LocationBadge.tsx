import { Monitor, Database, FolderOpen } from "lucide-react";
import { cn } from "@/lib/utils";

interface LocationBadgeProps {
  location: "desktop" | "e_drive" | "other" | string;
  className?: string;
}

const LOCATION_CONFIG = {
  desktop: {
    label: "Desktop",
    icon: Monitor,
    color: "text-violet-600 dark:text-violet-400",
    bg: "bg-violet-500/10",
    border: "border-violet-500/20",
  },
  e_drive: {
    label: "E: Drive",
    icon: Database,
    color: "text-cyan-600 dark:text-cyan-400",
    bg: "bg-cyan-500/10",
    border: "border-cyan-500/20",
  },
  other: {
    label: "Local",
    icon: FolderOpen,
    color: "text-muted-foreground",
    bg: "bg-secondary",
    border: "border-border",
  },
};

export function LocationBadge({ location, className }: LocationBadgeProps) {
  const config =
    LOCATION_CONFIG[location as keyof typeof LOCATION_CONFIG] ??
    LOCATION_CONFIG.other;
  const Icon = config.icon;

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 text-[10px] font-medium px-1.5 py-0.5 rounded-md border whitespace-nowrap",
        config.color,
        config.bg,
        config.border,
        className
      )}
    >
      <Icon className="w-2.5 h-2.5" />
      {config.label}
    </span>
  );
}
