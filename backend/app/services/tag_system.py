"""标签体系业务规则：接收分群构建写入的标签，并为查询构建提供标签筛选。"""
from __future__ import annotations

from typing import Any

from app.store import store

MODULE = "tag_system"
LIST_FIELDS = ["标签编码", "标签名称", "标签层级", "计算规则", "更新周期", "覆盖率", "数据来源"]
REQUIRED_FIELDS = ["标签编码", "标签名称", "标签层级"]
STATUS_ORDER = ["草稿", "已发布", "已停用"]
ACTION_RULES = {"发布标签": "已发布", "停用标签": "已停用"}
NEGATIVE_ACTIONS = ["停用标签"]


class TagSystemService:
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
            rows = [row for row in rows if keyword.casefold() in str(row.get("标签编码", "")).casefold()]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(MODULE, entry_id)

    def get_published_tags(self) -> list[dict[str, Any]]:
        """返回所有已发布标签，供查询构建筛选使用。"""
        rows = store.rows(MODULE)
        return [dict(row) for row in rows if row.get("status") == "已发布"]

    def get_tags_by_source(self, source: str) -> list[dict[str, Any]]:
        """按数据来源筛选标签，例如来自分群构建的标签。"""
        rows = store.rows(MODULE)
        return [dict(row) for row in rows if row.get("数据来源") == source and row.get("status") == "已发布"]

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
            return None, f"标签定义 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于标签体系可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        return entry, f"标签定义已{action}"
