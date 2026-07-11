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

interface ErrorCardTranslatorProps extends ErrorCardProps {
  onEditSave?: (updates: {
    category?: string;
    severity?: string;
    rationale?: string;
  }) => void;
  isEdited?: boolean;
}

export function ErrorCardTranslator({
  error,
  currentAction,
  onAgree,
  onDisagree,
  onAddComment,
  onEditSave,
  isEdited,
  categoryOptions = [],
}: ErrorCardTranslatorProps) {
  const options = useMemo(
    () =>
      withSelected(categoryOptions, {
        category: error.category,
        subcategory: error.subcategory,
      }),
    [categoryOptions, error.category, error.subcategory]
  );
  const [isAddingComment, setIsAddingComment] = useState(false);
  const [isEditing, setIsEditing] = useState(false);
  const [comment, setComment] = useState(error.comment || "");
  const [commentIntent, setCommentIntent] = useState<"comment" | "disagree">(
    "comment"
  );
  const [selectedAction, setSelectedAction] = useState<
    "agree" | "disagree" | null
  >(null);

  const [category, setCategory] = useState(() =>
    error.category ? optionValue(error.category, error.subcategory) : ""
  );
  const [severity, setSeverity] = useState(error.severity.toLowerCase());
  const [rationale, setRationale] = useState(error.rationale);

  // Reset state when error changes (e.g., navigating to a new segment)
  useEffect(() => {
    setComment(error.comment || "");
    setIsAddingComment(false);
    setIsEditing(false);
    setCommentIntent("comment");
    setCategory(
      error.category ? optionValue(error.category, error.subcategory) : ""
    );
    setSeverity(error.severity.toLowerCase());
    setRationale(error.rationale);
    // Initialize selectedAction from currentAction prop
    if (currentAction === "agree") {
      setSelectedAction("agree");
    } else if (currentAction === "disagree") {
      setSelectedAction("disagree");
    } else {
      setSelectedAction(null);
    }
  }, [error.id, error.comment, error.category, error.subcategory, error.severity, error.rationale, currentAction]);

  const handleCancelComment = () => {
    setComment(error.comment || "");
    setIsAddingComment(false);
    setCommentIntent("comment");
  };

  const handleAddComment = () => {
    if (error.isRejectedForTranslator) return;
    const trimmed = comment.trim();
    if (!trimmed) {
      return;
    }
    // If the comment was prompted by a disagree click, send the action
    // alongside the comment in a single callback. Firing onAddComment and
    // onDisagree separately races: each one triggers its own submit and
    // the second submit reads stale React state for the value the first
    // one just set.
    if (commentIntent === "disagree") {
      setSelectedAction("disagree");
      onAddComment?.(trimmed, "disagree");
    } else {
      onAddComment?.(trimmed);
    }
    setComment(trimmed);
    setIsAddingComment(false);
    setCommentIntent("comment");
  };

  const handleDisagree = () => {
    if (error.isRejectedForTranslator) return;
    // Require a comment before disagreeing
    if (!comment.trim()) {
      setCommentIntent("disagree");
      setIsAddingComment(true);
      return;
    }
    setSelectedAction("disagree");
    if (onDisagree) {
      onDisagree();
    }
  };

  const handleAgree = () => {
    if (error.isRejectedForTranslator) return;
    setSelectedAction("agree");
    if (onAgree) {
      onAgree();
    }
  };

  const getCurrentCategoryLabel = () =>
    categoryLabelFromValue(options, category, {
      category: error.category,
      subcategory: error.subcategory,
    });

  const getCategoryFromValue = (value: string) =>
    categoryFromValue(options, value);

  const handleCancelEdit = () => {
    setCategory(
      error.category ? optionValue(error.category, error.subcategory) : ""
    );
    setSeverity(error.severity.toLowerCase());
    setRationale(error.rationale);
    setIsEditing(false);
  };

  const handleSaveEdit = () => {
    if (error.isRejectedForTranslator) return;
    if (onEditSave) {
      const { category: cat, subcategory: subcat } =
        getCategoryFromValue(category);
      onEditSave({
        category: cat && subcat ? `${cat}/${subcat}` : undefined,
        severity: severity.charAt(0).toUpperCase() + severity.slice(1),
        rationale,
      });
    }
    setIsEditing(false);
  };

  const isActionDisabled = error.isRejectedForTranslator === true;
  const statusLabel =
    isActionDisabled
      ? "Rejected"
      : selectedAction === "agree"
      ? "Agreed"
      : selectedAction === "disagree"
        ? "Disagreed"
        : isEdited
          ? "Edited"
          : "Pending";
  const borderClass =
    statusLabel === "Agreed"
      ? "border-l-[#1FAA73]"
      : statusLabel === "Disagreed" || statusLabel === "Rejected"
        ? "border-l-[#C53F22]"
        : statusLabel === "Edited"
          ? "border-l-[#98A2B3]"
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
            {isEditing ? (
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
            {isEditing ? (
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
          {isEditing ? (
            <Textarea
              value={rationale}
              onChange={(e) => setRationale(e.target.value)}
              className="min-h-[80px] rounded-lg border-[#081F4012] px-3 py-2.5 text-[13px] leading-[20px] text-[#081F40BF]"
            />
          ) : (
            <div className="rounded-lg border border-[#081F4012] bg-[#081F4005] px-3 py-2.5 text-[13px] leading-[20px] text-[#081F40BF]">
              {error.rationale}
            </div>
          )}
        </div>

        {(isAddingComment || comment) && !isEditing && (
          <div className="flex flex-col gap-1.5">
            <label className="px-0.5 text-[12px] font-medium text-[#081F40B2]">
              Comment
            </label>
            {isAddingComment ? (
              <Textarea
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                placeholder="Add comment to disagree"
                className="min-h-[80px] rounded-lg border-[#081F4012] bg-white px-3 py-2.5 text-[13px] leading-[20px] text-[#081F40BF] placeholder:text-[#081F4066]"
              />
            ) : (
              <div className="rounded-lg border border-[#081F4012] bg-[#081F4005] px-3 py-2.5 text-[13px] leading-[20px] text-[#081F40BF]">
                {comment}
              </div>
            )}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3 pt-1">
          {isEditing ? (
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
                Add
              </button>
            </>
          ) : comment && selectedAction ? (
            <>
              <button
                onClick={() => {
                  if (!isActionDisabled) setIsEditing(true);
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
                onClick={handleDisagree}
                disabled={isActionDisabled || selectedAction === "disagree"}
                className={`flex h-[34px] items-center rounded-lg border px-3.5 text-[13px] font-medium tracking-[0.03em] transition-colors ${
                  isActionDisabled || selectedAction === "disagree"
                    ? "cursor-not-allowed border-[#FF383C0F] bg-[#FF383C0F] text-[#C53F22] opacity-60"
                    : "border-[#FF383C0F] bg-[#FF383C0F] text-[#C53F22] hover:bg-red-100"
                }`}
              >
                Disagree
              </button>
              <button
                onClick={handleAgree}
                disabled={isActionDisabled || selectedAction === "agree"}
                className={`flex h-[34px] items-center rounded-lg px-3.5 text-[13px] font-medium tracking-[0.03em] transition-colors ${
                  isActionDisabled || selectedAction === "agree"
                    ? "cursor-not-allowed bg-[#1FAA73] text-white opacity-60"
                    : "bg-[#1FAA73] text-white hover:bg-[#1d9f6a]"
                }`}
              >
                Agree
              </button>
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
                <Pencil className="h-3.5 w-3.5 text-[#081F40B2]" />
                Edit comment
              </button>
            </>
          ) : (
            <>
              <button
                onClick={() => {
                  if (!isActionDisabled) setIsEditing(true);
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
                onClick={handleDisagree}
                disabled={isActionDisabled || selectedAction === "disagree"}
                className={`flex h-[34px] items-center rounded-lg border px-3.5 text-[13px] font-medium tracking-[0.03em] transition-colors ${
                  isActionDisabled || selectedAction === "disagree"
                    ? "cursor-not-allowed border-[#FF383C0F] bg-[#FF383C0F] text-[#C53F22] opacity-60"
                    : "border-[#FF383C0F] bg-[#FF383C0F] text-[#C53F22] hover:bg-red-100"
                }`}
              >
                Disagree
              </button>
              <button
                onClick={handleAgree}
                disabled={isActionDisabled || selectedAction === "agree"}
                className={`flex h-[34px] items-center rounded-lg px-3.5 text-[13px] font-medium tracking-[0.03em] transition-colors ${
                  isActionDisabled || selectedAction === "agree"
                    ? "cursor-not-allowed bg-[#1FAA73] text-white opacity-60"
                    : "bg-[#1FAA73] text-white hover:bg-[#1d9f6a]"
                }`}
              >
                Agree
              </button>
              <button
                onClick={() => {
                  if (!isActionDisabled) {
                    setCommentIntent("comment");
                    setIsAddingComment(true);
                  }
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
