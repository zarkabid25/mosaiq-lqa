import { useState, useCallback } from "react";
import { toast } from "@/lib/toast";
import {
  updateTermBaseRow,
  deleteTermBaseDataWithMeta,
} from "@/services/termBaseService";
import { apiRequest } from "@/services/api";

export function useTermBaseRows(editTermBaseId: number | null | undefined) {
  const [termBaseRows, setTermBaseRows] = useState<any[]>([]);
  const [loadingTermBaseRows, setLoadingTermBaseRows] = useState(false);
  const [termBaseRowsError, setTermBaseRowsError] = useState<string | null>(null);
  
  // Pagination state for infinite scroll
  const [currentPage, setCurrentPage] = useState(1);
  const [hasMore, setHasMore] = useState(true);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [pageSize] = useState(10);

  // Per-row edit/delete state
  const [editingRowId, setEditingRowId] = useState<number | string | null>(null);
  const [editedSource, setEditedSource] = useState<string>("");
  const [editedTarget, setEditedTarget] = useState<string>("");
  const [savingRowId, setSavingRowId] = useState<number | string | null>(null);
  const [deletingRowId, setDeletingRowId] = useState<number | string | null>(null);
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [rowPendingDelete, setRowPendingDelete] = useState<any | null>(null);

  // Load term base data when editing (initial load or load more)
  const loadTermBaseData = async (page: number = 1, append: boolean = false) => {
    if (!editTermBaseId) return;

    if (page === 1 && !append) {
      setLoadingTermBaseRows(true);
      setTermBaseRowsError(null);
      setTermBaseRows([]);
    } else {
      setIsLoadingMore(true);
    }

    try {
      const params = {
        page: page,
        page_size: pageSize,
      };
      
      const rawResponse = await apiRequest(
        `/term-base/${editTermBaseId}/data/?page=${page}&page_size=${pageSize}`,
        "GET"
      ) as any;

      // Extract data and pagination info
      let rows: any[] = [];
      let hasNext = false;

      // Handle different response shapes
      if (rawResponse?.data) {
        if (Array.isArray(rawResponse.data)) {
          rows = rawResponse.data;
        } else if (Array.isArray(rawResponse.data.results)) {
          rows = rawResponse.data.results;
          hasNext = rawResponse.data.next !== null || false;
        } else if (Array.isArray((rawResponse.data as any).items)) {
          rows = (rawResponse.data as any).items;
        }
      } else if (Array.isArray(rawResponse?.results)) {
        rows = rawResponse.results;
        hasNext = rawResponse.next !== null || false;
      } else if (Array.isArray(rawResponse)) {
        rows = rawResponse;
      }

      // Map to TermBaseRow format
      const mappedRows = rows.map((item: any) => {
        const id = typeof item.id === "number" ? item.id : parseInt(item.id, 10);
        const source = item.source ?? item.src ?? item.source_text ?? item.term ?? "";
        const target = item.target ?? item.trg ?? item.target_text ?? item.translation ?? "";
        return { id, source: String(source), target: String(target) };
      });

      if (append) {
        setTermBaseRows((prev) => [...prev, ...mappedRows]);
      } else {
        setTermBaseRows(mappedRows);
      }

      setHasMore(hasNext || mappedRows.length === pageSize);
      setCurrentPage(page);
    } catch (err: any) {
      console.error("Failed to load term base data", err);
      setTermBaseRowsError(err?.message || "Failed to load data");
    } finally {
      setLoadingTermBaseRows(false);
      setIsLoadingMore(false);
    }
  };

  // Load more data (for infinite scroll)
  const loadMoreData = useCallback(() => {
    if (!isLoadingMore && hasMore && !loadingTermBaseRows && editTermBaseId) {
      loadTermBaseData(currentPage + 1, true);
    }
  }, [currentPage, hasMore, isLoadingMore, loadingTermBaseRows, editTermBaseId, pageSize]);

  // Create a new term-base data row on the server
  const createTermBaseRow = async (termBaseId: number, payload: Partial<{ source: string; target: string }>) => {
    try {
      const requestPayload = {
        source_term: payload.source ?? "",
        target_term: payload.target ?? "",
      };

      const res = await apiRequest(`/term-base/${termBaseId}/data/add/`, "POST", requestPayload);
      const anyRes: any = (res as any)?.data ?? res;
      const result = Array.isArray(anyRes) ? anyRes[0] : anyRes;

      const id = result?.id ?? result?.index ?? result?.pk;
      const source = result?.source ?? result?.source_term ?? result?.src ?? requestPayload.source_term;
      const target = result?.target ?? result?.target_term ?? result?.trg ?? requestPayload.target_term;

      if (typeof id === "number") {
        return { id, source: String(source), target: String(target) };
      }
      return null;
    } catch (err) {
      throw err;
    }
  };

  const handleRequestDelete = (row: any) => {
    setRowPendingDelete(row);
    setDeleteDialogOpen(true);
  };

  const handleConfirmDelete = async () => {
    if (!rowPendingDelete || !editTermBaseId) return;
    const termBaseId = Number(editTermBaseId);

    setDeletingRowId(rowPendingDelete.id);
    try {
      if (typeof rowPendingDelete.id === "string" && rowPendingDelete.id.startsWith("new-")) {
        setTermBaseRows((prev) => prev.filter((r) => r.id !== rowPendingDelete.id));
        toast.success("Row removed");
      } else {
        const meta = await deleteTermBaseDataWithMeta(termBaseId, rowPendingDelete.id);
        if (meta.ok) {
          setTermBaseRows((prev) => prev.filter((r) => r.id !== rowPendingDelete.id));
          const msg = meta.message || "Row deleted";
          toast.success(msg);
        } else {
          throw new Error(meta.message || "Delete failed");
        }
      }
    } catch (err: any) {
      console.error("Delete row failed", err);
      toast.error(err?.message || "Failed to delete row");
    } finally {
      setDeletingRowId(null);
      setRowPendingDelete(null);
      setDeleteDialogOpen(false);
    }
  };

  const handleSaveRow = async (row: any) => {
    if (!editTermBaseId) return;
    const termBaseId = Number(editTermBaseId);

    setSavingRowId(row.id);
    try {
      // If this is a temporary new row (id starts with 'new-')
      if (typeof row.id === "string" && String(row.id).startsWith("new-")) {
        const created = await createTermBaseRow(termBaseId, {
          source: editedSource,
          target: editedTarget,
        });
        if (created) {
          setTermBaseRows((prev) => prev.map((r) => (r.id === row.id ? created : r)));
          toast.success("Row created");
        } else {
          throw new Error("Create failed");
        }
      } else {
        const res = await updateTermBaseRow(termBaseId, row.id, {
          source: editedSource,
          target: editedTarget,
        });
        if (typeof res === "object") {
          setTermBaseRows((prev) => prev.map((r) => (r.id === row.id ? res : r)));
        } else if (res === true) {
          setTermBaseRows((prev) => prev.map((r) =>
            r.id === row.id ? {
              ...r,
              source: editedSource,
              target: editedTarget,
            } : r
          ));
        } else {
          throw new Error("Update failed");
        }
        toast.success("Row updated");
      }
      setEditingRowId(null);
    } catch (err: any) {
      console.error("Save row failed", err);
      const errorMessage = err?.message || err?.error || "Failed to save row";
      // Check if it's a database integrity error and show user-friendly message
      const isIntegrityError =
        errorMessage.toLowerCase().includes("database integrity") ||
        errorMessage.toLowerCase().includes("integrity error") ||
        errorMessage.toLowerCase().includes("duplicate") ||
        errorMessage.toLowerCase().includes("already exists");

      toast.error(
        isIntegrityError
          ? "Same value for source and target already exists"
          : errorMessage
      );
    } finally {
      setSavingRowId(null);
    }
  };

  const handleCancelEdit = (row: any) => {
    // If this is a temporary new row, remove it from the list
    if (typeof row.id === "string" && String(row.id).startsWith("new-")) {
      setTermBaseRows((prev) => prev.filter((r) => r.id !== row.id));
    }
    setEditingRowId(null);
  };

  const handleStartEdit = (row: any) => {
    setEditingRowId(row.id);
    setEditedSource(row.source || "");
    setEditedTarget(row.target || "");
  };

  const handleAddNewRow = () => {
    if (!editTermBaseId) return;
    const tempId = `new-${Date.now()}`;
    const newRow = { id: tempId, source: "", target: "" };
    setTermBaseRows((prev) => [newRow, ...prev]);
    setEditingRowId(tempId);
    setEditedSource("");
    setEditedTarget("");
  };

  const reset = () => {
    setTermBaseRows([]);
    setLoadingTermBaseRows(false);
    setTermBaseRowsError(null);
    setEditingRowId(null);
    setEditedSource("");
    setEditedTarget("");
    setSavingRowId(null);
    setDeletingRowId(null);
    setDeleteDialogOpen(false);
    setRowPendingDelete(null);
    setCurrentPage(1);
    setHasMore(true);
    setIsLoadingMore(false);
  };

  return {
    termBaseRows,
    setTermBaseRows,
    loadingTermBaseRows,
    termBaseRowsError,
    editingRowId,
    editedSource,
    setEditedSource,
    editedTarget,
    setEditedTarget,
    savingRowId,
    deletingRowId,
    deleteDialogOpen,
    setDeleteDialogOpen,
    rowPendingDelete,
    loadTermBaseData,
    loadMoreData,
    hasMore,
    isLoadingMore,
    handleRequestDelete,
    handleConfirmDelete,
    handleSaveRow,
    handleCancelEdit,
    handleStartEdit,
    handleAddNewRow,
    reset,
  };
}

