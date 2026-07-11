import { Skeleton } from '@/components/ui/skeleton'
import { Card } from '@/components/ui/card'

interface TableSkeletonProps {
  rows?: number
  columns?: number
}

export function TableSkeleton({ rows = 5, columns = 6 }: TableSkeletonProps) {
  return (
    <Card className="overflow-hidden">
      {/* Filter header skeleton */}
      <div className="flex items-center px-4 py-2 border-b border-gray-200">
        <Skeleton className="h-8 w-20" />
      </div>

      {/* Table skeleton */}
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr className="border-b border-gray-200 bg-gray-50">
              {/* Checkbox column */}
              <th className="w-[40px] px-4 py-3">
                <Skeleton className="h-4 w-4 rounded" />
              </th>
              {/* Project Name */}
              <th className="px-4 py-3 text-left">
                <Skeleton className="h-4 w-24" />
              </th>
              {/* Client */}
              <th className="px-4 py-3 text-left">
                <Skeleton className="h-4 w-16" />
              </th>
              {/* Created On */}
              <th className="px-4 py-3 text-left">
                <Skeleton className="h-4 w-20" />
              </th>
              {/* Languages */}
              <th className="px-4 py-3 text-left">
                <Skeleton className="h-4 w-20" />
              </th>
              {/* Status */}
              <th className="px-4 py-3 text-left">
                <Skeleton className="h-4 w-16" />
              </th>
              {/* Actions */}
              <th className="px-4 py-3 text-left">
                <Skeleton className="h-4 w-16" />
              </th>
            </tr>
          </thead>
          <tbody>
            {Array.from({ length: rows }).map((_, rowIndex) => (
              <tr key={rowIndex} className="border-b border-gray-100">
                {/* Checkbox column */}
                <td className="w-[40px] px-4 py-3">
                  <Skeleton className="h-4 w-4 rounded" />
                </td>
                {/* Project Name */}
                <td className="px-4 py-3">
                  <div className="flex items-center gap-2">
                    <Skeleton className="h-3 w-3 rounded" />
                    <Skeleton className="h-4 w-32" />
                  </div>
                </td>
                {/* Client */}
                <td className="px-4 py-3">
                  <div className="flex items-center gap-2">
                    <Skeleton className="h-3 w-3 rounded" />
                    <Skeleton className="h-4 w-24" />
                  </div>
                </td>
                {/* Created On */}
                <td className="px-4 py-3">
                  <div className="flex items-center gap-2">
                    <Skeleton className="h-3 w-3 rounded" />
                    <Skeleton className="h-4 w-20" />
                  </div>
                </td>
                {/* Languages */}
                <td className="px-4 py-3">
                  <Skeleton className="h-5 w-8 rounded-full" />
                </td>
                {/* Status */}
                <td className="px-4 py-3">
                  <Skeleton className="h-6 w-20 rounded-full" />
                </td>
                {/* Actions */}
                <td className="px-4 py-3">
                  <div className="flex items-center gap-1">
                    <Skeleton className="h-8 w-8 rounded" />
                    <Skeleton className="h-8 w-8 rounded" />
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Pagination skeleton */}
      <div className="flex items-center justify-between px-4 py-3 border-t border-gray-200">
        <Skeleton className="h-4 w-32" />
        <div className="flex items-center gap-2">
          <Skeleton className="h-8 w-8 rounded" />
          <Skeleton className="h-8 w-8 rounded" />
          <Skeleton className="h-8 w-8 rounded" />
        </div>
      </div>
    </Card>
  )
} 