import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'
import App from './App.vue'
import { router } from './router'
import { useAuthStore } from './stores/auth'
import './styles/main.css'

const app = createApp(App)
const pinia = createPinia()
app.use(pinia)
app.use(router)
app.use(ElementPlus)

for (const [name, component] of Object.entries(ElementPlusIconsVue)) {
  app.component(name, component)
}

function applyPermission(el: HTMLElement, value: unknown): void {
  const auth = useAuthStore()
  const permission = String(value || '')
  el.style.display = permission && !auth.can(permission) ? 'none' : ''
}

app.directive('permission', {
  mounted(el: HTMLElement, binding) {
    applyPermission(el, binding.value)
  },
  // 用户信息异步加载完成后重新判定，避免权限恢复后按钮仍隐藏
  updated(el: HTMLElement, binding) {
    applyPermission(el, binding.value)
  },
})

app.mount('#app')
