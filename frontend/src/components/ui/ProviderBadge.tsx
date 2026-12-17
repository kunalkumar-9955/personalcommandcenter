import { DeploymentProvider, PROVIDER_CONFIG } from "@/types";
import { cn } from "@/lib/utils";

interface ProviderBadgeProps {
  provider: DeploymentProvider | string;
  className?: string;
  showIcon?: boolean;
}

export function ProviderBadge({
  provider,
  className,
  showIcon = true,
}: ProviderBadgeProps) {
  const config = PROVIDER_CONFIG[provider as DeploymentProvider] || {
    label: provider,
    color: "text-muted-foreground",
    icon: "○",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 text-xs font-medium px-2 py-0.5 rounded-md border border-border bg-secondary/70 whitespace-nowrap",
        config.color,
        className
      )}
    >
      {showIcon && <span className="text-[10px] opacity-80">{config.icon}</span>}
      {config.label}
    </span>
  );
}
