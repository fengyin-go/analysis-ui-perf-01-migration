"""实验设计业务规则：设计方案，关联分群构建，并为实验报告提供指标数据。"""
from __future__ import annotations

import json
import os
from typing import Any

from app.store import store

MODULE = "experiment_design"
LIST_FIELDS = ["方案名称", "实验假设", "对照组", "实验组", "核心指标", "护栏指标", "预期样本量"]
REQUIRED_FIELDS = ["方案名称", "实验假设", "对照组"]
STATUS_ORDER = ["草稿", "评审中", "已批准", "已结束"]
ACTION_RULES = {"提交评审": "评审中", "批准方案": "已批准", "结束实验": "已结束"}
NEGATIVE_ACTIONS = []

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class ExperimentDesignService:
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
            rows = [row for row in rows if keyword.casefold() in str(row.get("方案名称", "")).casefold()]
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
        # 校验对照组和实验组是否来自分群构建
        ctrl = values.get("对照组", "")
        exp = values.get("实验组", "")
        from app.services.segment_builder import SegmentBuilderService

        seg_service = SegmentBuilderService()
        ctrl_seg = None
        exp_seg = None
        for row in store.rows("segment_builder"):
            if row.get("分群编码") == ctrl or row.get("分群名称") == ctrl:
                ctrl_seg = row
            if row.get("分群编码") == exp or row.get("分群名称") == exp:
                exp_seg = row
        if ctrl_seg is None:
            return None, [f"对照组「{ctrl}」不在分群构建中"]
        if exp_seg is None:
            return None, [f"实验组「{exp}」不在分群构建中"]
        rows = store.rows(MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in LIST_FIELDS})
        entry["status"] = STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        entry["对照组数据"] = ctrl_seg.get("id")
        entry["实验组数据"] = exp_seg.get("id")
        rows.append(entry)
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(MODULE, entry_id)
        if entry is None:
            return None, f"实验方案 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于实验设计可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        if action == "结束实验":
            self._persist_experiment_metrics(entry)
        return entry, f"实验方案已{action}"

    def _persist_experiment_metrics(self, entry: dict[str, Any]) -> None:
        """实验结束时将指标数据写出文件，供实验报告消费。"""
        from app.services.segment_builder import SegmentBuilderService

        seg_service = SegmentBuilderService()
        ctrl_data = seg_service.get_segment_data(entry.get("对照组数据"))
        exp_data = seg_service.get_segment_data(entry.get("实验组数据"))
        metrics = {
            "design_id": entry.get("id"),
            "design_name": entry.get("方案名称"),
            "core_metric": entry.get("核心指标"),
            "guard_metric": entry.get("护栏指标"),
            "ctrl_group": {
                "segment_id": entry.get("对照组数据"),
                "user_count": ctrl_data.get("count", 0) if ctrl_data else 0,
            },
            "exp_group": {
                "segment_id": entry.get("实验组数据"),
                "user_count": exp_data.get("count", 0) if exp_data else 0,
            },
            "ended_at": "2026-11-16T00:00:00",
        }
        os.makedirs(DATA_DIR, exist_ok=True)
        path = os.path.join(DATA_DIR, f"experiment_metrics_{entry.get('id')}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(metrics, f, ensure_ascii=False, indent=2)
        entry["指标文件路径"] = path

    def get_experiment_metrics(self, entry_id: int) -> dict[str, Any] | None:
        """读取实验指标数据文件。"""
        path = os.path.join(DATA_DIR, f"experiment_metrics_{entry_id}.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        return None
