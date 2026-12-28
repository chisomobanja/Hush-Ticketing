
import { apiRequest } from "../../api/apiClient";
import type {
  LoginRequest,
  LoginResponse,
} from "../../types/auth.types";

/**
 * Authenticates a user using their email/username and password.
 */
export async function login(
  credentials: LoginRequest
): Promise<LoginResponse> {
  return apiRequest<LoginResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(credentials),
  });
}



export interface PasswordResetRequest {
  email: string;
}


export interface PasswordResetConfirmation {
  token: string;
  newPassword: string;
}


export interface PasswordResetResponse {
  message: string;
}
