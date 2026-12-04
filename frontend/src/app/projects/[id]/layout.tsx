"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Sidebar } from "@/components/layout/Sidebar";
import { SyncBar } from "@/components/dashboard/SyncBar";
import { useAuthStore } from "@/store/useAuthStore";
import { useDashboardWebSocket } from "@/hooks/useWebSocket";

function WSConnector() {
  useDashboardWebSocket();
  return null;
}

export default function ProjectDetailLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { isAuthenticated, isLoading } = useAuthStore();
  const router = useRouter();

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      router.push("/login");
    }
  }, [isAuthenticated, isLoading, router]);

  if (isLoading || !isAuthenticated) return null;

  return (
    <div className="flex h-screen bg-zinc-950 overflow-hidden">
      <WSConnector />
      <Sidebar />
      <div className="flex-1 flex flex-col overflow-hidden">
        <SyncBar />
        <main className="flex-1 overflow-y-auto">
          <div className="p-6 max-w-4xl mx-auto">{children}</div>
        </main>
      </div>
    </div>
  );
}
