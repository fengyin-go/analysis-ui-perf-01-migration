"""数据回填业务规则：读取滑动窗口数据执行回填任务。"""
from __future__ import annotations

import json
import os
from typing import Any

from app.store import store

MODULE = "data_backfill"
LIST_FIELDS = ["回填范围", "目标数据集", "回填时段", "回填策略", "覆盖模式", "进度百分比", "校验状态"]
REQUIRED_FIELDS = ["回填范围", "目标数据集", "回填时段"]
STATUS_ORDER = ["待执行", "回填中", "已完成", "部分失败"]
ACTION_RULES = {"启动回填": "回填中", "暂停回填": "已完成"}
NEGATIVE_ACTIONS = []

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class DataBackfillService:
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
            rows = [row for row in rows if keyword.casefold() in str(row.get("回填范围", "")).casefold()]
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
            return None, f"回填任务 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于数据回填可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        if action == "启动回填":
            self._load_window_data_and_backfill(entry)
        return entry, f"回填任务已{action}"

    def _load_window_data_and_backfill(self, entry: dict[str, Any]) -> None:
        """从滑动窗口读取窗口数据，执行回填并更新进度。"""
        from app.services.rolling_window import RollingWindowService

        rw_service = RollingWindowService()
        # 尝试匹配目标数据集与窗口名称
        target = entry.get("目标数据集", "")
        matched_window = None
        for row in store.rows("rolling_window"):
            if row.get("窗口名称") == target:
                matched_window = row
                break
        if matched_window:
            window_data = rw_service.get_window_data(matched_window.get("id"))
            entry["回填数据量"] = len(window_data)
            entry["进度百分比"] = "100%"
            entry["校验状态"] = "已通过"
            entry["status"] = "已完成"
            # 持久化回填结果
            os.makedirs(DATA_DIR, exist_ok=True)
            path = os.path.join(DATA_DIR, f"backfill_result_{entry.get('id')}.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({
                    "backfill_id": entry.get("id"),
                    "target": target,
                    "records": len(window_data),
                    "window_data": window_data,
                }, f, ensure_ascii=False, indent=2)
            entry["回填结果路径"] = path
        else:
            entry["进度百分比"] = "0%"
            entry["校验状态"] = "未找到匹配窗口"
