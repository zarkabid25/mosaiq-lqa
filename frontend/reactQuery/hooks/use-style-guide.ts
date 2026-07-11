import { useMutation, useQueryClient, useQuery } from '@tanstack/react-query';
import {
    getClientStyleGuides,
    getClientStyleGuidesAsResources,
    StyleGuideListResponse,
    getSingleStyleGuide,
    SingleStyleGuideResponse,
    uploadStyleGuideFiles,
    UploadStyleGuideFilesPayload,
    UploadStyleGuideFilesResponse,
    updateStyleGuide,
    UpdateStyleGuidePayload,
    UpdateStyleGuideResponse,
    deleteStyleGuide,
    DeleteStyleGuideResponse,
    toggleStyleGuideDefault,
    ToggleStyleGuideDefaultResponse,
} from '@/services/styleGuideService';
import type { UploadProgress } from '@/services/api';
import type { Resource } from '@/types/resources';

// Hook for fetching style guides
export const useClientStyleGuides = (
    clientId: number,
    params?: {
        search?: string;
        page?: number;
        page_size?: number;
    }
) => {
    return useQuery<StyleGuideListResponse>({
        queryKey: ['style-guides', clientId, params],
        queryFn: () => getClientStyleGuides(clientId, params),
        enabled: !!clientId,
    });
};

// Hook for fetching style guides as Resource[] (for backward compatibility)
export const useClientStyleGuidesAsResources = (
    clientId: number,
    params?: {
        search?: string;
        page?: number;
        page_size?: number;
    }
) => {
    return useQuery<Resource[]>({
        queryKey: ['style-guides-resources', clientId, params],
        queryFn: () => getClientStyleGuidesAsResources(clientId, params),
        enabled: !!clientId,
    });
};

// Hook for fetching single style guide
export const useSingleStyleGuide = (
    clientId: number,
    styleGuideId: number,
    enabled: boolean = true
) => {
    return useQuery<SingleStyleGuideResponse>({
        queryKey: ['style-guide', clientId, styleGuideId],
        queryFn: () => getSingleStyleGuide(clientId, styleGuideId),
        enabled: enabled && !!clientId && !!styleGuideId,
    });
};

// Hook for uploading style guide files
export const useUploadStyleGuideFiles = () => {
    const queryClient = useQueryClient();

    return useMutation<
        UploadStyleGuideFilesResponse,
        Error,
        {
            clientId: number;
            payload: UploadStyleGuideFilesPayload;
            onUploadProgress?: (progress: UploadProgress) => void;
        }
    >({
        mutationFn: ({ clientId, payload, onUploadProgress }) =>
            uploadStyleGuideFiles(clientId, payload, undefined, {
                onUploadProgress,
            }),
        onSuccess: (data, { clientId }) => {
            // Invalidate style guides query for this client to refresh the list
            queryClient.invalidateQueries({
                queryKey: ['style-guides', clientId],
            });
        },
    });
};

// Hook for updating style guide
export const useUpdateStyleGuide = () => {
    const queryClient = useQueryClient();

    return useMutation<
        UpdateStyleGuideResponse,
        Error,
        { clientId: number; styleGuideId: number; payload: UpdateStyleGuidePayload }
    >({
        mutationFn: ({ clientId, styleGuideId, payload }) =>
            updateStyleGuide(clientId, styleGuideId, payload),
        onSuccess: (data, { clientId, styleGuideId }) => {
            // Invalidate style guides query for this client to refresh the list
            queryClient.invalidateQueries({
                queryKey: ['style-guides', clientId],
            });
            queryClient.invalidateQueries({
                queryKey: ['style-guides-resources', clientId],
            });
            // Invalidate the single style guide cache so re-opening the edit
            // modal fetches the latest content instead of showing stale text.
            queryClient.invalidateQueries({
                queryKey: ['style-guide', clientId, styleGuideId],
            });
        },
    });
};

// Hook for deleting style guide
export const useDeleteStyleGuide = () => {
    const queryClient = useQueryClient();

    return useMutation<
        DeleteStyleGuideResponse,
        Error,
        { clientId: number; styleGuideId: number }
    >({
        mutationFn: ({ clientId, styleGuideId }) =>
            deleteStyleGuide(clientId, styleGuideId),
        onSuccess: (data, { clientId }) => {
            // Invalidate style guides queries for this client to refresh the list
            queryClient.invalidateQueries({
                queryKey: ['style-guides', clientId],
            });
            queryClient.invalidateQueries({
                queryKey: ['style-guides-resources', clientId],
            });
        },
    });
};

export const useToggleStyleGuideDefault = () => {
    const queryClient = useQueryClient();

    return useMutation({
        mutationFn: ({
            clientId,
            styleGuideId,
        }: {
            clientId: number;
            styleGuideId: number;
        }) => toggleStyleGuideDefault(clientId, styleGuideId),
        // Optimistic update: flip the row's default flag in both the raw
        // paginated cache and the Resource[]-shaped cache the resources tab
        // reads. If we're promoting, demote any other default in the same
        // client scope so the star moves instead of duplicating.
        onMutate: async ({ clientId, styleGuideId }) => {
            const rawKey = ['style-guides', clientId];
            const resourcesKey = ['style-guides-resources', clientId];

            await Promise.all([
                queryClient.cancelQueries({ queryKey: rawKey }),
                queryClient.cancelQueries({ queryKey: resourcesKey }),
            ]);

            const previousRaw = queryClient.getQueriesData<StyleGuideListResponse>({
                queryKey: rawKey,
            });
            const previousResources = queryClient.getQueriesData<Resource[]>({
                queryKey: resourcesKey,
            });

            // Resolve "promoting" from whichever cache has the row first so
            // both writes agree, even if one cache is empty.
            const rawTarget = previousRaw
                .flatMap(([, data]) => data?.data ?? [])
                .find((it) => it.id === styleGuideId);
            const resourceTarget = previousResources
                .flatMap(([, data]) => data ?? [])
                .find((r) => Number(r.id) === styleGuideId);
            const wasDefault = Boolean(
                rawTarget?.is_default ?? resourceTarget?.isDefault
            );
            const promoting = !wasDefault;

            queryClient.setQueriesData<StyleGuideListResponse>(
                { queryKey: rawKey },
                (old) => {
                    if (!old) return old;
                    return {
                        ...old,
                        data: (old.data ?? []).map((it) => {
                            if (it.id === styleGuideId) {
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

            queryClient.setQueriesData<Resource[]>(
                { queryKey: resourcesKey },
                (old) => {
                    if (!old) return old;
                    return old.map((r) => {
                        if (Number(r.id) === styleGuideId) {
                            return { ...r, isDefault: promoting };
                        }
                        if (promoting && r.isDefault) {
                            return { ...r, isDefault: false };
                        }
                        return r;
                    });
                }
            );

            return { previousRaw, previousResources };
        },
        onError: (_err, _vars, context) => {
            context?.previousRaw?.forEach(([key, data]) => {
                queryClient.setQueryData(key, data);
            });
            context?.previousResources?.forEach(([key, data]) => {
                queryClient.setQueryData(key, data);
            });
        },
        onSettled: (_data, _err, { clientId }) => {
            queryClient.invalidateQueries({
                queryKey: ['style-guides', clientId],
            });
            queryClient.invalidateQueries({
                queryKey: ['style-guides-resources', clientId],
            });
        },
    });
};
