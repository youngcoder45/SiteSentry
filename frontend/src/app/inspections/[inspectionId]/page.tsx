"use client";

import { useParams } from "next/navigation";

import { AppShell } from "@/components/app-shell";
import { InspectionWorkspace } from "@/components/inspection-workspace";

export default function InspectionPage() {
  const { inspectionId } = useParams<{ inspectionId: string }>();

  return (
    <AppShell>
      <InspectionWorkspace inspectionId={inspectionId} />
    </AppShell>
  );
}
