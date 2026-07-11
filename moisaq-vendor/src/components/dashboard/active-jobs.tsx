import React from "react";
import { Card, CardContent } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Button } from "@/components/ui/button";
import { ActiveJob } from "@/types";
import { RoleName } from "@/types";
import EmptyDashboardIcon from "@/assets/empty-dashboard";

/** Maps job stage to segment viewer role. */
function stageToRole(stage: string): RoleName {
  const s = stage.toLowerCase().replace(/\s+/g, "_");
  if (s.includes("arbitrat")) return "arbitrator";
  if (
    s.includes("reconcil") ||
    s.includes("reviewer_2") ||
    s.includes("reviewer2") ||
    s.includes("second")
  )
    return "reviewer2";
  if (s.includes("translat")) return "translator";
  if (s.includes("reviewer_1") || s.includes("reviewer1")) return "reviewer1";
  return "reviewer1";
}

interface ActiveJobsProps {
  jobs?: ActiveJob[];
}

const ActiveJobs: React.FC<ActiveJobsProps> = ({ jobs = [] }) => {
  if (jobs.length === 0) {
    return (
      <div className="mb-8" data-motion-item>
        <h2 className="mb-4 text-lg font-bold text-[#101828]">Active Jobs</h2>
        <div className="flex flex-col items-center justify-center rounded-[20px] border border-gray-100 bg-white p-12 text-center">
          <div className="mb-4">
            <EmptyDashboardIcon className="h-auto w-24" />
          </div>
          <h3 className="mb-1 text-base font-semibold text-[#101828]">
            No active jobs
          </h3>
          <p className="text-sm text-[#475467]">
            You don&apos;t have any jobs in progress right now.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="mb-8" data-motion-item>
      <h2 className="mb-4 text-lg font-bold text-[#002244]">Active Jobs</h2>
      <div className="grid grid-cols-1 gap-2 md:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
        {jobs.map((job) => (
          <Card
            key={job.id}
            className="rounded-[20px] border-gray-100 bg-white shadow-none"
            data-motion-item
          >
            <CardContent className="flex flex-col gap-6 p-6">
              <div className="space-y-1.5">
                <h3 className="text-base font-bold text-[#002244]">
                  {job.jobName}
                </h3>
                <p className="text-sm font-medium text-[#475467]">
                  {job.languages} &middot; {job.jobType}
                </p>
              </div>

              <div className="space-y-3">
                <p className="text-sm font-medium text-[#475467]">
                  {job.segmentsReviewed} / {job.totalSegments} segments reviewed
                </p>
                <Progress
                  value={job.progressPercentage}
                  className="h-1.5 bg-[#F2F4F7]"
                  indicatorClassName="bg-[#002244]"
                />
              </div>

              <Button
                className="h-12 w-full rounded-lg bg-[#1FAA73] text-base font-semibold text-white transition-colors hover:bg-[#1d9f6a]"
                onClick={() => {
                  let url = `/vendor/job/${stageToRole(job.stage)}/segment/${job.id}`;
                  if (
                    job.nextSegmentOrder != null &&
                    !Number.isNaN(job.nextSegmentOrder)
                  ) {
                    url += `?segment-order=${job.nextSegmentOrder}`;
                  }
                  window.open(
                    url,
                    "_blank",
                    "width=1200,height=800,resizable=yes,scrollbars=yes"
                  );
                }}
              >
                Continue
              </Button>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
};

export default ActiveJobs;
