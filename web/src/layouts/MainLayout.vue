<template>
  <el-container class="layout">
    <el-aside width="210px" class="sidebar">
      <div class="brand">
        <div class="brand-mark">K</div>
        <div>
          <div class="brand-name">Kodex</div>
          <div class="brand-sub">企业 Token 管理平台</div>
        </div>
      </div>
      <nav class="menu">
        <router-link
          v-for="item in menus"
          :key="item.path"
          :to="item.path"
          class="menu-item"
          :class="{ active: route.path === item.path }"
        >
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.title }}</span>
        </router-link>
      </nav>
      <div class="sidebar-foot">
        <span class="status-dot" :style="{ background: healthColor }" />
        系统状态 · {{ healthText }}
      </div>
    </el-aside>
    <el-container class="main">
      <el-header class="topbar">
        <el-breadcrumb separator="/">
          <el-breadcrumb-item>控制台</el-breadcrumb-item>
          <el-breadcrumb-item>{{ currentTitle }}</el-breadcrumb-item>
        </el-breadcrumb>
        <div class="top-right">
          <el-tooltip :content="traceId ? `最近一次后端 Trace ID：${traceId}` : '暂无后端 Trace ID'">
            <el-button text size="small" :disabled="!traceId" @click="copyTrace">
              {{ traceId ? `${traceId.slice(0, 8)}…` : 'Trace ID' }}
            </el-button>
          </el-tooltip>
          <el-tag v-if="auth.role === 'platform_admin'" type="primary" size="small" effect="dark">超管模式</el-tag>
          <div class="avatar">{{ displayName.slice(0, 1) }}</div>
          <span class="user-name">{{ displayName }}</span>
          <el-button text size="small" @click="logout">退出</el-button>
        </div>
      </el-header>
      <el-main class="content">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import axios from 'axios'
import { ElMessage } from 'element-plus'
import { getLastTraceId } from '@/api'
import { useAuthStore } from '@/stores/auth'

interface MenuItem {
  path: string
  title: string
  icon: string
}

const menus: MenuItem[] = [
  { path: '/console/overview', title: '运营概览', icon: 'DataAnalysis' },
  { path: '/console/tokens', title: 'Token 管理', icon: 'Key' },
  { path: '/console/usage', title: '用量统计', icon: 'TrendCharts' },
  { path: '/console/audit', title: '调用审计', icon: 'Document' },
  { path: '/console/risk', title: '风控事件', icon: 'WarningFilled' },
  { path: '/console/alerts', title: '告警中心', icon: 'Bell' },
  { path: '/console/org', title: '组织管理', icon: 'OfficeBuilding' },
  { path: '/console/settings', title: '系统设置', icon: 'Setting' },
]

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const currentTitle = computed(() => String(route.meta.title || '控制台'))
const displayName = computed(() => auth.displayName)
const health = ref<'loading' | 'ok' | 'error'>('loading')
const healthText = computed(() => ({ loading: '检测中', ok: '正常', error: '异常' })[health.value])
const healthColor = computed(() => ({ loading: '#f5a623', ok: '#29d391', error: '#e5484d' })[health.value])
const traceId = ref('')
let traceTimer: number | undefined

async function loadHealth(): Promise<void> {
  try {
    // 后端健康探针为根路径 /health，不经过 /api 前缀
    const response = await axios.get<{ status?: string }>('/health')
    const status = String(response.data?.status || '')
    health.value = status === 'ok' || status === 'healthy' || status === '' ? 'ok' : 'error'
  } catch {
    health.value = 'error'
  }
}

async function copyTrace(): Promise<void> {
  if (!traceId.value) {
    ElMessage.warning('暂无后端 Trace ID')
    return
  }
  try {
    await navigator.clipboard.writeText(traceId.value)
    ElMessage.success('Trace ID 已复制')
  } catch {
    ElMessage.error('复制失败，请手动复制')
  }
}

function logout(): void {
  auth.logout()
  void router.push('/login')
}

onMounted(() => {
  void loadHealth()
  traceId.value = getLastTraceId()
  // api 层以普通变量保存最近 trace_id，轮询同步到视图
  traceTimer = window.setInterval(() => {
    traceId.value = getLastTraceId()
  }, 1000)
})

onUnmounted(() => {
  if (traceTimer !== undefined) window.clearInterval(traceTimer)
})
</script>

<style scoped>
.layout { height: 100vh; }
.sidebar {
  background: linear-gradient(180deg, #0d1633 0%, #101b3f 100%);
  color: #b9c4e0;
  display: flex;
  flex-direction: column;
}
.brand { height: 72px; display: flex; align-items: center; gap: 10px; padding: 0 18px; border-bottom: 1px solid rgba(255,255,255,.07); }
.brand-mark { width: 30px; height: 30px; border-radius: 8px; background: var(--kodex-primary); color: #fff; display: grid; place-items: center; font-weight: 700; }
.brand-name { color: #fff; font-weight: 700; font-size: 16px; }
.brand-sub { font-size: 10px; color: #7d8bb4; margin-top: 2px; }
.menu { padding: 14px 10px; flex: 1; }
.menu-item { display: flex; align-items: center; gap: 10px; padding: 12px 14px; border-radius: 8px; color: #aeb9d8; text-decoration: none; margin-bottom: 4px; font-size: 14px; }
.menu-item:hover { background: rgba(255,255,255,.06); color: #fff; }
.menu-item.active { background: #2f6bff; color: #fff; box-shadow: 0 6px 16px rgba(47,107,255,.3); }
.sidebar-foot { padding: 18px; font-size: 12px; color: #7d8bb4; border-top: 1px solid rgba(255,255,255,.07); }
.main { background: var(--kodex-bg); min-width: 0; }
.topbar { height: 60px; background: #fff; border-bottom: 1px solid var(--kodex-border); display: flex; align-items: center; justify-content: space-between; padding: 0 24px; }
.top-right { display: flex; align-items: center; gap: 10px; }
.avatar { width: 30px; height: 30px; border-radius: 50%; background: #eaf1ff; color: var(--kodex-primary); display: grid; place-items: center; font-weight: 700; }
.user-name { font-size: 13px; }
.content { padding: 0; overflow: auto; }
</style>
