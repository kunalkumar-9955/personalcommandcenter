"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, useEffect } from "react";
import { Toaster } from "react-hot-toast";
import { useAuthStore } from "@/store/useAuthStore";
import { ThemeProvider, useTheme } from "@/components/layout/ThemeProvider";

function AuthInitializer({ children }: { children: React.ReactNode }) {
  const initialize = useAuthStore((s) => s.initialize);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    initialize();
    setReady(true);
  }, [initialize]);

  if (!ready) return null;
  return <>{children}</>;
}

function ThemeAwareToaster() {
  const { theme } = useTheme();
  const isLight = theme === "light";

  return (
    <Toaster
      position="bottom-right"
      toastOptions={{
        style: isLight
          ? {
              background: "#ffffff",
              color: "#0f172a",
              border: "1px solid #e2e8f0",
              borderRadius: "0.75rem",
              fontSize: "0.875rem",
              boxShadow: "0 10px 25px -5px rgba(15, 23, 42, 0.1)",
            }
          : {
              background: "#18181b",
              color: "#f4f4f5",
              border: "1px solid #27272a",
              borderRadius: "0.75rem",
              fontSize: "0.875rem",
            },
        success: {
          iconTheme: {
            primary: "#10b981",
            secondary: isLight ? "#ffffff" : "#18181b",
          },
        },
        error: {
          iconTheme: {
            primary: "#ef4444",
            secondary: isLight ? "#ffffff" : "#18181b",
          },
        },
      }}
    />
  );
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 30000,
            retry: (failureCount, error: unknown) => {
              const err = error as { response?: { status?: number } };
              if (err?.response?.status === 401) return false;
              if (err?.response?.status === 403) return false;
              return failureCount < 2;
            },
          },
        },
      })
  );

  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <AuthInitializer>
          {children}
          <ThemeAwareToaster />
        </AuthInitializer>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
