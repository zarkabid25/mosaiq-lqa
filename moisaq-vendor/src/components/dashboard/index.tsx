"use client";

import { useEffect, useRef } from "react";
import ActiveJobs from "@/components/dashboard/active-jobs";
import CompletedJobs from "@/components/dashboard/completed-jobs";
import NewJobAlert from "@/components/dashboard/new-job-alert";
import { useActiveJobs } from "@/hooks/use-active-jobs";
import { useNotifications } from "@/hooks/use-notifications";
import { sectionStaggerIn } from "@/lib/motion/presets";
import { useMotionContext } from "@/components/motion/motion-provider";

export default function Dashboard() {
  const { data: activeJobs = [], isLoading, isError, error } = useActiveJobs();
  const { data: notifications = [] } = useNotifications();
  const containerRef = useRef<HTMLDivElement>(null);
  const { reducedMotion } = useMotionContext();

  useEffect(() => {
    if (isLoading || isError) return;
    sectionStaggerIn(containerRef.current, reducedMotion);
  }, [
    isLoading,
    isError,
    activeJobs.length,
    notifications.length,
    reducedMotion,
  ]);

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-white px-8 py-10">
        <p className="text-sm text-[#475467]">Loading dashboard…</p>
      </div>
    );
  }

  if (isError) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-white px-8 py-10">
        <p className="text-sm text-red-600">
          {error instanceof Error
            ? error.message
            : "Failed to load active jobs"}
        </p>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className="flex min-h-full flex-col bg-white px-8 py-10"
    >
      <div data-motion-item>
        <NewJobAlert jobs={notifications} />
      </div>
      <div className="w-full space-y-8" data-motion-item>
        <ActiveJobs jobs={activeJobs} />
        <CompletedJobs />
      </div>
    </div>
  );
}
