export type Resource = {
    id: number;
    name: string;
    uploadedBy: string;
    uploadDate: string; // YYYY-MM-DD
    status: "Active" | "Inactive" | "Processing" | "Archived";
    // languages represented as human-readable names (e.g. "English", "French")
    languages: string[];
    // optional markdown content for style guides / term-base descriptions
    content?: string;
    // optional term-base specific metadata
    srcHeader?: string | null;
    trgHeader?: string | null;
    isSaved?: boolean;
    isDefault?: boolean;
};

// Future: add ResourceCategory, pagination types, and API response shapes here.
