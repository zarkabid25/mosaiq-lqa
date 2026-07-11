/**
 * Maps the job-taxonomy API response into the { group, items } option shape the
 * segment error cards consume, and provides the lookup helpers each card needs.
 * Replaces the hardcoded CATEGORY_OPTIONS constants that used to live in every
 * error-card component.
 */

import type { TaxonomyCategory } from "@/services/job-taxonomy-service";
import type { CategoryOptionGroup } from "@/types";

/** URL/identifier-safe slug. */
export const slugify = (value: string): string =>
  value
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");

/**
 * Deterministic option `value` for a (category, subcategory) pair. Used
 * identically when building options, when injecting a stored value, and when
 * seeding a card's selected value — so the Select's value always matches an
 * option and never goes blank while the taxonomy is still loading.
 */
export const optionValue = (category: string, subcategory?: string): string =>
  subcategory && subcategory.trim()
    ? `${slugify(category)}-${slugify(subcategory)}`
    : slugify(category);

/** API categories → grouped dropdown options. */
export function buildCategoryOptions(
  categories: TaxonomyCategory[]
): CategoryOptionGroup[] {
  return categories.map((cat) => ({
    group: cat.name,
    items: cat.subcategories.length
      ? cat.subcategories.map((sub) => ({
          value: optionValue(cat.name, sub.name),
          label: sub.name,
          category: cat.name,
          subcategory: sub.name,
        }))
      : [
          // A category with no subcategories is still selectable on its own.
          {
            value: optionValue(cat.name),
            label: cat.name,
            category: cat.name,
            subcategory: "",
          },
        ],
  }));
}

/**
 * Guarantee a stored (category, subcategory) stays selectable even if a PM
 * renamed/deleted it, or the taxonomy hasn't loaded yet. Without this, an error
 * saved under an old category would render as a blank dropdown.
 */
export function withSelected(
  groups: CategoryOptionGroup[],
  stored?: { category?: string; subcategory?: string }
): CategoryOptionGroup[] {
  const category = stored?.category?.trim();
  if (!category) return groups;
  const subcategory = stored?.subcategory?.trim() ?? "";
  const exists = groups.some((group) =>
    group.items.some(
      (item) => item.category === category && item.subcategory === subcategory
    )
  );
  if (exists) return groups;
  return [
    ...groups,
    {
      group: category,
      items: [
        {
          value: optionValue(category, subcategory),
          label: subcategory || category,
          category,
          subcategory,
        },
      ],
    },
  ];
}

/** Resolve a selected option `value` back to its category / subcategory. */
export function categoryFromValue(
  groups: CategoryOptionGroup[],
  value: string
): { category: string; subcategory: string } {
  for (const group of groups) {
    const item = group.items.find((option) => option.value === value);
    if (item) return { category: item.category, subcategory: item.subcategory };
  }
  return { category: "", subcategory: "" };
}

/** "Category / Subcategory" label for the read-only (non-editing) display. */
export function categoryLabelFromValue(
  groups: CategoryOptionGroup[],
  value: string,
  fallback?: { category?: string; subcategory?: string }
): string {
  for (const group of groups) {
    const item = group.items.find((option) => option.value === value);
    if (item) return `${item.category} / ${item.subcategory}`;
  }
  if (fallback?.category && fallback?.subcategory) {
    return `${fallback.category} / ${fallback.subcategory}`;
  }
  return fallback?.category ?? "";
}
