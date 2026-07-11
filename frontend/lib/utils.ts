import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"
import { marked } from "marked"

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

// Date utilities
export interface FormatTimestampOptions {
  locale?: string;
  options?: Intl.DateTimeFormatOptions;
}

export function formatTimestamp(timestamp: string | number | Date | null | undefined, opts?: FormatTimestampOptions): string {
  if (!timestamp) return '';

  try {
    const date = new Date(timestamp);
    return date
      .toLocaleString(opts?.locale ?? 'en-US', opts?.options ?? {
        month: 'short',  // Jul
        day: 'numeric',  // 7
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      })
      .replace(',', '');
  } catch (error) {
    console.error('Invalid date:', timestamp);
    return '';
  }
}

export function formatDisplayDate(timestamp: string | number | Date | null | undefined): string {
  if (!timestamp) return "";

  try {
    const date = new Date(timestamp);

    return date.toLocaleDateString("en-US", {
      year: "numeric",
      month: "short",
      day: "numeric",
    });
  } catch (error) {
    console.error("Invalid date:", timestamp);
    return "";
  }
}

// Markdown utilities
/**
 * Parses markdown text to HTML
 * @param plainText - The markdown text to parse
 * @param options - Optional parsing options
 * @returns The parsed HTML string, or the original text if parsing fails
 */
export function parseMarkdown(
  plainText: string,
  options: {
    breaks?: boolean;
    gfm?: boolean;
  } = {}
): string {
  try {
    return marked.parse(plainText, {
      breaks: options.breaks ?? false,
      gfm: options.gfm ?? true,
    }) as string;
  } catch (error) {
    console.error("Markdown parsing error:", error);
    return plainText;
  }
}

/**
 * Preview renderer function for EasyMDE/SimpleMDE
 * This function can be used directly as the previewRender option
 * @param plainText - The markdown text to render
 * @returns The parsed HTML string
 */
export function previewMarkdownRenderer(plainText: string): string {
  return parseMarkdown(plainText, { breaks: false, gfm: true });
}

