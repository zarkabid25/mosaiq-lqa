import { apiRequest, apiRequestBlob } from "./api";
import type {
  TaxonomyCategory,
  TaxonomySubcategory,
} from "@/types/taxonomy";

const base = (clientId: number) => `/clients/${clientId}/taxonomy`;

const unwrap = <T>(res: any): T => (res?.data ?? res) as T;

export async function listTaxonomyCategories(
  clientId: number,
): Promise<TaxonomyCategory[]> {
  const res = await apiRequest<any>(`${base(clientId)}/categories/`, "GET");
  const data = unwrap<TaxonomyCategory[] | null>(res);
  return Array.isArray(data) ? data : [];
}

export interface CreateCategoryPayload {
  name: string;
  subcategories?: string[];
}

export async function createTaxonomyCategory(
  clientId: number,
  payload: CreateCategoryPayload,
): Promise<TaxonomyCategory> {
  const res = await apiRequest<any>(
    `${base(clientId)}/categories/`,
    "POST",
    payload,
  );
  return unwrap<TaxonomyCategory>(res);
}

export async function renameTaxonomyCategory(
  clientId: number,
  categoryId: number,
  name: string,
): Promise<TaxonomyCategory> {
  const res = await apiRequest<any>(
    `${base(clientId)}/categories/${categoryId}/`,
    "PATCH",
    { name },
  );
  return unwrap<TaxonomyCategory>(res);
}

export async function deleteTaxonomyCategory(
  clientId: number,
  categoryId: number,
): Promise<void> {
  // 204 responses include a JSON envelope; use the blob helper so fetch.json()
  // doesn't trip on backends that omit the body (see qualityService precedent).
  await apiRequestBlob(
    `${base(clientId)}/categories/${categoryId}/`,
    "DELETE",
  );
}

export async function createTaxonomySubcategory(
  clientId: number,
  categoryId: number,
  name: string,
): Promise<TaxonomySubcategory> {
  const res = await apiRequest<any>(
    `${base(clientId)}/categories/${categoryId}/subcategories/`,
    "POST",
    { name },
  );
  return unwrap<TaxonomySubcategory>(res);
}

export async function renameTaxonomySubcategory(
  clientId: number,
  categoryId: number,
  subcategoryId: number,
  name: string,
): Promise<TaxonomySubcategory> {
  const res = await apiRequest<any>(
    `${base(clientId)}/categories/${categoryId}/subcategories/${subcategoryId}/`,
    "PATCH",
    { name },
  );
  return unwrap<TaxonomySubcategory>(res);
}

export async function deleteTaxonomySubcategory(
  clientId: number,
  categoryId: number,
  subcategoryId: number,
): Promise<void> {
  await apiRequestBlob(
    `${base(clientId)}/categories/${categoryId}/subcategories/${subcategoryId}/`,
    "DELETE",
  );
}

export async function resetTaxonomyToDefaults(
  clientId: number,
): Promise<TaxonomyCategory[]> {
  const res = await apiRequest<any>(`${base(clientId)}/reset/`, "POST");
  const data = unwrap<TaxonomyCategory[] | null>(res);
  return Array.isArray(data) ? data : [];
}
