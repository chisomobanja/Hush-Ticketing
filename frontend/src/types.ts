export type Role = 'end_user' | 'agent' | 'admin'
export type TicketStatus = 'open' | 'in_progress' | 'pending' | 'resolved' | 'closed'
export type TicketPriority = 'low' | 'medium' | 'high' | 'critical'

export interface User {
  id: string
  full_name: string
  email: string
  role: Role
  department?: string | null
  is_active?: boolean
  created_at?: string | null
  updated_at?: string | null
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
  total_pages: number
  has_next: boolean
  has_previous: boolean
}

export interface Ticket {
  id: string
  ticket_code: string
  title: string
  description: string
  status: TicketStatus
  priority: TicketPriority
  category_id: number | null
  category_name?: string | null
  requester_id: string
  requester_name?: string | null
  assigned_agent_id: string | null
  assigned_agent_name?: string | null
  first_responded_at: string | null
  resolved_at: string | null
  closed_at: string | null
  due_at: string | null
  satisfaction_rating: number | null
  satisfaction_feedback: string | null
  created_at: string
  updated_at: string
}

export interface TicketActionResponse {
  ticket_id: string
  actions: string[]
}

export interface HistoryEntry {
  id: string
  ticket_id: string
  changed_by: string
  changed_by_name?: string | null
  field_changed: string
  old_value: string | null
  new_value: string | null
  created_at: string
}

export interface Attachment {
  id: string
  ticket_id: string
  comment_id: string | null
  uploaded_by: string
  file_name: string
  file_url: string
  mime_type: string
  file_size_bytes: number
  created_at: string
}

export interface Comment {
  id: string
  ticket_id: string
  author_id: string
  author_name?: string | null
  body: string
  is_internal: boolean
  created_at: string
  updated_at: string
  attachments: Attachment[]
}

export interface Notification {
  id: string
  user_id: string
  ticket_id: string | null
  title: string
  message: string
  is_read: boolean
  created_at: string
}

export interface Category {
  id: number
  name: string
  description: string | null
  is_active: boolean
  created_at: string
}

export interface SlaPolicy {
  id: number
  priority: TicketPriority
  first_response_minutes: number
  resolution_minutes: number
  updated_at: string
}

export interface EndUserDashboard {
  open: number
  in_progress: number
  pending: number
  resolved: number
  closed: number
  total: number
}

export interface AgentDashboard {
  total_open: number
  unassigned: number
  high_priority: number
  overdue: number
  first_response_breached: number
}

export interface AdminReport {
  date_from: string | null
  date_to: string | null
  generated_at: string
  volume_by_category: { category_id: number | null; category_name: string | null; count: number }[]
  volume_by_priority: { priority: string; count: number }[]
  average_first_response_minutes: number | null
  average_resolution_minutes: number | null
  resolved_per_agent: { agent_id: string; agent_name: string; resolved_count: number }[]
}
