"use client";

import { useEffect, useState, useRef } from "react";
import { useRouter } from "next/navigation";
import AppLogo from "@/assets/app-logo";
import { LogOut } from "lucide-react";
import Image from "next/image";
import {
  getUserInfoCookie,
  getAuthCookie,
  clearAuthCookies,
} from "@/lib/cookie";
import { cn } from "@/utils/cn";

interface NavBarProps {
  isAuthenticated?: boolean;
  user?: {
    name: string;
    role: string;
    avatarUrl?: string;
  };
}

export function NavBar({
  isAuthenticated: propIsAuthenticated,
  user: propUser,
}: NavBarProps) {
  const router = useRouter();
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  // Close dropdown when clicking outside
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setIsDropdownOpen(false);
      }
    }

    if (isDropdownOpen) {
      document.addEventListener("mousedown", handleClickOutside);
    }

    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [isDropdownOpen]);

  const handleLogout = () => {
    clearAuthCookies();
    setIsDropdownOpen(false);
    router.push("/vendor/sign-in");
  };

  // Use prop values if provided, otherwise use cookie values
  const cookieIsAuthenticated = !!getAuthCookie();
  const cookieUserInfo = getUserInfoCookie();
  const finalIsAuthenticated =
    propIsAuthenticated !== undefined
      ? propIsAuthenticated
      : cookieIsAuthenticated;

  const finalUser =
    propUser ||
    (cookieUserInfo
      ? {
          name: cookieUserInfo.display_name,
          role: cookieUserInfo.role,
        }
      : null);

  const getInitials = (name: string) => {
    const parts = name.trim().split(/\s+/);
    if (parts.length >= 2) {
      return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
    }
    return name.slice(0, 2).toUpperCase();
  };

  return (
    <nav className="flex h-[56px] w-full items-center justify-between border-b border-[#081F400F] bg-white px-5 py-3">
      {/* Left side: Logo */}
      <div className="flex items-center">
        <AppLogo className="h-[19px] w-[74px]" />
      </div>

      {/* Right side: Actions & Profile */}
      {finalIsAuthenticated && finalUser && finalUser.name && (
        <div className="flex items-center gap-5">
          {/* User Profile with Dropdown */}
          <div className="relative flex items-center gap-2" ref={dropdownRef}>
            <button
              onClick={() => setIsDropdownOpen(!isDropdownOpen)}
              className="motion-press relative flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center overflow-hidden rounded-full bg-[#081F40] text-[11px] font-semibold text-white transition-colors hover:bg-[#081F40CC]"
            >
              {finalUser.avatarUrl ? (
                <Image
                  src={finalUser.avatarUrl}
                  alt={finalUser.name}
                  fill
                  className="object-cover"
                />
              ) : (
                getInitials(finalUser.name)
              )}
            </button>
            <div className="flex flex-col leading-tight">
              <span className="text-[13px] font-semibold text-[#081F40]">
                {finalUser.name}
              </span>
              <span className="text-[12px] font-normal text-[#081F40B2]">
                {finalUser.role}
              </span>
            </div>

            {/* Dropdown Menu */}
            <div
              className={cn(
                "absolute top-full right-0 z-50 mt-2 w-48 rounded-lg border border-[#081F400F] bg-white shadow-lg transition-[opacity,transform] duration-[var(--motion-fast)] ease-[var(--motion-spring-soft)]",
                isDropdownOpen
                  ? "pointer-events-auto translate-y-0 opacity-100"
                  : "pointer-events-none -translate-y-1 opacity-0"
              )}
              aria-hidden={!isDropdownOpen}
            >
              <div className="p-1">
                <button
                  onClick={handleLogout}
                  className="flex w-full cursor-pointer items-center gap-2 rounded-md px-3 py-2 text-sm text-[#081F40] transition-colors hover:bg-[#081F4008]"
                >
                  <LogOut className="h-4 w-4" />
                  <span>Logout</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </nav>
  );
}
