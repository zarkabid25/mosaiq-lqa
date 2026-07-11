"use client"

/**
 * Connectors page.
 *
 * Lists integration providers with an enable/disable toggle and a "Configure"
 * action (Key / Secret / Status) gated to fully-permissioned users.
 *
 * There is no backend connectors list endpoint yet, so the list starts empty.
 * The only live integration here is the Configure modal's "Test Connection"
 * button, which probes the real ContentQuo token endpoint.
 */

import { useState } from "react"
import { useSession } from "@/hooks/useSession"
import { ConnectorsTable } from "@/components/connectors/connectors-table"
import { ConnectorConfigureModal } from "@/components/connectors/connector-configure-modal"
import { Connector, ConnectorConfigValues } from "@/components/connectors/types"
import { testContentQuoConnection } from "@/services/connectorService"
import { toast } from "@/lib/toast"

function ConnectorsPage() {
  const { user } = useSession()
  const normalizedRole = String(user?.role || "").toLowerCase()
  // Only fully-permissioned users may configure connections (mirrors the elevated-user
  // check used elsewhere, e.g. client-users-page).
  const canConfigure =
    normalizedRole === "admin" ||
    normalizedRole === "manager" ||
    normalizedRole === "project_manager"

  // No backend connectors endpoint yet — the list starts empty (the table
  // renders its "No connectors found." state). Test Connection still probes
  // the real ContentQuo token endpoint.
  const [connectors, setConnectors] = useState<Connector[]>([])
  const [configuringConnector, setConfiguringConnector] = useState<Connector | null>(null)

  const handleToggleStatus = (connectorId: string, isEnabled: boolean) => {
    setConnectors((prev) =>
      prev.map((connector) =>
        connector.id === connectorId ? { ...connector, isEnabled } : connector
      )
    )
    toast.success(isEnabled ? "Connection enabled" : "Connection disabled")
  }

  const handleSave = (connectorId: string, values: ConnectorConfigValues) => {
    setConnectors((prev) =>
      prev.map((connector) =>
        connector.id === connectorId
          ? {
              ...connector,
              key: values.key,
              secret: values.secret,
              isEnabled: values.isEnabled,
              updatedAt: new Date().toISOString(),
            }
          : connector
      )
    )
    toast.success("Connector configuration saved")
    setConfiguringConnector(null)
  }

  const handleTestConnection = async (
    connector: Connector,
    values: ConnectorConfigValues
  ) => {
    const key = values.key.trim()
    const secret = values.secret.trim()
    if (!key || !secret) {
      toast.error("Enter a key and secret to test the connection")
      return
    }
    try {
      // Probe the credentials against the ContentQuo token endpoint.
      await testContentQuoConnection(key, secret)
      toast.success(`Connection to ${connector.name} succeeded`)
    } catch (err: any) {
      toast.error(err?.message || `Connection to ${connector.name} failed`)
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-white">
      <main className="flex-1 overflow-auto bg-white p-6">
        <ConnectorsTable
          connectors={connectors}
          onToggleStatus={handleToggleStatus}
          onConfigure={(connector) => setConfiguringConnector(connector)}
          canConfigure={canConfigure}
        />
      </main>

      <ConnectorConfigureModal
        connector={configuringConnector}
        onClose={() => setConfiguringConnector(null)}
        onSave={handleSave}
        onTestConnection={handleTestConnection}
      />
    </div>
  )
}

export default ConnectorsPage
