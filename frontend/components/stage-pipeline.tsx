"use client"

import { useState } from "react"
import { CheckCircle, Clock, AlertCircle } from "lucide-react"

interface StageData {
  name: string
  status: "completed" | "in-progress" | "pending" | "failed"
  totalTasks: number
  completedTasks: number
  agents: Array<{
    name: string
    completed: number
    total: number
  }>
}

interface StagePipelineProps {
  stages: StageData[]
  onStageClick: (stage: StageData) => void
}

export function StagePipeline({ stages, onStageClick }: StagePipelineProps) {
  const [hoveredStage, setHoveredStage] = useState<string | null>(null)

  const getStageIcon = (status: string) => {
    switch (status) {
      case "completed":
        return <CheckCircle className="w-3 h-3 text-green-600" />
      case "in-progress":
        return <Clock className="w-3 h-3 text-blue-600" />
      case "failed":
        return <AlertCircle className="w-3 h-3 text-red-600" />
      default:
        return <div className="w-3 h-3 rounded-full bg-gray-300" />
    }
  }

  const getStageColor = (status: string) => {
    switch (status) {
      case "completed":
        return "bg-green-100 text-green-800 border-green-200"
      case "in-progress":
        return "bg-blue-100 text-blue-800 border-blue-200"
      case "failed":
        return "bg-red-100 text-red-800 border-red-200"
      default:
        return "bg-gray-100 text-gray-600 border-gray-200"
    }
  }

  return (
    <div className="flex items-center gap-1">
      {stages.map((stage, index) => (
        <div key={stage.name} className="flex items-center">
          <div className="relative">
            <button
              className={`flex items-center gap-1 px-2 py-1 rounded-md text-xs border transition-all hover:shadow-sm ${getStageColor(stage.status)}`}
              onMouseEnter={() => setHoveredStage(stage.name)}
              onMouseLeave={() => setHoveredStage(null)}
              onClick={() => onStageClick(stage)}
            >
              {getStageIcon(stage.status)}
              <span className="text-xs">{stage.name}</span>
            </button>

            {/* Tooltip */}
            {hoveredStage === stage.name && (
              <div className="absolute bottom-full left-1/2 transform -translate-x-1/2 mb-2 z-10">
                <div className="bg-gray-900 text-white text-xs rounded-md px-2 py-1 whitespace-nowrap">
                  <div className="font-medium mb-1">{stage.name}</div>
                  <div>Total Tasks: {stage.totalTasks}</div>
                  {stage.agents.map((agent) => (
                    <div key={agent.name}>
                      {agent.name}: {agent.completed}/{agent.total} completed
                    </div>
                  ))}
                  <div className="absolute top-full left-1/2 transform -translate-x-1/2 w-0 h-0 border-l-4 border-r-4 border-t-4 border-transparent border-t-gray-900"></div>
                </div>
              </div>
            )}
          </div>

          {/* Pipeline connector */}
          {index < stages.length - 1 && <div className="w-3 h-px bg-gray-300 mx-1"></div>}
        </div>
      ))}
    </div>
  )
}
