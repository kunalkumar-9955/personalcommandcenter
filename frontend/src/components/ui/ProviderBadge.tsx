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
    color: "text-gray-400",
    icon: "○",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 text-xs font-medium",
        config.color,
        className
      )}
    >
      {showIcon && <span className="text-[10px]">{config.icon}</span>}
      {config.label}
    </span>
  );
}
