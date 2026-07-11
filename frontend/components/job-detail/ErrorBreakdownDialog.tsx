"use client"

import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { AlertTriangle, Info } from "lucide-react"

interface ErrorBreakdownDialogProps {
  isOpen: boolean
  onClose: () => void
  statsData: any
  workflowData: any
}

export function ErrorBreakdownDialog({ 
  isOpen, 
  onClose, 
  statsData, 
  workflowData 
}: ErrorBreakdownDialogProps) {
  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent className="max-w-2xl max-h-[75vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-base">
            <AlertTriangle className="w-4 h-4 text-orange-500" />
            {statsData?.source ? String(statsData.source).replace('_', ' ') : 'Stage'} - Statistics
          </DialogTitle>
        </DialogHeader>
        <div className="space-y-4">
          {statsData?.source === 'ai_processing' ? (
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div className="text-center p-3 bg-orange-50 rounded">
                  <div className="text-xl font-bold text-orange-600">{statsData?.flagged_errors ?? 0}</div>
                  <div className="text-xs text-gray-600">Flagged Errors</div>
                </div>
                <div className="text-center p-3 bg-red-50 rounded">
                  <div className="text-xl font-bold text-red-600">{statsData?.error_statistics?.total_flagged_errors ?? 0}</div>
                  <div className="text-xs text-gray-600">Total Errors</div>
                </div>
              </div>
              <div>
                <h4 className="text-sm font-semibold mb-2">Error Breakdown by Category</h4>
                <div className="space-y-1 max-h-56 overflow-auto pr-1">
                  {statsData?.error_statistics?.error_breakdown_by_category && Object.entries(statsData.error_statistics.error_breakdown_by_category).map(([k,v]: any) => (
                    <div key={k} className="flex items-center justify-between p-2 border rounded">
                      <span className="text-sm">{k}</span>
                      <span className="text-sm font-semibold">{v}</span>
                    </div>
                  ))}
                </div>
              </div>
              <div>
                <h4 className="text-sm font-semibold mb-2">Error Breakdown by Severity</h4>
                <div className="space-y-1 max-h-40 overflow-auto pr-1">
                  {statsData?.error_statistics?.error_breakdown_by_severity && Object.entries(statsData.error_statistics.error_breakdown_by_severity).map(([k,v]: any) => (
                    <div key={k} className="flex items-center justify-between p-2 border rounded">
                      <span className="text-sm">{k}</span>
                      <span className="text-sm font-semibold">{v}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div className="text-center p-3 bg-orange-50 rounded">
                  <div className="text-xl font-bold text-orange-600">{statsData?.flagged_errors ?? 0}</div>
                  <div className="text-xs text-gray-600">Flagged</div>
                </div>
                <div className="text-center p-3 bg-gray-50 rounded">
                  <div className="text-xs text-gray-600">Action Distribution</div>
                </div>
              </div>
              <div className="space-y-1 max-h-56 overflow-auto pr-1">
                {statsData?.action_distribution && Object.entries(statsData.action_distribution).map(([k,v]: any) => (
                  <div key={k} className="flex items-center justify-between p-2 border rounded">
                    <span className="text-sm capitalize">{k}</span>
                    <span className="text-sm font-semibold">{v}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div>
            <h4 className="text-sm font-semibold mb-3">Error Distribution</h4>
            <div className="space-y-2 max-h-56 overflow-auto pr-1">
              {workflowData.aiProcessing.errorBreakdown.map((error: any, index: number) => (
                <div key={index} className="flex items-center justify-between p-2 border rounded">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium">{error.category}</span>
                  </div>
                  <div className="text-right">
                    <div className="text-sm font-bold text-gray-900">{error.count}</div>
                    <div className="text-xs text-gray-500">
                      {Math.round((error.count / workflowData.aiProcessing.totalErrors) * 100)}%
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {statsData && (
            <div className="bg-blue-50 p-3 rounded">
              <div className="flex items-start gap-2">
                <Info className="w-4 h-4 text-blue-600 mt-0.5" />
                <div className="text-xs text-blue-800">
                  <p className="font-medium mb-1">Analysis Summary</p>
                  <p>Job: {statsData?.job_name} • Source: {String(statsData?.source || '').replace('_', ' ')}</p>
                </div>
              </div>
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
