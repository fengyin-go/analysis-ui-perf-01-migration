"""滑动窗口业务规则：消费聚合引擎预计算结果，生成窗口视图。"""
from __future__ import annotations

import json
import os
from typing import Any

from app.store import store

MODULE = "rolling_window"
LIST_FIELDS = ["窗口名称", "窗口类型", "窗口大小", "滑动步长", "指标集合", "基准时间", "对齐方式"]
REQUIRED_FIELDS = ["窗口名称", "窗口类型", "窗口大小"]
STATUS_ORDER = ["草稿", "计算中", "已启用", "已失效"]
ACTION_RULES = {"启用窗口": "已启用", "失效窗口": "已失效"}
NEGATIVE_ACTIONS = []

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class RollingWindowService:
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
            rows = [row for row in rows if keyword.casefold() in str(row.get("窗口名称", "")).casefold()]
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
        entry["status"] = STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(MODULE, entry_id)
        if entry is None:
            return None, f"窗口配置 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于滑动窗口可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        if action == "启用窗口":
            self._consume_aggregation(entry)
        return entry, f"窗口配置已{action}"

    def _consume_aggregation(self, entry: dict[str, Any]) -> None:
        """从聚合引擎读取已就绪的预计算结果，构建窗口视图。"""
        from app.services.aggregate_engine import AggregateEngineService

        agg_service = AggregateEngineService()
        ready = agg_service.list_ready_results()
        matched = None
        target_metrics = str(entry.get("指标集合", "")).split(",")
        for r in ready:
            for tm in target_metrics:
                if tm.strip() and tm.strip() in str(r.get("config_name", "")):
                    matched = r
                    break
            if matched:
                break
        if matched:
            result = agg_service.get_precomputed_result(matched["config_id"])
            entry["消费聚合配置"] = matched["config_id"]
            entry["窗口数据"] = result.get("aggregations", []) if result else []
        else:
            entry["窗口数据"] = []

    def get_window_data(self, entry_id: int) -> list[dict[str, Any]]:
        """返回窗口视图数据，供数据回填读取。"""
        entry = self.get_entry(entry_id)
        if entry is None:
            return []
        return entry.get("窗口数据", [])
