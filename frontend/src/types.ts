export interface User {
  id: number
  username: string
  display_name: string
  role: 'student' | 'operator' | 'admin'
  college?: string
  grade?: string
}

export interface Activity {
  id: number
  title: string
  organizer: string
  description: string
  start_at: string
  end_at: string | null
  location_id: string
  location_name: string
  status: 'published' | 'draft' | 'expired'
  is_demo: boolean
  source_url: string
  source_type?: string
  enroll_enabled?: boolean
  capacity?: number | null
  enroll_deadline?: string | null
  extra_sources?: string[] | null
}

export interface Place {
  id: string
  name: string
  zone: string
  aliases: string[]
}

export interface Step {
  kind: string
  name: string
  label: string
  arguments: Record<string, unknown>
  result: Record<string, any>
  latency_ms: number
  ok: boolean
}

export interface Choice {
  index: number
  id: number
  title: string
  organizer: string
  start_at: string
  end_at: string | null
  location_name: string
}

export interface MessagePayload {
  steps?: Step[]
  choices?: Choice[]
  fallback?: boolean
  error?: string
  model?: string
  tool_calls?: unknown
}

export interface Message {
  id: number
  role: 'user' | 'assistant' | 'tool'
  content: string
  payload: MessagePayload | null
  created_at: string
}

export interface Session {
  id: number
  title: string
  created_at: string
  updated_at: string
}

export interface TurnResponse {
  session_id: number
  answer: string
  steps: Step[]
  choices: Choice[]
  model: string
  elapsed_ms: number
  fallback: boolean
}

export interface TokenResponse {
  token: string
  user: User
}

export interface CrawlSource {
  id: number
  name: string
  list_url: string
  enabled: boolean
  max_items: number
  keywords: string
  last_run_at: string | null
  last_status: string
  last_message: string
  pending_count: number
}

export interface CrawlItem {
  id: number
  source_id: number
  url: string
  title: string
  published_at: string | null
  status: 'pending' | 'approved' | 'ignored' | 'not_activity' | 'failed'
  extracted: {
    is_activity?: boolean
    title?: string
    organizer?: string
    start_at?: string
    end_at?: string
    location_name?: string
    description?: string
    confidence?: number
    method?: string
    note?: string
  } | null
  error: string
  activity_id: number | null
  created_at: string
}

export interface CrawlRun {
  source_id: number
  name: string
  fetched: number
  new_items: number
  skipped: number
  failed: number
  not_activity: number
  message: string
}

export interface Intent {
  id: number
  activity_id: number
  title: string
  organizer: string
  start_at: string
  end_at: string | null
  location_name: string
  origin_name: string
  walk_minutes: number
  depart_at: string | null
  remind_at: string | null
  status: string
}

export interface Notification {
  id: number
  kind: string
  title: string
  body: string
  activity_id: number | null
  read_at: string | null
  created_at: string
}

export interface NotificationList {
  unread: number
  items: Notification[]
}

export interface Enrollment {
  id: number
  activity_id: number
  title: string
  organizer: string
  start_at: string
  end_at: string | null
  location_name: string
  status: 'confirmed' | 'waitlist'
  position: number | null
  created_at: string
}

export interface AdminUser {
  id: number
  username: string
  display_name: string
  role: 'student' | 'operator' | 'admin'
  college: string
  grade: string
  disabled: boolean
  created_at: string
  enrollment_count: number
  intent_count: number
}

export interface RosterEntry {
  id: number
  user_id: number
  username: string
  display_name: string
  college: string
  grade: string
  status: 'confirmed' | 'waitlist'
  position: number | null
  created_at: string
}

export interface Roster {
  activity_id: number
  title: string
  capacity: number | null
  confirmed: number
  waitlist: number
  items: RosterEntry[]
}

export interface AuditEntry {
  id: number
  actor_name: string
  action: string
  target_type: string
  target_id: string
  detail: string
  created_at: string
}

export interface OverviewData {
  pending_drafts: number
  today_activities: number
  week_activities: number
  week_enrollments: number
  students: number
  source_errors: number
  recent_audits: AuditEntry[]
}

export interface CrawlRunLog {
  id: number
  status: string
  fetched: number
  new_items: number
  skipped: number
  failed: number
  not_activity: number
  message: string
  created_at: string
}

export interface SettingsMap {
  walking_speed_m_per_min: string
  reminder_extra_minutes: string
  crawl_interval_minutes: string
  announcement: string
}
