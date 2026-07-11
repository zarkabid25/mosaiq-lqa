"use client"

import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { Bot, Users, Eye, AlertTriangle } from "lucide-react"

interface StageDetailsProps {
  selectedStage: any
  onClose: () => void
  statsData: any
  isMetaLoading: boolean
  fileDetails: any
  assignments: { [key: string]: any }
  assignmentLoading: { [key: string]: boolean }
  onReassign: (role: string, stageName: string) => void
  reassignExpanded: boolean
  reassignRole: string | null
  reassignStageName: string
  reassignUserId: string
  setReassignUserId: (userId: string) => void
  userOptions: Array<{ id: number; name: string }>
  isUsersLoading: boolean
  onAssign: () => void
  onCancelReassign: () => void
  onShowErrorBreakdown: () => void
}

export function StageDetails({
  selectedStage,
  onClose,
  statsData,
  isMetaLoading,
  fileDetails,
  assignments,
  assignmentLoading,
  onReassign,
  reassignExpanded,
  reassignRole,
  reassignStageName,
  reassignUserId,
  setReassignUserId,
  userOptions,
  isUsersLoading,
  onAssign,
  onCancelReassign,
  onShowErrorBreakdown
}: StageDetailsProps) {
  if (!selectedStage) return null

  const roleMap: Record<string, any> = {
    'reviewer 1': 'reviewer',
    'reviewer 2': 'reviewer',
    'translator': 'translator',
    'arbitrator': 'arbitrator',
  }
  const role = roleMap[selectedStage.name.toLowerCase()]
  const current = assignments[selectedStage.name]
  const isLoading = assignmentLoading[selectedStage.name]
  const hasAssignee = current && current.name

  return (
    <div className="border-t pt-4">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          {selectedStage.name === "AI Processing" ? (
            <Bot className="w-4 h-4" />
          ) : selectedStage.name === "Adjudication" ? (
            <Eye className="w-4 h-4" />
          ) : (
            <Users className="w-4 h-4" />
          )}
          <h3 className="text-sm font-semibold">{selectedStage.name} Details</h3>
        </div>
        <Button variant="ghost" size="sm" onClick={onClose} className="h-6 w-6 p-0">
          ×
        </Button>
      </div>

      {/* Assignment Section */}
      {role && (
        <div className="mb-4 flex justify-center">
          <div className="bg-white border border-gray-200 rounded-[12px] p-3 w-full max-w-lg shadow-sm">
            <div className="flex items-center justify-between">
              <div className="text-sm text-gray-800">
                {isLoading ? (
                  <>
                    <Skeleton className="h-4 w-32 mb-1" />
                    <Skeleton className="h-3 w-40" />
                  </>
                ) : hasAssignee ? (
                  <>
                    <div className="font-semibold">{current.name}</div>
                    <div className="text-[11px] text-gray-500">{current.email}</div>
                  </>
                ) : (
                  <div className="text-sm text-gray-500 italic">No assignee</div>
                )}
              </div>
              <Button
                variant="outline"
                size="sm"
                className="h-7 text-[11px] bg-amber-50 text-amber-700 border border-amber-200 hover:bg-amber-100"
                onClick={() => onReassign(role, selectedStage.name)}
              >
                {hasAssignee ? 'Reassign' : 'Assign'}
              </Button>
            </div>
            {reassignExpanded && reassignRole && reassignStageName === selectedStage.name && (
              <div className="mt-3 p-3 rounded-[10px] bg-emerald-50/60 border border-emerald-200">
                <div className="text-[11px] text-emerald-900 mb-1 font-medium">Select a new assignee</div>
                <div className="relative">
                  {isUsersLoading ? (
                    <Skeleton className="h-9 w-full" />
                  ) : (
                    <select
                      className="w-full appearance-none border border-emerald-200 focus:border-emerald-300 focus:ring-2 focus:ring-emerald-100 rounded-md bg-white px-3 py-2 text-sm pr-8 transition"
                      value={reassignUserId}
                      onChange={(e) => setReassignUserId(e.target.value)}
                    >
                      <option value="" disabled>Choose user</option>
                      {userOptions.map(u => (
                        <option key={u.id} value={u.id}>{u.name}</option>
                      ))}
                    </select>
                  )}
                  <span className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 text-emerald-700 text-xs">▾</span>
                </div>
                <div className="flex justify-end gap-2 mt-3">
                  <Button variant="outline" size="sm" className="h-7 text-[11px]" onClick={onCancelReassign}>
                    Cancel
                  </Button>
                  <Button
                    size="sm"
                    className="h-7 text-[11px] bg-emerald-50 text-emerald-700 border border-emerald-200 hover:bg-emerald-100"
                    disabled={!reassignUserId}
                    onClick={onAssign}
                  >
                    Assign
                  </Button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Stage-specific content */}
      {selectedStage.name === "AI Processing" && (
        <div className="grid grid-cols-3 gap-3">
          <div className="bg-gray-50 p-2 rounded text-center">
            <div className="text-sm font-bold text-gray-900">
              {isMetaLoading ? <Skeleton className="h-4 w-8 mx-auto" /> : (fileDetails?.total_segments ?? '—')}
            </div>
            <div className="text-xs text-gray-600">Total Segments</div>
          </div>
          <div className="bg-orange-50 p-2 rounded text-center">
            <div className="text-sm font-bold text-orange-600">
              {statsData ? (statsData?.flagged_errors ?? 0) : <Skeleton className="h-4 w-6 mx-auto" />}
            </div>
            <div className="text-xs text-gray-600">Flagged</div>
          </div>
          <div className="bg-red-50 p-2 rounded text-center">
            <div className="text-sm font-bold text-red-600">
              {statsData ? (statsData?.error_statistics?.total_flagged_errors ?? 0) : <Skeleton className="h-4 w-6 mx-auto" />}
            </div>
            <div className="text-xs text-gray-600">Errors</div>
          </div>
        </div>
      )}

      {selectedStage.name === "Reviewer 1" && selectedStage.status === 'completed' && (
        <div className="grid grid-cols-4 gap-3">
          <div className="bg-gray-50 p-2 rounded text-center">
            <div className="text-sm font-bold text-gray-900">
              {statsData ? ((statsData?.action_distribution?.reject ?? 0) + (statsData?.action_distribution?.accept ?? 0) + (statsData?.action_distribution?.edit ?? 0)) : <Skeleton className="h-4 w-6 mx-auto" />}
            </div>
            <div className="text-xs text-gray-600">Total Reviewed</div>
          </div>
          <div className="bg-green-50 p-2 rounded text-center">
            <div className="text-sm font-bold text-green-600">
              {statsData ? (statsData?.action_distribution?.accept ?? 0) : <Skeleton className="h-4 w-6 mx-auto" />}
            </div>
            <div className="text-xs text-gray-600">Accepted</div>
          </div>
          <div className="bg-red-50 p-2 rounded text-center">
            <div className="text-sm font-bold text-red-600">
              {statsData ? (statsData?.action_distribution?.reject ?? 0) : <Skeleton className="h-4 w-6 mx-auto" />}
            </div>
            <div className="text-xs text-gray-600">Rejected</div>
          </div>
          <div className="bg-blue-50 p-2 rounded text-center">
            <div className="text-sm font-bold text-blue-600">
              {statsData ? (statsData?.action_distribution?.edit ?? 0) : <Skeleton className="h-4 w-6 mx-auto" />}
            </div>
            <div className="text-xs text-gray-600">Edited</div>
          </div>
        </div>
      )}

      {selectedStage.name === "Translator" && selectedStage.status === 'completed' && (
        <div className="grid grid-cols-3 gap-3">
          <div className="bg-gray-50 p-2 rounded text-center">
            <div className="text-sm font-bold text-gray-900">
              {statsData ? ((statsData?.action_distribution?.accept ?? 0) + (statsData?.action_distribution?.reject ?? 0)) : <Skeleton className="h-4 w-6 mx-auto" />}
            </div>
            <div className="text-xs text-gray-600">Total Reviewed</div>
          </div>
          <div className="bg-green-50 p-2 rounded text-center">
            <div className="text-sm font-bold text-green-600">
              {statsData ? (statsData?.action_distribution?.accept ?? 0) : <Skeleton className="h-4 w-6 mx-auto" />}
            </div>
            <div className="text-xs text-gray-600">Accepted</div>
          </div>
          <div className="bg-red-50 p-2 rounded text-center">
            <div className="text-sm font-bold text-red-600">
              {statsData ? (statsData?.action_distribution?.reject ?? 0) : <Skeleton className="h-4 w-6 mx-auto" />}
            </div>
            <div className="text-xs text-gray-600">Rejected</div>
          </div>
        </div>
      )}

      {selectedStage.name === "Reviewer 2" && selectedStage.status === 'completed' && (
        <div className="grid grid-cols-4 gap-3">
          <div className="bg-gray-50 p-2 rounded text-center">
            <div className="text-sm font-bold text-gray-900">
              {statsData ? ((statsData?.action_distribution?.reject ?? 0) + (statsData?.action_distribution?.accept ?? 0) + (statsData?.action_distribution?.edit ?? 0)) : <Skeleton className="h-4 w-6 mx-auto" />}
            </div>
            <div className="text-xs text-gray-600">Total Reviewed</div>
          </div>
          <div className="bg-green-50 p-2 rounded text-center">
            <div className="text-sm font-bold text-green-600">
              {statsData ? (statsData?.action_distribution?.accept ?? 0) : <Skeleton className="h-4 w-6 mx-auto" />}
            </div>
            <div className="text-xs text-gray-600">Accepted</div>
          </div>
          <div className="bg-red-50 p-2 rounded text-center">
            <div className="text-sm font-bold text-red-600">
              {statsData ? (statsData?.action_distribution?.reject ?? 0) : <Skeleton className="h-4 w-6 mx-auto" />}
            </div>
            <div className="text-xs text-gray-600">Rejected</div>
          </div>
          <div className="bg-blue-50 p-2 rounded text-center">
            <div className="text-sm font-bold text-blue-600">
              {statsData ? (statsData?.action_distribution?.edit ?? 0) : <Skeleton className="h-4 w-6 mx-auto" />}
            </div>
            <div className="text-xs text-gray-600">Edited</div>
          </div>
        </div>
      )}

      {/* Global View Details for any selected stage when stats are available */}
      {statsData && (selectedStage.status === 'completed') && (
        <div className="mt-5 flex items-center justify-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={onShowErrorBreakdown}
            className="h-7 text-xs bg-amber-50 text-amber-700 border border-amber-200 hover:bg-amber-100 hover:text-amber-700"
          >
            <AlertTriangle className="w-3 h-3 mr-1" />
            View Details
          </Button>
        </div>
      )}
    </div>
  )
}
