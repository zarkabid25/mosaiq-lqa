export interface AccessToken {
  id: string
  name: string
  description?: string
  createdAt: string
  isActive: boolean
}

export interface GeneratedAccessToken {
  name: string
  key: string
  secret: string
}
