import { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: "neutral" | "primary" | "success" | "warning" | "danger" | "info";
  size?: "xs" | "sm" | "md";
}

const VARIANT_CLASSES: Record<NonNullable<BadgeProps["variant"]>, string> = {
  neutral: "bg-secondary text-muted-foreground border-border",
  primary:
    "bg-indigo-500/10 text-indigo-600 dark:text-indigo-300 border-indigo-500/25",
  success:
    "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/25",
  warning:
    "bg-amber-500/10 text-amber-700 dark:text-amber-400 border-amber-500/25",
  danger:
    "bg-red-500/10 text-red-700 dark:text-red-400 border-red-500/25",
  info: "bg-sky-500/10 text-sky-700 dark:text-sky-400 border-sky-500/25",
};

const SIZE_CLASSES: Record<NonNullable<BadgeProps["size"]>, string> = {
  xs: "text-[10px] px-1.5 py-0.5 leading-none",
  sm: "text-[11px] px-2 py-0.5 leading-tight",
  md: "text-xs px-2.5 py-1 leading-tight",
};

export function Badge({
  className,
  variant = "neutral",
  size = "sm",
  ...props
}: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md border font-medium whitespace-nowrap",
        VARIANT_CLASSES[variant],
        SIZE_CLASSES[size],
        className
      )}
      {...props}
    />
  );
}
