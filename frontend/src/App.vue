<template>
  <div class="app-shell">
    <aside class="app-side">
      <h1 class="app-title">数据特征与分析中心</h1>
      <nav class="nav-list">
        <RouterLink v-for="item in navItems" :key="item.path" :to="item.path" class="nav-item">
          {{ item.label }}
        </RouterLink>
      </nav>
    </aside>
    <main class="app-main">
      <header class="app-head">
        <span class="head-desc">面向业务分析场景，提供数据特征工程、指标计算、分群圈选、实验分析和数据服务的数据分析平台</span>
        <span class="head-user">当前值班：{{ store.operator }} · {{ store.shiftLabel }}</span>
      </header>
      <RouterView />
    </main>
  </div>
</template>

<script setup lang="ts">
import { useSessionStore } from '@/stores/session'

const store = useSessionStore()

const navItems = [{ label: "运营概览", path: "/" }, { label: "指标工厂", path: "/metric_factory" }, { label: "数据集目录", path: "/dataset_catalog" }, { label: "聚合引擎", path: "/aggregate_engine" }, { label: "分群构建", path: "/segment_builder" }, { label: "分群对比", path: "/cohort_compare" }, { label: "实验设计", path: "/experiment_design" }, { label: "实验报告", path: "/experiment_report" }, { label: "异常检测", path: "/anomaly_detect" }, { label: "下钻分析", path: "/drill_down" }, { label: "滑动窗口", path: "/rolling_window" }, { label: "数据服务", path: "/data_service" }, { label: "标签体系", path: "/tag_system" }, { label: "查询构建", path: "/query_builder" }, { label: "报表引擎", path: "/report_engine" }, { label: "缓存管理", path: "/cache_mgr" }, { label: "数据质量", path: "/data_quality" }, { label: "任务编排", path: "/scheduler" }, { label: "数据回填", path: "/data_backfill" }, { label: "分析审计", path: "/audit_log" }, { label: "洞察面板", path: "/insight_board" }]
</script>
