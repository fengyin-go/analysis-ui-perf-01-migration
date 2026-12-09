import { fileURLToPath, URL } from 'node:url'
import type { Plugin } from 'vite'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

import { LEGACY_PAGE_PATHS } from './src/router/paths'

// 后端地址默认取本文件里写的端口，起服务时可以用 VITE_PROXY_TARGET 覆盖，
// 这样换端口调试或做启动探针时前端不用改代码。
const proxyTarget = process.env.VITE_PROXY_TARGET ?? 'http://127.0.0.1:8000'

// 生产发布固定放在 metrics-review 子目录；可用 VITE_BASE 覆盖（例如根路径验收）。
const base = process.env.VITE_BASE ?? '/metrics-review/'

/**
 * 旧根书签兼容：dev / preview 服务器收到 /report_engine、/data_service 这类
 * 旧地址时 302 到 base 下的同名页面。生产环境由 FastAPI（app.main）做同样的
 * 重定向，main.ts 还有一层客户端兜底。
 */
function legacyBookmarkRedirect(basePath: string): Plugin {
  const basePrefix = basePath.replace(/\/+$/, '')
  const redirectLegacy = (req: { url?: string }, res: { writeHead: (code: number, headers: Record<string, string>) => void; end: () => void }, next: () => void) => {
    const rawUrl = req.url ?? ''
    const path = rawUrl.split('?')[0]
    if (LEGACY_PAGE_PATHS.includes(path)) {
      const queryIndex = rawUrl.indexOf('?')
      const query = queryIndex >= 0 ? rawUrl.slice(queryIndex) : ''
      const destination = `${basePrefix}${path === '/' ? '/' : path}${query}`
      res.writeHead(302, { Location: destination })
      res.end()
      return
    }
    next()
  }
  return {
    name: 'legacy-bookmark-redirect',
    configureServer(server) {
      server.middlewares.use(redirectLegacy as never)
    },
    configurePreviewServer(server) {
      server.middlewares.use(redirectLegacy as never)
    },
  }
}

export default defineConfig({
  // 所有入口/懒加载资源 URL 都带 /metrics-review/ 前缀，子目录部署不再空白。
  base,
  plugins: [vue(), base === '/' ? null : legacyBookmarkRedirect(base)].filter(Boolean),
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    host: '127.0.0.1',
    port: 5173,
    // 关掉自动打开页面：起服务时只打印地址，不拉起浏览器
    open: false,
    strictPort: false,
    proxy: {
      '/api': {
        target: proxyTarget,
        changeOrigin: true,
      },
    },
  },
  preview: {
    host: '127.0.0.1',
    port: 4173,
    proxy: {
      '/api': {
        target: proxyTarget,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
})
