"""业务模块路由汇总。

这里统一按别名导入再暴露 ROUTERS：模块名有可能和内置名撞车（某个业务模块就叫 dict、list
这种名字时），按名字直接 import 会把内置类型覆盖掉，函数注解在运行时求值就会报
'module' object is not subscriptable。
"""
from __future__ import annotations

from app.routers import metric_factory as router_metric_factory
from app.routers import dataset_catalog as router_dataset_catalog
from app.routers import aggregate_engine as router_aggregate_engine
from app.routers import segment_builder as router_segment_builder
from app.routers import cohort_compare as router_cohort_compare
from app.routers import experiment_design as router_experiment_design
from app.routers import experiment_report as router_experiment_report
from app.routers import anomaly_detect as router_anomaly_detect
from app.routers import drill_down as router_drill_down
from app.routers import rolling_window as router_rolling_window
from app.routers import data_service as router_data_service
from app.routers import tag_system as router_tag_system
from app.routers import query_builder as router_query_builder
from app.routers import report_engine as router_report_engine
from app.routers import cache_mgr as router_cache_mgr
from app.routers import data_quality as router_data_quality
from app.routers import scheduler as router_scheduler
from app.routers import data_backfill as router_data_backfill
from app.routers import audit_log as router_audit_log
from app.routers import insight_board as router_insight_board

ROUTERS = [router_metric_factory, router_dataset_catalog, router_aggregate_engine, router_segment_builder, router_cohort_compare, router_experiment_design, router_experiment_report, router_anomaly_detect, router_drill_down, router_rolling_window, router_data_service, router_tag_system, router_query_builder, router_report_engine, router_cache_mgr, router_data_quality, router_scheduler, router_data_backfill, router_audit_log, router_insight_board]
