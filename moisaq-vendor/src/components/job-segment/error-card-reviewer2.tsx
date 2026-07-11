"use client";

import { useMemo, useState, useEffect } from "react";
import { Pencil, Plus } from "lucide-react";
import { ErrorCardProps } from "@/types";
import { ErrorStatusBadge } from "./error-status-badge";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  categoryFromValue,
  categoryLabelFromValue,
  optionValue,
  withSelected,
} from "@/lib/taxonomy-options";

const SEVERITY_OPTIONS = [
  { value: "neutral", label: "Neutral" },
  { value: "minor", label: "Minor" },
  { value: "major", label: "Major" },
  { value: "critical", label: "Critical" },
];

interface ErrorCardReviewer2Props extends ErrorCardProps {
  onEditSave?: (updates: {
    category?: string;
    severity?: string;
    rationale?: string;
  }) => void;
}

export function ErrorCardReviewer2({
  error,
  currentAction,
  onAgree,
  onDisagree,
  onAddComment,
  onEditSave,
  categoryOptions = [],
}: ErrorCardReviewer2Props) {
  const options = useMemo(
    () =>
      withSelected(categoryOptions, {
        category: error.category,
        subcategory: error.subcategory,
      }),
    [categoryOptions, error.category, error.subcategory]
  );
  const [isEditingError, setIsEditingError] = useState(false);
  const [isAddingComment, setIsAddingComment] = useState(false);
  const [isEditingComment, setIsEditingComment] = useState(false);
  const [comment, setComment] = useState(error.reviewerFeedback || "");
  const [hasComment, setHasComment] = useState(!!error.reviewerFeedback);
  const [commentIntent, setCommentIntent] = useState<"comment" | "keep">(
    "comment"
  );
  const [selectedAction, setSelectedAction] = useState<
    "remove" | "keep" | "modify" | null
  >(null);
  const [category, setCategory] = useState(() =>
    error.category ? optionValue(error.category, error.subcategory) : ""
  );
  const [severity, setSeverity] = useState(error.severity.toLowerCase());
  const [rationale, setRationale] = useState(error.rationale);
  const lockedStatusLabel = error.lockedStatusLabel;
  const isActionDisabled = Boolean(lockedStatusLabel);

  // Reset state when error changes (e.g., navigating to a new segment)
  useEffect(() => {
    setComment(error.reviewerFeedback || "");
    setHasComment(!!error.reviewerFeedback);
    setIsAddingComment(false);
    setIsEditingComment(false);
    setIsEditingError(false);
    setCommentIntent("comment");
    setCategory(
      error.category ? optionValue(error.category, error.subcategory) : ""
    );
    setSeverity(error.severity.toLowerCase());
    setRationale(error.rationale);
    // Initialize selectedAction from currentAction prop
    if (currentAction === "remove") setSelectedAction("remove");
    else if (currentAction === "keep") setSelectedAction("keep");
    else if (currentAction === "modify") setSelectedAction("modify");
    else setSelectedAction(null);
  }, [
    error.id,
    error.reviewerFeedback,
    error.category,
    error.subcategory,
    error.severity,
    error.rationale,
    currentAction,
  ]);

  const getCurrentCategoryLabel = () =>
    categoryLabelFromValue(options, category, {
      category: error.category,
      subcategory: error.subcategory,
    });

  const handleCancelEdit = () => {
    setCategory(
      error.category ? optionValue(error.category, error.subcategory) : ""
    );
    setSeverity(error.severity.toLowerCase());
    setRationale(error.rationale);
    setIsEditingError(false);
  };

  const handleSaveEdit = () => {
    if (isActionDisabled) return;
    if (onEditSave) {
      const { category: cat, subcategory: subcat } =
        categoryFromValue(options, category);
      onEditSave({
        category: cat && subcat ? `${cat}/${subcat}` : undefined,
        severity: severity.charAt(0).toUpperCase() + severity.slice(1),
        rationale,
      });
    }
    setIsEditingError(false);
    setSelectedAction("modify");
  };

  const handleCancelComment = () => {
    // Reset comment to original value if editing, or clear if adding
    if (isEditingComment) {
      setComment(error.reviewerFeedback || "");
    } else {
      setComment("");
    }
    setIsAddingComment(false);
    setIsEditingComment(false);
    setCommentIntent("comment");
  };

  const handleAddComment = () => {
    if (isActionDisabled) return;
    const trimmed = comment.trim();
    if (trimmed) {
      setHasComment(true);
      setIsAddingComment(false);
      setIsEditingComment(false);
      // If the comment was prompted by a "keep" click, send the action
      // alongside the comment in a single callback. Firing onAddComment
      // and onDisagree separately races: each one triggers its own submit
      // and the second submit reads stale React state for the value the
      // first one just set.
      if (commentIntent === "keep") {
        setSelectedAction("keep");
        onAddComment?.(trimmed, "keep");
      } else {
        onAddComment?.(trimmed);
      }
      setCommentIntent("comment");
    }
  };

  const handleEditComment = () => {
    if (isActionDisabled) return;
    // Initialize comment with existing reviewer2 comment if available
    setComment(error.reviewerFeedback || "");
    setCommentIntent("comment");
    setIsEditingComment(true);
    setIsAddingComment(true);
  };

  const handleHoldDecision = () => {
    if (isActionDisabled) return;
    if (!comment.trim()) {
      setCommentIntent("keep");
      setIsAddingComment(true);
      setIsEditingComment(true);
      return;
    }
    setSelectedAction("keep");
    if (onDisagree) {
      onDisagree();
    }
  };

  const handleAdoptTranslator = () => {
    if (isActionDisabled) return;
    setSelectedAction("remove");
    if (onAgree) {
      onAgree();
    }
  };

  const statusLabel =
    lockedStatusLabel ??
    (selectedAction
      ? selectedAction === "remove"
        ? "Removed"
        : selectedAction === "keep"
          ? "Kept"
          : "Modified"
      : "Pending");
  const borderClass =
    statusLabel === "Kept"
      ? "border-l-[#0E2B52]"
      : statusLabel === "Removed"
        ? "border-l-[#C53F22]"
        : statusLabel === "Modified"
          ? "border-l-[#C07800]"
          : "border-l-[#C07800]";

  return (
    <div
      className={`motion-fade-in overflow-hidden rounded-[10px] border border-l-4 border-[#081F4012] ${borderClass} bg-white shadow-[0px_1px_2px_rgba(8,31,64,0.02)]`}
    >
      <div className="flex items-center justify-between border-b border-[#081F400A] bg-[#081F4005] px-4 py-3">
        <div className="flex items-center gap-2">
          <span className="text-[13px] font-semibold tracking-tight text-[#081F40]">
            Error {error.id}
          </span>
        </div>
        <ErrorStatusBadge label={statusLabel} />
      </div>

      <div className="flex flex-col gap-5 p-4">
        <div className="flex items-center gap-4">
          <div className="flex w-[240px] flex-col gap-1.5">
            <label className="px-0.5 text-[12px] font-medium text-[#081F40B2]">
              Category / Sub category
            </label>
            {isEditingError ? (
              <Select value={category} onValueChange={setCategory}>
                <SelectTrigger className="h-auto w-full rounded-lg border-[#081F4012] bg-white px-2.5 py-2 text-[12px] font-medium text-[#081F40B2] hover:bg-white">
                  <SelectValue placeholder="Select" />
                </SelectTrigger>
                <SelectContent className="max-h-[300px]">
                  {options.map((group) => (
                    <SelectGroup key={group.group}>
                      <SelectLabel className="text-[11px] font-semibold text-[#081F40]">
                        {group.group}
                      </SelectLabel>
                      {group.items.map((item) => (
                        <SelectItem
                          key={item.value}
                          value={item.value}
                          className="pl-6 text-[12px]"
                        >
                          {item.label}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  ))}
                </SelectContent>
              </Select>
            ) : (
              <div className="rounded-lg border border-[#081F4012] bg-[#081F4005] px-2.5 py-2 text-[12px] font-medium text-[#081F40B2]">
                {getCurrentCategoryLabel()}
              </div>
            )}
          </div>
          <div className="flex w-[88px] flex-col gap-1.5">
            <label className="px-0.5 text-[12px] font-medium text-[#081F40B2]">
              Severity
            </label>
            {isEditingError ? (
              <Select value={severity} onValueChange={setSeverity}>
                <SelectTrigger className="h-auto w-full rounded-lg border-[#081F4012] bg-white px-2.5 py-2 text-[12px] font-medium text-[#081F40B2] hover:bg-white">
                  <SelectValue placeholder="Select" />
                </SelectTrigger>
                <SelectContent>
                  {SEVERITY_OPTIONS.map((option) => (
                    <SelectItem
                      key={option.value}
                      value={option.value}
                      className="text-[12px]"
                    >
                      {option.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            ) : (
              <div className="rounded-lg border border-[#081F4012] bg-[#081F4005] px-2.5 py-2 text-[12px] font-medium text-[#081F40B2]">
                {error.severity}
              </div>
            )}
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <label className="px-0.5 text-[12px] font-medium text-[#081F40B2]">
            Rationale
          </label>
          {isEditingError ? (
            <Textarea
              value={rationale}
              onChange={(e) => setRationale(e.target.value)}
              className="min-h-[80px] rounded-lg border-[#081F4012] bg-white px-3 py-2.5 text-[13px] leading-[20px] text-[#081F40BF]"
            />
          ) : (
            <div className="rounded-lg border border-[#081F4012] bg-[#081F4005] px-3 py-2.5 text-[13px] leading-[20px] text-[#081F40BF]">
              {error.rationale}
            </div>
          )}
        </div>

        {/* Translator Section */}
        {error.translatorFeedback && (
          <div className="flex flex-col gap-3">
            <div className="flex items-start gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#1C3354] text-[12px] font-semibold text-white">
                TR
              </div>
              <div className="flex flex-1 flex-col gap-1.5">
                <span className="text-[12px] font-medium text-[#081F40B2]">
                  Translator
                </span>
                <div className="rounded-lg border border-[#081F4012] bg-[#081F4005] px-3 py-2.5 text-[13px] leading-[20px] text-[#081F40BF]">
                  {error.translatorFeedback}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Reviewer2 Comment Section */}
        {error.reviewerFeedback && (
          <div className="flex flex-col gap-3">
            <div className="flex items-start gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#1C3354] text-[12px] font-semibold text-white">
                R2
              </div>
              <div className="flex flex-1 flex-col gap-1.5">
                <span className="text-[12px] font-medium text-[#081F40B2]">
                  Reviewer2
                </span>
                <div className="rounded-lg border border-[#081F4012] bg-[#081F4005] px-3 py-2.5 text-[13px] leading-[20px] text-[#081F40BF]">
                  {error.reviewerFeedback}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Comment Section - Show when adding/editing comment */}
        {isAddingComment && (
          <div className="flex flex-col gap-1.5">
            <label className="px-0.5 text-[12px] font-medium text-[#081F40B2]">
              Reply {selectedAction === "keep" ? "(required)" : ""}
            </label>
            <Textarea
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder={isEditingComment ? "Edit comment" : "Add comment"}
              className="min-h-[80px] rounded-lg border-[#081F4012] bg-white px-3 py-2.5 text-[13px] leading-[20px] text-[#081F40BF] placeholder:text-[#081F4066]"
            />
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3 pt-1">
          {isEditingError ? (
            <>
              <button
                onClick={handleCancelEdit}
                className="flex h-[34px] items-center rounded-lg border border-[#081F4012] bg-white px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                onClick={handleSaveEdit}
                className="flex h-[34px] items-center rounded-lg bg-[#1FAA73] px-3.5 text-[13px] font-medium tracking-[0.03em] text-white transition-colors hover:bg-[#1d9f6a]"
              >
                Save
              </button>
            </>
          ) : isAddingComment ? (
            <>
              <button
                onClick={handleCancelComment}
                className="flex h-[34px] items-center rounded-lg border border-[#081F4012] bg-white px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                onClick={handleAddComment}
                className="flex h-[34px] items-center rounded-lg bg-[#1FAA73] px-3.5 text-[13px] font-medium tracking-[0.03em] text-white transition-colors hover:bg-[#1d9f6a]"
              >
                {isEditingComment ? "Save" : "Add"}
              </button>
            </>
          ) : hasComment ? (
            <>
              <button
                onClick={() => {
                  if (!isActionDisabled) setIsEditingError(true);
                }}
                disabled={isActionDisabled}
                className={`flex h-[34px] items-center gap-2 rounded-lg border border-[#081F4008] bg-[#F7F8F9] px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors ${
                  isActionDisabled
                    ? "cursor-not-allowed opacity-60"
                    : "hover:bg-gray-100"
                }`}
              >
                <Pencil className="h-3.5 w-3.5 text-[#081F40B2]" />
                Edit
              </button>
              <button
                onClick={handleHoldDecision}
                disabled={isActionDisabled || selectedAction === "keep"}
                className={`flex h-[34px] items-center rounded-lg border px-3.5 text-[13px] font-medium tracking-[0.03em] transition-colors ${
                  isActionDisabled || selectedAction === "keep"
                    ? "cursor-not-allowed border-[#081F4012] bg-gray-100 text-[#081F4066] opacity-60"
                    : "border-[#081F4012] bg-white text-[#081F40CC] hover:bg-gray-50"
                }`}
                title="Keep error (requires reply)"
              >
                Keep error
              </button>
              <button
                onClick={handleAdoptTranslator}
                disabled={isActionDisabled || selectedAction === "remove"}
                className={`flex h-[34px] items-center rounded-lg px-3.5 text-[13px] font-medium tracking-[0.03em] transition-colors ${
                  isActionDisabled || selectedAction === "remove"
                    ? "cursor-not-allowed bg-[#1FAA73] text-white opacity-60"
                    : "bg-[#1FAA73] text-white hover:bg-[#1d9f6a]"
                }`}
                title="Remove error (adopt translator)"
              >
                Remove error
              </button>
              <button
                onClick={handleEditComment}
                disabled={isActionDisabled}
                className={`flex h-[34px] items-center gap-2 rounded-lg border border-[#081F4008] bg-transparent px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors ${
                  isActionDisabled
                    ? "cursor-not-allowed opacity-60"
                    : "hover:bg-gray-50"
                }`}
              >
                <Pencil className="h-3.5 w-3.5 text-[#081F40B2]" />
                Edit Comment
              </button>
            </>
          ) : (
            <>
              <button
                onClick={() => {
                  if (!isActionDisabled) setIsEditingError(true);
                }}
                disabled={isActionDisabled}
                className={`flex h-[34px] items-center gap-2 rounded-lg border border-[#081F4008] bg-[#F7F8F9] px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors ${
                  isActionDisabled
                    ? "cursor-not-allowed opacity-60"
                    : "hover:bg-gray-100"
                }`}
              >
                <Pencil className="h-3.5 w-3.5 text-[#081F40B2]" />
                Edit
              </button>
              {error.reviewerFeedback ? (
                <button
                  onClick={handleEditComment}
                  disabled={isActionDisabled}
                  className={`flex h-[34px] items-center gap-2 rounded-lg border border-[#081F4008] bg-[#F7F8F9] px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors ${
                    isActionDisabled
                      ? "cursor-not-allowed opacity-60"
                      : "hover:bg-gray-100"
                  }`}
                >
                  <Pencil className="h-3.5 w-3.5 text-[#081F40B2]" />
                  Edit Comment
                </button>
              ) : (
                <button
                  onClick={() => {
                    if (!isActionDisabled) {
                      setCommentIntent("comment");
                      setIsAddingComment(true);
                    }
                  }}
                  disabled={isActionDisabled}
                  className={`flex h-[34px] items-center gap-2 rounded-lg border border-[#081F4008] bg-[#F7F8F9] px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors ${
                    isActionDisabled
                      ? "cursor-not-allowed opacity-60"
                      : "hover:bg-gray-100"
                  }`}
                >
                  <Plus className="h-3.5 w-3.5 text-[#081F40B2]" />
                  Add Comment
                </button>
              )}
              <button
                onClick={handleHoldDecision}
                disabled={isActionDisabled || selectedAction === "keep"}
                className={`flex h-[34px] items-center rounded-lg border px-3.5 text-[13px] font-medium tracking-[0.03em] transition-colors ${
                  isActionDisabled || selectedAction === "keep"
                    ? "cursor-not-allowed border-[#081F4012] bg-gray-100 text-[#081F4066] opacity-60"
                    : "border-[#081F4012] bg-white text-[#081F40CC] hover:bg-gray-50"
                }`}
                title="Keep error (requires reply)"
              >
                Keep error
              </button>
              <button
                onClick={handleAdoptTranslator}
                disabled={isActionDisabled || selectedAction === "remove"}
                className={`flex h-[34px] items-center rounded-lg px-3.5 text-[13px] font-medium tracking-[0.03em] transition-colors ${
                  isActionDisabled || selectedAction === "remove"
                    ? "cursor-not-allowed bg-[#1FAA73] text-white opacity-60"
                    : "bg-[#1FAA73] text-white hover:bg-[#1d9f6a]"
                }`}
                title="Remove error (adopt translator)"
              >
                Remove error
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
