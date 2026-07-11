"use client"

/**
 * Error taxonomy sidebar — slides in from the right when user clicks "View breakdown".
 * Matches Figma: https://www.figma.com/design/8V597fwCCb9rTZYtca75c8/PM-Portal?node-id=153-2739
 * Data comes from job details API: workflow_graph_data[stage].error_taxonomy_details
 */

import { useState, useMemo, useEffect } from "react"
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"
import { ChevronDown, ChevronRight } from "lucide-react"

/** API shape: category name -> subcategory name -> count */
export type ErrorTaxonomyDetails = Record<string, Record<string, number>>

const TAXONOMY_COLORS: Record<string, string> = {
  Accuracy: "#FF9800",
  Terminology: "#22A579",
  Style: "#3B00ED",
  Other: "#EF4444",
}

const TAXONOMY_SUB_COLORS: Record<string, string[]> = {
  Accuracy: ["#FF9800", "#FFB74D", "#FFCC80", "#FFE0B2"],
  Terminology: ["#22A579", "#4DB6A3", "#80CBC4", "#B2DFDB"],
  Style: ["#3B00ED", "#6B4CFF", "#9B7FFF", "#C4B0FF"],
  Other: ["#EF4444", "#F87171", "#FCA5A5", "#FECACA"],
}

function toId(label: string): string {
  return label.toLowerCase().replace(/\s+/g, "_").replace(/[^a-z0-9_]/g, "")
}

/** Build sidebar categories from API error_taxonomy_details */
function buildCategoriesFromApi(details: ErrorTaxonomyDetails | null): Array<{
  id: string
  label: string
  count: number
  color: string
  subCategories: Array<{ label: string; count: number; color: string }>
}> {
  if (!details || typeof details !== "object") return []

  return Object.entries(details).map(([category, subCounts]) => {
    const subEntries = typeof subCounts === "object" && subCounts !== null && !Array.isArray(subCounts)
      ? Object.entries(subCounts).filter(([, count]) => typeof count === "number")
      : []
    const subColors = TAXONOMY_SUB_COLORS[category] ?? ["#9CA3AF", "#D1D5DB", "#E5E7EB", "#F3F4F6"]
    const mainColor = TAXONOMY_COLORS[category] ?? "#9CA3AF"
    const subCategories = subEntries.map(([subLabel, count], i) => ({
      label: subLabel,
      count,
      color: subColors[i % subColors.length] ?? mainColor,
    }))
    const count = subCategories.reduce((sum, s) => sum + s.count, 0)
    return {
      id: toId(category),
      label: category,
      count,
      color: mainColor,
      subCategories,
    }
  })
}

interface ErrorTaxonomySidebarProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** From workflow_graph_data[stage].error_taxonomy_details for the selected stage */
  errorTaxonomyDetails?: ErrorTaxonomyDetails | null
}

function DonutChart({
  segments,
  size = 200,
}: {
  segments: Array<{ color: string; value: number }>
  size?: number
}) {
  const total = segments.reduce((s, seg) => s + seg.value, 0)
  if (total === 0) return null

  const strokeWidth = 24
  const r = (size - strokeWidth) / 2
  const cx = size / 2
  const circumference = 2 * Math.PI * r
  let offset = 0

  return (
    <div className="relative flex-shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="transform -rotate-90">
        <circle
          cx={cx}
          cy={cx}
          r={r}
          fill="transparent"
          stroke="rgba(8, 31, 64, 0.06)"
          strokeWidth={strokeWidth}
        />
        {segments.map((seg, idx) => {
          const pct = seg.value / total
          const dashArray = `${pct * circumference} ${circumference}`
          const dashOffset = -offset
          offset += pct * circumference

          return (
            <circle
              key={idx}
              cx={cx}
              cy={cx}
              r={r}
              fill="transparent"
              stroke={seg.color}
              strokeWidth={strokeWidth}
              strokeDasharray={dashArray}
              strokeDashoffset={dashOffset}
              strokeLinecap="butt"
            />
          )
        })}
      </svg>
    </div>
  )
}

export function ErrorTaxonomySidebar({
  open,
  onOpenChange,
  errorTaxonomyDetails = null,
}: ErrorTaxonomySidebarProps) {
  const categories = useMemo(
    () => buildCategoriesFromApi(errorTaxonomyDetails ?? null),
    [errorTaxonomyDetails]
  )

  const [expandedIds, setExpandedIds] = useState<Set<string>>(new Set())

  // When categories change (e.g. different stage or data loaded), expand all
  useEffect(() => {
    if (categories.length > 0) {
      setExpandedIds(new Set(categories.map((c) => c.id)))
    }
  }, [categories])

  const toggleExpanded = (id: string) => {
    setExpandedIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  // Build donut segments from API categories + sub-categories
  const donutSegments = useMemo(
    () =>
      categories.flatMap((cat) =>
        cat.subCategories.map((sub) => ({ color: sub.color, value: sub.count }))
      ),
    [categories]
  )

  const hasData = categories.length > 0

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        side="right"
        className="flex flex-col w-full sm:max-w-[400px] overflow-y-auto p-0"
        style={{
          fontFamily: "Inter, sans-serif",
          borderLeft: "1px solid rgba(8, 31, 64, 0.06)",
        }}
      >
        <SheetHeader className="px-6 pt-6 pb-4 border-b border-[rgba(8,31,64,0.06)]">
          <SheetTitle
            className="text-left text-[16px] font-semibold text-[#081F40]"
            style={{ letterSpacing: "-0.01em", lineHeight: 1.21 }}
          >
            Error taxonomy
          </SheetTitle>
        </SheetHeader>

        <div className="flex-1 overflow-y-auto px-6 py-4 space-y-6 bg-white">
          {!hasData ? (
            <p
              className="text-[13px] text-[rgba(8,31,64,0.6)]"
              style={{ lineHeight: 1.21 }}
            >
              No error taxonomy data for this stage.
            </p>
          ) : (
            <>
              {/* Error categories with expand/collapse — from API error_taxonomy_details */}
              <div className="flex flex-col gap-0">
                {categories.map((cat) => {
                  const isExpanded = expandedIds.has(cat.id)
                  return (
                    <div key={cat.id}>
                      <button
                        type="button"
                        onClick={() => toggleExpanded(cat.id)}
                        className="flex items-center justify-between w-full py-3 text-left rounded-lg px-1 -mx-1 transition-colors bg-transparent hover:bg-[rgba(8,31,64,0.04)]"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          {isExpanded ? (
                            <ChevronDown
                              className="flex-shrink-0 w-4 h-4 text-[rgba(8,31,64,0.6)]"
                              strokeWidth={2}
                            />
                          ) : (
                            <ChevronRight
                              className="flex-shrink-0 w-4 h-4 text-[rgba(8,31,64,0.6)]"
                              strokeWidth={2}
                            />
                          )}
                          <div
                            className="rounded-full flex-shrink-0"
                            style={{ width: 8, height: 8, backgroundColor: cat.color }}
                          />
                          <span
                            className="font-normal text-[13px] truncate"
                            style={{
                              color: "rgba(8, 31, 64, 0.85)",
                              lineHeight: 1.21,
                              letterSpacing: "0.0107em",
                            }}
                          >
                            {cat.label}
                          </span>
                        </div>
                        <span
                          className="flex-shrink-0 text-[13px] font-normal ml-2"
                          style={{ color: "#081F40", lineHeight: 1.17 }}
                        >
                          {cat.count}
                        </span>
                      </button>
                      {isExpanded && (
                        <div className="pl-6 pr-2 pb-2 space-y-0">
                          {cat.subCategories.map((sub, i) => (
                            <div
                              key={sub.label}
                              className="flex items-center justify-between py-2.5"
                              style={{
                                borderTop:
                                  i > 0
                                    ? "1px solid rgba(8, 31, 64, 0.04)"
                                    : undefined,
                              }}
                            >
                              <div className="flex items-center gap-2 min-w-0">
                                <div
                                  className="rounded-full flex-shrink-0"
                                  style={{
                                    width: 8,
                                    height: 8,
                                    backgroundColor: sub.color,
                                  }}
                                />
                                <span
                                  className="text-[13px] font-normal truncate"
                                  style={{
                                    color: "rgba(8, 31, 64, 0.7)",
                                    lineHeight: 1.17,
                                    letterSpacing: "0.0107em",
                                  }}
                                >
                                  {sub.label}
                                </span>
                              </div>
                              <span
                                className="text-[13px] font-normal flex-shrink-0"
                                style={{ color: "#081F40", lineHeight: 1.17 }}
                              >
                                {sub.count}
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>

              {/* Donut chart */}
              <div className="flex flex-col items-center gap-4">
                <DonutChart segments={donutSegments} size={200} />
              </div>
            </>
          )}
        </div>
      </SheetContent>
    </Sheet>
  )
}
