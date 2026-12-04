import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import { formatDistanceToNow, format, parseISO } from "date-fns";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatRelativeTime(dateStr: string | null | undefined): string {
  if (!dateStr) return "Never";
  try {
    const date = parseISO(dateStr);
    return formatDistanceToNow(date, { addSuffix: true });
  } catch {
    return "Unknown";
  }
}

export function formatDate(dateStr: string | null | undefined): string {
  if (!dateStr) return "—";
  try {
    return format(parseISO(dateStr), "MMM d, yyyy");
  } catch {
    return "—";
  }
}

export function formatDateTime(dateStr: string | null | undefined): string {
  if (!dateStr) return "—";
  try {
    return format(parseISO(dateStr), "MMM d, yyyy HH:mm");
  } catch {
    return "—";
  }
}

export function truncatePath(path: string, maxLength = 50): string {
  if (path.length <= maxLength) return path;
  const parts = path.split(/[/\\]/);
  if (parts.length <= 2) return path;
  return `.../${parts.slice(-2).join("/")}`;
}

export function getProviderLabel(provider: string): string {
  const map: Record<string, string> = {
    vercel: "Vercel",
    netlify: "Netlify",
    render: "Render",
    other: "Other",
  };
  return map[provider] || provider;
}

export function getStatusLabel(status: string): string {
  const map: Record<string, string> = {
    local_only: "LOCAL ONLY",
    github_only: "GITHUB ONLY",
    github_deployed: "DEPLOYED",
    needs_review: "NEEDS REVIEW",
    archived: "ARCHIVED",
  };
  return map[status] || status.toUpperCase();
}
