"use client";

import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";
import {
  ChevronRight,
  ChevronDown,
  Plus,
  Pencil,
  Trash2,
  Loader2,
} from "lucide-react";
import type { TaxonomyCategory, TaxonomySubcategory } from "@/types/taxonomy";

interface TaxonomyCategoryRowProps {
  category: TaxonomyCategory;
  expanded: boolean;
  onToggle: () => void;
  onRename: (nextName: string) => void;
  onDelete: () => void;
  onAddSubcategory: (name: string) => void;
  onRenameSubcategory: (subId: number, nextName: string) => void;
  onDeleteSubcategory: (subId: number) => void;
}

export function TaxonomyCategoryRow({
  category,
  expanded,
  onToggle,
  onRename,
  onDelete,
  onAddSubcategory,
  onRenameSubcategory,
  onDeleteSubcategory,
}: TaxonomyCategoryRowProps) {
  const [renaming, setRenaming] = useState(false);
  const [renameValue, setRenameValue] = useState(category.name);
  const [renameSaving, setRenameSaving] = useState(false);
  const [addingSub, setAddingSub] = useState(false);

  useEffect(() => {
    if (!renaming) setRenameValue(category.name);
  }, [category.name, renaming]);

  const startRename = () => {
    setRenameValue(category.name);
    setRenaming(true);
  };

  const commitRename = () => {
    const next = renameValue.trim();
    if (!next || next === category.name) {
      setRenaming(false);
      setRenameValue(category.name);
      return;
    }
    setRenameSaving(true);
    setTimeout(() => {
      onRename(next);
      setRenameSaving(false);
      setRenaming(false);
    }, 220);
  };

  const handleRenameKeyDown = (e: ReactKeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.preventDefault();
      commitRename();
    } else if (e.key === "Escape") {
      e.preventDefault();
      setRenaming(false);
      setRenameValue(category.name);
    }
  };

  const subCount = category.subcategories.length;

  return (
    <div className="group/cat border-b border-[#ECECEE] last:border-b-0">
      {/* Header row */}
      <div
        className={[
          "flex items-center gap-3 px-5 py-3 transition-colors",
          expanded ? "bg-[#F8FAFB]" : "hover:bg-[#FAFBFB]",
        ].join(" ")}
      >
        <button
          type="button"
          onClick={onToggle}
          aria-label={expanded ? "Collapse" : "Expand"}
          className="flex h-5 w-5 shrink-0 items-center justify-center text-[#535D73]"
        >
          {expanded ? (
            <ChevronDown size={16} strokeWidth={2} />
          ) : (
            <ChevronRight size={16} strokeWidth={2} />
          )}
        </button>

        {renaming ? (
          <div className="flex flex-1 items-center gap-3">
            <input
              autoFocus
              value={renameValue}
              onChange={(e) => setRenameValue(e.target.value)}
              onKeyDown={handleRenameKeyDown}
              onBlur={commitRename}
              disabled={renameSaving}
              className="w-[280px] rounded-[6px] border px-2.5 py-1.5 outline-none focus:border-[#1FAA73] focus:ring-2 focus:ring-[#1FAA73]/20"
              style={{
                borderColor: "#D8E4DF",
                fontFamily: "Inter, sans-serif",
                fontSize: 13,
                color: "#081F40",
              }}
            />
            <span
              className="flex items-center gap-2 text-[12px]"
              style={{ color: "rgba(8, 31, 64, 0.55)" }}
            >
              Enter to save · Esc to cancel
              {renameSaving && (
                <Loader2 size={12} className="animate-spin" />
              )}
            </span>
          </div>
        ) : (
          <button
            type="button"
            onClick={onToggle}
            className="flex flex-1 items-center gap-2 text-left"
          >
            <span
              className="text-[14px] font-medium"
              style={{ color: "#081F40", fontFamily: "Inter, sans-serif" }}
            >
              {category.name}
            </span>
            <Pill>
              {subCount} {subCount === 1 ? "subcategory" : "subcategories"}
            </Pill>
            <Pill>{category.origin === "system" ? "System" : "Custom"}</Pill>
          </button>
        )}

        {!renaming && (
          <div
            className={[
              "flex shrink-0 items-center gap-2",
              expanded ? "opacity-100" : "opacity-0 group-hover/cat:opacity-100",
            ].join(" ")}
          >
            <IconTextButton onClick={startRename}>
              <Pencil size={12} strokeWidth={2} />
              Rename
            </IconTextButton>
            <IconTextButton
              onClick={() => {
                setAddingSub(true);
                if (!expanded) onToggle();
              }}
            >
              <Plus size={12} strokeWidth={2} />
              Add subcategory
            </IconTextButton>
            <button
              type="button"
              onClick={onDelete}
              aria-label="Delete category"
              className="flex h-7 w-7 items-center justify-center rounded-[6px] border bg-white text-[#D92D20] hover:bg-[#FEF3F2]"
              style={{ borderColor: "#F1D5D2" }}
            >
              <Trash2 size={12} strokeWidth={2} />
            </button>
          </div>
        )}
      </div>

      {/* Subcategories */}
      {expanded && (
        <div className="bg-[#F8FAFB] px-5 pb-4">
          <div
            className="ml-7 border-l border-dashed pl-4"
            style={{ borderColor: "#D9DEE5" }}
          >
            {category.subcategories.map((sub) => (
              <SubcategoryRow
                key={sub.id}
                subcategory={sub}
                onRename={(nextName) => onRenameSubcategory(sub.id, nextName)}
                onDelete={() => onDeleteSubcategory(sub.id)}
              />
            ))}

            {addingSub ? (
              <InlineAddSubcategory
                existing={category.subcategories.map((s) => s.name)}
                onCommit={(name) => {
                  onAddSubcategory(name);
                  setAddingSub(false);
                }}
                onCancel={() => setAddingSub(false)}
              />
            ) : (
              <button
                type="button"
                onClick={() => setAddingSub(true)}
                className="mt-2 inline-flex items-center gap-1.5 rounded-[6px] border border-dashed px-2.5 py-1.5 text-[12.5px]"
                style={{ borderColor: "#D9DEE5", color: "#535D73" }}
              >
                <Plus size={12} strokeWidth={2} />
                Add subcategory
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function Pill({ children }: { children: React.ReactNode }) {
  return (
    <span
      className="inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium"
      style={{
        background: "#F1F3F6",
        color: "rgba(8, 31, 64, 0.7)",
        fontFamily: "Inter, sans-serif",
      }}
    >
      {children}
    </span>
  );
}

function IconTextButton({
  children,
  onClick,
}: {
  children: React.ReactNode;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex items-center gap-1.5 rounded-[6px] border bg-white px-2.5 py-1 text-[12px] font-medium hover:bg-[#FAFBFB]"
      style={{
        borderColor: "#E5E7EB",
        color: "#384A65",
        fontFamily: "Inter, sans-serif",
      }}
    >
      {children}
    </button>
  );
}

interface SubcategoryRowProps {
  subcategory: TaxonomySubcategory;
  onRename: (nextName: string) => void;
  onDelete: () => void;
}

function SubcategoryRow({ subcategory, onRename, onDelete }: SubcategoryRowProps) {
  const [renaming, setRenaming] = useState(false);
  const [value, setValue] = useState(subcategory.name);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!renaming) setValue(subcategory.name);
  }, [subcategory.name, renaming]);

  const commit = () => {
    const next = value.trim();
    if (!next || next === subcategory.name) {
      setRenaming(false);
      setValue(subcategory.name);
      return;
    }
    setSaving(true);
    setTimeout(() => {
      onRename(next);
      setSaving(false);
      setRenaming(false);
    }, 220);
  };

  const handleKeyDown = (e: ReactKeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.preventDefault();
      commit();
    } else if (e.key === "Escape") {
      e.preventDefault();
      setRenaming(false);
      setValue(subcategory.name);
    }
  };

  return (
    <div className="group/sub flex items-center justify-between py-2">
      {renaming ? (
        <div className="flex items-center gap-3">
          <input
            autoFocus
            value={value}
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={handleKeyDown}
            onBlur={commit}
            disabled={saving}
            className="w-[260px] rounded-[6px] border px-2.5 py-1.5 outline-none focus:border-[#1FAA73] focus:ring-2 focus:ring-[#1FAA73]/20"
            style={{
              borderColor: "#D8E4DF",
              fontFamily: "Inter, sans-serif",
              fontSize: 13,
              color: "#081F40",
            }}
          />
          <span
            className="flex items-center gap-2 text-[12px]"
            style={{ color: "rgba(8, 31, 64, 0.55)" }}
          >
            Enter to save · Esc to cancel
            {saving && <Loader2 size={12} className="animate-spin" />}
          </span>
        </div>
      ) : (
        <div className="flex items-center gap-2">
          <span
            className="text-[13px]"
            style={{ color: "#081F40", fontFamily: "Inter, sans-serif" }}
          >
            {subcategory.name}
          </span>
          <Pill>{subcategory.origin === "system" ? "System" : "Custom"}</Pill>
        </div>
      )}

      {!renaming && (
        <div className="flex items-center gap-2 opacity-0 transition-opacity group-hover/sub:opacity-100">
          <IconTextButton onClick={() => setRenaming(true)}>
            <Pencil size={12} strokeWidth={2} />
            Rename
          </IconTextButton>
          <button
            type="button"
            onClick={onDelete}
            aria-label={`Delete ${subcategory.name}`}
            className="flex h-7 w-7 items-center justify-center rounded-[6px] border bg-white text-[#D92D20] hover:bg-[#FEF3F2]"
            style={{ borderColor: "#F1D5D2" }}
          >
            <Trash2 size={12} strokeWidth={2} />
          </button>
        </div>
      )}
    </div>
  );
}

interface InlineAddSubcategoryProps {
  existing: string[];
  onCommit: (name: string) => void;
  onCancel: () => void;
}

function InlineAddSubcategory({
  existing,
  onCommit,
  onCancel,
}: InlineAddSubcategoryProps) {
  const [value, setValue] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  const submit = () => {
    const trimmed = value.trim();
    if (!trimmed) {
      onCancel();
      return;
    }
    if (existing.some((e) => e.toLowerCase() === trimmed.toLowerCase())) {
      onCancel();
      return;
    }
    onCommit(trimmed);
  };

  const handleKeyDown = (e: ReactKeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.preventDefault();
      submit();
    } else if (e.key === "Escape") {
      e.preventDefault();
      onCancel();
    }
  };

  return (
    <div className="flex items-center gap-3 py-2">
      <input
        ref={inputRef}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={handleKeyDown}
        onBlur={submit}
        placeholder="New subcategory name"
        className="w-[260px] rounded-[6px] border px-2.5 py-1.5 outline-none focus:border-[#1FAA73] focus:ring-2 focus:ring-[#1FAA73]/20"
        style={{
          borderColor: "#D8E4DF",
          fontFamily: "Inter, sans-serif",
          fontSize: 13,
          color: "#081F40",
        }}
      />
      <span
        className="text-[12px]"
        style={{ color: "rgba(8, 31, 64, 0.55)" }}
      >
        Enter to add · Esc to cancel
      </span>
    </div>
  );
}
