"use client"

import React, { useEffect, useRef } from 'react'
import { Button } from '@/components/ui/button'
import { PanelLeftClose, Search } from 'lucide-react'

interface FileDataItem {
  segment_order: number
  source_text: string
  target_text: string
}

interface ContextDrawerProps {
  isOpen: boolean
  onClose: () => void
  fileData: FileDataItem[] | null
  currentSegmentId: string
  sourceFilter: string
  targetFilter: string
  onSourceFilterChange: (value: string) => void
  onTargetFilterChange: (value: string) => void
  onSegmentSelect: (segmentId: string) => void
  isLoading?: boolean
  isLoadingMore?: boolean
  hasMore?: boolean
  error?: string | null
  onRetry?: () => void
  onLoadMore?: () => void
  serverFiltered?: boolean
}

export function ContextDrawer({
  isOpen,
  onClose,
  fileData,
  currentSegmentId,
  sourceFilter,
  targetFilter,
  onSourceFilterChange,
  onTargetFilterChange,
  onSegmentSelect,
  isLoading = false,
  isLoadingMore = false,
  hasMore = false,
  error = null,
  onRetry,
  onLoadMore
}: ContextDrawerProps) {
  const tableRef = useRef<HTMLDivElement>(null)
  const scrollPositionRef = useRef<{ scrollTop: number; scrollHeight: number } | null>(null)

  // Filter context data based on search terms (optional client-side filtering)
  const filteredContextData = (fileData || []).filter((item) => {
    // Skip client-side filtering when server has already filtered
    const isServerFiltered = (typeof (onLoadMore as any)?.serverFiltered === 'boolean') ? (onLoadMore as any).serverFiltered : false
    if (isServerFiltered) return true
    const sourceMatch = sourceFilter ? item.source_text.toLowerCase().includes(sourceFilter.toLowerCase()) : true
    const targetMatch = targetFilter ? item.target_text.toLowerCase().includes(targetFilter.toLowerCase()) : true
    return sourceMatch && targetMatch
  })

  // Auto-scroll to active row when currentSegmentId changes
  useEffect(() => {
    if (currentSegmentId && tableRef.current && filteredContextData.length > 0) {
      const activeRow = tableRef.current.querySelector(`[data-segment-id="${currentSegmentId}"]`)
      if (activeRow) {
        activeRow.scrollIntoView({
          behavior: 'smooth',
          block: 'center'
        })
      }
    }
  }, [currentSegmentId, filteredContextData.length])

  // Infinite scroll handler
  useEffect(() => {
    const handleScroll = () => {
      if (!tableRef.current || !onLoadMore || !hasMore || isLoadingMore) return

      const { scrollTop, scrollHeight, clientHeight } = tableRef.current
      const isNearBottom = scrollTop + clientHeight >= scrollHeight - 100 // Load when 100px from bottom

      if (isNearBottom) {
        onLoadMore()
      }
    }

    const tableElement = tableRef.current
    if (tableElement) {
      tableElement.addEventListener('scroll', handleScroll)
      return () => tableElement.removeEventListener('scroll', handleScroll)
    }
  }, [onLoadMore, hasMore, isLoadingMore])

  // Store scroll position before data changes
  useEffect(() => {
    if (tableRef.current && isLoadingMore) {
      scrollPositionRef.current = {
        scrollTop: tableRef.current.scrollTop,
        scrollHeight: tableRef.current.scrollHeight
      }
    }
  }, [isLoadingMore])

  // Restore scroll position after new data is loaded
  useEffect(() => {
    if (tableRef.current && scrollPositionRef.current && fileData && fileData.length > 0) {
      const { scrollTop, scrollHeight } = scrollPositionRef.current

      // Use multiple requestAnimationFrame calls to ensure DOM is fully updated
      const restoreScrollPosition = () => {
        if (tableRef.current) {
          const newScrollHeight = tableRef.current.scrollHeight
          const heightDifference = newScrollHeight - scrollHeight
          // Keep the user at their current position, don't jump to bottom
          tableRef.current.scrollTop = scrollTop

          // Clear the stored position after restoring
          scrollPositionRef.current = null
        }
      }

      // Use double requestAnimationFrame to ensure DOM is fully rendered
      requestAnimationFrame(() => {
        requestAnimationFrame(restoreScrollPosition)
      })
    }
  }, [fileData?.length])

  return (
    <div className={`fixed left-0 top-0 h-full bg-white shadow-2xl transition-transform duration-300 ease-in-out z-50 border-r-2 border-green-600 ${isOpen ? 'translate-x-0' : '-translate-x-full'
      }`} style={{ width: '550px', top: '52px', height: 'calc(100vh - 52px)' }}>
      <div className="flex flex-col h-full">
        {/* Drawer Header */}
        <div className="flex items-center justify-between p-4 border-b border-gray-200 bg-gray-50">
          <div className="flex items-center gap-2">
            <h3 className="text-lg font-semibold text-gray-900">Full Context</h3>
            {isLoading && (
              <span className="text-xs bg-blue-100 text-blue-800 px-2 py-1 rounded">
                <div className="flex items-center gap-2">
                  <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-green-600"></div>
                  <span>Loading context data...</span>
                </div>
              </span>
            )}
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={onClose}
            className="h-8 w-8 p-0"
          >
            <PanelLeftClose className="h-4 w-4" />
          </Button>
        </div>

        {/* Context Table */}
        <div className="flex-1 overflow-hidden">
          <div ref={tableRef} className="h-full overflow-y-auto">
            <table className="w-full">
              <thead className="bg-gray-50 sticky top-0">
                <tr>
                  <th className="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wider border-b border-gray-200 w-12">ID</th>
                  <th className="px-4 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wider border-b border-gray-200">Source</th>
                  <th className="px-4 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wider border-b border-gray-200">Target</th>
                </tr>
                <tr className="bg-gray-50">
                  <th className="px-2 py-2 border-b border-gray-200"></th>
                  <th className="px-2 py-2 border-b border-gray-200">
                    <div className="relative">
                      <Search className="absolute left-2 top-1/2 transform -translate-y-1/2 h-3 w-3 text-gray-400" />
                      <input
                        type="text"
                        placeholder="Filter source..."
                        value={sourceFilter}
                        onChange={(e) => onSourceFilterChange(e.target.value)}
                        className="w-full pl-7 pr-2 py-1 border border-gray-300 rounded text-xs focus:ring-1 focus:ring-blue-500 focus:border-transparent placeholder:text-gray-400 placeholder:font-light"
                      />
                    </div>
                  </th>
                  <th className="px-2 py-2 border-b border-gray-200">
                    <div className="relative">
                      <Search className="absolute left-2 top-1/2 transform -translate-y-1/2 h-3 w-3 text-gray-400" />
                      <input
                        type="text"
                        placeholder="Filter target..."
                        value={targetFilter}
                        onChange={(e) => onTargetFilterChange(e.target.value)}
                        className="w-full pl-7 pr-2 py-1 border border-gray-300 rounded text-xs focus:ring-1 focus:ring-blue-500 focus:border-transparent placeholder:text-gray-400 placeholder:font-light"
                      />
                    </div>
                  </th>
                </tr>
              </thead>
              <tbody className="bg-white divide-y divide-gray-200">
                {isLoading ? (
                  <tr>
                    <td colSpan={3} className="px-4 py-8 text-center text-gray-500">
                      <div className="flex items-center justify-center gap-2">
                        <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-green-600"></div>
                        Loading context data...
                      </div>
                    </td>
                  </tr>
                ) : error ? (
                  <tr>
                    <td colSpan={3} className="px-4 py-8 text-center text-gray-500">
                      <div className="flex flex-col items-center gap-2">
                        <p className="text-red-600">{error}</p>
                        {onRetry && (
                          <Button onClick={onRetry} size="sm" variant="outline">
                            Retry
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                ) : filteredContextData.length === 0 ? (
                  <tr>
                    <td colSpan={3} className="px-4 py-8 text-center text-gray-500">
                      {fileData && fileData.length > 0
                        ? `No segments match the current filters (${fileData.length} total segments available)`
                        : 'No context data available'
                      }
                    </td>
                  </tr>
                ) : (
                  filteredContextData.map((item, index) => {
                    const isActive = item.segment_order.toString() === currentSegmentId
                    return (
                      <tr
                        key={`${item.segment_order}-${index}`}
                        data-segment-id={item.segment_order.toString()}
                        className={`cursor-pointer transition-colors duration-150 ${isActive
                            ? 'bg-green-50 border-l-4 border-l-green-500'
                            : index % 2 === 0 ? 'bg-white' : 'bg-gray-50'
                          } hover:bg-gray-100`}
                        onClick={() => onSegmentSelect(item.segment_order.toString())}
                      >
                        <td className={`px-3 py-3 text-sm font-mono text-gray-900`}>
                          {item.segment_order}
                        </td>
                        <td className={`px-4 py-3 text-sm text-gray-900`}>
                          <div className="break-words leading-relaxed">
                            {item.source_text}
                          </div>
                        </td>
                        <td className={`px-4 py-3 text-sm text-gray-900`}>
                          <div className="break-words leading-relaxed">
                            {item.target_text}
                          </div>
                        </td>
                      </tr>
                    )
                  })
                )}
              </tbody>
            </table>

            {/* Loading more indicator - only show if there are more segments to load */}
            {isLoadingMore && hasMore && (
              <div className="flex items-center justify-center py-4 border-t border-gray-200 bg-gray-50">
                <div className="flex items-center gap-2 text-sm text-gray-600">
                  <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-green-600"></div>
                  Loading more segments...
                </div>
              </div>
            )}

            {/* End of data indicator removed as requested */}
          </div>
        </div>
      </div>
    </div>
  )
}
