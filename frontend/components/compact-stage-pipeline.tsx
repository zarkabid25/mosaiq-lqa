"use client"

import { useState } from "react"
import { CheckCircle, Clock, AlertCircle, Circle, Brain, UserCheck, Languages, UserCheck2, Gavel } from "lucide-react"
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"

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

interface CompactStagePipelineProps {
  stages: StageData[]
  onStageClick?: (stage: StageData) => void
}

// Define the 5 fixed stages in order with their specific icons and colors
const FIXED_STAGES = [
  { name: 'AI Processing', key: 'ai-processing', icon: Brain, color: 'bg-blue-500', bgColor: 'bg-blue-50', textColor: 'text-blue-700' },
  { name: 'Reviewer 1', key: 'reviewer-1', icon: UserCheck, color: 'bg-purple-500', bgColor: 'bg-purple-50', textColor: 'text-purple-700' },
  { name: 'Translator', key: 'translator', icon: Languages, color: 'bg-green-500', bgColor: 'bg-green-50', textColor: 'text-green-700' },
  { name: 'Reviewer 2', key: 'reviewer-2', icon: UserCheck2, color: 'bg-orange-500', bgColor: 'bg-orange-50', textColor: 'text-orange-700' },
  { name: 'Arbitrator', key: 'arbitrator', icon: Gavel, color: 'bg-red-500', bgColor: 'bg-red-50', textColor: 'text-red-700' }
]

export function CompactStagePipeline({ stages, onStageClick }: CompactStagePipelineProps) {
  const  getCurrentStage = () => {
    // Find the first stage that is in-progress
    const inProgressStage = stages.find(s => s.status === 'in-progress')
    if (inProgressStage) {
      return inProgressStage
    }
    
    // If no in-progress stage, find the first pending stage
    const pendingStage = stages.find(s => s.status === 'pending')
    if (pendingStage) {
      return pendingStage
    }
    
    // If all stages are completed, return the last stage
    const completedStages = stages.filter(s => s.status === 'completed')
    if (completedStages.length > 0) {
      return completedStages[completedStages.length - 1]
    }
    
    // Fallback to first stage
    return stages[0] || null
  }

  const getStageStatus = (stageName: string) => {
    const stage = stages.find(s => s.name === stageName)
    return stage?.status || 'pending'
  }

  const getStageIcon = (status: string, StageIcon: any, stageColors: any) => {
    switch (status) {
      case "completed":
        return <CheckCircle className="w-3 h-3 text-gray-600" />
      case "in-progress":
        return <Clock className="w-3 h-3 text-gray-600" />
      case "failed":
        return <AlertCircle className="w-3 h-3 text-gray-600" />
      default:
        return <StageIcon className="w-3 h-3 text-gray-600" />
    }
  }

  const getStageColor = (status: string, stageColors: any) => {
    switch (status) {
      case "completed":
        return `${stageColors.bgColor} border-${stageColors.color.replace('bg-', '')}`
      case "in-progress":
        return `${stageColors.bgColor} border-${stageColors.color.replace('bg-', '')}`
      case "failed":
        return "bg-red-100 border-red-200"
      default:
        return `${stageColors.bgColor} border-gray-200`
    }
  }

  const currentStage = getCurrentStage()
  
  if (!currentStage) {
    return <div className="text-sm text-gray-500">No stages available</div>
  }

  // Find the fixed stage configuration for the current stage
  const fixedStageConfig = FIXED_STAGES.find(fs => fs.name === currentStage.name)
  
  if (!fixedStageConfig) {
    return <div className="text-sm text-gray-500">{currentStage.name}</div>
  }

  const StageIcon = fixedStageConfig.icon
  const status = currentStage.status

  return (
    <TooltipProvider>
      <div className="flex items-center gap-2">
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              className={`flex items-center justify-center w-6 h-6 rounded-full border transition-all hover:scale-110 ${getStageColor(status, fixedStageConfig)} ${
                onStageClick ? 'cursor-pointer' : 'cursor-default'
              }`}
              onClick={() => onStageClick?.(currentStage)}
              disabled={!onStageClick}
            >
              {getStageIcon(status, StageIcon, fixedStageConfig)}
            </button>
          </TooltipTrigger>
          <TooltipContent side="top" className="max-w-xs">
            <div className="space-y-1">
              <div className="font-medium">{currentStage.name}</div>
              <div className="text-xs text-gray-500">
                Status: {status.charAt(0).toUpperCase() + status.slice(1)}
              </div>
              <div className="text-xs text-gray-500">
                Tasks: {currentStage.completedTasks}/{currentStage.totalTasks}
              </div>
              {currentStage.agents.length > 0 && (
                <div className="text-xs text-gray-500">
                  Agents: {currentStage.agents.map(agent => 
                    `${agent.name} (${agent.completed}/${agent.total})`
                  ).join(', ')}
                </div>
              )}
            </div>
          </TooltipContent>
        </Tooltip>
        
        <span className="text-sm font-medium text-gray-700">{currentStage.name}</span>
      </div>
    </TooltipProvider>
  )
} 