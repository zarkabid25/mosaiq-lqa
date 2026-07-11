"use client"

import { useEffect, useMemo, useState } from "react"
import { AccessTokenTable } from "@/components/access-token/access-token-table"
import { AccessTokenForm, AccessTokenFormValues } from "@/components/access-token/access-token-form"
import { AccessTokenGeneratedModal } from "@/components/access-token/access-token-generated-modal"
import AccessTokenEmptyState from "@/components/access-token/access-token-empty-state"
import { AccessToken, GeneratedAccessToken } from "@/components/access-token/types"
import {
  createAccessToken,
  deleteAccessToken,
  listAccessTokens,
  updateAccessToken,
} from "@/services/accessTokenService"
import { toast } from "@/lib/toast"

const PAGE_SIZE = 10

function AccessTokenPage() {
  const [tokens, setTokens] = useState<AccessToken[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [showForm, setShowForm] = useState(false)
  const [editingToken, setEditingToken] = useState<AccessToken | null>(null)
  const [generatedToken, setGeneratedToken] = useState<GeneratedAccessToken | null>(null)
  const [page, setPage] = useState(1)

  const totalCount = tokens.length
  const totalPages = Math.max(1, Math.ceil(totalCount / PAGE_SIZE))

  const pagedTokens = useMemo(() => {
    const start = (page - 1) * PAGE_SIZE
    return tokens.slice(start, start + PAGE_SIZE)
  }, [tokens, page])

  // Load existing tokens from the ContentQuo admin API on mount.
  useEffect(() => {
    let active = true
    listAccessTokens()
      .then((data) => {
        if (active) setTokens(data)
      })
      .catch((err: any) => {
        if (active) toast.error(err?.message || "Failed to load access tokens")
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  // Keep the current page in range when the list shrinks.
  useEffect(() => {
    if (page > totalPages) {
      setPage(totalPages)
    }
  }, [page, totalPages])

  // The "Create Access Token" button lives in the shared header.
  useEffect(() => {
    const handleNewAccessTokenClick = () => {
      setEditingToken(null)
      setShowForm(true)
    }

    window.addEventListener("newAccessTokenClick", handleNewAccessTokenClick)
    return () => window.removeEventListener("newAccessTokenClick", handleNewAccessTokenClick)
  }, [])

  const handleSubmit = async (values: AccessTokenFormValues) => {
    if (isSubmitting) return
    setIsSubmitting(true)
    try {
      if (editingToken) {
        const updated = await updateAccessToken(editingToken.id, {
          name: values.name,
          description: values.description,
        })
        setTokens((prev) =>
          prev.map((token) => (token.id === editingToken.id ? updated : token))
        )
        toast.success("Access token updated")
        setShowForm(false)
        setEditingToken(null)
        return
      }

      // Create returns the persisted token plus the one-time key + secret.
      const created = await createAccessToken({
        name: values.name,
        description: values.description,
      })
      const { key, secret, ...token } = created
      setTokens((prev) => [token, ...prev])
      setShowForm(false)
      setPage(1)
      setGeneratedToken({ name: created.name, key, secret })
    } catch (err: any) {
      toast.error(err?.message || "Failed to save access token")
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleToggleStatus = async (tokenId: string, isActive: boolean) => {
    // Optimistic flip; revert on failure.
    setTokens((prev) =>
      prev.map((token) => (token.id === tokenId ? { ...token, isActive } : token))
    )
    try {
      await updateAccessToken(tokenId, { isActive })
      toast.success(isActive ? "Access token activated" : "Access token deactivated")
    } catch (err: any) {
      setTokens((prev) =>
        prev.map((token) =>
          token.id === tokenId ? { ...token, isActive: !isActive } : token
        )
      )
      toast.error(err?.message || "Failed to update access token")
    }
  }

  const handleDelete = async (tokenId: string) => {
    const previous = tokens
    setTokens((prev) => prev.filter((token) => token.id !== tokenId))
    try {
      await deleteAccessToken(tokenId)
      toast.success("Access token deleted")
    } catch (err: any) {
      setTokens(previous)
      toast.error(err?.message || "Failed to delete access token")
    }
  }

  const showEmptyState = !isLoading && totalCount === 0

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-white">
      <main className="flex-1 overflow-auto bg-white p-6">
        {isLoading ? (
          <div className="flex h-40 items-center justify-center text-sm text-[rgba(8,31,64,0.6)]">
            Loading access tokens…
          </div>
        ) : showEmptyState ? (
          <AccessTokenEmptyState
            onCreate={() => {
              setEditingToken(null)
              setShowForm(true)
            }}
          />
        ) : (
          <AccessTokenTable
            tokens={pagedTokens}
            onEdit={(token) => {
              setEditingToken(token)
              setShowForm(true)
            }}
            onDelete={handleDelete}
            onToggleStatus={handleToggleStatus}
            totalItems={totalCount}
            currentPage={page}
            pageSize={PAGE_SIZE}
            onPaginationChange={(nextPage) => setPage(nextPage)}
          />
        )}
      </main>

      <AccessTokenForm
        isOpen={showForm}
        onClose={() => {
          setShowForm(false)
          setEditingToken(null)
        }}
        onSubmit={handleSubmit}
        token={editingToken}
      />

      <AccessTokenGeneratedModal
        token={generatedToken}
        onClose={() => setGeneratedToken(null)}
      />
    </div>
  )
}

export default AccessTokenPage
