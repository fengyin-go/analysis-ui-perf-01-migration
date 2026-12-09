import { createApp } from 'vue'
import { createPinia } from 'pinia'

import App from './App.vue'
import router from './router'
import { isLegacyBookmarkPath } from './router/paths'
import './styles/global.css'

// 旧书签兜底：如果页面是在根路径（如 /report_engine）被静态托管回退加载的，
// 先整页跳到 /metrics-review 下的同名页面，保证 vue-router 的 base 与地址一致。
const baseUrl = import.meta.env.BASE_URL
if (isLegacyBookmarkPath(window.location.pathname, baseUrl)) {
  const base = baseUrl.replace(/\/+$/, '')
  const normalized = window.location.pathname.replace(/\/+$/, '') || '/'
  const target = `${base}${normalized === '/' ? '/' : normalized}${window.location.search}${window.location.hash}`
  window.location.replace(target)
}

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.mount('#app')
