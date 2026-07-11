"use client"

import Image from "next/image"
import { Plus } from "lucide-react"

type QualityEmptyStateProps = {
  onCreateFramework?: () => void
  showCreateFrameworkButton?: boolean
}

export function QualityEmptyState({
  onCreateFramework,
  showCreateFrameworkButton = true,
}: QualityEmptyStateProps) {
  return (
    <div className="flex h-full min-h-[560px] items-start justify-center bg-white px-6 pt-[96px] pb-10">
      <div
        className="flex flex-col items-center p-0 text-center"
        style={{
          width: 360,
          height: 256.28,
          gap: 20,
        }}
      >
        <div
          className="relative"
          style={{
            width: 132,
            height: 104.28,
            opacity: 0.8,
          }}
        >
          <Image
            src="/empty-state-project.svg"
            alt="No quality frameworks illustration"
            fill
            priority
            sizes="132px"
            className="object-contain"
          />
        </div>

        <div
          className="flex w-full flex-col items-center justify-center p-0"
          style={{
            gap: 8,
            height: 76,
          }}
        >
          <h2
            className="text-[#081F40]"
            style={{
              fontFamily: "Inter, sans-serif",
              width: 360,
              height: 22,
              fontSize: 18,
              fontWeight: 600,
              lineHeight: "22px",
            }}
          >
            No quality frameworks
          </h2>

          <p
            className="text-[#081F40]/70"
            style={{
              fontFamily: "Inter, sans-serif",
              width: 360,
              height: 46,
              fontSize: 14,
              fontWeight: 400,
              lineHeight: "23px",
            }}
          >
            Create a quality framework to start evaluating and tracking localization quality.
          </p>
        </div>

        {showCreateFrameworkButton ? (
          <button
            type="button"
            onClick={onCreateFramework}
            className="inline-flex items-center justify-center rounded-[8px] bg-[#1FAA73] text-white transition-colors hover:bg-[#1E9E61]"
            style={{
              width: 172,
              height: 36,
              padding: "10px 12px 10px 10px",
              gap: 8,
              fontFamily: "Inter, sans-serif",
              fontSize: 13,
              fontWeight: 500,
              lineHeight: "16px",
              letterSpacing: "0.5px",
            }}
          >
            <Plus className="h-[14px] w-[14px]" strokeWidth={1.3} />
            <span>Create framework</span>
          </button>
        ) : null}
      </div>
    </div>
  )
}

export default QualityEmptyState
