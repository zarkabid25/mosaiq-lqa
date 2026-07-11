import { useState, useMemo, useEffect } from "react";

type UseRowPaginationProps = {
  rows: any[];
  searchField?: "both" | "source" | "target";
};

export function useRowPagination({ rows, searchField: initialSearchField = "both" }: UseRowPaginationProps) {
  const [searchText, setSearchText] = useState("");
  const [searchField, setSearchField] = useState<"both" | "source" | "target">(initialSearchField);
  const [pageSize, setPageSize] = useState<number>(10);
  const [currentPage, setCurrentPage] = useState<number>(1);

  // Computed values for term base rows
  const filteredRows = useMemo(() => {
    const q = String(searchText || "").trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((r) => {
      const src = String(r.source || "").toLowerCase();
      const trg = String(r.target || "").toLowerCase();
      if (searchField === "source") return src.includes(q);
      if (searchField === "target") return trg.includes(q);
      return src.includes(q) || trg.includes(q);
    });
  }, [rows, searchText, searchField]);

  const totalPages = Math.max(1, Math.ceil(filteredRows.length / pageSize));

  // Reset/clamp page when filters or pageSize change
  useEffect(() => {
    setCurrentPage(1);
  }, [searchText, searchField, pageSize]);

  useEffect(() => {
    if (currentPage > totalPages) setCurrentPage(totalPages);
  }, [currentPage, totalPages]);

  const pageRows = useMemo(() => {
    const start = (currentPage - 1) * pageSize;
    return filteredRows.slice(start, start + pageSize);
  }, [filteredRows, currentPage, pageSize]);

  // Compute visible range for footer summary
  const startRow = filteredRows.length === 0 ? 0 : (currentPage - 1) * pageSize + 1;
  const endRow = filteredRows.length === 0 ? 0 : startRow + pageRows.length - 1;

  const hasUnsavedRow = useMemo(() =>
    rows.some((row) => typeof row.id === "string" && row.id.startsWith("new-")),
    [rows]
  );

  const reset = () => {
    setSearchText("");
    setCurrentPage(1);
  };

  return {
    searchText,
    setSearchText,
    searchField,
    setSearchField,
    pageSize,
    setPageSize,
    currentPage,
    setCurrentPage,
    filteredRows,
    pageRows,
    totalPages,
    startRow,
    endRow,
    hasUnsavedRow,
    reset,
  };
}

