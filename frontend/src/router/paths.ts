/**
 * 站点子目录部署的单一事实来源。
 *
 * 生产发布统一挂在 /metrics-review 子目录下（Vite base 与 vue-router base
 * 都取 import.meta.env.BASE_URL，构建时由 vite.config 的 base 决定）。
 * 这里列出全部业务路由的根路径，用于：
 * 1. vite dev/preview 把旧根书签 302 到子目录同名页面；
 * 2. main.ts 在纯静态托管（无服务端重写）时做一次客户端兜底跳转。
 */
export const METRICS_REVIEW_BASE = '/metrics-review'

export const MODULE_KEYS = [
  'metric_factory',
  'dataset_catalog',
  'aggregate_engine',
  'segment_builder',
  'cohort_compare',
  'experiment_design',
  'experiment_report',
  'anomaly_detect',
  'drill_down',
  'rolling_window',
  'data_service',
  'tag_system',
  'query_builder',
  'report_engine',
  'cache_mgr',
  'data_quality',
  'scheduler',
  'data_backfill',
  'audit_log',
  'insight_board',
] as const

/** 旧版根路径书签（含概览首页）。 */
export const LEGACY_PAGE_PATHS: string[] = ['/', ...MODULE_KEYS.map((key) => `/${key}`)]

/** 判断当前 pathname 是否是需要迁到子目录的旧书签。 */
export function isLegacyBookmarkPath(pathname: string, baseUrl: string): boolean {
  const normalized = pathname.replace(/\/+$/, '') || '/'
  const base = baseUrl.replace(/\/+$/, '')
  if (base && pathname.startsWith(`${base}/`)) return false
  if (base === '') return false
  return LEGACY_PAGE_PATHS.includes(normalized)
}
