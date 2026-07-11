"use client"

import React, { useState } from 'react'
import {
  DndContext,
  closestCenter,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  DragEndEvent,
} from '@dnd-kit/core'
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import { GripVertical, Loader2 } from 'lucide-react'

interface Job {
  id: string
  name: string
  sourceLanguage: string
  targetLanguage: string
  language: string
}

interface SortableJobRowProps {
  job: Job
  index: number
}

function SortableJobRow({ job, index }: SortableJobRowProps) {
  const {
    attributes,
    listeners,
    setNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id: job.id })

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.5 : 1,
  }

  return (
    <tr
      ref={setNodeRef}
      style={style}
      className="border-b border-gray-100 hover:bg-gray-50"
    >
      <td className="px-4 py-3 w-12">
        <div
          {...attributes}
          {...listeners}
          className="cursor-grab active:cursor-grabbing text-gray-400 hover:text-gray-600"
        >
          <GripVertical className="w-5 h-5" />
        </div>
      </td>
      <td className="px-4 py-3 text-sm text-gray-900">{index + 1}</td>
      <td className="px-4 py-3 text-sm text-gray-900">{job.name}</td>
      <td className="px-4 py-3">
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger asChild>
              <div className="flex items-center gap-2 cursor-help">
                <div className="flex items-center gap-1">
                  {job.sourceLanguage && job.targetLanguage ? (
                    <span className="chip bg-gradient-to-r from-purple-50 to-pink-50 text-purple-700 px-2 py-1 rounded-full text-xs font-medium">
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
              <p className="text-xs">
                {job.sourceLanguage && job.targetLanguage 
                  ? `${job.sourceLanguage} → ${job.targetLanguage}`
                  : job.language || 'Language pair not specified'}
              </p>
            </TooltipContent>
          </Tooltip>
        </TooltipProvider>
      </td>
    </tr>
  )
}

interface AIProcessingModalProps {
  isOpen: boolean
  onClose: () => void
  selectedJobs: Job[]
  onConfirm: (orderedJobIds: string[]) => void
  isSubmitting?: boolean
}

export function AIProcessingModal({
  isOpen,
  onClose,
  selectedJobs,
  onConfirm,
  isSubmitting = false,
}: AIProcessingModalProps) {
  const [jobs, setJobs] = useState<Job[]>(selectedJobs)

  const sensors = useSensors(
    useSensor(PointerSensor),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    })
  )

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event

    if (over && active.id !== over.id) {
      setJobs((items) => {
        const oldIndex = items.findIndex((item) => item.id === active.id)
        const newIndex = items.findIndex((item) => item.id === over.id)

        return arrayMove(items, oldIndex, newIndex)
      })
    }
  }

  const handleConfirm = () => {
    if (isSubmitting) return
    const orderedJobIds = jobs.map((job) => job.id)
    onConfirm(orderedJobIds)
  }

  // Update jobs when selectedJobs prop changes
  React.useEffect(() => {
    setJobs(selectedJobs)
  }, [selectedJobs])

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open && !isSubmitting) {
          onClose()
        }
      }}
    >
      <DialogContent className="max-w-3xl max-h-[80vh] overflow-hidden flex flex-col">
        <DialogHeader>
          <DialogTitle className="text-xl font-semibold text-gray-900">
            Confirm AI Processing
          </DialogTitle>
          <p className="text-sm text-gray-600 mt-2">
            {jobs.length} {jobs.length === 1 ? 'job' : 'jobs'} selected. Drag and drop to reorder the processing queue.
          </p>
        </DialogHeader>

        <div className="flex-1 overflow-auto mt-4">
          <DndContext
            sensors={sensors}
            collisionDetection={closestCenter}
            onDragEnd={handleDragEnd}
          >
            <div className="border border-gray-200 rounded-lg overflow-hidden">
              <table className="w-full">
                <thead className="bg-gray-50">
                  <tr>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider w-12">
                      {/* Drag handle column */}
                    </th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                      Order
                    </th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                      Job Name
                    </th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                      Language Pair
                    </th>
                  </tr>
                </thead>
                <tbody className="bg-white">
                  <SortableContext
                    items={jobs.map((job) => job.id)}
                    strategy={verticalListSortingStrategy}
                  >
                    {jobs.map((job, index) => (
                      <SortableJobRow key={job.id} job={job} index={index} />
                    ))}
                  </SortableContext>
                </tbody>
              </table>
            </div>
          </DndContext>
        </div>

        <div className="flex justify-end gap-3 mt-6 pt-4 border-t border-gray-200">
          <Button
            variant="outline"
            onClick={onClose}
            className="px-6"
            disabled={isSubmitting}
          >
            Cancel
          </Button>
          <Button
            onClick={handleConfirm}
            className="px-6 gap-2 bg-[#00ab7d] hover:bg-[#009970] text-white"
            disabled={isSubmitting}
          >
            {isSubmitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Starting...
              </>
            ) : (
              <>
                <svg xmlns="http://www.w3.org/2000/svg" height="16px" viewBox="0 -960 960 960" width="16px" fill="currentColor">
                  <path d="m176-120-56-56 301-302-181-45 198-123-17-234 179 151 216-88-87 217 151 178-234-16-124 198-45-181-301 301Zm24-520-80-80 80-80 80 80-80 80Zm355 197 48-79 93 7-60-71 35-86-86 35-71-59 7 92-79 49 90 22 23 90Zm165 323-80-80 80-80 80 80-80 80ZM569-570Z"/>
                </svg>
                Start
              </>
            )}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}

