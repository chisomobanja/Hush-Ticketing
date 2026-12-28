

export type UserRole = "end_user" | "agent" | "admin";


export type Permission =
  | "tickets:create"
  | "tickets:read_own"
  | "tickets:read_assigned"
  | "tickets:update_assigned"
  | "tickets:read_all"
  | "tickets:assign"
  | "users:manage"
  | "system:manage";


export const ROLE_PERMISSIONS: Record<UserRole, readonly Permission[]> = {
  end_user: [
    "tickets:create",
    "tickets:read_own",
  ],

  agent: [
    "tickets:read_assigned",
    "tickets:update_assigned",
  ],

  admin: [
    "tickets:create",
    "tickets:read_own",
    "tickets:read_assigned",
    "tickets:update_assigned",
    "tickets:read_all",
    "tickets:assign",
    "users:manage",
    "system:manage",
  ],
};
