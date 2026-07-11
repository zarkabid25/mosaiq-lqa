const XLIFF_EXTENSIONS = [".xlf", ".xliff", ".mqxliff", ".mxliff", ".sdlxliff"];
const CANONICAL_XLIFF_COLUMNS = ["Source", "Target"] as const;

type XliffUploadMappingOptions = {
  fileName?: string | null;
  responseHeaders?: any;
  availableColumns?: string[];
  sheets?: string[];
};

type XliffUploadMapping = {
  columns: string[];
  sheets: string[];
  sourceColumn: string;
  targetColumn: string;
};

function normalizeColumnName(value: string) {
  return value.trim().toLowerCase().replace(/[\s_-]+/g, "");
}

function findBestColumn(columns: string[], candidates: string[]) {
  const normalizedCandidates = candidates.map(normalizeColumnName);

  return (
    columns.find((column) =>
      normalizedCandidates.includes(normalizeColumnName(column)),
    ) ||
    columns.find((column) => {
      const normalizedColumn = normalizeColumnName(column);
      return normalizedCandidates.some(
        (candidate) =>
          normalizedColumn === candidate || normalizedColumn.includes(candidate),
      );
    }) ||
    ""
  );
}

function extractColumnsFromSheets(sheets: unknown) {
  if (!sheets || typeof sheets !== "object" || Array.isArray(sheets)) {
    return { columns: [] as string[], sheetNames: [] as string[] };
  }

  const entries = Object.entries(sheets as Record<string, unknown>).filter(
    ([, value]) => Array.isArray(value),
  ) as Array<[string, string[]]>;

  if (entries.length === 0) {
    return { columns: [] as string[], sheetNames: [] as string[] };
  }

  const preferredEntry =
    entries.find(([key]) => normalizeColumnName(key) === "translation") ||
    entries.find(([, value]) => {
      const source = findBestColumn(value, ["source", "src"]);
      const target = findBestColumn(value, ["target", "trg"]);
      return Boolean(source && target);
    }) ||
    entries[0];

  return {
    columns: preferredEntry?.[1] || [],
    sheetNames: preferredEntry ? [preferredEntry[0]] : [],
  };
}

export function isXliffFileName(fileName?: string | null) {
  if (!fileName) return false;
  const lowerName = fileName.toLowerCase();
  return XLIFF_EXTENSIONS.some((ext) => lowerName.endsWith(ext));
}

export function getXliffUploadMapping({
  fileName,
  responseHeaders,
  sheets = [],
}: XliffUploadMappingOptions): XliffUploadMapping | null {
  const responseFileType =
    typeof responseHeaders?.file_type === "string"
      ? responseHeaders.file_type.toLowerCase()
      : "";

  const isXliff =
    responseFileType === "xliff" ||
    Boolean(responseHeaders?.xliff_type) ||
    isXliffFileName(fileName);

  if (!isXliff) {
    return null;
  }

  const extracted = extractColumnsFromSheets(responseHeaders?.sheets);
  const normalizedSheets = extracted.sheetNames.length > 0 ? extracted.sheetNames : sheets;

  return {
    columns: [...CANONICAL_XLIFF_COLUMNS],
    sheets: normalizedSheets,
    sourceColumn: CANONICAL_XLIFF_COLUMNS[0],
    targetColumn: CANONICAL_XLIFF_COLUMNS[1],
  };
}
