"""数据服务业务规则：消费报表引擎已发布报表，提供接口级缓存命中率。"""
from __future__ import annotations

import json
import os
from typing import Any

from app.store import store

MODULE = "data_service"
LIST_FIELDS = ["接口名称", "数据来源", "QL模板", "参数定义", "缓存策略", "调用限频", "版本号"]
REQUIRED_FIELDS = ["接口名称", "数据来源", "QL模板"]
STATUS_ORDER = ["草稿", "测试中", "已发布", "已下线"]
ACTION_RULES = {"发布接口": "已发布", "下线接口": "已下线"}
NEGATIVE_ACTIONS = ["下线接口"]

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class DataServiceService:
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
            rows = [row for row in rows if keyword.casefold() in str(row.get("接口名称", "")).casefold()]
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
        # 保留申请号/回执号等 metrics-review 迁移场景的扩展字段，便于发布时消费回执。
        for key, value in values.items():
            entry.setdefault(key, value)
        entry["status"] = STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        # 从报表引擎匹配数据来源
        entry["绑定报表"] = self._resolve_report(entry.get("数据来源", ""))
        rows.append(entry)
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(MODULE, entry_id)
        if entry is None:
            return None, f"服务接口 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于数据服务可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        if action == "发布接口":
            entry["绑定报表"] = self._resolve_report(entry.get("数据来源", ""))
            # 发布接口同时消费报表发布回执（若该接口关联了 DS-42 这类在途申请）。
            entry["回执消费"] = self._consume_linked_receipt(entry)
        return entry, f"服务接口已{action}"

    def _consume_linked_receipt(self, entry: dict[str, Any]) -> dict[str, Any] | None:
        """若服务接口关联了报表发布申请，按原申请号幂等消费回执并交付一份结果。"""
        from app.services.publication import workflow

        application_no = (
            entry.get("申请号") or entry.get("application_no") or entry.get("applicationId")
        )
        if not application_no:
            source = str(entry.get("数据来源", "") or "")
            if source:
                for app in workflow.list_applications():
                    report = app.get("report") or {}
                    candidates = {
                        app.get("application_no"), app.get("report_name"),
                        app.get("dataset_code"), app.get("dataset_name"),
                        report.get("report_name"), report.get("data_source"),
                        str((app.get("original_aggregation") or {}).get("config_name", "")),
                    }
                    if source in {str(c) for c in candidates if c}:
                        application_no = app.get("application_no")
                        break
        if not application_no:
            return None
        return workflow.consume_receipt({
            "application_no": application_no,
            "data_service_id": entry.get("id"),
            "data_service_name": entry.get("接口名称", ""),
        })

    def _resolve_report(self, source_name: str) -> dict[str, Any] | None:
        """从报表引擎查找已发布报表作为数据来源。"""
        from app.services.report_engine import ReportEngineService

        report_service = ReportEngineService()
        for report in report_service.list_published_reports():
            if report.get("报表名称") == source_name or report.get("id") == source_name:
                return report
        return None

    def get_cache_hit_rate(self, entry_id: int) -> float:
        """计算接口缓存命中率，供缓存管理模块查询。"""
        entry = self.get_entry(entry_id)
        if entry is None:
            return 0.0
        # 模拟命中统计：基于接口名称哈希得到稳定值
        name = str(entry.get("接口名称", ""))
        hash_val = sum(ord(c) for c in name) % 100
        return round(float(hash_val) / 100.0, 3)

    def list_published_with_cache(self) -> list[dict[str, Any]]:
        """返回已发布接口及其缓存命中率，供缓存管理联动。"""
        rows = store.rows(MODULE)
        results = []
        for row in rows:
            if row.get("status") == "已发布":
                hit = self.get_cache_hit_rate(row.get("id"))
                results.append({
                    "id": row.get("id"),
                    "接口名称": row.get("接口名称"),
                    "命中率": hit,
                    "缓存策略": row.get("缓存策略", ""),
                })
        return results
