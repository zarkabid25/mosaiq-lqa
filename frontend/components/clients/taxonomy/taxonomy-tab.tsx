"use client";

import { useMemo, useState } from "react";
import { Loader2, Plus, Search, RotateCcw } from "lucide-react";
import { toast } from "@/lib/toast";
import type { TaxonomyCategory } from "@/types/taxonomy";
import {
  useCreateTaxonomyCategory,
  useCreateTaxonomySubcategory,
  useDeleteTaxonomyCategory,
  useDeleteTaxonomySubcategory,
  useRenameTaxonomyCategory,
  useRenameTaxonomySubcategory,
  useResetTaxonomy,
  useTaxonomyCategories,
} from "@/reactQuery/hooks/use-taxonomy";
import { ConfirmationModal } from "@/components/clients/confirmation-modal";
import { AddCategoryModal } from "./add-category-modal";
import { DeleteCategoryModal } from "./delete-category-modal";
import { TaxonomyCategoryRow } from "./taxonomy-category-row";

interface TaxonomyTabProps {
  clientId: number;
}

export function TaxonomyTab({ clientId }: TaxonomyTabProps) {
  const { data, isLoading, isError, error } = useTaxonomyCategories(clientId);
  const categories: TaxonomyCategory[] = data ?? [];

  const createCategory = useCreateTaxonomyCategory();
  const renameCategory = useRenameTaxonomyCategory();
  const deleteCategory = useDeleteTaxonomyCategory();
  const createSubcategory = useCreateTaxonomySubcategory();
  const renameSubcategory = useRenameTaxonomySubcategory();
  const deleteSubcategory = useDeleteTaxonomySubcategory();
  const resetTaxonomy = useResetTaxonomy();

  const [query, setQuery] = useState("");
  const [expandedIds, setExpandedIds] = useState<Set<number>>(() => new Set());
  const [addOpen, setAddOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<TaxonomyCategory | null>(
    null,
  );
  const [resetConfirmOpen, setResetConfirmOpen] = useState(false);

  const normalizedQuery = query.trim().toLowerCase();

  const filteredCategories = useMemo(() => {
    if (!normalizedQuery) return categories;
    return categories.filter((c) => {
      if (c.name.toLowerCase().includes(normalizedQuery)) return true;
      return c.subcategories.some((s) =>
        s.name.toLowerCase().includes(normalizedQuery),
      );
    });
  }, [categories, normalizedQuery]);

  const isExpanded = (id: number) => {
    if (normalizedQuery) {
      const cat = categories.find((c) => c.id === id);
      if (
        cat &&
        cat.subcategories.some((s) =>
          s.name.toLowerCase().includes(normalizedQuery),
        )
      ) {
        return true;
      }
    }
    return expandedIds.has(id);
  };

  const toggleExpanded = (id: number) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleAddCategory = (input: {
    name: string;
    subcategories: string[];
  }) => {
    createCategory.mutate(
      { clientId, payload: input },
      {
        onSuccess: (created) => {
          setExpandedIds((prev) => new Set(prev).add(created.id));
          setAddOpen(false);
          toast.success(`Category "${created.name}" added`);
        },
        onError: (err) => {
          toast.error(err.message || "Failed to add category");
        },
      },
    );
  };

  const handleRenameCategory = (id: number, nextName: string) => {
    const prev = categories.find((c) => c.id === id);
    if (!prev || prev.name === nextName) return;
    renameCategory.mutate(
      { clientId, categoryId: id, name: nextName },
      {
        onSuccess: (updated) => {
          toast.success(`Category "${prev.name}" renamed to "${updated.name}"`);
        },
        onError: (err) => {
          toast.error(err.message || "Failed to rename category");
        },
      },
    );
  };

  const handleDeleteCategory = (id: number) => {
    const cat = categories.find((c) => c.id === id);
    if (!cat) return;
    deleteCategory.mutate(
      { clientId, categoryId: id },
      {
        onSuccess: () => {
          setExpandedIds((prev) => {
            const next = new Set(prev);
            next.delete(id);
            return next;
          });
          toast.success(`Category "${cat.name}" deleted`);
        },
        onError: (err) => {
          toast.error(err.message || "Failed to delete category");
        },
      },
    );
  };

  const handleAddSubcategory = (categoryId: number, name: string) => {
    createSubcategory.mutate(
      { clientId, categoryId, name },
      {
        onSuccess: (created) => {
          toast.success(`Subcategory "${created.name}" added`);
        },
        onError: (err) => {
          toast.error(err.message || "Failed to add subcategory");
        },
      },
    );
  };

  const handleRenameSubcategory = (
    categoryId: number,
    subId: number,
    nextName: string,
  ) => {
    const cat = categories.find((c) => c.id === categoryId);
    const sub = cat?.subcategories.find((s) => s.id === subId);
    if (!sub || sub.name === nextName) return;
    renameSubcategory.mutate(
      { clientId, categoryId, subcategoryId: subId, name: nextName },
      {
        onSuccess: (updated) => {
          toast.success(
            `Subcategory "${sub.name}" renamed to "${updated.name}"`,
          );
        },
        onError: (err) => {
          toast.error(err.message || "Failed to rename subcategory");
        },
      },
    );
  };

  const handleDeleteSubcategory = (categoryId: number, subId: number) => {
    const cat = categories.find((c) => c.id === categoryId);
    const sub = cat?.subcategories.find((s) => s.id === subId);
    if (!sub) return;
    deleteSubcategory.mutate(
      { clientId, categoryId, subcategoryId: subId },
      {
        onSuccess: () => {
          toast.success(`Subcategory "${sub.name}" deleted`);
        },
        onError: (err) => {
          toast.error(err.message || "Failed to delete subcategory");
        },
      },
    );
  };

  const handleResetToDefaults = () => {
    resetTaxonomy.mutate(
      { clientId },
      {
        onSuccess: () => {
          setExpandedIds(new Set());
          setResetConfirmOpen(false);
          toast.success("Taxonomy reset to defaults");
        },
        onError: (err) => {
          toast.error(err.message || "Failed to reset taxonomy");
        },
      },
    );
  };

  const existingCategoryNames = categories.map((c) => c.name);

  return (
    <div
      className="flex flex-col rounded-[12px] border border-[#ECECEE] bg-white"
      style={{ fontFamily: "Inter, sans-serif" }}
    >
      {/* Header */}
      <div className="flex flex-row items-start justify-between gap-4 px-5 pt-5 pb-4">
        <div className="flex flex-col gap-1.5">
          <div className="flex items-center gap-2">
            <h2
              className="text-[15px] font-semibold leading-[1.21]"
              style={{ color: "#081F40" }}
            >
              Categories
            </h2>
            <span
              className="inline-flex items-center justify-center rounded-full bg-[#F1F3F6] px-2 py-0.5 text-[11px] font-medium"
              style={{ color: "rgba(8, 31, 64, 0.7)" }}
            >
              {categories.length}
            </span>
          </div>
          <p
            className="text-[12.5px] leading-[18px]"
            style={{ color: "rgba(8, 31, 64, 0.6)" }}
          >
            Errors flagged in this client&apos;s reviews will be tagged with one of
            these categories and subcategories.
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-3">
          <div
            className="flex items-center"
            style={{
              width: 280,
              height: 36,
              border: "1px solid #EAECEF",
              borderRadius: 8,
              background: "white",
              padding: "4px 10px",
            }}
          >
            <Search
              style={{
                width: 16,
                height: 16,
                flexShrink: 0,
                color: "rgba(8,31,64,0.5)",
              }}
            />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search categories..."
              className="ml-2 flex-1 bg-transparent outline-none border-none min-w-0 placeholder:text-[rgba(8,31,64,0.45)]"
              style={{
                fontFamily: "Inter, sans-serif",
                fontSize: 13,
                color: "#081F40",
              }}
            />
          </div>
          <button
            type="button"
            onClick={() => setAddOpen(true)}
            disabled={isLoading || createCategory.isPending}
            className="flex items-center justify-center gap-2 rounded-[8px] px-3 transition-colors hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
            style={{
              height: 36,
              background: "#1FAA73",
              color: "#FFFFFF",
              fontSize: 13,
              fontWeight: 500,
              border: "none",
            }}
          >
            <Plus size={14} strokeWidth={2} />
            Add category
          </button>
        </div>
      </div>

      {/* List */}
      <div className="border-t border-[#ECECEE]">
        {isLoading ? (
          <div className="flex items-center justify-center gap-2 px-5 py-10 text-[13px]" style={{ color: "rgba(8, 31, 64, 0.55)" }}>
            <Loader2 size={14} className="animate-spin" />
            Loading taxonomy…
          </div>
        ) : isError ? (
          <div className="px-5 py-10 text-center text-[13px]" style={{ color: "#B42318" }}>
            {error?.message || "Failed to load taxonomy."}
          </div>
        ) : filteredCategories.length === 0 ? (
          <div
            className="px-5 py-10 text-center text-[13px]"
            style={{ color: "rgba(8, 31, 64, 0.55)" }}
          >
            {normalizedQuery
              ? `No categories match "${query}".`
              : "No categories yet. Click \"Add category\" to create one."}
          </div>
        ) : (
          filteredCategories.map((cat) => (
            <TaxonomyCategoryRow
              key={cat.id}
              category={cat}
              expanded={isExpanded(cat.id)}
              onToggle={() => toggleExpanded(cat.id)}
              onRename={(name) => handleRenameCategory(cat.id, name)}
              onDelete={() => setDeleteTarget(cat)}
              onAddSubcategory={(name) => handleAddSubcategory(cat.id, name)}
              onRenameSubcategory={(subId, name) =>
                handleRenameSubcategory(cat.id, subId, name)
              }
              onDeleteSubcategory={(subId) =>
                handleDeleteSubcategory(cat.id, subId)
              }
            />
          ))
        )}
      </div>

      {/* Footer */}
      <div className="flex justify-end border-t border-[#ECECEE] px-5 py-3">
        <button
          type="button"
          onClick={() => setResetConfirmOpen(true)}
          disabled={isLoading || resetTaxonomy.isPending}
          className="inline-flex items-center gap-1.5 text-[13px] font-medium hover:text-[#081F40] disabled:cursor-not-allowed disabled:opacity-60"
          style={{ color: "#535D73" }}
        >
          {resetTaxonomy.isPending ? (
            <Loader2 size={14} className="animate-spin" />
          ) : (
            <RotateCcw size={14} strokeWidth={1.75} />
          )}
          Reset to defaults
        </button>
      </div>

      <AddCategoryModal
        isOpen={addOpen}
        onClose={() => setAddOpen(false)}
        onSubmit={handleAddCategory}
        existingCategoryNames={existingCategoryNames}
      />

      <DeleteCategoryModal
        isOpen={deleteTarget !== null}
        onClose={() => setDeleteTarget(null)}
        onConfirm={() => deleteTarget && handleDeleteCategory(deleteTarget.id)}
        categoryName={deleteTarget?.name ?? ""}
        subcategoryNames={deleteTarget?.subcategories.map((s) => s.name) ?? []}
      />

      <ConfirmationModal
        isOpen={resetConfirmOpen}
        onClose={() => setResetConfirmOpen(false)}
        onConfirm={handleResetToDefaults}
        title="Reset taxonomy?"
        message="All categories and subcategories will be restored to their default state. Any custom additions or renames you've made will be removed."
        confirmText="Reset"
        variant="warning"
        closeOnConfirm={false}
      />
    </div>
  );
}
