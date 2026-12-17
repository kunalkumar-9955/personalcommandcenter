"use client";

import Link from "next/link";
import { AlertCircle, HardDrive, Github, ArrowRight } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { AttentionData } from "@/types";

export function AttentionPanel() {
  const { data } = useQuery<AttentionData>({
    queryKey: ["attention"],
    queryFn: async () => {
      const res = await api.projects.attention();
      return res.data;
    },
    staleTime: 60000,
  });

  if (!data) return null;

  const items = [
    data.local_only > 0 && {
      icon: HardDrive,
      count: data.local_only,
      label: "local-only projects without a GitHub repository",
      href: "/local-only",
      tone: "text-amber-600 dark:text-amber-400",
    },
    data.github_only > 0 && {
      icon: Github,
      count: data.github_only,
      label: "GitHub repositories not yet deployed",
      href: "/github-only",
      tone: "text-blue-600 dark:text-blue-400",
    },
    data.needs_review > 0 && {
      icon: AlertCircle,
      count: data.needs_review,
      label: "ambiguous project mappings awaiting review",
      href: "/needs-review",
      tone: "text-red-600 dark:text-red-400",
    },
  ].filter(Boolean) as Array<{
    icon: React.ElementType;
    count: number;
    label: string;
    href: string;
    tone: string;
  }>;

  if (items.length === 0) return null;

  return (
    <div className="saas-card rounded-xl border-l-2 border-l-amber-500 p-4">
      <div className="flex items-center gap-2 mb-2.5">
        <AlertCircle className="w-3.5 h-3.5 text-amber-500" />
        <span className="text-xs font-semibold uppercase tracking-wider text-foreground">
          Action Recommended
        </span>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
        {items.map((item) => {
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              className="flex items-center justify-between gap-2 px-3 py-2 rounded-lg bg-secondary/40 hover:bg-accent border border-border/70 transition-colors text-xs"
            >
              <span className="flex items-center gap-2 min-w-0">
                <Icon className={`w-3.5 h-3.5 flex-shrink-0 ${item.tone}`} />
                <span className="text-muted-foreground truncate">
                  <span className={`font-semibold tabular-nums ${item.tone}`}>
                    {item.count}
                  </span>{" "}
                  {item.label}
                </span>
              </span>
              <ArrowRight className="w-3.5 h-3.5 text-muted-foreground flex-shrink-0" />
            </Link>
          );
        })}
      </div>
    </div>
  );
}
