<template>
  <div class="page-shell">
    <PageHeader title="调用审计" subtitle="Kodex 企业版 · 统一网关与用量治理">
      <el-button :loading="exporting" @click="exportCsv">导出记录</el-button>
    </PageHeader>

    <div class="card">
      <div class="toolbar">
        <el-date-picker
          v-model="dateRange"
          type="daterange"
          range-separator="至"
          start-placeholder="开始日期"
          end-placeholder="结束日期"
          style="width: 260px"
          @change="load"
        />
        <el-input v-model="query.request_id" placeholder="按 Request ID 搜索" clearable style="width: 220px" @keyup.enter="load" />
        <el-select v-model="query.status" placeholder="全部状态" clearable style="width: 130px" @change="load">
          <el-option label="成功 (200)" value="success" />
          <el-option label="失败 (500)" value="error" />
          <el-option label="中断 (499)" value="interrupted" />
          <el-option label="限流 (429)" value="429" />
        </el-select>
        <el-select v-model="query.user_id" placeholder="全部用户" clearable filterable style="width: 150px" @change="load">
          <el-option v-for="u in users" :key="u.id" :label="u.display_name" :value="u.id" />
        </el-select>
        <el-input v-model="query.project" placeholder="项目" clearable style="width: 140px" @keyup.enter="load" />
        <el-input v-model="query.model" placeholder="模型" clearable style="width: 140px" @keyup.enter="load" />
        <el-button type="primary" @click="load">查询</el-button>
      </div>
      <el-table :data="rows" stripe size="small">
        <el-table-column prop="time" label="时间" width="170" />
        <el-table-column prop="request_id" label="请求 ID" min-width="180">
          <template #default="{ row }: { row: AuditRow }"><span class="mono link" @click="openDetail(row)">{{ row.request_id }}</span></template>
        </el-table-column>
        <el-table-column prop="user" label="用户" width="90" />
        <el-table-column prop="project" label="项目" width="130" />
        <el-table-column prop="model" label="模型" width="150" />
        <el-table-column label="内容摘要" min-width="200">
          <template #default="{ row }: { row: AuditRow }"><span class="mono small">{{ row.summary || row.prompt_digest || '-' }}</span></template>
        </el-table-column>
        <el-table-column label="来源" width="130">
          <template #default="{ row }: { row: AuditRow }">{{ row.source || row.client_ip || '-' }}</template>
        </el-table-column>
        <el-table-column label="风险" width="90">
          <template #default="{ row }: { row: AuditRow }">
            <el-tag v-if="row.risk" :type="row.risk === 'high' ? 'danger' : 'warning'" size="small">{{ riskText(row.risk) }}</el-tag>
            <span v-else class="muted">-</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }: { row: AuditRow }">
            <el-tag :type="statusOk(row.status) ? 'success' : 'danger'" size="small">{{ statusText(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="latency_ms" label="耗时" width="90">
          <template #default="{ row }: { row: AuditRow }">{{ row.latency_ms }} ms</template>
        </el-table-column>
        <el-table-column prop="tokens" label="Token" width="80" />
        <el-table-column prop="cost" label="成本" width="100" />
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }: { row: AuditRow }">
            <el-button link type="primary" @click="openTrace(row)">链路</el-button>
            <el-button link type="primary" @click="openDetail(row)">详情</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination v-model:current-page="query.page" v-model:page-size="query.page_size" :total="total" layout="total, prev, pager, next" @change="load" />
    </div>

    <el-drawer v-model="detailVisible" title="调用详情" size="560px">
      <el-descriptions v-if="detail" :column="1" border>
        <el-descriptions-item label="Request ID"><span class="mono">{{ detail.request_id }}</span></el-descriptions-item>
        <el-descriptions-item label="Trace ID"><span class="mono">{{ detail.trace_id }}</span></el-descriptions-item>
        <el-descriptions-item label="时间">{{ detail.time }}</el-descriptions-item>
        <el-descriptions-item label="用户 / 项目">{{ detail.user }} / {{ detail.project }}</el-descriptions-item>
        <el-descriptions-item label="模型">{{ detail.model }}（{{ detail.upstream_model }}）</el-descriptions-item>
        <el-descriptions-item label="状态 / 错误码">{{ statusText(detail.status) }} / {{ detail.error_code || '-' }}</el-descriptions-item>
        <el-descriptions-item label="耗时 / TTFT">{{ detail.latency_ms }} ms / {{ detail.ttft_ms }} ms</el-descriptions-item>
        <el-descriptions-item label="Token">{{ detail.prompt_tokens }} + {{ detail.completion_tokens }} = {{ detail.total_tokens }}</el-descriptions-item>
        <el-descriptions-item label="成本">¥{{ detail.cost }}</el-descriptions-item>
        <el-descriptions-item label="客户端 IP">{{ detail.client_ip }}</el-descriptions-item>
        <el-descriptions-item label="脱敏摘要"><span class="mono digest">{{ detail.prompt_digest }}</span></el-descriptions-item>
      </el-descriptions>
      <div class="drawer-actions">
        <el-button v-permission="'audit:reveal'" type="warning" @click="reveal">查看明文（留痕）</el-button>
      </div>
      <el-alert v-if="revealed" class="mt-16" type="info" :closable="false" :title="revealed" />
    </el-drawer>

    <el-drawer v-model="traceVisible" title="全链路追踪" size="520px">
      <el-timeline v-if="trace.length">
        <el-timeline-item v-for="step in trace" :key="step.name" :timestamp="step.at" :color="step.status === 'success' ? '#1fae7a' : '#e5484d'">
          <strong>{{ step.name }}</strong>
          <div class="muted">{{ step.status }} · {{ step.duration_ms }} ms</div>
        </el-timeline-item>
      </el-timeline>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import { api, downloadFile } from '@/api'
import type { AuditItem, PageData, UserItem } from '@/types'

interface AuditDetail extends AuditItem {
  trace_id: string
  session_id: string
  upstream_model: string
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
  is_stream: boolean
  is_estimated: boolean
  prompt_digest: string
  completion_digest: string
  reveal_count: number
  client_ip: string
}
interface AuditRow extends AuditItem {
  summary?: string
  source?: string
  client_ip?: string
  prompt_digest?: string
}
interface TraceStep { name: string; status: string; duration_ms: number; at: string }

const rows = ref<AuditRow[]>([])
const total = ref(0)
const detail = ref<AuditDetail | null>(null)
const trace = ref<TraceStep[]>([])
const users = ref<UserItem[]>([])
const detailVisible = ref(false)
const traceVisible = ref(false)
const exporting = ref(false)
const revealed = ref('')
const dateRange = ref<[Date, Date] | null>(null)
const query = reactive({
  request_id: '', status: '', user_id: null as number | null,
  project: '', model: '', page: 1, page_size: 20,
})

function statusText(status: string): string {
  const map: Record<string, string> = {
    success: '200 成功', error: '500 失败', interrupted: '499 中断',
    '200': '200 成功', '201': '201 已创建', '400': '400 参数错误',
    '401': '401 未授权', '403': '403 禁止', '404': '404 未找到',
    '429': '429 限流', '500': '500 服务错误', '502': '502 网关错误', '503': '503 不可用',
  }
  return map[status] || status
}

function statusOk(status: string): boolean {
  return status === 'success' || /^2\d\d$/.test(status)
}

function riskText(risk: string): string {
  return { high: '高风险', medium: '中风险', low: '低风险' }[risk] || risk
}

async function load(): Promise<void> {
  const params: Record<string, unknown> = {
    page: query.page, page_size: query.page_size,
    request_id: query.request_id, status: query.status,
  }
  if (query.user_id !== null) params.user_id = query.user_id
  const data = await api.get<PageData<AuditRow>>('/admin/audit/list', params)
  let list = data.list
  const start = dateRange.value?.[0]?.toISOString().slice(0, 10) || ''
  const end = dateRange.value?.[1]?.toISOString().slice(0, 10) || ''
  // 后端暂未支持的项目/模型/日期筛选在前端兜底过滤
  if (start) list = list.filter((r) => r.time.slice(0, 10) >= start)
  if (end) list = list.filter((r) => r.time.slice(0, 10) <= end)
  if (query.project) list = list.filter((r) => r.project.includes(query.project))
  if (query.model) list = list.filter((r) => r.model.includes(query.model))
  const localFiltered = Boolean(start || end || query.project || query.model)
  rows.value = localFiltered ? list : data.list
  total.value = localFiltered ? list.length : data.total
}

async function openDetail(row: AuditRow): Promise<void> {
  detail.value = await api.get<AuditDetail>(`/admin/audit/${row.request_id}`)
  revealed.value = ''
  detailVisible.value = true
}

async function openTrace(row: AuditRow): Promise<void> {
  const data = await api.get<{ steps: TraceStep[] }>(`/admin/audit/${row.request_id}/trace`)
  trace.value = data.steps
  traceVisible.value = true
}

async function reveal(): Promise<void> {
  if (!detail.value) return
  await ElMessageBox.confirm('查看明文会记录操作日志并计入 reveal_count，确认继续？', '授权查看', { type: 'warning' })
  const result = await api.post<{ prompt: string; completion: string; reveal_count: number }>(
    `/admin/audit/${detail.value.request_id}/reveal`,
  )
  revealed.value = `${result.prompt} ｜ ${result.completion}（查看次数：${result.reveal_count}）`
  ElMessage.success('已记录本次查看操作')
}

async function exportCsv(): Promise<void> {
  exporting.value = true
  try {
    await downloadFile('/admin/audit/export', `audit-${Date.now()}.csv`)
    ElMessage.success('导出完成，已开始下载')
  } catch {
    ElMessage.warning('审计导出未完成：后端 /admin/audit/export 可能尚未开放，未产生任何文件')
  } finally {
    exporting.value = false
  }
}

onMounted(async () => {
  await load()
  const data = await api.get<PageData<UserItem>>('/admin/org/users', { page: 1, page_size: 100 })
  users.value = data.list
})
</script>

<style scoped>
.link { color: var(--kodex-primary); cursor: pointer; }
.small { font-size: 11px; }
.digest { font-size: 11px; word-break: break-all; }
.drawer-actions { margin-top: 20px; }
</style>
