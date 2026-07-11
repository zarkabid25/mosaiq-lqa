"use client"

import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Badge } from "@/components/ui/badge"
import { Progress } from "@/components/ui/progress"
import { CheckCircle, Clock, AlertCircle, User } from "lucide-react"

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

interface StagePopupProps {
  stage: StageData | null
  isOpen: boolean
  onClose: () => void
}

export function StagePopup({ stage, isOpen, onClose }: StagePopupProps) {
  if (!stage) return null

  const getStatusIcon = (status: string) => {
    switch (status) {
      case "completed":
        return <CheckCircle className="w-4 h-4 text-green-600" />
      case "in-progress":
        return <Clock className="w-4 h-4 text-blue-600" />
      case "failed":
        return <AlertCircle className="w-4 h-4 text-red-600" />
      default:
        return <div className="w-4 h-4 rounded-full bg-gray-300" />
    }
  }

  const getStatusBadge = (status: string) => {
    switch (status) {
      case "completed":
        return <Badge className="bg-green-100 text-green-800">Completed</Badge>
      case "in-progress":
        return <Badge className="bg-blue-100 text-blue-800">In Progress</Badge>
      case "failed":
        return <Badge className="bg-red-100 text-red-800">Failed</Badge>
      default:
        return <Badge className="bg-gray-100 text-gray-600">Pending</Badge>
    }
  }

  const progressPercentage = stage.totalTasks > 0 ? (stage.completedTasks / stage.totalTasks) * 100 : 0

  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            {getStatusIcon(stage.status)}
            {stage.name}
            {getStatusBadge(stage.status)}
          </DialogTitle>
        </DialogHeader>

        <div className="space-y-4">
          {/* Overall Progress */}
          <div>
            <div className="flex justify-between text-sm mb-2">
              <span>Overall Progress</span>
              <span>
                {stage.completedTasks}/{stage.totalTasks} tasks
              </span>
            </div>
            <Progress value={progressPercentage} className="h-2" />
            <div className="text-xs text-gray-500 mt-1">{Math.round(progressPercentage)}% complete</div>
          </div>

          {/* Agent Details */}
          <div>
            <h4 className="text-sm font-medium mb-2">Agent Progress</h4>
            <div className="space-y-2">
              {(stage.agents ?? []).map((agent) => {
                const agentProgress = agent.total > 0 ? (agent.completed / agent.total) * 100 : 0
                return (
                  <div key={agent.name} className="border rounded p-2">
                    <div className="flex items-center justify-between mb-1">
                      <div className="flex items-center gap-2">
                        <User className="w-3 h-3 text-gray-400" />
                        <span className="text-sm font-medium">{agent.name}</span>
                      </div>
                      <span className="text-xs text-gray-500">
                        {agent.completed}/{agent.total}
                      </span>
                    </div>
                    <Progress value={agentProgress} className="h-1" />
                  </div>
                )
              })}
              {(stage.agents ?? []).length === 0 && (
                <div className="text-xs text-gray-500 italic">No agent data available for this stage.</div>
              )}
            </div>
          </div>

          {/* Stage Description */}
          <div className="text-sm text-gray-600">
            {stage.name === "AI Processing" && (
              <p>Automated processing using AI agents to handle initial translation and content analysis.</p>
            )}
            {stage.name === "Human Review" && (
              <p>Human linguists review and refine the AI-processed content for accuracy and quality.</p>
            )}
            {stage.name === "Client Review" && (
              <p>Final review stage where clients can approve or request changes to the completed work.</p>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
