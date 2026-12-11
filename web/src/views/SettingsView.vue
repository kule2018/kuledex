<template>
  <div class="page-shell">
    <PageHeader title="系统设置" subtitle="Kodex 企业版 · 统一网关与用量治理" />
    <div class="card">
      <el-tabs v-model="tab">
        <el-tab-pane label="企业主账号" name="global">
          <el-form :model="globalForm" label-width="160px" class="settings-form">
            <el-form-item label="上游服务商"><el-input v-model="globalForm.provider" placeholder="例如：OpenAI / Anthropic" /></el-form-item>
            <el-form-item label="Base URL"><el-input v-model="globalForm.api_base_url" placeholder="https://api.openai.com/v1" /></el-form-item>
            <el-form-item label="运行模式">
              <el-radio-group v-model="globalForm.mode">
                <el-radio-button value="mock">Mock</el-radio-button>
                <el-radio-button value="production">正式</el-radio-button>
              </el-radio-group>
            </el-form-item>
            <el-form-item label="主账号 API Key">
              <el-input v-model="globalForm.api_key" type="password" show-password placeholder="仅填写新 Key 时提交，不回显已保存的值" />
              <div class="field-hint">密钥加密存储，保存后不再回显；留空表示不修改。</div>
            </el-form-item>
            <el-form-item label="时区"><el-input v-model="globalForm.timezone" /></el-form-item>
            <el-form-item label="运行环境"><el-input v-model="globalForm.environment" /></el-form-item>
            <el-form-item label="最近更新"><span class="muted">{{ globalForm.updated_at || '暂无记录' }}</span></el-form-item>
          </el-form>
          <el-button v-permission="'settings:write'" type="primary" @click="saveGlobal">保存配置</el-button>
        </el-tab-pane>
        <el-tab-pane label="API 与工时" name="working">
          <el-form :model="workingForm" label-width="180px" class="settings-form">
            <el-form-item label="默认最大 Output Tokens"><el-input-number v-model="workingForm.default_max_tokens" :min="1" /></el-form-item>
            <el-form-item label="最大消息数"><el-input-number v-model="workingForm.max_messages" :min="1" /></el-form-item>
            <el-form-item label="请求体上限（字节）"><el-input-number v-model="workingForm.max_body_bytes" :min="1024" /></el-form-item>
            <el-form-item label="上游超时（毫秒）"><el-input-number v-model="workingForm.timeout_ms" :min="1000" /></el-form-item>
          </el-form>
          <el-button v-permission="'settings:write'" type="primary" @click="saveWorking">保存配置</el-button>
        </el-tab-pane>
        <el-tab-pane label="安全与限流" name="limits">
          <div class="policy-title">网关安全策略</div>
          <el-form :model="policyForm" label-width="132px" class="policy-form">
            <el-form-item label="公司出口 IP 段">
              <div class="policy-field">
                <el-input
                  v-model="policyForm.egress_ip_cidrs"
                  type="textarea"
                  :rows="4"
                  resize="none"
                  placeholder="每行一个网段，例如 10.0.0.0/8"
                />
                <div class="field-hint">用于风控判断，非白名单 IP 的调用会累计风险分。</div>
              </div>
            </el-form-item>
            <el-form-item label="工作时间">
              <div class="policy-field policy-inline">
                <el-input-number v-model="policyForm.work_hours_start" :min="0" :max="23" controls-position="right" />
                <span class="policy-sep">点至</span>
                <el-input-number v-model="policyForm.work_hours_end" :min="0" :max="23" controls-position="right" />
                <span class="policy-unit">点</span>
              </div>
            </el-form-item>
            <el-form-item label="单 Token 每分钟限流">
              <div class="policy-field policy-inline">
                <el-input-number v-model="policyForm.rpm" :min="1" :max="100000" controls-position="right" />
                <span class="policy-unit">次 / 分钟</span>
              </div>
            </el-form-item>
            <el-form-item label="并发上限">
              <div class="policy-field policy-inline">
                <el-input-number v-model="policyForm.max_concurrency" :min="1" :max="10000" controls-position="right" />
                <span class="policy-unit">个请求</span>
              </div>
            </el-form-item>
            <el-form-item label="风险告警阈值">
              <div class="policy-field policy-inline">
                <el-input-number v-model="policyForm.risk_alert_threshold" :min="0" :max="100" controls-position="right" />
                <span class="policy-unit">分（≥ 阈值触发告警）</span>
              </div>
            </el-form-item>
          </el-form>
          <div class="policy-actions">
            <el-button v-permission="'settings:write'" type="primary" @click="savePolicy">保存策略</el-button>
          </div>
        </el-tab-pane>
        <el-tab-pane label="通知渠道" name="notify">
          <div class="toolbar">
            <el-button v-permission="'settings:write'" type="primary" @click="openChannel">新增渠道</el-button>
          </div>
          <el-table :data="channels" stripe size="small">
            <el-table-column prop="id" label="ID" width="70" />
            <el-table-column prop="name" label="名称" min-width="170" />
            <el-table-column label="类型" width="120">
              <template #default="{ row }: { row: { type: string } }">{{ channelText(row.type) }}</template>
            </el-table-column>
            <el-table-column label="凭据" width="120"><span class="mono">******</span></el-table-column>
            <el-table-column label="启用" width="90">
              <template #default="{ row }: { row: { enabled: boolean } }"><el-tag :type="row.enabled ? 'success' : 'info'" size="small">{{ row.enabled ? '启用' : '停用' }}</el-tag></template>
            </el-table-column>
            <el-table-column label="操作" width="160">
              <template #default="{ row }: { row: { id: number; name: string } }">
                <el-button link type="primary" @click="testChannel(row.id)">测试发送</el-button>
                <el-button link type="danger" @click="removeChannel(row.id)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="操作日志" name="logs">
          <el-table :data="logs" stripe size="small">
            <el-table-column prop="time" label="时间" width="170" />
            <el-table-column prop="operator" label="操作人" width="110" />
            <el-table-column prop="action" label="动作" min-width="160" />
            <el-table-column prop="resource_type" label="资源" width="130" />
            <el-table-column prop="resource_id" label="资源 ID" width="110" />
            <el-table-column prop="ip" label="IP" width="130" />
            <el-table-column label="结果" width="90">
              <template #default="{ row }: { row: { result: string } }"><el-tag :type="row.result === 'success' ? 'success' : 'danger'" size="small">{{ row.result }}</el-tag></template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-dialog v-model="channelVisible" title="新增通知渠道" width="480px">
      <el-form :model="channelForm" label-width="100px">
        <el-form-item label="类型">
          <el-select v-model="channelForm.type" style="width: 100%">
            <el-option label="邮件" value="email" />
            <el-option label="企业微信" value="wecom" />
            <el-option label="飞书" value="feishu" />
            <el-option label="Webhook" value="webhook" />
          </el-select>
        </el-form-item>
        <el-form-item label="名称"><el-input v-model="channelForm.name" placeholder="例如：运维告警群" /></el-form-item>
        <el-form-item label="配置"><el-input v-model="channelForm.endpoint" placeholder="Webhook URL / 邮箱地址" /></el-form-item>
        <el-form-item label="启用"><el-switch v-model="channelForm.enabled" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="channelVisible = false">取消</el-button>
        <el-button type="primary" @click="submitChannel">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import { api } from '@/api'
import type { OperationLogItem, PageData } from '@/types'

type SettingsTab = 'global' | 'working' | 'limits' | 'notify' | 'logs'
const tab = ref<SettingsTab>('global')
const globalForm = reactive({
  provider: '', api_base_url: '', mode: 'production' as 'mock' | 'production',
  api_key: '', timezone: 'Asia/Shanghai', environment: 'production', updated_at: '',
})
// working 与 limits 独立表单，分别提交到不同接口
const workingForm = reactive({
  default_max_tokens: 1024, max_messages: 100, max_body_bytes: 2097152, timeout_ms: 60000,
})
// 网关安全策略：出口 IP 段、工作时间、限流、并发与风险阈值
const policyForm = reactive({
  egress_ip_cidrs: '10.0.0.0/8\n172.16.0.0/12\n192.168.0.0/16\n127.0.0.1/32',
  work_hours_start: 9,
  work_hours_end: 21,
  rpm: 60,
  max_concurrency: 10,
  risk_alert_threshold: 70,
})
// 熔断与重试参数属于运行配置，不在安全策略表单中展示，但保存时需原样带回
const limitsForm = reactive({
  max_concurrency: 10, rpm: 60, retry_times: 1, circuit_error_rate: 0.5,
  circuit_min_samples: 10, circuit_cooldown_seconds: 30,
})
const channelVisible = ref(false)
const channelForm = reactive({ type: 'email', name: '', endpoint: '', enabled: true })
const channels = ref<{ id: number; name: string; type: string; enabled: boolean }[]>([])
const logs = ref<OperationLogItem[]>([])

function channelText(type: string): string {
  return { email: '邮件', wecom: '企业微信', feishu: '飞书', webhook: 'Webhook' }[type] || type
}

function errorMessage(error: unknown): string {
  const err = error as { message?: string }
  return err?.message || '未知错误'
}

async function load(): Promise<void> {
  const [g, l, c, o] = await Promise.all([
    api.get<Record<string, string | number>>('/admin/settings/global'),
    api.get<Record<string, number>>('/admin/settings/limits'),
    api.get<{ list: { id: number; name: string; type: string; enabled: boolean }[] }>('/admin/settings/notify-channels'),
    api.get<PageData<OperationLogItem>>('/admin/settings/operation-logs', { page: 1, page_size: 30 }),
  ])
  globalForm.provider = String(g.provider || '')
  globalForm.api_base_url = String(g.api_base_url || '')
  globalForm.mode = g.mode === 'mock' ? 'mock' : 'production'
  globalForm.timezone = String(g.timezone || 'Asia/Shanghai')
  globalForm.environment = String(g.environment || 'production')
  globalForm.updated_at = String(g.updated_at || '')
  // API Key 只写不回显：绝不从后端读取 api_key
  globalForm.api_key = ''

  workingForm.default_max_tokens = l.default_max_tokens ?? 1024
  workingForm.max_messages = l.max_messages ?? 100
  workingForm.max_body_bytes = l.max_body_bytes ?? 2097152
  workingForm.timeout_ms = l.timeout_ms ?? 60000

  // 出口 IP 段：后端可能返回数组或换行文本，统一渲染为多行文本
  const cidrs = l.egress_ip_cidrs
  policyForm.egress_ip_cidrs = Array.isArray(cidrs)
    ? cidrs.map((item) => String(item)).join('\n')
    : String(cidrs ?? '')
  policyForm.work_hours_start = l.work_hours_start ?? 9
  policyForm.work_hours_end = l.work_hours_end ?? 21
  policyForm.rpm = l.rpm ?? 60
  policyForm.max_concurrency = l.max_concurrency ?? 10
  policyForm.risk_alert_threshold = l.risk_alert_threshold ?? 70

  limitsForm.max_concurrency = l.max_concurrency ?? 10
  limitsForm.rpm = l.rpm ?? 60
  limitsForm.retry_times = l.retry_times ?? 1
  limitsForm.circuit_error_rate = l.circuit_error_rate ?? 0.5
  limitsForm.circuit_min_samples = l.circuit_min_samples ?? 10
  limitsForm.circuit_cooldown_seconds = l.circuit_cooldown_seconds ?? 30

  channels.value = c.list
  logs.value = o.list
}

async function saveGlobal(): Promise<void> {
  const values: Record<string, string> = {
    provider: globalForm.provider,
    api_base_url: globalForm.api_base_url,
    mode: globalForm.mode,
    timezone: globalForm.timezone,
    environment: globalForm.environment,
  }
  // 仅在用户填写新 Key 时提交，保存后清空输入
  if (globalForm.api_key) values.api_key = globalForm.api_key
  await api.put('/admin/settings/global', { values })
  globalForm.api_key = ''
  ElMessage.success('主账号配置已保存')
  await load()
}

async function saveWorking(): Promise<void> {
  try {
    await api.put('/admin/settings/working', { values: { ...workingForm } })
    ElMessage.success('API 与工时配置已保存')
  } catch (error) {
    ElMessage.error(`保存 API 与工时配置失败：${errorMessage(error)}。接口可能尚未开放，未执行任何变更。`)
  }
}

async function saveLimits(): Promise<void> {
  await api.put('/admin/settings/limits', { values: { ...limitsForm } })
  ElMessage.success('限流配置已热更新')
}

async function savePolicy(): Promise<void> {
  const cidrs = policyForm.egress_ip_cidrs
    .split(/[\n,]/)
    .map((item) => item.trim())
    .filter((item) => item.length > 0)
  try {
    await api.put('/admin/settings/limits', {
      values: {
        ...limitsForm,
        egress_ip_cidrs: cidrs,
        work_hours_start: policyForm.work_hours_start,
        work_hours_end: policyForm.work_hours_end,
        rpm: policyForm.rpm,
        max_concurrency: policyForm.max_concurrency,
        risk_alert_threshold: policyForm.risk_alert_threshold,
      },
    })
    ElMessage.success('网关安全策略已保存并热更新')
    await load()
  } catch (error) {
    ElMessage.error(`保存网关安全策略失败：${errorMessage(error)}`)
  }
}

function openChannel(): void {
  Object.assign(channelForm, { type: 'email', name: '', endpoint: '', enabled: true })
  channelVisible.value = true
}

async function submitChannel(): Promise<void> {
  if (!channelForm.name.trim()) {
    ElMessage.warning('请输入渠道名称')
    return
  }
  try {
    await api.post('/admin/settings/notify-channels', {
      type: channelForm.type,
      name: channelForm.name,
      config: { endpoint: channelForm.endpoint },
      enabled: channelForm.enabled,
    })
    channelVisible.value = false
    ElMessage.success('渠道已创建')
    await load()
  } catch (error) {
    ElMessage.error(`渠道创建失败：${errorMessage(error)}。未执行任何变更。`)
  }
}

async function testChannel(id: number): Promise<void> {
  await api.post(`/admin/settings/notify-channels/${id}/test`)
  ElMessage.success('测试消息已投递')
}

async function removeChannel(id: number): Promise<void> {
  await ElMessageBox.confirm('确认删除该通知渠道？', '提示', { type: 'warning' })
  await api.delete(`/admin/settings/notify-channels/${id}`)
  await load()
}

onMounted(load)
</script>

<style scoped>
.settings-form { max-width: 680px; }
.field-hint { color: var(--kodex-muted); font-size: 12px; margin-top: 4px; }

/* 网关安全策略：左标签右控件，控件固定起始位置，与参考图一致 */
.policy-title { font-size: 15px; font-weight: 600; color: var(--kodex-text); margin: 4px 0 18px; }
.policy-form { max-width: 620px; }
.policy-field { width: 100%; }
.policy-inline { display: flex; align-items: center; gap: 8px; }
.policy-inline :deep(.el-input-number) { width: 120px; }
.policy-sep { color: var(--kodex-text); font-size: 13px; }
.policy-unit { color: var(--kodex-muted); font-size: 13px; }
.policy-actions { padding-left: 132px; margin-top: 6px; }
</style>
