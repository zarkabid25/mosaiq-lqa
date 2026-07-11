"use client"

import React, { useState } from "react"
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from "recharts"

interface StageErrorBreakdownProps {
  statsData: any
  stageName: string
  qualityScores?: Record<string, any>
}

// Color mapping for severity levels
const SEVERITY_COLORS: Record<string, string> = {
  Critical: "#ef4444", // red
  Major: "#f97316", // orange
  Minor: "#3b82f6", // blue
}

// Color mapping for action distribution
const ACTION_COLORS: Record<string, string> = {
  Accepted: "#22c55e", // green
  Rejected: "#ef4444", // red
  Edited: "#3b82f6", // blue
  Pending: "#94a3b8", // gray
}

export function StageErrorBreakdown({ statsData, stageName, qualityScores = {} }: StageErrorBreakdownProps) {
  const [hiddenSegments, setHiddenSegments] = useState<Set<string>>(new Set())

  if (!statsData) return null

  // Map stage name to quality_framework_scores key
  const stageKeyMap: Record<string, string> = {
    'ai processing': 'ai_processing',
    'reviewer 1': 'reviewer_1',
    'translator': 'translator',
    'reviewer 2': 'reviewer_2',
    'arbitrator': 'arbitrator',
    'adjudication': 'arbitrator',
  }
  
  const stageKey = stageKeyMap[stageName.toLowerCase()] || stageName.toLowerCase().replace(/\s+/g, '_')
  const stageQualityData = qualityScores[stageKey]
  
  // Extract total_errors and score_percent from quality framework scores
  const totalErrors = stageQualityData?.total_errors ?? 0
  const scorePercent = stageQualityData?.score_percent ?? null

  const isAIProcessing = stageName.toLowerCase() === "ai processing"
  
  const handleSegmentClick = (name: string) => {
    setHiddenSegments(prev => {
      const newSet = new Set(prev)
      if (newSet.has(name)) {
        newSet.delete(name)
      } else {
        newSet.add(name)
      }
      return newSet
    })
  }

  // Common wrapper content
  const renderContent = () => {
    if (isAIProcessing) {
      // Prepare data for MQM 2.0 Error Breakdown table
      const errorBreakdownByCategory = statsData?.error_statistics?.error_breakdown_by_category || {}
      const errorBreakdownBySeverity = statsData?.error_statistics?.error_breakdown_by_severity || {}

      // Transform category data for table display
      const categoryEntries: Array<{ category: string; count: number; subCategories?: Array<{ name: string; count: number }> }> = []
      
      Object.entries(errorBreakdownByCategory).forEach(([category, value]) => {
        if (typeof value === 'object' && value !== null && !Array.isArray(value)) {
          const subCategories: Array<{ name: string; count: number }> = []
          let totalCount = 0
          
          Object.entries(value as Record<string, any>).forEach(([subCat, subCount]) => {
            const count = typeof subCount === 'number' ? subCount : 0
            subCategories.push({ name: subCat, count })
            totalCount += count
          })
          
          categoryEntries.push({
            category,
            count: totalCount,
            subCategories: subCategories.length > 0 ? subCategories : undefined,
          })
        } else {
          categoryEntries.push({
            category,
            count: typeof value === 'number' ? value : 0,
          })
        }
      })

      const severityData = Object.entries(errorBreakdownBySeverity).map(([name, value]) => ({
        name,
        value: value as number,
      }))

      const visibleSeverityData = severityData.filter(item => !hiddenSegments.has(item.name))
      const visibleTotalSeverity = visibleSeverityData.reduce((sum, item) => sum + item.value, 0)

      return (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 w-full">
          {/* Left Side: Error Breakdown Table */}
          <div className="bg-white border border-gray-200 rounded-lg p-4">
            <h4 className="text-sm font-semibold mb-4 text-gray-900">
              Error Breakdown
            </h4>
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-gray-200">
                    <th className="text-left py-2 px-3 text-xs font-medium text-gray-700 uppercase tracking-wider">
                      Category
                    </th>
                    <th className="text-right py-2 px-3 text-xs font-medium text-gray-700 uppercase tracking-wider">
                      Count
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {categoryEntries.length > 0 ? (
                    categoryEntries.map((item, index) => (
                      <React.Fragment key={index}>
                        <tr className="border-b border-gray-100">
                          <td className="py-2 px-3 text-sm font-medium text-gray-900">
                            {item.category}
                          </td>
                          <td className="py-2 px-3 text-sm font-semibold text-gray-900 text-right">
                            {item.count}
                          </td>
                        </tr>
                        {item.subCategories && item.subCategories.map((subCat, subIndex) => (
                          <tr key={`${index}-${subIndex}`} className="border-b border-gray-50 bg-gray-50/50">
                            <td className="py-1.5 px-3 pl-6 text-sm text-gray-700">
                              {subCat.name}
                            </td>
                            <td className="py-1.5 px-3 text-sm font-medium text-gray-700 text-right">
                              {subCat.count}
                            </td>
                          </tr>
                        ))}
                      </React.Fragment>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={2} className="py-4 text-center text-sm text-gray-500">
                        No error data available
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Right Side: Error Severity Distribution Donut Chart */}
          <div className="bg-white border border-gray-200 rounded-lg p-4">
            <h4 className="text-sm font-semibold mb-4 text-gray-900">
              Error Severity Distribution
            </h4>
            {severityData.length > 0 ? (
              <div className="flex flex-col items-center">
                {visibleSeverityData.length > 0 && visibleTotalSeverity > 0 ? (
                  <ResponsiveContainer width="100%" height={250}>
                    <PieChart>
                      <Pie
                        data={visibleSeverityData}
                        cx="50%"
                        cy="50%"
                        innerRadius={60}
                        outerRadius={100}
                        paddingAngle={2}
                        dataKey="value"
                      >
                        {visibleSeverityData.map((entry, index) => (
                          <Cell
                            key={`cell-${index}`}
                            fill={SEVERITY_COLORS[entry.name] || "#94a3b8"}
                            style={{ cursor: "pointer" }}
                            onClick={() => handleSegmentClick(entry.name)}
                          />
                        ))}
                      </Pie>
                      <Tooltip
                        formatter={(value: number, name: string, props: any) => {
                          const segmentName = props.payload?.name || name
                          return [value, segmentName]
                        }}
                        contentStyle={{
                          backgroundColor: "white",
                          border: "1px solid #e5e7eb",
                          borderRadius: "6px",
                        }}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="flex items-center justify-center h-[250px] text-sm text-gray-500">
                    All segments are hidden. Click on items below to show them.
                  </div>
                )}
                <div className="mt-4 space-y-2 w-full">
                  {severityData.map((entry, index) => {
                    const isHidden = hiddenSegments.has(entry.name)
                    return (
                      <div
                        key={index}
                        className={`flex items-center justify-between text-sm cursor-pointer hover:bg-gray-50 p-1 rounded ${
                          isHidden ? "opacity-50 line-through" : ""
                        }`}
                        onClick={() => handleSegmentClick(entry.name)}
                      >
                        <div className="flex items-center gap-2">
                          <div
                            className="w-3 h-3 rounded"
                            style={{
                              backgroundColor: SEVERITY_COLORS[entry.name] || "#94a3b8",
                            }}
                          />
                          <span className="text-gray-700">{entry.name}</span>
                        </div>
                        <span className="font-semibold text-gray-900">
                          {entry.value}
                        </span>
                      </div>
                    )
                  })}
                </div>
              </div>
            ) : (
              <div className="flex items-center justify-center h-[250px] text-sm text-gray-500">
                No severity data available
              </div>
            )}
          </div>
        </div>
      )
    }

    // For other stages: Show action distribution
    const actionDistribution = statsData?.action_distribution || {}
    const accept = actionDistribution.accept || 0
    const reject = actionDistribution.reject || 0
    const edit = actionDistribution.edit || 0
    const pending = actionDistribution.pending || 0
    
    const totalReviewed = accept + reject + edit + pending
    const isTranslator = stageName.toLowerCase() === "translator"
    const acceptLabel = isTranslator ? "Agree" : "Accepted"
    const rejectLabel = isTranslator ? "Disagree" : "Rejected"
    
    const actionData = [
      { name: "Total Reviewed", value: totalReviewed, color: "#6b7280" },
      { name: acceptLabel, value: accept, color: ACTION_COLORS.Accepted },
      { name: rejectLabel, value: reject, color: ACTION_COLORS.Rejected },
    ]
    
    if (!isTranslator) {
      actionData.push({ name: "Edited", value: edit, color: ACTION_COLORS.Edited })
    }
    
    const chartData = actionData.filter(item => item.name !== "Total Reviewed" && item.value > 0)
    const visibleChartData = chartData.filter(item => !hiddenSegments.has(item.name))
    const visibleTotalChart = visibleChartData.reduce((sum, item) => sum + item.value, 0)

    return (
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 w-full">
        <div className="bg-white border border-gray-200 rounded-lg p-4">
          <h4 className="text-sm font-semibold mb-4 text-gray-900">
            Action Distribution
          </h4>
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-gray-200">
                  <th className="text-left py-2 px-3 text-xs font-medium text-gray-700 uppercase tracking-wider">
                    Action
                  </th>
                  <th className="text-right py-2 px-3 text-xs font-medium text-gray-700 uppercase tracking-wider">
                    Count
                  </th>
                </tr>
              </thead>
              <tbody>
                {actionData.map((item, index) => (
                  <tr key={index} className="border-b border-gray-100">
                    <td className="py-2 px-3 text-sm font-medium text-gray-900">
                      {item.name}
                    </td>
                    <td className="py-2 px-3 text-sm font-semibold text-gray-900 text-right">
                      {item.value}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="bg-white border border-gray-200 rounded-lg p-4">
          <h4 className="text-sm font-semibold mb-4 text-gray-900">
            Action Distribution Chart
          </h4>
          {chartData.length > 0 ? (
            <div className="flex flex-col items-center">
              {visibleChartData.length > 0 && visibleTotalChart > 0 ? (
                <ResponsiveContainer width="100%" height={250}>
                  <PieChart>
                    <Pie
                      data={visibleChartData}
                      cx="50%"
                      cy="50%"
                      innerRadius={60}
                      outerRadius={100}
                      paddingAngle={2}
                      dataKey="value"
                    >
                      {visibleChartData.map((entry, index) => (
                        <Cell
                          key={`cell-${index}`}
                          fill={entry.color}
                          style={{ cursor: "pointer" }}
                          onClick={() => handleSegmentClick(entry.name)}
                        />
                      ))}
                    </Pie>
                    <Tooltip
                      formatter={(value: number) => [value, "Count"]}
                      contentStyle={{
                        backgroundColor: "white",
                        border: "1px solid #e5e7eb",
                        borderRadius: "6px",
                      }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex items-center justify-center h-[250px] text-sm text-gray-500">
                  All segments are hidden. Click on items below to show them.
                </div>
              )}
              <div className="mt-4 space-y-2 w-full">
                {chartData.map((entry, index) => {
                  const isHidden = hiddenSegments.has(entry.name)
                  return (
                    <div
                      key={index}
                      className={`flex items-center justify-between text-sm cursor-pointer hover:bg-gray-50 p-1 rounded ${
                        isHidden ? "opacity-50 line-through" : ""
                      }`}
                      onClick={() => handleSegmentClick(entry.name)}
                    >
                      <div className="flex items-center gap-2">
                        <div
                          className="w-3 h-3 rounded"
                          style={{
                            backgroundColor: entry.color,
                          }}
                        />
                        <span className="text-gray-700">{entry.name}</span>
                      </div>
                      <span className="font-semibold text-gray-900">
                        {entry.value}
                      </span>
                    </div>
                  )
                })}
              </div>
            </div>
          ) : (
            <div className="flex items-center justify-center h-[250px] text-sm text-gray-500">
              No action data available
            </div>
          )}
        </div>
      </div>
    )
  }

  return (
    <div className="w-full">
      <div className="mt-4">
        {/* Summary Cards for total_errors and score_percent */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
          <div className="bg-white border border-gray-200 rounded-lg p-4">
            <div className="flex flex-col gap-3">
              <div className="flex items-center gap-3">
                <div className="h-10 w-10 rounded-full bg-red-50 border border-red-100 flex items-center justify-center">
                  <span className="material-icons-round text-red-600 text-base">
                    error
                  </span>
                </div>
                <div className="text-xs font-medium uppercase tracking-wide text-gray-500">
                  Total Errors
                </div>
              </div>
              <div className="text-2xl font-bold text-gray-900">
                {totalErrors}
              </div>
            </div>
          </div>
          <div className="bg-white border border-gray-200 rounded-lg p-4">
            <div className="flex flex-col gap-3">
              <div className="flex items-center gap-3">
                <div className="h-10 w-10 rounded-full bg-blue-50 border border-blue-100 flex items-center justify-center">
                  <span className="material-icons-round text-blue-600 text-base">
                    percent
                  </span>
                </div>
                <div className="text-xs font-medium uppercase tracking-wide text-gray-500">
                  Score Percent
                </div>
              </div>
              <div className="text-2xl font-bold text-gray-900">
                {scorePercent != null ? `${scorePercent}%` : '—'}
              </div>
            </div>
          </div>
        </div>
        {renderContent()}
      </div>
    </div>
  )
}
