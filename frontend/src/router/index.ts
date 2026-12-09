import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
const MetricFactory = () => import('@/views/metric_factory/index.vue')
const DatasetCatalog = () => import('@/views/dataset_catalog/index.vue')
const AggregateEngine = () => import('@/views/aggregate_engine/index.vue')
const SegmentBuilder = () => import('@/views/segment_builder/index.vue')
const CohortCompare = () => import('@/views/cohort_compare/index.vue')
const ExperimentDesign = () => import('@/views/experiment_design/index.vue')
const ExperimentReport = () => import('@/views/experiment_report/index.vue')
const AnomalyDetect = () => import('@/views/anomaly_detect/index.vue')
const DrillDown = () => import('@/views/drill_down/index.vue')
const RollingWindow = () => import('@/views/rolling_window/index.vue')
const DataService = () => import('@/views/data_service/index.vue')
const TagSystem = () => import('@/views/tag_system/index.vue')
const QueryBuilder = () => import('@/views/query_builder/index.vue')
const ReportEngine = () => import('@/views/report_engine/index.vue')
const CacheMgr = () => import('@/views/cache_mgr/index.vue')
const DataQuality = () => import('@/views/data_quality/index.vue')
const Scheduler = () => import('@/views/scheduler/index.vue')
const DataBackfill = () => import('@/views/data_backfill/index.vue')
const AuditLog = () => import('@/views/audit_log/index.vue')
const InsightBoard = () => import('@/views/insight_board/index.vue')

const router = createRouter({
  // base 与 Vite 的 base 保持一致：生产构建为 /metrics-review/，
  // 所有懒加载页面与导航链接都会自动带上子目录前缀。
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/metric_factory', name: 'metric_factory', component: MetricFactory },
    { path: '/dataset_catalog', name: 'dataset_catalog', component: DatasetCatalog },
    { path: '/aggregate_engine', name: 'aggregate_engine', component: AggregateEngine },
    { path: '/segment_builder', name: 'segment_builder', component: SegmentBuilder },
    { path: '/cohort_compare', name: 'cohort_compare', component: CohortCompare },
    { path: '/experiment_design', name: 'experiment_design', component: ExperimentDesign },
    { path: '/experiment_report', name: 'experiment_report', component: ExperimentReport },
    { path: '/anomaly_detect', name: 'anomaly_detect', component: AnomalyDetect },
    { path: '/drill_down', name: 'drill_down', component: DrillDown },
    { path: '/rolling_window', name: 'rolling_window', component: RollingWindow },
    { path: '/data_service', name: 'data_service', component: DataService },
    { path: '/tag_system', name: 'tag_system', component: TagSystem },
    { path: '/query_builder', name: 'query_builder', component: QueryBuilder },
    { path: '/report_engine', name: 'report_engine', component: ReportEngine },
    { path: '/cache_mgr', name: 'cache_mgr', component: CacheMgr },
    { path: '/data_quality', name: 'data_quality', component: DataQuality },
    { path: '/scheduler', name: 'scheduler', component: Scheduler },
    { path: '/data_backfill', name: 'data_backfill', component: DataBackfill },
    { path: '/audit_log', name: 'audit_log', component: AuditLog },
    { path: '/insight_board', name: 'insight_board', component: InsightBoard },
  ],
})

export default router
