import { Button } from '@/components/ui/button'
import { PanelLeftClose, Search } from 'lucide-react'
import { DrawerProps, ContextData } from '../types'
import React, { useEffect, useRef, useState } from 'react'

interface FullContextDrawerProps extends DrawerProps {
  filteredData: ContextData[]
  sourceFilter: string
  targetFilter: string
  onSourceFilterChange: (value: string) => void
  onTargetFilterChange: (value: string) => void
  onSegmentSelect: (segmentId: string) => void
  currentSegmentId: string
  isLoading?: boolean
  isLoadingMore?: boolean
  hasMore?: boolean
  error?: string | null
  onRetry?: () => void
  onLoadMore?: () => void
}

export function FullContextDrawer({
  isOpen,
  onClose,
  filteredData,
  sourceFilter,
  targetFilter,
  onSourceFilterChange,
  onTargetFilterChange,
  onSegmentSelect,
  currentSegmentId,
  isLoading = false,
  isLoadingMore = false,
  hasMore = false,
  error = null,
  onRetry,
  onLoadMore
}: FullContextDrawerProps) {
  const tableRef = useRef<HTMLDivElement>(null)
  const scrollPositionRef = useRef<{ scrollTop: number; scrollHeight: number } | null>(null)

  // Local input state with debouncing (2s after user stops typing)
  const [localSourceFilter, setLocalSourceFilter] = useState(sourceFilter)
  const [localTargetFilter, setLocalTargetFilter] = useState(targetFilter)
  const sourceDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const targetDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  // Keep local state in sync when external props change (e.g., cleared elsewhere)
  useEffect(() => {
    setLocalSourceFilter(sourceFilter)
  }, [sourceFilter])

  useEffect(() => {
    setLocalTargetFilter(targetFilter)
  }, [targetFilter])

  // Debounce source filter changes (2000ms)
  useEffect(() => {
    if (sourceDebounceRef.current) clearTimeout(sourceDebounceRef.current)
    sourceDebounceRef.current = setTimeout(() => {
      onSourceFilterChange(localSourceFilter)
    }, 2000)
    return () => {
      if (sourceDebounceRef.current) clearTimeout(sourceDebounceRef.current)
    }
  }, [localSourceFilter, onSourceFilterChange])

  // Debounce target filter changes (2000ms)
  useEffect(() => {
    if (targetDebounceRef.current) clearTimeout(targetDebounceRef.current)
    targetDebounceRef.current = setTimeout(() => {
      onTargetFilterChange(localTargetFilter)
    }, 2000)
    return () => {
      if (targetDebounceRef.current) clearTimeout(targetDebounceRef.current)
    }
  }, [localTargetFilter, onTargetFilterChange])

  // Auto-scroll to active row when currentSegmentId changes
  useEffect(() => {
    if (currentSegmentId && tableRef.current && filteredData.length > 0) {
      const activeRow = tableRef.current.querySelector(`[data-segment-id="${currentSegmentId}"]`)
      if (activeRow) {
        activeRow.scrollIntoView({ behavior: 'smooth', block: 'center' })
      }
    }
  }, [currentSegmentId, filteredData.length])

  // Infinite scroll handler (optional)
  useEffect(() => {
    const handleScroll = () => {
      if (!tableRef.current || !onLoadMore || !hasMore || isLoadingMore) return
      const { scrollTop, scrollHeight, clientHeight } = tableRef.current
      const isNearBottom = scrollTop + clientHeight >= scrollHeight - 100
      if (isNearBottom) onLoadMore()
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
    if (tableRef.current && scrollPositionRef.current && filteredData && filteredData.length > 0) {
      const { scrollTop } = scrollPositionRef.current
      const restoreScrollPosition = () => {
        if (tableRef.current) {
          tableRef.current.scrollTop = scrollTop
          scrollPositionRef.current = null
        }
      }
      requestAnimationFrame(() => {
        requestAnimationFrame(restoreScrollPosition)
      })
    }
  }, [filteredData.length])

  return (
    <div className={`fixed left-0 top-0 h-full bg-white shadow-2xl transition-transform duration-300 ease-in-out z-50 border-r-2 border-green-600 ${
      isOpen ? 'translate-x-0' : '-translate-x-full'
    }`} style={{ width: '550px', top: '52px', height: 'calc(100vh - 52px)' }}>
      <div className="flex flex-col h-full">
        {/* Drawer Header */}
        <div className="flex items-center justify-between p-4 border-b border-gray-200 bg-gray-50">
          <h3 className="text-lg font-semibold text-gray-900">Full Context</h3>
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
                        value={localSourceFilter}
                        onChange={(e) => setLocalSourceFilter(e.target.value)}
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
                        value={localTargetFilter}
                        onChange={(e) => setLocalTargetFilter(e.target.value)}
                        className="w-full pl-7 pr-2 py-1 border border-gray-300 rounded text-xs focus:ring-1 focus:ring-blue-500 focus:border-transparent placeholder:text-gray-400 placeholder:font-light"
                      />
                    </div>
                  </th>
                </tr>
              </thead>
              <tbody className="bg-white divide-y divide-gray-300">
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
                          <Button onClick={onRetry} size="sm" variant="outline">Retry</Button>
                        )}
                      </div>
                    </td>
                  </tr>
                ) : filteredData.length === 0 ? (
                  <tr>
                    <td colSpan={3} className="px-4 py-8 text-center text-gray-500">No context data available</td>
                  </tr>
                ) : filteredData.map((row, index) => {
                  const isActive = row.id === currentSegmentId
                  const uniqueKey = row.id || `row-${index}`
                  return (
                    <tr
                      key={uniqueKey}
                      data-segment-id={row.id}
                      className={`cursor-pointer transition-colors duration-150 ${
                        isActive 
                          ? 'bg-blue-50 border-l-4 border-l-blue-500' 
                          : index % 2 === 0 ? 'bg-white' : 'bg-gray-50'
                      } hover:bg-gray-100`}
                      onClick={() => onSegmentSelect(row.id)}
                    >
                      <td className="px-3 py-3 text-sm font-mono text-gray-900">
                        {row.id}
                      </td>
                      <td className="px-4 py-3 text-sm text-gray-900">
                        <div className="break-words leading-relaxed">
                          {row.source}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-sm text-gray-900">
                        <div className="break-words leading-relaxed">
                          {row.target}
                        </div>
                      </td>
                    </tr>
                  )
                })}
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

            {/* End of data indicator */}
            {!hasMore && filteredData && filteredData.length > 0 && !isLoadingMore && (
              <div className="flex items-center justify-center py-4 border-t border-gray-200 bg-gray-50">
                <div className="text-sm text-gray-500">All segments loaded ({filteredData.length} total)</div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
} 