"use client"

interface SegmentedProgressBarProps {
  stages: {
    name: string
    progress: number
    color: string
    status: "completed" | "in-progress" | "pending"
  }[]
  className?: string
}

export function SegmentedProgressBar({ stages, className = "h-3" }: SegmentedProgressBarProps) {
  const totalSegments = stages.length
  const segmentWidth = 100 / totalSegments

  return (
    <div className={`relative w-full bg-gray-200 rounded-full overflow-hidden ${className}`}>
      {stages.map((stage, index) => {
        const leftPosition = index * segmentWidth

        return (
          <div
            key={stage.name}
            className="absolute top-0 h-full flex"
            style={{
              left: `${leftPosition}%`,
              width: `${segmentWidth}%`,
            }}
          >
            {/* Segment background */}
            <div className="w-full h-full bg-gray-200 border-r border-white last:border-r-0">
              {/* Progress fill */}
              <div
                className={`h-full transition-all duration-500 ${stage.color}`}
                style={{ width: `${stage.progress}%` }}
              />
            </div>
          </div>
        )
      })}

      {/* Stage separators */}
      {stages.slice(0, -1).map((_, index) => (
        <div
          key={index}
          className="absolute top-0 w-px h-full bg-white"
          style={{ left: `${(index + 1) * segmentWidth}%` }}
        />
      ))}
    </div>
  )
}
