import { Suspense } from "react";
import type { Metadata } from "next";
import { SegmentViewer } from "@/components/job-segment/segment-viewer";
import { SegmentViewerSkeleton } from "@/components/job-segment/segment-viewer-skeleton";
import { RoleName } from "@/types";
import { notFound } from "next/navigation";

type JobSegmentPageProps = {
  params: Promise<{
    rolename: string;
    jobid: string;
  }>;
  searchParams: Promise<{ "segment-order"?: string }>;
};

const VALID_ROLES: RoleName[] = [
  "reviewer1",
  "translator",
  "reviewer2",
  "arbitrator",
];

const ROLE_PAGE_TITLES: Record<RoleName, string> = {
  reviewer1: "Reviewer 1 Segment Review",
  translator: "Translator Segment Review",
  reviewer2: "Reviewer 2 Segment Review",
  arbitrator: "Arbitrator Segment Review",
};

export async function generateMetadata({
  params,
}: JobSegmentPageProps): Promise<Metadata> {
  const { rolename } = await params;

  if (!VALID_ROLES.includes(rolename as RoleName)) {
    return {
      title: "Segment Review",
    };
  }

  return {
    title: ROLE_PAGE_TITLES[rolename as RoleName],
  };
}

export default async function JobSegmentPage({
  params,
  searchParams,
}: JobSegmentPageProps) {
  const { rolename, jobid } = await params;
  const resolvedSearchParams = await searchParams;
  const rawOrder = resolvedSearchParams["segment-order"];
  const segmentOrder = rawOrder != null ? parseInt(rawOrder, 10) : undefined;
  const validOrder =
    segmentOrder != null && !Number.isNaN(segmentOrder)
      ? segmentOrder
      : undefined;

  // Validate role name
  if (!VALID_ROLES.includes(rolename as RoleName)) {
    notFound();
  }

  return (
    <Suspense fallback={<SegmentViewerSkeleton />}>
      <SegmentViewer
        jobId={jobid}
        roleName={rolename as RoleName}
        initialSegmentOrder={validOrder}
      />
    </Suspense>
  );
}
