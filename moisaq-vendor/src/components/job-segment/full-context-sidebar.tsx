"use client";

import { useCallback, useEffect, useRef } from "react";
import { AlertCircle, Inbox, SearchX, X } from "lucide-react";
import { Input } from "@/components/ui/input";
import { ContextRow } from "@/types";
import { cn } from "@/utils/cn";

export interface FullContextSidebarProps {
  open: boolean;
  onClose: () => void;
  currentSegmentNumber: number;
  contextRows?: ContextRow[];
  isLoading?: boolean;
  isError?: boolean;
  hasNextPage?: boolean;
  isFetchingNextPage?: boolean;
  searchSource?: string;
  searchTarget?: string;
  onSearchSourceChange?: (value: string) => void;
  onSearchTargetChange?: (value: string) => void;
  onLoadMore?: () => void;
  onSegmentClick?: (segmentOrder: number) => void;
}

const DEFAULT_CONTEXT_ROWS: ContextRow[] = [];

export function FullContextSidebar({
  open,
  onClose,
  currentSegmentNumber,
  contextRows = DEFAULT_CONTEXT_ROWS,
  isLoading = false,
  isError = false,
  hasNextPage = false,
  isFetchingNextPage = false,
  searchSource = "",
  searchTarget = "",
  onSearchSourceChange,
  onSearchTargetChange,
  onLoadMore,
  onSegmentClick,
}: FullContextSidebarProps) {
  const asideRef = useRef<HTMLElement>(null);
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const activeRowRef = useRef<HTMLTableRowElement>(null);
  const autoScrollLockRef = useRef(false);
  const previousOpenRef = useRef(open);
  // Tracks whether we've already auto-centered the active row for the current
  // open/segment. Prevents pagination-driven contextRows updates (infinite
  // scroll) from snapping the scroll back to the active row while the user is
  // scrolling. Reset when the sidebar (re)opens or the segment changes.
  const hasCenteredRef = useRef(false);

  const handleScroll = useCallback(() => {
    const container = scrollContainerRef.current;
    if (!container || !onLoadMore) return;
    if (autoScrollLockRef.current) return;
    if (isLoading || isFetchingNextPage || !hasNextPage) return;

    const distanceToBottom =
      container.scrollHeight - container.scrollTop - container.clientHeight;

    if (distanceToBottom <= 120) {
      onLoadMore();
    }
  }, [hasNextPage, isFetchingNextPage, isLoading, onLoadMore]);

  const centerActiveRow = useCallback((behavior: ScrollBehavior = "auto") => {
      const container = scrollContainerRef.current;
      const activeRow = activeRowRef.current;

      if (!container || !activeRow || container.clientHeight === 0) return;

      const containerRect = container.getBoundingClientRect();
      const rowRect = activeRow.getBoundingClientRect();
      const stickyHeader = container.querySelector("thead");
      const stickyHeaderHeight = stickyHeader?.clientHeight ?? 0;
      const viewportHeight = container.clientHeight - stickyHeaderHeight;

      if (viewportHeight <= 0) return;

      const rowCenter =
        container.scrollTop +
        (rowRect.top - containerRect.top) +
        rowRect.height / 2;
      const targetScrollTop =
        rowCenter - stickyHeaderHeight - viewportHeight / 2;
      const maxScrollTop = Math.max(
        0,
        container.scrollHeight - container.clientHeight
      );
      const nextScrollTop = Math.min(
        Math.max(0, targetScrollTop),
        maxScrollTop
      );

      autoScrollLockRef.current = true;
      container.scrollTo({
        top: nextScrollTop,
        behavior,
      });

      window.setTimeout(() => {
        autoScrollLockRef.current = false;
      }, behavior === "smooth" ? 350 : 50);
    }, []);

  useEffect(() => {
    if (!open) return;
    handleScroll();
  }, [open, contextRows.length, handleScroll]);

  useEffect(() => {
    if (!open) return;
    if (isLoading || isFetchingNextPage) return;
    if (searchSource.trim() || searchTarget.trim()) return;

    const hasActiveRow = contextRows.some(
      (row) => row.index === currentSegmentNumber
    );

    if (!hasActiveRow && hasNextPage) {
      onLoadMore?.();
    }
  }, [
    contextRows,
    currentSegmentNumber,
    hasNextPage,
    isFetchingNextPage,
    isLoading,
    onLoadMore,
    open,
    searchSource,
    searchTarget,
  ]);

  // Allow exactly one auto-center when the sidebar (re)opens or the segment
  // under review changes. Runs before the centering effect below so a shared
  // dependency change (open / currentSegmentNumber) re-arms centering first.
  useEffect(() => {
    hasCenteredRef.current = false;
  }, [open, currentSegmentNumber]);

  useEffect(() => {
    const wasOpen = previousOpenRef.current;
    previousOpenRef.current = open;

    if (!open) return;
    // Already centered for this open/segment — don't fight the user's scroll
    // when later pages are appended via infinite scroll.
    if (hasCenteredRef.current) return;

    const hasActiveRow = contextRows.some(
      (row) => row.index === currentSegmentNumber
    );
    // Active row not loaded yet (still paginating to find it); wait for the
    // next contextRows update rather than centering on a missing row.
    if (!hasActiveRow) return;

    if (!wasOpen) {
      hasCenteredRef.current = true;
      const frameId = window.requestAnimationFrame(() => {
        centerActiveRow("auto");
      });
      const timeoutId = window.setTimeout(() => {
        centerActiveRow("auto");
      }, 250);

      return () => {
        window.cancelAnimationFrame(frameId);
        window.clearTimeout(timeoutId);
      };
    }

    hasCenteredRef.current = true;
    centerActiveRow("auto");
  }, [centerActiveRow, contextRows, currentSegmentNumber, open]);

  useEffect(() => {
    if (!open) return;

    const aside = asideRef.current;
    if (!aside) return;

    const handleTransitionEnd = (event: TransitionEvent) => {
      if (event.propertyName !== "width") return;
      centerActiveRow("auto");
    };

    aside.addEventListener("transitionend", handleTransitionEnd);

    return () => {
      aside.removeEventListener("transitionend", handleTransitionEnd);
    };
  }, [centerActiveRow, open]);

  const hasSearchFilters = Boolean(searchSource.trim() || searchTarget.trim());
  const isEmpty = !isLoading && contextRows.length === 0;

  const emptyState = isError
    ? {
        icon: AlertCircle,
        iconClass: "text-[#E5484D]",
        iconWrapClass: "bg-[#E5484D14]",
        title: "Couldn't load context",
        description:
          "Something went wrong while loading the surrounding segments. Please try again.",
      }
    : hasSearchFilters
      ? {
          icon: SearchX,
          iconClass: "text-[#081F4066]",
          iconWrapClass: "bg-[#081F4008]",
          title: "No matching segments",
          description: "Try adjusting or clearing your search terms.",
        }
      : {
          icon: Inbox,
          iconClass: "text-[#081F4066]",
          iconWrapClass: "bg-[#081F4008]",
          title: "No context data found",
          description: "There are no surrounding segments to show for this job.",
        };
  const EmptyStateIcon = emptyState.icon;

  return (
    <aside
      ref={asideRef}
      className={cn(
        "flex h-full shrink-0 flex-col overflow-hidden bg-white transition-[width,opacity,transform] duration-[var(--motion-base)] ease-[var(--motion-spring-soft)]",
        open
          ? "w-[420px] translate-x-0 border-r border-[#081F400D] opacity-100"
          : "pointer-events-none w-0 -translate-x-4 border-r border-transparent opacity-0"
      )}
      role="dialog"
      aria-label="Full context"
      aria-labelledby="full-context-title"
      aria-hidden={!open}
    >
      {/* Header */}
      <div className="flex shrink-0 items-center justify-between border-b border-[#081F400D] px-5 py-4">
        <h2
          id="full-context-title"
          className="text-[15px] font-semibold text-[#081F40]"
        >
          Full Context
        </h2>
        <button
          type="button"
          onClick={onClose}
          className="flex h-8 w-8 items-center justify-center rounded-md text-[#081F40] transition-colors hover:bg-[#081F400A]"
          aria-label="Close full context"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Search inputs */}
      <div className="flex shrink-0 flex-col gap-3 px-5 py-4">
        <Input
          type="search"
          placeholder="Search source"
          value={searchSource}
          onChange={(e) => onSearchSourceChange?.(e.target.value)}
          className="h-9 rounded-lg border-[#081F4014] bg-white text-[13px] text-[#081F40] placeholder:text-[#081F4080]"
        />
        <Input
          type="search"
          placeholder="Search target"
          value={searchTarget}
          onChange={(e) => onSearchTargetChange?.(e.target.value)}
          className="h-9 rounded-lg border-[#081F4014] bg-white text-[13px] text-[#081F40] placeholder:text-[#081F4080]"
        />
      </div>

      {/* Table */}
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
        <div
          ref={scrollContainerRef}
          onScroll={handleScroll}
          className="flex h-full flex-col overflow-auto px-5 pb-5"
          data-lenis-prevent
        >
          {isLoading ? (
            <div className="space-y-2 py-4">
              {[1, 2, 3, 4, 5].map((i) => (
                <div
                  key={i}
                  className="flex gap-3 border-b border-[#081F4008] pb-2"
                >
                  <div className="h-4 w-6 animate-pulse rounded bg-[#081F4014]" />
                  <div className="h-4 flex-1 animate-pulse rounded bg-[#081F4014]" />
                  <div className="h-4 flex-1 animate-pulse rounded bg-[#081F4014]" />
                </div>
              ))}
            </div>
          ) : isEmpty ? (
            <div className="flex flex-1 flex-col items-center justify-center gap-3 px-6 py-12 text-center">
              <div
                className={cn(
                  "flex h-12 w-12 items-center justify-center rounded-full",
                  emptyState.iconWrapClass
                )}
              >
                <EmptyStateIcon className={cn("h-6 w-6", emptyState.iconClass)} />
              </div>
              <div className="space-y-1">
                <p className="text-[14px] font-semibold text-[#081F40]">
                  {emptyState.title}
                </p>
                <p className="mx-auto max-w-[260px] text-[13px] leading-relaxed text-[#081F4080]">
                  {emptyState.description}
                </p>
              </div>
            </div>
          ) : (
            <table className="w-full border-collapse text-left">
              <thead className="sticky top-0 z-10 bg-[#F7F8F9]">
                <tr>
                  <th className="border-b border-[#081F4014] px-3 py-2.5 text-[12px] font-semibold text-[#081F40]">
                    #
                  </th>
                  <th className="border-b border-[#081F4014] px-3 py-2.5 text-[12px] font-semibold text-[#081F40]">
                    Source
                  </th>
                  <th className="border-b border-[#081F4014] px-3 py-2.5 text-[12px] font-semibold text-[#081F40]">
                    Target
                  </th>
                </tr>
              </thead>
              <tbody>
                {contextRows.map((row) => {
                  const isActive = row.index === currentSegmentNumber;
                  return (
                    <tr
                      key={row.index}
                      ref={isActive ? activeRowRef : null}
                      role={onSegmentClick ? "button" : undefined}
                      tabIndex={onSegmentClick ? 0 : undefined}
                      onClick={() => onSegmentClick?.(row.index)}
                      onKeyDown={(e) => {
                        if (!onSegmentClick) return;
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          onSegmentClick(row.index);
                        }
                      }}
                      className={cn(
                        "border-b border-[#081F4008] transition-colors",
                        isActive &&
                          "border-l-4 border-l-[#1FAA73] bg-[#E8F5E9]",
                        onSegmentClick && "cursor-pointer hover:bg-[#081F4008]"
                      )}
                    >
                      <td className="px-3 py-2.5 text-[12px] font-medium whitespace-nowrap text-[#081F40]">
                        {row.index}
                      </td>
                      <td className="px-3 py-2.5 text-[12px] leading-relaxed text-[#081F40]">
                        {row.source}
                      </td>
                      <td className="px-3 py-2.5 text-[12px] leading-relaxed text-[#081F40]">
                        {row.target}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
          {!isLoading && contextRows.length > 0 && (
            <div className="py-3 text-center text-[12px] text-[#081F4080]">
              {isFetchingNextPage
                ? "Loading more..."
                : hasNextPage
                  ? "Scroll for more"
                  : "End of results"}
            </div>
          )}
        </div>
      </div>
    </aside>
  );
}
