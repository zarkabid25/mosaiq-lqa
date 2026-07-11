"use client";

import Link from "next/link";
import clsx from "clsx";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Award,
  BriefcaseBusiness,
  Building2,
  Cable,
  FolderKanban,
  HardDrive,
  KeyRound,
  LogOut,
  PanelRightClose,
  PanelRightOpen,
  UsersRound,
  Workflow,
} from "lucide-react";
import { toast } from "@/lib/toast";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { logout } from "@/store/features/auth/authSlice";
import { useAppDispatch, useAppSelector } from "@/store/hooks";
import { apiRequest } from "@/services/api";
import { logout as apiLogout } from "@/services/authService";
import { ConfirmationModal } from "@/components/users/enhanced-users-table/confirmation-modal";
import {
  addJobQueueCountAdjustedListener,
  addJobQueueCountUpdatedListener,
  addJobQueueRefreshRequestedListener,
} from "@/lib/job-queue-events";

interface AppSidebarProps {
  currentPage?: "projects" | "jobs" | "job-creation" | "clients";
  onNavigate?: (page: string) => void;
  showBackButton?: boolean;
  backButtonText?: string;
  onBack?: () => void;
  isCollapsed?: boolean;
  onToggleSidebar?: () => void;
}

type NavItem = {
  label: string;
  href: string;
  hrefClient?: string;
  icon: typeof FolderKanban;
  roles: readonly string[];
  group: "primary" | "secondary";
  showBadge?: boolean;
};

const navItems: NavItem[] = [
  {
    label: "Projects",
    href: "/projects",
    icon: FolderKanban,
    roles: ["admin", "manager", "client"],
    group: "primary",
  },
  {
    label: "Clients",
    href: "/clients",
    icon: Building2,
    roles: ["admin", "manager"],
    group: "primary",
  },
  {
    label: "Jobs Queue",
    href: "/jobs-queue",
    icon: BriefcaseBusiness,
    roles: ["admin", "manager"],
    group: "primary",
    showBadge: true,
  },
  {
    label: "Connectors",
    href: "/connectors",
    icon: Cable,
    roles: ["admin", "manager"],
    group: "primary",
  },
  {
    label: "Users",
    href: "/users",
    hrefClient: "/client-users",
    icon: UsersRound,
    roles: ["admin", "manager", "client"],
    group: "primary",
  },
  {
    label: "Access Token",
    href: "/access-token",
    icon: KeyRound,
    roles: ["admin", "manager"],
    group: "primary",
  },
  {
    label: "Administration",
    href: "/administration",
    icon: Workflow,
    roles: ["admin"],
    group: "primary",
  },
  {
    label: "Resources",
    href: "/resources",
    icon: HardDrive,
    roles: ["client"],
    group: "secondary",
  },
  {
    label: "Quality",
    href: "/quality",
    icon: Award,
    roles: ["client"],
    group: "secondary",
  },
];

const COLLAPSED_RAIL_WIDTH = "w-[56px]";
const EXPANDED_RAIL_WIDTH = "w-[220px]";

function SidebarToggleIcon({ isCollapsed }: { isCollapsed: boolean }) {
  return isCollapsed ? (
    <PanelRightClose className="h-4 w-4 shrink-0 text-white/80" strokeWidth={1.8} />
  ) : (
    <PanelRightOpen className="h-4 w-4 shrink-0 text-white/80" strokeWidth={1.8} />
  );
}

export function AppSidebar({
  isCollapsed = true,
  onToggleSidebar,
}: AppSidebarProps) {
  const pathname = usePathname();
  const dispatch = useAppDispatch();
  const user = useAppSelector((s) => s.auth.user);
  const accessToken = useAppSelector((s) => s.auth.token);
  const refreshToken = useAppSelector((s) => s.auth.refreshToken);
  const [jobQueueCount, setJobQueueCount] = useState(0);
  const [logoutConfirmOpen, setLogoutConfirmOpen] = useState(false);

  const userRole = String(user?.role || "").toLowerCase();
  const filteredNavItems = navItems.filter((item) => item.roles.includes(userRole));
  const primaryItems = filteredNavItems.filter((item) => item.group === "primary");
  const secondaryItems = filteredNavItems.filter((item) => item.group === "secondary");
  const showSeparatedSecondaryGroup = userRole !== "client";

  useEffect(() => {
    if (userRole !== "admin" && userRole !== "manager") {
      setJobQueueCount(0);
      return;
    }

    const fetchJobQueueCount = async () => {
      try {
        const response: any = await apiRequest(
          "/jobs/ai-processing/queue/status/",
          "GET"
        );

        if (response.success) {
          const totalJobs =
            (response.queue_status?.total_pending || 0) +
            (response.queue_status?.total_processing || 0);
          setJobQueueCount(totalJobs);
          return;
        }

        setJobQueueCount(0);
      } catch (error) {
        const msg = (error as { message?: string })?.message || "Unknown error";
        console.warn("Error fetching job queue count:", msg);
        setJobQueueCount(0);
      }
    };

    void fetchJobQueueCount();

    const removeCountListener = addJobQueueCountUpdatedListener((count) => {
      setJobQueueCount(count);
    });

    const removeAdjustedListener = addJobQueueCountAdjustedListener((delta) => {
      setJobQueueCount((prev) => Math.max(0, prev + delta));
    });

    const removeRefreshListener = addJobQueueRefreshRequestedListener(() => {
      void fetchJobQueueCount();
    });

    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        void fetchJobQueueCount();
      }
    };

    document.addEventListener("visibilitychange", handleVisibilityChange);

    const interval = setInterval(
      fetchJobQueueCount,
      jobQueueCount > 0 ? 5000 : 15000,
    );

    return () => {
      clearInterval(interval);
      removeCountListener();
      removeAdjustedListener();
      removeRefreshListener();
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, [jobQueueCount, userRole]);

  const handleLogout = async () => {
    try {
      if (accessToken && refreshToken) {
        await apiLogout(refreshToken, accessToken);
      }
    } catch {
      // Best effort logout.
    }

    dispatch(logout());
    toast.success("Logged out successfully");
    window.location.href = "/login";
  };

  const getInitials = () =>
    (user?.display_name || user?.email || "User")
      .split(" ")
      .filter(Boolean)
      .map((word) => word[0]?.toUpperCase())
      .slice(0, 2)
      .join("");

  const renderNavItem = (item: NavItem) => {
    const actualHref =
      userRole === "client" && item.hrefClient ? item.hrefClient : item.href;
    const isActive =
      pathname === actualHref || pathname.startsWith(`${actualHref}/`);
    const Icon = item.icon;

    const navLink = (
      <Link
        href={actualHref}
        aria-label={item.label}
        className={clsx(
          "group relative flex items-center rounded-[10px] transition-all duration-200",
          isCollapsed
            ? "h-8 w-8 justify-center"
            : "h-10 w-full gap-3 px-3",
          isActive
            ? "bg-[#f5f5f5] text-[#000408]"
            : "text-white hover:bg-white/8"
        )}
      >
        <Icon
          className={clsx(
            "h-4 w-4 shrink-0 transition-opacity duration-200",
            isActive ? "opacity-100" : "opacity-70 group-hover:opacity-100"
          )}
          strokeWidth={2.1}
        />
        {!isCollapsed ? (
          <span className="truncate text-[14px] font-medium leading-5">{item.label}</span>
        ) : null}
        {item.showBadge && jobQueueCount > 0 ? (
          <span
            className={clsx(
              "min-w-[16px] rounded-full bg-[#009e74] px-1 text-center text-[9px] font-semibold leading-4 text-white",
              isCollapsed ? "absolute -right-1.5 -top-1.5" : "ml-auto"
            )}
          >
            {jobQueueCount > 99 ? "99+" : jobQueueCount}
          </span>
        ) : null}
      </Link>
    );

    if (!isCollapsed) {
      return <li key={actualHref} className="w-full">{navLink}</li>;
    }

    return (
      <li key={actualHref}>
        <Tooltip>
          <TooltipTrigger asChild>{navLink}</TooltipTrigger>
          <TooltipContent side="right">{item.label}</TooltipContent>
        </Tooltip>
      </li>
    );
  };

  return (
    <TooltipProvider delayDuration={150}>
      <aside
        className={clsx(
          "flex h-screen min-h-0 flex-col border-r border-white/5 bg-[#000408] py-5",
          isCollapsed ? COLLAPSED_RAIL_WIDTH : EXPANDED_RAIL_WIDTH
        )}
      >
        <div
          className={clsx(
            "flex min-h-0 flex-1 flex-col",
            isCollapsed ? "items-center px-[14px]" : "px-3"
          )}
        >
          <div
            className={clsx(
              "flex w-full",
              isCollapsed ? "flex-col items-center gap-6" : "items-center justify-between px-2"
            )}
          >
            <Link
              href="/projects"
              aria-label="MosAIQ LQA home"
              className={clsx("flex items-center", isCollapsed ? "h-[23px] w-6 justify-center" : "gap-3")}
            >
              <img
                src="/logo-sidebar.png"
                alt="MosAIQ LQA"
                width={24}
                height={23}
                className="block h-[23px] w-6 max-w-none"
              />
              {!isCollapsed ? (
                <span className="text-[16px] font-semibold tracking-[0.01em] text-white">MosAIQ LQA</span>
              ) : null}
            </Link>

            {onToggleSidebar ? (
              isCollapsed ? (
                <Tooltip>
                  <TooltipTrigger asChild>
                    <button
                      type="button"
                      onClick={onToggleSidebar}
                      aria-label="Expand sidebar"
                      className="flex h-5 w-5 items-center justify-center text-white/70 transition-colors hover:text-white"
                    >
                      <SidebarToggleIcon isCollapsed />
                    </button>
                  </TooltipTrigger>
                  <TooltipContent side="right">Expand sidebar</TooltipContent>
                </Tooltip>
              ) : (
                <button
                  type="button"
                  onClick={onToggleSidebar}
                  aria-label="Collapse sidebar"
                  className="flex h-8 w-8 items-center justify-center rounded-[8px] text-white/70 transition-colors hover:bg-white/8 hover:text-white"
                >
                  <SidebarToggleIcon isCollapsed={false} />
                </button>
              )
            ) : null}
          </div>

          <nav
            className={clsx(
              "mt-6 flex min-h-0 flex-1 flex-col",
              isCollapsed ? "items-center" : ""
            )}
          >
            <ul className={clsx("flex flex-col gap-2", isCollapsed ? "items-center" : "w-full")}>
              {primaryItems.map(renderNavItem)}
            </ul>
            {secondaryItems.length ? (
              <ul
                className={clsx(
                  "flex flex-col gap-2",
                  showSeparatedSecondaryGroup ? "mt-6 pt-6" : "mt-2 pt-0",
                  isCollapsed ? "items-center" : "w-full"
                )}
              >
                {secondaryItems.map(renderNavItem)}
              </ul>
            ) : null}
          </nav>
        </div>

        <div
          className={clsx(
            "mt-auto flex flex-col gap-4 pt-6",
            isCollapsed ? "items-center px-[10px]" : "px-3"
          )}
        >
          {isCollapsed ? (
            <Tooltip>
              <TooltipTrigger asChild>
                <button
                  type="button"
                  onClick={() => setLogoutConfirmOpen(true)}
                  className="flex h-8 w-8 items-center justify-center rounded-[8px] bg-white/8 text-white transition-colors hover:bg-white/12"
                  aria-label="Logout"
                >
                  <LogOut className="h-4 w-4 text-white/80" strokeWidth={2.1} />
                </button>
              </TooltipTrigger>
              <TooltipContent side="right">Logout</TooltipContent>
            </Tooltip>
          ) : (
            <button
              type="button"
              onClick={() => setLogoutConfirmOpen(true)}
              className="flex h-10 w-full items-center justify-start gap-3 rounded-[8px] border border-white/10 bg-white/10 px-3 text-white transition-colors hover:bg-white/15 hover:text-white"
              aria-label="Logout"
            >
              <LogOut className="h-4 w-4" strokeWidth={2.1} />
              <span className="text-[14px] font-medium leading-none">Logout</span>
            </button>
          )}

          <div
            className={clsx(
              "flex text-white transition-transform",
              isCollapsed
                ? "h-9 w-9 items-center justify-center rounded-full border border-white/10 bg-white/10 text-[11px] font-semibold shadow-[0_8px_24px_rgba(0,0,0,0.35)]"
                : "w-full items-center gap-3 rounded-[12px] border border-white/10 bg-white/10 px-3 py-2 text-left shadow-[0_8px_24px_rgba(0,0,0,0.35)]"
            )}
            aria-label="User profile"
          >
            {isCollapsed ? (
              getInitials()
            ) : (
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-white/10 bg-white/10 text-[11px] font-semibold">
                {getInitials()}
              </span>
            )}
            {!isCollapsed ? (
              <span className="min-w-0">
                <span className="block truncate text-[13px] font-medium leading-5">
                  {user?.display_name || user?.email?.split("@")[0] || "User"}
                </span>
                <span className="block truncate text-[11px] leading-4 text-white/60">
                  {user?.email || "user@example.com"}
                </span>
              </span>
            ) : null}
          </div>
        </div>
      </aside>
      <ConfirmationModal
        isOpen={logoutConfirmOpen}
        onClose={() => setLogoutConfirmOpen(false)}
        onConfirm={() => {
          setLogoutConfirmOpen(false);
          void handleLogout();
        }}
        title="Logout"
        message="Are you sure you want to logout?"
        confirmText="Confirm"
        cancelText="Cancel"
        variant="danger"
      />
    </TooltipProvider>
  );
}
