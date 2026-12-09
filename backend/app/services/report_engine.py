"""报表引擎业务规则：读取聚合引擎预计算结果生成报表数据。"""
from __future__ import annotations

import json
import os
from typing import Any

from app.store import store

MODULE = "report_engine"
LIST_FIELDS = ["报表名称", "数据来源", "图表类型", "维度轴", "指标序列", "刷新策略", "订阅频道"]
REQUIRED_FIELDS = ["报表名称", "数据来源", "图表类型"]
STATUS_ORDER = ["草稿", "已发布", "已停用", "刷新异常"]
ACTION_RULES = {"发布报表": "已发布", "停用报表": "已停用"}
NEGATIVE_ACTIONS = ["停用报表"]

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class ReportEngineService:
    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = store.rows(MODULE)
        for field, expected in (filters or {}).items():
            rows = [row for row in rows if expected.casefold() in str(row.get(field, "")).casefold()]
        if keyword:
            rows = [row for row in rows if keyword.casefold() in str(row.get("报表名称", "")).casefold()]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(MODULE, entry_id)

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [field for field in REQUIRED_FIELDS if not str(values.get(field) or "").strip()]
        if missing:
            return None, missing
        rows = store.rows(MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in LIST_FIELDS})
        # 保留申请号等 metrics-review 迁移场景的扩展字段。
        for key, value in values.items():
            entry.setdefault(key, value)
        entry["status"] = STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(MODULE, entry_id)
        if entry is None:
            return None, f"报表配置 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于报表引擎可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        if action == "发布报表":
            self._load_aggregation_data(entry)
        return entry, f"报表配置已{action}"

    def _load_aggregation_data(self, entry: dict[str, Any]) -> None:
        """从聚合引擎读取预计算结果，填充报表的维度轴和指标序列。"""
        from app.services.aggregate_engine import AggregateEngineService

        agg_service = AggregateEngineService()
        source_name = entry.get("数据来源", "")
        # 尝试匹配数据来源与聚合配置名称
        matched = None
        for agg in store.rows("aggregate_engine"):
            if agg.get("配置名称") == source_name or agg.get("源数据集") == source_name:
                matched = agg
                break
        if matched:
            result = agg_service.get_precomputed_result(matched.get("id"))
            if result:
                aggs = result.get("aggregations", [])
                dims = list({a.get("维度") for a in aggs})
                metrics = list({a.get("指标") for a in aggs})
                entry["维度轴"] = ",".join(dims)
                entry["指标序列"] = ",".join(metrics)
                entry["聚合明细"] = aggs

    def get_report_data(self, entry_id: int) -> dict[str, Any] | None:
        """返回报表的完整数据，包含从聚合引擎加载的明细。"""
        entry = self.get_entry(entry_id)
        if entry is None:
            return None
        return {
            "report_id": entry.get("id"),
            "report_name": entry.get("报表名称"),
            "source": entry.get("数据来源"),
            "dimensions": entry.get("维度轴", ""),
            "metrics": entry.get("指标序列", ""),
            "aggregations": entry.get("聚合明细", []),
        }

    def list_published_reports(self) -> list[dict[str, Any]]:
        """返回所有已发布报表摘要，供数据服务消费。"""
        rows = store.rows(MODULE)
        return [
            {
                "id": row.get("id"),
                "报表名称": row.get("报表名称"),
                "数据来源": row.get("数据来源"),
                "维度轴": row.get("维度轴", ""),
                "指标序列": row.get("指标序列", ""),
            }
            for row in rows
            if row.get("status") == "已发布"
        ]
