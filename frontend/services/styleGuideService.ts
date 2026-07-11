import { apiRequest, apiRequestUpload, type UploadProgress } from './api'
import type { Resource as StyleGuide } from '@/types/resources'

// Backend response shapes - keep flexible as server shape may vary
export type StyleGuideItem = {
    id: number
    name: string
    // optional language fields — server may provide an array or source/target
    languages?: Array<{ id?: number; code?: string; name?: string }> | null
    source_language?: { id?: number; code?: string; name?: string } | null
    target_language?: { id?: number; code?: string; name?: string } | null
    is_processed?: boolean
    is_saved?: boolean
    created_by?: string | null
    created_at?: string | null
    updated_at?: string | null
    // any other status flags
    status?: string | null
    is_default?: boolean
}

// New paginated style guide types
export type PaginatedStyleGuideItem = {
    id: number;
    name: string;
    source_language: {
        id: number;
        code: string;
        name: string;
    };
    target_language: {
        id: number;
        code: string;
        name: string;
    };
    client_name: string;
    is_processed: boolean;
    is_saved: boolean;
    is_multi_file: boolean;
    created_at: string;
    updated_at: string;
    created_by: string;
    entry_count: number;
    is_default?: boolean;
};

export type StyleGuidePagination = {
    current_page: number;
    page_size: number;
    total_pages: number;
    total_items: number;
    has_next: boolean;
    has_previous: boolean;
};

export type StyleGuideListResponse = {
    status: string;
    message: string;
    data: PaginatedStyleGuideItem[];
    pagination: StyleGuidePagination;
};

export type StyleGuideListPayload = {
    client_id?: number
    client_name?: string
    style_guides?: StyleGuideItem[]
    count?: number
}

/** Get paginated style guides for a client */
export async function getClientStyleGuides(
    clientId: number,
    params?: {
        search?: string;
        page?: number;
        page_size?: number;
    },
    token?: string
): Promise<StyleGuideListResponse> {
    const urlParams = new URLSearchParams();
    if (params?.search) urlParams.append('search', params.search);
    if (params?.page) urlParams.append('page', params.page.toString());
    if (params?.page_size) urlParams.append('page_size', params.page_size.toString());

    const queryString = urlParams.toString();
    const url = `/style-guide/client/${clientId}/style-guides/${queryString ? `?${queryString}` : ''}`;

    return apiRequest(url, 'GET', undefined, token) as Promise<StyleGuideListResponse>;
}

function extractLanguages(item: StyleGuideItem): string[] {
    // Prefer explicit languages array
    if (Array.isArray(item.languages) && item.languages.length > 0) {
        return item.languages.map((l) => l?.name || l?.code || '').filter(Boolean)
    }

    // Fallback to source/target pair
    const src = item.source_language?.name || item.source_language?.code
    const trg = item.target_language?.name || item.target_language?.code
    const pair = [src, trg].filter(Boolean) as string[]
    if (pair.length > 0) return pair

    // Last resort: use status or name of the item as a single-language placeholder
    return []
}

function mapItemToResource(item: StyleGuideItem): StyleGuide {
    return {
        id: item.id,
        name: item.name,
        uploadedBy: item.created_by || 'Unknown',
        uploadDate: item.created_at ? item.created_at.slice(0, 10) : '',
        // infer status from is_saved / is_processed like termBaseService
        status: item.is_saved || item.is_processed ? 'Active' : 'Processing',
        languages: extractLanguages(item),
        isDefault: Boolean(item.is_default),
    }
}

function mapPaginatedItemToResource(item: PaginatedStyleGuideItem): StyleGuide {
    return {
        id: item.id,
        name: item.name,
        uploadedBy: item.created_by || 'Unknown',
        uploadDate: item.created_at ? item.created_at.slice(0, 10) : '',
        status: item.is_saved || item.is_processed ? 'Active' : 'Processing',
        languages: [
            item.source_language?.name || item.source_language?.code || '',
            item.target_language?.name || item.target_language?.code || ''
        ].filter(Boolean),
        isDefault: Boolean(item.is_default),
    }
}

/** Get style guides as Resource[] for backward compatibility */
export async function getClientStyleGuidesAsResources(
    clientId: number,
    params?: {
        search?: string;
        page?: number;
        page_size?: number;
    },
    token?: string
): Promise<StyleGuide[]> {
    const response = await getClientStyleGuides(clientId, params, token);
    return response.data.map(mapPaginatedItemToResource);
}

/** Delete style guide with client context */
export async function deleteStyleGuide(
    clientId: number,
    styleGuideId: number,
    token?: string
): Promise<DeleteStyleGuideResponse> {
    const url = `/style-guide/client/${clientId}/style-guides/${styleGuideId}/`;
    return apiRequest(url, 'DELETE', undefined, token) as Promise<DeleteStyleGuideResponse>;
}

/** Update style guide with PATCH */
export async function updateStyleGuide(
    clientId: number,
    styleGuideId: number,
    payload: UpdateStyleGuidePayload,
    token?: string
): Promise<UpdateStyleGuideResponse> {
    const url = `/style-guide/client/${clientId}/style-guides/${styleGuideId}/`;
    return apiRequest(url, 'PATCH', payload, token) as Promise<UpdateStyleGuideResponse>;
}

/** Get single style guide details */
export async function getSingleStyleGuide(
    clientId: number,
    styleGuideId: number,
    token?: string
): Promise<SingleStyleGuideResponse> {
    const url = `/style-guide/client/${clientId}/style-guides/${styleGuideId}/`;
    return apiRequest(url, 'GET', undefined, token) as Promise<SingleStyleGuideResponse>;
}

// New API types for the upload workflow
export type UploadStyleGuideFilesPayload = {
    files: File[];
    source_language_id?: number;
    target_language_id?: number;
    name?: string;
};

export type UploadStyleGuideFilesResponse = {
    status: string;
    message: string;
    data: {
        style_guide_id: number;
        name: string;
        file_count: number;
        extracted_text: string;
        text_length: number;
        files: Array<{ name: string }>;
        is_multi_file: boolean;
        status: string;
        is_processed: boolean;
        source_language_id: number | null;
        target_language_id: number | null;
        needs_update: boolean;
        update_endpoint: string;
    };
};

export type UpdateStyleGuidePayload = {
    name: string;
    source_language_id: number;
    target_language_id: number;
    content_backup?: string;
    is_processed?: boolean;
    is_saved?: boolean;
    is_multi_file?: boolean;
    raw_content?: string;
};

export type UpdateStyleGuideResponse = {
    status: string;
    message: string;
    data: {
        id: number;
        name: string;
        source_language_id: number;
        target_language_id: number;
        content_backup?: string;
        is_processed: boolean;
        is_saved: boolean;
        is_multi_file: boolean;
        raw_content?: string;
        updated_at: string;
    };
};

export type DeleteStyleGuideResponse = {
    status: string;
    message: string;
    data: null;
    meta: {
        timestamp: string;
        request_id: string;
        version: string;
    };
};

export type ToggleStyleGuideDefaultResponse = {
    status: string;
    message: string;
    data: PaginatedStyleGuideItem;
};

export type SingleStyleGuideResponse = {
    status: string;
    message: string;
    data: {
        id: number;
        name: string;
        source_language: {
            id: number;
            code: string;
            name: string;
        };
        target_language: {
            id: number;
            code: string;
            name: string;
        };
        client_name: string;
        is_processed: boolean;
        is_saved: boolean;
        is_multi_file: boolean;
        content_backup: string | null;
        processing_error: string | null;
        raw_content: string | null;
        created_at: string;
        updated_at: string;
        created_by: string;
        entry_count: number;
    };
};

/** Upload style guide files and get extracted text */
export async function uploadStyleGuideFiles(
    clientId: number,
    payload: UploadStyleGuideFilesPayload,
    token?: string,
    options?: {
        onUploadProgress?: (progress: UploadProgress) => void;
    }
): Promise<UploadStyleGuideFilesResponse> {
    const formData = new FormData();

    // Add files to form data
    payload.files.forEach((file, index) => {
        formData.append('files', file);
    });

    // Add optional fields
    if (payload.source_language_id) {
        formData.append('source_language_id', payload.source_language_id.toString());
    }
    if (payload.target_language_id) {
        formData.append('target_language_id', payload.target_language_id.toString());
    }
    if (payload.name) {
        formData.append('name', payload.name);
    }

    const url = `/style-guide/client/${clientId}/upload/`;
    return apiRequestUpload(url, 'POST', formData, {
        token,
        onUploadProgress: options?.onUploadProgress,
    }) as Promise<UploadStyleGuideFilesResponse>;
}

export async function toggleStyleGuideDefault(
    clientId: number,
    styleGuideId: number,
    token?: string
): Promise<ToggleStyleGuideDefaultResponse> {
    const url = `/style-guide/client/${clientId}/style-guides/${styleGuideId}/set-default/`;
    return apiRequest(url, 'PATCH', {}, token) as Promise<ToggleStyleGuideDefaultResponse>;
}

export default {
    getClientStyleGuides,
    getClientStyleGuidesAsResources,
    getSingleStyleGuide,
    uploadStyleGuideFiles,
    updateStyleGuide,
    deleteStyleGuide,
    toggleStyleGuideDefault,
}
