import axios, { type AxiosRequestConfig } from 'axios'
import { ElMessage } from 'element-plus'
import type { ApiEnvelope } from '@/types'
import { mockRequest } from '@/mock'

const baseURL = import.meta.env.VITE_API_BASE || '/api'
const useMock = import.meta.env.VITE_USE_MOCK === 'true'

export const http = axios.create({
  baseURL,
  timeout: 30_000,
})

let refreshing = false
let lastTraceId = ''

/** 最近一次后端响应返回的 trace_id，供布局层展示 */
export function getLastTraceId(): string {
  return lastTraceId
}

function rememberTrace(traceId: unknown): void {
  if (typeof traceId === 'string' && traceId) lastTraceId = traceId
}

function redirectToLogin(): void {
  localStorage.removeItem('kodex_access_token')
  localStorage.removeItem('kodex_refresh_token')
  if (typeof window !== 'undefined') window.location.assign('/login')
}

http.interceptors.response.use(
  (response) => {
    if (response.config?.responseType !== 'blob') {
      const envelope = response.data as ApiEnvelope<unknown> | undefined
      rememberTrace(envelope?.trace_id)
    }
    return response
  },
  async (error: unknown) => {
    const err = error as {
      response?: { status?: number; data?: ApiEnvelope<unknown> }
      config?: AxiosRequestConfig & { _retry?: boolean }
      message?: string
    }
    const status = err.response?.status
    if (status === 401 && err.config && !err.config._retry && !refreshing) {
      refreshing = true
      try {
        const refreshToken = localStorage.getItem('kodex_refresh_token')
        if (refreshToken) {
          const result = await axios.post<ApiEnvelope<{ access_token: string; refresh_token: string }>>(
            `${baseURL}/auth/refresh`,
            { refresh_token: refreshToken },
          )
          const envelope = result.data
          rememberTrace(envelope?.trace_id)
          // refresh 响应必须校验 envelope，不能直接使用 data
          if (envelope && envelope.code === 0 && envelope.data?.access_token) {
            const tokens = envelope.data
            localStorage.setItem('kodex_access_token', tokens.access_token)
            localStorage.setItem('kodex_refresh_token', tokens.refresh_token)
            err.config._retry = true
            err.config.headers = { ...err.config.headers, Authorization: `Bearer ${tokens.access_token}` }
            return http.request(err.config)
          }
        }
        redirectToLogin()
      } catch {
        redirectToLogin()
      } finally {
        refreshing = false
      }
    }
    const msg = err.response?.data?.msg || err.message || '请求失败'
    ElMessage.error(msg)
    return Promise.reject(error)
  },
)

export async function request<T>(url: string, config: AxiosRequestConfig = {}): Promise<T> {
  if (useMock) {
    const envelope = mockRequest<T>(url, config.method || 'get')
    rememberTrace(envelope?.trace_id)
    return envelope.data
  }
  const response = await http.request<ApiEnvelope<T>>({
    ...config,
    url,
    headers: {
      ...(config.headers || {}),
      ...(localStorage.getItem('kodex_access_token')
        ? { Authorization: `Bearer ${localStorage.getItem('kodex_access_token')}` }
        : {}),
    },
  })
  const envelope = response.data
  rememberTrace(envelope?.trace_id)
  if (envelope && typeof envelope.code === 'number' && envelope.code !== 0) {
    ElMessage.error(envelope.msg || '业务处理失败')
    throw new Error(envelope.msg || `code=${envelope.code}`)
  }
  return envelope.data
}

export const api = {
  get<T>(url: string, params?: Record<string, unknown>): Promise<T> {
    return request<T>(url, { method: 'get', params })
  },
  post<T>(url: string, data?: unknown): Promise<T> {
    return request<T>(url, { method: 'post', data })
  },
  patch<T>(url: string, data?: unknown): Promise<T> {
    return request<T>(url, { method: 'patch', data })
  },
  put<T>(url: string, data?: unknown): Promise<T> {
    return request<T>(url, { method: 'put', data })
  },
  delete<T>(url: string): Promise<T> {
    return request<T>(url, { method: 'delete' })
  },
}

/** 供页面调用：保留导出地址，但禁止在页面直接用 <a href> 访问（缺 Authorization） */
export function exportUrl(taskId: string): string {
  return `${baseURL}/admin/usage/export/${taskId}`
}

/** 使用 axios 携带 Authorization 下载二进制文件，并通过 blob URL 触发浏览器保存 */
export async function downloadFile(url: string, filename: string): Promise<void> {
  if (useMock) {
    ElMessage.warning('演示模式不支持文件下载')
    throw new Error('演示模式不支持文件下载')
  }
  const token = localStorage.getItem('kodex_access_token')
  try {
    const response = await http.get<Blob>(url, {
      responseType: 'blob',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    const contentType = String(response.headers?.['content-type'] || '')
    if (contentType.includes('application/json')) {
      // 后端以 200 返回业务错误时，blob 内实际是 JSON envelope
      const text = await response.data.text()
      const envelope = JSON.parse(text) as ApiEnvelope<unknown>
      rememberTrace(envelope?.trace_id)
      throw new Error(envelope?.msg || '下载失败')
    }
    const objectUrl = URL.createObjectURL(response.data)
    const link = document.createElement('a')
    link.href = objectUrl
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(objectUrl)
  } catch (error) {
    const err = error as { response?: { status?: number }; message?: string }
    // 401 已由拦截器统一清 token 并跳转登录，避免重复提示
    if (err?.response?.status !== 401) ElMessage.error(err?.message || '下载失败')
    throw error
  }
}
