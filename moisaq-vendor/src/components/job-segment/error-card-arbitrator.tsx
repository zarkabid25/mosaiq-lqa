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

interface ErrorCardArbitratorProps extends ErrorCardProps {
  onEditSave?: (updates: {
    category?: string;
    severity?: string;
    rationale?: string;
  }) => void;
}

export function ErrorCardArbitrator({
  error,
  currentAction,
  onEdit,
  onEditSave,
  onMarkResolved,
  onIgnoreFeedback,
  onAddComment,
  categoryOptions = [],
}: ErrorCardArbitratorProps) {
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
  const [comment, setComment] = useState(error.comment ?? "");
  const [hasComment, setHasComment] = useState(Boolean(error.comment));
  const [selectedAction, setSelectedAction] = useState<
    "uphold" | "dismiss" | "revise" | null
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
    setComment(error.comment ?? "");
    setHasComment(Boolean(error.comment));
    setIsAddingComment(false);
    setIsEditingError(false);
    setCategory(
      error.category ? optionValue(error.category, error.subcategory) : ""
    );
    setSeverity(error.severity.toLowerCase());
    setRationale(error.rationale);
    // Initialize selectedAction from currentAction prop
    if (currentAction === "uphold") setSelectedAction("uphold");
    else if (currentAction === "dismiss") setSelectedAction("dismiss");
    else if (currentAction === "revise") setSelectedAction("revise");
    else setSelectedAction(null);
  }, [
    error.id,
    error.comment,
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
    setSelectedAction("revise");
    onEdit?.();
  };

  const handleCancelComment = () => {
    if (!hasComment) {
      setComment("");
    }
    setIsAddingComment(false);
  };

  const handleAddCommentInternal = () => {
    if (isActionDisabled) return;
    if (comment.trim()) {
      setHasComment(true);
      setIsAddingComment(false);
      onAddComment?.(comment.trim());
    }
  };

  const handleRemoveComment = () => {
    if (isActionDisabled) return;
    setComment("");
    setHasComment(false);
  };

  const handleUpholdReviewer = () => {
    if (isActionDisabled) return;
    setSelectedAction("uphold");
    onMarkResolved?.();
  };

  const handleUpholdTranslator = () => {
    if (isActionDisabled) return;
    setSelectedAction("dismiss");
    onIgnoreFeedback?.();
  };

  const statusLabel =
    lockedStatusLabel ??
    (selectedAction
      ? selectedAction === "uphold"
        ? "Upheld"
        : selectedAction === "dismiss"
          ? "Dismissed"
          : "Revised"
      : "Pending");
  const borderClass =
    statusLabel === "Upheld"
      ? "border-l-[#0E2B52]"
      : statusLabel === "Dismissed"
        ? "border-l-[#C53F22]"
        : statusLabel === "Revised"
          ? "border-l-[#C07800]"
          : "border-l-[#C07800]";

  return (
    <div
      className={`motion-fade-in overflow-hidden rounded-[10px] border border-l-4 border-[#081F4012] ${borderClass} bg-white shadow-[0px_1px_2px_rgba(8,31,64,0.02)]`}
    >
      {/* Header */}
      <div className="flex items-center justify-between border-b border-[#081F400A] bg-[#081F4005] px-4 py-3">
        <div className="flex items-center gap-2">
          <span className="text-[13px] font-semibold tracking-tight text-[#081F40]">
            Error {error.id}
          </span>
        </div>
        <ErrorStatusBadge label={statusLabel} />
      </div>

      {/* Content */}
      <div className="flex flex-col gap-5 p-4">
        {/* Category and Severity Row */}
        <div className="flex items-start gap-4">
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

        {/* Rationale */}
        <div className="flex flex-col gap-1.5">
          <label className="px-0.5 text-[12px] font-medium text-[#081F40B2]">
            Rationale
          </label>
          {isEditingError ? (
            <Textarea
              value={rationale}
              onChange={(event) => setRationale(event.target.value)}
              className="min-h-[80px] rounded-lg border-[#081F4012] bg-white px-3 py-2.5 text-[13px] leading-[20px] text-[#081F40BF]"
            />
          ) : (
            <div className="rounded-lg border border-[#081F4012] bg-[#081F4005] px-3 py-2.5 text-[13px] leading-[20px] text-[#081F40BF]">
              {error.rationale}
            </div>
          )}
        </div>

        {/* Translator Feedback */}
        {error.translatorFeedback && (
          <div className="flex gap-3">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#164E63] text-[11px] font-semibold text-white">
              TR
            </div>
            <div className="flex flex-1 flex-col gap-1.5">
              <label className="text-[12px] font-medium text-[#081F40B2]">
                Translator
              </label>
              <div className="text-[13px] leading-[20px] text-[#081F40BF]">
                {error.translatorFeedback}
              </div>
            </div>
          </div>
        )}

        {/* Reviewer Feedback */}
        {error.reviewerFeedback && (
          <div className="flex gap-3">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#164E63] text-[11px] font-semibold text-white">
              RV
            </div>
            <div className="flex flex-1 flex-col gap-1.5">
              <label className="text-[12px] font-medium text-[#081F40B2]">
                Reviewer
              </label>
              <div className="text-[13px] leading-[20px] text-[#081F40BF]">
                {error.reviewerFeedback}
              </div>
            </div>
          </div>
        )}

        {/* Comment Section */}
        {(isAddingComment || hasComment) && (
          <div className="flex flex-col gap-1.5">
            <label className="px-0.5 text-[12px] font-medium text-[#081F40B2]">
              Arbitrator Note (optional)
            </label>
            {isAddingComment ? (
              <Textarea
                value={comment}
                onChange={(event) => setComment(event.target.value)}
                placeholder="Add comment"
                className="min-h-[80px] rounded-lg border-[#081F4012] bg-white px-3 py-2.5 text-[13px] leading-[20px] text-[#081F40BF] placeholder:text-[#081F4066]"
              />
            ) : (
              <div className="rounded-lg border border-[#081F4012] bg-[#081F4005] px-3 py-2.5 text-[13px] leading-[20px] text-[#081F40BF]">
                {comment}
              </div>
            )}
          </div>
        )}

        {/* Action Buttons */}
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
                onClick={handleAddCommentInternal}
                className="flex h-[34px] items-center rounded-lg bg-[#1FAA73] px-3.5 text-[13px] font-medium tracking-[0.03em] text-white transition-colors hover:bg-[#1d9f6a]"
              >
                Add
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
                onClick={handleUpholdReviewer}
                disabled={isActionDisabled || selectedAction === "uphold"}
                className={`flex h-[34px] items-center rounded-lg px-3.5 text-[13px] font-medium tracking-[0.03em] transition-colors ${
                  isActionDisabled || selectedAction === "uphold"
                    ? "cursor-not-allowed bg-[#1FAA73] text-white opacity-60"
                    : "bg-[#1FAA73] text-white hover:bg-[#1d9f6a]"
                }`}
                title="Uphold reviewer (keep error)"
              >
                Uphold Reviewer
              </button>
              <button
                onClick={handleUpholdTranslator}
                disabled={isActionDisabled || selectedAction === "dismiss"}
                className={`flex h-[34px] items-center rounded-lg px-3.5 text-[13px] font-medium tracking-[0.03em] transition-colors ${
                  isActionDisabled || selectedAction === "dismiss"
                    ? "cursor-not-allowed bg-[#1FAA73] text-white opacity-60"
                    : "bg-[#1FAA73] text-white hover:bg-[#1d9f6a]"
                }`}
                title="Dismiss error (side with translator)"
              >
                Uphold Translator
              </button>
              <button
                onClick={handleRemoveComment}
                disabled={isActionDisabled}
                className={`flex h-[34px] items-center rounded-lg border border-[#081F4012] bg-white px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors ${
                  isActionDisabled
                    ? "cursor-not-allowed opacity-60"
                    : "hover:bg-gray-50"
                }`}
              >
                Remove Comment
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
              <button
                onClick={handleUpholdReviewer}
                disabled={isActionDisabled || selectedAction === "uphold"}
                className={`flex h-[34px] items-center rounded-lg px-3.5 text-[13px] font-medium tracking-[0.03em] transition-colors ${
                  isActionDisabled || selectedAction === "uphold"
                    ? "cursor-not-allowed bg-[#1FAA73] text-white opacity-60"
                    : "bg-[#1FAA73] text-white hover:bg-[#1d9f6a]"
                }`}
                title="Uphold reviewer (keep error)"
              >
                Uphold Reviewer
              </button>
              <button
                onClick={handleUpholdTranslator}
                disabled={isActionDisabled || selectedAction === "dismiss"}
                className={`flex h-[34px] items-center rounded-lg px-3.5 text-[13px] font-medium tracking-[0.03em] transition-colors ${
                  isActionDisabled || selectedAction === "dismiss"
                    ? "cursor-not-allowed bg-[#1FAA73] text-white opacity-60"
                    : "bg-[#1FAA73] text-white hover:bg-[#1d9f6a]"
                }`}
                title="Dismiss error (side with translator)"
              >
                Uphold Translator
              </button>
              <button
                onClick={() => {
                  if (!isActionDisabled) setIsAddingComment(true);
                }}
                disabled={isActionDisabled}
                className={`flex h-[34px] items-center gap-2 rounded-lg border border-[#081F4008] bg-transparent px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors ${
                  isActionDisabled
                    ? "cursor-not-allowed opacity-60"
                    : "hover:bg-gray-50"
                }`}
              >
                <Plus className="h-3.5 w-3.5 text-[#081F40B2]" />
                Add comment
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
