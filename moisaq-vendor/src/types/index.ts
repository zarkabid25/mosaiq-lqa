import * as z from "zod";
import {
  setupPasswordSchema,
  signInSchema,
  forgotPasswordSchema,
  resetPasswordSchema,
} from "@/utils/schema";

/**
 * Auth Form Values
 */
export type SetupPasswordValues = z.infer<typeof setupPasswordSchema>;
export type SignInValues = z.infer<typeof signInSchema>;
export type ForgotPasswordValues = z.infer<typeof forgotPasswordSchema>;
export type ResetPasswordValues = z.infer<typeof resetPasswordSchema>;

/**
 * Auth API Types (Login – aligned with /api/token/ response)
 */
export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginUserInfo {
  email: string;
  user_type: string;
  role: string;
  display_name: string;
}

export interface LoginResponse {
  access: string;
  refresh: string;
  user_info: LoginUserInfo;
}

/**
 * Setup Password API Types
 */
export interface SetupPasswordRequest {
  token: string;
  password: string;
  password_confirm: string;
}

export interface RegularUserInfo {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  role: string;
}

export interface ClientUserInfo {
  id: number;
  email: string;
  client_name: string;
  name: string;
}

export interface SetupPasswordResponseRegular {
  message: string;
  user: RegularUserInfo;
}

export interface SetupPasswordResponseClient {
  message: string;
  user: ClientUserInfo;
  activated_at: string;
}

export interface ResetPasswordRequest {
  token: string;
  password: string;
}

export interface ResetPasswordResponse {
  message?: string;
  detail?: string;
}

/**
 * Component Props
 */
export interface SetupPasswordFormProps {
  onSuccess?: () => void;
}

export interface WorkspaceReadyProps {
  onContinue?: () => void;
}

/**
 * Job Types
 */
export interface ActiveJob {
  id: string | number;
  jobName: string;
  projectName: string;
  languages: string;
  sourceLang: string;
  targetLang: string;
  jobType: string;
  stage: string;
  segmentsReviewed: number;
  totalSegments: number;
  progressPercentage: number;
  /** Next segment order to continue from (from API next_segment_order). */
  nextSegmentOrder?: number;
}

export interface CompletedJob {
  id: string | number;
  project: string;
  jobName: string;
  languages: string;
  sourceLang: string;
  targetLang: string;
  stage: string;
  completedRole: string;
  completedOn: string;
}

export interface CompletedJobSummaryStatistics {
  segmentsReviewed: number;
  finalErrors: number;
  criticalErrors: number;
  majorErrors: number;
  minorErrors: number;
}

export interface CompletedJobSegmentErrorCounts {
  critical: number;
  major: number;
  minor: number;
}

/** Single error from completed job segment (API: error_number, category, severity, rationale, comment). */
export interface CompletedJobSegmentError {
  id: number;
  category: string;
  severity: "Major" | "Minor" | "Critical";
  rationale: string;
  comment: string;
  firstReviewAction?: string | null;
  firstReviewRationale?: string | null;
  translatorAction?: string | null;
  translatorComment?: string | null;
  reviewer2Action?: string | null;
  reviewer2Comment?: string | null;
  arbitratorAction?: string | null;
  arbitratorComment?: string | null;
}

export interface CompletedJobSegment {
  segmentId: string;
  segmentOrder: number;
  status: string;
  previewText: string;
  sourceText: string;
  targetText: string;
  updatedTargetText: string;
  errorCounts: CompletedJobSegmentErrorCounts;
  errors: CompletedJobSegmentError[];
}

export interface CompletedJobDetailPagination {
  currentPage: number;
  totalPages: number;
  totalSegments: number;
  pageSize: number;
  hasNext: boolean;
  hasPrevious: boolean;
  nextPage: number | null;
  previousPage: number | null;
}

export interface CompletedJobDetail {
  id: string | number;
  jobName: string;
  projectName: string;
  languages: string;
  sourceLang: string;
  targetLang: string;
  status: string;
  summaryStatistics: CompletedJobSummaryStatistics;
  pagination: CompletedJobDetailPagination;
  segments: CompletedJobSegment[];
}

/**
 * Segment Types
 */
export type RoleName = "reviewer1" | "translator" | "reviewer2" | "arbitrator";

export type Severity = "Neutral" | "Minor" | "Major" | "Critical";

export type ErrorAction =
  | "pending"
  | "edited"
  | "accept"
  | "reject"
  | "agree"
  | "disagree"
  | "remove"
  | "modify"
  | "keep"
  | "uphold"
  | "dismiss"
  | "revise";

export type TargetState = "clean" | "dirty" | "cancelled" | "updated";

export interface ErrorData {
  id: number;
  category: string;
  subcategory: string;
  severity: Severity;
  rationale: string;
  comment?: string;
  translatorFeedback?: string;
  reviewerFeedback?: string;
  isNew?: boolean;
  isRejectedForTranslator?: boolean;
  lockedStatusLabel?: "Rejected" | "Removed" | "Dismissed";
}

export interface SegmentData {
  id: string;
  segmentNumber: number;
  source: string;
  target: string;
  editedTarget: string;
  errors: ErrorData[];
}

/** A selectable Category / Subcategory option in an error card dropdown. */
export interface CategoryOptionItem {
  value: string;
  label: string;
  category: string;
  subcategory: string;
}

/** A category group (label + its subcategory options) in the dropdown. */
export interface CategoryOptionGroup {
  group: string;
  items: CategoryOptionItem[];
}

export interface ContextRow {
  index: number;
  source: string;
  target: string;
}

export interface TbMatchRow {
  sourceTerm: string;
  targetTerm: string;
}

export interface SegmentViewerProps {
  jobId: string;
  roleName: RoleName;
  initialSegmentOrder?: number;
}

export interface SegmentContentLeftProps {
  source: string;
  target: string;
  editedTarget: string;
  roleName: RoleName;
  onEditedTargetChange?: (text: string) => void;
  targetState?: TargetState;
  allowEdit?: boolean;
  isTracking?: boolean;
  onToggleTracking?: (next: boolean) => void;
  onKeepTarget?: () => void;
}

export interface SegmentErrorsRightProps {
  errors: ErrorData[];
  roleName: RoleName;
  jobId: string;
  errorActions?: Record<number, ErrorAction>;
  editedErrorIds?: number[];
  onAddError?: () => void;
  onEditError?: (
    errorId: number,
    updates: {
      category?: string;
      severity?: string;
      rationale?: string;
    },
    actionOverride?: "modify" | "revise"
  ) => void;
  onDeleteError?: (errorId: number) => void;
  onAgree?: (errorId: number) => void;
  onDisagree?: (errorId: number) => void;
  onKeep?: (errorId: number) => void;
  onDiscard?: (errorId: number) => void;
  onMarkResolved?: (errorId: number) => void;
  onIgnoreFeedback?: (errorId: number) => void;
  onAddComment?: (
    errorId: number,
    comment: string,
    alsoApplyAction?: ErrorAction
  ) => void;
  onAddNewError?: (error: ErrorData) => void;
  onDeleteNewError?: (errorId: number) => void;
}

export interface ErrorCardProps {
  error: ErrorData;
  currentAction?: ErrorAction;
  /** Category/Subcategory dropdown options, sourced from the job taxonomy API. */
  categoryOptions?: CategoryOptionGroup[];
  onEdit?: () => void;
  onDelete?: () => void;
  onAgree?: () => void;
  onDisagree?: () => void;
  onKeep?: () => void;
  onDiscard?: () => void;
  onMarkResolved?: () => void;
  onIgnoreFeedback?: () => void;
  /**
   * Save a comment on this error.
   *
   * When the user typed the comment as part of a disagree/keep flow (i.e.
   * the comment was prompted *because* an action was clicked first), the
   * card passes that action as ``alsoApplyAction`` so the parent can
   * commit the comment AND the action in a single submit. Firing two
   * separate callbacks (``onAddComment`` then ``onDisagree``) races
   * because the second submit reads stale React state for the comment.
   */
  onAddComment?: (comment: string, alsoApplyAction?: ErrorAction) => void;
}
