export type TaxonomyOrigin = "system" | "custom";

export interface TaxonomySubcategory {
  id: number;
  name: string;
  origin: TaxonomyOrigin;
}

export interface TaxonomyCategory {
  id: number;
  name: string;
  origin: TaxonomyOrigin;
  subcategories: TaxonomySubcategory[];
}
