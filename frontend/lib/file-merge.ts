// Every extension the uploader accepts. The merge UI shows a checkbox for any
// of these so users can attempt to merge same-extension groups; the backend
// is the source of truth for which extensions actually merge successfully.
export const MERGE_SELECTABLE_EXTENSIONS = [
  ".xlf",
  ".xliff",
  ".mqxliff",
  ".mxliff",
  ".sdlxliff",
  ".xlsx",
  ".csv",
  ".tsv",
] as const;

// Backend-blessed v1 set (per backend README). Used only to surface a clearer
// hint inside the UNSUPPORTED_FORMAT toast — NOT to gate the UI.
export const MERGE_BACKEND_SUPPORTED_EXTENSIONS = [
  ".csv",
  ".xlsx",
  ".xliff",
  ".mqxliff",
] as const;

// Back-compat alias: existing imports use this name. Now points at the wider
// "selectable in the UI" set.
export const MERGE_SUPPORTED_EXTENSIONS = MERGE_SELECTABLE_EXTENSIONS;

export const MERGE_MAX_FILES = 100;

export function getFileExtension(name: string): string {
  if (!name) return "";
  const dot = name.lastIndexOf(".");
  return dot >= 0 ? name.slice(dot).toLowerCase() : "";
}

export function isMergeSupportedExtension(name: string): boolean {
  return (MERGE_SELECTABLE_EXTENSIONS as readonly string[]).includes(
    getFileExtension(name),
  );
}

// Headers must match in name AND order for CSV / XLSX.
export function headersMatch(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false;
  return a.every((h, i) => h === b[i]);
}

// Map backend error code (or details from a column-mismatch precheck) to a
// user-facing toast message. `fallback` is the raw error.message if any.
export function buildMergeErrorMessage(
  code: string | undefined,
  details: Record<string, any> | undefined,
  fallback: string,
): string {
  switch (code) {
    case "FILE_NOT_FOUND":
      return "One or more files are no longer available. Please refresh and try again.";
    case "MIXED_FORMATS": {
      const exts = Array.isArray(details?.extensions)
        ? details!.extensions.join(", ")
        : "";
      return exts
        ? `Files have different extensions: ${exts}.`
        : "Selected files must share the same extension.";
    }
    case "UNSUPPORTED_FORMAT": {
      const ext = details?.extension ?? "This format";
      const supported = Array.isArray(details?.supported)
        ? details!.supported
        : (MERGE_BACKEND_SUPPORTED_EXTENSIONS as readonly string[]);
      return `${ext} is not supported for merging. Supported formats: ${supported.join(", ")}.`;
    }
    case "INVALID_PARSE_STATUS":
      return "One or more files are still processing. Wait for upload to finish and try again.";
    case "COLUMN_MISMATCH": {
      const fileName = details?.file_name ?? "A file";
      const expected = Array.isArray(details?.expected_columns)
        ? details!.expected_columns.join(", ")
        : "";
      const got = Array.isArray(details?.got_columns)
        ? details!.got_columns.join(", ")
        : "";
      if (expected && got) {
        return `${fileName} has different columns. Expected [${expected}], got [${got}].`;
      }
      return `${fileName} has different columns than the other selected files.`;
    }
    case "MERGE_FAILED":
      return "Merge failed. The files may be incompatible — try a smaller subset.";
    default:
      return fallback;
  }
}
