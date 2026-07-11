"use client";

import { useState, useEffect, useCallback, useMemo, useRef } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, ChevronDown, ChevronLeft, ChevronRight } from "lucide-react";
import { SegmentViewerProps } from "@/types";
import type { ErrorAction, ErrorData, TargetState } from "@/types";
import type { FirstReviewSegment } from "@/services/first-reviews-service";
import type { TranslationSegment } from "@/services/translations-service";
import type { Reviewer2Segment } from "@/services/reviewer2-service";
import type { ArbitratorSegment } from "@/services/arbitrator-service";
import {
  SEGMENT_MOCK_DATA,
  TOTAL_SEGMENTS,
  JOB_INFO,
} from "@/constants/segment-data";
import { TB_MATCHES_MOCK_DATA } from "@/constants/tb-matches-data";
import {
  useFirstReviewSegment,
  useFirstReviews,
} from "@/hooks/use-first-reviews";
import {
  useTranslationSegment,
  useTranslations,
} from "@/hooks/use-translations";
import { useReviewer2, useReviewer2Segment } from "@/hooks/use-reviewer2";
import { useArbitrator, useArbitratorSegment } from "@/hooks/use-arbitrator";
import { useTermBaseMatches } from "@/hooks/use-term-base-matches";
import { useFileData } from "@/hooks/use-file-data";
import { useSubmitFirstReview } from "@/hooks/use-submit-first-review";
import { useSubmitFirstReviewJob } from "@/hooks/use-submit-first-review-job";
import { useSubmitTranslation } from "@/hooks/use-submit-translation";
import { useSubmitTranslationJob } from "@/hooks/use-submit-translation-job";
import { useSubmitReviewer2 } from "@/hooks/use-submit-reviewer2";
import { useSubmitReviewer2Job } from "@/hooks/use-submit-reviewer2-job";
import { useSubmitArbitrator } from "@/hooks/use-submit-arbitrator";
import { useSubmitArbitratorJob } from "@/hooks/use-submit-arbitrator-job";
import { SegmentContentLeft } from "./segment-content-left";
import { SegmentErrorsRight } from "./segment-errors-right";
import { FullContextSidebar } from "./full-context-sidebar";
import { SegmentsSidebar } from "./segments-sidebar";
import { useFilteredSegmentOrders } from "@/hooks/use-filtered-segment-orders";
import { toApiRole, type SegmentIndexFilter } from "@/services/segments-index-service";
import { UnresolvedSegmentsModal } from "./unresolved-segments-modal";
import { TbMatchesOverlay } from "./tb-matches-overlay";
import { SegmentViewerSkeleton } from "./segment-viewer-skeleton";
import type { SubmitFirstReviewPayload } from "@/services/submit-first-review-service";
import type { SubmitReviewer2Payload } from "@/services/reviewer2-service";
import type { SubmitArbitratorPayload } from "@/services/arbitrator-service";
import { motionDurations, motionEasings } from "@/lib/motion/tokens";
import { sectionStaggerIn } from "@/lib/motion/presets";
import { useMotionContext } from "@/components/motion/motion-provider";

type SegmentSubmitPayload = Partial<
  SubmitFirstReviewPayload & SubmitReviewer2Payload & SubmitArbitratorPayload
>;

/** Parse API "Category/Subcategory" into { category, subcategory }. */
function parseCategorySubcategory(combined: string): {
  category: string;
  subcategory: string;
} {
  const idx = combined.indexOf("/");
  if (idx === -1) {
    return { category: combined.trim(), subcategory: "" };
  }
  return {
    category: combined.slice(0, idx).trim(),
    subcategory: combined.slice(idx + 1).trim(),
  };
}

function apiActionToRoleAction(
  roleName: string,
  action: string | null | undefined
): ErrorAction | undefined {
  if (!action || action === "pending") return "pending";
  if (roleName === "reviewer1" && action === "edit") return "edited";
  if (roleName === "translator") {
    if (action === "accept") return "agree";
    if (action === "reject") return "disagree";
  }
  if (roleName === "reviewer2") {
    if (action === "edit") return "modify";
    if (action === "accept") return "remove";
    if (action === "reject" || action === "hold") return "keep";
  }
  if (roleName === "arbitrator") {
    if (action === "edit") return "revise";
    if (action === "accept") return "uphold";
    if (action === "reject") return "dismiss";
  }
  if (action === "accept" || action === "reject") return action;
  return "pending";
}

function roleActionToApiAction(
  roleName: string,
  action: ErrorAction | undefined
): "accept" | "reject" | "pending" | "edit" {
  if (!action || action === "pending") return "pending";
  if (roleName === "reviewer1" && action === "edited") return "edit";
  if (roleName === "translator") {
    return action === "agree" ? "accept" : "reject";
  }
  if (roleName === "reviewer2") {
    if (action === "remove") return "accept";
    if (action === "keep") return "reject";
    if (action === "modify") return "edit";
    return "pending";
  }
  if (roleName === "arbitrator") {
    if (action === "uphold") return "accept";
    if (action === "dismiss") return "reject";
    if (action === "revise") return "edit";
    return "pending";
  }
  if (action === "accept" || action === "reject") return action;
  return "pending";
}

function getTranslatorErrorIsError(
  seg:
    | FirstReviewSegment
    | TranslationSegment
    | Reviewer2Segment
    | ArbitratorSegment,
  errorNum: 1 | 2 | 3
): boolean | null {
  if (!("error1IsError" in seg)) return null;
  if (errorNum === 1) return seg.error1IsError ?? null;
  if (errorNum === 2) return seg.error2IsError ?? null;
  return seg.error3IsError ?? null;
}

function getTranslatorStageAction(
  seg:
    | FirstReviewSegment
    | TranslationSegment
    | Reviewer2Segment
    | ArbitratorSegment,
  errorNum: 1 | 2 | 3
): string | null | undefined {
  if (!("translatorAction1" in seg)) return null;
  if (errorNum === 1) return seg.translatorAction1;
  if (errorNum === 2) return seg.translatorAction2;
  return seg.translatorAction3;
}

function getReviewer2StageAction(
  seg:
    | FirstReviewSegment
    | TranslationSegment
    | Reviewer2Segment
    | ArbitratorSegment,
  errorNum: 1 | 2 | 3
): string | null | undefined {
  if (!("reviewer2Action1" in seg)) return null;
  if (errorNum === 1) return seg.reviewer2Action1;
  if (errorNum === 2) return seg.reviewer2Action2;
  return seg.reviewer2Action3;
}

function getLockedInheritedApiAction(
  roleName: string,
  seg:
    | FirstReviewSegment
    | TranslationSegment
    | Reviewer2Segment
    | ArbitratorSegment,
  errorNum: 1 | 2 | 3
): "accept" | "reject" | null {
  if (
    roleName === "translator" &&
    getTranslatorErrorIsError(seg, errorNum) === true
  ) {
    return "reject";
  }

  if (roleName === "reviewer2") {
    if (getTranslatorErrorIsError(seg, errorNum) === true) {
      return "accept";
    }
  }

  if (roleName === "arbitrator") {
    if (getTranslatorErrorIsError(seg, errorNum) === true) {
      return "reject";
    }
    const translatorAction = getTranslatorStageAction(seg, errorNum);
    const reviewer2Action = getReviewer2StageAction(seg, errorNum);
    if (translatorAction === "reject" && reviewer2Action === "accept") {
      return "reject";
    }
  }

  return null;
}

function getLockedStatusLabel(
  seg:
    | FirstReviewSegment
    | TranslationSegment
    | Reviewer2Segment
    | ArbitratorSegment,
  errorNum: 1 | 2 | 3
): ErrorData["lockedStatusLabel"] {
  if (
    !("translatorAction1" in seg) &&
    getTranslatorErrorIsError(seg, errorNum) === true
  ) {
    return "Rejected";
  }

  if (
    "translatorAction1" in seg &&
    !("reviewer2Action1" in seg) &&
    getTranslatorErrorIsError(seg, errorNum) === true
  ) {
    return "Removed";
  }

  if (
    "reviewer2Action1" in seg &&
    getTranslatorErrorIsError(seg, errorNum) === true
  ) {
    return "Rejected";
  }

  if (
    "reviewer2Action1" in seg &&
    getTranslatorStageAction(seg, errorNum) === "reject" &&
    getReviewer2StageAction(seg, errorNum) === "accept"
  ) {
    return "Dismissed";
  }

  return undefined;
}

function segmentToErrorData(
  seg:
    | FirstReviewSegment
    | TranslationSegment
    | Reviewer2Segment
    | ArbitratorSegment
): ErrorData[] {
  const errors: ErrorData[] = [];

  // Helper to get translator comment for translator, reviewer2 and arbitrator segments
  const getTranslatorComment = (
    index: 1 | 2 | 3
  ): string | null | undefined => {
    if ("translatorComment1" in seg) {
      if ("reviewer2Comment1" in seg) {
        // Arbitrator segment
        const arbitratorSeg = seg as ArbitratorSegment;
        return index === 1
          ? arbitratorSeg.translatorComment1
          : index === 2
            ? arbitratorSeg.translatorComment2
            : arbitratorSeg.translatorComment3;
      } else {
        // Reviewer2 segment
        const reviewer2Seg = seg as Reviewer2Segment;
        return index === 1
          ? reviewer2Seg.translatorComment1
          : index === 2
            ? reviewer2Seg.translatorComment2
            : reviewer2Seg.translatorComment3;
      }
    }
    // Translator segment - has comment1, comment2, comment3
    if ("comment1" in seg && !("translatorComment1" in seg)) {
      const translatorSeg = seg as TranslationSegment;
      return index === 1
        ? translatorSeg.comment1
        : index === 2
          ? translatorSeg.comment2
          : translatorSeg.comment3;
    }
    return undefined;
  };

  // Helper to get reviewer2 comment for reviewer2 and arbitrator segments
  const getReviewer2Comment = (index: 1 | 2 | 3): string | null | undefined => {
    if ("reviewer2Comment1" in seg) {
      // Arbitrator segment (has reviewer2Comment1 - reviewer2's comments shown to arbitrator)
      const arbitratorSeg = seg as ArbitratorSegment;
      return index === 1
        ? arbitratorSeg.reviewer2Comment1
        : index === 2
          ? arbitratorSeg.reviewer2Comment2
          : arbitratorSeg.reviewer2Comment3;
    }
    if ("comment1" in seg && "translatorComment1" in seg) {
      // Reviewer2 segment (has comment1 - reviewer2's own comments)
      const reviewer2Seg = seg as Reviewer2Segment;
      return index === 1
        ? reviewer2Seg.comment1
        : index === 2
          ? reviewer2Seg.comment2
          : reviewer2Seg.comment3;
    }
    return undefined;
  };

  const items: Array<{
    cat: string | null;
    sev: string | null;
    rationale: string | null;
    translatorComment?: string | null;
    reviewer2Comment?: string | null;
    isRejectedForTranslator?: boolean;
  }> = [
    {
      cat: seg.error1Category,
      sev: seg.error1Severity,
      rationale: seg.rationale1,
      translatorComment: getTranslatorComment(1),
      reviewer2Comment: getReviewer2Comment(1),
      isRejectedForTranslator:
        "error1IsError" in seg ? seg.error1IsError === true : false,
    },
    {
      cat: seg.error2Category,
      sev: seg.error2Severity,
      rationale: seg.rationale2,
      translatorComment: getTranslatorComment(2),
      reviewer2Comment: getReviewer2Comment(2),
      isRejectedForTranslator:
        "error2IsError" in seg ? seg.error2IsError === true : false,
    },
    {
      cat: seg.error3Category,
      sev: seg.error3Severity,
      rationale: seg.rationale3,
      translatorComment: getTranslatorComment(3),
      reviewer2Comment: getReviewer2Comment(3),
      isRejectedForTranslator:
        "error3IsError" in seg ? seg.error3IsError === true : false,
    },
  ];
  items.forEach(
    (
      {
        cat,
        sev,
        rationale,
        translatorComment,
        reviewer2Comment,
        isRejectedForTranslator,
      },
      i
    ) => {
      if (cat && sev) {
        const { category, subcategory } = parseCategorySubcategory(cat);
        const errorNum = (i + 1) as 1 | 2 | 3;
        const lockedStatusLabel = getLockedStatusLabel(seg, errorNum);

        // Determine the comment field based on segment type
        // - For translator segments: use translator's own comment
        // - For reviewer2 segments: use reviewer2's own comment
        // - For arbitrator segments: use arbitrator's own comment
        // - For reviewer1 segments: empty (reviewer1 doesn't add comments)
        let ownComment = "";
        if (
          "comment1" in seg &&
          !("translatorComment1" in seg) &&
          !("reviewer2Comment1" in seg)
        ) {
          // Translator segment
          const translatorSeg = seg as TranslationSegment;
          ownComment =
            (i === 0
              ? translatorSeg.comment1
              : i === 1
                ? translatorSeg.comment2
                : translatorSeg.comment3) ?? "";
        } else if (
          "comment1" in seg &&
          "translatorComment1" in seg &&
          !("reviewer2Comment1" in seg)
        ) {
          // Reviewer2 segment
          const reviewer2Seg = seg as Reviewer2Segment;
          ownComment =
            (i === 0
              ? reviewer2Seg.comment1
              : i === 1
                ? reviewer2Seg.comment2
                : reviewer2Seg.comment3) ?? "";
        } else if (
          "comment1" in seg &&
          "translatorComment1" in seg &&
          "reviewer2Comment1" in seg
        ) {
          // Arbitrator segment
          const arbitratorSeg = seg as ArbitratorSegment;
          ownComment =
            (i === 0
              ? arbitratorSeg.comment1
              : i === 1
                ? arbitratorSeg.comment2
                : arbitratorSeg.comment3) ?? "";
        }

        errors.push({
          id: i + 1,
          category,
          subcategory,
          severity: (sev as ErrorData["severity"]) || "Minor",
          rationale: rationale ?? seg.rationale ?? "",
          comment: ownComment,
          translatorFeedback: translatorComment ?? undefined,
          reviewerFeedback: reviewer2Comment ?? undefined,
          isRejectedForTranslator,
          lockedStatusLabel,
        });
      }
    }
  );
  return errors;
}

function isSameError(
  left: Pick<ErrorData, "category" | "subcategory" | "severity" | "rationale">,
  right: Pick<ErrorData, "category" | "subcategory" | "severity" | "rationale">
): boolean {
  return (
    left.category === right.category &&
    left.subcategory === right.subcategory &&
    left.severity === right.severity &&
    left.rationale === right.rationale
  );
}

function getUnpersistedNewErrors(
  currentNewErrors: ErrorData[],
  currentApiSegment:
    | FirstReviewSegment
    | TranslationSegment
    | Reviewer2Segment
    | ArbitratorSegment
    | undefined
): ErrorData[] {
  if (!currentApiSegment || currentNewErrors.length === 0) {
    return currentNewErrors;
  }

  const persistedErrors = segmentToErrorData(currentApiSegment);
  return currentNewErrors.filter(
    (newError) =>
      !persistedErrors.some((persistedError) =>
        isSameError(persistedError, newError)
      )
  );
}

export function SegmentViewer({
  jobId,
  roleName,
  initialSegmentOrder,
}: SegmentViewerProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [segmentsSidebarOpen, setSegmentsSidebarOpen] = useState(false);
  const [navFilter, setNavFilter] = useState<SegmentIndexFilter>("error");
  const [unresolvedModalOpen, setUnresolvedModalOpen] = useState(false);
  const [reviewSidebarOpen, setReviewSidebarOpen] = useState(false);
  const [contextSidebarOpen, setContextSidebarOpen] = useState(false);
  const [contextSourceSearch, setContextSourceSearch] = useState("");
  const [contextTargetSearch, setContextTargetSearch] = useState("");
  const [debouncedContextSourceSearch, setDebouncedContextSourceSearch] =
    useState("");
  const [debouncedContextTargetSearch, setDebouncedContextTargetSearch] =
    useState("");
  const [tbMatchesOpen, setTbMatchesOpen] = useState(false);
  const [trackChanges, setTrackChanges] = useState(true);
  const initializedSegmentRef = useRef<number | null>(null);
  const navDirectionRef = useRef<"next" | "prev" | "neutral">("neutral");
  const contentMotionRef = useRef<HTMLElement>(null);
  const progressFillRef = useRef<HTMLDivElement>(null);
  const mainMotionRef = useRef<HTMLElement>(null);
  const hasRunInitialStaggerRef = useRef(false);
  const { reducedMotion, isTextInputActive } = useMotionContext();

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedContextSourceSearch(contextSourceSearch);
    }, 300);

    return () => window.clearTimeout(timer);
  }, [contextSourceSearch]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedContextTargetSearch(contextTargetSearch);
    }, 300);

    return () => window.clearTimeout(timer);
  }, [contextTargetSearch]);

  // Track error actions (accept/reject/pending) by error ID
  const [errorActions, setErrorActions] = useState<Record<number, ErrorAction>>(
    {}
  );

  // Track translator comments by error ID (used to build comment_1/comment_2/comment_3 payload)
  const [translatorComments, setTranslatorComments] = useState<
    Record<number, string>
  >({});

  // Track reviewer2 comments by error ID (used to build comment_1/comment_2/comment_3 payload)
  const [reviewer2Comments, setReviewer2Comments] = useState<
    Record<number, string>
  >({});

  // Track edited errors (category, severity, rationale changes)
  const [editedErrors, setEditedErrors] = useState<
    Record<
      number,
      {
        category?: string;
        severity?: string;
        rationale?: string;
      }
    >
  >({});

  // Track newly added errors
  const [newErrors, setNewErrors] = useState<ErrorData[]>([]);

  // Track edited target text
  const [editedTargetText, setEditedTargetText] = useState<string | null>(null);
  // Track whether dirty target has been resolved (keep/update)
  const [targetResolution, setTargetResolution] = useState<
    "keep" | "update" | null
  >(null);

  const segmentOrderParam = searchParams.get("segment-order");
  const targetOrder =
    segmentOrderParam != null
      ? parseInt(segmentOrderParam, 10)
      : initialSegmentOrder;
  const resolvedTargetOrder =
    targetOrder != null && !Number.isNaN(targetOrder) ? targetOrder : undefined;

  // Fetch a minimal list payload for bootstrap/header metadata only.
  const firstReviewsBootstrapQuery = useFirstReviews(
    roleName === "reviewer1" ? jobId : undefined,
    1,
    1
  );
  const translationsBootstrapQuery = useTranslations(
    roleName === "translator" ? jobId : undefined,
    1,
    1
  );
  const reviewer2BootstrapQuery = useReviewer2(
    roleName === "reviewer2" ? jobId : undefined,
    1,
    1
  );
  const arbitratorBootstrapQuery = useArbitrator(
    roleName === "arbitrator" ? jobId : undefined,
    1,
    1
  );

  const bootstrapQuery =
    roleName === "translator"
      ? translationsBootstrapQuery
      : roleName === "reviewer2"
        ? reviewer2BootstrapQuery
        : roleName === "arbitrator"
          ? arbitratorBootstrapQuery
          : firstReviewsBootstrapQuery;

  const firstReviewSegmentQuery = useFirstReviewSegment(
    roleName === "reviewer1" ? jobId : undefined,
    roleName === "reviewer1" ? resolvedTargetOrder : undefined
  );
  const translationSegmentQuery = useTranslationSegment(
    roleName === "translator" ? jobId : undefined,
    roleName === "translator" ? resolvedTargetOrder : undefined
  );
  const reviewer2SegmentQuery = useReviewer2Segment(
    roleName === "reviewer2" ? jobId : undefined,
    roleName === "reviewer2" ? resolvedTargetOrder : undefined
  );
  const arbitratorSegmentQuery = useArbitratorSegment(
    roleName === "arbitrator" ? jobId : undefined,
    roleName === "arbitrator" ? resolvedTargetOrder : undefined
  );

  const segmentQuery =
    roleName === "translator"
      ? translationSegmentQuery
      : roleName === "reviewer2"
        ? reviewer2SegmentQuery
        : roleName === "arbitrator"
          ? arbitratorSegmentQuery
          : firstReviewSegmentQuery;

  const bootstrapData = bootstrapQuery.data;
  const currentApiSegment = segmentQuery.data;
  const isResolvingInitialOrder =
    resolvedTargetOrder == null &&
    (bootstrapQuery.isLoading || !!bootstrapData?.segments.length);
  const isInitialSegmentLoad =
    resolvedTargetOrder != null &&
    segmentQuery.isLoading &&
    !currentApiSegment;
  const isLoading =
    isResolvingInitialOrder || isInitialSegmentLoad;
  const isError = segmentQuery.isError;

  // Use different submit hooks based on role
  const firstReviewSubmit = useSubmitFirstReview({
    onSuccess: () => {
      // Invalidate cache to refresh data
      // Don't redirect - user continues reviewing segments
    },
  });

  const translationSubmit = useSubmitTranslation({
    onSuccess: () => {
      // Invalidate cache to refresh data
      // Don't redirect - user continues reviewing segments
    },
  });

  const reviewer2Submit = useSubmitReviewer2({
    onSuccess: () => {
      // Invalidate cache to refresh data
      // Don't redirect - user continues reviewing segments
    },
  });

  const arbitratorSubmit = useSubmitArbitrator({
    onSuccess: () => {
      // Invalidate cache to refresh data
      // Don't redirect - user continues reviewing segments
    },
  });

  // Use the appropriate submit hook based on role
  const { mutate: submitReview, isPending: isSubmitting } =
    roleName === "translator"
      ? translationSubmit
      : roleName === "reviewer2"
        ? reviewer2Submit
        : roleName === "arbitrator"
          ? arbitratorSubmit
          : firstReviewSubmit;

  const handleJobSubmitSuccess = useCallback(() => {
    if (typeof window !== "undefined" && window.opener) {
      window.opener.location.reload();
      window.close();
    } else {
      router.push("/vendor/dashboard");
    }
  }, [router]);

  const firstReviewJobSubmit = useSubmitFirstReviewJob({
    onSuccess: handleJobSubmitSuccess,
  });

  const translationJobSubmit = useSubmitTranslationJob({
    onSuccess: handleJobSubmitSuccess,
  });

  const reviewer2JobSubmit = useSubmitReviewer2Job({
    onSuccess: handleJobSubmitSuccess,
  });

  const arbitratorJobSubmit = useSubmitArbitratorJob({
    onSuccess: handleJobSubmitSuccess,
  });

  // Use the appropriate job submit hook based on role
  const { mutate: submitJob, isPending: isSubmittingJob } =
    roleName === "translator"
      ? translationJobSubmit
      : roleName === "reviewer2"
        ? reviewer2JobSubmit
        : roleName === "arbitrator"
          ? arbitratorJobSubmit
          : firstReviewJobSubmit;
  const tbSegmentId =
    resolvedTargetOrder != null
      ? resolvedTargetOrder
      : (initialSegmentOrder ?? 1);

  const { data: tbData, isLoading: tbLoading } = useTermBaseMatches(
    jobId,
    tbSegmentId,
    tbMatchesOpen
  );
  const {
    data: contextData,
    isLoading: contextLoading,
    isError: contextError,
    hasNextPage: contextHasNextPage,
    isFetchingNextPage: contextFetchingNextPage,
    fetchNextPage: fetchNextContextPage,
  } = useFileData(jobId, contextSidebarOpen, {
    pageSize: 20,
    sourceSearch: debouncedContextSourceSearch,
    targetSearch: debouncedContextTargetSearch,
  });
  const contextRows = contextData?.pages.flatMap((page) => page.rows);

  // Helper function to build and submit payload
  const submitSegmentReview = useCallback(
    (
      updatedErrorActions?: Record<number, ErrorAction>,
      updatedEditedErrors?: Record<
        number,
        {
          category?: string;
          severity?: string;
          rationale?: string;
        }
      >,
      updatedNewErrors?: ErrorData[],
      updatedEditedTarget?: string | null,
      updatedComments?: Record<number, string>
    ) => {
      if (!currentApiSegment) {
        console.error("No segment data available for submission");
        return;
      }

      // Use current state or provided updates
      const currentErrorActions = updatedErrorActions ?? errorActions;
      const currentEditedErrors = updatedEditedErrors ?? editedErrors;
      const currentNewErrors = getUnpersistedNewErrors(
        updatedNewErrors ?? newErrors,
        currentApiSegment
      );
      const currentEditedTarget = updatedEditedTarget ?? editedTargetText;
      const currentComments =
        updatedComments ??
        (roleName === "reviewer2" || roleName === "arbitrator"
          ? reviewer2Comments
          : translatorComments);

      const basePayload: SegmentSubmitPayload = {
        ai_processing_result_id: currentApiSegment.aiProcessingResultId,
        segment_id: currentApiSegment.segmentOrder,
      };
      const payloadFields = basePayload as Record<
        string,
        string | number | undefined
      >;

      // Add error actions - always include actions and error details for existing errors
      const errors = segmentToErrorData(currentApiSegment);
      errors.forEach((error, index) => {
        const errorNum = (index + 1) as 1 | 2 | 3;
        // Use user's action if changed, otherwise use existing from API, or "pending"
        const lockedInheritedAction = getLockedInheritedApiAction(
          roleName,
          currentApiSegment,
          errorNum
        );
        const existingAction =
          lockedInheritedAction ??
          (errorNum === 1
            ? currentApiSegment.action1
            : errorNum === 2
              ? currentApiSegment.action2
              : currentApiSegment.action3);
        const existingRoleAction =
          apiActionToRoleAction(roleName, existingAction) ?? "pending";
        const action =
          currentErrorActions[error.id] ?? existingRoleAction ?? "pending";

        // Always include action for existing errors (mapped to API action)
        payloadFields[`action_${errorNum}`] = roleActionToApiAction(
          roleName,
          action
        );

        // Get edited error details if present, otherwise use original from API
        const edits = currentEditedErrors[error.id];

        // Category: use edited if present, otherwise use original from API
        if (edits?.category) {
          payloadFields[`error_${errorNum}_category`] = edits.category;
        } else {
          const originalCategory =
            errorNum === 1
              ? currentApiSegment.error1Category
              : errorNum === 2
                ? currentApiSegment.error2Category
                : currentApiSegment.error3Category;
          if (originalCategory) {
            payloadFields[`error_${errorNum}_category`] = originalCategory;
          }
        }

        // Severity: use edited if present, otherwise use original from API
        if (edits?.severity) {
          payloadFields[`error_${errorNum}_severity`] = edits.severity;
        } else {
          const originalSeverity =
            errorNum === 1
              ? currentApiSegment.error1Severity
              : errorNum === 2
                ? currentApiSegment.error2Severity
                : currentApiSegment.error3Severity;
          if (originalSeverity) {
            payloadFields[`error_${errorNum}_severity`] = originalSeverity;
          }
        }

        // Rationale: use edited if present, otherwise use original from API
        if (edits?.rationale) {
          payloadFields[`rationale_${errorNum}`] = edits.rationale;
        } else {
          const originalRationale =
            errorNum === 1
              ? currentApiSegment.rationale1
              : errorNum === 2
                ? currentApiSegment.rationale2
                : currentApiSegment.rationale3;
          if (originalRationale) {
            payloadFields[`rationale_${errorNum}`] = originalRationale;
          }
        }

        // Comment for this error, if any
        const comment = currentComments[error.id];
        if (comment) {
          payloadFields[`comment_${errorNum}`] = comment;
        }
      });

      // Add new errors
      currentNewErrors.forEach((error, index) => {
        const errorNum = (index + errors.length + 1) as 1 | 2 | 3;
        if (errorNum <= 3) {
          payloadFields[`error_${errorNum}_category`] =
            `${error.category}/${error.subcategory}`;
          payloadFields[`error_${errorNum}_severity`] = error.severity;
          payloadFields[`rationale_${errorNum}`] = error.rationale;
          payloadFields[`action_${errorNum}`] = "accept";
        }
      });

      // Add edited target text if present
      if (currentEditedTarget) {
        basePayload.edited_target = currentEditedTarget;
      }

      submitReview({
        jobId,
        payload: basePayload as
          | SubmitFirstReviewPayload
          | SubmitReviewer2Payload
          | SubmitArbitratorPayload,
      });
    },
    [
      jobId,
      roleName,
      currentApiSegment,
      errorActions,
      editedErrors,
      newErrors,
      editedTargetText,
      translatorComments,
      reviewer2Comments,
      submitReview,
    ]
  );

  // Handler for error actions (keep/discard) - calls API immediately
  const handleErrorAction = useCallback(
    (errorId: number, action: "accept" | "reject") => {
      const updatedActions = {
        ...errorActions,
        [errorId]: action,
      };
      setErrorActions(updatedActions);
      if (action === "reject") setTargetResolution(null);
      // Submit immediately
      submitSegmentReview(updatedActions);
    },
    [errorActions, submitSegmentReview]
  );

  // Handler for error edits - calls API immediately
  const handleErrorEdit = useCallback(
    (
      errorId: number,
      updates: {
        category?: string;
        severity?: string;
        rationale?: string;
      },
      actionOverride?: "modify" | "revise"
    ) => {
      const updatedEdits = {
        ...editedErrors,
        [errorId]: {
          ...editedErrors[errorId],
          ...updates,
        },
      };
      setEditedErrors(updatedEdits);
      if (actionOverride) {
        const updatedActions = {
          ...errorActions,
          [errorId]: actionOverride,
        };
        setErrorActions(updatedActions);
        submitSegmentReview(updatedActions, updatedEdits);
        return;
      }
      const updatedActions = {
        ...errorActions,
        [errorId]: "edited" as ErrorAction,
      };
      setErrorActions(updatedActions);
      // Submit immediately
      submitSegmentReview(updatedActions, updatedEdits);
    },
    [editedErrors, errorActions, submitSegmentReview]
  );

  // Handler for adding new errors - calls API immediately
  const handleAddError = useCallback(
    (error: ErrorData) => {
      const updatedNewErrors = [...newErrors, error];
      setNewErrors(updatedNewErrors);
      const updatedActions = {
        ...errorActions,
        [error.id]: "accept" as ErrorAction,
      };
      setErrorActions(updatedActions);
      setTargetResolution(null);
      // Submit immediately
      submitSegmentReview(updatedActions, undefined, updatedNewErrors);
    },
    [newErrors, errorActions, submitSegmentReview]
  );

  // Handler for deleting new errors - calls API immediately
  const handleDeleteNewError = useCallback(
    (errorId: number) => {
      const updatedNewErrors = newErrors.filter((e) => e.id !== errorId);
      setNewErrors(updatedNewErrors);
      if (errorActions[errorId]) {
        const updatedActions = { ...errorActions };
        delete updatedActions[errorId];
        setErrorActions(updatedActions);
      }
      // Submit immediately
      submitSegmentReview(undefined, undefined, updatedNewErrors);
    },
    [newErrors, errorActions, submitSegmentReview]
  );

  // Handler for editing target text - calls API immediately
  const handleEditedTarget = useCallback(
    (text: string) => {
      setEditedTargetText(text);
      setTargetResolution("update");
      // Submit immediately
      submitSegmentReview(undefined, undefined, undefined, text);
    },
    [submitSegmentReview]
  );

  const handleKeepTarget = useCallback(
    (targetText: string) => {
      setEditedTargetText(targetText);
      setTargetResolution("keep");
      submitSegmentReview(undefined, undefined, undefined, targetText);
    },
    [submitSegmentReview]
  );

  // Handler for translator agree/disagree actions - calls API immediately
  // Uses the same payload structure as reviewer1: includes ai_processing_result_id,
  // segment_id, action_1/action_2/action_3, error details (category, severity, rationale),
  // and edited_target if present. Only difference is the endpoint URL.
  const handleTranslatorAgree = useCallback(
    (errorId: number) => {
      // Map agree to accept action
      const updatedActions = {
        ...errorActions,
        [errorId]: "agree" as const,
      };
      setErrorActions(updatedActions);
      // Submit immediately - submitSegmentReview builds the same comprehensive payload
      // as reviewer1, including all error details (category, severity, rationale)
      submitSegmentReview(updatedActions);
    },
    [errorActions, submitSegmentReview]
  );

  const handleTranslatorDisagree = useCallback(
    (errorId: number) => {
      // Map disagree to reject action
      const updatedActions = {
        ...errorActions,
        [errorId]: "disagree" as const,
      };
      setErrorActions(updatedActions);
      // Submit immediately - submitSegmentReview builds the same comprehensive payload
      // as reviewer1, including all error details (category, severity, rationale)
      submitSegmentReview(updatedActions);
    },
    [errorActions, submitSegmentReview]
  );

  // Handler for translator comment changes - stores comment by error ID and submits
  const handleTranslatorComment = useCallback(
    (errorId: number, comment: string, alsoApplyAction?: ErrorAction) => {
      const updatedComments = {
        ...translatorComments,
        [errorId]: comment,
      };
      setTranslatorComments(updatedComments);
      // When the comment was prompted by a disagree click, also apply the
      // action in this same submit so we send ONE request with both.
      // Firing two callbacks back-to-back would race: each callback queues
      // its own setState and submit, and the second submit reads stale
      // React state for the value the first one just set.
      let actionsToSubmit: Record<number, ErrorAction> | undefined;
      if (alsoApplyAction) {
        actionsToSubmit = { ...errorActions, [errorId]: alsoApplyAction };
        setErrorActions(actionsToSubmit);
      }
      submitSegmentReview(
        actionsToSubmit,
        undefined,
        undefined,
        undefined,
        updatedComments
      );
    },
    [translatorComments, errorActions, submitSegmentReview]
  );

  // Handler for reviewer2 comment changes - stores comment by error ID and submits
  const handleReviewer2Comment = useCallback(
    (errorId: number, comment: string, alsoApplyAction?: ErrorAction) => {
      const updatedComments = {
        ...reviewer2Comments,
        [errorId]: comment,
      };
      setReviewer2Comments(updatedComments);
      // See handleTranslatorComment for why we collapse the action+comment
      // pair into a single submit: two separate submits would race on
      // stale React state.
      let actionsToSubmit: Record<number, ErrorAction> | undefined;
      if (alsoApplyAction) {
        actionsToSubmit = { ...errorActions, [errorId]: alsoApplyAction };
        setErrorActions(actionsToSubmit);
      }
      submitSegmentReview(
        actionsToSubmit,
        undefined,
        undefined,
        undefined,
        updatedComments
      );
    },
    [reviewer2Comments, errorActions, submitSegmentReview]
  );

  // Handler for reviewer2 adopt translator action - calls API immediately
  // Maps to "accept" action
  const handleReviewer2AdoptTranslator = useCallback(
    (errorId: number) => {
      // Map adopt translator to accept action
      const updatedActions = {
        ...errorActions,
        [errorId]: "remove" as const,
      };
      setErrorActions(updatedActions);
      // Submit immediately
      submitSegmentReview(updatedActions);
    },
    [errorActions, submitSegmentReview]
  );

  // Handler for reviewer2 hold decision action - calls API immediately
  // Maps to "reject" action
  const handleReviewer2HoldDecision = useCallback(
    (errorId: number) => {
      // Map hold decision to "reject" action
      const updatedActions = {
        ...errorActions,
        [errorId]: "keep" as const,
      };
      setErrorActions(updatedActions);
      // Submit immediately
      submitSegmentReview(updatedActions);
    },
    [errorActions, submitSegmentReview]
  );

  // Handler for arbitrator uphold reviewer action - calls API immediately
  // Maps to "accept" action
  const handleArbitratorUpholdReviewer = useCallback(
    (errorId: number) => {
      // Map uphold reviewer to "accept" action
      const updatedActions = {
        ...errorActions,
        [errorId]: "uphold" as const,
      };
      setErrorActions(updatedActions);
      // Submit immediately
      submitSegmentReview(updatedActions);
    },
    [errorActions, submitSegmentReview]
  );

  // Handler for arbitrator uphold translator action - calls API immediately
  // Maps to "reject" action
  const handleArbitratorUpholdTranslator = useCallback(
    (errorId: number) => {
      // Map uphold translator to "reject" action
      const updatedActions = {
        ...errorActions,
        [errorId]: "dismiss" as const,
      };
      setErrorActions(updatedActions);
      // Submit immediately
      submitSegmentReview(updatedActions);
    },
    [errorActions, submitSegmentReview]
  );

  // Handler for arbitrator comment changes - stores comment by error ID and submits
  // Reuses reviewer2Comments state since both use the same payload structure
  const handleArbitratorComment = useCallback(
    (errorId: number, comment: string) => {
      const updatedComments = {
        ...reviewer2Comments,
        [errorId]: comment,
      };
      setReviewer2Comments(updatedComments);
      // Submit immediately with the updated comment
      submitSegmentReview(
        undefined,
        undefined,
        undefined,
        undefined,
        updatedComments
      );
    },
    [reviewer2Comments, submitSegmentReview]
  );

  // Update URL with segment-order when API data loads
  useEffect(() => {
    const firstOrder = bootstrapData?.segments[0]?.segmentOrder;
    if (firstOrder == null || !jobId) return;
    const currentOrder = searchParams.get("segment-order");
    if (currentOrder == null || currentOrder === "") {
      const params = new URLSearchParams(searchParams.toString());
      params.set("segment-order", String(firstOrder));
      router.replace(
        `/vendor/job/${roleName}/segment/${jobId}?${params.toString()}`
      );
    }
  }, [bootstrapData?.segments, jobId, roleName, router, searchParams]);

  // Initialize error actions from API response when segment changes
  useEffect(() => {
    if (currentApiSegment) {
      const isSegmentChanged =
        initializedSegmentRef.current !== currentApiSegment.segmentOrder;

      const initialActions: Record<number, ErrorAction> = {};

      const lockedAction1 = getLockedInheritedApiAction(
        roleName,
        currentApiSegment,
        1
      );
      const action1 = apiActionToRoleAction(
        roleName,
        lockedAction1 ?? currentApiSegment.action1
      );
      const lockedAction2 = getLockedInheritedApiAction(
        roleName,
        currentApiSegment,
        2
      );
      const action2 = apiActionToRoleAction(
        roleName,
        lockedAction2 ?? currentApiSegment.action2
      );
      const lockedAction3 = getLockedInheritedApiAction(
        roleName,
        currentApiSegment,
        3
      );
      const action3 = apiActionToRoleAction(
        roleName,
        lockedAction3 ?? currentApiSegment.action3
      );

      if (action1) initialActions[1] = action1;
      if (action2) initialActions[2] = action2;
      if (action3) initialActions[3] = action3;

      if (!isSegmentChanged) return;

      initializedSegmentRef.current = currentApiSegment.segmentOrder;

      const persistedEditedTarget = currentApiSegment.editedTarget ?? "";
      const hasPersistedEditedTarget = persistedEditedTarget.length > 0;
      const hasUpdatedTarget =
        hasPersistedEditedTarget &&
        persistedEditedTarget !== (currentApiSegment.targetText ?? "");

      const initialDirtyTrigger = (() => {
        if (roleName === "reviewer1") {
          return Object.values(initialActions).some(
            (action) => action === "reject"
          );
        }
        if (roleName === "reviewer2") {
          return Object.values(initialActions).some(
            (action) => action === "remove"
          );
        }
        if (roleName === "arbitrator") {
          return Object.values(initialActions).some(
            (action) => action === "dismiss"
          );
        }
        return false;
      })();

      const initialResolution: "keep" | "update" | null = hasUpdatedTarget
        ? "update"
        : initialDirtyTrigger &&
            hasPersistedEditedTarget &&
            persistedEditedTarget === (currentApiSegment.targetText ?? "")
          ? "keep"
          : null;

      setErrorActions(initialActions);
      setEditedErrors({});
      setNewErrors([]);
      setEditedTargetText(
        hasPersistedEditedTarget ? persistedEditedTarget : null
      );
      setTargetResolution(initialResolution);
      setTrackChanges(true);
      setTranslatorComments({});
      setReviewer2Comments({});

      // Initialize translator comments from API if available
      if (roleName === "translator" && "comment1" in currentApiSegment) {
        const translatorSeg = currentApiSegment as TranslationSegment;
        const initialComments: Record<number, string> = {};

        if (translatorSeg.comment1) initialComments[1] = translatorSeg.comment1;
        if (translatorSeg.comment2) initialComments[2] = translatorSeg.comment2;
        if (translatorSeg.comment3) initialComments[3] = translatorSeg.comment3;

        setTranslatorComments(initialComments);
      }

      // Initialize reviewer2 comments from API if available
      if (roleName === "reviewer2" && "comment1" in currentApiSegment) {
        const reviewer2Seg = currentApiSegment as Reviewer2Segment;
        const initialComments: Record<number, string> = {};

        if (reviewer2Seg.comment1) initialComments[1] = reviewer2Seg.comment1;
        if (reviewer2Seg.comment2) initialComments[2] = reviewer2Seg.comment2;
        if (reviewer2Seg.comment3) initialComments[3] = reviewer2Seg.comment3;

        setReviewer2Comments(initialComments);
      }

      // Initialize arbitrator comments from API if available
      if (roleName === "arbitrator" && "comment1" in currentApiSegment) {
        const arbitratorSeg = currentApiSegment as ArbitratorSegment;
        const initialComments: Record<number, string> = {};

        if (arbitratorSeg.comment1) initialComments[1] = arbitratorSeg.comment1;
        if (arbitratorSeg.comment2) initialComments[2] = arbitratorSeg.comment2;
        if (arbitratorSeg.comment3) initialComments[3] = arbitratorSeg.comment3;

        setReviewer2Comments(initialComments);
      }
    }
  }, [currentApiSegment, roleName]);

  useEffect(() => {
    if (roleName !== "reviewer1" || !currentApiSegment || newErrors.length === 0) {
      return;
    }

    const reconciledNewErrors = getUnpersistedNewErrors(
      newErrors,
      currentApiSegment
    );

    if (reconciledNewErrors.length !== newErrors.length) {
      setNewErrors(reconciledNewErrors);
    }
  }, [currentApiSegment, newErrors, roleName]);

  // Resolve current segment from API or fallback to mock
  const mockSegment = SEGMENT_MOCK_DATA[jobId];
  const useApiData = !!currentApiSegment && !isError;

  const segmentData = useApiData
    ? {
        source: currentApiSegment.sourceText,
        target: currentApiSegment.targetText,
        editedTarget:
          currentApiSegment.editedTarget || currentApiSegment.targetText,
        segmentNumber:
          currentApiSegment.currentIndex ?? currentApiSegment.segmentOrder,
        errors: segmentToErrorData(currentApiSegment),
      }
    : mockSegment
      ? {
          source: mockSegment.source,
          target: mockSegment.target,
          editedTarget: mockSegment.editedTarget,
          segmentNumber: mockSegment.segmentNumber,
          errors: mockSegment.errors,
        }
      : null;

  const currentErrors = segmentData?.errors ?? [];
  const manualErrors =
    roleName === "reviewer1"
      ? getUnpersistedNewErrors(newErrors, currentApiSegment)
      : [];
  const getActionForError = (id: number): ErrorAction =>
    errorActions[id] ?? "pending";

  const activeErrors = currentErrors.filter((err) => {
    const action = getActionForError(err.id);
    if (roleName === "reviewer1") return action !== "reject";
    if (roleName === "reviewer2") return action !== "remove";
    if (roleName === "arbitrator") return action !== "dismiss";
    return true;
  });
  const hasActiveErrors = activeErrors.length > 0 || manualErrors.length > 0;

  const dirtyTrigger = (() => {
    if (roleName === "reviewer1") {
      return (
        currentErrors.some((err) => getActionForError(err.id) === "reject") ||
        manualErrors.length > 0
      );
    }
    if (roleName === "reviewer2") {
      return currentErrors.some((err) => {
        const action = getActionForError(err.id);
        return action === "remove" || action === "modify";
      });
    }
    if (roleName === "arbitrator") {
      return currentErrors.some((err) => {
        const action = getActionForError(err.id);
        return action === "dismiss" || action === "revise";
      });
    }
    return false;
  })();

  const targetState: TargetState = (() => {
    if (roleName === "translator") return "clean";
    if (!hasActiveErrors) return "cancelled";
    if (dirtyTrigger) {
      if (targetResolution === "update") return "updated";
      if (targetResolution === "keep") return "clean";
      return "dirty";
    }
    return targetResolution === "update" ? "updated" : "clean";
  })();

  const baseEditedTarget =
    editedTargetText ?? segmentData?.editedTarget ?? segmentData?.target ?? "";
  const displayEditedTarget =
    targetState === "cancelled"
      ? (segmentData?.target ?? "")
      : baseEditedTarget;

  const jobInfo = bootstrapData?.jobInfo ?? null;
  const displayJobName =
    bootstrapData?.jobName || jobInfo?.name || JOB_INFO.title;
  const displayLanguages =
    bootstrapData?.languages ||
    (bootstrapData?.sourceLanguage && bootstrapData?.targetLanguage
      ? `${String(bootstrapData.sourceLanguage).toUpperCase()} \u2192 ${String(bootstrapData.targetLanguage).toUpperCase()}`
      : "") ||
    JOB_INFO.languagePair;
  const totalSegments =
    bootstrapData?.counts?.all ?? currentApiSegment?.totalSegments ?? bootstrapData?.count ?? TOTAL_SEGMENTS;
  const completedSegmentsCount =
    currentApiSegment?.completedSegmentsCount ?? 0;
  const allSegmentsCompleted = useApiData
    ? currentApiSegment?.canSubmitJob ?? false
    : true;

  const unresolvedCount = bootstrapData?.counts?.remaining ?? 0;

  // Submit handler - submits the entire job (final submission)
  const handleSubmit = useCallback(() => {
    if (unresolvedCount > 0) {
      setUnresolvedModalOpen(true);
      return;
    }
    if (
      roleName === "reviewer1" ||
      roleName === "translator" ||
      roleName === "reviewer2" ||
      roleName === "arbitrator"
    ) {
      submitJob(jobId);
    } else {
      submitSegmentReview();
    }
  }, [unresolvedCount, roleName, jobId, submitJob, submitSegmentReview]);

  const currentSegmentNum = segmentData?.segmentNumber ?? 1;
  const currentSegmentOrder =
    currentApiSegment?.segmentOrder ?? resolvedTargetOrder ?? currentSegmentNum;

  const apiRole = toApiRole(roleName);
  const { data: filteredNav, isLoading: isFilteredNavLoading } =
    useFilteredSegmentOrders(jobId, apiRole, navFilter, useApiData);
  const filterActive = useApiData && !!filteredNav;
  const isAutoJumpPending =
    filterActive &&
    !!filteredNav &&
    filteredNav.orders.length > 0 &&
    !filteredNav.orders.includes(currentSegmentOrder);
  const filteredOrders = useMemo(
    () => filteredNav?.orders ?? [],
    [filteredNav],
  );
  const currentIndex = filterActive
    ? filteredOrders.indexOf(currentSegmentOrder)
    : -1;
  const displayTotalSegments = filterActive
    ? filteredNav!.count
    : (bootstrapData?.counts?.all ?? currentApiSegment?.totalSegments ?? bootstrapData?.count ?? TOTAL_SEGMENTS);
  const displayPosition = filterActive
    ? currentIndex >= 0
      ? String(currentIndex + 1)
      : "-"
    : String(currentSegmentOrder);

  const progressValue = useApiData
    ? totalSegments > 0
      ? (completedSegmentsCount / totalSegments) * 100
      : 0
    : totalSegments > 0
      ? (currentSegmentNum / totalSegments) * 100
      : 0;
  const mockKeys = Object.keys(SEGMENT_MOCK_DATA);
  const currentMockIndex = mockSegment ? mockKeys.indexOf(jobId) : -1;

  const canGoPrevious = filterActive
    ? currentIndex > 0
    : useApiData
      ? currentApiSegment?.previousSegmentOrder != null
      : !useApiData && currentMockIndex > 0;
  const canGoNext = filterActive
    ? currentIndex >= 0 && currentIndex < filteredOrders.length - 1
    : useApiData
      ? currentApiSegment?.nextSegmentOrder != null
      : !useApiData &&
        currentMockIndex >= 0 &&
        currentMockIndex < mockKeys.length - 1;

  const prevMockKey =
    !useApiData && currentMockIndex > 0 ? mockKeys[currentMockIndex - 1] : null;
  const nextMockKey =
    !useApiData &&
    currentMockIndex >= 0 &&
    currentMockIndex < mockKeys.length - 1
      ? mockKeys[currentMockIndex + 1]
      : null;

  const handlePrevious = useCallback(() => {
    navDirectionRef.current = "prev";
    if (filterActive && currentIndex > 0) {
      const target = filteredOrders[currentIndex - 1];
      const params = new URLSearchParams(searchParams.toString());
      params.set("segment-order", String(target));
      router.push(`/vendor/job/${roleName}/segment/${jobId}?${params.toString()}`);
      return;
    }
    if (useApiData && currentApiSegment?.previousSegmentOrder != null) {
      const params = new URLSearchParams(searchParams.toString());
      params.set(
        "segment-order",
        String(currentApiSegment.previousSegmentOrder)
      );
      router.push(`/vendor/job/${roleName}/segment/${jobId}?${params.toString()}`);
    } else if (!useApiData && prevMockKey) {
      router.push(`/vendor/job/${roleName}/segment/${prevMockKey}`);
    }
  }, [
    currentApiSegment?.previousSegmentOrder,
    currentIndex,
    filterActive,
    filteredOrders,
    jobId,
    prevMockKey,
    roleName,
    router,
    searchParams,
    useApiData,
  ]);

  const handleNext = useCallback(() => {
    navDirectionRef.current = "next";
    if (filterActive && currentIndex >= 0 && currentIndex < filteredOrders.length - 1) {
      const target = filteredOrders[currentIndex + 1];
      const params = new URLSearchParams(searchParams.toString());
      params.set("segment-order", String(target));
      router.push(`/vendor/job/${roleName}/segment/${jobId}?${params.toString()}`);
      return;
    }
    if (useApiData && currentApiSegment?.nextSegmentOrder != null) {
      const params = new URLSearchParams(searchParams.toString());
      params.set("segment-order", String(currentApiSegment.nextSegmentOrder));
      router.push(`/vendor/job/${roleName}/segment/${jobId}?${params.toString()}`);
    } else if (!useApiData && nextMockKey) {
      router.push(`/vendor/job/${roleName}/segment/${nextMockKey}`);
    }
  }, [
    currentApiSegment?.nextSegmentOrder,
    currentIndex,
    filterActive,
    filteredOrders,
    jobId,
    nextMockKey,
    roleName,
    router,
    searchParams,
    useApiData,
  ]);

  // Reset filter to "error" each time the main sidebar opens, or to
  // "remaining" each time the review sidebar opens.
  useEffect(() => {
    if (segmentsSidebarOpen) setNavFilter("error");
  }, [segmentsSidebarOpen]);
  useEffect(() => {
    if (reviewSidebarOpen) setNavFilter("remaining");
  }, [reviewSidebarOpen]);

  // When the active filter excludes the current segment, jump to the first match.
  useEffect(() => {
    if (!filterActive || filteredOrders.length === 0) return;
    if (filteredOrders.includes(currentSegmentOrder)) return;
    const target = filteredOrders[0];
    const params = new URLSearchParams(searchParams.toString());
    params.set("segment-order", String(target));
    router.replace(
      `/vendor/job/${roleName}/segment/${jobId}?${params.toString()}`,
    );
  }, [
    filterActive,
    filteredOrders,
    currentSegmentOrder,
    jobId,
    roleName,
    router,
    searchParams,
  ]);

  const getRoleBadgeText = (role: string) => {
    switch (role) {
      case "reviewer1":
        return "Reviewer validation";
      case "translator":
        return "Translation Response";
      case "reviewer2":
        return "Reviewer Reconciliation";
      case "arbitrator":
        return "Arbitration Decision";
      default:
        return role;
    }
  };

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const tagName = target?.tagName;
      const isTypingContext =
        tagName === "INPUT" ||
        tagName === "TEXTAREA" ||
        target?.isContentEditable;

      if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
        event.preventDefault();
        handleSubmit();
        return;
      }

      if (isTypingContext) return;

      if (event.altKey && event.key === "ArrowLeft" && canGoPrevious) {
        event.preventDefault();
        handlePrevious();
        return;
      }

      if (event.altKey && event.key === "ArrowRight" && canGoNext) {
        event.preventDefault();
        handleNext();
        return;
      }

      if (event.altKey && (event.key === "t" || event.key === "T")) {
        event.preventDefault();
        setTrackChanges((prev) => !prev);
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [canGoNext, canGoPrevious, handleNext, handlePrevious, handleSubmit]);

  useEffect(() => {
    const content = contentMotionRef.current;
    if (!content || reducedMotion) return;

    // Only replay the section transition when navigating between segments.
    // Tying this to input focus changes causes the workspace to flash on save/blur.
    const direction = navDirectionRef.current;
    const startX = direction === "next" ? 20 : direction === "prev" ? -20 : 0;
    navDirectionRef.current = "neutral";

    const animation = content.animate(
      [
        { opacity: 0, transform: `translateX(${startX}px)` },
        { opacity: 1, transform: "translateX(0px)" },
      ],
      {
        duration: motionDurations.base,
        easing: motionEasings.springSoft,
        fill: "both",
      }
    );

    return () => animation.cancel();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentSegmentOrder, reducedMotion]);

  useEffect(() => {
    const shouldReduce = reducedMotion || isTextInputActive;
    const fill = progressFillRef.current;
    if (!fill) return;

    if (shouldReduce) {
      fill.style.width = `${progressValue}%`;
      return;
    }

    const fromWidth = fill.style.width || "0%";
    fill.animate([{ width: fromWidth }, { width: `${progressValue}%` }], {
      duration: motionDurations.base,
      easing: motionEasings.springExpressive,
      fill: "forwards",
    });
    fill.style.width = `${progressValue}%`;
  }, [progressValue, reducedMotion, isTextInputActive]);

  useEffect(() => {
    if (isLoading) return;
    if (hasRunInitialStaggerRef.current) return;

    sectionStaggerIn(mainMotionRef.current, reducedMotion);
    hasRunInitialStaggerRef.current = true;
  }, [isLoading, reducedMotion]);

  const isContentLoading =
    isLoading || (useApiData && isFilteredNavLoading) || isAutoJumpPending;
  const keepShellMounted = segmentsSidebarOpen || reviewSidebarOpen;

  if (isContentLoading && !keepShellMounted) {
    return <SegmentViewerSkeleton />;
  }

  if (!isContentLoading && !segmentData) {
    return (
      <main className="min-h-screen bg-[#F3F4F8] px-8 py-8">
        <div className="text-center text-[#667085]">Segment not found</div>
      </main>
    );
  }

  return (
    <main
      ref={mainMotionRef}
      className="flex h-screen flex-col overflow-hidden bg-[#F3F4F8]"
    >
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
        <header
          className="sticky top-0 z-50 flex h-[68px] shrink-0 items-center justify-between border-b border-[#081F400F] bg-white px-5"
          data-motion-item
        >
          <div className="flex items-center gap-5">
            <Link
              href="/vendor/dashboard"
              className="flex h-8 w-8 cursor-pointer items-center justify-center rounded-full bg-[#081F400A] text-[#081F40] transition-colors hover:bg-[#081F4014]"
            >
              <ArrowLeft className="h-5 w-5" />
            </Link>
            <div className="flex items-center gap-2">
              <h1 className="text-[15px] font-semibold text-[#081F40]">
                {displayJobName}
              </h1>
            </div>
            <div className="flex items-center gap-2">
              <span className="flex items-center rounded-full border border-[#1C335405] bg-[#1C335408] px-3 py-1 text-[12px] leading-tight font-medium text-[#081F40B2]">
                {displayLanguages}
              </span>
              <span className="flex items-center rounded-full border border-[#1C335405] bg-[#1C335408] px-3 py-1 text-[12px] leading-tight font-medium text-[#081F40B2]">
                {getRoleBadgeText(roleName)}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-6">
            <div className="flex items-center gap-4">
              <div className="flex items-center gap-2">
                <button
                  onClick={handlePrevious}
                  disabled={!canGoPrevious}
                  className="flex h-8 w-8 cursor-pointer items-center justify-center rounded-md bg-[#F7F8F9] text-[#081F40CC] transition-colors hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-30"
                >
                  <ChevronLeft className="h-4 w-4" />
                </button>
                <button
                  onClick={handleNext}
                  disabled={!canGoNext}
                  className="flex h-8 w-8 cursor-pointer items-center justify-center rounded-md bg-[#F7F8F9] text-[#081F40CC] transition-colors hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-30"
                >
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
              <div className="flex items-center gap-4">
                <div className="flex items-center gap-2">
                  <span className="text-[13px] font-medium text-[#081F40]">
                    Segment {displayPosition} / {displayTotalSegments}
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setSegmentsSidebarOpen((prev) => !prev);
                      setContextSidebarOpen(false);
                      setReviewSidebarOpen(false);
                    }}
                    className="flex h-6 cursor-pointer items-center gap-1 rounded-full bg-[#081F400A] px-2 text-[#081F40] transition-colors hover:bg-[#081F4014]"
                    aria-label="Toggle segments list"
                  >
                    <span className="text-[11px] font-medium tracking-[0.14px]">Filter</span>
                    <ChevronDown
                      className="h-3.5 w-3.5 transition-transform duration-200"
                      style={{ transform: segmentsSidebarOpen ? "rotate(180deg)" : "rotate(0deg)" }}
                    />
                  </button>
                </div>
                <div className="h-1.5 w-[168px] overflow-hidden rounded-full bg-[#081F4014]">
                  <div
                    ref={progressFillRef}
                    className="h-full bg-[#081F40]"
                    style={{ width: `${progressValue}%` }}
                  />
                </div>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => setTbMatchesOpen(true)}
                  className="flex h-9 cursor-pointer items-center justify-center rounded-lg border border-[#081F4008] bg-[#F7F8F9] px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors hover:bg-gray-100"
                >
                  TB
                </button>
                <button
                  type="button"
                  onClick={() => { setContextSidebarOpen(true); setSegmentsSidebarOpen(false); }}
                  className="flex h-9 cursor-pointer items-center justify-center rounded-lg border border-[#081F4008] bg-[#F7F8F9] px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors hover:bg-gray-100"
                >
                  Context
                </button>
              </div>
              <button
                onClick={handleSubmit}
                disabled={isSubmittingJob || isSubmitting}
                className="flex h-9 cursor-pointer items-center justify-center rounded-lg bg-[#1FAA73] px-3.5 text-[13px] font-medium tracking-[0.03em] text-white transition-colors hover:bg-[#1d9f6a] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {roleName === "reviewer1" ||
                roleName === "translator" ||
                roleName === "reviewer2" ||
                roleName === "arbitrator"
                  ? isSubmittingJob
                    ? "Submitting..."
                    : "Submit"
                  : isSubmitting
                    ? "Submitting..."
                    : "Submit"}
              </button>
            </div>
          </div>
        </header>

        <div className="flex min-h-0 flex-1 overflow-hidden">
          <SegmentsSidebar
            open={segmentsSidebarOpen}
            onClose={() => setSegmentsSidebarOpen(false)}
            jobId={jobId}
            roleName={roleName}
            activeSegmentNumber={currentSegmentOrder}
            filter={navFilter}
            onFilterChange={setNavFilter}
            onSegmentClick={(segmentOrder) => {
              const params = new URLSearchParams(searchParams.toString());
              params.set("segment-order", String(segmentOrder));
              router.push(`/vendor/job/${roleName}/segment/${jobId}?${params.toString()}`);
            }}
          />
          <SegmentsSidebar
            open={reviewSidebarOpen}
            onClose={() => setReviewSidebarOpen(false)}
            jobId={jobId}
            roleName={roleName}
            activeSegmentNumber={currentSegmentOrder}
            mode="review"
            filter={navFilter}
            onFilterChange={setNavFilter}
            onSegmentClick={(segmentOrder) => {
              const params = new URLSearchParams(searchParams.toString());
              params.set("segment-order", String(segmentOrder));
              router.push(`/vendor/job/${roleName}/segment/${jobId}?${params.toString()}`);
            }}
          />
          <FullContextSidebar
            open={contextSidebarOpen}
            onClose={() => setContextSidebarOpen(false)}
            currentSegmentNumber={currentSegmentOrder}
            contextRows={contextRows}
            isLoading={contextLoading}
            isError={contextError}
            hasNextPage={contextHasNextPage}
            isFetchingNextPage={contextFetchingNextPage}
            searchSource={contextSourceSearch}
            searchTarget={contextTargetSearch}
            onSearchSourceChange={setContextSourceSearch}
            onSearchTargetChange={setContextTargetSearch}
            onLoadMore={() => {
              if (contextHasNextPage && !contextFetchingNextPage) {
                void fetchNextContextPage();
              }
            }}
            onSegmentClick={(segmentOrder) => {
              const params = new URLSearchParams(searchParams.toString());
              params.set("segment-order", String(segmentOrder));
              router.push(
                `/vendor/job/${roleName}/segment/${jobId}?${params.toString()}`
              );
            }}
          />
          <section
            ref={contentMotionRef}
            className="grid min-h-0 min-w-0 flex-1 gap-4 overflow-hidden px-8 py-8 md:grid-cols-2"
            data-motion-item
          >
            {!segmentData ? (
              <>
                <div className="flex flex-col gap-4 rounded-lg bg-white p-5">
                  <div className="space-y-2">
                    <div className="h-4 w-12 animate-pulse rounded bg-[#081F4014]" />
                    <div className="h-20 w-full animate-pulse rounded bg-[#081F4014]" />
                  </div>
                  <div className="space-y-2">
                    <div className="h-4 w-20 animate-pulse rounded bg-[#081F4014]" />
                    <div className="h-24 w-full animate-pulse rounded bg-[#081F4014]" />
                  </div>
                  <div className="space-y-2">
                    <div className="h-4 w-24 animate-pulse rounded bg-[#081F4014]" />
                    <div className="h-24 w-full animate-pulse rounded bg-[#081F4014]" />
                  </div>
                </div>
                <div className="flex flex-col gap-4 rounded-lg bg-white p-5">
                  <div className="flex items-center justify-between">
                    <div className="h-4 w-24 animate-pulse rounded bg-[#081F4014]" />
                    <div className="h-8 w-20 animate-pulse rounded bg-[#081F4014]" />
                  </div>
                  <div className="space-y-3">
                    <div className="h-24 w-full animate-pulse rounded bg-[#081F4014]" />
                    <div className="h-24 w-full animate-pulse rounded bg-[#081F4014]" />
                  </div>
                </div>
              </>
            ) : (
              <>
            <div className="min-h-0 overflow-y-auto" data-lenis-prevent>
              <SegmentContentLeft
                source={segmentData.source}
                target={segmentData.target}
                editedTarget={displayEditedTarget}
                roleName={roleName}
                targetState={targetState}
                allowEdit={roleName !== "translator"}
                isTracking={trackChanges}
                onToggleTracking={setTrackChanges}
                onKeepTarget={
                  roleName === "reviewer1" ||
                  roleName === "reviewer2" ||
                  roleName === "arbitrator"
                    ? () => handleKeepTarget(segmentData.target)
                    : undefined
                }
                onEditedTargetChange={
                  roleName === "reviewer1" ||
                  roleName === "reviewer2" ||
                  roleName === "arbitrator"
                    ? handleEditedTarget
                    : undefined
                }
              />
            </div>
            <div className="min-h-0 overflow-y-auto" data-lenis-prevent>
              <SegmentErrorsRight
                errors={currentApiSegment?.hasError?.value === false ? [] : segmentData.errors}
                roleName={roleName}
                jobId={jobId}
                errorActions={errorActions}
                editedErrorIds={Object.keys(editedErrors).map((id) =>
                  Number(id)
                )}
                onKeep={
                  roleName === "reviewer1"
                    ? (errorId) => handleErrorAction(errorId, "accept")
                    : undefined
                }
                onDiscard={
                  roleName === "reviewer1"
                    ? (errorId) => handleErrorAction(errorId, "reject")
                    : undefined
                }
                onEditError={
                  roleName === "reviewer1" ? handleErrorEdit : undefined
                }
                onAddNewError={
                  roleName === "reviewer1" ? handleAddError : undefined
                }
                onDeleteNewError={
                  roleName === "reviewer1" ? handleDeleteNewError : undefined
                }
                onAgree={
                  roleName === "translator"
                    ? handleTranslatorAgree
                    : roleName === "reviewer2"
                      ? handleReviewer2AdoptTranslator
                      : undefined
                }
                onDisagree={
                  roleName === "translator"
                    ? handleTranslatorDisagree
                    : roleName === "reviewer2"
                      ? handleReviewer2HoldDecision
                      : undefined
                }
                onAddComment={
                  roleName === "translator"
                    ? handleTranslatorComment
                    : roleName === "reviewer2"
                      ? handleReviewer2Comment
                      : roleName === "arbitrator"
                        ? handleArbitratorComment
                        : undefined
                }
                onMarkResolved={
                  roleName === "arbitrator"
                    ? handleArbitratorUpholdReviewer
                    : undefined
                }
                onIgnoreFeedback={
                  roleName === "arbitrator"
                    ? handleArbitratorUpholdTranslator
                    : undefined
                }
              />
            </div>
              </>
            )}
          </section>
        </div>

        <TbMatchesOverlay
          open={tbMatchesOpen}
          onClose={() => setTbMatchesOpen(false)}
          matches={tbData?.matches ?? TB_MATCHES_MOCK_DATA}
          isLoading={tbLoading}
        />
      </div>

      <UnresolvedSegmentsModal
        open={unresolvedModalOpen}
        unresolvedCount={unresolvedCount}
        onClose={() => setUnresolvedModalOpen(false)}
        onReviewSegments={() => {
          setUnresolvedModalOpen(false);
          setReviewSidebarOpen(true);
          setSegmentsSidebarOpen(false);
          setContextSidebarOpen(false);
        }}
      />
    </main>
  );
}
