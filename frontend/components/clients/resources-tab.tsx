"use client";

import type { ReactNode } from "react";
import { useRef, useState } from "react";
import { Plus, Star, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ConfirmationModal } from "@/components/clients/confirmation-modal";
import EditStyleGuideModal from "@/components/clients/edit-style-guide-modal";
import EditTranslationMemoryModal from "@/components/clients/edit-tm-modal";
import UploadTermBaseModal from "@/components/clients/upload-termbase-modal";
import UploadStyleGuideModal from "@/components/clients/upload-styleguide-modal";
import UploadTranslationMemoryModal from "@/components/clients/upload-tm-modal";
import ResourceEmptyState from "@/components/clients/resource-empty-state";
import {
  useClientStyleGuidesAsResources,
  useDeleteStyleGuide,
  useToggleStyleGuideDefault,
} from "@/reactQuery/hooks/use-style-guide";
import {
  useDeleteTermBase,
  useTermBases,
  useToggleTermBaseDefault,
} from "@/reactQuery/hooks/use-term-base";
import {
  useDeleteTranslationMemory,
  useTranslationMemories,
  useUpdateTranslationMemory,
} from "@/reactQuery/hooks/use-translation-memory";
import { mapItemToResource } from "@/services/termBaseService";
import { mapTranslationMemoryToResource } from "@/services/translationMemoryService";
import { resourceSuccessToastOptions } from "@/lib/resource-toast";
import { termBaseSuccessToastOptions } from "@/lib/term-base-toast";
import type { Resource } from "@/types/resources";
import { toast } from "@/lib/toast";

const EditIcon = ({ className = "" }: { className?: string }) => (
  <svg
    aria-hidden="true"
    fill="none"
    focusable="false"
    height="18"
    role="presentation"
    viewBox="0 0 18 18"
    width="18"
    className={className}
  >
    <path
      d="M9.94507 2.70001L3.78757 9.21751C3.55507 9.46501 3.33007 9.95251 3.28507 10.29L3.00757 12.72C2.91007 13.5975 3.54007 14.1975 4.41007 14.0475L6.82507 13.635C7.16257 13.575 7.63507 13.3275 7.86757 13.0725L14.0251 6.55501C15.0901 5.43001 15.5701 4.14751 13.9126 2.58001C12.2626 1.02751 11.0101 1.57501 9.94507 2.70001Z"
      stroke="currentColor"
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeWidth="1.35"
    />
    <path
      d="M8.91748 3.7876C9.23998 5.8576 10.9199 7.4401 13.0049 7.6501"
      stroke="currentColor"
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeWidth="1.35"
    />
    <path
      d="M2.25 16.5H15.75"
      stroke="currentColor"
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeWidth="1.35"
    />
  </svg>
);

function toLanguagePair(languages: string[]) {
  if (!languages?.length) return "—";
  if (languages.length === 1) return languages[0];
  return `${languages[0]} → ${languages[1]}`;
}

function ActionButton({
  label,
  onClick,
  children,
  danger = false,
}: {
  label: string;
  onClick: () => void;
  children: ReactNode;
  danger?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={(event) => {
        event.stopPropagation();
        onClick();
      }}
      aria-label={label}
      className={`flex h-7 w-7 items-center justify-center rounded-lg border border-transparent text-[#081F40] transition-all duration-150 hover:border-[rgba(52,64,84,0.12)] hover:bg-white hover:shadow-[0_1px_3px_rgba(0,0,0,0.08)] ${
        danger ? "text-[#394C66] hover:text-[#F23D40]" : "text-[#394C66] hover:text-[#081F40]"
      }`}
    >
      {children}
    </button>
  );
}

type ResourceTab = "term-bases" | "style-guides" | "references";

export default function ResourcesTab({ clientId }: { clientId: string }) {
  const [active, setActive] = useState<ResourceTab>("style-guides");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [pendingDelete, setPendingDelete] = useState<Resource | null>(null);
  const [resourceToEdit, setResourceToEdit] = useState<Resource | null>(null);
  const [editTermBaseId, setEditTermBaseId] = useState<number | null>(null);
  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const [uploadStyleGuideModalOpen, setUploadStyleGuideModalOpen] = useState(false);
  const [uploadTmModalOpen, setUploadTmModalOpen] = useState(false);
  const [editStyleGuideModalOpen, setEditStyleGuideModalOpen] = useState(false);
  const [editTmModalOpen, setEditTmModalOpen] = useState(false);
  const [editTmId, setEditTmId] = useState<number | null>(null);

  const fileRef = useRef<HTMLInputElement | null>(null);

  const {
    data: styleGuides = [],
    isLoading: loadingStyleGuides,
    refetch: refetchStyleGuides,
  } = useClientStyleGuidesAsResources(Number(clientId));

  const {
    data: termBasesData,
    isLoading: loadingTermBases,
    refetch: refetchTermBases,
  } = useTermBases(Number(clientId));

  const {
    data: translationMemories = [],
    isLoading: loadingTranslationMemories,
    refetch: refetchTranslationMemories,
  } = useTranslationMemories(Number(clientId));

  const deleteStyleGuideMutation = useDeleteStyleGuide();
  const deleteTermBaseMutation = useDeleteTermBase();
  const deleteTranslationMemoryMutation = useDeleteTranslationMemory();
  const toggleStyleGuideDefaultMutation = useToggleStyleGuideDefault();
  const toggleTermBaseDefaultMutation = useToggleTermBaseDefault();
  const updateTranslationMemoryMutation = useUpdateTranslationMemory();
  const termBases: Resource[] = termBasesData?.termBases
    ? termBasesData.termBases.map(mapItemToResource)
    : [];
  const referenceResources: Resource[] = translationMemories.map(
    mapTranslationMemoryToResource,
  );

  const currentList =
    active === "term-bases"
      ? termBases
      : active === "references"
      ? referenceResources
      : styleGuides;
  const isLoading =
    active === "term-bases"
      ? loadingTermBases
      : active === "references"
      ? loadingTranslationMemories
      : loadingStyleGuides;
  const showEmptyState = !isLoading && currentList.length === 0;

  const handleUploadClick = () => {
    if (active === "term-bases") {
      setUploadModalOpen(true);
      return;
    }
    if (active === "references") {
      setUploadTmModalOpen(true);
      return;
    }

    setUploadStyleGuideModalOpen(true);
  };

  const handleFileChange = () => {
    toast.info("Please use the upload button to upload files.");
    if (fileRef.current) fileRef.current.value = "";
  };

  const handleEdit = (resource: Resource) => {
    setResourceToEdit(resource);

    if (active === "term-bases") {
      setEditTermBaseId(Number(resource.id));
      setUploadModalOpen(true);
      return;
    }
    if (active === "references") {
      setEditTmId(Number(resource.id));
      setEditTmModalOpen(true);
      return;
    }

    setEditStyleGuideModalOpen(true);
  };

  const confirmDelete = async () => {
    if (!pendingDelete) return;

    try {
      if (active === "style-guides") {
        await deleteStyleGuideMutation.mutateAsync({
          clientId: Number(clientId),
          styleGuideId: Number(pendingDelete.id),
        });
        toast.success("Style guide deleted successfully", resourceSuccessToastOptions);
      } else if (active === "references") {
        await deleteTranslationMemoryMutation.mutateAsync({
          tmId: Number(pendingDelete.id),
          clientId: Number(clientId),
        });
        toast.success("Reference deleted successfully");
      } else {
        await deleteTermBaseMutation.mutateAsync({
          clientId: Number(clientId),
          termBaseId: Number(pendingDelete.id),
        });
        toast.success("Term base deleted successfully", termBaseSuccessToastOptions);
      }
    } catch (error: any) {
      toast.error(error?.message || "Delete failed");
    } finally {
      setPendingDelete(null);
      setConfirmOpen(false);
    }
  };

  const isTogglingDefault = (resourceId: number) => {
    if (active === "term-bases") {
      return (
        toggleTermBaseDefaultMutation.isPending &&
        toggleTermBaseDefaultMutation.variables?.termBaseId === resourceId
      );
    }
    if (active === "references") {
      return (
        updateTranslationMemoryMutation.isPending &&
        updateTranslationMemoryMutation.variables?.tmId === resourceId &&
        updateTranslationMemoryMutation.variables?.payload?.is_default !== undefined
      );
    }
    return (
      toggleStyleGuideDefaultMutation.isPending &&
      toggleStyleGuideDefaultMutation.variables?.styleGuideId === resourceId
    );
  };

  const toggleDefault = async (resource: Resource) => {
    try {
      if (active === "term-bases") {
        const response = await toggleTermBaseDefaultMutation.mutateAsync({
          clientId: Number(clientId),
          termBaseId: Number(resource.id),
        });
        toast.success(response.message || "Term base default updated");
        return;
      }

      if (active === "references") {
        const nextDefault = !resource.isDefault;
        await updateTranslationMemoryMutation.mutateAsync({
          tmId: Number(resource.id),
          payload: { is_default: nextDefault },
        });
        toast.success(
          nextDefault ? "Reference set as default" : "Default cleared",
        );
        return;
      }

      const response = await toggleStyleGuideDefaultMutation.mutateAsync({
        clientId: Number(clientId),
        styleGuideId: Number(resource.id),
      });
      toast.success(response.message || "Style guide default updated");
    } catch (error: any) {
      toast.error(error?.message || "Failed to update default resource");
    }
  };

  return (
    <div>
      <div className="flex items-center justify-between px-1">
        <div
          role="tablist"
          aria-label="Resource types"
          className="flex h-9 items-center rounded-[8px] bg-[#F5F5F5] p-px"
        >
          <button
            type="button"
            role="tab"
            aria-selected={active === "term-bases"}
            onClick={() => setActive("term-bases")}
            className={`min-w-[104px] rounded-[6px] px-[14px] py-1 text-[13px] leading-5 ${
              active === "term-bases"
                ? "border border-[#E5E5E5] bg-white font-medium text-[#081F40] shadow-[0px_1px_3px_0px_rgba(0,0,0,0.1)]"
                : "font-normal text-[#081F40]"
            }`}
          >
            Term bases
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={active === "style-guides"}
            onClick={() => setActive("style-guides")}
            className={`min-w-[104px] rounded-[6px] px-[14px] py-1 text-[13px] leading-5 ${
              active === "style-guides"
                ? "border border-[#E5E5E5] bg-white font-medium text-[#081F40] shadow-[0px_1px_3px_0px_rgba(0,0,0,0.1)]"
                : "font-normal text-[#081F40]"
            }`}
          >
            Style guides
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={active === "references"}
            onClick={() => setActive("references")}
            className={`min-w-[104px] rounded-[6px] px-[14px] py-1 text-[13px] leading-5 ${
              active === "references"
                ? "border border-[#E5E5E5] bg-white font-medium text-[#081F40] shadow-[0px_1px_3px_0px_rgba(0,0,0,0.1)]"
                : "font-normal text-[#081F40]"
            }`}
          >
            References
          </button>
        </div>

        {!showEmptyState && (
          <div className="flex items-center">
            <input
              ref={fileRef}
              type="file"
              className="hidden"
              onChange={handleFileChange}
              accept=".xlsx,.csv,.tsv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            />
            <Button
              onClick={handleUploadClick}
              className="h-[36px] rounded-[8px] bg-[#1FAA73] px-[10px] pr-3 text-[13px] font-medium text-white hover:bg-[#179764]"
            >
              <Plus className="mr-2 h-[14px] w-[14px]" strokeWidth={2.2} />
              {active === "term-bases"
                ? "Upload term base"
                : active === "references"
                ? "Upload reference"
                : "Upload style guide"}
            </Button>
          </div>
        )}
      </div>

      <UploadTermBaseModal
        open={uploadModalOpen}
        onOpenChange={(open: boolean) => {
          setUploadModalOpen(open);
          if (!open) {
            setEditTermBaseId(null);
            setResourceToEdit(null);
          }
        }}
        clientId={Number(clientId)}
        editTermBaseId={editTermBaseId}
        onConfirm={async () => {
          await refetchTermBases();
        }}
      />

      <UploadStyleGuideModal
        open={uploadStyleGuideModalOpen}
        onOpenChange={(open: boolean) => setUploadStyleGuideModalOpen(open)}
        clientId={Number(clientId)}
        onConfirm={async () => {
          await refetchStyleGuides();
        }}
      />

      <UploadTranslationMemoryModal
        open={uploadTmModalOpen}
        onOpenChange={(open: boolean) => setUploadTmModalOpen(open)}
        clientId={Number(clientId)}
        onConfirm={async () => {
          await refetchTranslationMemories();
        }}
      />

      {showEmptyState ? (
        <div className="mt-4">
          <ResourceEmptyState
            title={
              active === "term-bases"
                ? "No termbases"
                : active === "references"
                ? "No references"
                : "No styleguides"
            }
            description={
              active === "term-bases"
                ? "Add term bases to ensure consistent terminology across languages."
                : active === "references"
                ? "Add a Translation Memory to keep AI consistent with past translations."
                : "Add style guides to maintain consistency across your localization workflows."
            }
            buttonLabel={
              active === "term-bases"
                ? "Upload term base"
                : active === "references"
                ? "Upload reference"
                : "Upload style guide"
            }
            onAction={handleUploadClick}
          />
        </div>
      ) : (
        <div className="mt-4 overflow-hidden rounded-[12px] border border-[#F1F3F5] bg-white">
          <div className="grid h-[39px] grid-cols-[1.2fr_1.3fr_1fr_1fr_80px] items-center bg-[rgba(247,248,249,0.6)] px-5 text-[12px] font-medium uppercase text-[rgba(8,31,64,0.7)]">
            <div>Name</div>
            <div className="pl-3">Uploaded By</div>
            <div className="pl-12">Upload Date</div>
            <div className="pl-[30px]">Languages</div>
            <div />
          </div>

          {isLoading ? (
            <div>
              {[...Array(4)].map((_, index) => (
                <div
                  key={`resource-skeleton-${index}`}
                  className="grid h-[60px] grid-cols-[1.2fr_1.3fr_1fr_1fr_80px] items-center border-t border-[#F1F3F5] px-5"
                >
                  <Skeleton className="h-4 w-40" />
                  <Skeleton className="ml-3 h-4 w-44" />
                  <Skeleton className="ml-12 h-4 w-24" />
                  <Skeleton className="ml-[30px] h-6 w-20 rounded-full" />
                  <Skeleton className="ml-auto h-4 w-10" />
                </div>
              ))}
            </div>
          ) : (
            <div>
              {currentList.map((resource) => {
                const isFavorite = Boolean(resource.isDefault);
                const isDefaultPending = isTogglingDefault(resource.id);

                return (
                  <div
                    key={resource.id}
                    className="grid h-[60px] grid-cols-[1.2fr_1.3fr_1fr_1fr_80px] items-center border-t border-[#F1F3F5] bg-white px-5 text-[13px] text-[#081F40] transition-colors hover:bg-[#F2FAF7]"
                  >
                    <div className="font-medium">{resource.name}</div>
                    <div className="pl-3">{resource.uploadedBy || "—"}</div>
                    <div className="pl-12">{resource.uploadDate || "—"}</div>
                    <div className="pl-[30px]">
                      <span className="inline-flex rounded-full border border-[rgba(28,51,84,0.02)] bg-[rgba(28,51,84,0.03)] px-[10px] py-[5px] text-[11px] font-medium text-[rgba(8,31,64,0.7)]">
                        {toLanguagePair(resource.languages)}
                      </span>
                    </div>
                    <div className="flex items-center justify-center gap-1">
                      <ActionButton
                        label={`Delete ${
                          active === "term-bases"
                            ? "term base"
                            : active === "references"
                            ? "reference"
                            : "style guide"
                        }`}
                        onClick={() => {
                          setPendingDelete(resource);
                          setConfirmOpen(true);
                        }}
                        danger
                      >
                        <Trash2 className="h-[15px] w-[15px]" strokeWidth={1.75} />
                      </ActionButton>
                      <ActionButton
                        label={`Edit ${
                          active === "term-bases"
                            ? "term base"
                            : active === "references"
                            ? "reference"
                            : "style guide"
                        }`}
                        onClick={() => handleEdit(resource)}
                      >
                        <EditIcon />
                      </ActionButton>
                      <ActionButton
                        label={isFavorite ? "Unset default resource" : "Set as default resource"}
                        onClick={() => toggleDefault(resource)}
                      >
                        <Star
                          className="h-[15px] w-[15px]"
                          style={{
                            color: isFavorite ? "#081F40" : isDefaultPending ? "#081F40" : "currentColor",
                            fill: isFavorite || isDefaultPending ? "#081F40" : "none",
                            opacity: isDefaultPending ? 0.6 : 1,
                          }}
                        />
                      </ActionButton>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      <ConfirmationModal
        isOpen={confirmOpen}
        onClose={() => {
          setConfirmOpen(false);
          setPendingDelete(null);
        }}
        onConfirm={confirmDelete}
        title={
          active === "term-bases"
            ? "Delete term base"
            : active === "references"
            ? "Delete reference"
            : "Delete style guide"
        }
        message={`Are you sure you want to delete ${pendingDelete?.name || "this item"}?`}
        subMessage="This action cannot be undone."
        confirmText="Delete"
        variant="danger"
      />

      <EditStyleGuideModal
        open={editStyleGuideModalOpen}
        onOpenChange={(open: boolean) => {
          setEditStyleGuideModalOpen(open);
          if (!open) setResourceToEdit(null);
        }}
        resource={resourceToEdit}
        clientId={Number(clientId)}
        onConfirm={() => {}}
      />

      <EditTranslationMemoryModal
        open={editTmModalOpen}
        onOpenChange={(open: boolean) => {
          setEditTmModalOpen(open);
          if (!open) {
            setEditTmId(null);
            setResourceToEdit(null);
          }
        }}
        tmId={editTmId}
        onConfirm={async () => {
          await refetchTranslationMemories();
        }}
      />
    </div>
  );
}
