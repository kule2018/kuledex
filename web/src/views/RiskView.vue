<template>
  <div class="page-shell">
    <PageHeader title="风控事件" subtitle="Kodex 企业版 · 统一网关与用量治理" />
    <div class="card">
      <el-tabs v-model="tab">
        <el-tab-pane label="风险事件" name="events">
          <div class="toolbar">
            <el-select v-model="filters.level" placeholder="全部等级" clearable style="width: 140px" @change="load">
              <el-option label="低" value="low" /><el-option label="中" value="medium" />
              <el-option label="高" value="high" /><el-option label="严重" value="critical" />
            </el-select>
            <el-select v-model="filters.status" placeholder="全部状态" clearable style="width: 140px" @change="load">
              <el-option label="待处理" value="pending" /><el-option label="已处理" value="resolved" /><el-option label="已忽略" value="ignored" />
            </el-select>
            <el-button type="primary" @click="load">查询</el-button>
          </div>
          <el-table :data="rows" stripe size="small">
            <el-table-column prop="time" label="时间" width="170" />
            <el-table-column label="类型" width="150">
              <template #default="{ row }: { row: RiskItem }"><el-tag size="small" type="warning">{{ typeText(row.type) }}</el-tag></template>
            </el-table-column>
            <el-table-column prop="user" label="用户 / Key" width="180">
              <template #default="{ row }: { row: RiskItem }">{{ row.user }} / {{ row.virtual_key }}</template>
            </el-table-column>
            <el-table-column label="风险评分" width="110">
              <template #default="{ row }: { row: RiskItem }"><strong :style="{ color: row.score >= 80 ? '#e5484d' : '#f5a623' }">{{ row.score }}</strong></template>
            </el-table-column>
            <el-table-column label="等级" width="90">
              <template #default="{ row }: { row: RiskItem }"><el-tag :type="levelType(row.level)" size="small">{{ levelText(row.level) }}</el-tag></template>
            </el-table-column>
            <el-table-column label="证据" min-width="220">
              <template #default="{ row }: { row: RiskItem }"><span class="mono small">{{ JSON.stringify(row.evidence) }}</span></template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }: { row: RiskItem }">{{ row.status === 'pending' ? '待处理' : row.status === 'ignored' ? '已忽略' : '已处理' }}</template>
            </el-table-column>
            <el-table-column label="操作" width="100" fixed="right">
              <template #default="{ row }: { row: RiskItem }">
                <el-button v-if="row.status === 'pending'" v-permission="'risk:handle'" link type="primary" @click="openHandle(row)">处理</el-button>
                <span v-else class="muted">{{ row.handle_note }}</span>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="风险策略" name="policies">
          <div class="toolbar">
            <el-button v-permission="'risk:config'" type="primary" @click="openPolicy()">新增策略</el-button>
          </div>
          <el-table :data="policies" stripe size="small">
            <el-table-column prop="name" label="策略名称" min-width="170" />
            <el-table-column prop="type" label="类型" width="160" />
            <el-table-column prop="action" label="动作" width="130">
              <template #default="{ row }: { row: PolicyItem }">{{ actionText(row.action) }}</template>
            </el-table-column>
            <el-table-column label="等级" width="100">
              <template #default="{ row }: { row: PolicyItem }"><el-tag :type="levelType(row.level)" size="small">{{ levelText(row.level) }}</el-tag></template>
            </el-table-column>
            <el-table-column label="阈值 / 窗口" width="150">
              <template #default="{ row }: { row: PolicyItem }">{{ row.params?.threshold ?? '-' }} / {{ row.params?.window_minutes ?? '-' }} 分钟</template>
            </el-table-column>
            <el-table-column label="启用" width="90">
              <template #default="{ row }: { row: PolicyItem }"><el-switch v-model="row.enabled" @change="savePolicy(row)" /></template>
            </el-table-column>
            <el-table-column label="操作" width="130">
              <template #default="{ row }: { row: PolicyItem }">
                <el-button link type="primary" @click="openPolicy(row)">编辑</el-button>
                <el-button link type="danger" @click="removePolicy(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-dialog v-model="handleVisible" title="处理风险事件" width="460px">
      <el-form label-width="90px">
        <el-form-item label="处理结果">
          <el-select v-model="handleForm.status" style="width: 100%">
            <el-option label="已处理" value="resolved" />
            <el-option label="忽略" value="ignored" />
          </el-select>
        </el-form-item>
        <el-form-item label="处理说明"><el-input v-model="handleForm.note" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="handleVisible = false">取消</el-button>
        <el-button type="primary" @click="submitHandle">确认</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="policyVisible" :title="policyForm.id ? '编辑策略' : '新增策略'" width="560px">
      <el-form :model="policyForm" label-width="100px">
        <el-form-item label="名称"><el-input v-model="policyForm.name" /></el-form-item>
        <el-form-item label="类型"><el-input v-model="policyForm.type" placeholder="burst_traffic" /></el-form-item>
        <el-form-item label="动作">
          <el-select v-model="policyForm.action" style="width: 100%">
            <el-option label="仅记录" value="log" />
            <el-option label="降速" value="throttle" />
            <el-option label="暂停 Key" value="disable_key" />
            <el-option label="通知" value="notify" />
          </el-select>
        </el-form-item>
        <el-form-item label="等级">
          <el-select v-model="policyForm.level" style="width: 100%">
            <el-option label="低" value="low" /><el-option label="中" value="medium" />
            <el-option label="高" value="high" /><el-option label="严重" value="critical" />
          </el-select>
        </el-form-item>
        <el-form-item label="阈值 (threshold)"><el-input-number v-model="paramsForm.threshold" :min="0" :precision="2" style="width: 100%" /></el-form-item>
        <el-form-item label="窗口（分钟）"><el-input-number v-model="paramsForm.window_minutes" :min="1" :step="5" style="width: 100%" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="policyVisible = false">取消</el-button>
        <el-button type="primary" @click="savePolicy(policyForm)">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import { api } from '@/api'
import type { PageData, PolicyItem, RiskItem } from '@/types'

const tab = ref('events')
const rows = ref<RiskItem[]>([])
const policies = ref<PolicyItem[]>([])
const filters = reactive({ level: '', status: '' })
const handleVisible = ref(false)
const policyVisible = ref(false)
const current = ref<RiskItem | null>(null)
const handleForm = reactive({ status: 'resolved', note: '' })
const policyForm = reactive<PolicyItem>({ name: '', type: '', action: 'notify', level: 'medium', enabled: true })
// 策略阈值与窗口写入 params，不放到顶层字段
const paramsForm = reactive({ threshold: 0, window_minutes: 30 })

function typeText(type: string): string {
  return { burst_traffic: '突发流量', credential_leak: '疑似密钥泄露', high_cost: '单请求超预算', failure_rate: '失败率异常', off_hours: '非工作时间' }[type] || type
}
function levelText(level: string): string {
  return { low: '低', medium: '中', high: '高', critical: '严重' }[level] || level
}
function levelType(level: string): 'info' | 'warning' | 'danger' {
  return level === 'critical' ? 'danger' : level === 'high' ? 'warning' : 'info'
}
function actionText(action: string): string {
  return { log: '仅记录', throttle: '降速', disable_key: '暂停 Key', notify: '通知' }[action] || action
}

async function load(): Promise<void> {
  const data = await api.get<PageData<RiskItem>>('/admin/risk/list', { level: filters.level, status: filters.status })
  let list = data.list
  // 后端暂未支持筛选参数时，前端兜底过滤
  if (filters.level) list = list.filter((r) => r.level === filters.level)
  if (filters.status) list = list.filter((r) => r.status === filters.status)
  rows.value = list
  const p = await api.get<{ list: PolicyItem[] }>('/admin/risk/policies')
  policies.value = p.list
}

function openHandle(row: RiskItem): void {
  current.value = row
  handleForm.status = 'resolved'
  handleForm.note = ''
  handleVisible.value = true
}

async function submitHandle(): Promise<void> {
  if (!current.value) return
  await api.post(`/admin/risk/${current.value.id}/handle`, handleForm)
  handleVisible.value = false
  ElMessage.success('已处理')
  await load()
}

function openPolicy(row?: PolicyItem): void {
  Object.assign(policyForm, row || { name: '', type: '', action: 'notify', level: 'medium', enabled: true })
  paramsForm.threshold = Number(row?.params?.threshold ?? 0)
  paramsForm.window_minutes = Number(row?.params?.window_minutes ?? 30)
  policyVisible.value = true
}

async function savePolicy(row: PolicyItem): Promise<void> {
  const fromDialog = row === policyForm
  const params: Record<string, unknown> = {
    ...(row.params || {}),
    threshold: fromDialog ? paramsForm.threshold : Number(row.params?.threshold ?? 0),
    window_minutes: fromDialog ? paramsForm.window_minutes : Number(row.params?.window_minutes ?? 30),
  }
  const payload = {
    name: row.name, type: row.type, action: row.action, level: row.level, enabled: row.enabled, params,
  }
  if (row.id) await api.put(`/admin/risk/policies/${row.id}`, payload)
  else await api.post('/admin/risk/policies', payload)
  policyVisible.value = false
  ElMessage.success('策略已保存')
  await load()
}

async function removePolicy(row: PolicyItem): Promise<void> {
  await ElMessageBox.confirm('确认删除该风险策略？', '提示', { type: 'warning' })
  await api.delete(`/admin/risk/policies/${row.id}`)
  await load()
}

onMounted(load)
</script>

<style scoped>
.small { font-size: 11px; }
</style>
