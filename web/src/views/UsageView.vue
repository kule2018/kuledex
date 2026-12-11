<template>
  <div class="page-shell">
    <PageHeader title="用量统计" subtitle="Kodex 企业版 · 统一网关与用量治理">
      <el-button v-permission="'usage:export'" type="primary" :loading="exporting" @click="exportCsv">导出 CSV</el-button>
    </PageHeader>

    <div class="grid-4">
      <MetricCard label="总调用次数" :value="summary.total_calls" unit="次" :delta="summary.calls_delta ?? 0" />
      <MetricCard :label="`总 Token (输入 ${formatNumber(summary.input_tokens)} / 输出 ${formatNumber(summary.output_tokens)})`" :value="summary.total_tokens" unit="Token" :delta="summary.tokens_delta ?? 0" />
      <MetricCard label="折算成本" :value="summary.total_cost" unit="元" :delta="summary.cost_delta ?? 0" />
      <MetricCard label="活跃 Token" :value="summary.active_tokens" unit="把" :delta="summary.active_tokens_delta ?? 0" />
    </div>

    <div class="card mt-16">
      <div class="card-title">
        消耗趋势
        <el-radio-group v-model="granularity" size="small" style="float: right" @change="loadTrend">
          <el-radio-button value="day">按天</el-radio-button>
          <el-radio-button value="hour">按小时</el-radio-button>
        </el-radio-group>
      </div>
      <ChartView :option="trendOption" />
    </div>

    <div class="grid-2 mt-16">
      <div class="card">
        <div class="card-title">
          消耗排名
          <el-radio-group v-model="rankBy" size="small" style="float: right" @change="loadRanking">
            <el-radio-button value="dept">部门</el-radio-button>
            <el-radio-button value="project">项目</el-radio-button>
            <el-radio-button value="token">Token</el-radio-button>
            <el-radio-button value="model">模型</el-radio-button>
          </el-radio-group>
        </div>
        <ChartView :option="rankOption" />
      </div>
      <div class="card">
        <div class="card-title">模型分布</div>
        <ChartView :option="pieOption" />
      </div>
    </div>

    <div class="card mt-16">
      <div class="toolbar">
        <el-date-picker v-model="dateRange" type="daterange" range-separator="至" start-placeholder="开始日期" end-placeholder="结束日期" style="width: 260px" />
        <el-input v-model="detailQuery.model" placeholder="模型" clearable style="width: 150px" />
        <el-button type="primary" @click="loadAll">查询</el-button>
      </div>
      <el-table :data="details" size="small" stripe>
        <el-table-column prop="time" label="时间" width="170" />
        <el-table-column prop="request_id" label="请求 ID" min-width="180" />
        <el-table-column prop="user" label="用户" width="90" />
        <el-table-column prop="project" label="项目" width="130" />
        <el-table-column prop="model" label="模型" width="150" />
        <el-table-column prop="tokens" label="Token" width="90" />
        <el-table-column prop="cost" label="成本" width="100" />
        <el-table-column prop="latency_ms" label="耗时" width="90" />
        <el-table-column prop="status" label="状态" width="90" />
      </el-table>
      <el-pagination v-model:current-page="detailQuery.page" v-model:page-size="detailQuery.page_size" :total="detailTotal" layout="total, prev, pager, next" @change="loadDetail" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import PageHeader from '@/components/PageHeader.vue'
import MetricCard from '@/components/MetricCard.vue'
import ChartView from '@/components/ChartView.vue'
import { api, downloadFile, exportUrl } from '@/api'
import { formatNumber } from '@/utils/format'
import type { PageData, TrendPoint, UsageDetail } from '@/types'

interface UsageSummary {
  total_calls: number
  total_tokens: number
  input_tokens: number
  output_tokens: number
  total_cost: number
  active_tokens: number
  calls_delta?: number
  tokens_delta?: number
  cost_delta?: number
  active_tokens_delta?: number
}

const summary = ref<UsageSummary>({
  total_calls: 0, total_tokens: 0, input_tokens: 0, output_tokens: 0, total_cost: 0, active_tokens: 0,
})
const points = ref<TrendPoint[]>([])
const rankings = ref<{ name: string; tokens: number }[]>([])
const details = ref<UsageDetail[]>([])
const detailTotal = ref(0)
const granularity = ref<'day' | 'hour'>('day')
// 后端契约：仅 dept | project | token | model
const rankBy = ref<'dept' | 'project' | 'token' | 'model'>('dept')
const dateRange = ref<[Date, Date] | null>(null)
const exporting = ref(false)
const detailQuery = reactive({ page: 1, page_size: 20, model: '' })

const trendOption = computed<Record<string, unknown>>(() => ({
  tooltip: { trigger: 'axis' },
  legend: { data: ['Token', '调用次数'], right: 10 },
  grid: { left: 60, right: 50, top: 30, bottom: 35 },
  xAxis: { type: 'category', data: points.value.map((p) => p.time) },
  yAxis: [{ type: 'value' }, { type: 'value' }],
  series: [
    { name: 'Token', type: 'bar', barMaxWidth: 16, itemStyle: { color: '#6fd3b5', borderRadius: [4, 4, 0, 0] }, data: points.value.map((p) => p.tokens) },
    { name: '调用次数', type: 'line', smooth: true, yAxisIndex: 1, itemStyle: { color: '#2f6bff' }, data: points.value.map((p) => p.calls || 0) },
  ],
}))

const rankOption = computed<Record<string, unknown>>(() => ({
  tooltip: { trigger: 'axis' },
  grid: { left: 105, right: 40, top: 20, bottom: 30 },
  xAxis: { type: 'value' },
  yAxis: { type: 'category', data: rankings.value.map((r) => r.name).reverse() },
  series: [{ type: 'bar', barWidth: 14, itemStyle: { color: '#2f6bff', borderRadius: [0, 4, 4, 0] }, data: rankings.value.map((r) => r.tokens).reverse() }],
}))

const pieOption = computed<Record<string, unknown>>(() => ({
  tooltip: { trigger: 'item' },
  legend: { bottom: 0, type: 'scroll' },
  series: [{ type: 'pie', radius: ['40%', '68%'], data: [
    { value: 44, name: 'llm-chat-pro' }, { value: 22, name: 'llm-fast' }, { value: 15, name: 'llm-reasoning' },
    { value: 10, name: 'llm-vision-pro' }, { value: 9, name: 'llm-qwen' },
  ] }],
}))

function filters(): Record<string, unknown> {
  return {
    start: dateRange.value?.[0]?.toISOString().slice(0, 10) || '',
    end: dateRange.value?.[1]?.toISOString().slice(0, 10) || '',
    model: detailQuery.model,
  }
}

async function loadSummary(): Promise<void> {
  const data = await api.get<UsageSummary>('/admin/usage/summary', filters())
  // 后端未提供环比字段时保持 0，不再写死固定百分比
  summary.value = {
    ...data,
    calls_delta: data.calls_delta ?? 0,
    tokens_delta: data.tokens_delta ?? 0,
    cost_delta: data.cost_delta ?? 0,
    active_tokens_delta: data.active_tokens_delta ?? 0,
  }
}
async function loadTrend(): Promise<void> {
  const data = await api.get<{ points: TrendPoint[] }>('/admin/usage/trend', { ...filters(), granularity: granularity.value })
  points.value = data.points
}
async function loadRanking(): Promise<void> {
  const data = await api.get<{ list: { name: string; tokens: number }[] }>('/admin/usage/ranking', { ...filters(), by: rankBy.value })
  rankings.value = data.list.slice(0, 8)
}
async function loadDetail(): Promise<void> {
  const data = await api.get<PageData<UsageDetail>>('/admin/usage/detail', { ...filters(), ...detailQuery })
  details.value = data.list
  detailTotal.value = data.total
}
async function loadAll(): Promise<void> {
  await Promise.all([loadSummary(), loadTrend(), loadRanking(), loadDetail()])
}
async function exportCsv(): Promise<void> {
  exporting.value = true
  try {
    const result = await api.post<{ task_id: string }>('/admin/usage/export', filters())
    for (let i = 0; i < 30; i += 1) {
      const status = await api.get<{ status: string; row_count: number }>(`/admin/usage/export/${result.task_id}/status`)
      if (status.status === 'success') {
        await downloadFile(exportUrl(result.task_id), `usage-${result.task_id}.csv`)
        ElMessage.success(`导出完成，共 ${status.row_count} 行`)
        return
      }
      if (status.status === 'failed') {
        ElMessage.error('导出失败，请稍后重试')
        return
      }
      await new Promise((resolve) => setTimeout(resolve, 500))
    }
    ElMessage.warning('导出仍在处理中，请稍后到任务列表下载')
  } finally {
    exporting.value = false
  }
}

onMounted(loadAll)
</script>
