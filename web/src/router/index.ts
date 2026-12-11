import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import MainLayout from '@/layouts/MainLayout.vue'

const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/console/overview' },
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { public: true },
  },
  {
    path: '/console',
    component: MainLayout,
    redirect: '/console/overview',
    children: [
      { path: 'overview', name: 'overview', component: () => import('@/views/OverviewView.vue'), meta: { title: '运营概览' } },
      { path: 'tokens', name: 'tokens', component: () => import('@/views/TokensView.vue'), meta: { title: 'Token 管理' } },
      { path: 'usage', name: 'usage', component: () => import('@/views/UsageView.vue'), meta: { title: '用量统计' } },
      { path: 'audit', name: 'audit', component: () => import('@/views/AuditView.vue'), meta: { title: '调用审计' } },
      { path: 'risk', name: 'risk', component: () => import('@/views/RiskView.vue'), meta: { title: '风控事件' } },
      { path: 'alerts', name: 'alerts', component: () => import('@/views/AlertsView.vue'), meta: { title: '告警中心' } },
      { path: 'org', name: 'org', component: () => import('@/views/OrgView.vue'), meta: { title: '组织管理' } },
      { path: 'settings', name: 'settings', component: () => import('@/views/SettingsView.vue'), meta: { title: '系统设置' } },
    ],
  },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (to.meta.public) return true
  if (!auth.isLogged) return { path: '/login', query: { redirect: to.fullPath } }
  if (!auth.user) await auth.fetchMe()
  // fetchMe 失败可能清空 token，必须重新判断
  if (!auth.isLogged) return { path: '/login', query: { redirect: to.fullPath } }
  return true
})
