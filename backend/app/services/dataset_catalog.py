"""数据集目录业务规则：状态流转、字段校验与筛选口径都收在这里。"""
from __future__ import annotations

import json
import os
from typing import Any

from app.store import store

MODULE = "dataset_catalog"
LIST_FIELDS = ["数据集标识", "数据集名称", "所属主题", "分区键", "字段清单", "刷新频率", "数据owner"]
REQUIRED_FIELDS = ["数据集标识", "数据集名称", "所属主题"]
STATUS_ORDER = ["草稿", "已注册", "已下线", "数据异常"]
ACTION_RULES = {"注册数据集": "已注册", "下线数据集": "已下线"}
NEGATIVE_ACTIONS = ["下线数据集"]

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class DatasetCatalogService:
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
            rows = [row for row in rows if keyword.casefold() in str(row.get("数据集标识", "")).casefold()]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(MODULE, entry_id)

    def get_registered_sources(self) -> list[dict[str, Any]]:
        """返回所有已注册的数据集，供聚合引擎等下游模块读取数据源配置。"""
        rows = store.rows(MODULE)
        return [dict(row) for row in rows if row.get("status") == "已注册"]

    def get_source_config(self, source_name: str) -> dict[str, Any] | None:
        """按数据集标识读取数据源配置，包含字段清单与分区键。"""
        rows = store.rows(MODULE)
        for row in rows:
            if row.get("数据集标识") == source_name and row.get("status") == "已注册":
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
        self._persist_catalog_snapshot()
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(MODULE, entry_id)
        if entry is None:
            return None, f"数据集 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于数据集目录可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        self._persist_catalog_snapshot()
        return entry, f"数据集已{action}"

    def _persist_catalog_snapshot(self) -> None:
        """将当前数据集目录快照持久化到 JSON，供下游离线读取。"""
        os.makedirs(DATA_DIR, exist_ok=True)
        path = os.path.join(DATA_DIR, "dataset_catalog_snapshot.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(store.rows(MODULE), f, ensure_ascii=False, indent=2)
