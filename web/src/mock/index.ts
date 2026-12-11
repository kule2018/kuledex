import type { ApiEnvelope } from '@/types'

const users = ['李娜', '赵磊', '陈静', '刘洋', '王强']
const models = ['llm-chat-pro', 'llm-fast', 'llm-reasoning', 'llm-vision-pro', 'llm-qwen', 'llm-doubao']
const projects = ['Kodex 统一网关', '数据洞察平台', '风控引擎', '智能客服']
const depts = ['产品研发部', '数据算法部', '业务研发部', '平台支撑部']

function page<T>(list: T[]): { list: T[]; total: number; page: number; page_size: number } {
  return { list, total: list.length, page: 1, page_size: 20 }
}

function trend(days: number) {
  return Array.from({ length: days }, (_, i) => ({
    time: `12-${String(i + 1).padStart(2, '0')}`,
    tokens: Math.round(18_000 + Math.sin(i / 1.7) * 9_000 + Math.random() * 4_000),
    calls: Math.round(40 + Math.sin(i / 2) * 18 + Math.random() * 12),
    cost: Number((1.2 + Math.sin(i / 2) * 0.6 + Math.random() * 0.4).toFixed(3)),
  }))
}

function tokens() {
  return Array.from({ length: 12 }, (_, i) => ({
    id: i + 1,
    name: ['管理员联调密钥', '测试专用密钥', '数据洞察密钥', '风控策略密钥', '客服联通密钥', '机器人密钥'][i % 6] + (i > 5 ? `-${i}` : ''),
    key_prefix: `sk-lm-demo${String(i).padStart(4, '0')}`,
    owner: users[i % users.length],
    owner_user_id: i + 1,
    dept_id: (i % 4) + 3,
    dept_name: depts[i % depts.length],
    project_id: (i % 4) + 1,
    project_name: projects[i % projects.length],
    today_used: 10_000 + i * 1_800,
    today_limit: 50_000,
    month_used: 120_000 + i * 23_000,
    month_limit: 500_000,
    allowed_models: i % 3 === 0 ? ['全部模型'] : [models[i % models.length]],
    status: i === 7 ? 'paused' : 'active',
    expires_at: '',
    last_used_at: `2026-12-${String(10 - (i % 8)).padStart(2, '0')} 09:${String(10 + i).padStart(2, '0')}:00`,
    created_at: `2026-11-${String(i + 1).padStart(2, '0')} 10:00:00`,
    ip_whitelist: [],
  }))
}

function audit() {
  return Array.from({ length: 30 }, (_, i) => ({
    request_id: `req-demo-${String(i).padStart(4, '0')}`,
    time: `2026-12-10 ${String(9 + (i % 10)).padStart(2, '0')}:${String((i * 7) % 60).padStart(2, '0')}:00`,
    user: users[i % users.length],
    project: projects[i % projects.length],
    model: models[i % models.length],
    status: i % 9 === 0 ? 'error' : 'success',
    latency_ms: 800 + i * 37,
    ttft_ms: 120 + i * 3,
    tokens: 220 + i * 13,
    cost: Number((0.002 + i * 0.0002).toFixed(6)),
    is_stream: i % 3 === 0,
    error_code: i % 9 === 0 ? 'PROVIDER_TIMEOUT' : '',
    risk: i % 9 === 0 ? 'high' : '',
  }))
}

export function mockRequest<T>(url: string, method: string): ApiEnvelope<T> {
  let data: unknown = {}
  if (url.includes('/auth/login')) {
    data = {
      access_token: 'mock-access-token',
      refresh_token: 'mock-refresh-token',
      user: {
        id: 1,
        username: 'admin@kodex.local',
        display_name: '超级管理员',
        role: 'platform_admin',
        roles: ['platform_admin'],
        permissions: ['token:create', 'token:reset', 'audit:reveal', 'settings:write'],
        dept_id: 1,
      },
    }
  } else if (url.includes('auth/me')) {
    data = {
      id: 1,
      username: 'admin@kodex.local',
      display_name: '超级管理员',
      role: 'platform_admin',
      roles: ['platform_admin'],
      permissions: ['token:create', 'token:reset', 'audit:reveal', 'settings:write'],
      dept_id: 1,
    }
  } else if (url.includes('overview/metrics')) {
    data = {
      metrics: [
        { key: 'calls', label: '总调用次数', value: 198, unit: '次', delta: 12.4 },
        { key: 'tokens', label: '总 Token', value: 517000, unit: 'Token', delta: 8.6 },
        { key: 'cost', label: '折算成本', value: 7.77, unit: '元', delta: -3.2 },
        { key: 'active_vks', label: '活跃 Token', value: 7, unit: '把', delta: 5.1 },
        { key: 'users', label: '用户数', value: 24, unit: '人', delta: 2.4 },
        { key: 'projects', label: '项目数', value: 4, unit: '个', delta: 0 },
      ],
      alerts: 5,
      risks: 4,
    }
  } else if (url.includes('overview/trend') || url.includes('usage/trend')) {
    const points = trend(14)
    data = { points, trend: points }
  } else if (url.includes('usage/summary')) {
    data = { total_calls: 198, total_tokens: 517000, input_tokens: 350400, output_tokens: 166600, total_cost: 7.77, active_tokens: 7, avg_latency_ms: 1424 }
  } else if (url.includes('usage/ranking')) {
    data = {
      list: users.map((name, i) => ({ name, tokens: 120000 - i * 16000, calls: 52 - i * 7, cost: 2.1 - i * 0.24 })),
    }
  } else if (url.includes('usage/detail')) {
    data = page(audit().slice(0, 20))
  } else if (url.includes('tokens')) {
    data = page(tokens())
  } else if (url.includes('audit/list')) {
    data = page(audit())
  } else if (url.includes('audit/') && method === 'POST') {
    data = { prompt: '脱敏后的 Prompt 内容（演示）', completion: '脱敏后的回答内容', reveal_count: 1 }
  } else if (url.includes('risk/policies')) {
    data = {
      list: [
        { id: 1, name: '突发流量检测', type: 'burst_traffic', action: 'notify', level: 'high', enabled: true },
        { id: 2, name: '失败率检测', type: 'failure_rate', action: 'notify', level: 'medium', enabled: true },
        { id: 3, name: '疑似密钥泄露', type: 'credential_leak', action: 'disable_key', level: 'critical', enabled: true },
      ],
    }
  } else if (url.includes('risk/list')) {
    data = page(
      [
        { id: 1, time: '2026-12-10 09:12:00', type: 'burst_traffic', user: '李娜', virtual_key: '测试专用密钥', score: 85, level: 'high', evidence: { ips: 3, window_minutes: 30 }, status: 'pending', handle_note: '' },
        { id: 2, time: '2026-12-10 08:44:00', type: 'credential_leak', user: '王强', virtual_key: '机器人密钥', score: 92, level: 'critical', evidence: { failed_401: 8 }, status: 'pending', handle_note: '' },
        { id: 3, time: '2026-12-09 22:10:00', type: 'high_cost', user: '刘洋', virtual_key: '风控策略密钥', score: 76, level: 'high', evidence: { estimated_cost: 128.5 }, status: 'resolved', handle_note: '已确认' },
      ],
    )
  } else if (url.includes('alerts/rules')) {
    data = {
      list: [
        { id: 1, name: 'Token 日额度预警', metric: 'token_used_ratio', operator: '>=', threshold: 0.85, duration: 60, level: 'warning', notify_channel_ids: [1, 2], silence_minutes: 30, status: 'active' },
        { id: 2, name: '调用失败率告警', metric: 'error_rate', operator: '>=', threshold: 0.3, duration: 60, level: 'critical', notify_channel_ids: [1], silence_minutes: 15, status: 'active' },
      ],
    }
  } else if (url.includes('alerts/events')) {
    data = page(
      [
        { id: 1, time: '2026-12-10 09:00:00', type: 'Key 失效', title: 'Token 已过期', description: '赵磊 的 Token 已过期，请续期或回收。', level: '提示', channel: '平台内 / 邮件', status: 'pending', value: 1 },
        { id: 2, time: '2026-12-09 19:50:00', type: '疑似恶意流量', title: '多 IP 使用', description: '李娜 的 Token 近 30 分钟来自 3 个不同 IP。', level: '严重', channel: '平台内 / 企业微信', status: 'pending', value: 3 },
        { id: 3, time: '2026-12-09 09:44:00', type: '额度预警', title: 'Token 额度预警', description: '王强 的 Token 本月已使用 93.2%。', level: '警告', channel: '邮件 / 平台内', status: 'pending', value: 93.2 },
      ],
    )
  } else if (url.includes('org/departments')) {
    data = { list: depts.map((name, i) => ({ id: i + 2, name, parent_id: 1, path: `/1/${i + 2}/`, leader: users[i], user_count: 4 + i, project_count: 1 })) }
  } else if (url.includes('org/users')) {
    data = page(users.map((name, i) => ({ id: i + 1, username: `user${i + 1}@kodex.local`, display_name: name, dept_id: i + 2, dept_name: depts[i % 4], role: i === 0 ? 'dept_admin' : 'normal_user', status: 'active', is_system_account: false, created_at: '2026-11-01 10:00:00' })))
  } else if (url.includes('org/projects')) {
    data = page(projects.map((name, i) => ({ id: i + 1, name, dept_id: i + 2, dept_name: depts[i % 4], owner: users[i], status: 'active', description: '业务项目', token_limit: 5000000, token_used: 1200000 + i * 100000, budget_limit: 5000 })))
  } else if (url.includes('settings/operation-logs')) {
    data = page(
      Array.from({ length: 12 }, (_, i) => ({ id: i + 1, time: `2026-12-10 09:${String(i).padStart(2, '0')}:00`, operator: users[i % users.length], action: i % 2 ? 'token:reset' : 'token:create', resource_type: 'virtual_key', resource_id: String(i + 1), before: '', after: '', ip: '10.20.30.40', result: 'success' })),
    )
  } else if (url.includes('settings/notify-channels')) {
    data = { list: [{ id: 1, type: 'email', name: '邮件通知', config: { endpoint: '******' }, enabled: true }, { id: 2, type: 'wecom', name: '企业微信机器人', config: { endpoint: '******' }, enabled: true }] }
  } else if (url.includes('settings/global')) {
    data = { api_base_url: 'https://api.openai.com/v1', timezone: 'Asia/Shanghai', environment: 'production' }
  } else if (url.includes('settings/limits')) {
    data = { max_concurrency: 10, rpm: 60, timeout_ms: 60000, retry_times: 1, circuit_error_rate: 0.5, circuit_min_samples: 10, circuit_cooldown_seconds: 30, default_max_tokens: 1024, max_messages: 100 }
  }
  return { code: 0, data: data as T, msg: '', trace_id: 'mock-trace' }
}
