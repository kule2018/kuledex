export interface ApiEnvelope<T> {
  code: number
  data: T
  msg: string
  trace_id: string
}

export interface PageData<T> {
  list: T[]
  total: number
  page: number
  page_size: number
}

export interface UserInfo {
  id: number
  username: string
  display_name: string
  role: string
  roles: string[]
  permissions: string[]
  dept_id: number | null
}

export interface LoginResult {
  access_token: string
  refresh_token: string
  user: UserInfo
}

export interface TokenItem {
  id: number
  name: string
  key_prefix: string
  owner: string
  owner_user_id: number
  dept_id: number | null
  dept_name: string
  project_id: number | null
  project_name: string
  today_used: number
  today_limit: number
  month_used: number
  month_limit: number
  allowed_models: string[]
  status: string
  expires_at: string
  last_used_at: string
  created_at: string
  ip_whitelist: string[]
  plain_key?: string
}

export interface MetricItem {
  key: string
  label: string
  value: number
  unit: string
  delta: number
}

export interface TrendPoint {
  time: string
  calls?: number
  tokens: number
  cost: number
}

export interface UsageDetail {
  request_id: string
  time: string
  user: string
  project: string
  model: string
  tokens: number
  prompt_tokens: number
  completion_tokens: number
  cost: number
  latency_ms: number
  status: string
}

export interface AuditItem {
  request_id: string
  time: string
  user: string
  project: string
  model: string
  status: string
  latency_ms: number
  ttft_ms: number
  tokens: number
  cost: number
  is_stream: boolean
  error_code: string
  risk: string
}

export interface RiskItem {
  id: number
  time: string
  type: string
  user: string
  virtual_key: string
  score: number
  level: string
  evidence: Record<string, unknown>
  status: string
  handle_note: string
}

export interface PolicyItem {
  id?: number
  name: string
  type: string
  action: string
  level: string
  enabled: boolean
  params?: Record<string, unknown>
  metric?: string
  operator?: string
  threshold?: number
  duration?: number
  notify_channel_ids?: number[]
  silence_minutes?: number
  status?: string
}

export interface AlertItem {
  id: number
  time: string
  type: string
  title: string
  description: string
  level: string
  channel: string
  status: string
  value: number
}

export interface DepartmentItem {
  id: number
  name: string
  parent_id: number | null
  path: string
  leader: string
  user_count: number
  project_count: number
}

export interface UserItem {
  id: number
  username: string
  display_name: string
  dept_id: number | null
  dept_name: string
  role: string
  status: string
  is_system_account: boolean
  created_at: string
}

export interface ProjectItem {
  id: number
  name: string
  dept_id: number | null
  dept_name: string
  owner: string
  status: string
  description: string
  token_limit: number
  token_used: number
  budget_limit: number
}

export interface OperationLogItem {
  id: number
  time: string
  operator: string
  action: string
  resource_type: string
  resource_id: string
  before: string
  after: string
  ip: string
  result: string
}
