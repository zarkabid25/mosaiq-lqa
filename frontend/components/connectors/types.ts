export interface Connector {
  id: string
  /** Provider display name, e.g. "MosAIQ Editor". */
  name: string
  /** ISO timestamp shown in the "Updated At" column. */
  updatedAt: string
  /** Whether the connection is enabled (Status toggle). */
  isEnabled: boolean
  /** Connection credentials — in-memory only until the backend is wired up. */
  key?: string
  secret?: string
}

export interface ConnectorConfigValues {
  key: string
  secret: string
  isEnabled: boolean
}
