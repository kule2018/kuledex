<template>
  <div class="page-shell">
    <PageHeader title="Token 管理" subtitle="Kodex 企业版 · 统一网关与用量治理">
      <el-button v-permission="'token:create'" type="primary" @click="openCreate">新建 Token</el-button>
    </PageHeader>

    <div class="card">
      <div class="toolbar">
        <el-input v-model="query.keyword" placeholder="搜索名称 / Token 前缀" clearable style="width: 240px" @keyup.enter="load" />
        <el-select v-model="query.status" placeholder="全部状态" clearable style="width: 130px" @change="load">
          <el-option label="正常" value="active" />
          <el-option label="暂停" value="paused" />
          <el-option label="已回收" value="revoked" />
        </el-select>
        <el-select v-model="query.owner_user_id" placeholder="全部用户" clearable filterable style="width: 150px" @change="load">
          <el-option v-for="u in users" :key="u.id" :label="u.display_name" :value="u.id" />
        </el-select>
        <el-select v-model="query.project_id" placeholder="全部项目" clearable filterable style="width: 160px" @change="load">
          <el-option v-for="p in projects" :key="p.id" :label="p.name" :value="p.id" />
        </el-select>
        <el-button @click="load">查询</el-button>
        <div class="toolbar-right">
          <el-button :disabled="!selected.length" @click="batch('pause')">批量暂停</el-button>
          <el-button :disabled="!selected.length" @click="batch('resume')">批量恢复</el-button>
          <el-button :disabled="!selected.length" type="danger" plain @click="batch('revoke')">批量回收</el-button>
        </div>
      </div>

      <el-table :data="rows" stripe @selection-change="onSelect">
        <el-table-column type="selection" width="46" />
        <el-table-column label="Token" min-width="180">
          <template #default="{ row }: { row: TokenItem }">
            <div class="name">{{ row.name }}</div>
            <div class="prefix mono">{{ row.key_prefix }}••••</div>
          </template>
        </el-table-column>
        <el-table-column prop="owner" label="归属" width="90" />
        <el-table-column prop="project_name" label="项目" width="130" />
        <el-table-column label="今日用量" width="150">
          <template #default="{ row }: { row: TokenItem }">
            <div>{{ formatNumber(row.today_used) }} / {{ formatNumber(row.today_limit) }}</div>
            <el-progress :percentage="percent(row.today_used, row.today_limit)" :show-text="false" :stroke-width="5" />
          </template>
        </el-table-column>
        <el-table-column label="本月用量" width="150">
          <template #default="{ row }: { row: TokenItem }">
            <div>{{ formatNumber(row.month_used) }} / {{ formatNumber(row.month_limit) }}</div>
            <el-progress :percentage="percent(row.month_used, row.month_limit)" :show-text="false" :stroke-width="5" color="#7d9bff" />
          </template>
        </el-table-column>
        <el-table-column label="模型白名单" min-width="160">
          <template #default="{ row }: { row: TokenItem }">
            <el-tag v-for="m in row.allowed_models.slice(0, 2)" :key="m" size="small" type="primary" class="model-tag">{{ m }}</el-tag>
            <el-tag v-if="row.allowed_models.length > 2" size="small">+{{ row.allowed_models.length - 2 }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }: { row: TokenItem }">
            <span class="status-dot" :style="{ background: row.status === 'active' ? '#1fae7a' : '#f5a623' }" />
            {{ statusText(row.status) }}
          </template>
        </el-table-column>
        <el-table-column label="最近使用" width="160">
          <template #default="{ row }: { row: TokenItem }">{{ row.last_used_at || '-' }}</template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="160" />
        <el-table-column label="操作" width="230" fixed="right">
          <template #default="{ row }: { row: TokenItem }">
            <el-button link type="primary" @click="openDetail(row)">详情</el-button>
            <el-button v-permission="'token:update'" link type="primary" @click="openQuota(row)">额度</el-button>
            <el-button v-permission="'token:reset'" link type="warning" @click="reset(row)">重置</el-button>
            <el-button
              v-if="row.status !== 'revoked'"
              v-permission="'token:update'"
              link
              :type="row.status === 'active' ? 'danger' : 'success'"
              @click="toggle(row)"
            >
              {{ row.status === 'active' ? '暂停' : '恢复' }}
            </el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-model:current-page="query.page"
        v-model:page-size="query.page_size"
        :total="total"
        :page-sizes="[10, 20, 50]"
        layout="total, sizes, prev, pager, next"
        @change="load"
      />
    </div>

    <el-dialog v-model="createVisible" title="新建 Token" width="640px">
      <el-form :model="form" label-width="110px">
        <el-form-item label="名称" required><el-input v-model="form.name" placeholder="例如：智能客服密钥" /></el-form-item>
        <el-form-item label="归属用户" required>
          <el-select v-model="form.owner_user_id" filterable style="width: 100%">
            <el-option v-for="u in users" :key="u.id" :label="u.display_name" :value="u.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="项目"><el-select v-model="form.project_id" clearable filterable style="width: 100%"><el-option v-for="p in projects" :key="p.id" :label="p.name" :value="p.id" /></el-select></el-form-item>
        <el-form-item label="模型白名单">
          <el-select v-model="form.allowed_models" multiple style="width: 100%">
            <el-option v-for="m in modelOptions" :key="m" :label="m" :value="m" />
          </el-select>
        </el-form-item>
        <el-form-item label="月 Token 额度"><el-input-number v-model="form.token_limit" :min="0" :step="10000" style="width: 100%" /></el-form-item>
        <el-form-item label="月请求数"><el-input-number v-model="form.request_limit" :min="0" :step="1000" style="width: 100%" /></el-form-item>
        <el-form-item label="月预算（元）"><el-input-number v-model="form.budget_limit" :min="0" :precision="2" style="width: 100%" /></el-form-item>
        <el-form-item label="过期时间"><el-date-picker v-model="form.expires_at" type="datetime" placeholder="长期有效" style="width: 100%" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitCreate">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="plainVisible" title="请保存 Token 明文" width="520px" :close-on-click-modal="false">
      <el-alert type="warning" :closable="false" title="明文仅显示这一次，关闭弹窗后无法再次获取，请立即复制保存。" show-icon />
      <el-input v-model="plainKey" readonly class="plain-input">
        <template #append><el-button @click="copyKey">复制</el-button></template>
      </el-input>
      <template #footer><el-button type="primary" @click="plainVisible = false">我已保存</el-button></template>
    </el-dialog>

    <el-drawer v-model="detailVisible" :title="current?.name || 'Token 详情'" size="480px">
      <el-descriptions v-if="current" :column="1" border>
        <el-descriptions-item label="Token 前缀"><span class="mono">{{ current.key_prefix }}••••</span></el-descriptions-item>
        <el-descriptions-item label="归属">{{ current.owner }}</el-descriptions-item>
        <el-descriptions-item label="部门">{{ current.dept_name }}</el-descriptions-item>
        <el-descriptions-item label="项目">{{ current.project_name }}</el-descriptions-item>
        <el-descriptions-item label="今日用量">{{ formatNumber(current.today_used) }} / {{ formatNumber(current.today_limit) }}</el-descriptions-item>
        <el-descriptions-item label="本月用量">{{ formatNumber(current.month_used) }} / {{ formatNumber(current.month_limit) }}</el-descriptions-item>
        <el-descriptions-item label="模型白名单">{{ current.allowed_models.join('、') }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ statusText(current.status) }}</el-descriptions-item>
        <el-descriptions-item label="最近使用">{{ current.last_used_at || '从未使用' }}</el-descriptions-item>
      </el-descriptions>
    </el-drawer>

    <el-dialog v-model="quotaVisible" title="调整额度" width="460px">
      <el-form :model="quotaForm" label-width="110px">
        <el-form-item label="月 Token 额度"><el-input-number v-model="quotaForm.token_limit" :min="0" :step="10000" style="width: 100%" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="quotaVisible = false">取消</el-button>
        <el-button type="primary" @click="submitQuota">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import { api } from '@/api'
import { formatNumber, percent } from '@/utils/format'
import type { PageData, ProjectItem, TokenItem, UserItem } from '@/types'

const modelOptions = ['llm-chat-pro', 'llm-fast', 'llm-reasoning', 'llm-vision-pro', 'llm-qwen', 'llm-doubao']
const rows = ref<TokenItem[]>([])
const total = ref(0)
const selected = ref<TokenItem[]>([])
const current = ref<TokenItem | null>(null)
const users = ref<UserItem[]>([])
const projects = ref<ProjectItem[]>([])
const createVisible = ref(false)
const detailVisible = ref(false)
const quotaVisible = ref(false)
const plainVisible = ref(false)
const plainKey = ref('')
const saving = ref(false)
const query = reactive({
  keyword: '', status: '', owner_user_id: null as number | null,
  project_id: null as number | null, page: 1, page_size: 20,
})

const form = reactive({
  name: '',
  owner_user_id: null as number | null,
  project_id: null as number | null,
  allowed_models: ['llm-chat-pro'] as string[],
  token_limit: 1_000_000,
  request_limit: 10_000,
  budget_limit: 100,
  expires_at: null as Date | null,
})

// TokenItem 后端契约无 request_limit / budget_limit，额度弹窗只提交 token_limit，避免覆盖其他字段
const quotaForm = reactive({ token_limit: 0 })

function statusText(status: string): string {
  return { active: '正常', paused: '暂停', revoked: '已回收' }[status] || status
}

async function load(): Promise<void> {
  const data = await api.get<PageData<TokenItem>>('/admin/tokens', { ...query })
  const localFiltered = query.owner_user_id !== null || query.project_id !== null
  let list = data.list
  if (query.owner_user_id !== null) list = list.filter((r) => r.owner_user_id === query.owner_user_id)
  if (query.project_id !== null) list = list.filter((r) => r.project_id === query.project_id)
  rows.value = localFiltered ? list : data.list
  total.value = localFiltered ? list.length : data.total
}

function onSelect(items: TokenItem[]): void {
  selected.value = items
}

function openCreate(): void {
  form.name = ''
  form.owner_user_id = null
  form.project_id = null
  createVisible.value = true
}

function openDetail(row: TokenItem): void {
  current.value = row
  detailVisible.value = true
}

function openQuota(row: TokenItem): void {
  current.value = row
  // 不触碰 request_limit / budget_limit，后端 TokenItem 未提供这两个字段
  quotaForm.token_limit = row.month_limit
  quotaVisible.value = true
}

async function submitCreate(): Promise<void> {
  if (!form.name) {
    ElMessage.warning('请输入 Token 名称')
    return
  }
  if (form.owner_user_id === null) {
    ElMessage.warning('请选择归属用户')
    return
  }
  const owner = users.value.find((u) => u.id === form.owner_user_id)
  if (!owner) {
    ElMessage.warning('归属用户无效，请重新选择')
    return
  }
  saving.value = true
  try {
    const payload: Record<string, unknown> = {
      ...form,
      expires_at: form.expires_at?.toISOString(),
    }
    // 从所选用户推导部门，用户无部门时不硬编码 dept_id=1
    if (owner.dept_id !== null && owner.dept_id !== undefined) payload.dept_id = owner.dept_id
    else delete payload.dept_id
    const result = await api.post<TokenItem>('/admin/tokens', payload)
    plainKey.value = result.plain_key || ''
    createVisible.value = false
    plainVisible.value = true
    await load()
  } finally {
    saving.value = false
  }
}

async function submitQuota(): Promise<void> {
  if (!current.value) return
  await api.patch(`/admin/tokens/${current.value.id}/quota`, { token_limit: quotaForm.token_limit })
  quotaVisible.value = false
  ElMessage.success('额度已更新')
  await load()
}

async function copyKey(): Promise<void> {
  try {
    if (!navigator.clipboard) throw new Error('当前环境不支持剪贴板')
    await navigator.clipboard.writeText(plainKey.value)
    ElMessage.success('已复制到剪贴板')
  } catch {
    ElMessage.error('复制失败，请手动选择密钥复制')
  }
}

async function reset(row: TokenItem): Promise<void> {
  await ElMessageBox.confirm(`确认重置「${row.name}」？旧密钥将立即失效。`, '二次确认', { type: 'warning' })
  const result = await api.post<TokenItem>(`/admin/tokens/${row.id}/reset-key`)
  plainKey.value = result.plain_key || ''
  plainVisible.value = true
  await load()
}

async function toggle(row: TokenItem): Promise<void> {
  const status = row.status === 'active' ? 'paused' : 'active'
  await api.patch(`/admin/tokens/${row.id}/status`, { status })
  ElMessage.success(status === 'paused' ? '已暂停' : '已恢复')
  await load()
}

async function batch(action: string): Promise<void> {
  await ElMessageBox.confirm(`确认对选中 ${selected.value.length} 把 Token 执行批量操作？`, '二次确认', { type: 'warning' })
  const result = await api.post<{ success_count: number; fail_count: number }>('/admin/tokens/batch', {
    ids: selected.value.map((item) => item.id),
    action,
  })
  ElMessage.success(`成功 ${result.success_count} 条，失败 ${result.fail_count} 条`)
  await load()
}

onMounted(async () => {
  await load()
  const [u, p] = await Promise.all([
    api.get<PageData<UserItem>>('/admin/org/users', { page: 1, page_size: 100 }),
    api.get<PageData<ProjectItem>>('/admin/org/projects', { page: 1, page_size: 100 }),
  ])
  users.value = u.list
  projects.value = p.list
})
</script>

<style scoped>
.name { font-weight: 600; }
.prefix { color: #8a94a8; font-size: 11px; margin-top: 3px; }
.model-tag { margin-right: 4px; }
.plain-input { margin-top: 18px; }
</style>
