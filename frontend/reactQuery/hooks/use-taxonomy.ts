import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  CreateCategoryPayload,
  createTaxonomyCategory,
  createTaxonomySubcategory,
  deleteTaxonomyCategory,
  deleteTaxonomySubcategory,
  listTaxonomyCategories,
  renameTaxonomyCategory,
  renameTaxonomySubcategory,
  resetTaxonomyToDefaults,
} from "@/services/taxonomyService";
import type {
  TaxonomyCategory,
  TaxonomySubcategory,
} from "@/types/taxonomy";

export const taxonomyKeys = {
  all: ["taxonomy"] as const,
  byClient: (clientId: number) =>
    ["taxonomy", "client", clientId] as const,
};

export const useTaxonomyCategories = (clientId: number | null | undefined) => {
  return useQuery<TaxonomyCategory[], Error>({
    queryKey: taxonomyKeys.byClient(Number(clientId ?? 0)),
    queryFn: () => listTaxonomyCategories(Number(clientId)),
    enabled: typeof clientId === "number" && clientId > 0,
    staleTime: 5 * 60 * 1000,
    gcTime: 10 * 60 * 1000,
  });
};

const invalidate = (
  qc: ReturnType<typeof useQueryClient>,
  clientId: number,
) => qc.invalidateQueries({ queryKey: taxonomyKeys.byClient(clientId) });

export const useCreateTaxonomyCategory = () => {
  const qc = useQueryClient();
  return useMutation<
    TaxonomyCategory,
    Error,
    { clientId: number; payload: CreateCategoryPayload }
  >({
    mutationFn: ({ clientId, payload }) =>
      createTaxonomyCategory(clientId, payload),
    onSuccess: (_data, { clientId }) => invalidate(qc, clientId),
  });
};

export const useRenameTaxonomyCategory = () => {
  const qc = useQueryClient();
  return useMutation<
    TaxonomyCategory,
    Error,
    { clientId: number; categoryId: number; name: string }
  >({
    mutationFn: ({ clientId, categoryId, name }) =>
      renameTaxonomyCategory(clientId, categoryId, name),
    onSuccess: (_data, { clientId }) => invalidate(qc, clientId),
  });
};

export const useDeleteTaxonomyCategory = () => {
  const qc = useQueryClient();
  return useMutation<
    void,
    Error,
    { clientId: number; categoryId: number }
  >({
    mutationFn: ({ clientId, categoryId }) =>
      deleteTaxonomyCategory(clientId, categoryId),
    onSuccess: (_data, { clientId }) => invalidate(qc, clientId),
  });
};

export const useCreateTaxonomySubcategory = () => {
  const qc = useQueryClient();
  return useMutation<
    TaxonomySubcategory,
    Error,
    { clientId: number; categoryId: number; name: string }
  >({
    mutationFn: ({ clientId, categoryId, name }) =>
      createTaxonomySubcategory(clientId, categoryId, name),
    onSuccess: (_data, { clientId }) => invalidate(qc, clientId),
  });
};

export const useRenameTaxonomySubcategory = () => {
  const qc = useQueryClient();
  return useMutation<
    TaxonomySubcategory,
    Error,
    {
      clientId: number;
      categoryId: number;
      subcategoryId: number;
      name: string;
    }
  >({
    mutationFn: ({ clientId, categoryId, subcategoryId, name }) =>
      renameTaxonomySubcategory(clientId, categoryId, subcategoryId, name),
    onSuccess: (_data, { clientId }) => invalidate(qc, clientId),
  });
};

export const useDeleteTaxonomySubcategory = () => {
  const qc = useQueryClient();
  return useMutation<
    void,
    Error,
    { clientId: number; categoryId: number; subcategoryId: number }
  >({
    mutationFn: ({ clientId, categoryId, subcategoryId }) =>
      deleteTaxonomySubcategory(clientId, categoryId, subcategoryId),
    onSuccess: (_data, { clientId }) => invalidate(qc, clientId),
  });
};

export const useResetTaxonomy = () => {
  const qc = useQueryClient();
  return useMutation<TaxonomyCategory[], Error, { clientId: number }>({
    mutationFn: ({ clientId }) => resetTaxonomyToDefaults(clientId),
    onSuccess: (_data, { clientId }) => invalidate(qc, clientId),
  });
};
