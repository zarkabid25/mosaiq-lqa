"use client"

import { useMemo, useState } from "react"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Check, ChevronDown } from "lucide-react"
import { cn } from "@/lib/utils"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { useAllUsers } from "@/reactQuery/hooks/useAllUsers"
import type { User } from "@/types/user.types"

interface HumansConfigStepProps {
  data: {
    translator: string | number
    reviewer: string | number
    arbitrator: string | number
  }
  onChange: (data: any) => void
  users?: User[]
  usersLoading?: boolean
  usersError?: boolean
}

type UserType = "reviewer" | "translator" | "arbitrator"

export function WorkflowStep({
  data,
  onChange,
  users,
  usersLoading,
  usersError,
}: HumansConfigStepProps) {
  const [reviewerOpen, setReviewerOpen] = useState(false)
  const [translatorOpen, setTranslatorOpen] = useState(false)
  const [arbitratorOpen, setArbitratorOpen] = useState(false)

  const [reviewerSearch, setReviewerSearch] = useState("")
  const [translatorSearch, setTranslatorSearch] = useState("")
  const [arbitratorSearch, setArbitratorSearch] = useState("")
  const {
    data: queriedUsers = [],
    isLoading: queriedUsersLoading,
    isError: queriedUsersError,
  } = useAllUsers({
    enabled: users === undefined,
  })
  const allUsers = users ?? queriedUsers
  const isLoading = usersLoading ?? queriedUsersLoading
  const isError = usersError ?? queriedUsersError
  const eligibleUsers = useMemo(
    () =>
      allUsers.filter((user) => {
        const normalizedRole = String(user.role || "").toLowerCase()
        const normalizedStatus = String(user.status || "").toLowerCase()
        return normalizedRole === "linguist" && normalizedStatus === "active"
      }),
    [allUsers]
  )
  const hasUsers = eligibleUsers.length > 0

  const getUserDisplayLabel = (user: User) =>
    user.display_name?.trim() ||
    `${user.first_name || ""} ${user.last_name || ""}`.trim() ||
    user.email

  const filterUsers = (users: User[], searchValue: string) => {
    const normalized = searchValue.trim().toLowerCase()
    if (!normalized) return users

    return users.filter((user) => {
      const displayName = getUserDisplayLabel(user).toLowerCase()
      const firstName = String(user.first_name || "").toLowerCase()
      const lastName = String(user.last_name || "").toLowerCase()
      const email = String(user.email || "").toLowerCase()

      return (
        displayName.includes(normalized) ||
        firstName.includes(normalized) ||
        lastName.includes(normalized) ||
        email.includes(normalized)
      )
    })
  }

  const reviewerUsers = useMemo(
    () => filterUsers(eligibleUsers, reviewerSearch),
    [eligibleUsers, reviewerSearch]
  )

  const translatorUsers = useMemo(
    () => filterUsers(eligibleUsers, translatorSearch),
    [eligibleUsers, translatorSearch]
  )

  const arbitratorUsers = useMemo(
    () => filterUsers(eligibleUsers, arbitratorSearch),
    [eligibleUsers, arbitratorSearch]
  )

  const getUserDisplayName = (
    selectedValue: string | number,
    fallbackLabel: string
  ) => {
    if (!selectedValue) return fallbackLabel

    const selectedUser = allUsers.find(
      (user) => user.id.toString() === selectedValue?.toString()
    )

    if (!selectedUser) return fallbackLabel

    return getUserDisplayLabel(selectedUser)
  }

  const renderUserSelect = ({
    label,
    open,
    setOpen,
    search,
    setSearch,
    users,
    selectedValue,
    fallbackLabel,
    placeholder,
    userType,
    closeOthers = [],
    widthClassName = "",
  }: {
    label: string
    open: boolean
    setOpen: (open: boolean) => void
    search: string
    setSearch: (value: string) => void
    users: User[]
    selectedValue: string | number
    fallbackLabel: string
    placeholder: string
    userType: UserType
    closeOthers?: Array<() => void>
    widthClassName?: string
  }) => (
    <div className={cn("space-y-[6px]", widthClassName)}>
      <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
        {label}
      </Label>
      <Popover
        open={open}
        onOpenChange={(nextOpen) => {
          setOpen(nextOpen)
          if (nextOpen) {
            closeOthers.forEach((close) => close())
          }
        }}
      >
        <PopoverTrigger asChild>
          <Button
            variant="outline"
            role="combobox"
            aria-expanded={open}
            className="h-9 w-full justify-between rounded-[8px] border-[#ececee] bg-white px-[10px] text-[13px] font-normal tracking-[0.14px] text-[#081f40] hover:bg-white"
          >
            <span className={selectedValue ? "text-[#081f40]" : "text-[#818d9d]"}>
              {getUserDisplayName(selectedValue, fallbackLabel)}
            </span>
            <ChevronDown className="ml-2 h-[14px] w-[14px] shrink-0 opacity-70" />
          </Button>
        </PopoverTrigger>
        <PopoverContent
          className="w-[var(--radix-popover-trigger-width)] p-0"
          style={{ zIndex: 9999 }}
        >
          <Command shouldFilter={false}>
            <CommandInput
              placeholder={placeholder}
              value={search}
              onValueChange={(value) => {
                setSearch(value)
              }}
              className="h-9"
            />
            <CommandList className="max-h-[300px] overflow-y-auto">
              <CommandEmpty>No users found.</CommandEmpty>
              <CommandGroup>
                {users.map((user) => {
                  const displayName = getUserDisplayLabel(user)

                  return (
                    <CommandItem
                      key={user.id}
                      value={displayName}
                      onSelect={() => {
                        onChange({ ...data, [userType]: user.id.toString() })
                        setOpen(false)
                      }}
                    >
                      <Check
                        className={cn(
                          "mr-2 h-4 w-4",
                          selectedValue?.toString() === user.id.toString()
                            ? "opacity-100"
                            : "opacity-0"
                        )}
                      />
                      {displayName}
                    </CommandItem>
                  )
                })}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
      {!isLoading && !hasUsers && (
        <p className="text-xs text-gray-500">
          No active linguists available. Please activate a linguist in the Users section.
        </p>
      )}
    </div>
  )

  if (isLoading) {
    return (
      <Card className="overflow-hidden rounded-[16px] border border-[#f0f2f4] bg-white shadow-none">
        <CardHeader className="border-b border-[rgba(8,31,64,0.05)] bg-white px-[16px] py-[14px]">
          <div>
            <CardTitle className="text-[13px] font-semibold leading-normal text-[#081f40]">
              Workflow (optional)
            </CardTitle>
            <p className="mt-1 text-[12px] text-[#526279]">
              These users will be assigned to handle the translation and review tasks for this job.
            </p>
          </div>
        </CardHeader>
        <CardContent className="p-[16px]">
          <div className="grid gap-5 md:grid-cols-2">
            <div className="space-y-[6px] animate-pulse">
              <div className="h-4 w-16 rounded bg-gray-200" />
              <div className="h-9 rounded-[8px] bg-gray-100" />
            </div>
            <div className="space-y-[6px] animate-pulse">
              <div className="h-4 w-16 rounded bg-gray-200" />
              <div className="h-9 rounded-[8px] bg-gray-100" />
            </div>
            <div className="space-y-[6px] animate-pulse md:max-w-[320px]">
              <div className="h-4 w-16 rounded bg-gray-200" />
              <div className="h-9 rounded-[8px] bg-gray-100" />
            </div>
          </div>
        </CardContent>
      </Card>
    )
  }

  if (isError) {
    return (
      <Card className="overflow-hidden rounded-[16px] border border-[#f0f2f4] bg-white shadow-none">
        <CardHeader className="border-b border-[rgba(8,31,64,0.05)] bg-white px-[16px] py-[14px]">
          <div>
            <CardTitle className="text-[13px] font-semibold leading-normal text-[#081f40]">
              Workflow (optional)
            </CardTitle>
            <p className="mt-1 text-[12px] text-[#526279]">
              These users will be assigned to handle the translation and review tasks for this job.
            </p>
          </div>
        </CardHeader>
        <CardContent className="p-[16px]">
          <div className="rounded-[8px] border border-red-200 bg-red-50 p-4">
            <p className="text-sm text-red-600">Failed to load users. Please try again.</p>
          </div>
        </CardContent>
      </Card>
    )
  }

  return (
    <Card className="overflow-hidden rounded-[16px] border border-[#f0f2f4] bg-white shadow-none">
      <CardHeader className="border-b border-[rgba(8,31,64,0.05)] bg-white px-[16px] py-[14px]">
        <div>
          <CardTitle className="text-[13px] font-semibold leading-normal text-[#081f40]">
            Workflow (optional)
          </CardTitle>
          <p className="mt-1 text-[12px] text-[#526279]">
            These users will be assigned to handle the translation and review tasks for this job.
          </p>
        </div>
      </CardHeader>
      <CardContent className="p-[16px]">
        <div className="grid gap-5 md:grid-cols-2">
          {renderUserSelect({
            label: "Reviewer",
            open: reviewerOpen,
            setOpen: setReviewerOpen,
            search: reviewerSearch,
            setSearch: setReviewerSearch,
            users: reviewerUsers,
            selectedValue: data.reviewer,
            fallbackLabel: "Choose a reviewer",
            placeholder: "Search reviewers...",
            userType: "reviewer",
            closeOthers: [
              () => {
                setTranslatorSearch("")
                setTranslatorOpen(false)
              },
              () => {
                setArbitratorSearch("")
                setArbitratorOpen(false)
              },
            ],
          })}

          {renderUserSelect({
            label: "Translator",
            open: translatorOpen,
            setOpen: setTranslatorOpen,
            search: translatorSearch,
            setSearch: setTranslatorSearch,
            users: translatorUsers,
            selectedValue: data.translator,
            fallbackLabel: "Choose a translator",
            placeholder: "Search translators...",
            userType: "translator",
            closeOthers: [
              () => {
                setReviewerSearch("")
                setReviewerOpen(false)
              },
              () => {
                setArbitratorSearch("")
                setArbitratorOpen(false)
              },
            ],
          })}

          {renderUserSelect({
            label: "Arbitrator",
            open: arbitratorOpen,
            setOpen: setArbitratorOpen,
            search: arbitratorSearch,
            setSearch: setArbitratorSearch,
            users: arbitratorUsers,
            selectedValue: data.arbitrator,
            fallbackLabel: "Choose an arbitrator",
            placeholder: "Search arbitrators...",
            userType: "arbitrator",
            closeOthers: [
              () => {
                setReviewerSearch("")
                setReviewerOpen(false)
              },
              () => {
                setTranslatorSearch("")
                setTranslatorOpen(false)
              },
            ],
            widthClassName: "md:max-w-[320px]",
          })}
        </div>
      </CardContent>
    </Card>
  )
}
