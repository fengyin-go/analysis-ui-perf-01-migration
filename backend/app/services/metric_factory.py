"""指标工厂业务规则：管理指标定义，并为异常检测提供指标口径。"""
from __future__ import annotations

from typing import Any

from app.store import store

MODULE = "metric_factory"
LIST_FIELDS = ["指标编码", "指标名称", "业务口径", "聚合方式", "计算周期", "数据粒度", "来源数据集"]
REQUIRED_FIELDS = ["指标编码", "指标名称", "业务口径"]
STATUS_ORDER = ["草稿", "口径确认", "已发布", "已下线"]
ACTION_RULES = {"确认口径": "口径确认", "发布指标": "已发布", "下线指标": "已下线"}
NEGATIVE_ACTIONS = ["下线指标"]


class MetricFactoryService:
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
            rows = [row for row in rows if keyword.casefold() in str(row.get("指标编码", "")).casefold()]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(MODULE, entry_id)

    def get_published_metrics(self) -> list[dict[str, Any]]:
        """返回所有已发布指标，供异常检测模块订阅监控。"""
        rows = store.rows(MODULE)
        return [dict(row) for row in rows if row.get("status") == "已发布"]

    def get_metric_by_code(self, metric_code: str) -> dict[str, Any] | None:
        """按指标编码读取指标定义。"""
        rows = store.rows(MODULE)
        for row in rows:
            if row.get("指标编码") == metric_code:
                return dict(row)
        return None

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
            return None, f"指标定义 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于指标工厂可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        return entry, f"指标定义已{action}"
