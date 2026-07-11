export interface Segment {
  segmentId: string
  source: string
  target: string
  editedTarget: string
  rationale: string
  comment?: string
  errors: Array<{
    category: string
    severity: string
  }>
  tb_matches: Array<{
    src: string
    trg: string
    score: number
  }>
}

export interface JobReviewerProps {
  jobId: string
  jobName: string
  fileName: string
  initialSegmentOrder?: string
}

export interface TbMatch {
  source: string
  target: string
}

export interface ContextData {
  id: string
  source: string
  target: string
}

export interface ErrorCategory {
  [key: string]: string[]
}

export interface DrawerProps {
  isOpen: boolean
  onClose: () => void
}

export interface TableRowProps {
  data: any
  isActive?: boolean
  onClick?: () => void
  index: number
}

export interface ActionButtonProps {
  onAccept: () => void
  onReject: () => void
  onEdit?: () => void
  onCancel: () => void
  onSubmit: () => void
  isEditMode: boolean
  hasChanges: boolean
  onTranslator?: () => void
} 