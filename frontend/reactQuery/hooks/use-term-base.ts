import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
    uploadTermBaseFiles,
    UploadTermBaseFilesPayload,
    UploadTermBaseFilesResponse,
    updateTermBaseWithConfig,
    UpdateTermBasePayload,
    UpdateTermBaseResponse,
    getTermBasesList,
    getTermBaseById,
    updateTermBaseFull,
    deleteTermBaseById,
    toggleTermBaseDefault,
    TermBaseListResponse,
    TermBaseDetailResponse,
    UpdateTermBaseFullPayload,
    DeleteTermBaseResponse,
    ToggleTermBaseDefaultResponse,
} from '@/services/termBaseService';
import type { UploadProgress } from '@/services/api';

// Hook for uploading term base files
export const useUploadTermBaseFiles = () => {
    const queryClient = useQueryClient();

    return useMutation<
        UploadTermBaseFilesResponse,
        Error,
        {
            clientId: number;
            payload: UploadTermBaseFilesPayload;
            onUploadProgress?: (progress: UploadProgress) => void;
        }
    >({
        mutationFn: ({ clientId, payload, onUploadProgress }) =>
            uploadTermBaseFiles(clientId, payload, undefined, {
                onUploadProgress,
            }),
        onSuccess: (data, { clientId }) => {
            // Invalidate term bases query for this client to refresh the list
            queryClient.invalidateQueries({
                queryKey: ['term-bases', clientId],
            });
        },
    });
};

// Hook for updating term base with configuration
export const useUpdateTermBaseWithConfig = () => {
    const queryClient = useQueryClient();

    return useMutation<
        UpdateTermBaseResponse,
        Error,
        { clientId: number; termBaseId: number; payload: UpdateTermBasePayload }
    >({
        mutationFn: ({ clientId, termBaseId, payload }) =>
            updateTermBaseWithConfig(clientId, termBaseId, payload),
        onSuccess: (data, { clientId }) => {
            // Invalidate term bases query for this client to refresh the list
            queryClient.invalidateQueries({
                queryKey: ['term-bases', clientId],
            });
            // Invalidate specific term base query
            queryClient.invalidateQueries({
                queryKey: ['term-base', clientId, data.data.id],
            });
        },
    });
};

// Hook for getting list of term bases with search and pagination
export const useTermBases = (
    clientId: number,
    params?: {
        search?: string;
        page?: number;
        page_size?: number;
    }
) => {
    return useQuery({
        queryKey: ['term-bases', clientId, params],
        queryFn: () => getTermBasesList(clientId, params),
        placeholderData: (previousData) => previousData,
        staleTime: 5 * 60 * 1000,
        gcTime: 10 * 60 * 1000,
        enabled: !!clientId,
        select: (response: TermBaseListResponse) => ({
            termBases: response.data || [],
            pagination: response.pagination,
            status: response.status,
            message: response.message,
        }),
    });
};

// Hook for getting a specific term base by ID
export const useTermBase = (clientId: number, termBaseId: number) => {
    return useQuery({
        queryKey: ['term-base', clientId, termBaseId],
        queryFn: () => getTermBaseById(clientId, termBaseId),
        placeholderData: (previousData) => previousData,
        staleTime: 5 * 60 * 1000,
        gcTime: 10 * 60 * 1000,
        enabled: !!clientId && !!termBaseId,
        select: (response: TermBaseDetailResponse) => ({
            termBase: response.data,
            status: response.status,
            message: response.message,
        }),
    });
};

// Hook for updating term base (full update using PUT)
export const useUpdateTermBase = () => {
    const queryClient = useQueryClient();

    return useMutation<
        TermBaseDetailResponse,
        Error,
        { clientId: number; termBaseId: number; payload: UpdateTermBaseFullPayload }
    >({
        mutationFn: ({ clientId, termBaseId, payload }) =>
            updateTermBaseFull(clientId, termBaseId, payload),
        onSuccess: (data, { clientId, termBaseId }) => {
            // Invalidate term bases list query
            queryClient.invalidateQueries({
                queryKey: ['term-bases', clientId],
            });
            // Invalidate specific term base query
            queryClient.invalidateQueries({
                queryKey: ['term-base', clientId, termBaseId],
            });
        },
    });
};

// Hook for deleting a term base
export const useDeleteTermBase = () => {
    const queryClient = useQueryClient();

    return useMutation<
        DeleteTermBaseResponse,
        Error,
        { clientId: number; termBaseId: number }
    >({
        mutationFn: ({ clientId, termBaseId }) =>
            deleteTermBaseById(clientId, termBaseId),
        onSuccess: (data, { clientId, termBaseId }) => {
            // Invalidate term bases list query
            queryClient.invalidateQueries({
                queryKey: ['term-bases', clientId],
            });
            // Remove specific term base query from cache
            queryClient.removeQueries({
                queryKey: ['term-base', clientId, termBaseId],
            });
        },
    });
};

export const useToggleTermBaseDefault = () => {
    const queryClient = useQueryClient();

    return useMutation({
        mutationFn: ({
            clientId,
            termBaseId,
        }: {
            clientId: number;
            termBaseId: number;
        }) => toggleTermBaseDefault(clientId, termBaseId),
        // Optimistic update: flip the row's `is_default` in cache immediately;
        // if we're promoting it, demote any other default in the same client
        // scope so the star moves instead of duplicating. Rolled back in
        // onError, reconciled with the server in onSettled.
        onMutate: async ({ clientId, termBaseId }) => {
            const listKey = ['term-bases', clientId];
            await queryClient.cancelQueries({ queryKey: listKey });

            const previous = queryClient.getQueriesData<TermBaseListResponse>({
                queryKey: listKey,
            });

            queryClient.setQueriesData<TermBaseListResponse>(
                { queryKey: listKey },
                (old) => {
                    if (!old) return old;
                    const items = old.data ?? [];
                    const target = items.find((it) => it.id === termBaseId);
                    if (!target) return old;
                    const promoting = !target.is_default;
                    return {
                        ...old,
                        data: items.map((it) => {
                            if (it.id === termBaseId) {
                                return { ...it, is_default: promoting };
                            }
                            if (promoting && it.is_default) {
                                return { ...it, is_default: false };
                            }
                            return it;
                        }),
                    };
                }
            );

            return { previous };
        },
        onError: (_err, _vars, context) => {
            context?.previous?.forEach(([key, data]) => {
                queryClient.setQueryData(key, data);
            });
        },
        onSettled: (_data, _err, { clientId, termBaseId }) => {
            queryClient.invalidateQueries({
                queryKey: ['term-bases', clientId],
            });
            queryClient.invalidateQueries({
                queryKey: ['term-base', clientId, termBaseId],
            });
        },
    });
};
