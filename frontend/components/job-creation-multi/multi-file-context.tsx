"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useReducer,
  useRef,
} from "react";
import {
  extractHeadersBySheet,
  extractHeadersFromUploadResponse,
  getDefaultSheetSelection,
  getHeadersForSheet,
  getSuggestedSourceColumn,
  getSuggestedTargetColumn,
  getUniqueStrings,
} from "@/lib/tabular-file";
import { getXliffUploadMapping, isXliffFileName } from "@/lib/xliff";
import {
  uploadDocumentsBulkV2,
  cancelJobFile,
  createJob,
  getFileUpload,
  getJobWizardBootstrap,
  getJobWizardBootstrapSection,
  getTermBases,
  mergeFileUploads,
  type JobBasicStepPayload,
  type JobWizardBootstrapResponse,
  type JobWizardBootstrapSectionKey,
  type V2BulkUploadFileItem,
} from "@/services/jobService";
import {
  buildMergeErrorMessage,
  getFileExtension,
} from "@/lib/file-merge";
import { getProject } from "@/services/projectService";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "@/lib/toast";
import { tabReadyToSubmit, validateTab, type TabValidation } from "@/lib/multi-file-validation";
import { buildDraftPayload } from "./payload";
import { initialState, reducer, type Action } from "./reducer";
import { makeEmptyTabFormData, makeTabId, PER_FILE_FORM_KEYS } from "./types";
import type { FileTab, FileUploadMeta, MultiFileJobState, TabFormData } from "./types";

// Slim project shape that downstream components (term base, style guide,
// quality framework, etc.) consume. The values are sourced entirely from
// the wizard-bootstrap payload — no separate /api/projects/<id>/ fetch.
export interface ProjectSummary {
  id: number;
  project_name: string;
  client: {
    id: number;
  };
  source_languages: Array<{ id: number; name: string; code: string }>;
  target_languages: Array<{ id: number; name: string; code: string }>;
}

export interface SubmitResultItem {
  tabId: string;
  fileName: string;
  jobId?: number;
  error?: string;
}

interface MultiFileJobContextValue {
  state: MultiFileJobState;
  project: ProjectSummary;
  activeTab: FileTab | null;
  wizardBootstrap?: JobWizardBootstrapResponse;
  isWizardBootstrapLoading: boolean;
  wizardBootstrapError: unknown;
  getWizardBootstrapSection: <TResponse = any>(
    key: JobWizardBootstrapSectionKey,
  ) => TResponse | undefined;
  validations: Record<string, TabValidation>;
  canSubmit: boolean;
  canSubmitAll: boolean;
  pendingTabCount: number;
  isSubmitting: boolean;
  addFiles: (files: FileList | File[]) => void;
  addImportedFiles: (
    imports: Array<{ fileUploadId: number; fileName: string }>,
  ) => Promise<{ added: number; failed: number }>;
  retryUpload: (tabId: string) => void;
  removeTab: (tabId: string) => void;
  setActiveTab: (tabId: string) => void;
  updateActiveForm: (patch: Partial<TabFormData>) => void;
  updateActiveNested: <K extends keyof TabFormData>(key: K, value: TabFormData[K]) => void;
  submitActive: () => Promise<SubmitResultItem | null>;
  submitAll: () => Promise<SubmitResultItem[]>;
  firstInvalidTabId: () => string | null;
  setApplyToAll: (next: boolean) => void;
  mergeTabs: (sourceTabIds: string[]) => Promise<void>;
}

// Mirrors backend FileParserServiceV2.MAX_FILES_PER_GROUP.
const MAX_BULK_UPLOAD_FILES = 100;

const MultiFileJobContext = createContext<MultiFileJobContextValue | null>(null);

export function useMultiFileJob(): MultiFileJobContextValue {
  const ctx = useContext(MultiFileJobContext);
  if (!ctx) throw new Error("useMultiFileJob must be used within MultiFileJobProvider");
  return ctx;
}

interface ProviderProps {
  projectId: number;
  children: React.ReactNode;
}

export function MultiFileJobProvider({ projectId, children }: ProviderProps) {
  const [state, dispatch] = useReducer(reducer, initialState);
  const stateRef = useRef(state);
  stateRef.current = state;

  // Tracks tabs that have already had bootstrap defaults applied, so the
  // defaults effect doesn't re-seed a tab the user has since toggled off.
  // Why: without this, turning the Reference / Term Base switch OFF
  // immediately bounces back ON because the effect re-runs on every state
  // change and its "is it empty?" check matches the just-cleared state.
  const seededDefaultsRef = useRef<Set<string>>(new Set());

  const queryClient = useQueryClient();

  // Fetch the project once to resolve client_id (the wizard-bootstrap
  // endpoint requires it). React Query dedupes Strict Mode's double-mount
  // and shares the cache with anyone else asking for the same project.
  const { data: projectData } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => getProject(String(projectId)),
    enabled: Boolean(projectId),
    staleTime: 5 * 60 * 1000,
  });
  const clientId =
    typeof projectData?.client === "object"
      ? projectData?.client?.id
      : (projectData as any)?.client;

  const {
    data: wizardBootstrap,
    isLoading: isWizardBootstrapLoading,
    error: wizardBootstrapError,
  } = useQuery({
    queryKey: ["jobWizardBootstrap", clientId, projectId],
    queryFn: () =>
      getJobWizardBootstrap({
        clientId: Number(clientId),
        projectId,
      }),
    enabled: Boolean(clientId && projectId),
    staleTime: 5 * 60 * 1000,
  });

  // Prefetch the client's term bases on initial page load. Pulls the
  // project's first source/target language from GET /projects/<id>/ so
  // the call mirrors what the term-base step will eventually issue.
  // Result isn't read here — the term-base step issues its own
  // (cache-shared) query when the user enables the toggle.
  const preloadSourceLanguageId =
    typeof projectData?.source_languages?.[0]?.id === "number"
      ? projectData.source_languages[0].id
      : undefined;
  const preloadTargetLanguageId =
    typeof projectData?.target_languages?.[0]?.id === "number"
      ? projectData.target_languages[0].id
      : undefined;
  const { data: preloadedTermBases } = useQuery({
    queryKey: [
      "term-bases-preload",
      clientId,
      preloadSourceLanguageId,
      preloadTargetLanguageId,
    ],
    queryFn: () =>
      getTermBases({
        client_id: Number(clientId),
        source_language_id: preloadSourceLanguageId,
        target_language_id: preloadTargetLanguageId,
        include_data: false,
      }),
    enabled: Boolean(clientId),
    staleTime: 5 * 60 * 1000,
  });

  // Synthesize the slim `project` shape downstream consumers expect.
  // Languages prefer the bootstrap payload (single source of truth) and
  // fall back to whatever the project endpoint returned.
  const project = useMemo<ProjectSummary>(() => {
    const bootstrapSourceLanguages =
      getJobWizardBootstrapSection<{ source_languages?: ProjectSummary["source_languages"] }>(
        wizardBootstrap,
        "project_source_languages",
      )?.source_languages;
    const bootstrapTargetLanguages =
      getJobWizardBootstrapSection<{ target_languages?: ProjectSummary["target_languages"] }>(
        wizardBootstrap,
        "project_target_languages",
      )?.target_languages;
    return {
      id: projectId,
      project_name: projectData?.project_name ?? "",
      client: { id: Number(clientId) || wizardBootstrap?.client_id || 0 },
      source_languages:
        bootstrapSourceLanguages ?? projectData?.source_languages ?? [],
      target_languages:
        bootstrapTargetLanguages ?? projectData?.target_languages ?? [],
    };
  }, [projectId, projectData, clientId, wizardBootstrap]);

  const [isSubmitting, setIsSubmitting] = React.useState(false);

  const activeTab = useMemo(
    () => state.tabs.find((t) => t.id === state.activeFileTabId) ?? null,
    [state.tabs, state.activeFileTabId],
  );

  const validations = useMemo(() => {
    const out: Record<string, TabValidation> = {};
    for (const t of state.tabs) out[t.id] = validateTab(t);
    return out;
  }, [state.tabs]);

  const canSubmit =
    !!activeTab &&
    activeTab.status === "uploaded" &&
    tabReadyToSubmit(activeTab) &&
    !isSubmitting;

  // Pending tabs are uploaded files that haven't become jobs yet. These
  // are what submitAll iterates over; tabs in upload/error states are
  // excluded so a single broken file doesn't block the rest.
  const pendingTabs = useMemo(
    () => state.tabs.filter((t) => t.status === "uploaded"),
    [state.tabs],
  );
  const pendingTabCount = pendingTabs.length;
  const canSubmitAll =
    !isSubmitting &&
    pendingTabs.length > 0 &&
    pendingTabs.every((t) => tabReadyToSubmit(t));

  const firstInvalidTabId = useCallback(() => {
    for (const t of state.tabs) {
      if (t.status === "completed") continue;
      if (!tabReadyToSubmit(t)) return t.id;
    }
    return null;
  }, [state.tabs]);

  // ---------------- Upload orchestration ----------------
  // All files in a single drop are sent together in ONE bulk request.
  const runBulkUpload = useCallback(
    async (items: Array<{ tabId: string; file: File }>) => {
      if (items.length === 0) return;

      const controller = new AbortController();
      items.forEach(({ tabId }) =>
        dispatch({ type: "SET_ABORT", tabId, controller }),
      );

      let bulkRes:
        | Awaited<ReturnType<typeof uploadDocumentsBulkV2>>
        | undefined;
      try {
        bulkRes = await uploadDocumentsBulkV2(
          items.map((it) => it.file),
          undefined,
          {
            onUploadProgress: ({ percent }) => {
              if (typeof percent === "number") {
                items.forEach(({ tabId }) =>
                  dispatch({ type: "SET_UPLOAD_PROGRESS", tabId, progress: percent }),
                );
              }
            },
          },
        );
      } catch (err: any) {
        if (controller.signal.aborted) return;
        const msg = err?.message || "Upload failed";
        items.forEach(({ tabId }) =>
          dispatch({ type: "SET_UPLOAD_ERROR", tabId, error: msg }),
        );
        return;
      }

      if (controller.signal.aborted) return;

      const resultFiles = bulkRes?.files ?? [];
      const matchByIndex = resultFiles.length === items.length;

      for (let i = 0; i < items.length; i++) {
        const { tabId, file } = items[i];
        const fileResult = matchByIndex
          ? resultFiles[i]
          : resultFiles.find((f) => f.file_name === file.name);

        if (!fileResult) {
          dispatch({
            type: "SET_UPLOAD_ERROR",
            tabId,
            error: "No upload result returned for this file",
          });
          continue;
        }

        if (
          fileResult.parse_status === "failed" ||
          fileResult.error ||
          fileResult.id == null
        ) {
          const code = fileResult.error?.error_code ?? "PARSE_ERROR";
          const message =
            fileResult.error?.message ?? "Failed to parse the uploaded file.";
          dispatch({
            type: "SET_UPLOAD_ERROR",
            tabId,
            error: `${code}: ${message}`,
          });
          continue;
        }

        const { fileUpload, autoColumns } = buildFileUploadMetaFromResponse(
          fileResult as V2BulkUploadFileItem,
          file.name,
        );

        dispatch({
          type: "SET_UPLOAD_SUCCESS",
          tabId,
          fileUpload,
          autoColumns,
        });
        // The single-language pre-select used to live here, but it depends
        // on bootstrap data (source_languages / target_languages) which
        // arrives asynchronously. It now runs in a separate effect below
        // that fires whenever bootstrap resolves OR new tabs land.
      }
    },
    [dispatch],
  );

  // Pre-select the only available source/target language for any tab that
  // hasn't picked one yet. Triggered once bootstrap data is available and
  // re-runs as new tabs are added.
  useEffect(() => {
    const onlySource = project.source_languages.length === 1;
    const onlyTarget = project.target_languages.length === 1;
    if (!onlySource && !onlyTarget) return;

    for (const tab of state.tabs) {
      if (tab.status === "completed") continue;
      const patch: Partial<TabFormData> = {};
      if (onlySource && !tab.formData.sourceLanguage) {
        patch.sourceLanguage = String(project.source_languages[0].id);
      }
      if (
        onlyTarget &&
        (!tab.formData.targetLanguage || tab.formData.targetLanguage.length === 0)
      ) {
        patch.targetLanguage = [project.target_languages[0].id];
      }
      if (Object.keys(patch).length > 0) {
        dispatch({ type: "UPDATE_FORM", tabId: tab.id, patch });
      }
    }
  }, [project.source_languages, project.target_languages, state.tabs]);

  // Apply quality-framework + style-guide defaults from the bootstrap to
  // every tab that hasn't picked one yet. Doing this at the provider
  // level (rather than in each step component's useEffect) means each
  // tab gets its default applied independently of which tab is active —
  // the previous in-component effects were captive to the first-active
  // tab's closure and silently no-op'd for tabs 2+.
  useEffect(() => {
    if (state.tabs.length === 0) return;

    const qualityFrameworksRaw = getJobWizardBootstrapSection<any>(
      wizardBootstrap,
      "quality_frameworks",
    );
    const qualityFrameworks: any[] = Array.isArray(qualityFrameworksRaw)
      ? qualityFrameworksRaw
      : Array.isArray(qualityFrameworksRaw?.data)
        ? qualityFrameworksRaw.data
        : [];
    const defaultFramework = qualityFrameworks.find(
      (f: any) =>
        f?.is_default ||
        f?.default ||
        f?.isDefault ||
        f?.default_framework ||
        f?.is_default_framework,
    );

    const defaultTermBase = preloadedTermBases?.available_term_bases?.find(
      (t) => t?.is_default,
    );

    const translationMemoriesRaw = getJobWizardBootstrapSection<any>(
      wizardBootstrap,
      "translation_memories",
    );
    const translationMemories: any[] = Array.isArray(translationMemoriesRaw)
      ? translationMemoriesRaw
      : Array.isArray(translationMemoriesRaw?.data)
        ? translationMemoriesRaw.data
        : [];
    const defaultTranslationMemory = translationMemories.find(
      (t: any) => t?.is_default || t?.default || t?.isDefault,
    );

    if (
      !defaultFramework &&
      !defaultTermBase &&
      !defaultTranslationMemory
    )
      return;

    for (const tab of state.tabs) {
      if (tab.status === "completed") continue;
      // Apply defaults at most once per tab. Without this, toggling a
      // section OFF (which clears isActive + the selected id) immediately
      // matches the "empty" condition below and re-enables it.
      if (seededDefaultsRef.current.has(tab.id)) continue;
      seededDefaultsRef.current.add(tab.id);

      if (
        defaultFramework &&
        tab.formData.qualityFramework.selectedFrameworkId === undefined
      ) {
        dispatch({
          type: "UPDATE_NESTED",
          tabId: tab.id,
          key: "qualityFramework",
          value: {
            ...tab.formData.qualityFramework,
            selectedFrameworkId: Number(defaultFramework.id),
          },
        });
      }

      // Style-guide pre-select intentionally lives in StyleGuideStep, which
      // queries the language-filtered list and only auto-selects when an
      // is_default item exists for the actual source/target pair. The
      // project-wide bootstrap default can't see that filter, so seeding it
      // here would pre-pick a guide that the language-filtered list will
      // then clear — and because this effect re-runs on every state.tabs
      // change, it would race against the clear and keep re-applying.

      // Auto-enable the term-base toggle and select the default term
      // base when the prefetch returned one with is_default: true. Only
      // applies if the user hasn't already picked / uploaded a term
      // base on this tab.
      if (
        defaultTermBase &&
        !tab.formData.termBase.isActive &&
        !tab.formData.termBase.selectedTermBase &&
        !tab.formData.termBase.file &&
        !tab.formData.termBase.uploadedFileId
      ) {
        dispatch({
          type: "UPDATE_NESTED",
          tabId: tab.id,
          key: "termBase",
          value: {
            ...tab.formData.termBase,
            isActive: true,
            selectedTermBase: String(defaultTermBase.id),
          },
        });
      }

      if (
        defaultTranslationMemory &&
        !tab.formData.translationMemory.isActive &&
        tab.formData.translationMemory.selectedTranslationMemoryId == null
      ) {
        dispatch({
          type: "UPDATE_NESTED",
          tabId: tab.id,
          key: "translationMemory",
          value: {
            ...tab.formData.translationMemory,
            isActive: true,
            selectedTranslationMemoryId: Number(defaultTranslationMemory.id),
          },
        });
      }
    }
  }, [state.tabs, wizardBootstrap, preloadedTermBases]);

  const addFiles = useCallback(
    (files: FileList | File[]) => {
      const arr = Array.from(files);
      if (arr.length > MAX_BULK_UPLOAD_FILES) {
        toast.error(
          `You can upload a maximum of ${MAX_BULK_UPLOAD_FILES} files at a time (received ${arr.length}).`,
        );
        return;
      }

      // When apply-to-all is on, capture the active tab's shared config
      // BEFORE adding new tabs so we can propagate it to them. Otherwise
      // newly-added tabs land with empty formData while the toggle still
      // shows enabled — the config doesn't actually apply to them.
      const snapshot = stateRef.current;
      const sourceTab = snapshot.applyToAll
        ? snapshot.tabs.find((t) => t.id === snapshot.activeFileTabId)
        : null;

      const items = arr.map((file) => {
        const tabId = makeTabId();
        dispatch({ type: "ADD_TAB", file, tabId });
        return { tabId, file };
      });

      if (sourceTab) {
        const shared: Partial<TabFormData> = {};
        for (const k of Object.keys(sourceTab.formData) as Array<keyof TabFormData>) {
          if (!PER_FILE_FORM_KEYS.includes(k)) {
            (shared as any)[k] = sourceTab.formData[k];
          }
        }
        if (Object.keys(shared).length > 0) {
          dispatch({
            type: "BROADCAST_FORM",
            patch: shared,
            sourceTabId: sourceTab.id,
          });
        }
      }

      runBulkUpload(items);
    },
    [runBulkUpload],
  );

  const retryUpload = useCallback(
    (tabId: string) => {
      const tab = stateRef.current.tabs.find((t) => t.id === tabId);
      if (!tab?.originalFile) return;
      dispatch({ type: "RESET_UPLOAD_FOR_RETRY", tabId });
      runBulkUpload([{ tabId, file: tab.originalFile }]);
    },
    [runBulkUpload],
  );

  // S3-imported files arrive as already-parsed FileUpload rows on the
  // backend, so the drag-and-drop runBulkUpload path doesn't apply.
  // We fetch each row's metadata via GET /lqa/file-upload/<id>/ and
  // build a FileTab in the same "uploaded" terminal state the bulk
  // upload would produce — same buildFileUploadMetaFromResponse helper,
  // null originalFile (mirrors merged tabs), and ADD_PREBUILT_TABS so
  // the reducer just appends. Downstream (FileListSidebar, config panel,
  // submitTab) treats them indistinguishably from drag-and-drop tabs.
  const addImportedFiles = useCallback(
    async (
      imports: Array<{ fileUploadId: number; fileName: string }>,
    ): Promise<{ added: number; failed: number }> => {
      if (imports.length === 0) return { added: 0, failed: 0 };

      const results = await Promise.all(
        imports.map(async (item) => {
          try {
            const fu = await getFileUpload(item.fileUploadId);
            return { item, fu, ok: true as const };
          } catch (err) {
            return { item, ok: false as const, err };
          }
        }),
      );

      const tabs: FileTab[] = [];
      let failed = 0;

      for (const r of results) {
        if (!r.ok) {
          failed += 1;
          toast.error(`Couldn't load ${r.item.fileName} after import.`);
          continue;
        }
        const fileName = r.fu.file_name || r.item.fileName;
        const { fileUpload, autoColumns } = buildFileUploadMetaFromResponse(
          {
            id: r.fu.id,
            file_name: fileName,
            parse_status: "validated",
            format: "",
            headers: r.fu.headers ?? {},
            error: null,
          } as V2BulkUploadFileItem,
          fileName,
        );
        tabs.push({
          id: makeTabId(),
          status: "uploaded",
          uploadProgress: 100,
          originalFile: null,
          fileUpload,
          formData: {
            ...makeEmptyTabFormData(),
            jobName: stripExtension(fileName),
            sourceColumn: autoColumns.source,
            targetColumn: autoColumns.target,
          },
          isDirty: false,
          lastSavedSeq: 0,
          requestSeq: 0,
        });
      }

      if (tabs.length > 0) {
        dispatch({ type: "ADD_PREBUILT_TABS", tabs });
      }

      return { added: tabs.length, failed };
    },
    [],
  );

  const removeTab = useCallback(
    (tabId: string) => {
      const tab = stateRef.current.tabs.find((t) => t.id === tabId);
      if (tab?.draftId) {
        cancelJobFile(tab.draftId).catch(() => {
          // best-effort; backend has no DELETE /jobs/draft/ yet
        });
      }
      dispatch({ type: "REMOVE_TAB", tabId });
    },
    [],
  );

  const setActiveTab = useCallback((tabId: string) => {
    dispatch({ type: "SET_ACTIVE", tabId });
  }, []);

  const updateActiveForm = useCallback(
    (patch: Partial<TabFormData>) => {
      const id = stateRef.current.activeFileTabId;
      if (!id) return;

      if (!stateRef.current.applyToAll) {
        dispatch({ type: "UPDATE_FORM", tabId: id, patch });
        return;
      }

      // Apply-to-all on: split the patch into per-file fields (active tab
      // only) and shared fields (broadcast). This lets the user keep
      // editing job name / columns per file while languages, framework,
      // workflow, etc. propagate.
      const perFile: Partial<TabFormData> = {};
      const shared: Partial<TabFormData> = {};
      for (const [k, v] of Object.entries(patch) as Array<
        [keyof TabFormData, TabFormData[keyof TabFormData]]
      >) {
        if (PER_FILE_FORM_KEYS.includes(k)) {
          (perFile as any)[k] = v;
        } else {
          (shared as any)[k] = v;
        }
      }
      if (Object.keys(perFile).length > 0) {
        dispatch({ type: "UPDATE_FORM", tabId: id, patch: perFile });
      }
      if (Object.keys(shared).length > 0) {
        dispatch({ type: "BROADCAST_FORM", patch: shared, sourceTabId: id });
      }
    },
    [],
  );

  const updateActiveNested = useCallback(
    <K extends keyof TabFormData>(key: K, value: TabFormData[K]) => {
      const id = stateRef.current.activeFileTabId;
      if (!id) return;
      // All nested keys (termBase, styleGuide, qualityFramework,
      // humanConfig, models) are shared configuration — none are
      // listed in PER_FILE_FORM_KEYS — so broadcast when toggle is on.
      if (stateRef.current.applyToAll && !PER_FILE_FORM_KEYS.includes(key)) {
        dispatch({ type: "BROADCAST_NESTED", key, value, sourceTabId: id });
      } else {
        dispatch({ type: "UPDATE_NESTED", tabId: id, key, value });
      }
    },
    [],
  );

  // Toggle apply-to-all. When turning ON, copy the active tab's shared
  // (non-per-file) form data into every other non-completed tab so the
  // user doesn't lose what they've already configured. Turning OFF leaves
  // current values in place — each tab can diverge again.
  const setApplyToAll = useCallback((next: boolean) => {
    if (next) {
      const s = stateRef.current;
      const active = s.tabs.find((t) => t.id === s.activeFileTabId);
      if (active) {
        const shared: Partial<TabFormData> = {};
        for (const k of Object.keys(active.formData) as Array<keyof TabFormData>) {
          if (!PER_FILE_FORM_KEYS.includes(k)) {
            (shared as any)[k] = active.formData[k];
          }
        }
        // Broadcast applies to non-completed tabs; the active tab is one
        // of them but already holds these values, so this is effectively
        // a "sync from active to the rest".
        dispatch({ type: "BROADCAST_FORM", patch: shared, sourceTabId: active.id });
      }
    }
    dispatch({ type: "SET_APPLY_TO_ALL", applyToAll: next });
  }, []);

  // ---------------- Merge ----------------
  // POSTs to /lqa/file-upload/merge/ with the selected tabs' file_upload ids
  // (in their sidebar order — the first id is the structural template). On
  // 200, builds a synthetic FileTab from the response and dispatches
  // MERGE_TABS, which atomically removes the source tabs and inserts the
  // merged one in their place. Errors map to friendly toasts; sources are
  // left untouched so the user can retry.
  const mergeTabs = useCallback(
    async (sourceTabIds: string[]): Promise<void> => {
      const tabs = stateRef.current.tabs.filter((t) =>
        sourceTabIds.includes(t.id),
      );
      if (tabs.length < 2) return;

      // Defense in depth — UI already enforces these.
      if (tabs.some((t) => t.status !== "uploaded" || !t.fileUpload?.id)) {
        toast.error("Selected files are not ready to merge");
        return;
      }
      const ext = getFileExtension(tabs[0].fileUpload!.original_name);
      if (
        tabs.some(
          (t) => getFileExtension(t.fileUpload!.original_name) !== ext,
        )
      ) {
        toast.error("Selected files must have the same extension");
        return;
      }

      const firstName = stripExtension(tabs[0].fileUpload!.original_name);
      const outputName = `${firstName}_merged${ext}`;

      try {
        const res = await mergeFileUploads({
          file_ids: tabs.map((t) => t.fileUpload!.id),
          output_name: outputName,
        });

        const { fileUpload, autoColumns } = buildFileUploadMetaFromResponse(
          res as V2BulkUploadFileItem,
          res.file_name,
        );

        const seedForm = tabs[0].formData;
        const mergedTab: FileTab = {
          id: makeTabId(),
          status: "uploaded",
          uploadProgress: 100,
          originalFile: null,
          fileUpload,
          formData: {
            ...seedForm,
            jobName: stripExtension(res.file_name),
            sourceColumn: autoColumns.source || seedForm.sourceColumn,
            targetColumn: autoColumns.target || seedForm.targetColumn,
          },
          isDirty: true,
          lastSavedSeq: 0,
          requestSeq: 0,
          isMerged: true,
          mergedFromNames: tabs.map((t) => t.fileUpload!.original_name),
          mergedFromIds:
            res.merged_from_ids ?? tabs.map((t) => t.fileUpload!.id),
          mergeFilesCount:
            (res as any).merge_files_count ?? tabs.length,
        };

        dispatch({ type: "MERGE_TABS", sourceTabIds, mergedTab });
        toast.success(`Merged ${tabs.length} files`);
      } catch (err: any) {
        const code = err?.payload?.error?.code;
        const details = err?.payload?.error?.details;
        const fallback =
          err?.payload?.error?.message ?? err?.message ?? "Merge failed";
        toast.error(buildMergeErrorMessage(code, details, fallback));
        throw err;
      }
    },
    [],
  );

  // ---------------- Submit ----------------
  // Single round trip per tab: POST /api/jobs/create/ with the full form
  // payload. No draft create, no draft PATCH — the job is materialised
  // directly from the uploaded file id + the user's choices. Returns a
  // result item describing the outcome but does NOT toast on its own;
  // the caller decides toast behaviour (single vs. bulk submit).
  const submitTab = useCallback(
    async (tab: FileTab): Promise<SubmitResultItem> => {
      const fileName =
        tab.fileUpload?.original_name ?? tab.originalFile?.name ?? tab.id;
      const fileUploadId = tab.fileUpload?.id;
      if (!fileUploadId) {
        return { tabId: tab.id, fileName, error: "File upload not ready" };
      }

      const draftFields = buildDraftPayload(tab);
      const payload: JobBasicStepPayload = {
        ...(draftFields as JobBasicStepPayload),
        project_id: project.id,
        file_upload_id: fileUploadId,
        job_name:
          draftFields.job_name ||
          stripExtension(tab.fileUpload?.original_name ?? tab.originalFile?.name ?? tab.id),
      };

      try {
        const resp = await createJob(payload);
        const jobId = resp?.data?.id;
        if (!jobId) return { tabId: tab.id, fileName, error: "Job creation failed" };
        dispatch({ type: "MARK_COMPLETED", tabId: tab.id, jobId });
        return { tabId: tab.id, fileName, jobId };
      } catch (err: any) {
        const message =
          err?.payload?.error?.details ||
          err?.payload?.message ||
          err?.message ||
          "Submit failed";
        return { tabId: tab.id, fileName, error: message };
      }
    },
    [project.id],
  );

  const submitActive = useCallback(async (): Promise<SubmitResultItem | null> => {
    const current = stateRef.current.tabs.find(
      (t) => t.id === stateRef.current.activeFileTabId,
    );
    if (!current) return null;
    if (current.status !== "uploaded") return null;

    setIsSubmitting(true);
    try {
      const result = await submitTab(current);
      if (result.error) {
        toast.error(result.error);
      } else {
        toast.success("Job created");
        queryClient.invalidateQueries({ queryKey: ["projectJobList", project.id] });
        queryClient.invalidateQueries({ queryKey: ["jobList"] });
        const nextId = findNextPendingTabId(stateRef.current.tabs, current.id);
        if (nextId) dispatch({ type: "SET_ACTIVE", tabId: nextId });
      }
      return result;
    } finally {
      setIsSubmitting(false);
    }
  }, [submitTab, queryClient, project.id]);

  // Bulk path: walk every pending tab and create a job for it. Sequential
  // so the backend isn't hit in parallel by N file-processing jobs at
  // once. Surface a single summary toast at the end.
  const submitAll = useCallback(async (): Promise<SubmitResultItem[]> => {
    const pending = stateRef.current.tabs.filter((t) => t.status === "uploaded");
    if (pending.length === 0) return [];

    setIsSubmitting(true);
    const results: SubmitResultItem[] = [];
    try {
      for (const tab of pending) {
        // Re-read the tab from current state — earlier iterations may
        // have mutated unrelated state, but the formData snapshot we
        // need still lives on the original `tab` object.
        results.push(await submitTab(tab));
      }
      const ok = results.filter((r) => !r.error).length;
      const failed = results.length - ok;
      if (ok > 0) {
        queryClient.invalidateQueries({ queryKey: ["projectJobList", project.id] });
        queryClient.invalidateQueries({ queryKey: ["jobList"] });
      }
      if (failed === 0) {
        toast.success(`${ok} job${ok === 1 ? "" : "s"} created`);
      } else if (ok === 0) {
        toast.error(`Failed to create ${failed} job${failed === 1 ? "" : "s"}`);
      } else {
        toast.error(`${ok} created, ${failed} failed`);
      }
      return results;
    } finally {
      setIsSubmitting(false);
    }
  }, [submitTab, queryClient, project.id]);

  const value: MultiFileJobContextValue = {
    state,
    project,
    activeTab,
    wizardBootstrap,
    isWizardBootstrapLoading,
    wizardBootstrapError,
    getWizardBootstrapSection: (key) =>
      getJobWizardBootstrapSection(wizardBootstrap, key),
    validations,
    canSubmit,
    canSubmitAll,
    pendingTabCount,
    isSubmitting,
    addFiles,
    addImportedFiles,
    retryUpload,
    removeTab,
    setActiveTab,
    updateActiveForm,
    updateActiveNested,
    submitActive,
    submitAll,
    firstInvalidTabId,
    setApplyToAll,
    mergeTabs,
  };

  return <MultiFileJobContext.Provider value={value}>{children}</MultiFileJobContext.Provider>;
}

function stripExtension(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot > 0 ? name.slice(0, dot) : name;
}

// Extracts a FileUploadMeta + auto-detected source/target columns from a
// per-file entry of either the bulk-upload response or the merge response —
// the two share the same shape. Lives outside the provider so it can stay a
// pure function and is reused by both code paths.
function buildFileUploadMetaFromResponse(
  fileResult: V2BulkUploadFileItem,
  fileName: string,
): {
  fileUpload: FileUploadMeta;
  autoColumns: { source: string; target: string };
} {
  const responseHeaders = fileResult.headers ?? {};
  const fallbackHeaders = extractHeadersFromUploadResponse(responseHeaders);
  const headersBySheet = extractHeadersBySheet((responseHeaders as any)?.sheets);
  const sheetSelection = getDefaultSheetSelection(
    headersBySheet,
    (responseHeaders as any)?.sheet_names || [],
  );
  const sheetHeaders = getHeadersForSheet(
    headersBySheet,
    sheetSelection.selectedSheet,
    [],
  );
  const headers = sheetHeaders.length > 0 ? sheetHeaders : fallbackHeaders;

  const xliffMapping = getXliffUploadMapping({
    fileName,
    responseHeaders,
    availableColumns: headers,
    sheets: sheetSelection.sheetNames,
  });

  let source = "";
  let target = "";
  if (xliffMapping) {
    source = xliffMapping.sourceColumn || getSuggestedSourceColumn(headers);
    target = xliffMapping.targetColumn || getSuggestedTargetColumn(headers);
  } else if (headers.length > 0) {
    source = getSuggestedSourceColumn(headers);
    target = getSuggestedTargetColumn(headers);
  }

  if (isXliffFileName(fileName)) {
    if (!source) source = "Source";
    if (!target) target = "Target";
  }

  if (headers.length > 0) {
    if (!source) source = headers[0] ?? "";
    if (!target) {
      target = headers.find((h) => h !== source) ?? headers[1] ?? "";
    }
  }

  const sheetEntry =
    (responseHeaders as any)?.sheets &&
    typeof (responseHeaders as any).sheets === "object" &&
    sheetSelection.selectedSheet
      ? ((responseHeaders as any).sheets as Record<string, any>)[
          sheetSelection.selectedSheet
        ]
      : undefined;
  const sheetSegmentCount =
    typeof sheetEntry?.segment_count === "number"
      ? sheetEntry.segment_count
      : undefined;
  const sheetWordCount =
    typeof sheetEntry?.word_count === "number" ? sheetEntry.word_count : undefined;
  const topLevelSegmentCount =
    typeof (responseHeaders as any)?.segment_count === "number"
      ? (responseHeaders as any).segment_count
      : undefined;
  const topLevelWordCount =
    typeof (responseHeaders as any)?.word_count === "number"
      ? (responseHeaders as any).word_count
      : undefined;

  const fileUpload: FileUploadMeta = {
    id: fileResult.id as number,
    headers: getUniqueStrings(headers),
    sheets: sheetSelection.sheetNames,
    headersBySheet,
    selectedSheet: sheetSelection.selectedSheet,
    total_rows:
      sheetSegmentCount ??
      topLevelSegmentCount ??
      (responseHeaders as any)?.total_segments ??
      (responseHeaders as any)?.total_row ??
      (responseHeaders as any)?.total_rows ??
      0,
    total_words:
      sheetWordCount ??
      topLevelWordCount ??
      (responseHeaders as any)?.total_words ??
      0,
    percentage: Number((responseHeaders as any)?.percentage ?? 100) || 100,
    original_name: fileName,
  };

  return { fileUpload, autoColumns: { source, target } };
}

function findNextPendingTabId(tabs: FileTab[], currentId: string): string | null {
  const idx = tabs.findIndex((t) => t.id === currentId);
  if (idx === -1) return null;
  const isPending = (t: FileTab) =>
    t.status !== "completed" && t.status !== "upload-error";
  for (let i = idx + 1; i < tabs.length; i++) {
    if (isPending(tabs[i])) return tabs[i].id;
  }
  for (let i = 0; i < idx; i++) {
    if (isPending(tabs[i])) return tabs[i].id;
  }
  return null;
}
