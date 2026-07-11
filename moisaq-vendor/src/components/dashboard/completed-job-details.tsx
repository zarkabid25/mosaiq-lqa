"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, ChevronDown, ChevronUp } from "lucide-react";
import { ExpandedSegmentContent } from "@/components/dashboard/expanded-segment-content";
import { useCompletedJobDetail } from "@/hooks/use-completed-job-detail";
import { sectionStaggerIn } from "@/lib/motion/presets";
import { useMotionContext } from "@/components/motion/motion-provider";
import { useFlipAnimation } from "@/lib/motion/use-flip";

export function CompletedJobDetails() {
  const [expandedSegments, setExpandedSegments] = useState<Set<number>>(
    () => new Set()
  );
  const containerRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLElement>(null);
  const loadMoreRef = useRef<HTMLDivElement>(null);
  const { reducedMotion } = useMotionContext();

  const params = useParams<{ id: string }>();
  const jobId = params?.id ?? "";

  const {
    data,
    isLoading,
    isError,
    error,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useCompletedJobDetail(jobId, 50);

  const pages = useMemo(() => data?.pages ?? [], [data?.pages]);
  const baseDetail = pages[0];

  const toggleSegment = (segmentId: number) => {
    setExpandedSegments((prev) => {
      const newSet = new Set(prev);
      if (newSet.has(segmentId)) {
        newSet.delete(segmentId);
      } else {
        newSet.add(segmentId);
      }
      return newSet;
    });
  };

  const jobTitle = baseDetail?.jobName || "Completed job";
  const languagePair =
    baseDetail?.languages && baseDetail.languages.trim().length > 0
      ? baseDetail.languages
      : baseDetail?.sourceLang && baseDetail?.targetLang
        ? `${baseDetail.sourceLang} → ${baseDetail.targetLang}`
        : "Language pair";
  const statusLabel = baseDetail?.status || "Completed";

  const segmentsReviewed = baseDetail?.summaryStatistics.segmentsReviewed ?? 0;
  const finalErrors = baseDetail?.summaryStatistics.finalErrors ?? 0;
  const criticalErrors = baseDetail?.summaryStatistics.criticalErrors ?? 0;
  const majorErrors = baseDetail?.summaryStatistics.majorErrors ?? 0;
  const minorErrors = baseDetail?.summaryStatistics.minorErrors ?? 0;

  const segments = useMemo(
    () =>
      pages
        .flatMap((page) => page.segments)
        .map((segment) => {
          const idNumber =
            Number(segment.segmentOrder || segment.segmentId) || 0;
          const segmentNumber =
            segment.segmentOrder ?? segment.segmentId ?? idNumber;

          // Title: always "Segment [number]"
          const title = `Segment ${segmentNumber}`;

          // Below title: show source text (truncate with "..." if long)
          const sourceText = segment.sourceText ?? "";
          const description =
            sourceText.length > 80 ? `${sourceText.slice(0, 80)}…` : sourceText;

          // Map API errors to shape expected by ExpandedSegmentContent (id, category, subcategory, severity, rationale, comment, validations)
          type ValidationType =
            | "Reviewer Validation"
            | "Translator"
            | "Reviewer Reconciliation"
            | "Arbitrator";
          const errors = (segment.errors ?? []).map((err) => {
            const validations: Array<{
              type: ValidationType;
              initials: string;
              content: string;
            }> = [];

            // Add translator comment if available and not empty
            if (err.translatorComment && err.translatorComment.trim()) {
              validations.push({
                type: "Translator",
                initials: "T",
                content: err.translatorComment.trim(),
              });
            }

            // Add reviewer2 comment if available and not empty
            if (err.reviewer2Comment && err.reviewer2Comment.trim()) {
              validations.push({
                type: "Reviewer Reconciliation",
                initials: "R2",
                content: err.reviewer2Comment.trim(),
              });
            }

            // Add arbitrator comment if available and not empty
            if (err.arbitratorComment && err.arbitratorComment.trim()) {
              validations.push({
                type: "Arbitrator",
                initials: "A",
                content: err.arbitratorComment.trim(),
              });
            }

            return {
              id: err.id,
              category: err.category,
              subcategory: "",
              severity: err.severity as "Major" | "Minor" | "Critical",
              rationale: err.rationale,
              comment: err.comment,
              validations,
            };
          });

          return {
            id: idNumber,
            title,
            status: segment.status,
            description,
            criticalCount: segment.errorCounts?.critical ?? 0,
            majorCount: segment.errorCounts?.major ?? 0,
            minorCount: segment.errorCounts?.minor ?? 0,
            source: segment.sourceText ?? "",
            target: segment.targetText ?? "",
            updatedTarget: segment.updatedTargetText ?? "",
            errors,
          };
        }),
    [pages]
  );

  useEffect(() => {
    const observerTarget = loadMoreRef.current;
    if (!observerTarget || !hasNextPage) return;

    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[0];
        if (!entry?.isIntersecting) return;
        if (isFetchingNextPage) return;
        void fetchNextPage();
      },
      {
        root: null,
        // Start loading before the user reaches the bottom.
        rootMargin: "300px 0px",
        threshold: 0,
      }
    );

    observer.observe(observerTarget);
    return () => {
      observer.disconnect();
    };
  }, [fetchNextPage, hasNextPage, isFetchingNextPage, segments.length]);

  useEffect(() => {
    if (isLoading || isError) return;
    sectionStaggerIn(containerRef.current, reducedMotion);
  }, [isLoading, isError, reducedMotion, segments.length]);

  useFlipAnimation(listRef, [segments, expandedSegments, reducedMotion], {
    disabled: reducedMotion,
  });

  if (isLoading && !baseDetail) {
    return (
      <main className="flex min-h-screen flex-col bg-[#F3F4F8] px-8 pt-0 pb-8">
        <div className="flex flex-1 flex-col space-y-6">
          <header className="-mx-8 flex items-center gap-4 rounded-none bg-white px-8 py-4">
            <Link
              href="/vendor/dashboard"
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#F3F4F8] text-[#667085] transition-colors hover:bg-[#EAECEF] hover:text-[#344054]"
            >
              <ArrowLeft className="h-4 w-4" />
            </Link>
            <div className="h-5 w-48 animate-pulse rounded bg-[#EAECEF]" />
            <div className="h-6 w-20 animate-pulse rounded-full bg-[#EAECEF]" />
            <div className="h-6 w-20 animate-pulse rounded-full bg-[#EAECEF]" />
          </header>

          <section className="flex gap-4">
            {[1, 2, 3, 4, 5].map((i) => (
              <div
                key={i}
                className="flex flex-1 flex-col rounded-lg border border-[#EAECEF] bg-white p-4"
              >
                <div className="h-8 w-12 animate-pulse rounded bg-[#EAECEF]" />
                <div className="mt-2 h-4 w-24 animate-pulse rounded bg-[#EAECEF]" />
              </div>
            ))}
          </section>

          <section className="flex flex-1 flex-col space-y-2">
            {Array.from({ length: 20 }, (_, i) => i + 1).map((i) => (
              <div key={i} className="overflow-hidden rounded-lg bg-white">
                <div className="flex flex-col gap-3 px-6 py-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex-1 space-y-2">
                    <div className="flex items-center gap-2">
                      <div className="h-4 w-24 animate-pulse rounded bg-[#EAECEF]" />
                      <div className="h-5 w-16 animate-pulse rounded-full bg-[#EAECEF]" />
                    </div>
                    <div className="h-4 w-full max-w-md animate-pulse rounded bg-[#EAECEF]" />
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="h-6 w-16 animate-pulse rounded-full bg-[#EAECEF]" />
                    <div className="h-6 w-14 animate-pulse rounded-full bg-[#EAECEF]" />
                    <div className="h-6 w-14 animate-pulse rounded-full bg-[#EAECEF]" />
                    <div className="h-6 w-6 animate-pulse rounded-full bg-[#EAECEF]" />
                  </div>
                </div>
              </div>
            ))}
          </section>
        </div>
      </main>
    );
  }

  if (isError && !baseDetail) {
    return (
      <main className="min-h-screen bg-[#F3F4F8] px-8 pt-0 pb-8">
        <div className="space-y-6">
          <header className="-mx-8 flex items-center gap-4 rounded-none bg-white px-8 py-4">
            <Link
              href="/vendor/dashboard"
              className="flex h-8 w-8 items-center justify-center rounded-full bg-[#F3F4F8] text-[#667085] transition-colors hover:bg-[#EAECEF] hover:text-[#344054]"
            >
              <ArrowLeft className="h-4 w-4" />
            </Link>
            <h1 className="text-lg font-semibold text-[#101828]">
              Failed to load job
            </h1>
          </header>
          <section className="rounded-b-2xl bg-white px-6 py-8 text-sm text-red-600">
            {error instanceof Error
              ? error.message
              : "Unable to load completed job details."}
          </section>
        </div>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-[#F3F4F8] px-8 pt-0 pb-8">
      <div className="space-y-6" ref={containerRef}>
        <header
          className="-mx-8 flex items-center gap-4 rounded-none bg-white px-8 py-4"
          data-motion-item
        >
          <Link
            href="/vendor/dashboard"
            className="flex h-8 w-8 items-center justify-center rounded-full bg-[#F3F4F8] text-[#667085] transition-colors hover:bg-[#EAECEF] hover:text-[#344054]"
          >
            <ArrowLeft className="h-4 w-4" />
          </Link>
          <h1 className="text-lg font-semibold text-[#101828]">{jobTitle}</h1>
          <span className="inline-flex items-center rounded-full bg-[#F3F4F8] px-3 py-1 text-xs font-medium text-[#344054]">
            {languagePair}
          </span>
          <span className="inline-flex items-center rounded-full bg-[#F3F4F8] px-3 py-1 text-xs font-medium text-[#344054]">
            {statusLabel}
          </span>
        </header>

        <section className="flex gap-4" data-motion-item>
          <StatCard label="Segments reviewed" value={segmentsReviewed} />
          <StatCard label="Final Errors" value={finalErrors} />
          <StatCard label="Critical Errors" value={criticalErrors} />
          <StatCard label="Major Errors" value={majorErrors} />
          <StatCard label="Minor Errors" value={minorErrors} />
        </section>

        <section className="space-y-2" ref={listRef} data-motion-item>
          {segments.length > 0 ? (
            segments.map((segment) => {
              const isExpanded = expandedSegments.has(segment.id);
              return (
                <div
                  key={segment.id}
                  className="motion-fade-in overflow-hidden rounded-lg bg-white"
                  data-flip-key={String(segment.id)}
                >
                  <button
                    onClick={() => toggleSegment(segment.id)}
                    className="flex w-full flex-col gap-3 px-6 py-4 text-left transition-colors hover:bg-[#F9FAFB] sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="text-sm font-semibold text-[#101828]">
                          {segment.title}
                        </h2>
                        <span className="inline-flex items-center rounded-full border border-[#1FAA730A] bg-[#1FAA7314] px-3 py-1 text-xs font-medium text-[#101828]">
                          {segment.status}
                        </span>
                      </div>
                      <p className="text-sm text-[#667085]">
                        {segment.description}
                      </p>
                    </div>

                    <div className="flex items-center gap-2 text-xs">
                      {segment.criticalCount > 0 && (
                        <span className="inline-flex items-center rounded-full border border-[#D0D5DD] bg-[#F2F4F7] px-3 py-1 font-medium text-[#344054]">
                          {segment.criticalCount} Critical
                        </span>
                      )}
                      <span className="inline-flex items-center rounded-full border border-[#D0D5DD] bg-[#F2F4F7] px-3 py-1 font-medium text-[#344054]">
                        {segment.majorCount} Major
                      </span>
                      <span className="inline-flex items-center rounded-full border border-[#D0D5DD] bg-[#F2F4F7] px-3 py-1 font-medium text-[#344054]">
                        {segment.minorCount} Minor
                      </span>
                      <button className="flex h-6 w-6 items-center justify-center rounded-full border border-[#D0D5DD] bg-[#F2F4F7]">
                        {isExpanded ? (
                          <ChevronUp className="h-4 w-4 text-[#344054]" />
                        ) : (
                          <ChevronDown className="h-4 w-4 text-[#344054]" />
                        )}
                      </button>
                    </div>
                  </button>
                  <div
                    className={`grid transition-[grid-template-rows,opacity] duration-[var(--motion-base)] ease-[var(--motion-spring-soft)] ${
                      isExpanded
                        ? "grid-rows-[1fr] opacity-100"
                        : "grid-rows-[0fr] opacity-0"
                    }`}
                  >
                    <div className="overflow-hidden">
                      <ExpandedSegmentContent
                        segmentId={segment.id}
                        source={segment.source}
                        target={segment.target}
                        updatedTarget={segment.updatedTarget}
                        errors={segment.errors}
                      />
                    </div>
                  </div>
                </div>
              );
            })
          ) : (
            <div className="rounded-lg bg-white px-6 py-8 text-sm text-[#667085]">
              No segments found for this job.
            </div>
          )}

          {isError && baseDetail && (
            <div className="rounded-lg bg-white px-6 py-4 text-sm text-red-600">
              Unable to load more segments. Scroll again to retry.
            </div>
          )}

          {hasNextPage && <div ref={loadMoreRef} className="h-2 w-full" />}

          {isFetchingNextPage && <SegmentRowsSkeleton rowCount={6} />}
        </section>
      </div>
    </main>
  );
}

type SegmentRowsSkeletonProps = {
  rowCount: number;
};

function SegmentRowsSkeleton({ rowCount }: SegmentRowsSkeletonProps) {
  return (
    <>
      {Array.from({ length: rowCount }, (_, i) => i + 1).map((i) => (
        <div
          key={`segment-loading-${i}`}
          className="overflow-hidden rounded-lg bg-white"
        >
          <div className="flex flex-col gap-3 px-6 py-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex-1 space-y-2">
              <div className="flex items-center gap-2">
                <div className="h-4 w-24 animate-pulse rounded bg-[#EAECEF]" />
                <div className="h-5 w-16 animate-pulse rounded-full bg-[#EAECEF]" />
              </div>
              <div className="h-4 w-full max-w-md animate-pulse rounded bg-[#EAECEF]" />
            </div>
            <div className="flex items-center gap-2">
              <div className="h-6 w-16 animate-pulse rounded-full bg-[#EAECEF]" />
              <div className="h-6 w-14 animate-pulse rounded-full bg-[#EAECEF]" />
              <div className="h-6 w-14 animate-pulse rounded-full bg-[#EAECEF]" />
              <div className="h-6 w-6 animate-pulse rounded-full bg-[#EAECEF]" />
            </div>
          </div>
        </div>
      ))}
    </>
  );
}

type StatCardProps = {
  label: string;
  value: number;
};

function StatCard({ label, value }: StatCardProps) {
  return (
    <div className="flex flex-1 flex-col rounded-lg border border-[#EAECEF] bg-white p-4">
      <span className="text-2xl font-semibold text-[#344054]">{value}</span>
      <span className="mt-2 text-sm font-normal text-[#6B7280]">{label}</span>
    </div>
  );
}
