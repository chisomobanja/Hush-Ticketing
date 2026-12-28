export type UserRole = 'end_user' | 'agent' | 'admin'

export type Permission =
  | 'tickets:read'
  | 'tickets:create'
  | 'tickets:manage'
  | 'tickets:assign'
  | 'users:manage'
  | 'catalog:manage'
  | 'reports:read'

export const ROLE_PERMISSIONS: Record<UserRole, Permission[]> = {
  end_user: ['tickets:read', 'tickets:create'],
  agent: ['tickets:read', 'tickets:create', 'tickets:manage'],
  admin: [
    'tickets:read',
    'tickets:create',
    'tickets:manage',
    'tickets:assign',
    'users:manage',
    'catalog:manage',
    'reports:read',
  ],
}
