"use client";

import { AppShell } from "@/components/layout/AppShell";

export default function ProjectDetailLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <AppShell maxWidth="max-w-6xl">{children}</AppShell>;
}
