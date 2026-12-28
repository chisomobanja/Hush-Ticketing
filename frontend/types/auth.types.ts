
export interface LoginRequest {
  identifier: string;
  password: string;
}


import type { UserRole } from "./role.types";

export interface AuthUser {
  id: string;
  username: string;
  email: string;
  role: UserRole;
}

export interface LoginResponse {
  accessToken: string;
  user: AuthUser;
}


export interface PasswordResetRequest {
  email: string;
}

export interface PasswordResetResponse {
  message: string;
}
