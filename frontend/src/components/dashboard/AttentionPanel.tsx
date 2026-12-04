"use client";

import Link from "next/link";
import { AlertCircle, HardDrive, Github } from "lucide-react";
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

  const hasItems =
    data.local_only > 0 || data.github_only > 0 || data.needs_review > 0;

  if (!hasItems) return null;

  return (
    <div className="bg-zinc-900 border border-amber-500/20 rounded-xl p-5">
      <div className="flex items-center gap-2 mb-4">
        <AlertCircle className="w-4 h-4 text-amber-400" />
        <h3 className="text-sm font-semibold text-amber-400">ATTENTION REQUIRED</h3>
      </div>

      <div className="space-y-2">
        {data.local_only > 0 && (
          <AttentionItem
            icon={<HardDrive className="w-4 h-4 text-amber-400" />}
            count={data.local_only}
            label="projects exist only locally — never pushed to GitHub"
            href="/local-only"
            color="text-amber-400"
          />
        )}
        {data.github_only > 0 && (
          <AttentionItem
            icon={<Github className="w-4 h-4 text-blue-400" />}
            count={data.github_only}
            label="GitHub projects have not been deployed yet"
            href="/github-only"
            color="text-blue-400"
          />
        )}
        {data.needs_review > 0 && (
          <AttentionItem
            icon={<AlertCircle className="w-4 h-4 text-red-400" />}
            count={data.needs_review}
            label="projects could not be confidently matched"
            href="/needs-review"
            color="text-red-400"
          />
        )}
      </div>
    </div>
  );
}

function AttentionItem({
  icon,
  count,
  label,
  href,
  color,
}: {
  icon: React.ReactNode;
  count: number;
  label: string;
  href: string;
  color: string;
}) {
  return (
    <Link
      href={href}
      className="flex items-center gap-3 text-sm hover:bg-zinc-800 rounded-lg p-2 -mx-2 transition-colors"
    >
      {icon}
      <span className="text-zinc-400">
        <span className={`font-semibold ${color}`}>{count}</span> {label}
      </span>
      <span className="ml-auto text-xs text-zinc-600">View →</span>
    </Link>
  );
}
