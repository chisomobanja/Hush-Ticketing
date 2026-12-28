
import { apiRequest } from "../../api/apiClient";

import type {
  PasswordResetRequest,
  PasswordResetConfirmation,
  PasswordResetResponse,
} from "../../types/auth.types";


export async function requestPasswordReset(
  data: PasswordResetRequest
): Promise<PasswordResetResponse> {
  return apiRequest<PasswordResetResponse>("/auth/forgot-password", {
    method: "POST",
    body: JSON.stringify(data),
  });
}


export async function resetPassword(
  data: PasswordResetConfirmation
): Promise<PasswordResetResponse> {
  return apiRequest<PasswordResetResponse>("/auth/reset-password", {
    method: "POST",
    body: JSON.stringify(data),
  });
}
