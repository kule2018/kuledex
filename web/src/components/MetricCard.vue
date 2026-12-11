<template>
  <div class="card metric">
    <div class="metric-label">{{ label }}</div>
    <div class="metric-value">{{ display }}</div>
    <div class="metric-foot">
      <span :class="delta >= 0 ? 'up' : 'down'">{{ delta >= 0 ? '↑' : '↓' }} {{ Math.abs(delta).toFixed(1) }}%</span>
      <span class="muted">较上周期</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { formatNumber } from '@/utils/format'

const props = defineProps<{ label: string; value: number; unit: string; delta: number }>()
const display = computed(() => (props.unit === '元' ? `¥${props.value.toFixed(2)}` : formatNumber(props.value)))
</script>

<style scoped>
.metric { position: relative; overflow: hidden; min-height: 118px; }
.metric::after {
  content: '';
  position: absolute;
  right: -18px;
  top: -18px;
  width: 78px;
  height: 78px;
  border-radius: 50%;
  background: var(--kodex-primary-soft);
  opacity: .7;
}
.metric-label { color: var(--kodex-muted); font-size: 13px; }
.metric-value { font-size: 26px; font-weight: 700; margin: 10px 0; }
.metric-foot { font-size: 12px; display: flex; gap: 8px; }
.up { color: var(--kodex-success); }
.down { color: var(--kodex-danger); }
</style>
