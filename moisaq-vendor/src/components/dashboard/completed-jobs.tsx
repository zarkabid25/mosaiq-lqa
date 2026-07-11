"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ChevronDown, Search } from "lucide-react";
import {
  Pagination,
  PaginationContent,
  PaginationFirst,
  PaginationItem,
  PaginationLast,
  PaginationLink,
  PaginationNext,
  PaginationPrevious,
} from "@/components/ui/pagination";
import { useCompletedJobs } from "@/hooks/use-completed-jobs";
import { useFlipAnimation } from "@/lib/motion/use-flip";
import { sectionStaggerIn } from "@/lib/motion/presets";
import { useMotionContext } from "@/components/motion/motion-provider";
import { cn } from "@/utils/cn";
import { debounce } from "@/utils/debounce";

const JOBS_PER_PAGE = 10;
const SEARCH_DEBOUNCE_MS = 800;

const STAGE_OPTIONS = [
  { value: "", label: "All stages" },
  { value: "reviewer_1", label: "Reviewer Validation" },
  { value: "translator", label: "Translator Response" },
  { value: "reviewer_2", label: "Reviewer Reconciliation" },
  { value: "arbitrator", label: "Arbitrator" },
] as const;

type StageFilterValue = (typeof STAGE_OPTIONS)[number]["value"];

export default function CompletedJobs() {
  const [currentPage, setCurrentPage] = useState(1);
  const [searchQuery, setSearchQuery] = useState("");
  const [debouncedSearchQuery, setDebouncedSearchQuery] = useState("");
  const [stageFilter, setStageFilter] = useState<StageFilterValue>("");
  const [stageDropdownOpen, setStageDropdownOpen] = useState(false);
  const sectionRef = useRef<HTMLElement>(null);
  const rowsRef = useRef<HTMLDivElement>(null);
  const stageDropdownRef = useRef<HTMLDivElement>(null);
  const { reducedMotion } = useMotionContext();

  const {
    data: response,
    isLoading,
    isFetching,
    isError,
    error,
  } = useCompletedJobs({
    page: currentPage,
    pageSize: JOBS_PER_PAGE,
    search: debouncedSearchQuery || undefined,
    stage: stageFilter || undefined,
  });

  const jobs = response?.results ?? [];
  const totalCount = response?.count ?? 0;
  const totalPages = Math.ceil(totalCount / JOBS_PER_PAGE);
  const hasLoadedOnce = response != null;
  const showTableSkeleton =
    (isLoading && !hasLoadedOnce) || (isFetching && hasLoadedOnce);

  const debouncedUpdateSearch = useMemo(
    () =>
      debounce((value: string) => {
        setDebouncedSearchQuery(value.trim());
      }, SEARCH_DEBOUNCE_MS),
    [setDebouncedSearchQuery]
  );

  useEffect(() => {
    return () => {
      debouncedUpdateSearch.cancel();
    };
  }, [debouncedUpdateSearch]);

  // Close stage dropdown on outside click
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        stageDropdownRef.current &&
        !stageDropdownRef.current.contains(event.target as Node)
      ) {
        setStageDropdownOpen(false);
      }
    }
    if (stageDropdownOpen) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [stageDropdownOpen]);

  useEffect(() => {
    if (isLoading || isError) return;
    sectionStaggerIn(sectionRef.current, reducedMotion);
  }, [isLoading, isError, reducedMotion, currentPage]);

  useFlipAnimation(rowsRef, [jobs, currentPage, reducedMotion], {
    disabled: reducedMotion,
  });

  const handlePageChange = (page: number) => {
    if (page >= 1 && page <= totalPages) {
      setCurrentPage(page);
    }
  };

  return (
    <section className="space-y-4" ref={sectionRef}>
      <div className="flex items-center justify-between gap-4">
        <h2 className="text-lg font-bold text-[#101828]">Completed Jobs</h2>
        <div className="flex w-full max-w-md items-stretch rounded-[10px] border border-[#EAECF0] bg-white">
          <div className="relative flex min-w-0 flex-1 items-center overflow-hidden rounded-l-[10px]">
            <Search className="pointer-events-none absolute left-4 h-4 w-4 shrink-0 text-[#667085]" />
            <Input
              placeholder="Search jobs"
              value={searchQuery}
              onChange={(e) => {
                const value = e.target.value;
                setSearchQuery(value);
                setCurrentPage(1);
                debouncedUpdateSearch(value);
              }}
              className="h-10 border-0 bg-transparent py-2.5 pr-4 pl-10 text-sm text-[#101828] shadow-none placeholder:text-[#667085] focus-visible:ring-0 focus-visible:ring-offset-0"
            />
          </div>
          <div
            className="relative flex shrink-0 overflow-visible rounded-r-[10px] border-l border-[#EAECF0]"
            ref={stageDropdownRef}
          >
            <Button
              type="button"
              onClick={() => setStageDropdownOpen((open) => !open)}
              className="h-10 min-w-0 gap-2 rounded-r-[10px] border-0 bg-[#F9FAFB] px-4 text-sm font-medium text-[#344054] shadow-none hover:bg-[#F3F4F6]"
              aria-expanded={stageDropdownOpen}
              aria-haspopup="listbox"
            >
              <span className="truncate">
                {STAGE_OPTIONS.find((o) => o.value === stageFilter)?.label ??
                  "Stage"}
              </span>
              <ChevronDown
                className={cn(
                  "h-4 w-4 shrink-0 text-[#344054] transition-transform",
                  stageDropdownOpen && "rotate-180"
                )}
              />
            </Button>
            <div
              className={cn(
                "absolute top-full right-0 z-50 mt-1.5 min-w-[180px] rounded-[10px] border border-[#EAECF0] bg-white py-1 shadow-[0_4px_6px_-1px_rgba(0,0,0,0.1),0_2px_4px_-2px_rgba(0,0,0,0.1)] transition-[opacity,transform] duration-150",
                stageDropdownOpen
                  ? "pointer-events-auto translate-y-0 opacity-100"
                  : "pointer-events-none -translate-y-1 opacity-0"
              )}
              role="listbox"
              aria-hidden={!stageDropdownOpen}
            >
              {STAGE_OPTIONS.map((option) => (
                <button
                  key={option.value || "all"}
                  type="button"
                  role="option"
                  aria-selected={stageFilter === option.value}
                  onClick={() => {
                    setStageFilter(option.value);
                    setCurrentPage(1);
                    setStageDropdownOpen(false);
                  }}
                  className={cn(
                    "w-full px-4 py-2.5 text-left text-sm transition-colors",
                    stageFilter === option.value
                      ? "bg-[#F2FAF7] font-medium text-[#101828]"
                      : "text-[#344054] hover:bg-[#F9FAFB]"
                  )}
                >
                  {option.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      <div
        className="motion-fade-in overflow-hidden rounded-2xl border border-[#EAECF0] bg-white pb-6"
        data-motion-item
      >
        <div className="grid w-full grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1.5fr)_minmax(0,1fr)] border-b border-[#EAECF0] bg-[#F9FAFB] px-6 py-3 text-xs font-semibold tracking-wide text-[#667085] uppercase">
          <div>Job Name</div>
          <div>Languages</div>
          <div>Stage</div>
          <div>Completed on</div>
        </div>

        <div
          className="divide-y divide-[#EAECF0] text-sm text-[#101828]"
          ref={rowsRef}
        >
          {isError && !hasLoadedOnce ? (
            <div className="px-6 py-12 text-center text-sm text-red-600">
              {error instanceof Error
                ? error.message
                : "Failed to load completed jobs"}
            </div>
          ) : showTableSkeleton ? (
            <CompletedJobsSkeletonRows rowCount={Math.max(jobs.length, 5)} />
          ) : jobs.length > 0 ? (
            jobs.map((job) => (
              <CompletedJobsRow
                key={job.id}
                flipKey={String(job.id)}
                id={job.id}
                jobName={job.jobName}
                languages={job.languages}
                stage={job.stage}
                completedOn={job.completedOn}
              />
            ))
          ) : (
            <div className="px-6 py-12 text-center text-sm text-[#667085]">
              No jobs found.
            </div>
          )}
        </div>

        {totalPages > 0 && (
          <div className="mt-6">
            <Pagination>
              <PaginationContent>
                <PaginationItem>
                  <PaginationFirst
                    onClick={() => handlePageChange(1)}
                    disabled={currentPage === 1}
                  />
                </PaginationItem>
                <PaginationItem>
                  <PaginationPrevious
                    onClick={() => handlePageChange(currentPage - 1)}
                    disabled={currentPage === 1}
                  />
                </PaginationItem>
                {Array.from({ length: totalPages }, (_, i) => i + 1).map(
                  (page) => (
                    <PaginationItem key={page}>
                      <PaginationLink
                        isActive={currentPage === page}
                        onClick={() => handlePageChange(page)}
                      >
                        {page}
                      </PaginationLink>
                    </PaginationItem>
                  )
                )}
                <PaginationItem>
                  <PaginationNext
                    onClick={() => handlePageChange(currentPage + 1)}
                    disabled={currentPage === totalPages}
                  />
                </PaginationItem>
                <PaginationItem>
                  <PaginationLast
                    onClick={() => handlePageChange(totalPages)}
                    disabled={currentPage === totalPages}
                  />
                </PaginationItem>
              </PaginationContent>
            </Pagination>
          </div>
        )}
      </div>
    </section>
  );
}

type CompletedJobsSkeletonRowsProps = {
  rowCount: number;
};

function CompletedJobsSkeletonRows({
  rowCount,
}: CompletedJobsSkeletonRowsProps) {
  return (
    <>
      {Array.from({ length: rowCount }, (_, i) => (
        <div
          key={`completed-jobs-skeleton-${i}`}
          className="grid w-full grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1.5fr)_minmax(0,1fr)] items-center px-6 py-4"
        >
          <div className="pr-4">
            <div className="h-4 w-4/5 animate-pulse rounded bg-[#EAECEF]" />
          </div>
          <div className="h-4 w-3/4 animate-pulse rounded bg-[#EAECEF]" />
          <div className="h-4 w-5/6 animate-pulse rounded bg-[#EAECEF]" />
          <div className="h-4 w-2/3 animate-pulse rounded bg-[#EAECEF]" />
        </div>
      ))}
    </>
  );
}

type CompletedJobsRowProps = {
  flipKey: string;
  id: string | number;
  jobName: string;
  languages: string;
  stage: string;
  completedOn: string;
};

function CompletedJobsRow({
  flipKey,
  id,
  jobName,
  languages,
  stage,
  completedOn,
}: CompletedJobsRowProps) {
  return (
    <Link
      href={`/vendor/completed/job/${id}`}
      className="motion-hover-lift grid w-full cursor-pointer grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1.5fr)_minmax(0,1fr)] items-center px-6 py-4 transition-colors hover:bg-[#F2FAF7]"
      data-flip-key={flipKey}
    >
      <div className="pr-4">
        <p className="font-medium text-[#101828]">{jobName}</p>
      </div>
      <div className="text-[#667085]">{languages}</div>
      <div className="text-[#667085]">{stage}</div>
      <div className="text-[#667085]">{completedOn}</div>
    </Link>
  );
}
