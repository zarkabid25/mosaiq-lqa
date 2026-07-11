import { apiRequest, apiRequestBlob } from './api'
import type { Framework, RepeatedErrorSeverityPolicy } from '@/types/quality'


/**
 * Fetch quality frameworks for a given client from the backend API.
 *
 * This returns server objects directly typed as `Framework` (we keep the
 * interface aligned with the server shape so no mapping is required).
 */
export async function getClientQualityFrameworks(
    clientId: number | string
): Promise<Framework[]> {
    const url = `/quality/clients/${clientId}/quality-frameworks`;
    const res: any = await apiRequest(url, 'GET');

    if (Array.isArray(res)) return res as Framework[];
    if (Array.isArray(res.frameworks)) return res.frameworks as Framework[];
    if (Array.isArray(res.data)) return res.data as Framework[];

    const candidates = ['frameworks', 'data', 'results', 'items'];
    for (const k of candidates) {
        if (res && Array.isArray((res as any)[k])) return (res as any)[k] as Framework[];
    }

    // Fallback: return empty array if nothing found
    return [];
}


export type CreateFrameworkPayload = {
    name: string
    severity_weights?: {
        neutral?: number
        minor?: number
        major?: number
        critical?: number
        [key: string]: number | undefined
    }
    repeated_error_severity_policy?: RepeatedErrorSeverityPolicy
    scoring_model?: string
    normalization_factor?: number
    pass_threshold?: number
    max_ept?: number
    is_default?: boolean
    // allow extra fields if needed
    [key: string]: any
}

/**
 * Create a new quality framework for the given client.
 * Sends the server-shaped payload (matches your provided curl body).
 */
export async function createClientQualityFramework(
    clientId: number | string,
    payload: CreateFrameworkPayload
): Promise<Framework> {
    const url = `/quality/clients/${clientId}/quality-frameworks`;
    const res: any = await apiRequest(url, 'POST', payload);

    // The server returns the created object; coerce to Framework
    return res as Framework;
}


export type ScoringModel = {
    key: string
    label: string
    formula_display?: string
    pass_condition?: string
    params?: string[]
}

export type NormalizationType = {
    key: string
    label: string
    formula_display?: string
}

export type QualityMetaResponse = {
    scoring_models: ScoringModel[]
    normalization_types: NormalizationType[]
}

export async function getQualityMeta(): Promise<QualityMetaResponse> {
    const url = `/quality/meta`;
    const res: any = await apiRequest(url, 'GET');
    return res as QualityMetaResponse;
}


/**
 * Delete a quality framework by id.
 * Calls DELETE /quality/quality-frameworks/:frameworkId
 */
export async function deleteClientQualityFramework(
    frameworkId: number | string
): Promise<{ success: boolean; message?: string }> {
    const url = `/quality/quality-frameworks/${frameworkId}`;
    // Use the blob-aware request helper so empty (204) responses don't cause a JSON parse error
    await apiRequestBlob(url, 'DELETE');
    return { success: true };
}


/**
 * Update a quality framework by id.
 * Calls PUT /quality/quality-frameworks/:frameworkId with server-shaped payload
 */
export async function updateClientQualityFramework(
    frameworkId: number | string,
    payload: Record<string, any>
): Promise<Framework> {
    const url = `/quality/quality-frameworks/${frameworkId}`;
    const res: any = await apiRequest(url, 'PUT', payload);

    // Enrich similar to other helpers so UI gets expected fields
    let modelLabel = (res as any).scoring_model ?? (res as any).model ?? "";
    let normLabel = (res as any).normalization_type ?? (res as any).normalization ?? "";
    try {
        const meta = await getQualityMeta();
        modelLabel = meta.scoring_models.find((s) => s.key === (res as any).scoring_model)?.label ?? modelLabel;
        normLabel = meta.normalization_types.find((n) => n.key === (res as any).normalization_type)?.label ?? normLabel;
    } catch (e) {
        // ignore
    }

    const enriched: Framework = {
        ...(res as any),
        summary: (res as any).description ?? (res as any).summary ?? "",
        model: modelLabel,
        normalization: normLabel,
        thresholds: {
            minPass: (res as any).pass_threshold ?? (res as any).thresholds?.minPass ?? 0,
            maxEPT: (res as any).max_ept ?? (res as any).thresholds?.maxEPT ?? 0,
        },
        status: (res as any).is_active === false ? "Inactive" : "Active",
        severity_weights: (res as any).severity_weights ?? (res as any).weights ?? { neutral: 0, minor: 0, major: 0, critical: 0 },
        repeated_error_severity_policy: (res as any).repeated_error_severity_policy ?? "neutral",
        isDefault: Boolean((res as any).is_default),
    } as Framework;

    return enriched;
}


/**
 * Mark a framework as default for the given client.
 * Calls the backend PATCH endpoint: /quality/clients/:clientId/quality-frameworks/:frameworkId/set-default
 * Returns the updated Framework object from the server.
 */
export async function setClientQualityFrameworkDefault(
    clientId: number | string,
    frameworkId: number | string
): Promise<Framework> {
    const url = `/quality/clients/${clientId}/quality-frameworks/${frameworkId}/set-default`;
    const res: any = await apiRequest(url, 'PATCH');

    // Try to enrich the server response so the UI gets the fields it expects
    // (summary, thresholds, model/normalization human labels, status, etc.)
    let modelLabel = (res as any).scoring_model ?? (res as any).model ?? "";
    let normLabel = (res as any).normalization_type ?? (res as any).normalization ?? "";
    try {
        const meta = await getQualityMeta();
        modelLabel = meta.scoring_models.find((s) => s.key === (res as any).scoring_model)?.label ?? modelLabel;
        normLabel = meta.normalization_types.find((n) => n.key === (res as any).normalization_type)?.label ?? normLabel;
    } catch (e) {
        // ignore meta lookup failures — return the raw values as fallback
    }

    const enriched: Framework = {
        ...(res as any),
        summary: (res as any).description ?? (res as any).summary ?? "",
        model: modelLabel,
        normalization: normLabel,
        thresholds: {
            minPass: (res as any).pass_threshold ?? (res as any).thresholds?.minPass ?? 0,
            maxEPT: (res as any).max_ept ?? (res as any).thresholds?.maxEPT ?? 0,
        },
        status: (res as any).is_active === false ? "Inactive" : "Active",
        severity_weights: (res as any).severity_weights ?? (res as any).weights ?? { neutral: 0, minor: 0, major: 0, critical: 0 },
        repeated_error_severity_policy: (res as any).repeated_error_severity_policy ?? "neutral",
        isDefault: Boolean((res as any).is_default),
    } as Framework;

    return enriched;
}
