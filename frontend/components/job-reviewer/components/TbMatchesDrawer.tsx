"use client"

import React from 'react'
import { Button } from '@/components/ui/button'
import { PanelLeftClose, Database } from 'lucide-react'

interface TbMatch {
  source: string
  target: string
}

interface TbMatchesDrawerProps {
  isOpen: boolean
  onClose: () => void
  tbMatches: TbMatch[]
  isLoading?: boolean
  error?: string | null
  onRetry?: () => void
}

export function TbMatchesDrawer({ isOpen, onClose, tbMatches, isLoading, error, onRetry }: TbMatchesDrawerProps) {
  return (
    <div className={`fixed right-0 top-0 h-full bg-white shadow-2xl transition-transform duration-300 ease-in-out z-50 border-l-2 border-green-600 ${
      isOpen ? 'translate-x-0' : 'translate-x-full'
    }`} style={{ width: '400px', top: '52px', height: 'calc(100vh - 52px)' }}>
      <div className="flex flex-col h-full">
        {/* Drawer Header */}
        <div className="flex items-center justify-between p-4 border-b border-gray-200 bg-gray-50">
          <h3 className="text-lg font-semibold text-gray-800">TB Matches</h3>
          <Button
            variant="ghost"
            size="sm"
            onClick={onClose}
            className="h-8 w-8 p-0"
          >
            <PanelLeftClose className="h-4 w-4" />
          </Button>
        </div>

        {/* TB Matches Table */}
        <div className="flex-1 overflow-hidden">
          <div className="h-full overflow-y-auto">
            {isLoading ? (
              <div className="flex items-center justify-center h-full">
                <div className="flex flex-col items-center gap-3">
                  <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-green-600"></div>
                  <span className="text-sm text-gray-500">Loading TB matches...</span>
                </div>
              </div>
            ) : error ? (
              <div className="flex items-center justify-center h-full">
                <div className="flex flex-col items-center gap-3 p-4">
                  <div className="text-red-600 text-center">
                    <p className="text-sm font-medium">Error Loading TB Matches</p>
                    <p className="text-xs text-gray-500 mt-1">{error}</p>
                  </div>
                  {onRetry && (
                    <Button onClick={onRetry} variant="outline" size="sm">
                      Retry
                    </Button>
                  )}
                </div>
              </div>
            ) : (
              <table className="w-full">
                <thead className="bg-gray-100 sticky top-0">
                  <tr>
                    <th className="px-4 py-3 text-left text-xs font-semibold text-gray-800 uppercase tracking-wider border-b border-gray-300">Source Term</th>
                    <th className="px-4 py-3 text-left text-xs font-semibold text-gray-800 uppercase tracking-wider border-b border-gray-300">Target Term</th>
                  </tr>
                </thead>
                <tbody className="bg-white divide-y divide-gray-300">
                  {tbMatches.length > 0 ? (
                    tbMatches.map((match, index) => (
                      <tr
                        key={index}
                        className={`transition-colors duration-150 border-b border-gray-200 ${
                          index % 2 === 0 ? 'bg-white' : 'bg-gray-50'
                        } hover:bg-gray-100`}
                      >
                        <td className="px-4 py-3 text-sm text-gray-900 border-r border-gray-200">
                          <div className="break-words leading-relaxed">
                            {match.source}
                          </div>
                        </td>
                        <td className="px-4 py-3 text-sm text-gray-900">
                          <div className="break-words leading-relaxed">
                            {match.target}
                          </div>
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={2} className="px-4 py-8 text-center text-gray-500">
                        <div className="flex flex-col items-center gap-2">
                          <Database className="h-8 w-8 text-gray-300" />
                          <span>No term base matches found for this segment.</span>
                        </div>
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}