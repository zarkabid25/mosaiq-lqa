"use client"

import type React from "react"

import { useEffect, useState } from "react"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { StatusToggle } from "@/components/connectors/status-toggle"
import { Connector, ConnectorConfigValues } from "@/components/connectors/types"

interface ConnectorConfigureModalProps {
  /** The connector being configured. `null` keeps the modal closed. */
  connector: Connector | null
  onClose: () => void
  onSave: (connectorId: string, values: ConnectorConfigValues) => void
  onTestConnection: (connector: Connector, values: ConnectorConfigValues) => void
}

const inputClassName =
  "mt-1 h-9 rounded-md border-[#35b083]/30 focus:border-[#35b083] focus:outline-none focus:ring-2 focus:ring-[#35b083]"

export function ConnectorConfigureModal({
  connector,
  onClose,
  onSave,
  onTestConnection,
}: ConnectorConfigureModalProps) {
  const [key, setKey] = useState("")
  const [secret, setSecret] = useState("")
  const [isEnabled, setIsEnabled] = useState(true)

  // Seed the form whenever a connector is opened.
  useEffect(() => {
    if (connector) {
      setKey(connector.key ?? "")
      setSecret(connector.secret ?? "")
      setIsEnabled(connector.isEnabled)
    }
  }, [connector])

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!connector) {
      return
    }
    onSave(connector.id, { key: key.trim(), secret: secret.trim(), isEnabled })
  }

  return (
    <Dialog
      open={!!connector}
      onOpenChange={(open) => {
        if (!open) {
          onClose()
        }
      }}
    >
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Configure {connector?.name ?? "Connector"}</DialogTitle>
        </DialogHeader>

        <form id="connector-configure-form" onSubmit={handleSubmit} className="space-y-4 pt-1">
          <div>
            <Label htmlFor="connector-key" className="text-sm font-medium">
              Key
            </Label>
            <Input
              id="connector-key"
              value={key}
              onChange={(e) => setKey(e.target.value)}
              placeholder="Enter key"
              className={inputClassName}
              autoFocus
            />
          </div>

          <div>
            <Label htmlFor="connector-secret" className="text-sm font-medium">
              Secret
            </Label>
            <Input
              id="connector-secret"
              type="password"
              value={secret}
              onChange={(e) => setSecret(e.target.value)}
              placeholder="Enter secret"
              className={inputClassName}
            />
          </div>

          <div className="flex items-center gap-3">
            <Label className="text-sm font-medium">Status</Label>
            <StatusToggle
              checked={isEnabled}
              label="Enable connection"
              onPressedChange={setIsEnabled}
            />
            <span className="text-[13px] text-[rgba(8,31,64,0.7)]">
              {isEnabled ? "Enabled" : "Disabled"}
            </span>
          </div>
        </form>

        <div className="flex items-center justify-between pt-2">
          <Button
            type="button"
            variant="outline"
            onClick={() => {
              if (!connector) {
                return
              }
              onTestConnection(connector, { key: key.trim(), secret: secret.trim(), isEnabled })
            }}
            className="h-8 rounded-md bg-transparent"
          >
            Test Connection
          </Button>
          <Button
            type="submit"
            form="connector-configure-form"
            className="h-8 rounded-md bg-[#1FAA73] text-white hover:bg-[#159b67]"
          >
            Save
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
