<template>
  <div class="login-page">
    <div class="hero">
      <div class="hero-brand"><span class="logo">K</span> Kodex</div>
      <div class="hero-body">
        <h1>企业版 Token<br />统一管理平台</h1>
        <p>收益主账号，统一发放管理与 Tokens，所有模型调用经网关代理，完成用量归集、内容审计、限额熔断与风险告警。</p>
        <ul>
          <li>统一分配：按人 / 部门 / 项目</li>
          <li>精确计量：输入 / 输出 Token 与成本</li>
          <li>全程审计：IP / 链路 / 项目归责</li>
          <li>强管控：限额、暂停、风险处置</li>
        </ul>
      </div>
      <div class="hero-foot">Kodex Enterprise · Token Governance</div>
    </div>
    <div class="form-side">
      <div class="form-card">
        <h2>登录管理控制台</h2>
        <p class="sub">使用企业账号登录，按角色查看授权范围内的数据</p>
        <el-form label-position="top" @submit.prevent="submit">
          <el-form-item label="邮箱">
            <el-input v-model="username" placeholder="admin@kodex.local" size="large" />
          </el-form-item>
          <el-form-item label="密码">
            <el-input v-model="password" type="password" show-password placeholder="请输入密码" size="large" @keyup.enter="submit" />
          </el-form-item>
          <el-button type="primary" size="large" class="submit" :loading="loading" @click="submit">登录</el-button>
        </el-form>
        <template v-if="showDemo">
          <div class="divider">演示账号（密码均为 Kodex123456）。点击卡片快速填入</div>
          <div class="accounts">
            <button v-for="account in accounts" :key="account.username" class="account" @click="fill(account.username)">
              <strong>{{ account.label }}</strong>
              <span>{{ account.username }}</span>
            </button>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const username = ref('admin@kodex.local')
const password = ref('Kodex123456')
const loading = ref(false)
// 演示账号仅开发环境展示
const showDemo = import.meta.env.DEV
const accounts = [
  { label: '超级管理员', username: 'admin@kodex.local' },
  { label: '部门负责人', username: 'deptadmin@kodex.local' },
  { label: '普通开发者', username: 'developer@kodex.local' },
  { label: '审计角色', username: 'auditor@kodex.local' },
]

function fill(value: string): void {
  username.value = value
  password.value = 'Kodex123456'
}

async function submit(): Promise<void> {
  loading.value = true
  try {
    await auth.login(username.value, password.value)
    ElMessage.success('登录成功')
    const redirect = String(route.query.redirect || '/console/overview')
    await router.push(redirect)
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page { display: grid; grid-template-columns: 1fr 1fr; min-height: 100vh; }
.hero { background: radial-gradient(circle at 15% 85%, #3b46a8 0%, transparent 45%), linear-gradient(145deg, #171d63 0%, #0d1236 65%, #0a1030 100%); color: #fff; padding: 34px 48px; display: flex; flex-direction: column; position: relative; overflow: hidden; }
.hero::after { content: ''; position: absolute; right: -80px; bottom: -80px; width: 360px; height: 360px; border-radius: 50%; background: rgba(87,107,255,.18); filter: blur(20px); }
.hero-brand { font-weight: 700; font-size: 20px; display: flex; align-items: center; gap: 10px; z-index: 1; }
.logo { width: 30px; height: 30px; border-radius: 8px; background: #2f6bff; display: grid; place-items: center; }
.hero-body { margin: auto 0; max-width: 520px; z-index: 1; }
.hero-body h1 { font-size: 44px; line-height: 1.22; margin: 0 0 20px; letter-spacing: 1px; }
.hero-body p { color: #b9c3ef; line-height: 1.8; font-size: 14px; }
.hero-body ul { list-style: none; padding: 0; margin-top: 24px; }
.hero-body li { position: relative; padding-left: 18px; margin: 10px 0; color: #e3e8ff; font-size: 14px; }
.hero-body li::before { content: ''; position: absolute; left: 0; top: 8px; width: 6px; height: 6px; border-radius: 50%; background: #5b83ff; }
.hero-foot { color: #7180b8; font-size: 12px; z-index: 1; }
.form-side { display: grid; place-items: center; background: #fff; padding: 40px; }
.form-card { width: 100%; max-width: 420px; }
.form-card h2 { font-size: 26px; margin: 0 0 8px; }
.sub { color: #8a94a8; margin: 0 0 28px; font-size: 13px; }
.submit { width: 100%; }
.divider { text-align: center; color: #9aa5bb; font-size: 12px; margin: 28px 0 14px; }
.accounts { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.account { text-align: left; border: 1px solid #e8ecf5; background: #fafbfe; border-radius: 8px; padding: 10px 12px; cursor: pointer; }
.account:hover { border-color: #2f6bff; background: #f0f5ff; }
.account strong { display: block; font-size: 12px; color: #172033; }
.account span { display: block; font-size: 11px; color: #8a94a8; margin-top: 3px; }
@media (max-width: 900px) { .login-page { grid-template-columns: 1fr; } .hero { display: none; } }
</style>
