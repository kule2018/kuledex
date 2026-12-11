import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { api } from '@/api'
import type { LoginResult, UserInfo } from '@/types'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<UserInfo | null>(null)
  const accessToken = ref(localStorage.getItem('kodex_access_token') || '')
  const refreshToken = ref(localStorage.getItem('kodex_refresh_token') || '')

  const isLogged = computed(() => Boolean(accessToken.value))
  const displayName = computed(() => user.value?.display_name || '超级管理员')
  const role = computed(() => user.value?.role || 'platform_admin')

  function applyLogin(result: LoginResult): void {
    accessToken.value = result.access_token
    refreshToken.value = result.refresh_token
    user.value = result.user
    localStorage.setItem('kodex_access_token', result.access_token)
    localStorage.setItem('kodex_refresh_token', result.refresh_token)
  }

  async function login(username: string, password: string): Promise<void> {
    const result = await api.post<LoginResult>('/auth/login', { username, password })
    applyLogin(result)
  }

  async function fetchMe(): Promise<void> {
    if (!accessToken.value) return
    try {
      user.value = await api.get<UserInfo>('/admin/auth/me')
    } catch {
      logout()
    }
  }

  function logout(): void {
    user.value = null
    accessToken.value = ''
    refreshToken.value = ''
    localStorage.removeItem('kodex_access_token')
    localStorage.removeItem('kodex_refresh_token')
  }

  function can(permission: string): boolean {
    // 用户信息尚未加载时，按最小权限原则拒绝，避免权限未就绪时误显示
    if (!user.value) return false
    return user.value.permissions.includes(permission) || role.value === 'platform_admin'
  }

  return { user, accessToken, refreshToken, isLogged, displayName, role, login, logout, fetchMe, applyLogin, can }
})
