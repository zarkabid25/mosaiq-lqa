import type { FileTab, FileUploadMeta, MultiFileJobState, TabFormData } from "./types";
import { makeEmptyTabFormData, makeTabId } from "./types";

export type Action =
  | { type: "ADD_TAB"; file: File; tabId?: string; makeActive?: boolean }
  | { type: "SET_UPLOAD_PROGRESS"; tabId: string; progress: number }
  | { type: "SET_UPLOAD_SUCCESS"; tabId: string; fileUpload: FileUploadMeta; autoColumns: { source: string; target: string } }
  | { type: "SET_UPLOAD_ERROR"; tabId: string; error: string }
  | { type: "RESET_UPLOAD_FOR_RETRY"; tabId: string }
  | { type: "LINK_DRAFT_ID"; tabId: string; draftId: number }
  | { type: "SET_DRAFT_ERROR"; tabId: string; error?: string }
  | { type: "UPDATE_FORM"; tabId: string; patch: Partial<TabFormData> }
  | { type: "UPDATE_NESTED"; tabId: string; key: keyof TabFormData; value: unknown }
  | { type: "BROADCAST_FORM"; patch: Partial<TabFormData>; sourceTabId?: string }
  | { type: "BROADCAST_NESTED"; key: keyof TabFormData; value: unknown; sourceTabId?: string }
  | { type: "REMOVE_TAB"; tabId: string }
  | { type: "SET_ACTIVE"; tabId: string | null }
  | { type: "SET_APPLY_TO_ALL"; applyToAll: boolean }
  | { type: "BUMP_REQUEST_SEQ"; tabId: string }
  | { type: "MARK_SAVED"; tabId: string; seq: number }
  | { type: "MARK_COMPLETED"; tabId: string; jobId: number }
  | { type: "SET_ABORT"; tabId: string; controller?: AbortController }
  | { type: "MERGE_TABS"; sourceTabIds: string[]; mergedTab: FileTab }
  | { type: "ADD_PREBUILT_TABS"; tabs: FileTab[] };

export const initialState: MultiFileJobState = {
  tabs: [],
  activeFileTabId: null,
  applyToAll: false,
};

function mapTab(state: MultiFileJobState, id: string, fn: (t: FileTab) => FileTab): MultiFileJobState {
  return { ...state, tabs: state.tabs.map((t) => (t.id === id ? fn(t) : t)) };
}

export function reducer(state: MultiFileJobState, action: Action): MultiFileJobState {
  switch (action.type) {
    case "ADD_TAB": {
      const id = action.tabId ?? makeTabId();
      const newTab: FileTab = {
        id,
        status: "uploading",
        uploadProgress: 0,
        originalFile: action.file,
        formData: { ...makeEmptyTabFormData(), jobName: stripExtension(action.file.name) },
        isDirty: false,
        lastSavedSeq: 0,
        requestSeq: 0,
      };
      const tabs = [...state.tabs, newTab];
      return {
        ...state,
        tabs,
        activeFileTabId: action.makeActive || state.activeFileTabId === null ? id : state.activeFileTabId,
      };
    }

    case "SET_UPLOAD_PROGRESS":
      return mapTab(state, action.tabId, (t) => ({ ...t, uploadProgress: action.progress }));

    case "SET_UPLOAD_SUCCESS":
      return mapTab(state, action.tabId, (t) => ({
        ...t,
        status: "uploaded",
        uploadProgress: 100,
        uploadError: undefined,
        fileUpload: action.fileUpload,
        formData: {
          ...t.formData,
          sourceColumn: action.autoColumns.source || t.formData.sourceColumn,
          targetColumn: action.autoColumns.target || t.formData.targetColumn,
        },
      }));

    case "SET_UPLOAD_ERROR":
      return mapTab(state, action.tabId, (t) => ({ ...t, status: "upload-error", uploadError: action.error }));

    case "RESET_UPLOAD_FOR_RETRY":
      return mapTab(state, action.tabId, (t) => ({ ...t, status: "uploading", uploadProgress: 0, uploadError: undefined }));

    case "LINK_DRAFT_ID":
      return mapTab(state, action.tabId, (t) => ({ ...t, draftId: action.draftId, draftError: undefined }));

    case "SET_DRAFT_ERROR":
      return mapTab(state, action.tabId, (t) => ({ ...t, draftError: action.error }));

    case "UPDATE_FORM":
      return mapTab(state, action.tabId, (t) => ({
        ...t,
        formData: { ...t.formData, ...action.patch },
        isDirty: true,
      }));

    case "UPDATE_NESTED":
      return mapTab(state, action.tabId, (t) => ({
        ...t,
        formData: { ...t.formData, [action.key]: action.value } as TabFormData,
        isDirty: true,
      }));

    // Apply the same form patch to every non-completed tab. Used while
    // "Apply to all" is on so a single edit propagates across files.
    // Per-file fields (job name, columns, segment error) are filtered out
    // by the context layer before dispatching.
    case "BROADCAST_FORM":
      return {
        ...state,
        tabs: state.tabs.map((t) =>
          t.status === "completed"
            ? t
            : { ...t, formData: { ...t.formData, ...action.patch }, isDirty: true },
        ),
      };

    case "BROADCAST_NESTED":
      return {
        ...state,
        tabs: state.tabs.map((t) =>
          t.status === "completed"
            ? t
            : {
                ...t,
                formData: { ...t.formData, [action.key]: action.value } as TabFormData,
                isDirty: true,
              },
        ),
      };

    case "SET_APPLY_TO_ALL":
      return { ...state, applyToAll: action.applyToAll };

    case "REMOVE_TAB": {
      const removed = state.tabs.find((t) => t.id === action.tabId);
      removed?.abortController?.abort();
      const tabs = state.tabs.filter((t) => t.id !== action.tabId);
      let activeFileTabId = state.activeFileTabId;
      if (activeFileTabId === action.tabId) {
        activeFileTabId = tabs[0]?.id ?? null;
      }
      return { ...state, tabs, activeFileTabId };
    }

    case "SET_ACTIVE":
      return { ...state, activeFileTabId: action.tabId };

    case "BUMP_REQUEST_SEQ":
      return mapTab(state, action.tabId, (t) => ({ ...t, requestSeq: t.requestSeq + 1 }));

    case "MARK_SAVED":
      return mapTab(state, action.tabId, (t) =>
        action.seq >= t.lastSavedSeq ? { ...t, lastSavedSeq: action.seq, isDirty: t.requestSeq > action.seq } : t,
      );

    case "MARK_COMPLETED":
      return mapTab(state, action.tabId, (t) => ({
        ...t,
        status: "completed",
        jobId: action.jobId,
        isDirty: false,
      }));

    case "SET_ABORT":
      return mapTab(state, action.tabId, (t) => ({ ...t, abortController: action.controller }));

    // Used by the S3 ingest flow: the FileTab objects are built outside
    // the reducer from FileUpload metadata fetched after a successful
    // import (no bytes re-upload). Just append and, if nothing's active
    // yet, focus the first one — mirrors ADD_TAB's activeFileTabId rule.
    case "ADD_PREBUILT_TABS": {
      if (action.tabs.length === 0) return state;
      const tabs = [...state.tabs, ...action.tabs];
      return {
        ...state,
        tabs,
        activeFileTabId: state.activeFileTabId ?? action.tabs[0].id,
      };
    }

    case "MERGE_TABS": {
      const sourceIds = new Set(action.sourceTabIds);
      const firstIndex = state.tabs.findIndex((t) => sourceIds.has(t.id));
      if (firstIndex === -1) return state;
      // Cancel any in-flight uploads on the sources before dropping them.
      state.tabs.forEach((t) => {
        if (sourceIds.has(t.id)) t.abortController?.abort();
      });
      const remaining = state.tabs.filter((t) => !sourceIds.has(t.id));
      const insertAt = Math.min(firstIndex, remaining.length);
      const tabs = [
        ...remaining.slice(0, insertAt),
        action.mergedTab,
        ...remaining.slice(insertAt),
      ];
      return { ...state, tabs, activeFileTabId: action.mergedTab.id };
    }

    default:
      return state;
  }
}

function stripExtension(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot > 0 ? name.slice(0, dot) : name;
}
