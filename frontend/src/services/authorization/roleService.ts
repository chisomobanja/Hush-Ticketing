
import {
  ROLE_PERMISSIONS,
  type Permission,
  type UserRole,
} from "../../types/role.types";


export function hasRole(
  userRole: UserRole,
  requiredRole: UserRole
): boolean {
  return userRole === requiredRole;
}


export function hasPermission(
  userRole: UserRole,
  permission: Permission
): boolean {
  return ROLE_PERMISSIONS[userRole].includes(permission);
}


export function hasAnyPermission(
  userRole: UserRole,
  permissions: Permission[]
): boolean {
  return permissions.some((permission) =>
    hasPermission(userRole, permission)
  );
}


export function hasAllPermissions(
  userRole: UserRole,
  permissions: Permission[]
): boolean {
  return permissions.every((permission) =>
    hasPermission(userRole, permission)
  );
}
