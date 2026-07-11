export type SegmentSelectionMode = "row_range" | "percentage" | "word_count";

export interface SegmentFilterInput {
  qaEnabled: boolean;
  segmentSelectionMode: SegmentSelectionMode;
  totalSegments: number;
  totalWords: number;
  lowerSegmentRange?: string | number;
  upperSegmentRange?: string | number;
  percentageValue?: string | number;
  numberOfWordsValue?: string | number;
}

export interface SegmentFilterResult {
  valid: boolean;
  initialRowNumber: number | undefined;
  finalRowNumber: number | undefined;
  percentage: number | undefined;
  numberOfWords: number | undefined;
}

export function parseSegmentRangeValue(value: string | number | undefined) {
  if (value === undefined || value === null) return undefined;
  const raw = String(value).trim();
  if (!raw) return undefined;
  if (!/^\d+$/.test(raw)) return null;
  const parsed = Number(raw);
  return Number.isInteger(parsed) && parsed >= 1 ? parsed : null;
}

export function parsePercentageValue(value: string | number | undefined) {
  if (value === undefined || value === null) return undefined;
  const raw = String(value).trim();
  if (!raw) return undefined;
  const parsed = Number(raw);
  return Number.isFinite(parsed) ? parsed : null;
}

const INVALID: SegmentFilterResult = {
  valid: false,
  initialRowNumber: undefined,
  finalRowNumber: undefined,
  percentage: undefined,
  numberOfWords: undefined,
};

export function getSegmentFilterValidation(input: SegmentFilterInput): SegmentFilterResult {
  const {
    qaEnabled,
    segmentSelectionMode,
    totalSegments,
    totalWords,
    lowerSegmentRange,
    upperSegmentRange,
    percentageValue,
    numberOfWordsValue,
  } = input;

  if (qaEnabled || !totalSegments || totalSegments <= 0) {
    return {
      valid: true,
      initialRowNumber: undefined,
      finalRowNumber: undefined,
      percentage: undefined,
      numberOfWords: undefined,
    };
  }

  if (segmentSelectionMode === "row_range") {
    const lower = parseSegmentRangeValue(lowerSegmentRange);
    const upper = parseSegmentRangeValue(upperSegmentRange);

    if (lower === null || upper === null) return INVALID;
    if (lower === undefined && upper === undefined) return INVALID;
    if (lower !== undefined && lower > totalSegments) return INVALID;
    if (upper !== undefined && upper > totalSegments) return INVALID;
    if (lower !== undefined && upper === undefined) return INVALID;
    if (lower !== undefined && upper !== undefined && lower > upper) return INVALID;

    return {
      valid: true,
      initialRowNumber: lower ?? (upper !== undefined ? 1 : undefined),
      finalRowNumber: upper,
      percentage: undefined,
      numberOfWords: undefined,
    };
  }

  if (segmentSelectionMode === "percentage") {
    const percentage = parsePercentageValue(percentageValue);
    if (percentage === null || percentage === undefined) return INVALID;
    if (percentage < 0.1 || percentage > 100) return INVALID;
    return {
      valid: true,
      initialRowNumber: undefined,
      finalRowNumber: undefined,
      percentage,
      numberOfWords: undefined,
    };
  }

  const numberOfWords = parseSegmentRangeValue(numberOfWordsValue);
  if (numberOfWords === null || numberOfWords === undefined) return INVALID;
  if (totalWords && numberOfWords > totalWords) return INVALID;
  return {
    valid: true,
    initialRowNumber: undefined,
    finalRowNumber: undefined,
    percentage: undefined,
    numberOfWords,
  };
}
