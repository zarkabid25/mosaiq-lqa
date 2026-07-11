export const PROJECT_TYPE = {
  NORMAL: "normal",
  MQM_BOOKS: "mqm_books",
} as const

export type ProjectType = (typeof PROJECT_TYPE)[keyof typeof PROJECT_TYPE]

export const PROJECT_TYPE_LABEL: Record<ProjectType, string> = {
  normal: "Normal",
  mqm_books: "MQM Books",
}

export type CreateProjectPayload = {
  project_name: string
  client: number
  source_languages: number[]
  target_languages: number[]
  status: "active" | "inactive"
  project_type?: ProjectType
}
