"use client";

import { useState, useEffect, useRef, useCallback } from "react";
import { X, Loader2 } from "lucide-react";
import { cn } from "@/utils/cn";
import { useSegmentsIndex } from "@/hooks/use-segments-index";
import { toApiRole } from "@/services/segments-index-service";
import type { SegmentIndexFilter, SegmentIndexItem } from "@/services/segments-index-service";

export interface SegmentsSidebarProps {
  open: boolean;
  onClose: () => void;
  jobId: string;
  roleName: string;
  activeSegmentNumber?: number;
  onSegmentClick?: (segmentOrder: number) => void;
  /** "review" pre-selects the "remaining" filter (needs reviewer action) */
  mode?: "default" | "review";
  initialFilter?: SegmentIndexFilter;
  /** Controlled filter: when provided, the parent owns filter state. */
  filter?: SegmentIndexFilter;
  onFilterChange?: (filter: SegmentIndexFilter) => void;
}

const SKELETON_ROWS: { numW: string; labelW: string }[] = [
  { numW: "w-4", labelW: "w-[44px]" },
  { numW: "w-4", labelW: "w-[68px]" },
  { numW: "w-4", labelW: "w-[68px]" },
  { numW: "w-4", labelW: "w-[44px]" },
  { numW: "w-4", labelW: "w-[44px]" },
  { numW: "w-4", labelW: "w-[52px]" },
  { numW: "w-4", labelW: "w-[68px]" },
  { numW: "w-4", labelW: "w-[52px]" },
  { numW: "w-4", labelW: "w-[44px]" },
  { numW: "w-5", labelW: "w-[68px]" },
  { numW: "w-5", labelW: "w-[52px]" },
  { numW: "w-5", labelW: "w-[52px]" },
  { numW: "w-5", labelW: "w-[44px]" },
  { numW: "w-5", labelW: "w-[68px]" },
  { numW: "w-5", labelW: "w-[52px]" },
  { numW: "w-5", labelW: "w-[44px]" },
  { numW: "w-5", labelW: "w-[68px]" },
  { numW: "w-5", labelW: "w-[44px]" },
  { numW: "w-5", labelW: "w-[44px]" },
  { numW: "w-5", labelW: "w-[52px]" },
];

function SegmentsSidebarSkeleton() {
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 flex-col gap-[12px] pl-[20px] pr-[16px] py-[16px]">
        <div className="h-[32px] w-full animate-pulse rounded-[8px] bg-[#081F400A]" />
        <div className="flex gap-[10px]">
          <div className="h-[30px] w-[68px] animate-pulse rounded-[8px] bg-[#081F400A]" />
          <div className="h-[30px] w-[76px] animate-pulse rounded-[8px] bg-[#081F400A]" />
          <div className="h-[30px] w-[60px] animate-pulse rounded-[8px] bg-[#081F400A]" />
        </div>
      </div>
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden pl-[20px] pr-[16px] pb-4">
        {SKELETON_ROWS.map((row, i) => (
          <div key={i} className="flex shrink-0 items-center gap-3 px-[10px] py-[6px]">
            <div className={cn("h-[10px] shrink-0 animate-pulse rounded-[4px] bg-[#081F400A]", row.numW)} />
            <div className="flex items-center gap-2">
              <div className="h-[10px] w-[10px] shrink-0 animate-pulse rounded-full bg-[#081F400A]" />
              <div className={cn("h-[10px] animate-pulse rounded-[4px] bg-[#081F400A]", row.labelW)} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function getDotClass(errorSource: SegmentIndexItem["errorSource"]) {
  if (errorSource === "ai") return "bg-[#DC4444]";
  if (errorSource === "manual") return "bg-[#DC4444]";
  return "bg-[rgba(8,31,64,0.15)]";
}

function getRowLabel(seg: SegmentIndexItem) {
  if (seg.errorSource !== null) return `Error (${seg.errorCount})`;
  return "No error";
}

export function SegmentsSidebar({
  open,
  onClose,
  jobId,
  roleName,
  activeSegmentNumber = 1,
  onSegmentClick,
  mode = "default",
  initialFilter,
  filter: controlledFilter,
  onFilterChange,
}: SegmentsSidebarProps) {
  const isControlled = controlledFilter !== undefined && onFilterChange !== undefined;
  const defaultFilter: SegmentIndexFilter =
    initialFilter ?? (mode === "review" ? "remaining" : "all");
  const [uncontrolledFilter, setUncontrolledFilter] = useState<SegmentIndexFilter>(defaultFilter);
  const filter = isControlled ? controlledFilter : uncontrolledFilter;
  const setFilter = (next: SegmentIndexFilter) => {
    if (isControlled) onFilterChange(next);
    else setUncontrolledFilter(next);
  };
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const sentinelRef = useRef<HTMLDivElement>(null);

  // Reset filter (uncontrolled mode only) and search when mode or open changes.
  // In controlled mode, the parent owns filter resets.
  useEffect(() => {
    if (!isControlled) {
      setUncontrolledFilter(initialFilter ?? (mode === "review" ? "remaining" : "all"));
    }
    setSearch("");
    setDebouncedSearch("");
  }, [initialFilter, mode, open, isControlled]);

  // Debounce search input
  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => setDebouncedSearch(search), 300);
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [search]);

  const apiRole = toApiRole(roleName);

  const {
    data,
    isLoading,
    isFetching,
    isFetchingNextPage,
    hasNextPage,
    fetchNextPage,
  } = useSegmentsIndex(jobId, apiRole, filter, debouncedSearch, open);

  // Infinite scroll — fetch next page when sentinel scrolls into view
  const onSentinelIntersect = useCallback(
    (entries: IntersectionObserverEntry[]) => {
      if (entries[0]?.isIntersecting && hasNextPage && !isFetchingNextPage) {
        void fetchNextPage();
      }
    },
    [hasNextPage, isFetchingNextPage, fetchNextPage]
  );

  useEffect(() => {
    const el = sentinelRef.current;
    if (!el) return;
    const observer = new IntersectionObserver(onSentinelIntersect, { threshold: 0.1 });
    observer.observe(el);
    return () => observer.disconnect();
  }, [onSentinelIntersect]);

  // True while the user has typed but the debounce hasn't settled yet
  const isSearchPending = search !== debouncedSearch;
  // Show spinner only when the user is actively searching, not on filter changes
  const showSearchSpinner = isSearchPending || (isFetching && debouncedSearch.trim() !== "");

  const counts = data?.pages[0]?.counts;
  const allSegments = data?.pages.flatMap((p) => p.segments) ?? [];

  // Keep the last known counts so chips never flash "(0)" while a fetch is in-flight
  const stableCountsRef = useRef(counts);
  if (counts) stableCountsRef.current = counts;
  const displayCounts = stableCountsRef.current;

  const chips: { value: SegmentIndexFilter; label: string }[] = [
    { value: "all", label: displayCounts ? `All segments (${displayCounts.all})` : "All segments" },
    mode === "review"
      ? { value: "remaining", label: displayCounts ? `Needs review (${displayCounts.remaining})` : "Needs review" }
      : { value: "error", label: displayCounts ? `Segments with errors (${displayCounts.error})` : "Segments with errors" },
    { value: "no_error", label: displayCounts ? `Segments without errors (${displayCounts.no_error})` : "Segments without errors" },
  ];

  return (
    <aside
      className={cn(
        "flex h-full shrink-0 flex-col overflow-hidden bg-white transition-[width,opacity,transform] duration-[var(--motion-base)] ease-[var(--motion-spring-soft)]",
        open
          ? "w-[340px] translate-x-0 border-r border-[#081F400D] opacity-100"
          : "pointer-events-none w-0 -translate-x-4 border-r border-transparent opacity-0"
      )}
      role="dialog"
      aria-label="Segments"
      aria-hidden={!open}
    >
      {/* Header */}
      <div className="flex shrink-0 items-center justify-between bg-[#f8f8f9] px-5 py-3">
        <span className="text-[13px] font-semibold text-[#081F40]">Segments</span>
        <button
          type="button"
          onClick={onClose}
          className="flex h-5 w-5 items-center justify-center rounded text-[#081F40] transition-colors hover:bg-[#081F400A]"
          aria-label="Close segments sidebar"
        >
          <X className="h-4 w-4" />
        </button>
      </div>
      <div className="h-px shrink-0 bg-[#081F400D]" />

      {/* Search + filter chips — always visible */}
      <div className="flex shrink-0 flex-col gap-[12px] pl-[20px] pr-[16px] py-[16px]">
        <div className="flex h-[32px] w-full items-center gap-2 rounded-[8px] border border-[rgba(8,31,64,0.1)] px-[10px]">
          <input
            type="text"
            placeholder="Search source or target text…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="min-w-0 flex-1 bg-transparent text-[12px] font-medium tracking-[0.14px] text-[#081F40] placeholder:text-[rgba(8,31,64,0.5)] outline-none"
          />
          {showSearchSpinner && (
            <Loader2 className="h-3 w-3 shrink-0 animate-spin text-[rgba(8,31,64,0.3)]" />
          )}
        </div>
        <div className="flex flex-col items-start gap-[10px]">
          {chips.map((chip) => (
            <button
              key={chip.value}
              type="button"
              onClick={() => setFilter(chip.value)}
              className={cn(
                "flex h-[30px] shrink-0 items-center rounded-[8px] border px-[10px] text-[12px] font-normal tracking-[0.14px] whitespace-nowrap transition-colors",
                filter === chip.value
                  ? "border-[rgba(8,31,64,0.07)] bg-[#1faa73] text-white"
                  : "border-[rgba(8,31,64,0.07)] bg-[rgba(8,31,64,0.02)] text-[#506078]"
              )}
            >
              {chip.label}
            </button>
          ))}
        </div>
      </div>

      {/* List area — skeleton only on first load, list thereafter */}
      {isLoading && !data ? (
        <SegmentsSidebarSkeleton />
      ) : (
        <div
          className={cn(
            "flex min-h-0 flex-1 flex-col overflow-y-auto pl-[20px] pr-[16px] pb-4 transition-opacity duration-150",
            isFetching && !isFetchingNextPage ? "opacity-50" : "opacity-100"
          )}
          data-lenis-prevent
        >
            {allSegments.map((seg) => {
              const isActive = seg.segmentOrder === activeSegmentNumber;
              return (
                <div
                  key={seg.segmentOrder}
                  onClick={() => onSegmentClick?.(seg.segmentOrder)}
                  className={cn(
                    "flex items-center gap-3 rounded-[8px] px-[10px] py-[6px] transition-colors",
                    isActive
                      ? "border border-[#F4C7C7] bg-[#FEF3F3]"
                      : "cursor-pointer hover:bg-[#081F400A]"
                  )}
                >
                  <span className="w-[23px] shrink-0 text-[13px] font-medium leading-[18px] text-[rgba(8,31,64,0.8)]">
                    {seg.segmentOrder}
                  </span>
                  <div className="flex items-center gap-2">
                    <div
                      className={cn(
                        "h-[10px] w-[10px] shrink-0 rounded-full",
                        getDotClass(seg.errorSource)
                      )}
                    />
                    <span className="text-[12px] font-normal leading-[18px] tracking-[0.14px] text-[rgba(8,31,64,0.7)] whitespace-nowrap">
                      {getRowLabel(seg)}
                    </span>
                  </div>
                </div>
              );
            })}

            {allSegments.length === 0 && !isFetching && (
              <p className="py-6 text-center text-[12px] text-[rgba(8,31,64,0.4)]">
                No segments found.
              </p>
            )}

            {/* Sentinel — triggers next page fetch when scrolled into view */}
            <div ref={sentinelRef} className="h-1 w-full shrink-0" />
            {isFetchingNextPage && (
              <div className="flex items-center justify-center py-3">
                <Loader2 className="h-3.5 w-3.5 animate-spin text-[rgba(8,31,64,0.3)]" />
              </div>
            )}
        </div>
      )}
    </aside>
  );
}
