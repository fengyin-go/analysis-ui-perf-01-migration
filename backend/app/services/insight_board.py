"""洞察面板业务规则：读取审计日志生成运营洞察，并汇总跨模块数据。"""
from __future__ import annotations

import random
from typing import Any

from app.store import store

MODULE = "insight_board"
REQUIRED_FIELDS = ["卡片名称", "数据来源", "分析类型"]
STATUS_ORDER = ["草稿", "已发布", "已处理", "已忽略"]
ACTION_RULES = {"发布洞察": "草稿", "标记处理": "已发布", "忽略洞察": "已发布"}
NEGATIVE_ACTIONS = ["忽略洞察"]


class InsightBoardService:
    def list_results(self) -> list[dict[str, Any]]:
        rows = store.rows(MODULE)
        results: list[dict] = []
        for row in rows:
            d = dict(row)
            d["指标值"] = round(random.uniform(0.65, 0.98), 3)
            d["对比基准"] = round(random.uniform(0.60, 0.92), 3)
            d["差异"] = round(d["指标值"] - d["对比基准"], 3)
            results.append(d)
        return results

    def run_analysis(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        count = int(params.get("样本范围", params.get("并行数量", "6")))
        results: list[dict] = []
        for i in range(count):
            results.append({
                "id": i + 1,
                "分组": f"分组{(i%3)+1}",
                "指标值": round(random.uniform(0.62, 1.02), 3),
                "对比基准": round(random.uniform(0.58, 0.95), 3),
                "差异": round(random.uniform(-0.2, 0.3), 3),
            })
        return results

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(MODULE, entry_id)

    def generate_insights_from_audit(self) -> list[dict[str, Any]]:
        """读取审计日志生成运营洞察卡片。"""
        from app.services.audit_log import AuditLogService

        audit_service = AuditLogService()
        stats = audit_service.get_module_stats()
        insights = []
        for module, count in stats.items():
            insights.append({
                "卡片名称": f"{module} 操作洞察",
                "数据来源": "audit_log",
                "分析类型": "操作频次分析",
                "关键发现": f"{module} 模块近阶段累计操作 {count} 次",
                "建议动作": "关注高频模块的异常检测配置",
                "影响范围": module,
                "置信度": round(random.uniform(0.75, 0.95), 2),
            })
        return insights

    def get_cross_module_summary(self) -> dict[str, Any]:
        """汇总跨模块关键指标，供前端看板展示。"""
        from app.services.dataset_catalog import DatasetCatalogService
        from app.services.aggregate_engine import AggregateEngineService
        from app.services.report_engine import ReportEngineService
        from app.services.anomaly_detect import AnomalyDetectService

        ds_service = DatasetCatalogService()
        agg_service = AggregateEngineService()
        report_service = ReportEngineService()
        anomaly_service = AnomalyDetectService()

        registered = len(ds_service.get_registered_sources())
        ready_aggs = len(agg_service.list_ready_results())
        published_reports = len(report_service.list_published_reports())
        alerts = len(anomaly_service.get_alert_log())

        return {
            "registered_datasets": registered,
            "ready_aggregations": ready_aggs,
            "published_reports": published_reports,
            "active_alerts": alerts,
            "modules": store.module_names(),
        }
