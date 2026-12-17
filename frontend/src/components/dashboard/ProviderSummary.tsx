"use client";

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle } from "lucide-react";
import { api } from "@/lib/api";
import { ProviderSummary } from "@/types";
import { ProviderBadge } from "@/components/ui/ProviderBadge";
import { cn } from "@/lib/utils";

export function ProviderSummaryWidget() {
  const { data: summary } = useQuery<ProviderSummary[]>({
    queryKey: ["provider-summary"],
    queryFn: async () => {
      const res = await api.deployments.accounts.summary();
      return res.data;
    },
    staleTime: 60000,
  });

  const active = summary?.filter(s => s.account_count > 0) ?? [];
  if (active.length === 0) return null;

  return (
    <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5">
      <h3 className="text-xs font-semibold text-zinc-500 uppercase tracking-wide mb-3">
        Deployment Providers
      </h3>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {active.map(s => (
          <div key={s.provider} className="flex flex-col gap-1">
            <div className="flex items-center justify-between">
              <ProviderBadge provider={s.provider as "vercel" | "netlify" | "render" | "other"} />
              {s.failed_accounts > 0 && (
                <AlertTriangle className="w-3.5 h-3.5 text-red-400" />
              )}
            </div>
            <p className="text-lg font-bold text-zinc-100 tabular-nums">
              {s.resource_count ?? s.project_count}
              <span className="text-xs font-normal text-zinc-500 ml-1.5">
                ({s.project_count} unique project{s.project_count !== 1 ? "s" : ""})
              </span>
            </p>
            <p className="text-xs text-zinc-500">
              {s.account_count} account{s.account_count !== 1 ? "s" : ""}
              {s.deployment_records_count !== undefined && s.deployment_records_count > 0 && (
                <span> · {s.deployment_records_count} deploy{s.deployment_records_count !== 1 ? "s" : ""}</span>
              )}
              {s.failed_accounts > 0 && (
                <span className="text-red-400 ml-1">({s.failed_accounts} failed)</span>
              )}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}
