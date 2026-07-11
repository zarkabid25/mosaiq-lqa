import { apiRequest, apiRequestUpload, type UploadProgress } from './api'
import type { Resource as TermBase } from '@/types/resources'

// Backend response shapes
export type TermBaseItem = {
    id: number
    name: string
    source_language: { id: number; code: string; name: string } | null
    target_language: { id: number; code: string; name: string } | null
    is_processed: boolean
    is_saved: boolean
    file_name?: string | null
    total_entries?: number
    entry_count?: number
    src_header?: string | null
    trg_header?: string | null
    available_columns?: string[]
    created_by?: string | null
    created_at?: string | null
    updated_at?: string | null
    is_default?: boolean
}

/** A single term-base row as returned by the server */
export type TermBaseRow = {
    id: number
    source: string
    target: string
}

/**
 * Map a backend term base item to our UI Resource type.
 */
export function mapItemToResource(item: TermBaseItem): TermBase {
    return {
        id: item.id,
        name: item.name,
        uploadedBy: item.created_by || 'Unknown',
        uploadDate: item.created_at ? item.created_at.slice(0, 10) : '',
        status: item.is_saved || item.is_processed ? 'Active' : 'Processing',
        languages: [
            item.source_language?.name || '',
            item.target_language?.name || '',
        ].filter(Boolean),
        // map optional headers and saved flag into UI Resource
        srcHeader: item.src_header || null,
        trgHeader: item.trg_header || null,
        isSaved: Boolean(item.is_saved),
        isDefault: Boolean(item.is_default),
    }
}

/** Raw delete request — delete a term-base data entry by termBaseId and dataId */
export async function deleteTermBaseDataRaw(termBaseId: number, dataId: number, token?: string) {
    const url = `/term-base/${termBaseId}/data/${dataId}/`
    return apiRequest(url, 'DELETE', undefined, token) as Promise<{
        status?: string
        message?: string
        data?: any
        meta?: any
    }>
}

/**
 * Delete and return structured metadata from the server response.
 * Useful when the server returns `deleted_index`, `deleted_item`, or other details.
 */
export type DeleteTermBaseMeta = {
    ok: boolean
    deletedIndex?: number
    deletedItem?: any
    remainingEntries?: number
    message?: string
    raw?: any
}

export async function deleteTermBaseDataWithMeta(termBaseId: number, dataId: number, token?: string): Promise<DeleteTermBaseMeta> {
    const res = await deleteTermBaseDataRaw(termBaseId, dataId, token)
    const anyRes = res as any

    const message = anyRes?.message ?? (anyRes?.data?.message ?? undefined)

    // deleted_index may appear at top-level or under data
    const deletedIndex = (typeof anyRes?.deleted_index === 'number'
        ? anyRes.deleted_index
        : (typeof anyRes?.data?.deleted_index === 'number' ? anyRes.data.deleted_index : undefined)) as number | undefined

    // deleted_item may appear likewise
    const deletedItem = anyRes?.deleted_item ?? anyRes?.data?.deleted_item ?? undefined

    const remainingEntries = anyRes?.remaining_entries ?? anyRes?.data?.remaining_entries ?? undefined

    const ok = Boolean(
        (anyRes && (anyRes.status === 'success' || anyRes.status === 'ok')) ||
        (anyRes && anyRes.message && /deleted|success/i.test(String(anyRes.message))) ||
        (typeof deletedIndex === 'number') ||
        (anyRes.data && anyRes.data.deleted_index !== undefined)
    )

    return {
        ok,
        deletedIndex,
        deletedItem,
        remainingEntries,
        message,
        raw: anyRes,
    }
}

/** Raw request — update a specific term-base data row */
export async function updateTermBaseRowRaw(termBaseId: number, rowId: number, payload: Partial<{ source: string; target: string }>, token?: string) {
    const url = `/term-base/${termBaseId}/data/${rowId}/`
    return apiRequest(url, 'PATCH', payload, token) as Promise<any>
}

/** Convenience: update a row and return the updated TermBaseRow if available, otherwise boolean success */
export async function updateTermBaseRow(termBaseId: number, rowId: number, payload: Partial<{ source: string; target: string }>, token?: string): Promise<TermBaseRow | boolean> {
    const res = await updateTermBaseRowRaw(termBaseId, rowId, payload, token)
    const anyRes = res as any

    // If server returned an updated object in data or directly, try to map it
    const candidate = anyRes?.data ?? anyRes
    if (candidate && typeof candidate === 'object') {
        // server may return `id` or `index` (as in your example). Accept both.
        const rawId = candidate.id ?? candidate.index
        const id = typeof rawId === 'number' ? rawId : parseInt(rawId, 10)
        const source = candidate.source ?? candidate.src ?? candidate.source_text ?? candidate.term ?? payload.source ?? ''
        const target = candidate.target ?? candidate.trg ?? candidate.target_text ?? candidate.translation ?? payload.target ?? ''
        if (!Number.isNaN(id) && source && target) {
            return { id, source: String(source), target: String(target) }
        }
    }

    // Fallback: determine success via status/message flags
    const ok = Boolean(
        anyRes && (anyRes.status === 'success' || anyRes.status === 'ok' || anyRes.success === true) ||
        (anyRes && anyRes.message && /updated|success/i.test(String(anyRes.message)))
    )
    return ok
}

// New upload workflow types
export type UploadTermBaseFilesPayload = {
    file: File;
};

export type UploadTermBaseFilesResponse = {
    status: string;
    data: {
        term_base_id: number;
        available_columns: string[];
        needs_update: boolean;
        update_endpoint: string;
    };
};

export type UpdateTermBasePayload = {
    name?: string;
    source_language_id?: number;
    target_language_id?: number;
    src_header?: string;
    trg_header?: string;
    file?: File;
};

export type UpdateTermBaseResponse = {
    status: string;
    message: string;
    data: TermBaseItem & {
        file_replaced?: boolean;
    };
};

// List term bases response type
export type TermBaseListResponse = {
    status: string;
    message?: string;
    data: TermBaseItem[];
    pagination?: {
        current_page: number;
        page_size: number;
        total_pages: number;
        total_items: number;
        has_next: boolean;
        has_previous: boolean;
        next_page: number | null;
        previous_page: number | null;
    };
};

// Single term base response type
export type TermBaseDetailResponse = {
    status: string;
    message?: string;
    data: TermBaseItem;
};

// Full update term base payload (PUT)
export type UpdateTermBaseFullPayload = {
    name: string;
    source_language_id: number;
    target_language_id: number;
    src_header: string;
    trg_header: string;
};

// Delete term base response type
export type DeleteTermBaseResponse = {
    status: string;
    message?: string;
    data?: any;
};

export type ToggleTermBaseDefaultResponse = {
    status: string;
    message: string;
    data: TermBaseItem;
};

/** Upload term base file and get available columns */
export async function uploadTermBaseFiles(
    clientId: number,
    payload: UploadTermBaseFilesPayload,
    token?: string,
    options?: {
        onUploadProgress?: (progress: UploadProgress) => void;
    }
): Promise<UploadTermBaseFilesResponse> {
    const formData = new FormData();
    formData.append('file', payload.file);

    const url = `/term-base/client/${clientId}/upload/`;
    return apiRequestUpload(url, 'POST', formData, {
        token,
        onUploadProgress: options?.onUploadProgress,
    }) as Promise<UploadTermBaseFilesResponse>;
}

/** Update term base with languages and headers */
export async function updateTermBaseWithConfig(
    clientId: number,
    termBaseId: number,
    payload: UpdateTermBasePayload,
    token?: string
): Promise<UpdateTermBaseResponse> {
    const url = `/term-base/client/${clientId}/term-bases/${termBaseId}/`;

    if (payload.file) {
        const formData = new FormData();
        formData.append('file', payload.file);
        if (payload.name) formData.append('name', payload.name);
        if (payload.source_language_id) formData.append('source_language_id', payload.source_language_id.toString());
        if (payload.target_language_id) formData.append('target_language_id', payload.target_language_id.toString());
        if (payload.src_header) formData.append('src_header', payload.src_header);
        if (payload.trg_header) formData.append('trg_header', payload.trg_header);

        return apiRequest(url, 'PATCH', formData, token) as Promise<UpdateTermBaseResponse>;
    }

    return apiRequest(url, 'PATCH', payload, token) as Promise<UpdateTermBaseResponse>;
}

/** Get list of term bases for a client with search and pagination */
export async function getTermBasesList(
    clientId: number,
    params?: {
        search?: string;
        page?: number;
        page_size?: number;
    },
    token?: string
): Promise<TermBaseListResponse> {
    const urlParams = new URLSearchParams();
    if (params?.search) urlParams.append('search', params.search);
    if (params?.page) urlParams.append('page', params.page.toString());
    if (params?.page_size) urlParams.append('page_size', params.page_size.toString());

    const queryString = urlParams.toString();
    const baseUrl = `/term-base/client/${clientId}/term-bases/`;
    const url = queryString ? `${baseUrl}?${queryString}` : baseUrl;

    return apiRequest(url, 'GET', undefined, token) as Promise<TermBaseListResponse>;
}

/** Get a specific term base by ID */
export async function getTermBaseById(
    clientId: number,
    termBaseId: number,
    token?: string
): Promise<TermBaseDetailResponse> {
    const url = `/term-base/client/${clientId}/term-bases/${termBaseId}/`;
    return apiRequest(url, 'GET', undefined, token) as Promise<TermBaseDetailResponse>;
}

/** Update term base (full update using PUT) */
export async function updateTermBaseFull(
    clientId: number,
    termBaseId: number,
    payload: UpdateTermBaseFullPayload,
    token?: string
): Promise<TermBaseDetailResponse> {
    const url = `/term-base/client/${clientId}/term-bases/${termBaseId}/`;
    return apiRequest(url, 'PUT', payload, token) as Promise<TermBaseDetailResponse>;
}

/** Delete a term base */
export async function deleteTermBaseById(
    clientId: number,
    termBaseId: number,
    token?: string
): Promise<DeleteTermBaseResponse> {
    const url = `/term-base/client/${clientId}/term-bases/${termBaseId}/`;
    return apiRequest(url, 'DELETE', undefined, token) as Promise<DeleteTermBaseResponse>;
}

export async function toggleTermBaseDefault(
    clientId: number,
    termBaseId: number,
    token?: string
): Promise<ToggleTermBaseDefaultResponse> {
    const url = `/term-base/client/${clientId}/term-bases/${termBaseId}/set-default/`;
    return apiRequest(url, 'PATCH', {}, token) as Promise<ToggleTermBaseDefaultResponse>;
}

export default {
    mapItemToResource,
    updateTermBaseRow,
    updateTermBaseRowRaw,
    deleteTermBaseDataWithMeta,
    uploadTermBaseFiles,
    updateTermBaseWithConfig,
    getTermBasesList,
    getTermBaseById,
    updateTermBaseFull,
    deleteTermBaseById,
    toggleTermBaseDefault,
}
