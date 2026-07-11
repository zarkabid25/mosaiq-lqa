"use client";

import { useState, useEffect, useMemo, useCallback } from "react";
import { useParams, usePathname, useRouter, useSearchParams } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import {
  ArrowLeft,
  Building2,
  Users,
  ChevronRight,
  Search,
  Plus,
  Pencil,
  Trash2,
  Star,
  X,
  Calculator,
} from "lucide-react";
import EmptyState from "@/components/empty-state";
import StaticNotice from "@/components/static-notice";
import QualityFrameworksTable from "@/components/quality/quality-frameworks-table";
import QualityLiveCalculatorSheet from "@/components/quality/quality-live-calculator-sheet";
import {
  Client,
  getClient,
  getClientUsers,
  createClientUser,
  ClientUser,
  updateClientUser,
  deleteClientUser,
  resendClientUserInvitation,
  bulkDeleteClientUsers,
  updateClient,
  UpdateClientPayload,
} from "@/services/clientService";
import { ConfirmationModal } from "@/components/clients/confirmation-modal";
import { getClientProjects } from "@/services/projectService";
import {
  getClientQualityFrameworks,
  setClientQualityFrameworkDefault,
} from "@/services/qualityService";
import { deleteClientQualityFramework } from "@/services/qualityService";
import { clientToast } from "@/lib/client-toast";
import { toast } from "@/lib/toast";
import { DataTable } from "@/components/projects/enhanced-table/data-table";
import { columns as baseProjectColumns } from "@/components/projects/enhanced-table/columns";
import {
  ClientUsersTable,
  ClientUsersTableUser,
} from "@/components/clients/client-users-table";
import ClientUsersEmptyState from "@/components/clients/client-users-empty-state";
import { ClientHeader } from "@/components/client-header";
import { PricingSidebar } from "@/components/clients/pricing-sidebar";
import { EditClientModal } from "@/components/clients/edit-client-modal";
import { ClientDate } from "@/components/ClientDate";
import ResourcesTab from "@/components/clients/resources-tab";
import { ClientAnalyticsTab } from "@/components/clients/client-analytics-tab";
import { NewProjectDialog } from "@/components/projects/new-project-dialog";
import ProjectEmptyState from "@/components/projects/project-empty-state";
import QualityEmptyState from "@/components/quality/quality-empty-state";
import { ClientDetailLoadingShell } from "@/components/pages/clients/client-detail-loading-shell";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import type { User as AppUser } from "@/types/user.types";
import type { Framework } from "@/types/quality";
import { TaxonomyTab } from "@/components/clients/taxonomy/taxonomy-tab";

export default function ClientDashboard() {
  const params = useParams();
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const clientId = params.id as string;

  const [client, setClient] = useState<Client | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const tabFromUrl = searchParams?.get("tab");
  const [activeTab, setActiveTab] = useState("users");

  useEffect(() => {
    if (tabFromUrl && ["users", "projects", "quality", "taxonomy", "resources", "analytics"].includes(tabFromUrl)) {
      setActiveTab(tabFromUrl);
    }
  }, [tabFromUrl]);

  const handleTabChange = useCallback(
    (tab: "users" | "projects" | "quality" | "taxonomy" | "resources" | "analytics") => {
      setActiveTab(tab);
      const params = new URLSearchParams(searchParams?.toString() || "");
      params.set("tab", tab);
      router.replace(`${pathname}?${params.toString()}`);
    },
    [pathname, router, searchParams]
  );
  const [users, setUsers] = useState<ClientUser[]>([]);
  const [usersCount, setUsersCount] = useState(0);
  const [usersLoading, setUsersLoading] = useState(false);
  const [userSearch, setUserSearch] = useState("");
  const deferredUserSearch = useDebouncedValue(userSearch.trim(), 700);
  const [addUserOpen, setAddUserOpen] = useState(false);
  const [newUserEmail, setNewUserEmail] = useState("");
  const [newUserFullName, setNewUserFullName] = useState("");
  const [creatingUser, setCreatingUser] = useState(false);
  const [editUserOpen, setEditUserOpen] = useState(false);
  const [deleteUserOpen, setDeleteUserOpen] = useState(false);
  const [selectedUser, setSelectedUser] = useState<ClientUser | null>(null);
  const [projects, setProjects] = useState<any[]>([]);
  const [projectsTotal, setProjectsTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [projectSearch, setProjectSearch] = useState("");
  const deferredProjectSearch = useDebouncedValue(projectSearch.trim(), 700);
  const [projectsLoading, setProjectsLoading] = useState(false);
  const [usersPage, setUsersPage] = useState(1);
  const [usersPageSize, setUsersPageSize] = useState(20);
  const [newProjectOpen, setNewProjectOpen] = useState(false);
  const [editClientOpen, setEditClientOpen] = useState(false);
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false);
  const [confirmBulkOpen, setConfirmBulkOpen] = useState(false);
  const [pendingDeleteUser, setPendingDeleteUser] = useState<ClientUser | null>(
    null
  );
  const [pendingBulkIds, setPendingBulkIds] = useState<number[]>([]);
  const [confirmDeleteFrameworkOpen, setConfirmDeleteFrameworkOpen] =
    useState(false);
  const [pendingDeleteFrameworkId, setPendingDeleteFrameworkId] = useState<
    number | null
  >(null);
  const [pricingOpen, setPricingOpen] = useState(false);

  const clientColumns = useMemo(() => {
    return (baseProjectColumns as any[]).filter(
      (c: any) => c.accessorKey !== "client.name"
    );
  }, []);

  const initialFrameworks = useMemo(
    () => [
      {
        id: 1,
        name: "Skyscanner",
        summary: "Critical=25, Major=5, Minor=1; Pass ≥95%; MaxEPT=7",
        model: "Percentage",
        normalization: "Per 1,000 words",
        thresholds: { minPass: 95, maxEPT: 7 },
        severity_weights: { critical: 25, major: 5, minor: 1 },
        status: "Active",
      },
      {
        id: 2,
        name: "Skyscanner",
        summary: "Critical=25, Major=5, Minor=1; Pass ≥95%; MaxEPT=7",
        model: "Percentage",
        normalization: "Per 1,000 words",
        thresholds: { minPass: 95, maxEPT: 7 },
        severity_weights: { critical: 25, major: 5, minor: 1 },
        status: "Active",
      },
      {
        id: 3,
        name: "Skyscanner",
        summary: "Critical=25, Major=5, Minor=1; Pass ≥95%; MaxEPT=7",
        model: "Percentage",
        normalization: "Per 1,000 words",
        thresholds: { minPass: 95, maxEPT: 7 },
        severity_weights: { critical: 25, major: 5, minor: 1 },
        status: "Active",
        isDefault: true,
      },
      {
        id: 4,
        name: "Skyscanner",
        summary: "Critical=25, Major=5, Minor=1; Pass ≥95%; MaxEPT=7",
        model: "Percentage",
        normalization: "Per 1,000 words",
        thresholds: { minPass: 95, maxEPT: 7 },
        severity_weights: { critical: 25, major: 5, minor: 1 },
        status: "Active",
      },
    ] as Framework[],
    []
  );

  const [frameworks, setFrameworks] = useState<Framework[]>(initialFrameworks);
  const [frameworksLoading, setFrameworksLoading] = useState(false);
  const [showLiveCalculator, setShowLiveCalculator] = useState(false);
  const [qualitySearch, setQualitySearch] = useState("");
  const showUsersEmptyState =
    !usersLoading && usersCount === 0 && deferredUserSearch.length === 0;
  const showProjectsEmptyState =
    !projectsLoading && projectsTotal === 0 && deferredProjectSearch.length === 0;
  const showQualityEmptyState =
    !frameworksLoading &&
    frameworks.length === 0 &&
    qualitySearch.trim().length === 0;

  // Live calculator state (demo)
  const [selectedFrameworkId, setSelectedFrameworkId] = useState<number | null>(
    initialFrameworks[0]?.id || null
  );
  const [minorCount, setMinorCount] = useState<number>(4);
  const [majorCount, setMajorCount] = useState<number>(2);
  const [criticalCount, setCriticalCount] = useState<number>(1);
  const [wordsCount, setWordsCount] = useState<number>(2500);
  const [segmentsCount, setSegmentsCount] = useState<number>(100);

  const selectedFramework = useMemo(() => {
    return (
      frameworks.find((f) => f.id === selectedFrameworkId) || frameworks[0]
    );
  }, [frameworks, selectedFrameworkId]);

  const normalizationN = useMemo(() => {
    return wordsCount > 0 ? Number((wordsCount / 1000).toFixed(2)) : 0;
  }, [wordsCount]);

  // Demo WEP formula (weights chosen for demo only)
  const wep = useMemo(() => {
    return minorCount * 5 + majorCount * 8 + criticalCount * 6;
  }, [minorCount, majorCount, criticalCount]);

  const ept = useMemo(() => {
    return normalizationN > 0 ? Number((wep / normalizationN).toFixed(2)) : 0;
  }, [wep, normalizationN]);

  const scorePercent = useMemo(() => {
    const P = Number(String(selectedFramework?.thresholds?.minPass || 0));
    const T = Number(selectedFramework?.thresholds?.maxEPT || 1);
    if (!T || T === 0) return 0;
    const val = 100 - ((100 - P) / T) * ept;
    return Number(val.toFixed(2));
  }, [selectedFramework, ept]);

  const passFail = useMemo(() => {
    const P = Number(String(selectedFramework?.thresholds?.minPass || 0));
    return scorePercent >= P ? "PASS" : "FAIL";
  }, [selectedFramework, scorePercent]);

  useEffect(() => {
    fetchClient();
  }, [clientId]);

  useEffect(() => {
    fetchClientProjects();
  }, [clientId, deferredProjectSearch, page, pageSize]);

  useEffect(() => {
    setPage(1);
  }, [deferredProjectSearch]);

  useEffect(() => {
    fetchClientUsers();
  }, [clientId, deferredUserSearch, usersPage, usersPageSize]);

  useEffect(() => {
    setUsersPage(1);
  }, [deferredUserSearch]);

  useEffect(() => {
    // fetch server frameworks for this client
    const load = async () => {
      try {
        setFrameworksLoading(true);
        const list = await getClientQualityFrameworks(parseInt(clientId));

        // ensure `thresholds` exists so existing UI (which reads f.thresholds.*)
        // can safely consume the objects. This is a minimal normalization step
        // (not a full mapping) that only upserts the nested thresholds when
        // the server didn't provide them.
        const normalized = (list || []).map((f) => {
          // derive fields expected by the UI from server payload when missing
          const thresholds = (f as any).thresholds ?? {
            minPass: (f as any).pass_threshold ?? 0,
            maxEPT: (f as any).max_ept ?? 0,
          };

          const model = (f as any).model ?? (f as any).scoring_model ?? "";
          const normalization =
            (f as any).normalization ?? (f as any).normalization_type ?? "";
          const summary =
            (f as any).summary ?? (f as any).description ?? undefined;
          const status =
            (f as any).status ?? ((f as any).is_active ? "Active" : "Disabled");
          const isDefault = Boolean(
            (f as any).isDefault ?? (f as any).is_default ?? false
          );
          const repeatedErrorSeverityPolicy =
            (f as any).repeated_error_severity_policy ?? "neutral";

          return {
            ...f,
            model,
            normalization,
            summary,
            thresholds,
            status,
            isDefault,
            repeated_error_severity_policy: repeatedErrorSeverityPolicy,
          } as Framework;
        });

        setFrameworks(normalized.length ? normalized : []);
        setSelectedFrameworkId(
          normalized[0]?.id ?? initialFrameworks[0]?.id ?? null
        );
      } catch (e: any) {
        console.error("Failed to load quality frameworks", e);
        toast.error(e?.message || "Failed to fetch quality frameworks");
      } finally {
        setFrameworksLoading(false);
      }
    };

    if (clientId) load();
  }, [clientId]);

  const fetchClient = async () => {
    try {
      setIsLoading(true);
      const response = await getClient(parseInt(clientId));
      setClient(response.data);
    } catch (error) {
      toast.error("Failed to fetch client details");
      console.error("Error fetching client:", error);
    } finally {
      setIsLoading(false);
    }
  };

  const fetchClientProjects = async () => {
    try {
      setProjectsLoading(true);
      const response = await getClientProjects(parseInt(clientId), {
        search: deferredProjectSearch || undefined,
        page,
        page_size: pageSize,
      });
      const list = response?.projects?.data || [];
      setProjects(list);
      const pagination = response?.pagination;
      setProjectsTotal(pagination?.total_items ?? list.length);
      if (pagination?.current_page) setPage(pagination.current_page);
      if (pagination?.page_size) setPageSize(pagination.page_size);
    } catch (error) {
      toast.error("Failed to fetch client projects");
      console.error("Error fetching client projects:", error);
    } finally {
      setProjectsLoading(false);
    }
  };

  const fetchClientUsers = async () => {
    try {
      setUsersLoading(true);
      const response = await getClientUsers(parseInt(clientId), {
        search: deferredUserSearch || undefined,
        page: usersPage,
        page_size: usersPageSize,
      });
      setUsers(response?.results || []);
      setUsersCount(response?.count || 0);
    } catch (error) {
      toast.error("Failed to fetch client users");
      console.error("Error fetching client users:", error);
    } finally {
      setUsersLoading(false);
    }
  };

  const handleCreateUser = async () => {
    try {
      setCreatingUser(true);
      await createClientUser(parseInt(clientId), {
        email: newUserEmail,
        full_name: newUserFullName,
        client: parseInt(clientId),
      });
      setAddUserOpen(false);
      setNewUserEmail("");
      setNewUserFullName("");
      await fetchClientUsers();
      clientToast.userAdded();
    } catch (error: any) {
      const details =
        error?.details ||
        error?.response?.data?.details ||
        error?.payload?.details;
      const emailErrors = details?.email;
      const message =
        Array.isArray(emailErrors) && emailErrors.length > 0
          ? emailErrors[0]
          : error?.message || "Failed to add user";
      clientToast.error(message);
    } finally {
      setCreatingUser(false);
    }
  };

  const handleUpdateUser = async () => {
    if (!selectedUser) return;
    try {
      setCreatingUser(true);
      await updateClientUser(parseInt(clientId), selectedUser.id, {
        full_name: newUserFullName || null,
      });
      setEditUserOpen(false);
      setSelectedUser(null);
      setNewUserEmail("");
      setNewUserFullName("");
      await fetchClientUsers();
      clientToast.userUpdated();
    } catch (error: any) {
      clientToast.error(error?.message || "Failed to update user");
    } finally {
      setCreatingUser(false);
    }
  };

  const handleDeleteUser = async () => {
    if (!selectedUser) return;
    try {
      setCreatingUser(true);
      await deleteClientUser(parseInt(clientId), selectedUser.id);
      setDeleteUserOpen(false);
      setSelectedUser(null);
      await fetchClientUsers();
      clientToast.userDeleted();
    } catch (error: any) {
      clientToast.error(error?.message || "Failed to delete user");
    } finally {
      setCreatingUser(false);
    }
  };

  const handleBack = () => {
    router.push("/clients");
  };

  const handleEditClient = useCallback(() => {
    setEditClientOpen(true);
  }, []);

  const handleOpenCreateUserModal = useCallback(() => {
    setNewUserFullName("");
    setNewUserEmail("");
    setAddUserOpen(true);
  }, []);

  const handleCloseAddUserModal = useCallback(() => {
    if (creatingUser) return;
    setNewUserFullName("");
    setNewUserEmail("");
    setAddUserOpen(false);
  }, [creatingUser]);

  // Register handlers with the layout
  useEffect(() => {
    const event = new CustomEvent('updateEditClientHandler', {
      detail: { handler: handleEditClient }
    });
    window.dispatchEvent(event);

    const createUserEvent = new CustomEvent('updateCreateClientUserHandler', {
      detail: { handler: handleOpenCreateUserModal }
    });
    window.dispatchEvent(createUserEvent);

    // Listen for edit client click from header
    const handleEditClick = () => {
      handleEditClient();
    };
    window.addEventListener('editClientClick', handleEditClick as EventListener);

    // Listen for create user click from header
    const handleCreateClick = () => {
      handleOpenCreateUserModal();
    };
    window.addEventListener('createClientUserClick', handleCreateClick as EventListener);

    return () => {
      window.removeEventListener('editClientClick', handleEditClick as EventListener);
      window.removeEventListener('createClientUserClick', handleCreateClick as EventListener);
    };
  }, [handleEditClient, handleOpenCreateUserModal]);

  if (isLoading) {
    return <ClientDetailLoadingShell />;
  }

  if (!client) {
    return (
      <div className="flex-1 flex flex-col bg-white">
        <ClientHeader client={null} onBack={handleBack} />

        <main className="flex-1 p-4 overflow-auto bg-white">
          <div className="text-center py-12">
            <h2 className="text-2xl font-semibold text-gray-900 mb-2">
              Client Not Found
            </h2>
            <p className="text-gray-600 mb-4">
              The client you're looking for doesn't exist.
            </p>
            <Button onClick={handleBack} variant="outline">
              <ArrowLeft className="w-4 h-4 mr-2" />
              Back to Clients
            </Button>
          </div>
        </main>
      </div>
    );
  }

  return (
    <div className="flex-1 flex flex-col bg-white">
      <ClientHeader
        client={client}
        onBack={handleBack}
        onPricing={() => setPricingOpen(true)}
        hidePricingByDefault
      />

      <main className="flex-1 overflow-auto bg-white">
        <div className="pt-3 px-5 pb-6 flex flex-col gap-3">
          {/* Client Metadata - Card Grid (Figma 323-14510 pixel-perfect) */}
          <section className="flex flex-row items-stretch gap-3">
            {client ? (
              <>
                {/* Total users */}
                <div
                  className="flex flex-col gap-4 flex-1 rounded-xl p-[18px] border"
                  style={{
                    background: "rgba(8, 31, 64, 0.02)",
                    borderColor: "rgba(8, 31, 64, 0.04)",
                    fontFamily: "Inter, sans-serif",
                  }}
                >
                  <span
                    className="text-[11px] font-medium uppercase leading-[1.21]"
                    style={{ color: "rgba(8, 31, 64, 0.8)" }}
                  >
                    Total users
                  </span>
                  <span
                    className="text-[15px] font-semibold leading-[1.21]"
                    style={{ color: "#081F40" }}
                  >
                    {usersCount}
                  </span>
                </div>

                {/* Total projects */}
                <div
                  className="flex flex-col gap-4 flex-1 rounded-xl p-[18px] border"
                  style={{
                    background: "rgba(8, 31, 64, 0.02)",
                    borderColor: "rgba(8, 31, 64, 0.04)",
                    fontFamily: "Inter, sans-serif",
                  }}
                >
                  <span
                    className="text-[11px] font-medium uppercase leading-[1.21]"
                    style={{ color: "rgba(8, 31, 64, 0.8)" }}
                  >
                    Total projects
                  </span>
                  <span
                    className="text-[15px] font-semibold leading-[1.21]"
                    style={{ color: "#081F40" }}
                  >
                    {projectsTotal}
                  </span>
                </div>

                {/* Created on */}
                <div
                  className="flex flex-col gap-4 flex-1 rounded-xl p-[18px] border"
                  style={{
                    background: "rgba(8, 31, 64, 0.02)",
                    borderColor: "rgba(8, 31, 64, 0.04)",
                    fontFamily: "Inter, sans-serif",
                  }}
                >
                  <span
                    className="text-[11px] font-medium uppercase leading-[1.21]"
                    style={{ color: "rgba(8, 31, 64, 0.8)" }}
                  >
                    Created on
                  </span>
                  <span
                    className="text-[14px] font-semibold leading-[1.21]"
                    style={{ color: "#081F40" }}
                  >
                    {client.created_at
                      ? (() => {
                        const d = new Date(client.created_at);
                        const day = String(d.getDate()).padStart(2, "0");
                        const month = d.toLocaleDateString("en-US", { month: "long" });
                        return `${day}, ${month}`;
                      })()
                      : "—"}
                  </span>
                </div>

                {/* Invites pending */}
                <div
                  className="flex flex-col gap-4 flex-1 rounded-xl p-[18px] border"
                  style={{
                    background: "rgba(8, 31, 64, 0.02)",
                    borderColor: "rgba(8, 31, 64, 0.04)",
                    fontFamily: "Inter, sans-serif",
                  }}
                >
                  <span
                    className="text-[11px] font-medium uppercase leading-[1.21]"
                    style={{ color: "rgba(8, 31, 64, 0.8)" }}
                  >
                    Invites pending
                  </span>
                  <span
                    className="text-[15px] font-semibold leading-[1.21]"
                    style={{ color: "#081F40" }}
                  >
                    {users.filter(
                      (u) =>
                        (u.invitation_status || "").toLowerCase() === "pending" ||
                        (u.invitation_status || "").toLowerCase() === "invited"
                    ).length}
                  </span>
                </div>
              </>
            ) : (
              <>
                {[...Array(4)].map((_, index) => (
                  <div
                    key={index}
                    className="flex flex-col gap-4 flex-1 rounded-xl p-[18px] border"
                    style={{
                      background: "rgba(8, 31, 64, 0.02)",
                      borderColor: "rgba(8, 31, 64, 0.04)",
                    }}
                  >
                    <Skeleton className="h-3 w-20" />
                    <Skeleton className="h-4 w-12" />
                  </div>
                ))}
              </>
            )}
          </section>

          {/* Tabs Section - Figma 457:10643 - aligned with cards */}
          <div
            className="flex flex-row items-end gap-3"
            style={{
              borderBottom: "1px solid #ECECEE",
              fontFamily: "Inter, sans-serif",
            }}
          >
            <button
              type="button"
              onClick={() => handleTabChange("users")}
              className="flex flex-col justify-stretch items-stretch h-[46px] px-2 pt-5 pb-2.5 border-b-[1.5px] border-transparent data-[active]:border-[rgba(8,31,64,0.7)]"
              data-active={activeTab === "users"}
              style={{
                borderBottomColor: activeTab === "users" ? "rgba(8, 31, 64, 0.7)" : "transparent",
                color: activeTab === "users" ? "#081F40" : "#535D73",
                fontWeight: activeTab === "users" ? 500 : 400,
                fontSize: 14,
                lineHeight: 1.21,
              }}
            >
              Client Users
            </button>
            <button
              type="button"
              onClick={() => handleTabChange("projects")}
              className="flex flex-col justify-stretch items-stretch h-[46px] px-2 pt-5 pb-2.5 border-b-[1.5px]"
              style={{
                borderBottomColor: activeTab === "projects" ? "rgba(8, 31, 64, 0.7)" : "transparent",
                color: activeTab === "projects" ? "#081F40" : "#535D73",
                fontWeight: activeTab === "projects" ? 500 : 400,
                fontSize: 14,
                lineHeight: 1.21,
              }}
            >
              Projects
            </button>
            <button
              type="button"
              onClick={() => handleTabChange("quality")}
              className="flex flex-col justify-stretch items-stretch h-[46px] px-2 pt-5 pb-2.5 border-b-[1.5px]"
              style={{
                borderBottomColor: activeTab === "quality" ? "rgba(8, 31, 64, 0.7)" : "transparent",
                color: activeTab === "quality" ? "#081F40" : "#535D73",
                fontWeight: activeTab === "quality" ? 500 : 400,
                fontSize: 14,
                lineHeight: 1.21,
              }}
            >
              Quality
            </button>
            <button
              type="button"
              onClick={() => handleTabChange("taxonomy")}
              className="flex h-[46px] flex-row items-center gap-2 px-2 pt-5 pb-2.5 border-b-[1.5px]"
              style={{
                borderBottomColor: activeTab === "taxonomy" ? "rgba(8, 31, 64, 0.7)" : "transparent",
                color: activeTab === "taxonomy" ? "#081F40" : "#535D73",
                fontWeight: activeTab === "taxonomy" ? 500 : 400,
                fontSize: 14,
                lineHeight: 1.21,
              }}
            >
              Taxonomy
              <span
                className="inline-flex items-center justify-center rounded-full px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-[0.4px]"
                style={{ background: "#E7F7EF", color: "#1FAA73" }}
              >
                New
              </span>
            </button>
            <button
              type="button"
              onClick={() => handleTabChange("resources")}
              className="flex flex-col justify-stretch items-stretch h-[46px] px-2 pt-5 pb-2.5 border-b-[1.5px]"
              style={{
                borderBottomColor: activeTab === "resources" ? "rgba(8, 31, 64, 0.7)" : "transparent",
                color: activeTab === "resources" ? "#081F40" : "#535D73",
                fontWeight: activeTab === "resources" ? 500 : 400,
                fontSize: 14,
                lineHeight: 1.21,
              }}
            >
              Resources
            </button>
            <button
              type="button"
              onClick={() => handleTabChange("analytics")}
              className="flex flex-col justify-stretch items-stretch h-[46px] px-2 pt-5 pb-2.5 border-b-[1.5px]"
              style={{
                borderBottomColor: activeTab === "analytics" ? "rgba(8, 31, 64, 0.7)" : "transparent",
                color: activeTab === "analytics" ? "#081F40" : "#535D73",
                fontWeight: activeTab === "analytics" ? 500 : 400,
                fontSize: 14,
                lineHeight: 1.21,
              }}
            >
              Analytics
            </button>
          </div>

          {/* Content - conditional by tab */}
          {activeTab === "users" && (
            <div
              className="flex flex-col gap-4"
              style={{ fontFamily: "Inter, sans-serif" }}
            >
              {showUsersEmptyState ? (
                <ClientUsersEmptyState onCreateUser={handleOpenCreateUserModal} />
              ) : (
                <>
                  {/* Toolbar - aligned with tabs and table */}
                  <div
                    className="flex flex-row justify-between items-center gap-2"
                    style={{
                      padding: "14px 0",
                      fontFamily: "Inter, sans-serif",
                    }}
                  >
                    {/* Unified search container */}
                    <div
                      className="flex items-stretch shrink-0 overflow-hidden"
                      style={{
                        width: 320,
                        height: 36,
                        border: "1px solid #EAECEF",
                        borderRadius: 8,
                        background: "white",
                        paddingLeft: 10,
                        paddingRight: 10,
                        paddingTop: 4,
                        paddingBottom: 4,
                      }}
                    >
                      {/* Search portion (left) */}
                      <div
                        className="flex items-center gap-2 flex-1 min-w-0"
                        style={{
                          background: "white",
                        }}
                      >
                        <Search
                          style={{ width: 18, height: 18, flexShrink: 0, color: "rgba(8,31,64,0.7)" }}
                        />
                        <input
                          type="text"
                          value={userSearch}
                          onChange={(e) => setUserSearch(e.target.value)}
                          placeholder="Search by Name"
                          className="flex-1 bg-transparent outline-none border-none min-w-0 placeholder:text-[rgba(8,31,64,0.7)]"
                          style={{
                            fontFamily: "Inter, sans-serif",
                            fontSize: 13,
                            fontWeight: 400,
                            color: "#081F40",
                            lineHeight: 1.21,
                            padding: 0,
                          }}
                        />
                      </div>

                    </div>
                    <div className="flex flex-row items-center gap-[15px]">
                      <button
                        type="button"
                        onClick={handleOpenCreateUserModal}
                        className="flex flex-row items-center justify-center gap-2 rounded-[8px] shrink-0 transition-colors hover:opacity-90"
                        style={{
                          padding: "10px 12px 10px 10px",
                          background: "#1FAA73",
                          color: "#FFFFFF",
                          fontSize: 13,
                          fontWeight: 500,
                          lineHeight: 1.21,
                          fontFamily: "Inter, sans-serif",
                          border: "none",
                          cursor: "pointer",
                        }}
                      >
                        <Plus size={14} className="shrink-0" />
                        Add user
                      </button>
                    </div>
                  </div>

                  {/* Users table */}
                  <div className="flex-1 min-h-0">
                    <ClientUsersTable
                      figmaStyle
                      users={[...users]
                        .sort((a, b) => {
                          const na = (a.full_name || a.name || "").toLowerCase();
                          const nb = (b.full_name || b.name || "").toLowerCase();
                          return na.localeCompare(nb);
                        })
                        .map<ClientUsersTableUser>((u) => ({
                          id: u.id,
                          name: u.full_name || u.name || "",
                          email: u.email,
                          joinedAt: u.date_joined || null,
                          invitedAt: u.invitation_sent_at || null,
                          status: u.invitation_status || null,
                        }))}
                      totalItems={usersCount}
                      currentPage={usersPage}
                      pageSize={usersPageSize}
                      manualPagination
                      emptyMessage={
                        deferredUserSearch
                          ? "No users match your search."
                          : "This client doesn't have any users yet."
                      }
                      onPaginationChange={(nextPage, nextPageSize) => {
                        setUsersPage(nextPage);
                        setUsersPageSize(nextPageSize);
                      }}
                      onEdit={(rowUser) => {
                        const u = users.find((x) => x.id === rowUser.id);
                        if (u) {
                          setSelectedUser(u);
                          setNewUserFullName(u.full_name || u.name || "");
                          setNewUserEmail(u.email || "");
                          setEditUserOpen(true);
                        }
                      }}
                      onDelete={(rowUser) => {
                        const u = users.find((x) => x.id === rowUser.id);
                        if (!u) return;
                        setPendingDeleteUser(u);
                        setConfirmDeleteOpen(true);
                      }}
                      isLoading={usersLoading}
                      onResend={async (userId: number) => {
                        try {
                          await resendClientUserInvitation(userId);
                          toast.success("Invitation resent successfully");
                        } catch (e: any) {
                          toast.error(e?.message || "Failed to resend email");
                        }
                      }}
                      onBulkDeleted={async (ids: number[]) => {
                        if (ids.length === 0) return;
                        setPendingBulkIds(ids);
                        setConfirmBulkOpen(true);
                      }}
                    />
                  </div>
                </>
              )}

              <Dialog
                  open={addUserOpen}
                  onOpenChange={(open) => {
                    if (!open) handleCloseAddUserModal();
                  }}
                >
                  <DialogContent
                    hideClose
                    className="w-[400px] max-w-[400px] overflow-hidden p-0 gap-0"
                    style={{
                      background: "#FFFFFF",
                      border: "1px solid #ECECEE",
                      borderRadius: 14,
                      boxShadow:
                        "0px 3px 6px 0px rgba(0, 0, 0, 0.04), 0px 10px 10px 0px rgba(0, 0, 0, 0.04), 0px 23px 14px 0px rgba(0, 0, 0, 0.02), 0px 41px 16px 0px rgba(0, 0, 0, 0.01), 0px 64px 18px 0px rgba(0, 0, 0, 0)",
                    }}
                    onInteractOutside={(e) => e.preventDefault()}
                    onEscapeKeyDown={(e) => e.preventDefault()}
                  >
                    <DialogHeader className="relative flex h-[50px] flex-row items-center border-b border-[#F0F2F4] px-5 py-0">
                      <DialogTitle
                        className="flex-1 pr-8 text-left text-[15px] font-semibold"
                        style={{
                          color: "#081F40",
                          fontFamily: "Inter, sans-serif",
                        }}
                      >
                        Add client user
                      </DialogTitle>
                      <button
                        type="button"
                        onClick={handleCloseAddUserModal}
                        className="absolute right-5 top-1/2 flex -translate-y-1/2 items-center justify-center rounded-sm p-0 text-[#384A65] transition-colors hover:text-[#081F40]"
                        aria-label="Close"
                        disabled={creatingUser}
                      >
                        <X className="h-5 w-5" strokeWidth={2} />
                      </button>
                    </DialogHeader>

                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        if (!creatingUser) handleCreateUser();
                      }}
                      className="flex flex-col"
                    >
                      <div className="space-y-6 px-5 py-5">
                        <div className="space-y-[6px]">
                          <Label
                            htmlFor="client-user-full-name"
                            className="text-[12px] font-medium"
                            style={{
                              color: "#526279",
                              fontFamily: "Inter, sans-serif",
                              lineHeight: "15px",
                              letterSpacing: "0.14px",
                            }}
                          >
                            Full name*
                          </Label>
                          <Input
                            id="client-user-full-name"
                            value={newUserFullName}
                            onChange={(e) => setNewUserFullName(e.target.value)}
                            placeholder="Enter full name"
                            disabled={creatingUser}
                            className="h-9 rounded-[6px] border-[#ECECEE] px-[10px] placeholder:text-[#818D9D] focus:border-[#1FAA73] focus:ring-2 focus:ring-[#1FAA73]/20"
                            style={{
                              fontFamily: "Inter, sans-serif",
                              fontSize: 13,
                              lineHeight: "16px",
                              letterSpacing: "0.14px",
                            }}
                          />
                        </div>

                        <div className="space-y-[6px]">
                          <Label
                            htmlFor="client-user-email"
                            className="text-[12px] font-medium"
                            style={{
                              color: "#526279",
                              fontFamily: "Inter, sans-serif",
                              lineHeight: "15px",
                              letterSpacing: "0.14px",
                            }}
                          >
                            Email address*
                          </Label>
                          <Input
                            id="client-user-email"
                            value={newUserEmail}
                            onChange={(e) => setNewUserEmail(e.target.value)}
                            placeholder="Enter email address"
                            type="email"
                            disabled={creatingUser}
                            className="h-9 rounded-[6px] border-[#ECECEE] px-[10px] placeholder:text-[#818D9D] focus:border-[#1FAA73] focus:ring-2 focus:ring-[#1FAA73]/20"
                            style={{
                              fontFamily: "Inter, sans-serif",
                              fontSize: 13,
                              lineHeight: "16px",
                              letterSpacing: "0.14px",
                            }}
                          />
                        </div>
                      </div>

                      <div className="flex h-[56px] items-center justify-end gap-3 border-t border-[#F0F2F4] px-5">
                        <Button
                          type="button"
                          variant="outline"
                          onClick={handleCloseAddUserModal}
                          disabled={creatingUser}
                          className="h-[34px] rounded-[8px] border-[1.3px] border-[#F0F1F3] bg-[#FAFBFB] px-[14px] py-[10px] text-[#384A65] shadow-none hover:bg-[#FAFBFB]"
                          style={{
                            fontFamily: "Inter, sans-serif",
                            fontSize: 13,
                            fontWeight: 500,
                            letterSpacing: "0.5px",
                          }}
                        >
                          Cancel
                        </Button>
                        <Button
                          type="submit"
                          disabled={
                            !newUserEmail.trim() ||
                            !newUserFullName.trim() ||
                            creatingUser
                          }
                          className="h-[34px] rounded-[8px] border-0 bg-[#1FAA73] px-[14px] py-2 text-white hover:bg-[#1a9466]"
                          style={{
                            fontFamily: "Inter, sans-serif",
                            fontSize: 13,
                            fontWeight: 500,
                            letterSpacing: "0.5px",
                          }}
                        >
                          {creatingUser ? "Adding..." : "Add"}
                        </Button>
                      </div>
                    </form>
                  </DialogContent>
                </Dialog>

                {editUserOpen && selectedUser && (
                  <div className="fixed inset-0 bg-black/30 flex items-center justify-center z-50">
                    <div
                      className="flex flex-col w-full max-w-[400px] overflow-hidden"
                      style={{
                        background: "#FFFFFF",
                        borderLeft: "1px solid #ECECEE",
                        boxShadow:
                          "0px 41px 16px rgba(0, 0, 0, 0.01), 0px 23px 14px rgba(0, 0, 0, 0.02), 0px 10px 10px rgba(0, 0, 0, 0.04), 0px 3px 6px rgba(0, 0, 0, 0.04)",
                        borderRadius: 14,
                      }}
                    >
                      {/* Header */}
                      <div
                        className="flex flex-row justify-between items-center shrink-0"
                        style={{
                          padding: "0 20px",
                          height: 50,
                          borderBottom: "1px solid #F0F2F4",
                        }}
                      >
                        <h3
                          className="flex-1 text-left"
                          style={{
                            fontFamily: "Inter, sans-serif",
                            fontWeight: 600,
                            fontSize: 15,
                            lineHeight: "18px",
                            color: "#081F40",
                          }}
                        >
                          Edit client user
                        </h3>
                        <button
                          type="button"
                          onClick={() => setEditUserOpen(false)}
                          className="p-1 rounded-sm text-[#384A65] hover:text-[#081F40] transition-colors flex items-center justify-center"
                          aria-label="Close"
                        >
                          <X className="h-5 w-5" strokeWidth={1.3} />
                        </button>
                      </div>

                      {/* Form */}
                      <div
                        className="flex flex-col w-full"
                        style={{ padding: 20, gap: 24 }}
                      >
                        <div className="flex flex-col w-full" style={{ gap: 6 }}>
                          <label
                            style={{
                              fontFamily: "Inter, sans-serif",
                              fontWeight: 500,
                              fontSize: 12,
                              lineHeight: "15px",
                              letterSpacing: "0.14px",
                              color: "#526279",
                            }}
                          >
                            Full name*
                          </label>
                          <Input
                            value={newUserFullName}
                            onChange={(e) => setNewUserFullName(e.target.value)}
                            placeholder={
                              selectedUser.full_name || selectedUser.name || ""
                            }
                            disabled={creatingUser}
                            className="w-full"
                            style={{
                              height: 36,
                              padding: "0 10px",
                              fontFamily: "Inter, sans-serif",
                              fontWeight: 400,
                              fontSize: 13,
                              lineHeight: "16px",
                              letterSpacing: "0.14px",
                              color: "#081F40",
                              background: "#FFFFFF",
                              border: "1px solid #ECECEE",
                              borderRadius: 6,
                            }}
                          />
                        </div>
                        <div className="flex flex-col w-full" style={{ gap: 6 }}>
                          <label
                            style={{
                              fontFamily: "Inter, sans-serif",
                              fontWeight: 500,
                              fontSize: 12,
                              lineHeight: "15px",
                              letterSpacing: "0.14px",
                              color: "#526279",
                            }}
                          >
                            Email address*
                          </label>
                          <Input
                            value={selectedUser.email}
                            readOnly
                            className="w-full"
                            style={{
                              height: 36,
                              padding: "0 10px",
                              fontFamily: "Inter, sans-serif",
                              fontWeight: 400,
                              fontSize: 13,
                              lineHeight: "16px",
                              letterSpacing: "0.14px",
                              color: "#081F40",
                              background: "#FFFFFF",
                              border: "1px solid #ECECEE",
                              borderRadius: 6,
                            }}
                          />
                        </div>
                      </div>

                      {/* Footer */}
                      <div
                        className="flex flex-row justify-end items-center shrink-0"
                        style={{
                          padding: "0 20px",
                          height: 56,
                          borderTop: "1px solid #F0F2F4",
                          gap: 12,
                        }}
                      >
                        <button
                          type="button"
                          onClick={() => setEditUserOpen(false)}
                          disabled={creatingUser}
                          style={{
                            display: "flex",
                            flexDirection: "row",
                            justifyContent: "center",
                            alignItems: "center",
                            padding: "10px 14px",
                            width: 74,
                            height: 34,
                            background: "#FAFBFB",
                            border: "1.3px solid #F0F1F3",
                            borderRadius: 8,
                            fontFamily: "Inter, sans-serif",
                            fontWeight: 500,
                            fontSize: 13,
                            lineHeight: "16px",
                            letterSpacing: "0.5px",
                            color: "#384A65",
                            cursor: creatingUser ? "not-allowed" : "pointer",
                          }}
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          onClick={handleUpdateUser}
                          disabled={
                            !newUserFullName?.trim() || creatingUser
                          }
                          style={{
                            display: "flex",
                            flexDirection: "row",
                            justifyContent: "center",
                            alignItems: "center",
                            padding: "8px 14px",
                            width: 77,
                            height: 34,
                            background: "#1FAA73",
                            borderRadius: 8,
                            fontFamily: "Inter, sans-serif",
                            fontWeight: 500,
                            fontSize: 13,
                            lineHeight: "16px",
                            letterSpacing: "0.5px",
                            color: "#FFFFFF",
                            border: "none",
                            cursor:
                              !newUserFullName?.trim() || creatingUser
                                ? "not-allowed"
                                : "pointer",
                            opacity:
                              !newUserFullName?.trim() || creatingUser ? 0.6 : 1,
                          }}
                        >
                          {creatingUser ? "Saving..." : "Update"}
                        </button>
                      </div>
                    </div>
                  </div>
                )}

                {/* Removed internal delete modal to avoid double modal experience; handled via confirm dialog */}
              </div>
          )}

          {activeTab === "projects" && (
            <div
              className="flex flex-col gap-4"
              style={{ fontFamily: "Inter, sans-serif" }}
            >
              {showProjectsEmptyState ? (
                <ProjectEmptyState onCreateProject={() => setNewProjectOpen(true)} />
              ) : (
                <>
                  {/* Toolbar - identical to Users tab */}
                  <div
                    className="flex flex-row justify-between items-center gap-2"
                    style={{
                      padding: "14px 0",
                      fontFamily: "Inter, sans-serif",
                    }}
                  >
                    {/* Unified search container */}
                    <div
                      className="flex items-stretch shrink-0 overflow-hidden"
                      style={{
                        width: 320,
                        height: 36,
                        border: "1px solid #EAECEF",
                        borderRadius: 8,
                        background: "white",
                        paddingLeft: 10,
                        paddingRight: 10,
                        paddingTop: 4,
                        paddingBottom: 4,
                      }}
                    >
                      {/* Search portion (left) */}
                      <div
                        className="flex items-center gap-2 flex-1 min-w-0"
                        style={{
                          background: "white",
                        }}
                      >
                        <Search
                          style={{ width: 18, height: 18, flexShrink: 0, color: "rgba(8,31,64,0.7)" }}
                        />
                        <input
                          type="text"
                          value={projectSearch}
                          onChange={(e) => {
                            setProjectSearch(e.target.value);
                            setPage(1);
                          }}
                          placeholder="Search by Project"
                          className="flex-1 bg-transparent outline-none border-none min-w-0 placeholder:text-[rgba(8,31,64,0.7)]"
                          style={{
                            fontFamily: "Inter, sans-serif",
                            fontSize: 13,
                            fontWeight: 400,
                            color: "#081F40",
                            lineHeight: 1.21,
                            padding: 0,
                          }}
                        />
                      </div>

                    </div>

                    <div className="flex flex-row items-center gap-[15px]">
                      <button
                        type="button"
                        onClick={() => setNewProjectOpen(true)}
                        className="flex flex-row items-center justify-center gap-2 rounded-[8px] shrink-0 transition-colors hover:opacity-90"
                        style={{
                          padding: "10px 12px 10px 10px",
                          background: "#1FAA73",
                          color: "#FFFFFF",
                          fontSize: 13,
                          fontWeight: 500,
                          lineHeight: 1.21,
                          fontFamily: "Inter, sans-serif",
                          border: "none",
                          cursor: "pointer",
                        }}
                      >
                        <Plus style={{ width: 14, height: 14, flexShrink: 0 }} />
                        Create project
                      </button>
                    </div>
                  </div>

                  <div className="flex-1 min-h-0">
                    <DataTable
                      columns={clientColumns as any}
                      data={[...projects].sort((a, b) =>
                        (a.project_name || "").localeCompare(b.project_name || "")
                      ) as any}
                      totalItems={projectsTotal}
                      currentPage={page}
                      pageSize={pageSize}
                      isLoading={projectsLoading}
                      emptyMessage={
                        deferredProjectSearch
                          ? "No projects match your search."
                          : "This client doesn't have any projects yet."
                      }
                      onPaginationChange={(newPage, newPageSize) => {
                        setPage(newPage);
                        setPageSize(newPageSize);
                      }}
                      hideCheckboxes={true}
                      fullWidth
                    />
                  </div>
                </>
              )}
            </div>
          )}

          <NewProjectDialog
            open={newProjectOpen}
            onOpenChange={(open) => {
              setNewProjectOpen(open);
              if (!open) fetchClientProjects();
            }}
            existingProjects={projects.map((p) => ({ name: p.project_name }))}
            presetClient={client ? { id: client.id, name: client.name } : null}
          />

          {activeTab === "quality" && (
            <div
              className="flex flex-col gap-4"
              style={{ fontFamily: "Inter, sans-serif" }}
            >
              {showQualityEmptyState ? (
                <QualityEmptyState
                  onCreateFramework={() =>
                    router.push(
                      `/quality/new?clientId=${clientId}&returnTo=${encodeURIComponent(`/clients/${clientId}?tab=quality`)}`
                    )
                  }
                />
              ) : (
                <>
                  {/* Toolbar - same structure as Users tab */}
                  <div
                    className="flex flex-row justify-between items-center gap-2"
                    style={{
                      padding: "14px 0",
                      fontFamily: "Inter, sans-serif",
                    }}
                  >
                    {/* Search bar - same as Users */}
                    <div
                      className="flex items-stretch shrink-0 overflow-hidden"
                      style={{
                        width: 360,
                        height: 36,
                        border: "1px solid #E5E7EB",
                        borderRadius: 8,
                        background: "white",
                      }}
                    >
                      <div
                        className="flex items-center gap-2 flex-1 min-w-0"
                        style={{
                          paddingLeft: 12,
                          paddingRight: 12,
                          background: "white",
                        }}
                      >
                        <Search
                          style={{ width: 18, height: 18, flexShrink: 0, color: "#6B7280" }}
                        />
                        <input
                          type="text"
                          value={qualitySearch}
                          onChange={(e) => setQualitySearch(e.target.value)}
                          placeholder="Search by Name"
                          className="flex-1 bg-transparent outline-none border-none min-w-0 placeholder:text-[#6B7280]"
                          style={{
                            fontFamily: "Inter, sans-serif",
                            fontSize: 13,
                            fontWeight: 400,
                            color: "rgba(8,31,64,0.85)",
                            lineHeight: 1.21,
                          }}
                        />
                      </div>
                    </div>
                    <div className="flex flex-row items-center gap-[15px]">
                      <button
                        type="button"
                        onClick={() => setShowLiveCalculator((v) => !v)}
                        className="flex flex-row justify-center items-center gap-2 rounded-[8px] shrink-0 h-9 px-3 border box-border"
                        style={{
                          background: "#FAFBFB",
                          borderWidth: "1.3px",
                          borderColor: "#F0F1F3",
                        }}
                      >
                        <Calculator style={{ width: 14, height: 14, flexShrink: 0, color: "#384A65" }} />
                        <span
                          className="font-medium text-[13px] leading-[1.21]"
                          style={{ color: "#384A65" }}
                        >
                          Live calculator
                        </span>
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          router.push(
                            `/quality/new?clientId=${clientId}&returnTo=${encodeURIComponent(`/clients/${clientId}?tab=quality`)}`
                          )
                        }
                        className="flex flex-row items-center justify-center gap-2 rounded-[8px] shrink-0 transition-colors hover:opacity-90"
                        style={{
                          padding: "10px 12px 10px 10px",
                          background: "#1FAA73",
                          color: "#FFFFFF",
                          fontSize: 13,
                          fontWeight: 500,
                          lineHeight: 1.21,
                          fontFamily: "Inter, sans-serif",
                          border: "none",
                          cursor: "pointer",
                        }}
                      >
                        <Plus style={{ width: 14, height: 14, flexShrink: 0 }} />
                        New framework
                      </button>
                    </div>
                  </div>

                  <div className="flex-1 min-h-0 relative">
                    <div className="w-full min-w-0">
                      {frameworks.length === 0 ? (
                        <EmptyState
                          title="Quality Section"
                          description="This is where quality-related information will be displayed."
                        />
                      ) : (
                        <div className="w-full">
                          <QualityFrameworksTable
                            className="w-full"
                            frameworks={frameworks.filter((f) => {
                              const q = qualitySearch.trim().toLowerCase();
                              if (!q) return true;
                              return f.name.toLowerCase().includes(q);
                            })}
                            onSetDefault={async (id: number) => {
                              try {
                                const updated =
                                  await setClientQualityFrameworkDefault(
                                    parseInt(clientId),
                                    id
                                  );

                                setFrameworks((prev) => {
                                  const next = prev.map((p) =>
                                    p.id === (updated as any).id
                                      ? (updated as any)
                                      : {
                                        ...p,
                                        isDefault: p.id === (updated as any).id,
                                      }
                                  );
                                  return next;
                                });

                                setSelectedFrameworkId((updated as any).id);
                                toast.success("Default framework updated");
                              } catch (e: any) {
                                console.error("Failed to set default framework", e);
                                toast.error(
                                  e?.message || "Failed to set default framework"
                                );
                              }
                            }}
                            onDuplicate={(id: number) => {
                              router.push(
                                `/quality/${id}/copy?clientId=${clientId}&returnTo=${encodeURIComponent(`/clients/${clientId}?tab=quality`)}`
                              );
                            }}
                            onDisable={(id: number) => {
                              setFrameworks((prev) => {
                                const updated = prev.map((p) =>
                                  p.id === id
                                    ? { ...p, status: "Disabled", isDefault: false }
                                    : p
                                );
                                if (selectedFrameworkId === id) {
                                  const firstActive = updated.find(
                                    (f) => f.status !== "Disabled"
                                  );
                                  setSelectedFrameworkId(firstActive?.id ?? null);
                                }
                                return updated;
                              });
                              toast.success("Framework disabled");
                            }}
                            onDelete={(id: number) => {
                              setPendingDeleteFrameworkId(id);
                              setConfirmDeleteFrameworkOpen(true);
                            }}
                            onEdit={(id: number) => {
                              router.push(
                                `/quality/${id}?clientId=${clientId}&returnTo=${encodeURIComponent(`/clients/${clientId}?tab=quality`)}`
                              );
                            }}
                          />

                          {false && (
                            <div className="mt-2 rounded-[14px] border-2 border-dashed border-gray-300 p-4 text-gray-700">
                              Default framework is snapshoted onto{" "}
                              <strong>new jobs</strong> so historical results remain
                              stable when defaults change.
                            </div>
                          )}
                        </div>
                      )}
                    </div>

                    {showLiveCalculator && (
                      <QualityLiveCalculatorSheet
                        frameworks={frameworks}
                        initialFrameworkId={selectedFrameworkId}
                        onClose={() => setShowLiveCalculator(false)}
                      />
                    )}
                  </div>
                </>
              )}
            </div>
          )}

          {activeTab === "taxonomy" && (
            <div className="pt-2">
              <TaxonomyTab clientId={parseInt(clientId)} />
            </div>
          )}

          {activeTab === "resources" && (
            <div className="px-5 space-y-4">
              <ResourcesTab clientId={clientId} />
            </div>
          )}

          {activeTab === "analytics" && <ClientAnalyticsTab clientId={parseInt(clientId)} />}

          {/* Info: static mock notice (only show on Quality tab) */}
          {activeTab === "quality" && false && (
            <StaticNotice className="mt-6">
              Users / Projects / Resources are static in this mock. Only{" "}
              <strong className="text-gray-800">Quality</strong> is interactive.
            </StaticNotice>
          )}

          {/* Delete single user confirmation */}
          <ConfirmationModal
            isOpen={confirmDeleteOpen}
            onClose={() => {
              setConfirmDeleteOpen(false);
              setPendingDeleteUser(null);
            }}
            onConfirm={async () => {
              if (!pendingDeleteUser) return;
              try {
                await deleteClientUser(
                  parseInt(clientId),
                  pendingDeleteUser.id
                );
                clientToast.userDeleted();
                await fetchClientUsers();
              } catch (e: any) {
                clientToast.error(e?.message || "Failed to delete user");
              } finally {
                setConfirmDeleteOpen(false);
                setPendingDeleteUser(null);
              }
            }}
            title="Delete Client User"
            message={`Are you sure you want to delete "${pendingDeleteUser?.email || ""
              }"? This action cannot be undone.`}
            confirmText="Delete"
            variant="danger"
          />

          {/* Delete bulk users confirmation */}
          <ConfirmationModal
            isOpen={confirmBulkOpen}
            onClose={() => {
              setConfirmBulkOpen(false);
              setPendingBulkIds([]);
            }}
            onConfirm={async () => {
              if (pendingBulkIds.length === 0) return;
              try {
                const res = await bulkDeleteClientUsers(pendingBulkIds);
                if (res.success) {
                  clientToast.usersDeleted();
                  await fetchClientUsers();
                } else {
                  clientToast.error(res.message || "Failed to delete selected users");
                }
              } catch (e: any) {
                clientToast.error(e?.message || "Failed to delete selected users");
              } finally {
                setConfirmBulkOpen(false);
                setPendingBulkIds([]);
              }
            }}
            title="Delete Selected Users"
            message={`Are you sure you want to delete ${pendingBulkIds.length
              } selected user${pendingBulkIds.length > 1 ? "s" : ""
              }? This action cannot be undone.`}
            confirmText="Delete All"
            variant="danger"
          />

          {/* Delete framework confirmation */}
          <ConfirmationModal
            isOpen={confirmDeleteFrameworkOpen}
            onClose={() => {
              setConfirmDeleteFrameworkOpen(false);
              setPendingDeleteFrameworkId(null);
            }}
            onConfirm={async () => {
              if (pendingDeleteFrameworkId === null) return;
              try {
                // call backend to delete the framework
                const res = await deleteClientQualityFramework(
                  pendingDeleteFrameworkId
                );
                if (!res.success) {
                  throw new Error(res.message || "Delete failed");
                }

                // remove from local state after successful delete
                setFrameworks((prev) => {
                  const next = prev.filter(
                    (p) => p.id !== pendingDeleteFrameworkId
                  );
                  if (selectedFrameworkId === pendingDeleteFrameworkId) {
                    setSelectedFrameworkId(next[0]?.id ?? null);
                  }
                  return next;
                });

                toast.success("Framework deleted");
              } catch (e: any) {
                console.error("Failed to delete framework", e);
                toast.error(e?.message || "Failed to delete framework");
              } finally {
                setConfirmDeleteFrameworkOpen(false);
                setPendingDeleteFrameworkId(null);
              }
            }}
            title="Delete Framework"
            message={`Are you sure you want to delete "${frameworks.find((f) => f.id === pendingDeleteFrameworkId)?.name ||
              ""
              }"? This action cannot be undone.`}
            confirmText="Delete"
            variant="danger"
          />

          {/* Edit Client Modal */}
          <EditClientModal
            isOpen={editClientOpen}
            onClose={() => setEditClientOpen(false)}
            onSubmit={async (data: { name: string }) => {
              if (!client) return;
              try {
                const payload: UpdateClientPayload = { name: data.name };
                await updateClient(client.id, payload);
                toast.success("Client updated successfully");
                await fetchClient();
                setEditClientOpen(false);
              } catch (e: any) {
                toast.error(e?.message || "Failed to update client");
              }
            }}
            client={client as any}
          />
        </div>
      </main>

      <PricingSidebar open={pricingOpen} onOpenChange={setPricingOpen} clientName={client?.name} />
    </div>
  );
}
