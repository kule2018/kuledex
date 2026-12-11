<template>
  <div class="page-shell">
    <PageHeader title="组织管理" subtitle="Kodex 企业版 · 统一网关与用量治理">
      <el-button v-permission="'org:write'" type="primary" @click="openCreate">新建{{ active === 'users' ? '用户' : active === 'projects' ? '项目' : '部门' }}</el-button>
    </PageHeader>
    <div class="org-layout">
      <div class="card tree-card">
        <div class="card-title">部门树</div>
        <el-tree :data="treeData" :props="{ label: 'name', children: 'children' }" default-expand-all highlight-current node-key="id" @node-click="onDeptClick" />
      </div>
      <div class="card table-card">
        <el-tabs v-model="active" @tab-change="load">
          <el-tab-pane label="部门管理" name="departments">
            <el-table :data="departments" stripe size="small">
              <el-table-column prop="name" label="部门" min-width="160" />
              <el-table-column prop="path" label="路径" min-width="150" />
              <el-table-column prop="leader" label="负责人" width="100" />
              <el-table-column prop="user_count" label="用户数" width="90" />
              <el-table-column prop="project_count" label="项目数" width="90" />
              <el-table-column label="操作" width="140">
                <template #default="{ row }: { row: DepartmentItem }">
                  <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
                  <el-button link type="danger" @click="remove('departments', row.id)">删除</el-button>
                </template>
              </el-table-column>
            </el-table>
          </el-tab-pane>
          <el-tab-pane label="用户管理" name="users">
            <el-table :data="users" stripe size="small">
              <el-table-column prop="display_name" label="用户" width="110" />
              <el-table-column prop="username" label="账号" min-width="180" />
              <el-table-column prop="dept_name" label="部门" width="130" />
              <el-table-column label="角色" width="120">
                <template #default="{ row }: { row: UserItem }">{{ roleText(row.role) }}</template>
              </el-table-column>
              <el-table-column label="状态" width="90">
                <template #default="{ row }: { row: UserItem }"><el-tag :type="row.status === 'active' ? 'success' : 'info'" size="small">{{ row.status === 'active' ? '启用' : '停用' }}</el-tag></template>
              </el-table-column>
              <el-table-column prop="created_at" label="创建时间" width="160" />
              <el-table-column label="操作" width="320" fixed="right">
                <template #default="{ row }: { row: UserItem }">
                  <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
                  <el-button v-permission="'org:write'" link type="warning" @click="resetUserKey(row)">重置密钥</el-button>
                  <el-button v-permission="'org:write'" link type="primary" @click="openUserQuota(row)">分配配额</el-button>
                  <el-button v-if="!row.is_system_account" link type="danger" @click="remove('users', row.id)">删除</el-button>
                </template>
              </el-table-column>
            </el-table>
          </el-tab-pane>
          <el-tab-pane label="项目管理" name="projects">
            <el-table :data="projects" stripe size="small">
              <el-table-column prop="name" label="项目" min-width="160" />
              <el-table-column prop="dept_name" label="部门" width="130" />
              <el-table-column prop="owner" label="负责人" width="100" />
              <el-table-column label="Token 用量" width="170">
                <template #default="{ row }: { row: ProjectItem }">
                  {{ formatNumber(row.token_used) }} / {{ formatNumber(row.token_limit) }}
                  <el-progress :percentage="percent(row.token_used, row.token_limit)" :show-text="false" :stroke-width="5" />
                </template>
              </el-table-column>
              <el-table-column prop="budget_limit" label="预算（元）" width="110" />
              <el-table-column label="操作" width="180">
                <template #default="{ row }: { row: ProjectItem }">
                  <el-button link type="primary" @click="openQuota(row)">分配配额</el-button>
                  <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
                  <el-button link type="danger" @click="remove('projects', row.id)">删除</el-button>
                </template>
              </el-table-column>
            </el-table>
          </el-tab-pane>
        </el-tabs>
      </div>
    </div>

    <el-dialog v-model="editVisible" :title="editingId ? '编辑' : '新建'" width="520px">
      <el-form :model="editForm" label-width="100px">
        <template v-if="active === 'users'">
          <el-form-item label="姓名"><el-input v-model="editForm.display_name" /></el-form-item>
          <el-form-item label="账号"><el-input v-model="editForm.username" /></el-form-item>
          <el-form-item :label="editingId ? '新密码（留空不修改）' : '密码'"><el-input v-model="editForm.password" type="password" /></el-form-item>
          <el-form-item label="部门"><el-select v-model="editForm.dept_id" style="width: 100%"><el-option v-for="d in departments" :key="d.id" :label="d.name" :value="d.id" /></el-select></el-form-item>
          <el-form-item label="角色">
            <el-select v-model="editForm.roles" multiple style="width: 100%">
              <el-option v-for="r in roleOptions" :key="r.value" :label="r.label" :value="r.value" />
            </el-select>
          </el-form-item>
        </template>
        <template v-else-if="active === 'projects'">
          <el-form-item label="名称"><el-input v-model="editForm.name" /></el-form-item>
          <el-form-item label="部门"><el-select v-model="editForm.dept_id" style="width: 100%"><el-option v-for="d in departments" :key="d.id" :label="d.name" :value="d.id" /></el-select></el-form-item>
          <el-form-item label="负责人">
            <el-select v-model="editForm.owner_id" clearable filterable style="width: 100%">
              <el-option v-for="u in users" :key="u.id" :label="u.display_name" :value="u.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="描述"><el-input v-model="editForm.description" type="textarea" /></el-form-item>
        </template>
        <template v-else>
          <el-form-item label="名称"><el-input v-model="editForm.name" /></el-form-item>
          <el-form-item label="上级部门"><el-select v-model="editForm.parent_id" clearable style="width: 100%"><el-option v-for="d in departments" :key="d.id" :label="d.name" :value="d.id" /></el-select></el-form-item>
          <el-form-item label="负责人">
            <el-select v-model="editForm.leader_id" clearable filterable style="width: 100%">
              <el-option v-for="u in users" :key="u.id" :label="u.display_name" :value="u.id" />
            </el-select>
          </el-form-item>
        </template>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" @click="submitEdit">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="quotaVisible" title="分配项目配额" width="460px">
      <el-form :model="quotaForm" label-width="110px">
        <el-form-item label="Token 月额度"><el-input-number v-model="quotaForm.token_limit" :min="0" :step="100000" style="width: 100%" /></el-form-item>
        <el-form-item label="月请求数"><el-input-number v-model="quotaForm.request_limit" :min="0" :step="10000" style="width: 100%" /></el-form-item>
        <el-form-item label="月预算（元）"><el-input-number v-model="quotaForm.budget_limit" :min="0" :precision="2" style="width: 100%" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="quotaVisible = false">取消</el-button>
        <el-button type="primary" @click="submitQuota">保存并实时生效</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="userQuotaVisible" :title="`为 ${currentUser?.display_name || ''} 分配配额`" width="460px">
      <el-form :model="userQuotaForm" label-width="110px">
        <el-form-item label="Token 月额度"><el-input-number v-model="userQuotaForm.token_limit" :min="0" :step="100000" style="width: 100%" /></el-form-item>
        <el-form-item label="月请求数"><el-input-number v-model="userQuotaForm.request_limit" :min="0" :step="10000" style="width: 100%" /></el-form-item>
        <el-form-item label="月预算（元）"><el-input-number v-model="userQuotaForm.budget_limit" :min="0" :precision="2" style="width: 100%" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="userQuotaVisible = false">取消</el-button>
        <el-button type="primary" @click="submitUserQuota">保存</el-button>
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
import type { DepartmentItem, PageData, ProjectItem, UserItem } from '@/types'

interface TreeNode { id: number; name: string; children?: TreeNode[] }
type Tab = 'departments' | 'users' | 'projects'
type DepartmentWithLeader = DepartmentItem & { leader_id?: number | null }
type ProjectWithOwner = ProjectItem & { owner_id?: number | null }
type UserWithRoles = UserItem & { roles?: string[] }

const active = ref<Tab>('departments')
const departments = ref<DepartmentItem[]>([])
const users = ref<UserItem[]>([])
const projects = ref<ProjectItem[]>([])
const treeData = ref<TreeNode[]>([])
const selectedDept = ref<number | null>(null)
const editVisible = ref(false)
const quotaVisible = ref(false)
const userQuotaVisible = ref(false)
const editingId = ref<number | null>(null)
const currentProject = ref<ProjectItem | null>(null)
const currentUser = ref<UserItem | null>(null)
const roleOptions = [
  { label: '平台超管', value: 'platform_admin' },
  { label: '部门管理员', value: 'dept_admin' },
  { label: '项目负责人', value: 'project_owner' },
  { label: '普通用户', value: 'normal_user' },
  { label: '只读审计员', value: 'auditor' },
]
const editForm = reactive({
  name: '',
  username: '',
  display_name: '',
  password: '',
  dept_id: null as number | null,
  parent_id: null as number | null,
  leader_id: null as number | null,
  owner_id: null as number | null,
  description: '',
  roles: ['normal_user'] as string[],
})
const quotaForm = reactive({ token_limit: 0, request_limit: 10000, budget_limit: 200 })
const userQuotaForm = reactive({ token_limit: 0, request_limit: 10000, budget_limit: 200 })

function roleText(role: string): string {
  return roleOptions.find((r) => r.value === role)?.label || role
}

function errorMessage(error: unknown): string {
  const err = error as { message?: string }
  return err?.message || '未知错误'
}

function buildTree(): void {
  const map = new Map<number, TreeNode>()
  departments.value.forEach((d) => map.set(d.id, { id: d.id, name: d.name, children: [] }))
  const roots: TreeNode[] = []
  departments.value.forEach((d) => {
    const node = map.get(d.id)
    if (!node) return
    if (d.parent_id && map.has(d.parent_id)) map.get(d.parent_id)?.children?.push(node)
    else roots.push(node)
  })
  treeData.value = roots
}

function onDeptClick(data: TreeNode): void {
  selectedDept.value = data.id
  void load()
}

async function load(): Promise<void> {
  const deptData = await api.get<{ list: DepartmentItem[] }>('/admin/org/departments')
  departments.value = deptData.list
  buildTree()
  const params = selectedDept.value ? { dept_id: selectedDept.value, page: 1, page_size: 100 } : { page: 1, page_size: 100 }
  const [u, p] = await Promise.all([
    api.get<PageData<UserItem>>('/admin/org/users', params),
    api.get<PageData<ProjectItem>>('/admin/org/projects', params),
  ])
  users.value = u.list
  projects.value = p.list
}

function openCreate(): void {
  editingId.value = null
  Object.assign(editForm, {
    name: '', username: '', display_name: '', password: 'Kodex123456',
    dept_id: selectedDept.value, parent_id: selectedDept.value,
    leader_id: null, owner_id: null, description: '', roles: ['normal_user'],
  })
  editVisible.value = true
}

function openEdit(row: UserItem | ProjectItem | DepartmentItem): void {
  editingId.value = row.id
  const patch: Partial<typeof editForm> = { password: '' }
  if ('username' in row) {
    const userRow = row as UserWithRoles
    patch.username = userRow.username
    patch.display_name = userRow.display_name
    patch.dept_id = userRow.dept_id
    // 后端列表字段可能不含 roles，此时保留当前值，不清空
    patch.roles = userRow.roles?.length ? [...userRow.roles] : userRow.role ? [userRow.role] : editForm.roles
  } else if ('owner' in row) {
    const projectRow = row as ProjectWithOwner
    patch.name = projectRow.name
    patch.dept_id = projectRow.dept_id
    patch.description = projectRow.description
    // 后端列表未返回 owner_id 时保留原值，不置空
    patch.owner_id = typeof projectRow.owner_id === 'number' ? projectRow.owner_id : editForm.owner_id
  } else {
    const deptRow = row as DepartmentWithLeader
    patch.name = deptRow.name
    patch.parent_id = deptRow.parent_id
    // 后端列表未返回 leader_id 时保留原值，不置空
    patch.leader_id = typeof deptRow.leader_id === 'number' ? deptRow.leader_id : editForm.leader_id
  }
  Object.assign(editForm, patch)
  editVisible.value = true
}

async function submitEdit(): Promise<void> {
  const path = `/admin/org/${active.value}`
  let payload: Record<string, unknown>
  if (active.value === 'users') {
    payload = {
      username: editForm.username,
      display_name: editForm.display_name,
      dept_id: editForm.dept_id,
      roles: editForm.roles,
      status: 'active',
    }
    // 密码仅非空时提交，避免编辑时把密码改成空串
    if (editForm.password) payload.password = editForm.password
  } else if (active.value === 'projects') {
    payload = {
      name: editForm.name, dept_id: editForm.dept_id,
      description: editForm.description, status: 'active',
    }
    if (editForm.owner_id !== null) payload.owner_id = editForm.owner_id
  } else {
    payload = { name: editForm.name, parent_id: editForm.parent_id }
    if (editForm.leader_id !== null) payload.leader_id = editForm.leader_id
  }
  if (editingId.value) await api.put(`${path}/${editingId.value}`, payload)
  else await api.post(path, payload)
  editVisible.value = false
  ElMessage.success('保存成功')
  await load()
}

async function remove(kind: Tab, id: number): Promise<void> {
  await ElMessageBox.confirm('确认删除？删除前会校验子部门、用户与项目。', '二次确认', { type: 'warning' })
  await api.delete(`/admin/org/${kind}/${id}`)
  ElMessage.success('已删除')
  await load()
}

function openQuota(row: ProjectItem): void {
  currentProject.value = row
  quotaForm.token_limit = row.token_limit
  quotaForm.budget_limit = row.budget_limit
  quotaVisible.value = true
}

async function submitQuota(): Promise<void> {
  if (!currentProject.value) return
  await api.post(`/admin/org/projects/${currentProject.value.id}/quota`, quotaForm)
  quotaVisible.value = false
  ElMessage.success('配额已实时生效')
  await load()
}

async function resetUserKey(row: UserItem): Promise<void> {
  await ElMessageBox.confirm(`确认重置「${row.display_name}」的登录密钥？旧密钥将立即失效。`, '二次确认', { type: 'warning' })
  try {
    const result = await api.post<{ plain_key?: string }>(`/admin/org/users/${row.id}/reset-key`)
    if (result?.plain_key) {
      await ElMessageBox.alert(`新密钥（仅显示一次）：${result.plain_key}`, '重置成功', { confirmButtonText: '已保存' })
    } else {
      ElMessage.success('密钥已重置')
    }
    await load()
  } catch (error) {
    ElMessage.error(`重置密钥失败：${errorMessage(error)}。接口可能尚未开放，未执行任何变更。`)
  }
}

function openUserQuota(row: UserItem): void {
  currentUser.value = row
  userQuotaForm.token_limit = 0
  userQuotaForm.request_limit = 10000
  userQuotaForm.budget_limit = 200
  userQuotaVisible.value = true
}

async function submitUserQuota(): Promise<void> {
  if (!currentUser.value) return
  try {
    await api.post(`/admin/org/users/${currentUser.value.id}/quota`, userQuotaForm)
    userQuotaVisible.value = false
    ElMessage.success('配额已分配')
    await load()
  } catch (error) {
    ElMessage.error(`分配配额失败：${errorMessage(error)}。接口可能尚未开放，未执行任何变更。`)
  }
}

onMounted(load)
</script>

<style scoped>
.org-layout { display: grid; grid-template-columns: 240px 1fr; gap: 16px; align-items: start; }
.tree-card { padding: 14px; }
</style>
