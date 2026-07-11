"use client"

/**
 * Skeleton for Workflow Analytics section — matches WorkflowAnalyticsSection UI:
 * Workflow summary (3 cards), Workflow progress (5 stage cards), Analytics charts (3 cards).
 */

import { Skeleton } from "@/components/ui/skeleton"

const cardBorder = "1px solid rgba(15, 23, 42, 0.08)"
const cardBg = "rgba(255, 255, 255, 0.96)"
const summaryCardBg = "rgba(15, 23, 42, 0.02)"

export function WorkflowAnalyticsSkeleton() {
  return (
    <div className="space-y-4" style={{ fontFamily: "Inter, sans-serif" }}>
      {/* Workflow summary — 3 cards */}
      <section>
        <h2 className="mb-3 px-1 text-[14px] font-semibold text-[#081F40]">
          Workflow summary
        </h2>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          {/* TOTAL ERRORS */}
          <div
            className="rounded-2xl border shadow-[0_1px_0_rgba(15,23,42,0.02)]"
            style={{
              borderColor: "rgba(15, 23, 42, 0.08)",
              backgroundColor: summaryCardBg,
              padding: 20,
              minHeight: 138,
            }}
          >
            <div className="space-y-4">
              <Skeleton className="h-3 w-20 rounded" />
              <div className="space-y-2">
                <Skeleton className="h-5 w-14 rounded" />
                <Skeleton className="h-3 w-24 rounded" />
              </div>
            </div>
          </div>
          {/* QUALITY SCORE */}
          <div
            className="rounded-2xl border shadow-[0_1px_0_rgba(15,23,42,0.02)]"
            style={{
              borderColor: "rgba(15, 23, 42, 0.08)",
              backgroundColor: summaryCardBg,
              padding: 20,
              minHeight: 138,
            }}
          >
            <div className="space-y-4">
              <Skeleton className="h-3 w-24 rounded" />
              <div className="flex items-center justify-between gap-4">
                <Skeleton className="h-5 w-14 rounded" />
                <Skeleton className="h-6 w-12 rounded-full" />
              </div>
            </div>
          </div>
          {/* WORKFLOW PROGRESS */}
          <div
            className="rounded-2xl border shadow-[0_1px_0_rgba(15,23,42,0.02)]"
            style={{
              borderColor: "rgba(15, 23, 42, 0.08)",
              backgroundColor: summaryCardBg,
              padding: 20,
              minHeight: 138,
            }}
          >
            <div className="space-y-4">
              <Skeleton className="h-3 w-28 rounded" />
              <div className="flex items-center justify-between gap-4">
                <Skeleton className="h-5 w-14 rounded" />
                <Skeleton className="h-6 w-20 rounded-full" />
              </div>
              <Skeleton className="h-[6px] w-full rounded-full" />
            </div>
          </div>
        </div>
      </section>

      {/* Workflow progress — 5 stage cards */}
      <section>
        <h2 className="mb-3 px-1 text-[14px] font-semibold text-[#081F40]">
          Workflow progress
        </h2>
        <div className="flex flex-wrap items-stretch justify-center gap-0">
          {[1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="flex min-w-0 flex-1 items-stretch">
              <div
                className="flex min-w-0 flex-1 flex-col overflow-hidden rounded-2xl border bg-white"
                style={{
                  border: cardBorder,
                  backgroundColor: cardBg,
                }}
              >
                <div className="flex items-center gap-2 border-b border-[rgba(15,23,42,0.06)] px-4 py-3">
                  <Skeleton className="h-2.5 w-2.5 rounded-full" />
                  <Skeleton className="h-3 w-20 rounded" />
                </div>
                <div className="flex flex-1 flex-col justify-between gap-5 px-4 py-4">
                  <div className="space-y-3">
                    <Skeleton className="h-4 w-28 rounded" />
                    <Skeleton className="h-3 w-36 rounded" />
                  </div>
                  <div className="flex items-center justify-between gap-3">
                    <Skeleton className="h-7 w-14 rounded-full" />
                    <Skeleton className="h-7 w-20 rounded-full" />
                  </div>
                </div>
              </div>
              {i < 5 && (
                <div
                  className="flex-shrink-0 self-center"
                  style={{
                    width: 28,
                    height: 1,
                    backgroundColor: "rgba(15, 23, 42, 0.08)",
                  }}
                />
              )}
            </div>
          ))}
        </div>

        {/* Analytics charts — 3 cards */}
        <div className="mt-6 grid grid-cols-1 gap-4 xl:grid-cols-3">
          {/* Workflow audit card */}
          <div
            className="flex flex-col rounded-2xl border bg-white p-5"
            style={{
              border: cardBorder,
            }}
          >
            <div className="space-y-5">
              <Skeleton className="h-4 w-24 rounded" />
              <div className="space-y-3">
                {[1, 2, 3].map((j) => (
                  <div
                    key={j}
                    className="flex items-center justify-between gap-4"
                    style={{
                      borderTop: j > 1 ? "1px solid rgba(15, 23, 42, 0.06)" : undefined,
                      paddingTop: j > 1 ? 12 : 0,
                    }}
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <Skeleton className="h-2 w-2 flex-shrink-0 rounded-full" />
                      <Skeleton className="h-4 w-20 rounded" />
                    </div>
                    <Skeleton className="h-4 w-6 rounded" />
                  </div>
                ))}
              </div>
            </div>
            <div className="mt-6 flex justify-center">
              <Skeleton className="h-40 w-40 rounded-full" />
            </div>
          </div>

          {/* Error taxonomy card */}
          <div
            className="flex flex-col rounded-2xl border bg-white p-5"
            style={{
              border: cardBorder,
            }}
          >
            <div className="space-y-5">
              <div className="flex items-center justify-between gap-4">
                <Skeleton className="h-4 w-28 rounded" />
                <Skeleton className="h-4 w-24 rounded" />
              </div>
              <div className="space-y-3">
                {[1, 2, 3].map((j) => (
                  <div
                    key={j}
                    className="flex items-center justify-between gap-4"
                    style={{
                      borderTop: j > 1 ? "1px solid rgba(15, 23, 42, 0.06)" : undefined,
                      paddingTop: j > 1 ? 12 : 0,
                    }}
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <Skeleton className="h-2 w-2 flex-shrink-0 rounded-full" />
                      <Skeleton className="h-4 w-24 rounded" />
                    </div>
                    <Skeleton className="h-4 w-6 rounded" />
                  </div>
                ))}
              </div>
            </div>
            <div className="mt-6 flex justify-center">
              <Skeleton className="h-40 w-40 rounded-full" />
            </div>
          </div>

          {/* Severity profile card */}
          <div
            className="flex flex-col rounded-2xl border bg-white p-5"
            style={{
              border: cardBorder,
            }}
          >
            <div className="space-y-5">
              <Skeleton className="h-4 w-28 rounded" />
              <div className="space-y-3">
                {[1, 2, 3].map((j) => (
                  <div
                    key={j}
                    className="flex items-center justify-between gap-4"
                    style={{
                      borderTop: j > 1 ? "1px solid rgba(15, 23, 42, 0.06)" : undefined,
                      paddingTop: j > 1 ? 12 : 0,
                    }}
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <Skeleton className="h-2 w-2 flex-shrink-0 rounded-full" />
                      <Skeleton className="h-4 w-16 rounded" />
                    </div>
                    <Skeleton className="h-4 w-6 rounded" />
                  </div>
                ))}
              </div>
            </div>
            <div className="mt-6 flex justify-center">
              <Skeleton className="h-40 w-40 rounded-full" />
            </div>
          </div>
        </div>
      </section>
    </div>
  )
}
