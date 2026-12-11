<template>
  <div class="page-shell">
    <PageHeader title="运营概览" subtitle="Kodex 企业版 · 统一网关与用量治理">
      <el-select v-model="range" style="width: 120px" @change="load">
        <el-option label="近 24 小时" value="24h" />
        <el-option label="近 7 天" value="7d" />
        <el-option label="近 30 天" value="30d" />
      </el-select>
      <el-button type="primary" @click="load">刷新</el-button>
    </PageHeader>

    <div class="grid-4">
      <MetricCard v-for="m in metrics" :key="m.key" :label="m.label" :value="m.value" :unit="m.unit" :delta="m.delta" />
    </div>

    <div class="card mt-16">
      <div class="card-title">
        消耗趋势
        <el-radio-group v-model="granularity" size="small" style="float: right" @change="loadTrend">
          <el-radio-button value="hour">按小时</el-radio-button>
          <el-radio-button value="day">按天</el-radio-button>
        </el-radio-group>
      </div>
      <ChartView :option="trendOption" />
    </div>

    <div class="grid-2 mt-16">
      <div class="card">
        <div class="card-title">模型分布</div>
        <ChartView :option="pieOption" />
      </div>
      <div class="card">
        <div class="card-title">部门消耗排名</div>
        <ChartView :option="barOption" />
      </div>
    </div>

    <div class="card mt-16">
      <div class="card-title">最近调用</div>
      <el-table :data="recent" size="small" stripe>
        <el-table-column prop="time" label="时间" width="170" />
        <el-table-column prop="request_id" label="请求 ID" min-width="180" />
        <el-table-column prop="user" label="用户" width="100" />
        <el-table-column prop="model" label="模型" width="150" />
        <el-table-column prop="tokens" label="Token" width="100" />
        <el-table-column prop="cost" label="成本" width="110" />
        <el-table-column prop="status" label="状态" width="110" />
      </el-table>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import PageHeader from '@/components/PageHeader.vue'
import MetricCard from '@/components/MetricCard.vue'
import ChartView from '@/components/ChartView.vue'
import { api } from '@/api'
import type { AuditItem, MetricItem, TrendPoint } from '@/types'

interface OverviewData {
  metrics: MetricItem[]
  alerts: number
  risks: number
}

const range = ref('7d')
const granularity = ref<'hour' | 'day'>('day')
const metrics = ref<MetricItem[]>([])
const points = ref<TrendPoint[]>([])
const recent = ref<AuditItem[]>([])

const trendOption = computed<Record<string, unknown>>(() => ({
  tooltip: { trigger: 'axis' },
  legend: { data: ['Token', '成本'], right: 10 },
  grid: { left: 55, right: 50, top: 30, bottom: 35 },
  xAxis: { type: 'category', data: points.value.map((p) => p.time) },
  yAxis: [
    { type: 'value', name: 'Token' },
    { type: 'value', name: '元', axisLabel: { formatter: '¥{value}' } },
  ],
  series: [
    {
      name: 'Token',
      type: 'bar',
      barMaxWidth: 18,
      itemStyle: { color: '#6fd3b5', borderRadius: [4, 4, 0, 0] },
      data: points.value.map((p) => p.tokens),
    },
    {
      name: '成本',
      type: 'line',
      smooth: true,
      yAxisIndex: 1,
      itemStyle: { color: '#2f6bff' },
      data: points.value.map((p) => p.cost),
    },
  ],
}))

const pieOption = computed<Record<string, unknown>>(() => ({
  tooltip: { trigger: 'item' },
  legend: { bottom: 0 },
  series: [
    {
      type: 'pie',
      radius: ['42%', '68%'],
      label: { formatter: '{b}\n{d}%' },
      data: [
        { value: 42, name: 'llm-chat-pro' },
        { value: 24, name: 'llm-fast' },
        { value: 16, name: 'llm-reasoning' },
        { value: 11, name: 'llm-vision-pro' },
        { value: 7, name: '其他' },
      ],
      itemStyle: { borderColor: '#fff', borderWidth: 2 },
    },
  ],
}))

const barOption = computed<Record<string, unknown>>(() => ({
  tooltip: { trigger: 'axis' },
  grid: { left: 100, right: 30, top: 20, bottom: 30 },
  xAxis: { type: 'value' },
  yAxis: { type: 'category', data: ['平台支撑部', '业务研发部', '数据算法部', '产品研发部'] },
  series: [{ type: 'bar', data: [38, 62, 88, 120], itemStyle: { color: '#2f6bff', borderRadius: [0, 4, 4, 0] }, barWidth: 14 }],
}))

async function load(): Promise<void> {
  const data = await api.get<OverviewData>('/admin/overview/metrics', { range: range.value })
  metrics.value = data.metrics
  await loadTrend()
}

async function loadTrend(): Promise<void> {
  const data = await api.get<{ points: TrendPoint[] }>('/admin/overview/trend', { granularity: granularity.value })
  points.value = data.points
}

onMounted(() => {
  void load()
  void api.get<{ list: AuditItem[] }>('/admin/audit/list', { page: 1, page_size: 8 }).then((data) => {
    recent.value = data.list
  })
})
</script>
