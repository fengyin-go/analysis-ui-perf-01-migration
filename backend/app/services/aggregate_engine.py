"""聚合引擎业务规则：从数据集目录读取数据源配置，执行预计算并写入结果文件。"""
from __future__ import annotations

import json
import os
import random
from typing import Any

from app.store import store

MODULE = "aggregate_engine"
LIST_FIELDS = ["配置名称", "源数据集", "聚合维度", "聚合指标", "过滤条件", "预计算窗口", "缓存策略"]
REQUIRED_FIELDS = ["配置名称", "源数据集", "聚合维度"]
STATUS_ORDER = ["草稿", "预热中", "已就绪", "已过期"]
ACTION_RULES = {"启动预热": "预热中", "标记过期": "已过期"}
NEGATIVE_ACTIONS = []

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class AggregateEngineService:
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
            rows = [row for row in rows if keyword.casefold() in str(row.get("配置名称", "")).casefold()]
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
            return None, f"聚合配置 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于聚合引擎可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        if action == "启动预热":
            self._compute_and_persist(entry)
        return entry, f"聚合配置已{action}"

    def _compute_and_persist(self, entry: dict[str, Any]) -> None:
        """读取源数据集配置，执行模拟预计算，将结果写入 JSON 文件供下游消费。"""
        from app.services.dataset_catalog import DatasetCatalogService

        ds_service = DatasetCatalogService()
        source_name = entry.get("源数据集", "")
        source = ds_service.get_source_config(source_name)
        dims = str(entry.get("聚合维度", "")).split(",") if entry.get("聚合维度") else ["默认维度"]
        metrics = str(entry.get("聚合指标", "")).split(",") if entry.get("聚合指标") else ["默认指标"]

        result = {
            "config_id": entry.get("id"),
            "config_name": entry.get("配置名称"),
            "source_name": source_name,
            "source_fields": source.get("字段清单", "") if source else "",
            "partition_key": source.get("分区键", "") if source else "",
            "computed_at": "2026-11-16T00:00:00",
            "aggregations": [],
        }
        for dim in dims:
            for metric in metrics:
                result["aggregations"].append({
                    "维度": dim.strip(),
                    "指标": metric.strip(),
                    "聚合值": round(random.uniform(100, 10000), 2),
                    "记录数": random.randint(1000, 100000),
                })
        os.makedirs(DATA_DIR, exist_ok=True)
        path = os.path.join(DATA_DIR, f"aggregate_result_{entry.get('id')}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        entry["预计算结果路径"] = path

    def get_precomputed_result(self, entry_id: int) -> dict[str, Any] | None:
        """读取指定聚合配置的预计算结果文件。"""
        path = os.path.join(DATA_DIR, f"aggregate_result_{entry_id}.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        return None

    def list_ready_results(self) -> list[dict[str, Any]]:
        """返回所有已就绪的预计算结果摘要，供报表引擎与滑动窗口消费。"""
        rows = store.rows(MODULE)
        results = []
        for row in rows:
            if row.get("status") == "已就绪":
                res = self.get_precomputed_result(row.get("id"))
                if res:
                    results.append({
                        "config_id": row.get("id"),
                        "config_name": row.get("配置名称"),
                        "source_name": row.get("源数据集"),
                        "aggregation_count": len(res.get("aggregations", [])),
                        "computed_at": res.get("computed_at"),
                    })
        return results
