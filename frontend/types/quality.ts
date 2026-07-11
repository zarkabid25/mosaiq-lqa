export type Thresholds = {
    minPass?: number;
    maxEPT?: number;
}

export type RepeatedErrorSeverityPolicy = "neutral" | "original";

export type Framework = {
    id: number;
    // Server-side fields (kept so frontend can work directly with server payload)
    client_id?: number;
    name: string;
    // server 'description' maps to UI's 'summary'
    summary?: string;
    description?: string | null;
    // severity weights sent by server
    severity_weights?: {
        major?: number;
        minor?: number;
        neutral?: number;
        critical?: number;
        [key: string]: number | undefined;
    };
    repeated_error_severity_policy?: RepeatedErrorSeverityPolicy;
    // scoring / model fields
    model?: string;
    scoring_model?: string;
    // normalization fields
    normalization?: string;
    normalization_type?: string;
    normalization_factor?: number;
    // thresholds: keep UI-friendly nested shape (required for UI components)
    thresholds: Thresholds;
    // server scalar thresholds (also present for convenience)
    pass_threshold?: number;
    max_ept?: number;
    // active / status flags
    status?: string;
    is_active?: boolean;
    // default flag (server uses is_default)
    isDefault?: boolean;
    is_default?: boolean;
    // timestamps
    created_at?: string;
    updated_at?: string;
}
