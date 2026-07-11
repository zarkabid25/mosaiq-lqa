"use client"

import React, { useState, useEffect } from "react"
import { apiRequest } from "@/services/api"
import { deleteJob } from "@/services/jobService"
import { useQueryClient } from '@tanstack/react-query'
import { Card, CardContent } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"
import { Avatar } from "@/components/ui/avatar"
import { MoreHorizontal, FileText, Globe, Filter as FilterIcon, Trash2, X, UserCheck, User, Bot, Zap, Languages, UserCheck2, Gavel, CheckCircle, ChevronLeft, ChevronRight, FileEdit } from "lucide-react"

const EditIcon = (props: any) => {
  return (
    <svg
      aria-hidden="true"
      fill="none"
      focusable="false"
      height="1em"
      role="presentation"
      viewBox="0 0 20 20"
      width="1em"
      {...props}
    >
      <path
        d="M11.05 3.00002L4.20835 10.2417C3.95002 10.5167 3.70002 11.0584 3.65002 11.4334L3.34169 14.1334C3.23335 15.1084 3.93335 15.775 4.90002 15.6084L7.58335 15.15C7.95835 15.0834 8.48335 14.8084 8.74168 14.525L15.5834 7.28335C16.7667 6.03335 17.3 4.60835 15.4583 2.86668C13.625 1.14168 12.2334 1.75002 11.05 3.00002Z"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeMiterlimit={10}
        strokeWidth={1.5}
      />
      <path
        d="M9.90833 4.20831C10.2667 6.50831 12.1333 8.26665 14.45 8.49998"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeMiterlimit={10}
        strokeWidth={1.5}
      />
      <path
        d="M2.5 18.3333H17.5"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeMiterlimit={10}
        strokeWidth={1.5}
      />
    </svg>
  );
};
import { StatusBadge } from "./status-badge"
import { CompactStagePipeline } from "./compact-stage-pipeline"
import { StagePopup } from "./stage-popup"
import { ConfirmationModal } from "./jobs/enhanced-jobs-table/confirmation-modal"
import { EditModal } from "./jobs/enhanced-jobs-table/edit-modal"
import { AIProcessingModal } from "./jobs/ai-processing-modal"
import Link from "next/link"
import { toast } from "@/lib/toast"
import { adjustJobQueueCount, requestJobQueueRefresh } from "@/lib/job-queue-events"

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

interface QualityScore {
  is_pass: boolean
  score_percent?: number
  [key: string]: any
}

interface Job {
  id: string
  name: string
  sourceLanguage: string
  targetLanguage: string
  language: string
  stages: StageData[]
  status: "pending" | "in-progress" | "review" | "completed" | "on-hold" | "draft" | "ready" | "ai_failed"
  overall_status?: string
  current_stage?: string
  current_stage_status?: string
  created_by?: string
  is_draft?: boolean
  is_pass?: boolean | null
  project?: number
  quality_score?: QualityScore | null
}

interface PaginationInfo {
  current_page: number;
  page_size: number;
  total_pages: number;
  total_items: number;
  has_next: boolean;
  has_previous: boolean;
  next_page: number | null;
  previous_page: number | null;
}

interface JobsTableProps {
  jobs: Job[];
  pagination?: PaginationInfo;
  pageSizeOptions?: number[];
  onPaginationChange?: (page: number, pageSize: number) => void;
  searchValue?: string;
  onSearchChange?: (value: string) => void;
  orderBy?: string;
  orderDirection?: 'asc' | 'desc';
  onOrderChange?: (orderBy: string, orderDirection: 'asc' | 'desc') => void;
  isLoading?: boolean;
  hideActions?: boolean;
}

export function JobsTable({ jobs, pagination, pageSizeOptions, onPaginationChange, searchValue, onSearchChange, orderBy, orderDirection, onOrderChange, isLoading = false, hideActions = false }: JobsTableProps) {
  const queryClient = useQueryClient()
  const [selectedStage, setSelectedStage] = useState<StageData | null>(null);
  const [isPopupOpen, setIsPopupOpen] = useState(false);
  const [showFilters, setShowFilters] = useState(false);
  const [rowSelection, setRowSelection] = useState<Record<number, boolean>>({});
  const [editModalOpen, setEditModalOpen] = useState(false);
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [bulkDeleteModalOpen, setBulkDeleteModalOpen] = useState(false);
  const [aiProcessingModalOpen, setAiProcessingModalOpen] = useState(false);
  const [aiProcessingSubmitting, setAiProcessingSubmitting] = useState(false);
  const [selectedJob, setSelectedJob] = useState<any>(null);
  const [selectedJobsForProcessing, setSelectedJobsForProcessing] = useState<Job[]>([]);
  const [columnFilters, setColumnFilters] = useState<any[]>([]);
  const [processingJobs, setProcessingJobs] = useState<Set<string>>(new Set());


  const handleStageClick = (stage: StageData) => {
    setSelectedStage(stage);
    setIsPopupOpen(true);
  };

  // Helper to get selected job indices
  const getSelectedJobIndices = () => Object.keys(rowSelection).filter(index => rowSelection[parseInt(index)])

  // Helper to check if all selected jobs are valid for AI processing
  const canInitiateAIProcessing = () => {
    const selectedJobIndices = getSelectedJobIndices()
    if (selectedJobIndices.length === 0) return false

    return selectedJobIndices.every(index => {
      const job = filteredJobs[parseInt(index)]
      if (!job) return false
      return job.is_draft !== true && (job.current_stage_status || job.status) !== "in-progress"
    })
  }

  // Helper to get AI processing tooltip message
  const getAIProcessingTooltipMessage = () => {
    const selectedJobIndices = getSelectedJobIndices()
    if (selectedJobIndices.length === 0) return 'Select at least one job'

    const allJobsValid = selectedJobIndices.every(index => {
      const job = filteredJobs[parseInt(index)]
      if (!job) return false
      return job.is_draft !== true
    })

    if (!allJobsValid) return 'Draft jobs cannot be initiated. Please finalize them first.'

    const allJobsValidStatus = selectedJobIndices.every(index => {
      const job = filteredJobs[parseInt(index)]
      if (!job) return false
      return (job.current_stage_status || job.status) !== "in-progress"
    })

    if (!allJobsValidStatus) return 'Jobs that are currently in progress cannot be initiated.'

    return ''
  }

  // Helper to check if bulk delete is allowed
  const canDeleteSelectedJobs = () => {
    if (!hasSelectedRows) return false

    const selectedJobIndices = getSelectedJobIndices()
    return selectedJobIndices.every(index => {
      const job = filteredJobs[parseInt(index)]
      if (!job) return true
      return job.current_stage_status !== "in-progress"
    })
  }

  // Helper to get delete button tooltip message
  const getDeleteTooltipMessage = () => {
    if (!hasSelectedRows) return 'Select at least one job'
    return 'Cannot delete jobs that are in progress.'
  }


  // Handler for ordering (server-side only)
  const handleOrderClick = (column: string) => {
    let newDirection: 'asc' | 'desc' = 'asc';
    if (orderBy === column) {
      newDirection = orderDirection === 'asc' ? 'desc' : 'asc';
    }
    if (onOrderChange) {
      onOrderChange(column, newDirection);
    }
  };

  const selectedRows = Object.values(rowSelection).filter(Boolean).length;
  const hasSelectedRows = selectedRows > 0;


  const handleEdit = (job: Job) => {
    setSelectedJob(job);
    setEditModalOpen(true);
  };

  const handleDelete = (job: Job) => {
    setSelectedJob(job);
    setDeleteModalOpen(true);
  };

  const handleConfirmDelete = async () => {
    if (!selectedJob) return;

    try {
      const response = await deleteJob(parseInt(selectedJob.id));

      if (response.success) {
        toast.success("Job deleted successfully");
        setDeleteModalOpen(false);
        setSelectedJob(null);
        // Invalidate job list queries to refresh the data
        queryClient.invalidateQueries({ queryKey: ['jobList'] });
        queryClient.invalidateQueries({ queryKey: ['projectJobList'] });
      } else {
        toast.error(response.message || "Failed to delete job");
      }
    } catch (error) {
      console.error('Error deleting job:', error);
      toast.error("An unexpected error occurred while deleting the job");
    }
  };

  const handleBulkDelete = () => {
    setBulkDeleteModalOpen(true);
  };

  const handleConfirmBulkDelete = async () => {
    // Apply client-side filtering to get the correct jobs
    const currentFilteredJobs = jobs.filter((job: Job) => {
      return columnFilters.every((filter: any) => {
        switch (filter.id) {
          case 'status':
            if (filter.value === 'draft') {
              return job.is_draft === true || (job.current_stage_status || job.status) === 'draft';
            }
            return (job.current_stage_status || job.status) === filter.value;
          case 'language':
            return job.language?.toLowerCase().includes(filter.value.toLowerCase());
          case 'stages':
            return job.current_stage?.toLowerCase().includes(filter.value.toLowerCase());
          default:
            return true;
        }
      });
    });

    const selectedJobIds = Object.keys(rowSelection)
      .filter(index => rowSelection[parseInt(index)])
      .map(index => currentFilteredJobs[parseInt(index)]?.id);

    if (selectedJobIds.length === 0) return;

    try {
      const deletePromises = selectedJobIds.map(jobId => deleteJob(parseInt(jobId)));
      const results = await Promise.all(deletePromises);

      const successCount = results.filter(r => r.success).length;
      const failCount = results.length - successCount;

      if (successCount > 0) {
        toast.success(`${successCount} job(s) deleted successfully${failCount > 0 ? `, ${failCount} failed` : ''}`);
      }

      if (failCount > 0 && successCount === 0) {
        toast.error("Failed to delete selected jobs");
      }

      setBulkDeleteModalOpen(false);
      setRowSelection({});
      // Invalidate job list queries to refresh the data
      queryClient.invalidateQueries({ queryKey: ['jobList'] });
      queryClient.invalidateQueries({ queryKey: ['projectJobList'] });
    } catch (error) {
      console.error('Error deleting jobs:', error);
      toast.error("An unexpected error occurred while deleting jobs");
    }
  };


  const handleInitiateJobs = () => {
    // Apply client-side filtering to get the correct jobs
    const currentFilteredJobs = jobs.filter((job: Job) => {
      return columnFilters.every((filter: any) => {
        switch (filter.id) {
          case 'status':
            if (filter.value === 'draft') {
              return job.is_draft === true || (job.current_stage_status || job.status) === 'draft';
            }
            return (job.current_stage_status || job.status) === filter.value;
          case 'language':
            return job.language?.toLowerCase().includes(filter.value.toLowerCase());
          case 'stages':
            return job.current_stage?.toLowerCase().includes(filter.value.toLowerCase());
          case 'name':
            return job.name?.toLowerCase().includes(filter.value.toLowerCase());
          case 'created_by':
            return job.created_by?.toLowerCase().includes(filter.value.toLowerCase());
          default:
            return true;
        }
      });
    });

    const selectedJobs = Object.keys(rowSelection)
      .filter(index => rowSelection[parseInt(index)])
      .map(index => currentFilteredJobs[parseInt(index)])
      .filter(job => job); // Remove any undefined values

    if (selectedJobs.length === 0) return;

    // Open the confirmation modal with selected jobs
    setSelectedJobsForProcessing(selectedJobs);
    setAiProcessingModalOpen(true);
  };

  const handleConfirmAIProcessing = async (orderedJobIds: string[]) => {
    console.log('Adding jobs to queue in order:', orderedJobIds);

    // Add all selected jobs to processing state
    setProcessingJobs((prev: Set<string>) => new Set([...prev, ...orderedJobIds]));
    setAiProcessingSubmitting(true);

    try {
      console.log('Adding jobs to AI processing queue:', orderedJobIds);

      // Prepare payload with job_id and order
      const queuePayload = orderedJobIds.map((jobId, index) => ({
        job_id: parseInt(jobId),
        order: index + 1
      }));

      console.log('Queue payload:', queuePayload);

      // Call API to add jobs to queue
      const result = await apiRequest('/jobs/ai-processing/queue/add/', 'POST', queuePayload);
      console.log('Queue API result:', result);

      // Remove jobs from processing state after successful API call
      setProcessingJobs((prev: Set<string>) => {
        const newSet = new Set(prev);
        orderedJobIds.forEach(jobId => newSet.delete(jobId));
        return newSet;
      });

      // Clear selection and close modal after successful initiation
      setRowSelection({});
      setAiProcessingModalOpen(false);

      // Show success toast
      const jobCount = orderedJobIds.length;
      toast.success(
        jobCount === 1
          ? 'Job added to AI processing queue successfully'
          : `${jobCount} jobs added to AI processing queue`
      );

      adjustJobQueueCount(jobCount);
      requestJobQueueRefresh();

      console.log('Jobs added to queue successfully');

    } catch (error) {
      console.error('Error adding jobs to queue:', error);

      // Show error toast
      toast.error('Failed to add jobs to AI processing queue');

      // Remove jobs from processing state on error
      setProcessingJobs((prev: Set<string>) => {
        const newSet = new Set(prev);
        orderedJobIds.forEach(jobId => newSet.delete(jobId));
        return newSet;
      });
    } finally {
      setAiProcessingSubmitting(false);
    }
  };

  const handleStageAction = (stage: StageData) => {
    // Handle different stage actions based on stage name
    switch (stage.name.toLowerCase()) {
      case 'reviewer 1':
        window.open(`/review/${selectedJob?.id}`, '_blank', 'width=1400,height=900,scrollbars=no,resizable=yes')
        break;
      case 'translator':
        window.open(`/translator/${selectedJob?.id}`, '_blank', 'width=1400,height=900,scrollbars=no,resizable=yes')
        break;
      case 'reviewer 2':
        window.open(`/reviewer2/${selectedJob?.id}`, '_blank', 'width=1400,height=900,scrollbars=no,resizable=yes')
        break;
      case 'arbitrator':
        window.open(`/arbitrator/${selectedJob?.id}`, '_blank', 'width=1400,height=900,scrollbars=no,resizable=yes')
        break;
      default:
        console.log('Unknown stage:', stage.name)
    }
  };

  const currentOrderBy = orderBy;
  const currentOrderDirection = orderDirection;

  // Apply client-side filtering to jobs
  const filteredJobs = jobs.filter((job: Job) => {
    // Apply column filters
    return columnFilters.every((filter: any) => {
      switch (filter.id) {
        case 'status':
          if (filter.value === 'draft') {
            return job.is_draft === true || (job.current_stage_status || job.status) === 'draft';
          }
          return (job.current_stage_status || job.status) === filter.value;
        case 'language':
          return job.language?.toLowerCase().includes(filter.value.toLowerCase());
        case 'stages':
          return job.stages.some((stage: any) => stage.name === filter.value);
        case 'name':
          return job.name?.toLowerCase().includes(filter.value.toLowerCase());
        case 'created_by':
          return job.created_by?.toLowerCase().includes(filter.value.toLowerCase());
        default:
          return true;
      }
    });
  });

  // Accept pagination and handlers from props
  return (
    <>
      <div className="mt-6">
        {/* Bulk Actions Toolbar - always visible; buttons disabled when none selected */}
        <div className="flex items-center px-4 py-3 bg-white">
          <span className="text-sm text-gray-600">
            {hasSelectedRows ? `${selectedRows} item${selectedRows > 1 ? 's' : ''} selected` : 'Select jobs to perform bulk actions'}
          </span>
          <div className="flex items-center gap-2 ml-auto">
            {(() => {
              const aiDisabled = !canInitiateAIProcessing()
              const tooltipMessage = getAIProcessingTooltipMessage()

              return (
                <TooltipProvider>
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <span className="inline-flex">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={handleInitiateJobs}
                          disabled={aiDisabled}
                          className={`${aiDisabled ? 'gap-2 bg-gray-100 text-gray-500 border-2 border-gray-300 cursor-not-allowed' : 'gap-2 bg-[#00ab7d]/10 text-[#00ab7d] border-[#00ab7d]/20 hover:bg-[#00ab7d]/20 hover:text-[#00ab7d] hover:border-[#00ab7d]/30'}`}
                        >
                          <svg xmlns="http://www.w3.org/2000/svg" height="16px" viewBox="0 -960 960 960" width="16px" fill="currentColor"><path d="m176-120-56-56 301-302-181-45 198-123-17-234 179 151 216-88-87 217 151 178-234-16-124 198-45-181-301 301Zm24-520-80-80 80-80 80 80-80 80Zm355 197 48-79 93 7-60-71 35-86-86 35-71-59 7 92-79 49 90 22 23 90Zm165 323-80-80 80-80 80 80-80 80ZM569-570Z" /></svg>
                          AI Processing
                        </Button>
                      </span>
                    </TooltipTrigger>
                    {aiDisabled && (
                      <TooltipContent className="bg-white text-gray-900 text-sm rounded-lg border border-gray-200 shadow-sm">
                        <p>{tooltipMessage}</p>
                      </TooltipContent>
                    )}
                  </Tooltip>
                </TooltipProvider>
              )
            })()}
            {(() => {
              const deleteDisabled = !canDeleteSelectedJobs()
              const tooltipMessage = getDeleteTooltipMessage()

              return (
                <TooltipProvider>
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <span className="inline-flex">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={handleBulkDelete}
                          disabled={deleteDisabled}
                          className={`gap-2 ${deleteDisabled ? 'bg-gray-100 text-gray-500 border-2 border-gray-300 cursor-not-allowed' : 'bg-red-50 text-red-700 border-red-200 hover:bg-red-100 hover:text-red-800 hover:border-red-300'}`}
                        >
                          <Trash2 className="h-4 w-4 ${deleteDisabled ? 'text-gray-400' : 'text-red-500'}" />
                          Delete Selected
                        </Button>
                      </span>
                    </TooltipTrigger>
                    {deleteDisabled && (
                      <TooltipContent className="bg-white text-gray-900 text-sm rounded-lg border border-gray-200 shadow-sm">
                        <p>{tooltipMessage}</p>
                      </TooltipContent>
                    )}
                  </Tooltip>
                </TooltipProvider>
              )
            })()}
          </div>
        </div>

        <div className="bg-white border border-gray-200 overflow-hidden rounded-xl mt-0">
          {/* Active Filters */}
          {columnFilters.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 px-4 py-2 border-b border-gray-100">
              {columnFilters.map((filter) => (
                <Badge
                  key={filter.id}
                  variant="outline"
                  className="px-2 py-1 flex items-center gap-1 bg-gray-50"
                >
                  {filter.id}: {filter.value}
                  <Button
                    variant="ghost"
                    onClick={() => {
                      setColumnFilters((prev: any[]) => prev.filter((f: any) => f.id !== filter.id));
                    }}
                    className="h-4 w-4 p-0 hover:bg-transparent ml-1"
                  >
                    <X className="h-3 w-3" />
                  </Button>
                </Badge>
              ))}
              {columnFilters.length > 0 && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setColumnFilters([]);
                  }}
                  className="text-sm text-gray-500 hover:text-gray-700"
                >
                  Clear all
                </Button>
              )}
            </div>
          )}

          <div className="overflow-x-auto relative z-10">
            <table className="w-full">
              <thead className="sticky top-0 z-20">
                {(() => {
                  const headerGroup = {
                    headers: [
                      { id: 'checkbox', isPlaceholder: false, column: { getCanSort: () => false } },
                      { id: 'name', isPlaceholder: false, column: { getCanSort: () => true, getToggleSortingHandler: () => () => handleOrderClick('name') } },
                      { id: 'language', isPlaceholder: false, column: { getCanSort: () => false } },
                      { id: 'stages', isPlaceholder: false, column: { getCanSort: () => false } },
                      { id: 'status', isPlaceholder: false, column: { getCanSort: () => false } },
                      { id: 'quality_score', isPlaceholder: false, column: { getCanSort: () => false } },
                      { id: 'actions', isPlaceholder: false, column: { getCanSort: () => false } }
                    ]
                  };

                  return (
                    <>
                      {/* Column Headers */}
                      <tr
                        className="bg-[#F7F8F9]"
                        style={{
                          borderBottom: '1px solid rgba(28,51,84,0.06)',
                          height: 44,
                        }}
                      >
                        {!hideActions && (
                          <th className="w-[48px] px-5" style={{ paddingTop: 12, paddingBottom: 12 }}>
                            <div className="flex items-center">
                              <div className="relative">
                                <input
                                  type="checkbox"
                                  className="sr-only"
                                  checked={selectedRows === filteredJobs.length && filteredJobs.length > 0}
                                  onChange={(e) => {
                                    if (e.target.checked) {
                                      const newSelection: any = {};
                                      filteredJobs.forEach((job, index) => {
                                        newSelection[index] = true;
                                      });
                                      setRowSelection(newSelection);
                                    } else {
                                      setRowSelection({});
                                    }
                                  }}
                                />
                                <div
                                  className={`
                                  flex h-[18px] w-[18px] cursor-pointer items-center justify-center rounded border transition-colors
                                  ${selectedRows === filteredJobs.length && filteredJobs.length > 0
                                      ? 'bg-[#1FAA73] border-[#1FAA73]'
                                      : 'bg-white border-[rgba(8,31,64,0.2)] hover:border-[#1FAA73]'
                                    }
                                `}
                                  onClick={() => {
                                    const isCurrentlySelected = selectedRows === filteredJobs.length && filteredJobs.length > 0;
                                    if (isCurrentlySelected) {
                                      setRowSelection({});
                                    } else {
                                      const newSelection: any = {};
                                      filteredJobs.forEach((job, index) => {
                                        newSelection[index] = true;
                                      });
                                      setRowSelection(newSelection);
                                    }
                                  }}
                                >
                                  {selectedRows === filteredJobs.length && filteredJobs.length > 0 && (
                                    <svg
                                      className="h-2.5 w-2.5 text-white"
                                      fill="currentColor"
                                      viewBox="0 0 20 20"
                                    >
                                      <path
                                        fillRule="evenodd"
                                        d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                                        clipRule="evenodd"
                                      />
                                    </svg>
                                  )}
                                </div>
                              </div>
                            </div>
                          </th>
                        )}
                        <th
                          className="px-5 text-left"
                          style={{
                            paddingTop: 12,
                            paddingBottom: 12,
                            fontFamily: 'Inter, sans-serif',
                            fontWeight: 500,
                            fontSize: 12,
                            lineHeight: 1.21,
                            letterSpacing: '0.04em',
                            textTransform: 'uppercase',
                            color: 'rgba(8, 31, 64, 0.7)',
                          }}
                        >
                          <div className="flex items-center justify-between">
                            <div>
                              Job Name
                            </div>
                          </div>
                        </th>

                        <th
                          className="px-5 text-left"
                          style={{
                            paddingTop: 12,
                            paddingBottom: 12,
                            fontFamily: 'Inter, sans-serif',
                            fontWeight: 500,
                            fontSize: 12,
                            lineHeight: 1.21,
                            letterSpacing: '0.04em',
                            textTransform: 'uppercase',
                            color: 'rgba(8, 31, 64, 0.7)',
                          }}
                        >
                          <div className="flex items-center justify-between">
                            <div>Language</div>
                          </div>
                        </th>
                        <th
                          className="px-5 text-left"
                          style={{
                            paddingTop: 12,
                            paddingBottom: 12,
                            fontFamily: 'Inter, sans-serif',
                            fontWeight: 500,
                            fontSize: 12,
                            lineHeight: 1.21,
                            letterSpacing: '0.04em',
                            textTransform: 'uppercase',
                            color: 'rgba(8, 31, 64, 0.7)',
                          }}
                        >
                          <div className="flex items-center justify-between">
                            <div>Stages</div>
                          </div>
                        </th>
                        <th
                          className="px-5 text-left"
                          style={{
                            paddingTop: 12,
                            paddingBottom: 12,
                            fontFamily: 'Inter, sans-serif',
                            fontWeight: 500,
                            fontSize: 12,
                            lineHeight: 1.21,
                            letterSpacing: '0.04em',
                            textTransform: 'uppercase',
                            color: 'rgba(8, 31, 64, 0.7)',
                          }}
                        >
                          <div className="flex items-center justify-between">
                            <div>Status</div>
                          </div>
                        </th>
                        <th
                          className="px-5 text-left"
                          style={{
                            paddingTop: 12,
                            paddingBottom: 12,
                            fontFamily: 'Inter, sans-serif',
                            fontWeight: 500,
                            fontSize: 12,
                            lineHeight: 1.21,
                            letterSpacing: '0.04em',
                            textTransform: 'uppercase',
                            color: 'rgba(8, 31, 64, 0.7)',
                          }}
                        >
                          <div className="flex items-center justify-between">
                            <div>Quality Score</div>
                          </div>
                        </th>
                        {!hideActions && (
                          <th
                            className="px-5 text-left"
                            style={{
                              paddingTop: 12,
                              paddingBottom: 12,
                              fontFamily: 'Inter, sans-serif',
                              fontWeight: 500,
                              fontSize: 12,
                              lineHeight: 1.21,
                              letterSpacing: '0.04em',
                              textTransform: 'uppercase',
                              color: 'rgba(8, 31, 64, 0.7)',
                            }}
                          >
                            <div className="flex items-center justify-between">
                              <div>Actions</div>
                              <Button
                                variant="ghost"
                                size="sm"
                                className="h-8 w-8 p-0 hover:bg-[rgba(8,31,64,0.04)]"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setShowFilters(!showFilters);
                                }}
                              >
                                <FilterIcon className="h-4 w-4 text-[rgba(8,31,64,0.7)]" />
                              </Button>
                            </div>
                          </th>
                        )}
                      </tr>
                      {showFilters && (
                        <tr className="border-b border-gray-100 bg-white">
                          {!hideActions && <th className="w-[48px] px-5 py-3"></th>} {/* Checkbox column */}
                          <th className="px-5 py-3">
                            <input
                              type="text"
                              className="border rounded px-2 py-1 text-xs w-full"
                              onChange={(e) => {
                                const value = e.target.value;
                                if (value) {
                                  setColumnFilters((prev: any[]) => [...prev.filter((f: any) => f.id !== 'name'), { id: 'name', value }]);
                                } else {
                                  setColumnFilters((prev: any[]) => prev.filter((f: any) => f.id !== 'name'));
                                }
                              }}
                            />
                          </th>

                          <th className="px-5 py-3">
                            <input
                              type="text"
                              className="border rounded px-2 py-1 text-xs w-full"
                              onChange={(e) => {
                                const value = e.target.value;
                                if (value) {
                                  setColumnFilters((prev: any[]) => [...prev.filter((f: any) => f.id !== 'language'), { id: 'language', value }]);
                                } else {
                                  setColumnFilters((prev: any[]) => prev.filter((f: any) => f.id !== 'language'));
                                }
                              }}
                            />
                          </th>
                          <th className="px-5 py-3">
                            <select
                              className="border rounded px-2 py-1 text-xs w-full"
                              onChange={(e) => {
                                const value = e.target.value;
                                if (value && value !== 'all') {
                                  setColumnFilters((prev: any[]) => [...prev.filter((f: any) => f.id !== 'stages'), { id: 'stages', value }]);
                                } else {
                                  setColumnFilters((prev: any[]) => prev.filter((f: any) => f.id !== 'stages'));
                                }
                              }}
                            >
                              <option value="all">All Stages</option>
                              <option value="AI Processing">AI Processing</option>
                              <option value="Reviewer 1">Reviewer 1</option>
                              <option value="Translator">Translator</option>
                              <option value="Reviewer 2">Reviewer 2</option>
                              <option value="Arbitrator">Arbitrator</option>
                            </select>
                          </th>
                          <th className="px-5 py-3">
                            <select
                              className="border rounded px-2 py-1 text-xs w-full"
                              onChange={(e) => {
                                const value = e.target.value;
                                if (value && value !== 'all') {
                                  setColumnFilters((prev: any[]) => [...prev.filter((f: any) => f.id !== 'status'), { id: 'status', value }]);
                                } else {
                                  setColumnFilters((prev: any[]) => prev.filter((f: any) => f.id !== 'status'));
                                }
                              }}
                            >
                              <option value="all">All Statuses</option>
                              <option value="pending">Pending</option>
                              <option value="in-progress">In Progress</option>
                              <option value="completed">Completed</option>
                              <option value="draft">Draft</option>
                            </select>
                          </th>
                          <th className="px-5 py-3">
                            {/* Quality Score filter - empty for now */}
                          </th>
                          {!hideActions && <th className="px-5 py-3"></th>} {/* Actions column */}
                        </tr>
                      )}
                    </>
                  );
                })()}
              </thead>
              <tbody className="bg-white divide-y divide-gray-200">
                {isLoading ? (
                  [...Array(8)].map((_, index) => (
                    <tr key={index} className="border-b border-gray-200">
                      {!hideActions && (
                        <td className="w-[48px] px-5 py-3">
                          <Skeleton className="h-4 w-4 rounded" />
                        </td>
                      )}
                      <td className="px-5 py-3">
                        <div className="flex items-center gap-2">
                          <Skeleton className="h-3 w-3 rounded" />
                          <Skeleton className="h-4 w-32" />
                        </div>
                      </td>
                      <td className="px-5 py-3">
                        <Skeleton className="h-4 w-24" />
                      </td>
                      <td className="px-5 py-3">
                        <div className="flex items-center gap-2">
                          <Skeleton className="h-3 w-3 rounded" />
                          <Skeleton className="h-4 w-24" />
                        </div>
                      </td>
                      <td className="px-5 py-3">
                        <div className="flex items-center gap-1">
                          {[...Array(5)].map((_, index) => (
                            <div key={index} className="flex items-center">
                              <Skeleton className="h-6 w-6 rounded-full" />
                              {index < 4 && <Skeleton className="w-2 h-px mx-1" />}
                            </div>
                          ))}
                        </div>
                      </td>
                      <td className="px-5 py-3">
                        <Skeleton className="h-6 w-20 rounded-full" />
                      </td>
                      <td className="px-5 py-3">
                        <Skeleton className="h-6 w-16 rounded-full" />
                      </td>
                      <td className="px-5 py-3">
                        <Skeleton className="h-6 w-16 rounded-full" />
                      </td>
                      {!hideActions && (
                        <td className="px-5 py-3">
                          <div className="flex items-center justify-center gap-1.5">
                            <Skeleton className="h-8 w-8 rounded" />
                            <Skeleton className="h-8 w-8 rounded" />
                          </div>
                        </td>
                      )}
                    </tr>
                  ))
                ) : filteredJobs.length === 0 ? (
                  <tr>
                    <td colSpan={hideActions ? 7 : 9} className="px-4 py-12 text-center">
                      <div className="text-gray-500">
                        No jobs found
                      </div>
                    </td>
                  </tr>
                ) : (
                  filteredJobs.map((job: Job, index: number) => (
                    <tr key={job.id} className={`border-b border-gray-200 hover:bg-gray-50 ${rowSelection[index] ? 'bg-gray-50' : ''}`}>
                      {!hideActions && (
                        <td className="w-[48px] px-5 py-3">
                          <div className="flex items-center">
                            <div className="relative">
                              <input
                                type="checkbox"
                                className="sr-only"
                                checked={!!rowSelection[index]}
                                onChange={(e: React.ChangeEvent<HTMLInputElement>) => {
                                  setRowSelection((prev: Record<number, boolean>) => ({
                                    ...prev,
                                    [index]: e.target.checked
                                  }));
                                }}
                              />
                              <div
                                className={`
                                  w-5 h-5 rounded-md border-2 transition-all duration-200 ease-in-out cursor-pointer
                                  ${rowSelection[index]
                                    ? 'bg-[#00ab7d] border-[#00ab7d] shadow-sm'
                                    : 'bg-white border-gray-300 hover:border-[#00ab7d] hover:bg-gray-50'
                                  }
                                `}
                                onClick={() => {
                                  setRowSelection((prev: Record<number, boolean>) => ({
                                    ...prev,
                                    [index]: !prev[index]
                                  }));
                                }}
                              >
                                {rowSelection[index] && (
                                  <svg
                                    className="w-3 h-3 text-white absolute top-1 left-1 transform scale-100 transition-transform duration-200 ease-out"
                                    fill="currentColor"
                                    viewBox="0 0 20 20"
                                  >
                                    <path
                                      fillRule="evenodd"
                                      d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                                      clipRule="evenodd"
                                    />
                                  </svg>
                                )}
                              </div>
                            </div>
                          </div>
                        </td>
                      )}
                      <td className="px-5 py-3">
                        <TooltipProvider>
                          <Tooltip>
                            <TooltipTrigger asChild>
                              <Link
                                href={
                                  job.is_draft && job.project
                                    ? `/projects/${job.project}/create-job?draftId=${job.id}`
                                    : `/jobs/${job.id}`
                                }
                                className="text-[#00ab7d] text-base hover:underline text-left truncate block max-w-[200px]"
                              >
                                {job.name}
                              </Link>
                            </TooltipTrigger>
                            <TooltipContent side="top" align="start" className="max-w-[300px] z-50">
                              <div className="text-xs">
                                <div className="font-medium break-words">{job.name}</div>
                              </div>
                            </TooltipContent>
                          </Tooltip>
                        </TooltipProvider>
                      </td>

                      <td className="px-5 py-3">
                        <TooltipProvider>
                          <Tooltip>
                            <TooltipTrigger asChild>
                              <div className="flex items-center gap-2 cursor-help">
                                <div className="flex items-center gap-1">
                                  {job.sourceLanguage && job.targetLanguage ? (
                                    <span className="chip bg-gradient-to-r from-purple-50 to-pink-50 text-purple-700 px-2 py-1 rounded-full text-xs font-medium border border-purple-200">
                                      {job.sourceLanguage.substring(0, 3).toUpperCase()} <span className="text-gray-400 mx-1">→</span> {job.targetLanguage.substring(0, 3).toUpperCase()}
                                    </span>
                                  ) : (
                                    <span className="text-gray-900 text-sm">
                                      {job.language || 'N/A'}
                                    </span>
                                  )}
                                </div>
                              </div>
                            </TooltipTrigger>
                            <TooltipContent>
                              <div className="text-xs">
                                <div><strong>Source:</strong> {job.sourceLanguage || 'Not specified'}</div>
                                <div><strong>Target:</strong> {job.targetLanguage || 'Not specified'}</div>
                              </div>
                            </TooltipContent>
                          </Tooltip>
                        </TooltipProvider>
                      </td>
                      <td className="px-5 py-3">
                        <div className="flex items-center gap-2">
                          {(() => {
                            const stage = job.current_stage?.toLowerCase();
                            let icon;
                            if (stage === 'draft' || job.is_draft) {
                              icon = <FileEdit className="w-4 h-4 text-gray-600" />;
                            } else if (stage?.includes('ai processing')) {
                              icon = <svg xmlns="http://www.w3.org/2000/svg" height="16px" viewBox="0 -960 960 960" width="16px" fill="#2563eb" className="w-4 h-4"><path d="m176-120-56-56 301-302-181-45 198-123-17-234 179 151 216-88-87 217 151 178-234-16-124 198-45-181-301 301Zm24-520-80-80 80-80 80 80-80 80Zm355 197 48-79 93 7-60-71 35-86-86 35-71-59 7 92-79 49 90 22 23 90Zm165 323-80-80 80-80 80 80-80 80ZM569-570Z" /></svg>;
                            } else if (stage?.includes('translator')) {
                              icon = <Languages className="w-4 h-4 text-green-600" />;
                            } else if (stage?.includes('reviewer 1')) {
                              icon = <UserCheck className="w-4 h-4 text-purple-600" />;
                            } else if (stage?.includes('reviewer 2')) {
                              icon = <UserCheck2 className="w-4 h-4 text-orange-600" />;
                            } else if (stage?.includes('arbitrator')) {
                              icon = <Gavel className="w-4 h-4 text-red-600" />;
                            } else {
                              icon = <CheckCircle className="w-4 h-4 text-gray-600" />;
                            }
                            return (
                              <>
                                {icon}
                                <span className="text-gray-900 text-sm">
                                  {job.current_stage || 'N/A'}
                                </span>
                              </>
                            );
                          })()}
                        </div>
                      </td>
                      <td className="px-5 py-3">
                        <StatusBadge status={(job.current_stage_status || job.status) as "completed" | "in-progress" | "pending" | "review" | "on-hold" | "draft"} />
                      </td>
                      <td className="px-5 py-3">
                        {job.quality_score == null ? (
                          <Badge variant="outline" className="bg-gray-50 text-gray-600 border-gray-300 px-3 py-1.5 text-xs font-semibold">
                            Not calculated
                          </Badge>
                        ) : (
                          <Badge
                            variant="outline"
                            className={`px-3 py-1.5 text-xs font-semibold ${job.quality_score.is_pass
                              ? 'bg-green-50 text-green-700 border-green-300'
                              : 'bg-red-50 text-red-700 border-red-300'
                              }`}
                          >
                            {job.quality_score.is_pass ? 'Pass' : 'Fail'}
                          </Badge>
                        )}
                      </td>
                      {!hideActions && (
                        <td className="px-5 py-3">
                          <div className="flex items-center justify-end gap-1.5">
                            <TooltipProvider>
                              <Tooltip>
                                <TooltipTrigger asChild>
                                  <Button
                                    variant="ghost"
                                    size="sm"
                                    onClick={() => handleDelete(job)}
                                    disabled={job.current_stage_status === "in-progress"}
                                    className={`h-8 w-8 p-0 ${job.current_stage_status === "in-progress" ? 'opacity-50 cursor-not-allowed' : 'hover:bg-red-50 hover:text-red-600'}`}
                                  >
                                    <Trash2 className={`h-4 w-4 ${job.current_stage_status === "in-progress" ? 'text-gray-400' : 'text-red-500'}`} />
                                  </Button>
                                </TooltipTrigger>
                                <TooltipContent side="top" className="bg-red-400 text-white text-sm rounded-lg">
                                  <p>{job.current_stage_status === "in-progress" ? 'Cannot delete job in progress' : 'Delete Job'}</p>
                                </TooltipContent>
                              </Tooltip>
                            </TooltipProvider>
                          </div>
                        </td>
                      )}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Pagination Controls */}
      {onPaginationChange && (
        <div className="px-6 pt-0 pb-5 bg-white flex items-center justify-center mt-0">
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => onPaginationChange((pagination?.current_page || 1) - 1, pagination?.page_size || 10)}
              disabled={!pagination?.has_previous}
              className="h-9 w-9 p-0 hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed border-gray-200"
            >
              <ChevronLeft className="h-4 w-4" />
            </Button>

            <div className="flex items-center gap-1.5 mx-3">
              {Array.from({ length: Math.min(5, pagination?.total_pages || 1) }, (_, i) => {
                let pageNum;
                const totalPages = pagination?.total_pages || 1;
                const currentPage = pagination?.current_page || 1;

                if (totalPages <= 5) {
                  pageNum = i + 1;
                } else if (currentPage <= 3) {
                  pageNum = i + 1;
                } else if (currentPage >= totalPages - 2) {
                  pageNum = totalPages - 4 + i;
                } else {
                  pageNum = currentPage - 2 + i;
                }

                return (
                  <Button
                    key={pageNum}
                    variant={pageNum === currentPage ? "default" : "outline"}
                    size="sm"
                    onClick={() => onPaginationChange(pageNum, pagination?.page_size || 10)}
                    className={`h-9 w-9 p-0 text-sm font-medium ${pageNum === currentPage
                      ? "bg-[#00ab7d] text-white hover:bg-[#00ab7d]/90 shadow-sm"
                      : "hover:bg-gray-50 border-gray-200"
                      }`}
                  >
                    {pageNum}
                  </Button>
                );
              })}
            </div>

            <Button
              variant="outline"
              size="sm"
              onClick={() => onPaginationChange((pagination?.current_page || 1) + 1, pagination?.page_size || 10)}
              disabled={!pagination?.has_next}
              className="h-9 w-9 p-0 hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed border-gray-200"
            >
              <ChevronRight className="h-4 w-4" />
            </Button>
          </div>
        </div>
      )}

      <StagePopup stage={selectedStage} isOpen={isPopupOpen} onClose={() => setIsPopupOpen(false)} />

      {/* Modals */}
      <EditModal
        isOpen={editModalOpen}
        onClose={() => setEditModalOpen(false)}
        onSave={(data) => {
          console.log('Saving job:', selectedJob?.id, data)
          // Handle save logic here
        }}
        data={selectedJob}
      />

      <ConfirmationModal
        isOpen={deleteModalOpen}
        onClose={() => setDeleteModalOpen(false)}
        onConfirm={handleConfirmDelete}
        title="Delete Job"
        message={`Are you sure you want to delete "${selectedJob?.name}"? This action cannot be undone.`}
        confirmText="Delete"
        variant="danger"
      />

      <ConfirmationModal
        isOpen={bulkDeleteModalOpen}
        onClose={() => setBulkDeleteModalOpen(false)}
        onConfirm={handleConfirmBulkDelete}
        title="Delete Selected Jobs"
        message={`Are you sure you want to delete ${selectedRows} selected job${selectedRows > 1 ? 's' : ''}? This action cannot be undone.`}
        confirmText="Delete All"
        variant="danger"
      />

      <AIProcessingModal
        isOpen={aiProcessingModalOpen}
        onClose={() => {
          if (!aiProcessingSubmitting) {
            setAiProcessingModalOpen(false);
          }
        }}
        selectedJobs={selectedJobsForProcessing}
        onConfirm={handleConfirmAIProcessing}
        isSubmitting={aiProcessingSubmitting}
      />
    </>
  );
}
