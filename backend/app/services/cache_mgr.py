"""缓存管理业务规则：查询数据服务缓存命中率，自动触发缓存刷新。"""
from __future__ import annotations

import json
import os
from typing import Any

from app.store import store

MODULE = "cache_mgr"
LIST_FIELDS = ["缓存键", "数据范围", "过期策略", "失效触发", "预热规则", "占用空间", "命中率"]
REQUIRED_FIELDS = ["缓存键", "数据范围", "过期策略"]
STATUS_ORDER = ["有效", "即将过期", "已过期", "已清除"]
ACTION_RULES = {"刷新缓存": "有效", "清除缓存": "已清除"}
NEGATIVE_ACTIONS = []

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class CacheMgrService:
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
            rows = [row for row in rows if keyword.casefold() in str(row.get("缓存键", "")).casefold()]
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
            return None, f"缓存配置 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于缓存管理可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        return entry, f"缓存配置已{action}"

    def scan_and_refresh(self) -> list[dict[str, Any]]:
        """扫描数据服务已发布接口的缓存命中率，对低命中率条目自动刷新缓存状态。"""
        from app.services.data_service import DataServiceService

        ds_service = DataServiceService()
        published = ds_service.list_published_with_cache()
        refreshed = []
        for iface in published:
            hit_rate = iface.get("命中率", 0.0)
            # 查找匹配的缓存条目
            matched = None
            for row in store.rows(MODULE):
                if row.get("缓存键") == iface.get("接口名称"):
                    matched = row
                    break
            if matched is None:
                continue
            matched["命中率"] = str(hit_rate)
            if hit_rate < 0.3:
                matched["status"] = "即将过期"
                matched["失效触发"] = "自动触发: 命中率低于30%"
                refreshed.append({
                    "cache_id": matched.get("id"),
                    "cache_key": matched.get("缓存键"),
                    "hit_rate": hit_rate,
                    "action": "标记为即将过期",
                })
            else:
                matched["status"] = "有效"
                matched["失效触发"] = ""
        return refreshed

    def get_cache_status_summary(self) -> dict[str, Any]:
        """返回缓存状态汇总，包含数据服务联动结果。"""
        rows = store.rows(MODULE)
        total = len(rows)
        expired = sum(1 for r in rows if r.get("status") == "已过期")
        near_expiry = sum(1 for r in rows if r.get("status") == "即将过期")
        return {
            "total": total,
            "expired": expired,
            "near_expiry": near_expiry,
            "healthy": total - expired - near_expiry,
        }
