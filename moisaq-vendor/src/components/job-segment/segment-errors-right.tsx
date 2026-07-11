"use client";

import { useState, useEffect, useRef } from "react";
import { SegmentErrorsRightProps, ErrorData } from "@/types";
import { ErrorCardReviewer1 } from "./error-card-reviewer1";
import { ErrorCardTranslator } from "./error-card-translator";
import { ErrorCardReviewer2 } from "./error-card-reviewer2";
import { ErrorCardArbitrator } from "./error-card-arbitrator";
import { Plus } from "lucide-react";
import { useFlipAnimation } from "@/lib/motion/use-flip";
import { useMotionContext } from "@/components/motion/motion-provider";
import { useJobTaxonomy } from "@/hooks/use-job-taxonomy";
import { toApiRole } from "@/services/segments-index-service";

export function SegmentErrorsRight({
  errors,
  roleName,
  jobId,
  errorActions,
  editedErrorIds,
  onKeep,
  onDiscard,
  onEditError,
  onAddNewError,
  onDeleteNewError,
  onAgree,
  onDisagree,
  onMarkResolved,
  onIgnoreFeedback,
  onAddComment,
}: SegmentErrorsRightProps) {
  const [errorList, setErrorList] = useState<ErrorData[]>(errors);
  const listRef = useRef<HTMLDivElement>(null);
  const { reducedMotion, isTextInputActive } = useMotionContext();

  // Category/Subcategory options come from the job's client taxonomy (PM-editable)
  // instead of a hardcoded list. Role is for backend authorization only.
  const { data: categoryOptions = [] } = useJobTaxonomy(
    jobId,
    toApiRole(roleName)
  );

  // Update error list when errors prop changes
  useEffect(() => {
    setErrorList(errors);
  }, [errors]);
  const [isAddingError, setIsAddingError] = useState(false);
  const [newError, setNewError] = useState<ErrorData | null>(null);

  useFlipAnimation(
    listRef,
    [
      errorList,
      roleName,
      errorActions,
      editedErrorIds,
      isAddingError,
      newError,
    ],
    { disabled: reducedMotion || isTextInputActive }
  );

  const handleAction = (action: string, errorId?: number) => {
    console.log(`Action: ${action}`, errorId);
    // TODO: Implement actual action handlers for other roles
  };

  const handleAddError = () => {
    if (errorList.length >= 3) return;
    const maxId =
      errorList.length > 0 ? Math.max(...errorList.map((e) => e.id)) : 0;
    const newErrorData: ErrorData = {
      id: maxId + 1,
      category: "",
      subcategory: "",
      severity: "Minor",
      rationale: "",
      comment: "",
      isNew: true,
    };
    setNewError(newErrorData);
    setIsAddingError(true);
  };

  const handleSaveNewError = (error: ErrorData) => {
    setErrorList([...errorList, error]);
    setIsAddingError(false);
    setNewError(null);
    // Notify parent
    onAddNewError?.(error);
  };

  const handleCancelNewError = () => {
    setIsAddingError(false);
    setNewError(null);
  };

  const handleDeleteError = (errorId: number) => {
    setErrorList(errorList.filter((e) => e.id !== errorId));
    // Notify parent if it's a new error
    onDeleteNewError?.(errorId);
  };

  // Show no-errors empty state when there are no errors and no new error form open
  const showEmptyState = errorList.length === 0 && !isAddingError;

  return (
    <div className="flex flex-col gap-5">
      {showEmptyState && (
        <div className="flex flex-col gap-6">
          <div className="flex flex-col gap-4">
            <div className="flex items-center gap-2">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                width="16"
                height="16"
                viewBox="0 0 24 24"
                className="shrink-0 text-[#1faa73]"
              >
                <circle cx="12" cy="12" r="10" fill="currentColor" />
                <path
                  d="M9 12.5l2.5 2.5 4.5-5"
                  stroke="white"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  fill="none"
                />
              </svg>
              <p className="text-[14px] font-medium text-[#081F40]">
                No issues detected
              </p>
            </div>
            <p className="text-[13px] leading-[normal] tracking-[0.14px] text-[rgba(8,31,64,0.75)]">
              This segment has no AI-detected errors.{" "}
              {roleName === "reviewer1"
                ? "You can still review or add issues manually."
                : "This segment passed review with no issues."}
            </p>
          </div>
          {roleName === "reviewer1" && (
            <button
              onClick={handleAddError}
              className="flex h-[36px] w-fit items-center gap-2 rounded-[8px] border border-[rgba(8,31,64,0.03)] bg-[#f7f8f9] pl-[12px] pr-[14px] text-[13px] font-medium tracking-[0.5px] text-[rgba(8,31,64,0.8)] transition-colors hover:bg-white"
            >
              <Plus className="h-[14px] w-[14px]" />
              Add Error
            </button>
          )}
        </div>
      )}

      {roleName === "reviewer1" && !showEmptyState && (
        <>
          <div className="flex flex-col gap-4" ref={listRef}>
            {errorList.map((error) => (
              <div key={error.id} data-flip-key={`${roleName}-${error.id}`}>
                <ErrorCardReviewer1
                  error={error}
                  categoryOptions={categoryOptions}
                  onDiscard={() => onDiscard?.(error.id)}
                  onKeep={() => onKeep?.(error.id)}
                  onDelete={() => handleDeleteError(error.id)}
                  onEditSave={(updates: {
                    category?: string;
                    severity?: string;
                    rationale?: string;
                  }) => onEditError?.(error.id, updates)}
                  currentAction={errorActions?.[error.id]}
                  isEdited={editedErrorIds?.includes(error.id)}
                />
              </div>
            ))}
            {isAddingError && newError && (
              <div data-flip-key={`${roleName}-new-error`}>
                <ErrorCardReviewer1
                  key="new-error"
                  error={newError}
                  categoryOptions={categoryOptions}
                  isAddMode={true}
                  onSaveNew={handleSaveNewError}
                  onCancelNew={handleCancelNewError}
                />
              </div>
            )}
          </div>
          {!isAddingError && errorList.length < 3 && (
            <button
              onClick={handleAddError}
              className="flex h-[38px] w-fit items-center gap-2 rounded-lg border-2 border-dashed border-[#081F4012] bg-[#F7F8F9] px-4 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors hover:bg-white"
              title="Add a new error (max 3)"
            >
              <Plus className="h-4 w-4" />
              Add Error
            </button>
          )}
        </>
      )}


      {roleName === "translator" && (
        <div className="flex flex-col gap-4" ref={listRef}>
          {errorList.map((error) => (
            <div key={error.id} data-flip-key={`${roleName}-${error.id}`}>
              <ErrorCardTranslator
                error={error}
                categoryOptions={categoryOptions}
                currentAction={errorActions?.[error.id]}
                onAgree={() => onAgree?.(error.id)}
                onDisagree={() => onDisagree?.(error.id)}
                onAddComment={(comment, alsoApplyAction) =>
                  onAddComment?.(error.id, comment, alsoApplyAction)
                }
                onEditSave={(updates: {
                  category?: string;
                  severity?: string;
                  rationale?: string;
                }) => onEditError?.(error.id, updates)}
                isEdited={editedErrorIds?.includes(error.id)}
              />
            </div>
          ))}
        </div>
      )}

      {roleName === "reviewer2" && (
        <div className="flex flex-col gap-4" ref={listRef}>
          {errorList.map((error) => (
            <div key={error.id} data-flip-key={`${roleName}-${error.id}`}>
              <ErrorCardReviewer2
                error={error}
                categoryOptions={categoryOptions}
                currentAction={errorActions?.[error.id]}
                onAgree={() => onAgree?.(error.id)}
                onDisagree={() => onDisagree?.(error.id)}
                onAddComment={(comment, alsoApplyAction) =>
                  onAddComment?.(error.id, comment, alsoApplyAction)
                }
                onEditSave={(updates) =>
                  onEditError?.(error.id, updates, "modify")
                }
              />
            </div>
          ))}
        </div>
      )}

      {roleName === "arbitrator" && (
        <div className="flex flex-col gap-4" ref={listRef}>
          {errorList.map((error) => (
            <div key={error.id} data-flip-key={`${roleName}-${error.id}`}>
              <ErrorCardArbitrator
                error={error}
                categoryOptions={categoryOptions}
                currentAction={errorActions?.[error.id]}
                onEdit={() => handleAction("edit", error.id)}
                onEditSave={(updates) =>
                  onEditError?.(error.id, updates, "revise")
                }
                onMarkResolved={() => onMarkResolved?.(error.id)}
                onIgnoreFeedback={() => onIgnoreFeedback?.(error.id)}
                onAddComment={(comment) => onAddComment?.(error.id, comment)}
              />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
