"use client"

import { Card } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuItem } from "@/components/ui/dropdown-menu"
import { Tooltip, TooltipArrow, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"

const workflowTooltipClass =
  "rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2"
import { Activity, Bot, Users, Eye, Download, Undo2, CheckCircle, Clock, XCircle } from "lucide-react"
import { FileDown, FileSpreadsheet } from "lucide-react"

interface WorkflowProgressProps {
  stagesState: any[]
  overallProgress: number
  assignments: { [key: string]: any }
  activeAssignmentStage: string
  selectedStage: any
  user: any
  job: any
  token: string
  onStageClick: (stage: any) => void
  onUndoClick: (stage: any) => void
  onEyeClick: (stage: any) => void
  onCompleteClick: (stage: any) => void
  onDownloadFile: (stage: any, type: string) => void
  onDownloadScorecard: (stage: any, resultType: string) => void
  isPreviousStageCompleted: (index: number) => boolean
}

export function WorkflowProgress({
  stagesState,
  overallProgress,
  assignments,
  activeAssignmentStage,
  selectedStage,
  user,
  job,
  token,
  onStageClick,
  onUndoClick,
  onEyeClick,
  onCompleteClick,
  onDownloadFile,
  onDownloadScorecard,
  isPreviousStageCompleted
}: WorkflowProgressProps) {
  const StatusIcon = ({ status }: { status: string }) => {
    const normalizedStatus = status.toLowerCase().replace(/_/g, '-')
    
    switch (normalizedStatus) {
      case 'completed':
        return <div className="w-4 h-4 bg-green-100 rounded-full flex items-center justify-center">
          <div className="w-2 h-2 bg-green-500 rounded-full"></div>
        </div>
      case 'in-progress':
        return <div className="w-4 h-4 bg-blue-100 rounded-full flex items-center justify-center">
          <div className="w-2 h-2 bg-blue-500 rounded-full"></div>
        </div>
      default:
        return <div className="w-4 h-4 bg-gray-200 rounded-full flex items-center justify-center">
          <div className="w-2 h-2 bg-gray-400 rounded-full"></div>
        </div>
    }
  }

  return (
    <TooltipProvider delayDuration={150}>
    <Card className="bg-white border border-gray-200 rounded-[14px] p-4 shadow-sm">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-gray-700" />
          <h2 className="text-base font-semibold text-gray-900">Workflow Progress</h2>
        </div>
        <div className="text-lg font-semibold text-gray-900">{Math.round(overallProgress)}%</div>
      </div>

      {/* Stage Progress Cards */}
      <div className="grid grid-cols-5 gap-3 mb-4">
        {stagesState.map((stage, index) => {
          const Icon = stage.name === "AI Processing" ? Bot : Users
          const isAssigned = assignments[stage.name]
          const isActiveAssignment = activeAssignmentStage === stage.name
          const isSelectedStage = selectedStage?.name === stage.name
          const isActive = isActiveAssignment || isSelectedStage

          return (
            <button
              key={stage.name}
              onClick={() => onStageClick(stage)}
              className={`bg-white border border-gray-200 rounded-[12px] p-3 hover:shadow-sm transition-all text-left relative ${
                isActive 
                  ? "border-[#00ab7d] bg-[#00ab7d]/5 hover:border-[#00ab7d]" 
                  : "hover:border-gray-300"
              }`}
            >
              <div className="flex items-center justify-between mb-2">
                <div className="text-sm font-semibold text-gray-900">{stage.name}</div>
                <div className="flex items-center gap-1">
                  {/* Undo icon - only show for completed stages */}
                  {(() => {
                    const isCompleted = (stage.status || '').toLowerCase() === 'completed'
                    const isSkipped = (stage.status || '').toLowerCase() === 'skipped'
                    
                    if (!isCompleted || isSkipped || stage.name === "AI Processing") {
                      return null
                    }

                    return (
                      <Tooltip>
                        <TooltipTrigger asChild>
                          <span
                            role="button"
                            aria-label="Undo stage submission"
                            tabIndex={0}
                            className="h-7 w-7 flex items-center justify-center rounded-md transition-all duration-150 hover:text-orange-600 hover:bg-orange-50 hover:shadow-sm"
                            onClick={(e) => {
                              e.stopPropagation()
                              onUndoClick(stage)
                            }}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter' || e.key === ' ') {
                                e.preventDefault()
                                onUndoClick(stage)
                              }
                            }}
                          >
                            <Undo2 className="w-4 h-4 text-gray-600" />
                          </span>
                        </TooltipTrigger>
                        <TooltipContent side="top" sideOffset={8} className={workflowTooltipClass}>
                          Undo stage submission
                          <TooltipArrow className="fill-[#262626]" />
                        </TooltipContent>
                      </Tooltip>
                    )
                  })()}
                  
                  {/* Eye icon - show for current stage and completed stages */}
                  {(() => {
                    const isCurrentStage = (stage.status || '').toLowerCase() === 'in-progress' || activeAssignmentStage === stage.name
                    const isCompleted = (stage.status || '').toLowerCase() === 'completed'
                    const isSkipped = (stage.status || '').toLowerCase() === 'skipped'
                    
                    if (isSkipped) {
                      return null
                    }
                    
                    if (user?.role === 'client') {
                      if (!isCompleted || stage.name === "AI Processing") {
                        return null
                      }
                    } else {
                      if (!isPreviousStageCompleted(index) || stage.name === "AI Processing") {
                        return null
                      }
                    }

                    return (
                      <Tooltip>
                        <TooltipTrigger asChild>
                          <span
                            role="button"
                            aria-label={`Open ${stage.name} viewer`}
                            tabIndex={0}
                            className="h-7 w-7 flex items-center justify-center rounded-md transition-all duration-150 hover:text-[#2b7a66] hover:bg-gray-100 hover:shadow-sm"
                            onClick={(e) => {
                              e.stopPropagation()
                              onEyeClick(stage)
                            }}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter' || e.key === ' ') {
                                e.preventDefault()
                                onEyeClick(stage)
                              }
                            }}
                          >
                            <Eye className="w-4 h-4 text-gray-600" />
                          </span>
                        </TooltipTrigger>
                        <TooltipContent side="top" sideOffset={8} className={workflowTooltipClass}>
                          View stage
                          <TooltipArrow className="fill-[#262626]" />
                        </TooltipContent>
                      </Tooltip>
                    )
                  })()}
                </div>
              </div>
              <div className="mb-2">
                <div className="flex items-center gap-2 text-xs text-gray-700">
                  <span>Status:</span>
                  <div className="flex items-center gap-2">
                    <StatusIcon status={stage.status || 'pending'} />
                    <span className="text-gray-600 capitalize">
                      {(stage.status || 'pending').replace(/_/g, ' ').replace('-', ' ')}
                    </span>
                  </div>
                </div>
                {/* Progress bar */}
                {(() => {
                  const status = (stage.status || '').toLowerCase().replace(/_/g, '-')
                  const barCls = status === 'completed'
                    ? 'bg-green-500'
                    : status === 'in-progress'
                      ? 'bg-blue-500'
                      : 'bg-gray-300'
                  return (
                    <div className="my-2">
                      <div className="w-full h-1.5 bg-gray-200 rounded-full overflow-hidden">
                        <div className={`h-1.5 rounded-full transition-all duration-300 ${barCls}`} style={{ width: `${stage.progress}%` }} />
                      </div>
                    </div>
                  )
                })()}
              </div>

              {/* Card footer actions */}
              <div className="mt-4 flex items-center justify-between">
                {(() => {
                  if (stage.name === 'AI Processing' || (stage.status || '').toLowerCase() === 'completed' || (stage.status || '').toLowerCase() === 'skipped' || user?.role === 'client') {
                    return null
                  }

                  const isCurrentStage = (stage.status || '').toLowerCase() === 'in-progress' || activeAssignmentStage === stage.name
                  const canSubmit = user?.role === 'client' ? false : isPreviousStageCompleted(index)
                  const baseCls = 'inline-flex items-center gap-1 px-2 py-1 text-[11px] font-medium rounded-md transition-colors border'
                  const enabledCls = 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100'
                  const disabledCls = 'bg-gray-100 text-gray-400 border-gray-200 cursor-not-allowed'

                  return (
                    <span
                      role="button"
                      tabIndex={canSubmit ? 0 : -1}
                      aria-disabled={!canSubmit}
                      className={`${baseCls} ${canSubmit ? enabledCls : disabledCls}`}
                      title={!canSubmit ? 'Complete button is only available for the current stage' : ''}
                      onClick={(e) => {
                        e.stopPropagation()
                        if (!canSubmit) return
                        onCompleteClick(stage)
                      }}
                      onKeyDown={(e) => {
                        if (!canSubmit) return
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault()
                          onCompleteClick(stage)
                        }
                      }}
                    >
                      <CheckCircle className="w-3.5 h-3.5" />
                      Complete
                    </span>
                  )
                })()}

                {/* Download dropdown - show for all stages, enable only if completed */}
                {(() => {
                  const isCompleted = (stage.status || '').toLowerCase() === 'completed'
                  const isSkipped = (stage.status || '').toLowerCase() === 'skipped'
                  
                  if (isSkipped) {
                    return null
                  }
                  
                  const disabledClass = !isCompleted 
                    ? 'bg-gray-100 text-gray-400 border-gray-200 cursor-not-allowed' 
                    : 'bg-blue-50 text-blue-700 border-blue-200 hover:bg-blue-100'

                  return (
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild disabled={!isCompleted}>
                        <span
                          role="button"
                          tabIndex={isCompleted ? 0 : -1}
                          aria-disabled={!isCompleted}
                          className={`inline-flex items-center gap-1 px-2 py-1 text-[11px] font-medium rounded-md transition-colors border ${disabledClass}`}
                          title={!isCompleted ? 'Download available after stage is completed' : ''}
                          onKeyDown={(e) => {
                            if (!isCompleted) return
                            if (e.key === 'Enter' || e.key === ' ') {
                              e.preventDefault()
                            }
                          }}
                          onClick={(e) => {
                            if (!isCompleted) {
                              e.preventDefault()
                              e.stopPropagation()
                              return
                            }
                            e.stopPropagation()
                          }}
                        >
                          <Download className="w-3.5 h-3.5" />
                          Download
                        </span>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end" className="w-48">
                        <DropdownMenuItem
                          className="text-xs py-1.5 px-2 flex items-center gap-2"
                          onClick={(e) => {
                            e.stopPropagation()
                            const map: Record<string, any> = {
                              'ai processing': 'ai_processed',
                              'reviewer 1': 'first_review_processed',
                              'translator': 'translator_processed',
                              'reviewer 2': 'reviewer2_processed',
                              'arbitrator': 'arbitrator_processed',
                            }
                            const key = stage.name.toLowerCase()
                            const type = map[key] || 'original'
                            onDownloadFile(stage, type)
                          }}
                        >
                          <FileDown className="w-3.5 h-3.5" />
                          Download File
                        </DropdownMenuItem>
                        {(() => {
                          const keyMap: Record<string, string> = {
                            'ai processing': 'ai_results',
                            'reviewer 1': 'first_review_results',
                            'translator': 'translator_results',
                            'reviewer 2': 'reviewer2_results',
                            'arbitrator': 'arbitrator_results',
                            'adjudication': 'arbitrator_results',
                          }
                          const resultType = keyMap[stage.name.toLowerCase()] || 'ai_results'
                          
                          return (
                            <DropdownMenuItem
                              className="text-xs py-1.5 px-2 flex items-center gap-2"
                              onClick={(e) => {
                                e.stopPropagation()
                                onDownloadScorecard(stage, resultType)
                              }}
                            >
                              <FileSpreadsheet className="w-3.5 h-3.5" />
                              Download Scorecard
                            </DropdownMenuItem>
                          )
                        })()}
                      </DropdownMenuContent>
                    </DropdownMenu>
                  )
                })()}
              </div>
            </button>
          )
        })}
      </div>
    </Card>
    </TooltipProvider>
  )
}
