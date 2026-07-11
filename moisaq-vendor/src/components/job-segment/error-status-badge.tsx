"use client";

/**
 * Error status badge displayed inside error cards.
 * Matches Figma Stage Viewer - Vendor Portal:
 * - Rejected: node-id=488-4570
 * - Accepted: node-id=488-4435
 * - Edited: node-id=488-4705
 *
 * Pill-shaped badge with border, matching the design.
 */
export type ErrorStatusLabel =
  | "Accepted"
  | "Rejected"
  | "Edited"
  | "Agreed"
  | "Disagreed"
  | "Removed"
  | "Kept"
  | "Modified"
  | "Upheld"
  | "Dismissed"
  | "Revised"
  | "Added"
  | "Pending";

const BADGE_STYLES: Record<
  "rejected" | "accepted" | "edited" | "pending",
  string
> = {
  rejected:
    "rounded-full border border-[#E8C4C4] bg-[#FEF3F3] px-2.5 py-1 text-[11px] font-semibold text-[#C53030]",
  accepted:
    "rounded-full border border-[#C8EDE0] bg-[#E8F7F0] px-2.5 py-1 text-[11px] font-semibold text-[#1FAA73]",
  edited:
    "rounded-full border border-[#E0A830] bg-[#FFF8F0] px-2.5 py-1 text-[11px] font-semibold text-[#B7791F]",
  pending:
    "rounded-full border border-[#E5C07B] bg-[#FFF4E5] px-2.5 py-1 text-[11px] font-semibold text-[#8A5A00]",
};

function labelToVariant(
  label: ErrorStatusLabel
): "rejected" | "accepted" | "edited" | "pending" {
  if (
    ["Rejected", "Disagreed", "Dismissed", "Kept"].includes(label)
  )
    return "rejected";
  if (
    ["Accepted", "Agreed", "Upheld", "Removed", "Added"].includes(label)
  )
    return "accepted";
  if (["Edited", "Modified", "Revised"].includes(label)) return "edited";
  return "pending";
}

export interface ErrorStatusBadgeProps {
  label: ErrorStatusLabel;
  title?: string;
}

export function ErrorStatusBadge({ label, title }: ErrorStatusBadgeProps) {
  const variant = labelToVariant(label);
  const className = BADGE_STYLES[variant];
  return (
    <span className={className} title={title ?? `Status: ${label}`}>
      {label}
    </span>
  );
}
