export type HeadersBySheet = Record<string, string[]>

const COLUMN_MAPPING_EXTENSIONS = [".csv", ".xlsx"] as const

export function shouldShowColumnMappingFields(fileName?: string | null) {
  if (!fileName) {
    return false
  }

  const normalizedFileName = fileName.toLowerCase()
  return COLUMN_MAPPING_EXTENSIONS.some((ext) => normalizedFileName.endsWith(ext))
}

export function getUniqueStrings(values: string[] = []) {
  const seen = new Set<string>()

  return values.filter((value) => {
    if (seen.has(value)) {
      return false
    }

    seen.add(value)
    return true
  })
}

function normalizeValue(value: string) {
  return value.trim().toLowerCase().replace(/[\s_-]+/g, "")
}

function findBestColumn(columns: string[], candidates: string[]) {
  const normalizedCandidates = candidates.map(normalizeValue)

  return (
    columns.find((column) =>
      normalizedCandidates.includes(normalizeValue(column)),
    ) ||
    columns.find((column) => {
      const normalizedColumn = normalizeValue(column)
      return normalizedCandidates.some(
        (candidate) =>
          normalizedColumn === candidate || normalizedColumn.includes(candidate),
      )
    }) ||
    ""
  )
}

export function extractHeadersBySheet(
  sheets: unknown,
): HeadersBySheet {
  if (!sheets || typeof sheets !== "object" || Array.isArray(sheets)) {
    return {}
  }

  const entries: Array<[string, string[]]> = []
  for (const [sheetName, value] of Object.entries(sheets as Record<string, unknown>)) {
    const columns = extractColumnsFromSheetValue(value)
    if (columns) {
      entries.push([sheetName, getUniqueStrings(columns)])
    }
  }
  return Object.fromEntries(entries) as HeadersBySheet
}

function extractColumnsFromSheetValue(value: unknown): string[] | null {
  if (Array.isArray(value)) {
    return value.filter((v): v is string => typeof v === "string")
  }
  if (value && typeof value === "object") {
    const candidate =
      (value as Record<string, unknown>).columns ??
      (value as Record<string, unknown>).headers ??
      (value as Record<string, unknown>).header_row ??
      (value as Record<string, unknown>).headerRow
    if (Array.isArray(candidate)) {
      return candidate.filter((v): v is string => typeof v === "string")
    }
  }
  return null
}

export function getDefaultSheetSelection(headersBySheet: HeadersBySheet, sheets?: string[]) {
  const sheetNames = Array.isArray(sheets) && sheets.length > 0
    ? sheets
    : Object.keys(headersBySheet)

  return {
    sheetNames,
    selectedSheet: sheetNames[0],
  }
}

export function getHeadersForSheet(
  headersBySheet: HeadersBySheet,
  selectedSheet?: string,
  fallbackHeaders: string[] = [],
) {
  if (selectedSheet && Array.isArray(headersBySheet[selectedSheet])) {
    return getUniqueStrings(headersBySheet[selectedSheet])
  }

  return getUniqueStrings(fallbackHeaders)
}

export function extractHeadersFromUploadResponse(responseHeaders: any): string[] {
  const headerCandidates = [
    responseHeaders,
    responseHeaders?.headers,
    responseHeaders?.columns,
    responseHeaders?.header_row,
    responseHeaders?.headerRow,
  ]

  for (const candidate of headerCandidates) {
    if (Array.isArray(candidate)) {
      return getUniqueStrings(
        candidate.filter((value): value is string => typeof value === "string"),
      )
    }
  }

  return []
}

export function getSuggestedSourceColumn(headers: string[]) {
  return findBestColumn(headers, [
    "source",
    "src",
    "source text",
    "sourcetext",
    "original",
    "source_text",
  ])
}

export function getSuggestedTargetColumn(headers: string[]) {
  return findBestColumn(headers, [
    "target",
    "trg",
    "target text",
    "targettext",
    "translation",
    "edited target",
    "edited_target",
  ])
}
