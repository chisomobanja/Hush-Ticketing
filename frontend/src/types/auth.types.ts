import type { UserRole } from './role.types'

export interface LoginRequest {
  email: string
  password: string
}

export interface LoginResponse {
  access_token: string
  token_type: string
  user: {
    id: string
    full_name: string
    email: string
    role: UserRole
    department?: string | null
  }
}

export interface PasswordResetRequest {
  email: string
}

export interface PasswordResetConfirmation {
  token: string
  newPassword: string
}

export interface PasswordResetResponse {
  message: string
}
