<template>
  <div class="page-shell">
    <PageHeader title="告警中心" subtitle="告警平台 · 异常用量、模型调用异常与邮件等待通知的记录与规则配置">
      <el-button v-permission="'alert:config'" type="primary" @click="openRule()">新建规则</el-button>
    </PageHeader>
    <div class="card">
      <el-tabs v-model="tab">
        <el-tab-pane label="告警历史" name="history">
          <div class="toolbar">
            <el-select v-model="status" placeholder="全部状态" clearable style="width: 140px" @change="loadEvents">
              <el-option label="告警中" value="firing" /><el-option label="已恢复" value="resolved" /><el-option label="已静默" value="silenced" />
            </el-select>
            <el-select v-model="type" placeholder="全部类型" clearable style="width: 160px" @change="loadEvents">
              <el-option v-for="t in typeOptions" :key="t" :label="t" :value="t" />
            </el-select>
            <el-select v-model="level" placeholder="全部级别" clearable style="width: 140px" @change="loadEvents">
              <el-option label="提示" value="提示" /><el-option label="警告" value="警告" /><el-option label="严重" value="严重" />
            </el-select>
            <el-button type="primary" @click="loadEvents">查询</el-button>
          </div>
          <el-table :data="filteredEvents" stripe size="small">
            <el-table-column prop="time" label="时间" width="170" />
            <el-table-column label="类型" width="140">
              <template #default="{ row }: { row: AlertItem }"><el-tag size="small" type="info">{{ row.type }}</el-tag></template>
            </el-table-column>
            <el-table-column label="标题 / 描述" min-width="320">
              <template #default="{ row }: { row: AlertItem }">
                <div class="title">{{ row.title }}</div>
                <div class="muted small">{{ row.description }}</div>
              </template>
            </el-table-column>
            <el-table-column label="级别" width="90">
              <template #default="{ row }: { row: AlertItem }"><el-tag :type="levelType(row.level)" size="small">{{ row.level }}</el-tag></template>
            </el-table-column>
            <el-table-column prop="channel" label="渠道" width="180" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }: { row: AlertItem }">
                <el-tag :type="statusType(row.status)" size="small">{{ statusText(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="250" fixed="right">
              <template #default="{ row }: { row: AlertItem }">
                <el-button link type="primary" @click="handleEvent(row, 'handle')">确认</el-button>
                <el-button link type="success" @click="handleEvent(row, 'resolve')">解决</el-button>
                <el-button link type="warning" @click="handleEvent(row, 'retry')">重试通知</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="告警规则" name="rules">
          <el-table :data="rules" stripe size="small">
            <el-table-column prop="name" label="规则名称" min-width="180" />
            <el-table-column prop="metric" label="指标" width="160" />
            <el-table-column label="条件" width="130">
              <template #default="{ row }: { row: PolicyItem }">{{ row.operator }} {{ row.threshold }}</template>
            </el-table-column>
            <el-table-column prop="duration" label="持续时间" width="100">
              <template #default="{ row }: { row: PolicyItem }">{{ row.duration }}s</template>
            </el-table-column>
            <el-table-column label="级别" width="90">
              <template #default="{ row }: { row: PolicyItem }"><el-tag :type="row.level === 'critical' ? 'danger' : 'warning'" size="small">{{ row.level === 'critical' ? '严重' : '警告' }}</el-tag></template>
            </el-table-column>
            <el-table-column label="抑制" width="100">
              <template #default="{ row }: { row: PolicyItem }">{{ row.silence_minutes }} 分钟</template>
            </el-table-column>
            <el-table-column label="状态" width="100">
              <template #default="{ row }: { row: PolicyItem }"><el-switch v-model="row.status" active-value="active" inactive-value="paused" @change="saveRule(row)" /></template>
            </el-table-column>
            <el-table-column label="操作" width="200" fixed="right">
              <template #default="{ row }: { row: PolicyItem }">
                <el-button link type="primary" @click="testRule(row)">测试</el-button>
                <el-button link type="primary" @click="openRule(row)">编辑</el-button>
                <el-button link type="danger" @click="removeRule(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-dialog v-model="ruleVisible" :title="ruleForm.id ? '编辑告警规则' : '新建告警规则'" width="560px">
      <el-form :model="ruleForm" label-width="110px">
        <el-form-item label="名称"><el-input v-model="ruleForm.name" /></el-form-item>
        <el-form-item label="指标"><el-input v-model="ruleForm.metric" placeholder="error_rate" /></el-form-item>
        <el-form-item label="条件">
          <el-select v-model="ruleForm.operator" style="width: 90px">
            <el-option label=">=" value=">=" /><el-option label="<=" value="<=" /><el-option label="==" value="==" />
          </el-select>
          <el-input-number v-model="ruleForm.threshold" :min="0" :precision="2" style="margin-left: 8px; width: 160px" />
        </el-form-item>
        <el-form-item label="持续时间（秒）"><el-input-number v-model="ruleForm.duration" :min="0" /></el-form-item>
        <el-form-item label="级别">
          <el-select v-model="ruleForm.level" style="width: 100%">
            <el-option label="提示" value="info" /><el-option label="警告" value="warning" /><el-option label="严重" value="critical" />
          </el-select>
        </el-form-item>
        <el-form-item label="抑制时长（分钟）"><el-input-number v-model="ruleForm.silence_minutes" :min="0" /></el-form-item>
        <el-form-item label="通知渠道">
          <el-select v-model="ruleForm.notify_channel_ids" multiple style="width: 100%">
            <el-option label="邮件通知" :value="1" /><el-option label="企业微信机器人" :value="2" /><el-option label="飞书机器人" :value="3" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="ruleVisible = false">取消</el-button>
        <el-button type="primary" @click="saveRule(ruleForm)">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import { api } from '@/api'
import type { AlertItem, PageData, PolicyItem } from '@/types'

type EventAction = 'handle' | 'resolve' | 'retry'
const tab = ref('history')
const status = ref('')
const type = ref('')
const level = ref('')
const events = ref<AlertItem[]>([])
const rules = ref<PolicyItem[]>([])
const ruleVisible = ref(false)
const typeOptions = ['Key 失效', '额度预警', '疑似恶意流量', '风控风险触发']
const ruleForm = reactive<PolicyItem>({
  name: '', type: '', action: 'notify', level: 'warning', enabled: true,
  metric: 'error_rate', operator: '>=', threshold: 0.3, duration: 60, silence_minutes: 30, notify_channel_ids: [1],
})

const filteredEvents = computed(() => {
  let list = events.value
  if (status.value) list = list.filter((e) => e.status === status.value)
  if (type.value) list = list.filter((e) => e.type === type.value)
  if (level.value) list = list.filter((e) => e.level === level.value)
  return list
})

function levelType(value: string): 'info' | 'warning' | 'danger' {
  return value === '严重' ? 'danger' : value === '警告' ? 'warning' : 'info'
}

function statusText(value: string): string {
  // 兼容后端历史值 pending
  return { firing: '告警中', resolved: '已恢复', silenced: '已静默', pending: '告警中' }[value] || value
}

function statusType(value: string): 'danger' | 'success' | 'info' {
  if (value === 'resolved') return 'success'
  if (value === 'silenced') return 'info'
  return 'danger'
}

function errorMessage(error: unknown): string {
  const err = error as { message?: string }
  return err?.message || '未知错误'
}

async function loadEvents(): Promise<void> {
  // 状态/类型/级别作为后端筛选参数传入；后端暂不支持时由 computed 本地兜底
  const data = await api.get<PageData<AlertItem>>('/admin/alerts/events', {
    page: 1, page_size: 100, status: status.value, type: type.value, level: level.value,
  })
  events.value = data.list
}
async function loadRules(): Promise<void> {
  const data = await api.get<{ list: PolicyItem[] }>('/admin/alerts/rules')
  rules.value = data.list
}

async function handleEvent(row: AlertItem, action: EventAction): Promise<void> {
  const labels: Record<EventAction, string> = { handle: '确认', resolve: '解决', retry: '重试通知' }
  await ElMessageBox.confirm(`确认对「${row.title}」执行${labels[action]}？`, '二次确认', { type: 'warning' })
  try {
    await api.post(`/admin/alerts/events/${row.id}/${action}`)
    ElMessage.success(`${labels[action]}成功`)
    await loadEvents()
  } catch (error) {
    ElMessage.error(`${labels[action]}失败：${errorMessage(error)}。接口可能尚未开放，未执行任何变更。`)
  }
}

function openRule(row?: PolicyItem): void {
  Object.assign(ruleForm, row || {
    name: '', metric: 'error_rate', operator: '>=', threshold: 0.3, duration: 60,
    level: 'warning', notify_channel_ids: [1], silence_minutes: 30, status: 'active',
  })
  ruleVisible.value = true
}
async function saveRule(row: PolicyItem): Promise<void> {
  const payload = {
    name: row.name, metric: row.metric || 'error_rate', operator: row.operator || '>=',
    threshold: row.threshold ?? 0, duration: row.duration ?? 60, level: row.level || 'warning',
    notify_channel_ids: row.notify_channel_ids || [], silence_minutes: row.silence_minutes ?? 30,
    status: row.status || 'active',
  }
  if (row.id) await api.put(`/admin/alerts/rules/${row.id}`, payload)
  else await api.post('/admin/alerts/rules', payload)
  ruleVisible.value = false
  ElMessage.success('规则已保存')
  await loadRules()
}
async function removeRule(row: PolicyItem): Promise<void> {
  await ElMessageBox.confirm('确认删除该告警规则？', '提示', { type: 'warning' })
  await api.delete(`/admin/alerts/rules/${row.id}`)
  await loadRules()
}
async function testRule(row: PolicyItem): Promise<void> {
  await api.post(`/admin/alerts/rules/${row.id}/test`, { message: `测试告警：${row.name}` })
  ElMessage.success('测试消息已投递')
}

onMounted(() => {
  void loadEvents()
  void loadRules()
})
</script>

<style scoped>
.title { font-weight: 600; }
.small { font-size: 12px; }
</style>
