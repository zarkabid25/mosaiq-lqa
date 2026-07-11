import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ColumnSelectionPayload,
  ColumnSelectionResponse,
  ReplaceTranslationMemoryFileResponse,
  TranslationMemoryItem,
  TranslationMemoryListResponse,
  UpdateTranslationMemoryPayload,
  UploadTranslationMemoryPayload,
  UploadTranslationMemoryResponse,
  deleteTranslationMemory,
  getTranslationMemory,
  listTranslationMemories,
  replaceTranslationMemoryFile,
  selectTranslationMemoryColumns,
  updateTranslationMemory,
  uploadTranslationMemory,
} from "@/services/translationMemoryService";
import type { UploadProgress } from "@/services/api";

const tmListKey = (clientId?: number, src?: number, trg?: number) =>
  ["translation-memories", clientId, src, trg] as const;

/** Phase 1 of the upload flow: file -> backend extracts headers. */
export const useUploadTranslationMemory = () => {
  const queryClient = useQueryClient();
  return useMutation<
    UploadTranslationMemoryResponse,
    Error,
    {
      payload: UploadTranslationMemoryPayload;
      onUploadProgress?: (progress: UploadProgress) => void;
    }
  >({
    mutationFn: ({ payload, onUploadProgress }) =>
      uploadTranslationMemory(payload, undefined, { onUploadProgress }),
    onSuccess: (_data, { payload }) => {
      queryClient.invalidateQueries({
        queryKey: tmListKey(payload.client_id),
      });
    },
  });
};

/** Phase 2: bulk-load entries with the user-selected columns. */
export const useSelectTranslationMemoryColumns = () => {
  const queryClient = useQueryClient();
  return useMutation<
    ColumnSelectionResponse,
    Error,
    { tmId: number; payload: ColumnSelectionPayload; clientId?: number }
  >({
    mutationFn: ({ tmId, payload }) =>
      selectTranslationMemoryColumns(tmId, payload),
    onSuccess: (_data, { clientId }) => {
      // Refresh whichever client view this TM lives under.
      queryClient.invalidateQueries({ queryKey: ["translation-memories"] });
      if (clientId !== undefined) {
        queryClient.invalidateQueries({ queryKey: tmListKey(clientId) });
      }
    },
  });
};

/** List TMs for a client (optionally pair-scoped for the wizard dropdown). */
export const useTranslationMemories = (
  clientId?: number,
  filters?: { source_language_id?: number; target_language_id?: number },
) => {
  return useQuery({
    queryKey: tmListKey(
      clientId,
      filters?.source_language_id,
      filters?.target_language_id,
    ),
    queryFn: () =>
      listTranslationMemories({
        client_id: clientId,
        source_language_id: filters?.source_language_id,
        target_language_id: filters?.target_language_id,
      }),
    enabled: !!clientId,
    staleTime: 5 * 60 * 1000,
    gcTime: 10 * 60 * 1000,
    placeholderData: (previousData) => previousData,
    select: (response: TranslationMemoryListResponse) => response || [],
  });
};

export const useTranslationMemory = (tmId?: number) => {
  return useQuery({
    queryKey: ["translation-memory", tmId],
    queryFn: () => getTranslationMemory(tmId as number),
    enabled: !!tmId,
    staleTime: 5 * 60 * 1000,
    gcTime: 10 * 60 * 1000,
    select: (response: TranslationMemoryItem) => response,
  });
};

export const useDeleteTranslationMemory = () => {
  const queryClient = useQueryClient();
  return useMutation<void, Error, { tmId: number; clientId?: number }>({
    mutationFn: ({ tmId }) => deleteTranslationMemory(tmId),
    onSuccess: (_data, { tmId, clientId }) => {
      queryClient.invalidateQueries({ queryKey: ["translation-memories"] });
      if (clientId !== undefined) {
        queryClient.invalidateQueries({ queryKey: tmListKey(clientId) });
      }
      queryClient.removeQueries({ queryKey: ["translation-memory", tmId] });
    },
  });
};

/** PATCH /<id>/ — partial update (rename, redescribe, re-column, default). */
export const useUpdateTranslationMemory = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      tmId,
      payload,
    }: {
      tmId: number;
      payload: UpdateTranslationMemoryPayload;
    }) => updateTranslationMemory(tmId, payload),
    // Optimistic flip ONLY for the is_default star toggle. Rename / re-column
    // can carry side effects (entries rebuild, server-side validation) we
    // don't want to mirror locally, so those wait for the server response.
    onMutate: async ({ tmId, payload }) => {
      if (payload.is_default === undefined) return undefined;

      const listKey = ["translation-memories"];
      await queryClient.cancelQueries({ queryKey: listKey });

      const previous = queryClient.getQueriesData<TranslationMemoryListResponse>({
        queryKey: listKey,
      });

      const nextDefault = Boolean(payload.is_default);

      queryClient.setQueriesData<TranslationMemoryListResponse>(
        { queryKey: listKey },
        (old) => {
          if (!old) return old;
          const target = old.find((tm) => tm.id === tmId);
          if (!target) return old;
          return old.map((tm) => {
            if (tm.id === tmId) return { ...tm, is_default: nextDefault };
            // Backend auto-unsets the prior default in the same
            // (client, src_lang, trg_lang) scope when promoting — mirror
            // that locally so the star doesn't appear on two rows.
            if (
              nextDefault &&
              tm.is_default &&
              tm.client === target.client &&
              tm.source_language === target.source_language &&
              tm.target_language === target.target_language
            ) {
              return { ...tm, is_default: false };
            }
            return tm;
          });
        },
      );

      return { previous };
    },
    onError: (_err, _vars, context) => {
      context?.previous?.forEach(([key, data]) => {
        queryClient.setQueryData(key, data);
      });
    },
    onSuccess: (data) => {
      queryClient.setQueryData(["translation-memory", data.id], data);
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["translation-memories"] });
    },
  });
};

/**
 * PUT /<id>/replace-file/ — swap the XLSX for an existing TM. The caller is
 * responsible for following up with column-selection so the rebuilt entries
 * get loaded; this hook only invalidates the detail query so the next read
 * reflects the new file_name / cleared entries.
 */
export const useReplaceTranslationMemoryFile = () => {
  const queryClient = useQueryClient();
  return useMutation<
    ReplaceTranslationMemoryFileResponse,
    Error,
    {
      tmId: number;
      file: File;
      onUploadProgress?: (progress: UploadProgress) => void;
    }
  >({
    mutationFn: ({ tmId, file, onUploadProgress }) =>
      replaceTranslationMemoryFile(tmId, file, undefined, { onUploadProgress }),
    onSuccess: (_data, { tmId }) => {
      queryClient.invalidateQueries({ queryKey: ["translation-memory", tmId] });
      queryClient.invalidateQueries({ queryKey: ["translation-memories"] });
    },
  });
};
